"""CLI: `kneeguard validate|ingest|init-db`."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .config import REPO_ROOT, load_catalog
from .db import get_engine, make_session_factory, persist_analysis, seed_catalog
from .db.models import Base
from .pipeline import analyze_capture, save_outputs


def _expand(paths: list[str]) -> list[Path]:
    out: list[Path] = []
    for p in map(Path, paths):
        out += sorted(p.glob("*.csv")) if p.is_dir() else [p]
    return out


def _summary(a) -> str:
    v = a.validation
    head = f"{'OK ' if a.accepted else 'RECHAZADA'} {a.meta.source_file if a.meta else '(invalido)'}"
    lines = [head]
    for i in v.issues:
        if i.severity != "info":
            lines.append(f"   [{i.severity.upper()}] {i.code}: {i.message}")
    if a.quality:
        q = a.quality
        lines.append(f"   calidad: {q.pct_invalid_relevant:.2f}% invalidas, {q.pct_low_conf_relevant:.2f}% "
                     f"confianza baja, {q.n_interpolated_samples} interpoladas, {q.n_jump_warnings} saltos")
        for r in q.reasons:
            lines.append(f"   motivo rechazo: {r}")
    if a.accepted:
        lines.append(f"   vista={a.meta.view} lado_cercano={a.near_side} repeticiones={len(a.repetitions)}")
        for r in a.repetitions:
            lines.append(f"     rep {r.index}: pico {r.knee_flexion_peak_deg:.1f} deg, dur {r.duration_s:.2f} s"
                         f"{' (truncada)' if r.truncated else ''}")
    for w in a.warnings:
        lines.append(f"   AVISO: {w}")
    return "\n".join(lines)


def cmd_validate(args) -> int:
    rc = 0
    for f in _expand(args.paths):
        a = analyze_capture(f)
        print(_summary(a))
        rc |= 0 if a.accepted else 1
    return rc


def cmd_ingest(args) -> int:
    out = Path(args.out)
    engine = get_engine(args.db)
    Base.metadata.create_all(engine)  # no-op si ya se aplico alembic
    Session = make_session_factory(engine)
    rc = 0
    with Session() as db:
        seed_catalog(db, load_catalog())
        for f in _expand(args.paths):
            a = analyze_capture(f)
            paths = save_outputs(a, out)
            persist_analysis(db, a, pathology_code=args.pathology,
                             processed_path=str(paths.get("parquet", "")) or None)
            print(_summary(a))
            rc |= 0 if a.accepted else 1
    return rc


def cmd_init_db(args) -> int:
    from alembic import command
    from alembic.config import Config

    cfg = Config(str(REPO_ROOT / "alembic.ini"))
    if args.db:
        cfg.set_main_option("sqlalchemy.url", args.db)
    command.upgrade(cfg, "head")
    engine = get_engine(args.db)
    Session = make_session_factory(engine)
    with Session() as db:
        print("Catalogo cargado:", seed_catalog(db, load_catalog()))
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="kneeguard")
    sub = ap.add_subparsers(dest="cmd", required=True)

    v = sub.add_parser("validate", help="Valida y analiza CSV sin escribir en la BD")
    v.add_argument("paths", nargs="+")
    v.set_defaults(fn=cmd_validate)

    i = sub.add_parser("ingest", help="Analiza, guarda Parquet/JSON y persiste en la BD")
    i.add_argument("paths", nargs="+")
    i.add_argument("--out", default=str(REPO_ROOT / "data" / "processed"))
    i.add_argument("--db", default=None, help="URL SQLAlchemy (por defecto SQLite local)")
    i.add_argument("--pathology", default="tendinopatia_rotuliana")
    i.set_defaults(fn=cmd_ingest)

    d = sub.add_parser("init-db", help="Aplica migraciones Alembic y carga el catalogo")
    d.add_argument("--db", default=None)
    d.set_defaults(fn=cmd_init_db)

    args = ap.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
