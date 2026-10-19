"""Orquestador: CSV -> validacion -> calidad -> filtro -> vertical -> cinematica -> repeticiones -> caracteristicas."""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from . import __version__
from .config import (
    Catalog,
    ProcessingConfig,
    config_dir,
    load_catalog,
    load_processing_config,
)
from .constants import JOINT_ID
from .ingestion import parse_capture_filename, read_skeleton_csv, resolve_exercise_code
from .processing import (
    assess_and_clean,
    detect_near_side,
    estimate_up_vector,
    extract_repetition_features,
    fppa_deg,
    knee_flexion_deg,
    lowpass,
    medial_deviation_mm,
    mediolateral_axis,
    pelvis_height_mm,
    segment_repetitions,
    standing_mask,
    to_vertical_frame,
    trunk_inclination_deg,
)
from .schemas import (
    CaptureMeta,
    QualityReport,
    RepetitionFeatures,
    ValidationIssue,
    ValidationReport,
)


@dataclass
class CaptureAnalysis:
    meta: CaptureMeta | None
    exercise_code: str | None
    validation: ValidationReport
    quality: QualityReport | None = None
    near_side: str | None = None
    up_vector: list[float] | None = None
    warnings: list[str] = field(default_factory=list)
    signals: pd.DataFrame | None = None
    repetitions: list[RepetitionFeatures] = field(default_factory=list)
    config_sha256: str = ""
    fps: float = 0.0

    @property
    def accepted(self) -> bool:
        return self.validation.ok and self.quality is not None and self.quality.accepted

    def to_report(self) -> dict:
        return {
            "kneeguard_version": __version__,
            "config_sha256": self.config_sha256,
            "meta": self.meta.model_dump() if self.meta else None,
            "exercise_code": self.exercise_code,
            "accepted": self.accepted,
            "validation": self.validation.model_dump(),
            "quality": self.quality.model_dump() if self.quality else None,
            "fps": self.fps,
            "near_side": self.near_side,
            "up_vector": self.up_vector,
            "warnings": self.warnings,
            "n_repetitions": len(self.repetitions),
            "repetitions": [r.model_dump() for r in self.repetitions],
        }


def _config_hash() -> str:
    h = hashlib.sha256()
    for name in ("processing.yaml", "exercises.yaml"):
        h.update((config_dir() / name).read_bytes())
    return h.hexdigest()


def analyze_capture(
    path: str | Path,
    cfg: ProcessingConfig | None = None,
    catalog: Catalog | None = None,
) -> CaptureAnalysis:
    cfg = cfg or load_processing_config()
    catalog = catalog or load_catalog()
    path = Path(path)
    cfg_hash = _config_hash()

    rec, report = read_skeleton_csv(path, fps=cfg.sensor.fps)
    if rec is None:
        return CaptureAnalysis(None, None, report, config_sha256=cfg_hash)

    try:
        parsed = parse_capture_filename(path)
    except ValueError as exc:
        report = ValidationReport(
            ok=False, n_frames=report.n_frames, n_rows=report.n_rows,
            issues=[*report.issues, ValidationIssue(severity="error", code="FILENAME", message=str(exc))],
        )
        return CaptureAnalysis(None, None, report, config_sha256=cfg_hash)

    meta = CaptureMeta(**parsed, source_file=path.name, sha256=rec.sha256)
    ex_code = resolve_exercise_code(meta.exercise_slug, catalog)
    result = CaptureAnalysis(meta, ex_code, report, config_sha256=cfg_hash, fps=rec.fps)
    if ex_code is None:
        result.warnings.append(f"Ejercicio '{meta.exercise_slug}' no esta en el catalogo.")

    # 1) Calidad + interpolacion de huecos cortos
    clean, quality = assess_and_clean(rec, cfg)
    result.quality = quality
    if not quality.accepted:
        return result

    # 2) Filtro pasa-bajos (fase cero) en articulaciones relevantes
    rel_ids = [JOINT_ID[n] for n in cfg.relevant_joints]
    P = clean.copy()
    P[:, rel_ids, :] = lowpass(
        clean[:, rel_ids, :], rec.fps, cfg.filtering.cutoff_hz, cfg.filtering.order
    )

    # 3) Frames erguidos (flexion 3D, invariante a rotacion) -> vertical de referencia -> marco vertical
    near = detect_near_side(P) if meta.view == "lateral" else None
    result.near_side = near
    ref_mode = cfg.segmentation.reference
    if ref_mode == "auto":
        ref_mode = near if meta.view == "lateral" else "mean"
    fl0, fr0 = knee_flexion_deg(P, "left"), knee_flexion_deg(P, "right")
    ref0 = {"left": fl0, "right": fr0, "mean": (fl0 + fr0) / 2}[ref_mode]
    stand = standing_mask(ref0, cfg.verticality.standing_percentile)
    up = estimate_up_vector(P, cfg.verticality.method, stand)
    Pw = to_vertical_frame(P, up)
    result.up_vector = [round(float(x), 5) for x in up]
    height0 = pelvis_height_mm(Pw)
    if np.ptp(height0[stand]) > 50:
        result.warnings.append(
            f"Los frames erguidos usados para calibrar varian {np.ptp(height0[stand]):.0f} mm en la "
            "altura de la pelvis: revisar que haya bipedestacion real en la captura."
        )

    # 5) Series cinematicas
    fl, fr, reference = fl0, fr0, ref0   # la flexion 3D no cambia al rotar el marco
    ml = mediolateral_axis(Pw[stand])
    sig = pd.DataFrame({
        "frame": rec.frames,
        "t_s": rec.time_s,
        "knee_flex_left_deg": fl,
        "knee_flex_right_deg": fr,
        "reference_deg": reference,
        "medial_dev_left_mm": medial_deviation_mm(Pw, "left", ml),
        "medial_dev_right_mm": medial_deviation_mm(Pw, "right", ml),
        "fppa_left_deg": fppa_deg(Pw, "left", ml),
        "fppa_right_deg": fppa_deg(Pw, "right", ml),
        "trunk_inclination_deg": trunk_inclination_deg(Pw),
        "pelvis_height_mm": height0,
    })

    # 6) Repeticiones y caracteristicas
    bounds = segment_repetitions(reference, rec.fps, cfg.segmentation)
    sig["rep_index"] = 0
    for b in bounds:
        sig.loc[b.start : b.end, "rep_index"] = b.index
    result.signals = sig
    result.repetitions = extract_repetition_features(
        bounds, sig, fps=rec.fps, view=meta.view, near_side=near, reference_side=ref_mode,
        pelvis_baseline_mm=float(np.mean(height0[stand])),
    )
    if not bounds:
        result.warnings.append("No se detectaron repeticiones con los parametros actuales.")
    return result


def save_outputs(analysis: CaptureAnalysis, out_dir: str | Path) -> dict[str, Path]:
    """Guarda series procesadas (Parquet) y reporte JSON. Devuelve las rutas escritas."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    stem = Path(analysis.meta.source_file).stem if analysis.meta else "captura_invalida"
    paths: dict[str, Path] = {}
    if analysis.signals is not None:
        paths["parquet"] = out / f"{stem}.parquet"
        analysis.signals.to_parquet(paths["parquet"], index=False)
    paths["report"] = out / f"{stem}.report.json"
    paths["report"].write_text(
        json.dumps(analysis.to_report(), indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return paths
