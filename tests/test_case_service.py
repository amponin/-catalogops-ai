"""Slice 2: case transitions, notes and audit trail."""

import pytest

from services.cases import (
    InvalidTransition,
    add_case_note,
    get_case_audit,
    list_case_views,
    transition_case,
)
from services.data_loader import load_demo_catalog
from services.ingestion import ingest_catalog


def _first_case(session):
    result = ingest_catalog(session, load_demo_catalog(), filename="demo.csv")
    session.commit()
    return list_case_views(session)[0].case


def test_legal_transition_updates_status_and_audit(session):
    case = _first_case(session)

    transition_case(
        session,
        case_id=case.id,
        new_status="IN_PROGRESS",
        reason="Reviewing the record",
    )
    transition_case(
        session,
        case_id=case.id,
        new_status="RESOLVED",
        reason="Supplier confirmed the value",
    )
    session.commit()

    events = get_case_audit(session, case.id)
    status_events = [
        event for event in events if event.event_type == "case.status_changed"
    ]

    assert case.status == "RESOLVED"
    assert case.closed_at is not None
    assert len(status_events) == 2
    assert status_events[0].payload_json["to"] == "IN_PROGRESS"
    assert status_events[1].payload_json["to"] == "RESOLVED"


def test_illegal_transition_raises(session):
    case = _first_case(session)

    with pytest.raises(InvalidTransition, match="OPEN to RESOLVED"):
        transition_case(session, case_id=case.id, new_status="RESOLVED")


def test_unknown_status_raises(session):
    case = _first_case(session)

    with pytest.raises(InvalidTransition, match="Unknown case status"):
        transition_case(session, case_id=case.id, new_status="DONE")


def test_note_is_appended_to_audit_trail(session):
    case = _first_case(session)

    add_case_note(session, case_id=case.id, note="Called the supplier.")
    session.commit()

    notes = [
        event
        for event in get_case_audit(session, case.id)
        if event.event_type == "case.note_added"
    ]
    assert len(notes) == 1
    assert notes[0].payload_json["note"] == "Called the supplier."


def test_empty_note_is_rejected(session):
    case = _first_case(session)

    with pytest.raises(ValueError, match="cannot be empty"):
        add_case_note(session, case_id=case.id, note="   ")
