"""Programmatic Alembic helpers for deployments and tests."""

from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.config import Config

from services.db.session import resolve_database_url

PROJECT_ROOT = Path(__file__).resolve().parents[2]
ALEMBIC_INI = PROJECT_ROOT / "alembic.ini"
MIGRATIONS_DIR = PROJECT_ROOT / "migrations"


def alembic_config(database_url: str | None = None) -> Config:
    """Build an Alembic config rooted at this repository."""
    config = Config(str(ALEMBIC_INI))
    config.set_main_option("script_location", str(MIGRATIONS_DIR))
    if database_url is not None:
        config.attributes["database_url"] = resolve_database_url(database_url)
    return config


def run_migrations(
    database_url: str | None = None,
    *,
    revision: str = "head",
) -> None:
    """Upgrade a database to a revision using the checked-in migrations."""
    command.upgrade(alembic_config(database_url), revision)
