"""Slice 12: Alembic baseline and Postgres URL handling."""

import io
from contextlib import redirect_stdout

from alembic import command
from sqlalchemy import create_engine, inspect

from services.db.migrations import alembic_config, run_migrations
from services.db.session import resolve_database_url

EXPECTED_TABLES = {
    "agent_observations",
    "agent_runs",
    "approvals",
    "audit_events",
    "cases",
    "catalog_items",
    "exceptions",
    "invoices",
    "knowledge_docs",
    "proposals",
    "skill_matches",
    "skills",
    "sources",
    "supplier_drafts",
    "users",
}


def test_alembic_baseline_creates_full_schema(tmp_path):
    database_url = f"sqlite:///{tmp_path / 'migrated.db'}"

    run_migrations(database_url)
    run_migrations(database_url)

    engine = create_engine(database_url)
    tables = set(inspect(engine).get_table_names())
    assert EXPECTED_TABLES <= tables
    assert "alembic_version" in tables


def test_postgres_offline_migration_compiles():
    buffer = io.StringIO()
    config = alembic_config(
        "postgresql+psycopg://user:pass@localhost/catalogops"
    )

    with redirect_stdout(buffer):
        command.upgrade(config, "head", sql=True)

    sql = buffer.getvalue()
    assert "CREATE TABLE sources" in sql
    assert "uq_sources_content_hash_type" in sql
    assert "CREATE TABLE users" in sql
    assert "CREATE TABLE agent_observations" in sql
    assert "CREATE TABLE skill_matches" in sql


def test_postgres_urls_normalize_to_psycopg():
    assert resolve_database_url(
        "postgres://user:pass@host:5432/catalogops"
    ) == "postgresql+psycopg://user:pass@host:5432/catalogops"
    assert resolve_database_url(
        "postgresql://user:pass@host:5432/catalogops"
    ) == "postgresql+psycopg://user:pass@host:5432/catalogops"
    assert resolve_database_url(
        "postgresql+psycopg://user:pass@host:5432/catalogops"
    ) == "postgresql+psycopg://user:pass@host:5432/catalogops"
    assert resolve_database_url("sqlite:///data/catalogops.db") == (
        "sqlite:///data/catalogops.db"
    )
