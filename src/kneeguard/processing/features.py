"""Caracteristicas cinematicas por repeticion (insumo del motor de reglas y de los modelos de ML)."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..schemas import RepetitionFeatures
from .segmentation import RepetitionBounds


def _r(x: float | None, nd: int = 2) -> float | None:
    return None if x is None or not np.isfinite(x) else round(float(x), nd)


def extract_repetition_features(
    reps: list[RepetitionBounds],
    sig: pd.DataFrame,
    *,
    fps: float,
    view: str,
    near_side: str | None,
    reference_side: str,
    pelvis_baseline_mm: float,
) -> list[RepetitionFeatures]:
    """`sig` debe contener: reference_deg, knee_flex_left_deg, knee_flex_right_deg, medial_dev_*_mm,
    fppa_*_deg, trunk_inclination_deg, pelvis_height_mm.
    En vista lateral solo se reporta la pierna cercana y NO se calculan medidas del plano frontal
    (la pierna lejana esta ocluida y la proyeccion frontal no es fiable)."""
    out: list[RepetitionFeatures] = []
    frontal = view == "frente"
    for r in reps:
        w = sig.iloc[r.start : r.end + 1]
        ref = w["reference_deg"].to_numpy()
        fl = w["knee_flex_left_deg"].to_numpy()
        fr = w["knee_flex_right_deg"].to_numpy()

        peak_l = float(fl.max()) if frontal or near_side == "left" else None
        peak_r = float(fr.max()) if frontal or near_side == "right" else None
        feats = dict(
            index=r.index, frame_start=int(sig["frame"].iloc[r.start]),
            frame_peak=int(sig["frame"].iloc[r.peak]), frame_end=int(sig["frame"].iloc[r.end]),
            truncated=r.truncated,
            duration_s=_r((r.end - r.start) / fps), descent_s=_r((r.peak - r.start) / fps),
            ascent_s=_r((r.end - r.peak) / fps), reference_side=reference_side,
            knee_flexion_peak_deg=_r(ref.max()), knee_flexion_peak_left_deg=_r(peak_l),
            knee_flexion_peak_right_deg=_r(peak_r), knee_rom_deg=_r(ref.max() - ref.min()),
            trunk_inclination_max_deg=_r(w["trunk_inclination_deg"].max()),
            pelvis_drop_mm=_r(pelvis_baseline_mm - w["pelvis_height_mm"].min(), 1),
        )
        if frontal:
            fp_l, fp_r = w["fppa_left_deg"].max(), w["fppa_right_deg"].max()
            feats.update(
                lr_asymmetry_deg=_r(abs(peak_l - peak_r)),
                fppa_peak_left_deg=_r(fp_l), fppa_peak_right_deg=_r(fp_r),
                fppa_peak_deg=_r(max(fp_l, fp_r)),
                medial_dev_peak_left_mm=_r(w["medial_dev_left_mm"].max(), 1),
                medial_dev_peak_right_mm=_r(w["medial_dev_right_mm"].max(), 1),
            )
        out.append(RepetitionFeatures(**feats))
    return out
