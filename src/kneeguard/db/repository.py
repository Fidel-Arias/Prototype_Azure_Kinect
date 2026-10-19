"""Persistencia de un CaptureAnalysis. Una captura se identifica por el SHA-256 del CSV (idempotente)."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..pipeline import CaptureAnalysis
from .models import Capture, Participant, Repetition, SessionRecord


def persist_analysis(
    db: Session,
    analysis: CaptureAnalysis,
    *,
    pathology_code: str | None = None,
    source: str = "replay",
    processed_path: str | None = None,
) -> Capture | None:
    """Devuelve la Capture (existente o nueva). None si el CSV ni siquiera es valido (no hay hash/meta)."""
    if analysis.meta is None:
        return None
    meta = analysis.meta
    existing = db.scalar(select(Capture).where(Capture.sha256 == meta.sha256))
    if existing:
        return existing

    part = db.get(Participant, meta.participant_code) or Participant(
        code=meta.participant_code, pathology_code=pathology_code
    )
    db.add(part)
    sess = db.scalar(
        select(SessionRecord).where(
            SessionRecord.participant_code == part.code,
            SessionRecord.exercise_code == analysis.exercise_code,
            SessionRecord.source == source,
        )
    ) or SessionRecord(participant_code=part.code, exercise_code=analysis.exercise_code, source=source)
    db.add(sess)
    db.flush()

    q = analysis.quality
    cap = Capture(
        session_id=sess.id, sha256=meta.sha256, source_file=meta.source_file, view=meta.view,
        view_index=meta.view_index, take=meta.take, near_side=analysis.near_side,
        n_frames=analysis.validation.n_frames, fps=analysis.fps,
        status="accepted" if analysis.accepted else "rejected",
        pct_invalid_relevant=q.pct_invalid_relevant if q else None,
        pct_low_conf_relevant=q.pct_low_conf_relevant if q else None,
        rejection_reasons=q.reasons if q and q.reasons else None,
        quality_json=q.model_dump() if q else None, up_vector=analysis.up_vector,
        config_sha256=analysis.config_sha256, processed_path=processed_path,
    )
    db.add(cap)
    db.flush()
    for r in analysis.repetitions:
        db.add(Repetition(
            capture_id=cap.id, index=r.index, frame_start=r.frame_start, frame_end=r.frame_end,
            truncated=r.truncated, peak_flexion_deg=r.knee_flexion_peak_deg, duration_s=r.duration_s,
            features_json=r.model_dump(),
        ))
    db.commit()
    return cap
