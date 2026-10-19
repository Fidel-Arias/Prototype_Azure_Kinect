from __future__ import annotations

import os

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from ..config import REPO_ROOT

DEFAULT_URL = f"sqlite:///{REPO_ROOT / 'data' / 'kneeguard.db'}"


def get_engine(url: str | None = None) -> Engine:
    url = url or os.environ.get("KNEEGUARD_DB_URL", DEFAULT_URL)
    engine = create_engine(url, future=True)
    if url.startswith("sqlite"):
        @event.listens_for(engine, "connect")
        def _fk_on(dbapi_conn, _):  # SQLite no aplica FK por defecto
            dbapi_conn.execute("PRAGMA foreign_keys=ON")
    return engine


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(engine, expire_on_commit=False)
