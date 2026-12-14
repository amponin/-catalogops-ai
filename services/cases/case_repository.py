"""Case creation and lookup repository."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from services.audit.repository import record_event
from services.db.models import Case, ExceptionRecord, Source


@dataclass(frozen=True)
class CaseView:
    """Detached read model joining a case to its exception and source."""

    case: Case
    exception: ExceptionRecord
    source: Source


def create_cases_from_exceptions(
    session: Session,
    *,
    source_id: int,
    exceptions: list[dict[str, Any]],
) -> list[Case]:
    """Persist each exception and open one case for it."""
    cases: list[Case] = []

    for exception in exceptions:
        record = ExceptionRecord(
            source_id=source_id,
            rule_id=exception["rule_id"],
            entity_type=exception.get("entity_type", "catalog_item"),
            entity_id=exception.get("entity_id", "N/A"),
            severity=exception["severity"],
            field=exception.get("field"),
            observed=_observed_text(exception.get("observed")),
            evidence_json=exception.get("evidence", {}),
        )
        session.add(record)
        session.flush()

        record_event(
            session,
            event_type="exception.detected",
            payload={
                "exception_id": record.id,
                "source_id": source_id,
                "rule_id": record.rule_id,
                "entity_id": record.entity_id,
                "severity": record.severity,
            },
        )

        case = Case(
            exception_id=record.id,
            status="OPEN",
            severity=record.severity,
        )
        session.add(case)
        session.flush()

        record_event(
            session,
            event_type="case.created",
            case_id=case.id,
            payload={
                "case_id": case.id,
                "exception_id": record.id,
                "rule_id": record.rule_id,
            },
        )
        cases.append(case)

    return cases


def get_case(session: Session, case_id: int) -> Case | None:
    """Return one case by id."""
    return session.get(Case, case_id)


def list_cases(
    session: Session,
    *,
    status: str | None = None,
) -> list[Case]:
    """Return cases, optionally filtered by status."""
    statement = select(Case).order_by(Case.created_at.desc(), Case.id.desc())
    if status is not None:
        statement = statement.where(Case.status == status)
    return list(session.scalars(statement))


def list_case_views(
    session: Session,
    *,
    status: str | None = None,
    severity: str | None = None,
    rule_id: str | None = None,
) -> list[CaseView]:
    """Return case read models with optional inbox filters."""
    statement = (
        select(Case, ExceptionRecord, Source)
        .join(ExceptionRecord, Case.exception_id == ExceptionRecord.id)
        .join(Source, ExceptionRecord.source_id == Source.id)
        .order_by(Case.created_at.desc(), Case.id.desc())
    )
    if status is not None:
        statement = statement.where(Case.status == status)
    if severity is not None:
        statement = statement.where(Case.severity == severity)
    if rule_id is not None:
        statement = statement.where(ExceptionRecord.rule_id == rule_id)

    return [
        CaseView(case=case, exception=exception, source=source)
        for case, exception, source in session.execute(statement)
    ]


def get_case_view(session: Session, case_id: int) -> CaseView | None:
    """Return one joined case read model."""
    statement = (
        select(Case, ExceptionRecord, Source)
        .join(ExceptionRecord, Case.exception_id == ExceptionRecord.id)
        .join(Source, ExceptionRecord.source_id == Source.id)
        .where(Case.id == case_id)
    )
    row = session.execute(statement).first()
    if row is None:
        return None
    case, exception, source = row
    return CaseView(case=case, exception=exception, source=source)


def _observed_text(value: Any) -> str | None:
    if value is None:
        return None
    return str(value)
