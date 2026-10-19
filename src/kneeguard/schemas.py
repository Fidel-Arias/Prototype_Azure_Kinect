"""Contratos de datos (Pydantic) compartidos por ingesta, pipeline, BD y futura API."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

Severity = Literal["error", "warning", "info"]


class ValidationIssue(BaseModel):
    severity: Severity
    code: str
    message: str


class ValidationReport(BaseModel):
    ok: bool
    n_frames: int = 0
    n_rows: int = 0
    issues: list[ValidationIssue] = Field(default_factory=list)

    @property
    def errors(self) -> list[ValidationIssue]:
        return [i for i in self.issues if i.severity == "error"]


class CaptureMeta(BaseModel):
    """Metadatos derivados del nombre de archivo P001_<ejercicio>_<vista>[_<n>]_v<toma>.csv"""
    participant_code: str
    exercise_slug: str
    view: Literal["frente", "lateral"]
    view_index: int = 1
    take: int = 1
    source_file: str
    sha256: str


class JointQuality(BaseModel):
    joint: str
    pct_invalid: float
    pct_low_confidence: float
    longest_gap_frames: int


class QualityReport(BaseModel):
    accepted: bool
    reasons: list[str] = Field(default_factory=list)
    pct_invalid_relevant: float
    pct_low_conf_relevant: float
    n_interpolated_samples: int
    n_unrecoverable_samples: int
    n_jump_warnings: int
    per_joint: list[JointQuality] = Field(default_factory=list)


class RepetitionFeatures(BaseModel):
    index: int
    frame_start: int
    frame_peak: int
    frame_end: int
    truncated: bool
    duration_s: float
    descent_s: float
    ascent_s: float
    reference_side: str
    knee_flexion_peak_deg: float
    knee_flexion_peak_left_deg: float | None = None
    knee_flexion_peak_right_deg: float | None = None
    knee_rom_deg: float
    lr_asymmetry_deg: float | None = None
    fppa_peak_left_deg: float | None = None
    fppa_peak_right_deg: float | None = None
    fppa_peak_deg: float | None = None
    medial_dev_peak_left_mm: float | None = None
    medial_dev_peak_right_mm: float | None = None
    trunk_inclination_max_deg: float
    pelvis_drop_mm: float
