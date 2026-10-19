"""Lectura y validacion de CSV de esqueleto (formato largo, 12 columnas) de Azure Kinect.

Principio: ningun CSV entra al pipeline sin pasar por `read_skeleton_csv`. Si hay errores
bloqueantes se devuelve (None, reporte) y se registra el motivo (trazabilidad, OE1).
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from ..constants import (
    CONFIDENCE_MAX,
    CONFIDENCE_MIN,
    JOINT_NAMES,
    N_JOINTS,
    REQUIRED_COLUMNS,
)
from ..schemas import ValidationIssue, ValidationReport


@dataclass
class SkeletonRecording:
    """Serie de esqueleto en formato ancho: (frames, 32 articulaciones, ...)."""

    frames: np.ndarray            # (n,) numero de frame original
    positions: np.ndarray         # (n, 32, 3) mm, sistema de coordenadas del sensor
    orientations: np.ndarray      # (n, 32, 4) cuaternion (w, x, y, z)
    confidence: np.ndarray        # (n, 32) enteros 0..3
    fps: float
    source_file: str
    sha256: str
    report: ValidationReport = field(default_factory=lambda: ValidationReport(ok=True))

    @property
    def n_frames(self) -> int:
        return int(self.positions.shape[0])

    @property
    def time_s(self) -> np.ndarray:
        return np.arange(self.n_frames) / self.fps


def sha256_file(path: str | Path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        while block := fh.read(chunk):
            h.update(block)
    return h.hexdigest()


def _issue(issues: list[ValidationIssue], sev: str, code: str, msg: str) -> None:
    issues.append(ValidationIssue(severity=sev, code=code, message=msg))  # type: ignore[arg-type]


def read_skeleton_csv(
    path: str | Path,
    fps: float = 30.0,
    *,
    depth_range_mm: tuple[float, float] = (500.0, 4500.0),
) -> tuple[SkeletonRecording | None, ValidationReport]:
    path = Path(path)
    issues: list[ValidationIssue] = []

    try:
        df = pd.read_csv(path)
    except Exception as exc:  # archivo ilegible / vacio
        _issue(issues, "error", "UNREADABLE", f"No se pudo leer el CSV: {exc}")
        return None, ValidationReport(ok=False, issues=issues)

    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        _issue(issues, "error", "MISSING_COLUMNS", f"Faltan columnas: {missing}")
        return None, ValidationReport(ok=False, n_rows=len(df), issues=issues)
    if df.empty:
        _issue(issues, "error", "EMPTY", "El CSV no contiene filas.")
        return None, ValidationReport(ok=False, issues=issues)

    numeric = list(REQUIRED_COLUMNS[:3]) + list(REQUIRED_COLUMNS[4:])
    bad = ~np.isfinite(df[numeric].apply(pd.to_numeric, errors="coerce").to_numpy(dtype=float))
    if bad.any():
        _issue(issues, "error", "NON_FINITE",
               f"{int(bad.any(axis=1).sum())} filas con valores vacios, NaN o no numericos.")
        return None, ValidationReport(ok=False, n_rows=len(df), issues=issues)

    n_bodies = df["body_id"].nunique()
    if n_bodies != 1:
        _issue(issues, "error", "MULTIPLE_BODIES",
               f"Se esperaba 1 cuerpo y hay {n_bodies}: {sorted(df['body_id'].unique())[:5]}.")

    if not df["joint_id"].between(0, N_JOINTS - 1).all():
        _issue(issues, "error", "JOINT_ID_RANGE", f"joint_id fuera de 0..{N_JOINTS - 1}.")
    else:
        expected = df["joint_id"].map(dict(enumerate(JOINT_NAMES)))
        mism = (expected != df["joint_name"].str.strip().str.lower()).sum()
        if mism:
            _issue(issues, "error", "JOINT_NAME_MISMATCH",
                   f"{int(mism)} filas con joint_name distinto al esperado para su joint_id.")

    conf_bad = ~df["confidence"].between(CONFIDENCE_MIN, CONFIDENCE_MAX)
    if conf_bad.any():
        _issue(issues, "error", "CONFIDENCE_RANGE",
               f"{int(conf_bad.sum())} filas con confidence fuera de {CONFIDENCE_MIN}..{CONFIDENCE_MAX}.")

    counts = df.groupby("frame")["joint_id"].agg(["count", "nunique"])
    incomplete = counts[(counts["count"] != N_JOINTS) | (counts["nunique"] != N_JOINTS)]
    if len(incomplete):
        _issue(issues, "error", "INCOMPLETE_FRAMES",
               f"{len(incomplete)} frames sin exactamente {N_JOINTS} articulaciones unicas "
               f"(ej.: {incomplete.index[:5].tolist()}).")

    frames_sorted = np.sort(df["frame"].unique())
    gaps = int((np.diff(frames_sorted) != 1).sum()) if len(frames_sorted) > 1 else 0
    if gaps:
        _issue(issues, "error", "FRAME_GAPS",
               f"{gaps} saltos en la numeracion de frames; el pipeline asume muestreo uniforme.")

    if any(i.severity == "error" for i in issues):
        return None, ValidationReport(
            ok=False, n_frames=len(frames_sorted), n_rows=len(df), issues=issues
        )

    # ---- Reestructuracion a formato ancho -------------------------------------------------
    df = df.sort_values(["frame", "joint_id"], kind="stable")
    n = len(frames_sorted)
    pos = df[["x_mm", "y_mm", "z_mm"]].to_numpy(float).reshape(n, N_JOINTS, 3)
    ori = df[["orientation_w", "orientation_x", "orientation_y", "orientation_z"]].to_numpy(
        float
    ).reshape(n, N_JOINTS, 4)
    conf = df["confidence"].to_numpy(np.int8).reshape(n, N_JOINTS)

    # ---- Advertencias (no bloqueantes) ----------------------------------------------------
    qn = np.linalg.norm(ori, axis=2)
    if np.abs(qn - 1).max() > 0.01:
        _issue(issues, "warning", "QUATERNION_NORM",
               f"Cuaterniones no unitarios (desviacion max {np.abs(qn - 1).max():.3f}).")
    pelvis_z = float(np.median(pos[:, 0, 2]))
    lo, hi = depth_range_mm
    if not lo <= pelvis_z <= hi:
        _issue(issues, "warning", "DEPTH_OUT_OF_RANGE",
               f"Profundidad mediana de la pelvis {pelvis_z:.0f} mm fuera de {lo:.0f}-{hi:.0f} mm.")
    if int(frames_sorted[0]) != 1:
        _issue(issues, "info", "FRAME_OFFSET", f"La numeracion inicia en {int(frames_sorted[0])}.")
    _issue(issues, "info", "NO_TIMESTAMP",
           "El CSV no incluye timestamp_usec: se asume fps constante de la configuracion "
           f"({fps:g} fps). Recomendado: exportar timestamp y datos de IMU.")
    if conf.max() < 3:
        _issue(issues, "info", "CONFIDENCE_MAX_OBSERVED",
               f"Confianza maxima observada: {int(conf.max())} (escala 0-3).")

    report = ValidationReport(ok=True, n_frames=n, n_rows=len(df), issues=issues)
    rec = SkeletonRecording(
        frames=frames_sorted.astype(int),
        positions=pos,
        orientations=ori,
        confidence=conf,
        fps=fps,
        source_file=path.name,
        sha256=sha256_file(path),
        report=report,
    )
    return rec, report
