"""Database engine and session helpers."""

from __future__ import annotations

import os
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from services.db.models import Base

DEFAULT_DATABASE_URL = "sqlite:///data/catalogops.db"

_engine: Engine | None = None
_session_factory: sessionmaker[Session] | None = None


def resolve_database_url(url: str | None = None) -> str:
    """Return a SQLAlchemy URL, normalizing Postgres aliases to psycopg."""
    database_url = (
        url or os.getenv("DATABASE_URL", DEFAULT_DATABASE_URL)
    ).strip()
    if database_url.startswith("postgres://"):
        return "postgresql+psycopg://" + database_url.removeprefix(
            "postgres://"
        )
    if database_url.startswith("postgresql://"):
        return "postgresql+psycopg://" + database_url.removeprefix(
            "postgresql://"
        )
    return database_url


def create_db_engine(url: str | None = None) -> Engine:
    """Create an engine, defaulting to the local SQLite demo database."""
    database_url = resolve_database_url(url)
    connect_args: dict = {}

    if database_url.startswith("sqlite"):
        connect_args["check_same_thread"] = False
        if database_url.startswith("sqlite:///"):
            database_path = database_url.removeprefix("sqlite:///")
            if database_path != ":memory:":
                Path(database_path).parent.mkdir(parents=True, exist_ok=True)

    return create_engine(
        database_url,
        connect_args=connect_args,
        pool_pre_ping=True,
        future=True,
    )


def get_engine() -> Engine:
    """Return the application engine, creating it on first use."""
    global _engine
    if _engine is None:
        _engine = create_db_engine()
    return _engine


def get_session_factory() -> sessionmaker[Session]:
    """Return the application session factory."""
    global _session_factory
    if _session_factory is None:
        _session_factory = sessionmaker(
            bind=get_engine(),
            expire_on_commit=False,
        )
    return _session_factory


def init_db(engine: Engine | None = None) -> None:
    """Create the schema, using Alembic for Postgres and create_all for SQLite."""
    target = engine or get_engine()
    if target.dialect.name == "postgresql":
        from services.db.migrations import run_migrations

        run_migrations(str(target.url))
        return
    Base.metadata.create_all(target)


@contextmanager
def session_scope() -> Iterator[Session]:
    """Open a transaction-scoped session for application code."""
    session = get_session_factory()()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
