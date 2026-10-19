"""Interpretacion del nombre de archivo de cada captura.

Convencion observada en el dataset:
    P001_Fortalecimiento_de_gluteos_y_cuadriceps_frente_v1.csv
    P001_Fortalecimiento_de_gluteos_y_cuadriceps_lateral_2_v1.csv   (2da captura lateral)
"""
from __future__ import annotations

import re
import unicodedata
from pathlib import Path

from ..config import Catalog

_PATTERN = re.compile(
    r"^(?P<participant>P\d{3,})_(?P<exercise>.+?)_(?P<view>frente|lateral)"
    r"(?:_(?P<view_index>\d+))?_v(?P<take>\d+)$",
    re.IGNORECASE,
)


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")


def parse_capture_filename(path: str | Path) -> dict:
    """Devuelve participant_code, exercise_slug, view, view_index, take. Lanza ValueError si no coincide."""
    stem = Path(path).stem
    m = _PATTERN.match(stem)
    if not m:
        raise ValueError(
            f"Nombre no reconocido: '{stem}'. Esperado: P###_<ejercicio>_<frente|lateral>[_n]_v<toma>"
        )
    return {
        "participant_code": m["participant"].upper(),
        "exercise_slug": m["exercise"],
        "view": m["view"].lower(),
        "view_index": int(m["view_index"]) if m["view_index"] else 1,
        "take": int(m["take"]),
    }


def resolve_exercise_code(slug: str, catalog: Catalog) -> str | None:
    """Mapea el slug del archivo al codigo del catalogo (None si no existe)."""
    target = _norm(slug)
    for ex in catalog.exercises:
        if _norm(ex.name) == target or ex.code == target:
            return ex.code
    return None
