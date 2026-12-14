"""Append-only audit event writer."""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from services.db.models import AuditEvent


def record_event(
    session: Session,
    *,
    event_type: str,
    case_id: int | None = None,
    actor_type: str = "system",
    actor_id: str | None = None,
    payload: dict[str, Any] | None = None,
) -> AuditEvent:
    """Append one audit event and flush it into the current transaction."""
    event = AuditEvent(
        case_id=case_id,
        actor_type=actor_type,
        actor_id=actor_id,
        event_type=event_type,
        payload_json=payload or {},
    )
    session.add(event)
    session.flush()
    return event
