"""Control de calidad (criterio aplicado SOLO a las articulaciones relevantes) e interpolacion de huecos cortos."""
from __future__ import annotations

import numpy as np

from ..config import ProcessingConfig
from ..constants import JOINT_ID
from ..ingestion.loader import SkeletonRecording
from ..schemas import JointQuality, QualityReport


def _runs(mask: np.ndarray) -> list[tuple[int, int]]:
    """Intervalos [inicio, fin) de valores True consecutivos."""
    if not mask.any():
        return []
    padded = np.concatenate([[False], mask, [False]]).astype(np.int8)
    d = np.diff(padded)
    return list(zip(np.flatnonzero(d == 1), np.flatnonzero(d == -1), strict=True))


def assess_and_clean(
    rec: SkeletonRecording, cfg: ProcessingConfig
) -> tuple[np.ndarray, QualityReport]:
    """Devuelve posiciones limpias (huecos <= max_gap interpolados linealmente; el resto queda NaN)
    y el reporte de calidad. Las articulaciones no relevantes no se modifican."""
    q = cfg.quality
    rel_ids = [JOINT_ID[name] for name in cfg.relevant_joints]
    clean = rec.positions.copy()
    n = rec.n_frames

    per_joint: list[JointQuality] = []
    n_interp = n_unrec = 0
    total_invalid = total_low = 0

    for name, j in zip(cfg.relevant_joints, rel_ids, strict=True):
        conf = rec.confidence[:, j]
        invalid = conf < q.min_valid_confidence
        low = conf == 1
        runs = _runs(invalid)
        longest = max((e - s for s, e in runs), default=0)
        per_joint.append(JointQuality(
            joint=name,
            pct_invalid=round(100 * invalid.mean(), 3),
            pct_low_confidence=round(100 * low.mean(), 3),
            longest_gap_frames=int(longest),
        ))
        total_invalid += int(invalid.sum())
        total_low += int(low.sum())

        clean[invalid, j, :] = np.nan
        for s, e in runs:
            gap = e - s
            if gap <= q.max_gap_frames and s > 0 and e < n:
                for c in range(3):
                    clean[s:e, j, c] = np.interp(
                        np.arange(s, e), [s - 1, e], [clean[s - 1, j, c], clean[e, j, c]]
                    )
                n_interp += gap
            else:
                n_unrec += gap

    # Saltos de seguimiento (solo advertencia)
    rel = clean[:, rel_ids, :]
    disp = np.linalg.norm(np.diff(rel, axis=0), axis=2)
    n_jumps = int(np.nansum(disp > q.max_jump_mm_per_frame))

    samples = n * len(rel_ids)
    pct_invalid = 100 * total_invalid / samples
    pct_low = 100 * total_low / samples

    reasons: list[str] = []
    if pct_invalid > q.max_invalid_pct:
        reasons.append(f"{pct_invalid:.1f}% de muestras no validas (> {q.max_invalid_pct}%)")
    if n_unrec > 0:
        reasons.append(f"{n_unrec} muestras no recuperables (huecos > {q.max_gap_frames} frames)")

    return clean, QualityReport(
        accepted=not reasons,
        reasons=reasons,
        pct_invalid_relevant=round(pct_invalid, 3),
        pct_low_conf_relevant=round(pct_low, 3),
        n_interpolated_samples=n_interp,
        n_unrecoverable_samples=n_unrec,
        n_jump_warnings=n_jumps,
        per_joint=per_joint,
    )
