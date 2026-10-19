import numpy as np
import pytest

from kneeguard.config import SegmentationCfg, load_processing_config
from kneeguard.constants import JOINT_ID, LEG
from kneeguard.ingestion import read_skeleton_csv
from kneeguard.processing import (
    assess_and_clean,
    detect_near_side,
    estimate_up_vector,
    knee_flexion_deg,
    lowpass,
    medial_deviation_mm,
    mediolateral_axis,
    segment_repetitions,
    to_vertical_frame,
    trunk_inclination_deg,
)
from tests.conftest import FPS, synthetic_positions


# ------------------------------------------------------------------ cinematica
def _leg_points(hip, knee, ankle, side="left"):
    P = np.zeros((1, 32, 3))
    h, k, a = LEG[side]
    P[0, h], P[0, k], P[0, a] = hip, knee, ankle
    return P


def test_knee_flexion_right_angle():
    P = _leg_points((0, 0, 0), (0, 400, 0), (400, 400, 0))
    assert knee_flexion_deg(P, "left")[0] == pytest.approx(90.0)


def test_knee_flexion_straight_leg_is_zero():
    P = _leg_points((0, 0, 0), (0, 400, 0), (0, 800, 0))
    assert knee_flexion_deg(P, "left")[0] == pytest.approx(0.0, abs=1e-6)


def test_flexion_recovers_synthetic_truth():
    P, theta = synthetic_positions(amp=75.0)
    assert np.allclose(knee_flexion_deg(P, "left"), theta, atol=1e-6)
    assert np.allclose(knee_flexion_deg(P, "right"), theta, atol=1e-6)


def test_near_side_uses_smaller_depth():
    assert detect_near_side(synthetic_positions(near="left")[0]) == "left"
    assert detect_near_side(synthetic_positions(near="right")[0]) == "right"


def test_vertical_calibration_removes_camera_tilt():
    P, _ = synthetic_positions()
    ang = np.radians(30)  # camara inclinada 30 grados alrededor del eje x
    R = np.array([[1, 0, 0], [0, np.cos(ang), -np.sin(ang)], [0, np.sin(ang), np.cos(ang)]])
    Pt = np.einsum("ij,nkj->nki", R, P)
    raw = trunk_inclination_deg(Pt)
    assert raw.mean() == pytest.approx(30.0, abs=0.1)           # sin calibrar: sesgo de 30 grados
    up = estimate_up_vector(Pt, "standing_calibration")
    assert trunk_inclination_deg(to_vertical_frame(Pt, up)).max() < 0.1


def test_medial_deviation_sign_is_symmetric_and_positive_for_valgus():
    P, _ = synthetic_positions(amp=0.0)
    for side, sign_medial in (("left", -1), ("right", +1)):  # medial: izq -> hacia -x, der -> hacia +x
        _, knee, _ = LEG[side]
        P[:, knee, 0] += sign_medial * 40.0
    ml = mediolateral_axis(P)
    assert np.allclose(medial_deviation_mm(P, "left", ml), 40.0, atol=1e-6)
    assert np.allclose(medial_deviation_mm(P, "right", ml), 40.0, atol=1e-6)


# ------------------------------------------------------------------ filtro
def test_lowpass_reduces_noise_and_keeps_signal():
    t = np.arange(0, 10, 1 / FPS)
    clean = np.sin(2 * np.pi * 0.25 * t)
    noisy = clean + np.random.default_rng(0).normal(0, 0.2, t.size)
    f = lowpass(noisy, FPS, 6.0, 2)
    assert np.std(f - clean) < np.std(noisy - clean) * 0.6


def test_causal_filter_introduces_delay():
    t = np.arange(0, 10, 1 / FPS)
    x = np.sin(2 * np.pi * 0.5 * t)
    zero = lowpass(x, FPS, 3.0, 2, causal=False)
    causal = lowpass(x, FPS, 3.0, 2, causal=True)
    lag = np.argmax(np.correlate(causal, zero, "full")) - (len(x) - 1)
    assert lag > 0


def test_lowpass_rejects_invalid_cutoff():
    with pytest.raises(ValueError):
        lowpass(np.zeros(100), FPS, 20.0)


# ------------------------------------------------------------------ segmentacion
CFG_SEG = SegmentationCfg(reference="auto", min_prominence_deg=15, min_distance_s=1.5, boundary_fraction=0.1)


def test_segment_four_complete_repetitions():
    _, theta = synthetic_positions(n=480 + 2, period_s=4.0)  # 4 ciclos completos + 2 frames
    reps = segment_repetitions(theta, FPS, CFG_SEG)
    assert len(reps) == 4
    assert [r.truncated for r in reps] == [False] * 4
    for k, r in enumerate(reps):
        assert abs(r.peak - (60 + 120 * k)) <= 1  # pico a mitad de cada ciclo de 120 frames


def test_segment_flags_truncated_when_capture_starts_mid_movement():
    _, theta = synthetic_positions(n=480)
    reps = segment_repetitions(theta[30:], FPS, CFG_SEG)  # recorta el primer segundo
    assert reps[0].truncated


def test_segment_ignores_small_oscillations():
    t = np.arange(0, 10, 1 / FPS)
    assert segment_repetitions(5 * np.sin(2 * np.pi * 0.5 * t), FPS, CFG_SEG) == []


# ------------------------------------------------------------------ calidad
@pytest.fixture
def cfg():
    return load_processing_config()


def _rec(write_csv, P, conf):
    rec, _ = read_skeleton_csv(write_csv(P, conf=conf))
    return rec


def test_short_gap_is_interpolated(write_csv, squat, cfg):
    conf = np.full((480, 32), 2)
    conf[100:104, JOINT_ID["left knee"]] = 0
    clean, q = assess_and_clean(_rec(write_csv, squat[0], conf), cfg)
    assert q.accepted and q.n_interpolated_samples == 4
    assert np.allclose(clean[100:104, JOINT_ID["left knee"]], squat[0][100:104, JOINT_ID["left knee"]], atol=5.0)


def test_long_gap_is_rejected(write_csv, squat, cfg):
    conf = np.full((480, 32), 2)
    conf[100:120, JOINT_ID["left knee"]] = 0
    _, q = assess_and_clean(_rec(write_csv, squat[0], conf), cfg)
    assert not q.accepted and q.n_unrecoverable_samples == 20


def test_low_confidence_outside_relevant_joints_is_ignored(write_csv, squat, cfg):
    conf = np.full((480, 32), 2)
    conf[:, JOINT_ID["left hand"]] = 0       # articulacion irrelevante para rodilla
    _, q = assess_and_clean(_rec(write_csv, squat[0], conf), cfg)
    assert q.accepted and q.pct_invalid_relevant == 0.0
