"""Database engine, session dependency, and migrations."""

from pathlib import Path
from typing import Generator

import sqlalchemy as sa
from sqlmodel import Session, create_engine

from iron_ai.config import DATA_DIR

DB_PATH = DATA_DIR / "iron.db"

_engine: sa.engine.Engine | None = None


def _enable_foreign_keys(dbapi_conn, _record) -> None:
    cur = dbapi_conn.cursor()
    cur.execute("PRAGMA foreign_keys=ON")
    cur.close()


def get_engine() -> sa.engine.Engine:
    global _engine
    if _engine is None:
        DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        _engine = create_engine(
            f"sqlite:///{DB_PATH}",
            connect_args={"check_same_thread": False},
        )
        sa.event.listen(_engine, "connect", _enable_foreign_keys)
    return _engine


def reset_engine() -> None:
    global _engine
    if _engine is not None:
        _engine.dispose()
        _engine = None


def get_session() -> Generator[Session, None, None]:
    """FastAPI dependency that yields a request-scoped SQLModel session."""
    with Session(get_engine()) as session:
        yield session


def _make_alembic_config():
    from alembic.config import Config

    alembic_dir = Path(__file__).parent.parent.parent / "alembic"
    cfg = Config()
    cfg.set_main_option("script_location", str(alembic_dir))
    cfg.set_main_option("sqlalchemy.url", f"sqlite:///{DB_PATH}")
    return cfg


def init_db() -> None:
    reset_engine()
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    from alembic import command as alembic_command

    cfg = _make_alembic_config()
    alembic_command.upgrade(cfg, "head")
