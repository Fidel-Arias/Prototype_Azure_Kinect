"""Cinematica articular a partir de coordenadas 3D (mm).

Convencion del sensor Azure Kinect: x derecha, y ABAJO, z hacia adelante (profundidad).
Tras `to_vertical_frame` la vertical "arriba" es (0, -1, 0).
"""
from __future__ import annotations

import numpy as np

from ..constants import CHEST, LEG, NECK, PELVIS  # noqa: F401  (CHEST se reexporta para uso futuro)

UP_WORLD = np.array([0.0, -1.0, 0.0])


def unit(v: np.ndarray) -> np.ndarray:
    n = np.linalg.norm(v, axis=-1, keepdims=True)
    return v / np.where(n == 0, 1.0, n)


def angle_deg(u: np.ndarray, v: np.ndarray) -> np.ndarray:
    cos = np.sum(unit(u) * unit(v), axis=-1)
    return np.degrees(np.arccos(np.clip(cos, -1.0, 1.0)))


# ---------------------------------------------------------------------------------------------
# Rodilla (plano sagital): flexion = 180 - angulo interno cadera-rodilla-tobillo (Galvez Meza, 2015)
# ---------------------------------------------------------------------------------------------
def knee_flexion_deg(P: np.ndarray, side: str) -> np.ndarray:
    hip, knee, ankle = LEG[side]
    return 180.0 - angle_deg(P[:, hip] - P[:, knee], P[:, ankle] - P[:, knee])


def detect_near_side(P: np.ndarray) -> str:
    """Pierna mas cercana al sensor (menor z media de cadera, rodilla y tobillo). Util en vista lateral,
    donde la pierna lejana queda ocluida por la cercana."""
    zs = {s: float(np.nanmean(P[:, list(ids), 2])) for s, ids in LEG.items()}
    return min(zs, key=zs.get)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------------------------
# Vertical de referencia
# ---------------------------------------------------------------------------------------------
def standing_mask(flexion_deg: np.ndarray, percentile: float) -> np.ndarray:
    """Frames de postura erguida: flexion de rodilla en el percentil inferior (la flexion 3D es
    invariante a rotaciones, por lo que se puede calcular ANTES de conocer la vertical)."""
    return flexion_deg <= np.percentile(flexion_deg, percentile)


def estimate_up_vector(P: np.ndarray, method: str, mask: np.ndarray | None = None) -> np.ndarray:
    """'camera_y': asume el eje de la camara. 'standing_calibration': usa el tronco (pelvis->cuello)
    promedio de los frames erguidos (`mask`) como vertical. Sustituible por la gravedad de la IMU
    cuando se exporte."""
    if method == "camera_y":
        return UP_WORLD.copy()
    sel = slice(None) if mask is None else mask
    trunk = np.nanmean(P[sel, NECK] - P[sel, PELVIS], axis=0)
    return unit(trunk)


def _rotation_aligning(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    a, b = unit(a), unit(b)
    v = np.cross(a, b)
    c = float(np.dot(a, b))
    if np.linalg.norm(v) < 1e-12:
        return np.eye(3) if c > 0 else -np.eye(3)  # (caso antiparalelo no esperado)
    vx = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + vx + vx @ vx * (1.0 / (1.0 + c))


def to_vertical_frame(P: np.ndarray, up: np.ndarray) -> np.ndarray:
    """Rota las coordenadas para que `up` coincida con (0,-1,0)."""
    R = _rotation_aligning(up, UP_WORLD)
    return np.einsum("ij,nkj->nki", R, P)


def trunk_inclination_deg(Pw: np.ndarray) -> np.ndarray:
    """Angulo entre el tronco (pelvis->cuello) y la vertical. Referenciado a la postura inicial."""
    return angle_deg(Pw[:, NECK] - Pw[:, PELVIS], np.broadcast_to(UP_WORLD, (Pw.shape[0], 3)))


def pelvis_height_mm(Pw: np.ndarray) -> np.ndarray:
    return -Pw[:, PELVIS, 1]


# ---------------------------------------------------------------------------------------------
# Plano frontal: desviacion medial de la rodilla (valgo) y FPPA
# ---------------------------------------------------------------------------------------------
def mediolateral_axis(Pw: np.ndarray) -> np.ndarray:
    """Eje horizontal derecha->izquierda del paciente (de la linea de caderas), independiente de la vista."""
    lh, rh = LEG["left"][0], LEG["right"][0]
    d = np.nanmean(Pw[:, lh] - Pw[:, rh], axis=0)
    d[1] = 0.0
    if np.linalg.norm(d) < 1e-6:
        raise ValueError("No se pudo estimar el eje mediolateral (caderas coincidentes).")
    return unit(d)


def medial_deviation_mm(Pw: np.ndarray, side: str, ml: np.ndarray) -> np.ndarray:
    """Distancia (mm) de la rodilla a la recta cadera-tobillo, medida en el eje mediolateral a la altura
    de la rodilla. POSITIVO = rodilla medial a la recta (tendencia al valgo)."""
    hip, knee, ankle = LEG[side]
    vh, vk, va = (-Pw[:, i, 1] for i in (hip, knee, ankle))
    t = (vk - vh) / np.where(np.abs(va - vh) < 1e-6, 1e-6, va - vh)
    line = Pw[:, hip] + t[:, None] * (Pw[:, ankle] - Pw[:, hip])
    ml_comp = np.sum((Pw[:, knee] - line) * ml, axis=1)
    return -ml_comp if side == "left" else ml_comp


def fppa_deg(Pw: np.ndarray, side: str, ml: np.ndarray) -> np.ndarray:
    """Angulo de proyeccion en el plano frontal (FPPA): desviacion respecto a 180 de la rodilla proyectada
    en el plano (eje mediolateral, vertical). POSITIVO = valgo."""
    hip, knee, ankle = LEG[side]

    def proj(i: int) -> np.ndarray:
        return np.stack([Pw[:, i] @ ml, Pw[:, i] @ UP_WORLD], axis=1)

    k = proj(knee)
    interior = angle_deg(proj(hip) - k, proj(ankle) - k)
    dev = 180.0 - interior
    sign = np.where(medial_deviation_mm(Pw, side, ml) >= 0, 1.0, -1.0)
    return sign * dev
