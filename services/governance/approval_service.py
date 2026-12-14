"""Record human decisions and apply approved proposals."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from services.audit.repository import record_event
from services.cases.case_service import transition_case
from services.db.models import Approval, Case, Proposal
from services.governance.action_guard import apply_proposal

DECISIONS = {"APPROVED", "REJECTED"}


def record_approval(
    session: Session,
    *,
    proposal_id: int,
    decision: str,
    rationale: str,
    edited_payload: dict[str, Any] | None = None,
    approver_id: str = "operator",
) -> tuple[Approval, dict[str, Any] | None]:
    """Persist a decision and apply the action when approved."""
    decision = decision.strip().upper()
    if decision not in DECISIONS:
        raise ValueError(f"Unknown approval decision: {decision}")

    proposal = session.get(Proposal, proposal_id)
    if proposal is None:
        raise ValueError(f"Proposal {proposal_id} not found")

    existing = get_approval_for_proposal(session, proposal_id)
    if existing is not None:
        raise ValueError("This proposal already has a decision")

    with session.begin_nested():
        approval = Approval(
            proposal_id=proposal_id,
            approver_id=approver_id,
            decision=decision,
            edited_payload_json=edited_payload,
            rationale=rationale.strip(),
        )
        session.add(approval)
        session.flush()

        result: dict[str, Any] | None = None
        if decision == "APPROVED":
            result = apply_proposal(
                session,
                proposal=proposal,
                approval=approval,
                actor_id=approver_id,
            )
            proposal.status = "APPLIED"
            _move_to_in_progress(session, proposal.case_id, approver_id)
        else:
            proposal.status = "REJECTED"

        record_event(
            session,
            event_type="approval.recorded",
            case_id=proposal.case_id,
            actor_type="human",
            actor_id=approver_id,
            payload={
                "approval_id": approval.id,
                "proposal_id": proposal.id,
                "decision": decision,
                "action": proposal.action_type,
                "rationale": rationale,
                "edited_payload": edited_payload,
            },
        )
        session.flush()
    return approval, result


def get_approval_for_proposal(
    session: Session,
    proposal_id: int,
) -> Approval | None:
    return session.scalar(
        select(Approval).where(Approval.proposal_id == proposal_id)
    )


def _move_to_in_progress(
    session: Session,
    case_id: int,
    actor_id: str,
) -> None:
    case = session.get(Case, case_id)
    if case is None or case.status in {"RESOLVED", "REJECTED", "DUPLICATE"}:
        return
    if case.status == "IN_PROGRESS":
        return
    transition_case(
        session,
        case_id=case_id,
        new_status="IN_PROGRESS",
        actor_id=actor_id,
        reason="An approved action was applied",
    )
