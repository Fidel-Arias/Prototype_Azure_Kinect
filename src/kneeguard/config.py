"""Carga y validacion tipada de la configuracion (YAML versionado)."""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field

REPO_ROOT = Path(__file__).resolve().parents[2]


def config_dir() -> Path:
    return Path(os.environ.get("KNEEGUARD_CONFIG_DIR", REPO_ROOT / "config"))


class SensorCfg(BaseModel):
    name: str
    fps: float = Field(gt=0)
    n_joints: int = 32
    confidence_scale: dict[int, str] = {}


class QualityCfg(BaseModel):
    min_valid_confidence: int = Field(ge=0, le=3)
    max_gap_frames: int = Field(ge=0)
    max_invalid_pct: float = Field(ge=0, le=100)
    max_jump_mm_per_frame: float = Field(gt=0)


class FilteringCfg(BaseModel):
    cutoff_hz: float = Field(gt=0)
    order: int = Field(ge=1, le=6)


class VerticalityCfg(BaseModel):
    method: Literal["standing_calibration", "camera_y"] = "standing_calibration"
    standing_percentile: float = Field(default=10.0, gt=0, le=50)


class SegmentationCfg(BaseModel):
    reference: Literal["auto", "left", "right", "mean"] = "auto"
    min_prominence_deg: float = Field(gt=0)
    min_distance_s: float = Field(gt=0)
    boundary_fraction: float = Field(gt=0, lt=1)


class ProcessingConfig(BaseModel):
    sensor: SensorCfg
    relevant_joints: list[str]
    quality: QualityCfg
    filtering: FilteringCfg
    verticality: VerticalityCfg
    segmentation: SegmentationCfg


class ExerciseCfg(BaseModel):
    code: str
    name: str
    implemented: bool = False
    views: list[str] = []


class PathologyCfg(BaseModel):
    code: str
    name: str
    beta: bool = False
    exercises: list[str]


class ErrorRuleCfg(BaseModel):
    code: str
    name: str
    view: Literal["frente", "lateral", "ambas"]
    feature: str
    comparator: Literal["<", ">"]
    threshold: float | None = None
    status: Literal["pendiente_validacion", "provisional", "validado"] = "pendiente_validacion"


class Catalog(BaseModel):
    exercises: list[ExerciseCfg]
    pathologies: list[PathologyCfg]
    error_rules: dict[str, list[ErrorRuleCfg]]


def _read_yaml(path: Path) -> dict:
    with path.open(encoding="utf-8") as fh:
        return yaml.safe_load(fh)


@lru_cache(maxsize=4)
def load_processing_config(path: str | None = None) -> ProcessingConfig:
    p = Path(path) if path else config_dir() / "processing.yaml"
    return ProcessingConfig.model_validate(_read_yaml(p))


@lru_cache(maxsize=4)
def load_catalog(path: str | None = None) -> Catalog:
    p = Path(path) if path else config_dir() / "exercises.yaml"
    cat = Catalog.model_validate(_read_yaml(p))
    codes = {e.code for e in cat.exercises}
    for pat in cat.pathologies:
        missing = set(pat.exercises) - codes
        if missing:
            raise ValueError(f"Patologia {pat.code}: ejercicios no definidos {sorted(missing)}")
    for ex in cat.error_rules:
        if ex not in codes:
            raise ValueError(f"error_rules referencia ejercicio inexistente: {ex}")
    return cat
