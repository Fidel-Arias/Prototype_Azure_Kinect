"""Generador de esqueletos sinteticos con geometria conocida (verdad de terreno para las pruebas)."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from kneeguard.constants import JOINT_ID, JOINT_NAMES, LEG

FPS = 30.0


def synthetic_positions(n=480, amp=80.0, period_s=4.0, near=None, asym=0.0, thigh=400.0, shank=400.0):
    """Sentadilla en el plano sagital. flexion(t) = amp*(1-cos)/2 -> empieza y termina erguido.
    Coordenadas del sensor: x derecha, y ABAJO, z profundidad. Adelante del paciente = -z."""
    t = np.arange(n) / FPS
    theta = amp * (1 - np.cos(2 * np.pi * t / period_s)) / 2
    P = np.zeros((n, 32, 3))
    P[:, :, 2] = 2000.0
    P[:, JOINT_ID["pelvis"]] = (0, -300, 2000)
    P[:, JOINT_ID["spine - navel"]] = (0, -400, 2000)
    P[:, JOINT_ID["spine - chest"]] = (0, -600, 2000)
    P[:, JOINT_ID["neck"]] = (0, -800, 2000)
    for side, sx in (("left", 90.0), ("right", -90.0)):
        hip, knee, ankle = LEG[side]
        th = theta + (asym if side == "left" else 0.0)
        hp = np.array([sx, -300.0, 2000.0 - (100.0 if near == side else 0.0)])
        d1 = np.stack([np.zeros(n), np.cos(np.radians(th) / 2), -np.sin(np.radians(th) / 2)], axis=1)
        d2 = np.stack([np.zeros(n), np.cos(np.radians(th) / 2), np.sin(np.radians(th) / 2)], axis=1)
        P[:, hip] = hp
        P[:, knee] = hp + thigh * d1
        P[:, ankle] = P[:, knee] + shank * d2
        foot = JOINT_ID[f"{side} foot"]
        P[:, foot] = P[:, ankle] + np.array([0, 0, -150.0])
    return P, theta


def to_long_df(P, conf=None, body_id=1):
    n = P.shape[0]
    conf = np.full((n, 32), 2) if conf is None else conf
    rows = []
    for f in range(n):
        for j in range(32):
            rows.append((f + 1, body_id, j, JOINT_NAMES[j], *P[f, j], 1.0, 0.0, 0.0, 0.0, int(conf[f, j])))
    return pd.DataFrame(rows, columns=[
        "frame", "body_id", "joint_id", "joint_name", "x_mm", "y_mm", "z_mm",
        "orientation_w", "orientation_x", "orientation_y", "orientation_z", "confidence"])


@pytest.fixture
def write_csv(tmp_path):
    def _write(P, name="P001_Fortalecimiento_de_gluteos_y_cuadriceps_frente_v1.csv", conf=None, mutate=None):
        df = to_long_df(P, conf)
        if mutate:
            df = mutate(df)
        path = tmp_path / name
        df.to_csv(path, index=False)
        return path
    return _write


@pytest.fixture
def squat():
    return synthetic_positions()


REAL_DIR = Path(__file__).resolve().parents[1] / "data" / "raw"
