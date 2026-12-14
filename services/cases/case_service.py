"""Case status transitions and operator notes."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from services.audit.repository import record_event
from services.cases.case_repository import get_case
from services.db.models import AuditEvent, Case, utcnow

ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    "OPEN": {
        "AGENT_REVIEW",
        "WAITING_HUMAN",
        "IN_PROGRESS",
        "ESCALATED",
        "REJECTED",
        "DUPLICATE",
    },
    "AGENT_REVIEW": {
        "WAITING_HUMAN",
        "IN_PROGRESS",
        "ESCALATED",
        "REJECTED",
    },
    "WAITING_HUMAN": {
        "AGENT_REVIEW",
        "IN_PROGRESS",
        "ESCALATED",
        "REJECTED",
    },
    "IN_PROGRESS": {
        "WAITING_HUMAN",
        "RESOLVED",
        "ESCALATED",
        "REJECTED",
    },
    "ESCALATED": {"IN_PROGRESS", "RESOLVED", "REJECTED"},
    "RESOLVED": set(),
    "REJECTED": set(),
    "DUPLICATE": set(),
}

TERMINAL_STATUSES = {"RESOLVED", "REJECTED", "DUPLICATE"}


class InvalidTransition(ValueError):
    """Raised when a case status change is not allowed."""


def transition_case(
    session: Session,
    *,
    case_id: int,
    new_status: str,
    actor_id: str = "operator",
    reason: str = "",
) -> Case:
    """Validate and apply a case status transition, then audit it."""
    case = get_case(session, case_id)
    if case is None:
        raise ValueError(f"Case {case_id} not found")

    if new_status not in ALLOWED_TRANSITIONS:
        raise InvalidTransition(f"Unknown case status: {new_status}")

    if new_status == case.status:
        return case

    allowed = ALLOWED_TRANSITIONS[case.status]
    if new_status not in allowed:
        raise InvalidTransition(
            f"Cannot move case from {case.status} to {new_status}"
        )

    previous_status = case.status
    case.status = new_status
    case.closed_at = utcnow() if new_status in TERMINAL_STATUSES else None

    record_event(
        session,
        event_type="case.status_changed",
        case_id=case.id,
        actor_type="human",
        actor_id=actor_id,
        payload={
            "from": previous_status,
            "to": new_status,
            "reason": reason,
        },
    )
    session.flush()
    return case


def add_case_note(
    session: Session,
    *,
    case_id: int,
    note: str,
    actor_id: str = "operator",
) -> AuditEvent:
    """Append an operator note to the case audit trail."""
    case = get_case(session, case_id)
    if case is None:
        raise ValueError(f"Case {case_id} not found")

    note = note.strip()
    if not note:
        raise ValueError("A note cannot be empty")

    return record_event(
        session,
        event_type="case.note_added",
        case_id=case.id,
        actor_type="human",
        actor_id=actor_id,
        payload={"note": note},
    )


def get_case_audit(session: Session, case_id: int) -> list[AuditEvent]:
    """Return the append-only audit trail for one case."""
    statement = (
        select(AuditEvent)
        .where(AuditEvent.case_id == case_id)
        .order_by(AuditEvent.id)
    )
    return list(session.scalars(statement))
