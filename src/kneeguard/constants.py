"""Constantes del sensor Azure Kinect Body Tracking (32 articulaciones)."""
from __future__ import annotations

# Orden y nombres EXACTOS tal como aparecen en los CSV del proyecto.
JOINT_NAMES: tuple[str, ...] = (
    "pelvis", "spine - navel", "spine - chest", "neck",
    "left clavicle", "left shoulder", "left elbow", "left wrist", "left hand",
    "left handtip", "left thumb",
    "right clavicle", "right shoulder", "right elbow", "right wrist", "right hand",
    "right handtip", "right thumb",
    "left hip", "left knee", "left ankle", "left foot",
    "right hip", "right knee", "right ankle", "right foot",
    "head", "nose", "left eye", "left ear", "right eye", "right ear",
)
N_JOINTS = len(JOINT_NAMES)  # 32
JOINT_ID: dict[str, int] = {name: i for i, name in enumerate(JOINT_NAMES)}

REQUIRED_COLUMNS: tuple[str, ...] = (
    "frame", "body_id", "joint_id", "joint_name",
    "x_mm", "y_mm", "z_mm",
    "orientation_w", "orientation_x", "orientation_y", "orientation_z",
    "confidence",
)

# Confianza Azure Kinect Body Tracking: 0 ninguna, 1 baja, 2 media, 3 alta.
CONFIDENCE_MIN, CONFIDENCE_MAX = 0, 3

# Ternas (cadera, rodilla, tobillo) por lado
LEG: dict[str, tuple[int, int, int]] = {
    "left": (JOINT_ID["left hip"], JOINT_ID["left knee"], JOINT_ID["left ankle"]),
    "right": (JOINT_ID["right hip"], JOINT_ID["right knee"], JOINT_ID["right ankle"]),
}
PELVIS, NAVEL, CHEST, NECK = (JOINT_ID[n] for n in ("pelvis", "spine - navel", "spine - chest", "neck"))
