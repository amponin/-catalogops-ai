"""Slice 4: risk routing, approvals and code-applied actions."""

import pytest
from sqlalchemy import select

from services.agents import CatalogAgent
from services.auth import PermissionDenied
from services.cases import list_case_views
from services.data_loader import load_demo_catalog
from services.db.models import CatalogItem, Proposal
from services.governance import (
    ActionRejected,
    effective_risk,
    get_approval_for_proposal,
    record_approval,
)
from services.governance.action_guard import apply_proposal
from services.ingestion import ingest_catalog


def _missing_name_case(session):
    ingest_catalog(session, load_demo_catalog(), filename="demo.csv")
    session.commit()
    views = list_case_views(session)
    return next(
        view.case
        for view in views
        if view.exception.rule_id == "catalog.missing_name"
    )


def _fallback_proposals(session, case):
    def broken_generate(prompt, schema, *, system_prompt=None):
        raise RuntimeError("offline")

    _, proposals = CatalogAgent(generate=broken_generate).analyze(
        session,
        case_id=case.id,
    )
    session.commit()
    return proposals


def test_risk_router_is_authoritative():
    assert effective_risk("add_note") == "safe"
    assert effective_risk("draft_supplier_message") == "review"
    assert effective_risk("update_catalog_field") == "restricted"
    assert effective_risk("send_email") == "forbidden"
    assert effective_risk("something_new") == "forbidden"


def test_restricted_action_requires_approval(session):
    case = _missing_name_case(session)
    proposals = _fallback_proposals(session, case)
    proposal = next(
        p for p in proposals if p.action_type == "update_catalog_field"
    )

    with pytest.raises(ActionRejected, match="requires approval"):
        apply_proposal(session, proposal=proposal, approval=None)


def test_forbidden_action_is_rejected(session):
    case = _missing_name_case(session)
    proposal = Proposal(
        case_id=case.id,
        agent_run_id=1,
        option_id="bad",
        action_type="send_email",
        title="Send",
        risk_tier="safe",
        reversible=False,
        requires_approval=False,
        payload_json={},
        rationale="Bad option",
    )

    with pytest.raises(ActionRejected, match="forbidden"):
        apply_proposal(session, proposal=proposal, approval=None)


def test_approved_correction_updates_catalog_item(session, reviewer):
    case = _missing_name_case(session)
    proposals = _fallback_proposals(session, case)
    proposal = next(
        p for p in proposals if p.action_type == "update_catalog_field"
    )

    approval, result = record_approval(
        session,
        proposal_id=proposal.id,
        decision="APPROVED",
        rationale="Supplier confirmed the product name",
        edited_payload={
            "entity_id": "SAFE-002",
            "field": "name",
            "value": "Steel Toe Safety Boot",
        },
        actor=reviewer,
    )
    session.commit()

    item = session.scalar(
        select(CatalogItem).where(CatalogItem.sku == "SAFE-002")
    )
    assert result["field"] == "name"
    assert item.name == "Steel Toe Safety Boot"
    assert approval.decision == "APPROVED"
    assert proposal.status == "APPLIED"
    assert case.status == "IN_PROGRESS"


def test_restricted_approval_requires_reason(session, reviewer):
    case = _missing_name_case(session)
    proposals = _fallback_proposals(session, case)
    proposal = next(
        p for p in proposals if p.action_type == "update_catalog_field"
    )

    with pytest.raises(ActionRejected, match="approval reason"):
        record_approval(
            session,
            proposal_id=proposal.id,
            decision="APPROVED",
            rationale="   ",
            edited_payload={
                "entity_id": "SAFE-002",
                "field": "name",
                "value": "Name",
            },
            actor=reviewer,
        )
    session.rollback()


def test_rejection_does_not_apply_action(session, operator):
    case = _missing_name_case(session)
    proposals = _fallback_proposals(session, case)
    proposal = next(
        p for p in proposals if p.action_type == "add_note"
    )

    approval, result = record_approval(
        session,
        proposal_id=proposal.id,
        decision="REJECTED",
        rationale="Not needed",
        actor=operator,
    )
    session.commit()

    assert result is None
    assert approval.decision == "REJECTED"
    assert proposal.status == "REJECTED"


def test_failed_action_does_not_leave_an_approval(session, reviewer):
    case = _missing_name_case(session)
    proposals = _fallback_proposals(session, case)
    proposal = next(
        p for p in proposals if p.action_type == "update_catalog_field"
    )

    with pytest.raises(ActionRejected, match="approval reason"):
        record_approval(
            session,
            proposal_id=proposal.id,
            decision="APPROVED",
            rationale="",
            edited_payload={
                "entity_id": "SAFE-002",
                "field": "name",
                "value": "Name",
            },
            actor=reviewer,
        )

    assert proposal.status == "PROPOSED"
    assert get_approval_for_proposal(session, proposal.id) is None


def test_proposal_cannot_be_decided_twice(session, operator):
    case = _missing_name_case(session)
    proposals = _fallback_proposals(session, case)
    proposal = next(p for p in proposals if p.action_type == "add_note")

    record_approval(
        session,
        proposal_id=proposal.id,
        decision="REJECTED",
        rationale="No",
        actor=operator,
    )
    session.commit()

    with pytest.raises(ValueError, match="already has a decision"):
        record_approval(
            session,
            proposal_id=proposal.id,
            decision="APPROVED",
            rationale="Changed my mind",
            actor=operator,
        )


def test_operator_cannot_approve_restricted_action(session, operator):
    case = _missing_name_case(session)
    proposals = _fallback_proposals(session, case)
    proposal = next(
        p for p in proposals if p.action_type == "update_catalog_field"
    )

    with pytest.raises(PermissionDenied, match="restricted"):
        record_approval(
            session,
            proposal_id=proposal.id,
            decision="APPROVED",
            rationale="Operator tried to edit the catalog",
            edited_payload={
                "entity_id": "SAFE-002",
                "field": "name",
                "value": "Name",
            },
            actor=operator,
        )
