"""Slice 7: supplier drafts, copy/export and no-send guarantee."""

from sqlalchemy import func, select

from services.agents.draft_schema import SupplierDraftOutput
from services.cases import get_case_audit, list_case_views
from services.data_loader import load_demo_catalog
from services.db.models import SupplierDraft
from services.drafts import generate_supplier_draft, list_drafts
from services.ingestion import ingest_catalog


def _case(session):
    ingest_catalog(session, load_demo_catalog(), filename="demo.csv")
    session.commit()
    return list_case_views(session)[0].case


def test_llm_failure_creates_fallback_draft(session):
    case = _case(session)

    def broken_generate(prompt, schema, *, system_prompt=None):
        raise RuntimeError("offline")

    draft = generate_supplier_draft(
        session,
        case_id=case.id,
        generate=broken_generate,
    )
    session.commit()

    assert draft.status == "DRAFT"
    assert draft.used_fallback is True
    assert "Clarification needed" in draft.subject
    assert "Draft — not sent." in draft.body
    assert session.scalar(
        select(func.count()).select_from(SupplierDraft)
    ) == 1


def test_valid_llm_draft_is_stored(session):
    case = _case(session)

    def fake_generate(prompt, schema, *, system_prompt=None):
        assert "CASE CONTEXT" in prompt
        return SupplierDraftOutput(
            subject="Please confirm SAFE-002",
            body="Hello,\n\nPlease confirm the product name.\n\nDraft — not sent.",
        )

    draft = generate_supplier_draft(
        session,
        case_id=case.id,
        generate=fake_generate,
    )
    session.commit()

    assert draft.subject == "Please confirm SAFE-002"
    assert draft.used_fallback is False
    assert "not sent" in draft.body


def test_identical_draft_inputs_are_cached(session):
    case = _case(session)
    calls = []

    def fake_generate(prompt, schema, *, system_prompt=None):
        calls.append(prompt)
        return SupplierDraftOutput(
            subject="Subject",
            body="Body. Draft — not sent.",
        )

    first = generate_supplier_draft(
        session,
        case_id=case.id,
        generate=fake_generate,
    )
    second = generate_supplier_draft(
        session,
        case_id=case.id,
        generate=fake_generate,
    )
    session.commit()

    assert len(calls) == 1
    assert first.id == second.id


def test_draft_creation_is_audited_and_never_sent(session):
    case = _case(session)

    def broken_generate(prompt, schema, *, system_prompt=None):
        raise RuntimeError("offline")

    generate_supplier_draft(
        session,
        case_id=case.id,
        generate=broken_generate,
    )
    session.commit()

    events = get_case_audit(session, case.id)
    event_types = [event.event_type for event in events]

    assert "draft.created" in event_types
    assert not any("send" in event_type for event_type in event_types)
    assert len(list_drafts(session)) == 1
