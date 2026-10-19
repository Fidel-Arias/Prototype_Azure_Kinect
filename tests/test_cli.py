import json

import sqlalchemy as sa

from kneeguard.cli import main


def test_validate_ok_and_exit_code(write_csv, squat, capsys):
    assert main(["validate", str(write_csv(squat[0]))]) == 0
    assert "repeticiones=4" in capsys.readouterr().out


def test_validate_reports_failure(write_csv, squat, capsys):
    p = write_csv(squat[0], mutate=lambda d: d.drop(columns=["z_mm"]))
    assert main(["validate", str(p)]) == 1
    assert "MISSING_COLUMNS" in capsys.readouterr().out


def test_ingest_writes_parquet_json_and_db(write_csv, squat, tmp_path):
    db_url = f"sqlite:///{tmp_path / 't.db'}"
    out = tmp_path / "proc"
    assert main(["ingest", str(write_csv(squat[0])), "--db", db_url, "--out", str(out)]) == 0
    assert list(out.glob("*.parquet")) and list(out.glob("*.report.json"))
    rep = json.loads(next(out.glob("*.report.json")).read_text())
    assert rep["accepted"] and rep["n_repetitions"] == 4
    with sa.create_engine(db_url).connect() as c:
        assert c.execute(sa.text("select count(*) from repetitions")).scalar() == 4


def test_init_db_applies_migrations_and_seeds(tmp_path, capsys):
    db_url = f"sqlite:///{tmp_path / 'm.db'}"
    assert main(["init-db", "--db", db_url]) == 0
    assert "error_rules" in capsys.readouterr().out
    with sa.create_engine(db_url).connect() as c:
        assert c.execute(sa.text("select count(*) from pathologies")).scalar() == 10
