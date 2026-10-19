import numpy as np
import pytest

from kneeguard.config import load_catalog
from kneeguard.ingestion import parse_capture_filename, read_skeleton_csv, resolve_exercise_code


def test_filename_frontal():
    m = parse_capture_filename("P001_Fortalecimiento_de_gluteos_y_cuadriceps_frente_v2.csv")
    assert (m["participant_code"], m["view"], m["view_index"], m["take"]) == ("P001", "frente", 1, 2)


def test_filename_lateral_second_capture():
    m = parse_capture_filename("P001_Fortalecimiento_de_gluteos_y_cuadriceps_lateral_2_v1.csv")
    assert (m["view"], m["view_index"], m["take"]) == ("lateral", 2, 1)


def test_filename_invalid():
    with pytest.raises(ValueError):
        parse_capture_filename("captura_final.csv")


def test_resolve_exercise_code():
    cat = load_catalog()
    assert resolve_exercise_code("Fortalecimiento_de_gluteos_y_cuadriceps", cat) == "fort_gluteos_cuadriceps"
    assert resolve_exercise_code("Yoga_avanzado", cat) is None


def test_valid_csv_shapes(write_csv, squat):
    rec, rep = read_skeleton_csv(write_csv(squat[0]))
    assert rep.ok and rec is not None
    assert rec.positions.shape == (480, 32, 3) and rec.confidence.shape == (480, 32)
    assert np.allclose(rec.positions, squat[0])
    assert len(rec.sha256) == 64


def test_missing_column(write_csv, squat):
    rec, rep = read_skeleton_csv(write_csv(squat[0], mutate=lambda d: d.drop(columns=["z_mm"])))
    assert rec is None and rep.errors[0].code == "MISSING_COLUMNS"


def test_incomplete_frame(write_csv, squat):
    rec, rep = read_skeleton_csv(write_csv(squat[0], mutate=lambda d: d.iloc[:-5]))
    assert rec is None and "INCOMPLETE_FRAMES" in [e.code for e in rep.errors]


def test_multiple_bodies(write_csv, squat):
    def mut(d):
        d.loc[d.frame > 10, "body_id"] = 2
        return d
    rec, rep = read_skeleton_csv(write_csv(squat[0], mutate=mut))
    assert rec is None and "MULTIPLE_BODIES" in [e.code for e in rep.errors]


def test_frame_gap(write_csv, squat):
    rec, rep = read_skeleton_csv(write_csv(squat[0], mutate=lambda d: d[d.frame != 100]))
    assert rec is None and "FRAME_GAPS" in [e.code for e in rep.errors]


def test_confidence_out_of_range(write_csv, squat):
    def mut(d):
        d.loc[0, "confidence"] = 7
        return d
    rec, rep = read_skeleton_csv(write_csv(squat[0], mutate=mut))
    assert rec is None and "CONFIDENCE_RANGE" in [e.code for e in rep.errors]


def test_nan_values(write_csv, squat):
    def mut(d):
        d.loc[3, "x_mm"] = np.nan
        return d
    rec, rep = read_skeleton_csv(write_csv(squat[0], mutate=mut))
    assert rec is None and rep.errors[0].code == "NON_FINITE"


def test_joint_name_mismatch(write_csv, squat):
    def mut(d):
        d.loc[d.joint_id == 19, "joint_name"] = "right knee"
        return d
    rec, rep = read_skeleton_csv(write_csv(squat[0], mutate=mut))
    assert rec is None and "JOINT_NAME_MISMATCH" in [e.code for e in rep.errors]


def test_unreadable_file(tmp_path):
    bad = tmp_path / "vacio.csv"
    bad.write_text("")
    rec, rep = read_skeleton_csv(bad)
    assert rec is None and not rep.ok
