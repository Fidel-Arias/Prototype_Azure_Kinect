"""Filtro pasa-bajos Butterworth.

- Offline (analisis de CSV): fase cero con filtfilt (sin retardo).
- Tiempo real (Paso 4): `causal=True` introduce retardo de grupo; ese retardo debe sumarse a la
  latencia medida (OE4).
"""
from __future__ import annotations

import numpy as np
from scipy.signal import butter, filtfilt, lfilter


def lowpass(
    x: np.ndarray, fs: float, cutoff_hz: float, order: int = 2, *, causal: bool = False, axis: int = 0
) -> np.ndarray:
    nyq = fs / 2
    if not 0 < cutoff_hz < nyq:
        raise ValueError(f"cutoff_hz debe estar en (0, {nyq}); recibido {cutoff_hz}")
    b, a = butter(order, cutoff_hz / nyq)
    if causal:
        return lfilter(b, a, x, axis=axis)
    return filtfilt(b, a, x, axis=axis)
