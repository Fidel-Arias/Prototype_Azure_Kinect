"""Segmentacion de repeticiones por picos de flexion de rodilla (SciPy `find_peaks`)."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.signal import find_peaks

from ..config import SegmentationCfg


@dataclass(frozen=True)
class RepetitionBounds:
    index: int
    start: int
    peak: int
    end: int
    truncated: bool  # True si la repeticion toca el borde de la captura sin completar el ciclo


def segment_repetitions(signal: np.ndarray, fps: float, cfg: SegmentationCfg) -> list[RepetitionBounds]:
    s = np.asarray(signal, dtype=float)
    peaks, _ = find_peaks(
        s, prominence=cfg.min_prominence_deg, distance=max(1, int(cfg.min_distance_s * fps))
    )
    if len(peaks) == 0:
        return []
    baseline = float(np.percentile(s, 5))
    reps: list[RepetitionBounds] = []
    for k, p in enumerate(peaks):
        thr = baseline + cfg.boundary_fraction * (s[p] - baseline)
        lo = int(peaks[k - 1]) if k > 0 else 0
        hi = int(peaks[k + 1]) if k < len(peaks) - 1 else len(s) - 1

        left = np.flatnonzero(s[lo:p] <= thr)
        trunc = False
        if left.size:
            start = lo + int(left[-1])
        else:
            start, trunc = lo, lo == 0
        right = np.flatnonzero(s[p:hi + 1] <= thr)
        if right.size:
            end = p + int(right[0])
        else:
            end, trunc = hi, trunc or hi == len(s) - 1
        reps.append(RepetitionBounds(k + 1, start, int(p), end, trunc))
    return reps
