"""Verificacion sobre los CSV reales de P001 (se omite si no estan en data/raw)."""
import pytest

from kneeguard.pipeline import analyze_capture
from tests.conftest import REAL_DIR

FILES = sorted(REAL_DIR.glob("P001_*.csv"))
pytestmark = [pytest.mark.realdata, pytest.mark.skipif(len(FILES) < 4, reason="CSV reales no presentes")]


@pytest.fixture(scope="module")
def analyses():
    return {f.stem.split("cuadriceps_")[1]: analyze_capture(f) for f in FILES}


def test_all_four_captures_accepted(analyses):
    assert set(analyses) == {"frente_v1", "frente_v2", "lateral_v1", "lateral_2_v1"}
    assert all(a.accepted for a in analyses.values())
    assert all(a.validation.n_frames in (452, 453) and a.meta.sha256 for a in analyses.values())


def test_near_side_matches_visual_inspection(analyses):
    assert analyses["lateral_v1"].near_side == "right"
    assert analyses["lateral_2_v1"].near_side == "left"
    assert analyses["frente_v1"].near_side is None


def test_three_to_four_repetitions_and_edges_truncated(analyses):
    for a in analyses.values():
        assert 3 <= len(a.repetitions) <= 4
        assert a.repetitions[0].truncated            # la grabacion inicia con el movimiento en curso
        assert any(not r.truncated for r in a.repetitions)


def test_peak_flexion_is_physiological(analyses):
    for a in analyses.values():
        for r in a.repetitions:
            assert 55 < r.knee_flexion_peak_deg < 100
            assert 2.0 < r.duration_s < 5.0
            assert 0 <= r.trunk_inclination_max_deg < 60


def test_frontal_left_right_symmetry(analyses):
    for key in ("frente_v1", "frente_v2"):
        for r in analyses[key].repetitions:
            assert r.lr_asymmetry_deg < 5.0
