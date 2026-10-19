"""Figura de verificacion (evidencia OE1): flexion de rodilla, repeticiones, valgo y tronco por captura.
Uso: python scripts/make_figure.py data/raw data/reports/eda_p001.png"""
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from kneeguard.pipeline import analyze_capture

src, dst = Path(sys.argv[1]), Path(sys.argv[2])
files = sorted(src.glob("*.csv"))
fig, axes = plt.subplots(len(files), 3, figsize=(16, 3.1 * len(files)), sharex="col")
for row, f in zip(axes, files, strict=True):
    a = analyze_capture(f)
    s = a.signals
    title = f"{a.meta.view} (n={a.meta.view_index}, v{a.meta.take})" + (f" | cercana: {a.near_side}" if a.near_side else "")
    ax = row[0]
    ax.plot(s.t_s, s.knee_flex_left_deg, label="izq", lw=1.2)
    ax.plot(s.t_s, s.knee_flex_right_deg, label="der", lw=1.2)
    ax.plot(s.t_s, s.reference_deg, "k--", lw=0.9, label=f"referencia ({a.repetitions[0].reference_side})")
    for r in a.repetitions:
        t0, t1 = s.t_s[s.frame == r.frame_start].iloc[0], s.t_s[s.frame == r.frame_end].iloc[0]
        ax.axvspan(t0, t1, alpha=0.12, color="red" if r.truncated else "green")
        tp = s.t_s[s.frame == r.frame_peak].iloc[0]
        ax.plot(tp, r.knee_flexion_peak_deg, "v", color="k")
    ax.set_title(title, fontsize=10); ax.set_ylabel("Flexion rodilla (deg)"); ax.legend(fontsize=7, loc="upper right")
    row[1].plot(s.t_s, s.medial_dev_left_mm, label="izq"); row[1].plot(s.t_s, s.medial_dev_right_mm, label="der")
    row[1].axhline(0, color="gray", lw=0.6); row[1].set_ylabel("Desv. medial (mm)")
    row[1].set_title("Valgo (+ = rodilla medial)" + ("  [solo valido en vista frontal]" if a.meta.view == "lateral" else ""), fontsize=9)
    row[2].plot(s.t_s, s.trunk_inclination_deg, color="purple", label="tronco"); row[2].set_ylabel("Tronco (deg)")
    ax2 = row[2].twinx(); ax2.plot(s.t_s, s.pelvis_height_mm, color="orange", lw=1); ax2.set_ylabel("Altura pelvis (mm)")
    row[2].set_title("Inclinacion de tronco y altura de pelvis", fontsize=9)
for ax in axes[-1]: ax.set_xlabel("t (s)")
fig.suptitle("P001 - verde: repeticion completa, rojo: truncada (toca el borde de la captura)", y=1.0)
fig.tight_layout(); fig.savefig(dst, dpi=110)
print("guardada", dst)
