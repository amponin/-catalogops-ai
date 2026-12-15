"""Slice 1: source registry, exception persistence and case creation."""

from pathlib import Path

import pandas as pd
import pytest
from sqlalchemy import func, select

from services.audit.repository import record_event
from services.cases import list_cases
from services.data_loader import load_demo_catalog
from services.db.models import AuditEvent, Case, ExceptionRecord, Source
from services.ingestion import ingest_catalog, register_source


def test_ingest_catalog_creates_source_exceptions_and_cases(session):
    catalog = load_demo_catalog()
    content = Path("data/sample_supplier_catalog.csv").read_bytes()

    result = ingest_catalog(
        session,
        catalog,
        filename="sample_supplier_catalog.csv",
        content=content,
    )
    session.commit()

    assert result.source.id is not None
    assert result.source.filename == "sample_supplier_catalog.csv"
    assert result.source.row_count == len(catalog) == 9
    assert len(result.source.content_hash) == 64
    assert len(result.exceptions) == 9
    assert len(result.cases) == 9
    assert session.scalar(select(func.count()).select_from(Source)) == 1
    assert session.scalar(select(func.count()).select_from(ExceptionRecord)) == 9
    assert session.scalar(select(func.count()).select_from(Case)) == 9


def test_cases_open_at_correct_severity(session):
    result = ingest_catalog(
        session,
        load_demo_catalog(),
        filename="demo.csv",
    )
    session.commit()

    open_cases = list_cases(session, status="OPEN")
    assert len(open_cases) == 9
    assert all(case.status == "OPEN" for case in open_cases)
    assert all(case.severity in {"high", "medium"} for case in open_cases)
    assert list_cases(session, status="RESOLVED") == []


def test_exception_evidence_is_structured(session):
    result = ingest_catalog(
        session,
        load_demo_catalog(),
        filename="demo.csv",
    )
    session.commit()

    missing_name = session.scalar(
        select(ExceptionRecord).where(
            ExceptionRecord.rule_id == "catalog.missing_name"
        )
    )
    assert missing_name is not None
    assert missing_name.entity_id == "SAFE-002"
    assert missing_name.field == "name"
    assert missing_name.evidence_json["row_index"] == 1
    assert missing_name.evidence_json["field"] == "name"


def test_missing_columns_creates_one_source_level_case(session):
    result = ingest_catalog(
        session,
        pd.DataFrame([{"sku": "TEST-001"}]),
        filename="broken.csv",
    )
    session.commit()

    assert len(result.exceptions) == 1
    assert result.exceptions[0]["rule_id"] == "catalog.missing_columns"
    assert result.exceptions[0]["entity_type"] == "source"
    assert len(result.cases) == 1


def test_audit_events_follow_source_and_case_changes(session):
    ingest_catalog(session, load_demo_catalog(), filename="demo.csv")
    session.commit()

    events = list(
        session.scalars(select(AuditEvent).order_by(AuditEvent.id))
    )
    event_types = [event.event_type for event in events]

    assert event_types.count("source.registered") == 1
    assert event_types.count("exception.detected") == 9
    assert event_types.count("case.created") == 9
    assert len(events) == 19


def test_audit_events_are_append_only(session):
    event = record_event(session, event_type="test.event")
    event.event_type = "changed"

    with pytest.raises(ValueError, match="append-only"):
        session.flush()
    session.rollback()


def test_source_registration_is_independent_of_validation(session):
    registration = register_source(
        session,
        filename="manual.csv",
        content_hash="a" * 64,
        row_count=0,
    )
    session.commit()

    source = registration.source
    assert registration.created is True
    assert source.source_type == "catalog"
    assert source.row_count == 0


def test_duplicate_catalog_ingestion_reuses_source(session):
    content = Path("data/sample_supplier_catalog.csv").read_bytes()
    first = ingest_catalog(
        session,
        load_demo_catalog(),
        filename="sample_supplier_catalog.csv",
        content=content,
    )
    session.commit()

    second = ingest_catalog(
        session,
        load_demo_catalog(),
        filename="renamed_catalog.csv",
        content=content,
    )
    session.commit()

    assert first.created is True
    assert second.created is False
    assert second.source.id == first.source.id
    assert second.exceptions == []
    assert second.cases == []
    assert second.items == []
    assert session.scalar(select(func.count()).select_from(Source)) == 1
    assert session.scalar(select(func.count()).select_from(ExceptionRecord)) == 9
    assert session.scalar(select(func.count()).select_from(Case)) == 9

    event_types = [
        event.event_type
        for event in session.scalars(select(AuditEvent).order_by(AuditEvent.id))
    ]
    assert event_types.count("source.registered") == 1
    assert event_types.count("source.reused") == 1
