import numpy as np
import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from kneeguard.config import load_catalog
from kneeguard.db import Base, make_session_factory, persist_analysis, seed_catalog
from kneeguard.db.models import Capture, ErrorRule, ExpertLabel, Pathology, Repetition
from kneeguard.db.session import get_engine
from kneeguard.pipeline import analyze_capture, save_outputs
from tests.conftest import synthetic_positions


# ------------------------------------------------------------------ pipeline extremo a extremo
def test_pipeline_recovers_ground_truth_frontal(write_csv):
    P, _ = synthetic_positions(n=482, amp=80.0, asym=6.0)       # izq 6 grados mas profunda
    a = analyze_capture(write_csv(P))
    assert a.accepted and a.exercise_code == "fort_gluteos_cuadriceps"
    assert len(a.repetitions) == 4 and not any(r.truncated for r in a.repetitions)
    r = a.repetitions[1]
    assert r.knee_flexion_peak_left_deg == pytest.approx(86.0, abs=1.5)
    assert r.knee_flexion_peak_right_deg == pytest.approx(80.0, abs=1.5)
    assert r.lr_asymmetry_deg == pytest.approx(6.0, abs=1.0)
    assert r.trunk_inclination_max_deg < 1.0
    # Los limites de la repeticion se fijan al cruzar el 10% de la amplitud (boundary_fraction), no en el
    # minimo exacto. Para flexion = A(1-cos)/2 con T=4 s: t10 = arccos(1-2*0.1)/(2*pi)*T = 0.41 s,
    # por lo que la bajada medida es T/2 - t10 = 1.59 s.
    t10 = np.arccos(1 - 2 * 0.10) / (2 * np.pi) * 4.0
    assert r.descent_s == pytest.approx(2.0 - t10, abs=0.1)


def test_pipeline_lateral_reports_only_near_leg(write_csv):
    P, _ = synthetic_positions(n=482, near="right")
    a = analyze_capture(write_csv(P, name="P001_Fortalecimiento_de_gluteos_y_cuadriceps_lateral_v1.csv"))
    r = a.repetitions[1]
    assert a.near_side == "right"
    assert r.knee_flexion_peak_right_deg is not None and r.knee_flexion_peak_left_deg is None
    assert r.lr_asymmetry_deg is None and r.fppa_peak_deg is None  # plano frontal no valido en lateral


def test_pipeline_rejects_poor_quality(write_csv, squat):
    conf = np.full((480, 32), 2)
    conf[::3, 19] = 0                                   # 33% de la rodilla izq invalida, huecos de 1 frame
    a = analyze_capture(write_csv(squat[0], conf=conf))
    assert not a.accepted and a.signals is None and a.quality.reasons


def test_pipeline_invalid_filename(write_csv, squat):
    a = analyze_capture(write_csv(squat[0], name="captura.csv"))
    assert not a.accepted and a.validation.errors[0].code == "FILENAME"


def test_outputs_written(write_csv, squat, tmp_path):
    a = analyze_capture(write_csv(squat[0]))
    paths = save_outputs(a, tmp_path / "out")
    assert paths["parquet"].exists() and paths["report"].exists()
    assert a.to_report()["config_sha256"] == a.config_sha256 and len(a.config_sha256) == 64


# ------------------------------------------------------------------ base de datos
@pytest.fixture
def db():
    engine = get_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with make_session_factory(engine)() as s:
        seed_catalog(s, load_catalog())
        yield s


def test_seed_is_idempotent_and_complete(db):
    n = seed_catalog(db, load_catalog())
    assert n == {"exercises": 10, "pathologies": 10, "error_rules": 6}
    pat = db.get(Pathology, "tendinopatia_rotuliana")
    assert pat.in_beta and {e.code for e in pat.exercises} == {"fort_gluteos_cuadriceps", "propiocepcion_mmii"}
    # propiocepcion es N:M: la comparten 9 patologias
    from kneeguard.db.models import ExerciseProtocol
    assert len(db.get(ExerciseProtocol, "propiocepcion_mmii").pathologies) == 9


def test_thresholds_are_null_until_validated(db):
    rules = db.scalars(select(ErrorRule)).all()
    assert all(r.threshold is None and r.status == "pendiente_validacion" for r in rules)


def test_persist_is_idempotent_by_hash(db, write_csv, squat):
    a = analyze_capture(write_csv(squat[0]))
    c1 = persist_analysis(db, a, pathology_code="tendinopatia_rotuliana")
    c2 = persist_analysis(db, a)
    assert c1.id == c2.id and db.scalar(select(Capture.id).where(Capture.id == c1.id)) is not None
    assert c1.status == "accepted" and c1.fps == 30.0
    assert len(db.scalars(select(Repetition)).all()) == len(a.repetitions)


def test_rejected_capture_is_traceable(db, write_csv, squat):
    conf = np.full((480, 32), 2)
    conf[::3, 19] = 0
    cap = persist_analysis(db, analyze_capture(write_csv(squat[0], conf=conf)))
    assert cap.status == "rejected" and cap.rejection_reasons


def test_expert_label_unique_per_evaluator(db, write_csv, squat):
    persist_analysis(db, analyze_capture(write_csv(squat[0])))
    rep = db.scalars(select(Repetition)).first()
    db.add(ExpertLabel(repetition_id=rep.id, evaluator_code="F01", label="correcto"))
    db.commit()
    db.add(ExpertLabel(repetition_id=rep.id, evaluator_code="F01", label="incorrecto"))
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()


def test_foreign_keys_enforced(db):
    from kneeguard.db.models import SessionRecord
    db.add(SessionRecord(participant_code="P999", exercise_code=None))
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()


def test_catalog_rejects_unknown_exercise(tmp_path):
    bad = tmp_path / "exercises.yaml"
    bad.write_text("exercises: [{code: a, name: A}]\n"
                   "pathologies: [{code: p, name: P, exercises: [zzz]}]\nerror_rules: {}\n")
    with pytest.raises(ValueError, match="no definidos"):
        load_catalog(str(bad))
