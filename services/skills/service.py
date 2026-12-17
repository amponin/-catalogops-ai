"""Skill clustering, proposal, approval and matching."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from services.agents.ops_analyst import OpsAnalystAgent
from services.agents.skill_schema import SkillProposalOutput
from services.audit.repository import record_event
from services.auth.service import require_permission
from services.cases.case_repository import CaseView, get_case_view
from services.db.models import (
    Approval,
    Case,
    ExceptionRecord,
    Proposal,
    Skill,
    SkillMatch,
    User,
    utcnow,
)
from services.governance.risk_router import effective_risk
from services.skills.feedback import get_skill_stats, outcome_for_approval


@dataclass(frozen=True)
class SkillCandidate:
    rule_id: str
    action_type: str
    case_count: int
    example_case_ids: list[int]
    active_skill_version: int | None = None


def find_skill_candidates(
    session: Session,
    *,
    min_cases: int = 5,
) -> list[SkillCandidate]:
    """Find repeated rule + approved-action patterns in resolved cases."""
    statement = (
        select(
            ExceptionRecord.rule_id,
            Proposal.action_type,
            func.count(func.distinct(Case.id)),
        )
        .join(Case, Case.exception_id == ExceptionRecord.id)
        .join(Proposal, Proposal.case_id == Case.id)
        .join(Approval, Approval.proposal_id == Proposal.id)
        .where(
            Case.status == "RESOLVED",
            Approval.decision == "APPROVED",
        )
        .group_by(ExceptionRecord.rule_id, Proposal.action_type)
        .having(func.count(func.distinct(Case.id)) >= min_cases)
    )

    candidates: list[SkillCandidate] = []
    for rule_id, action_type, case_count in session.execute(statement):
        example_statement = (
            select(Case.id)
            .join(ExceptionRecord, Case.exception_id == ExceptionRecord.id)
            .join(Proposal, Proposal.case_id == Case.id)
            .join(Approval, Approval.proposal_id == Proposal.id)
            .where(
                Case.status == "RESOLVED",
                Approval.decision == "APPROVED",
                ExceptionRecord.rule_id == rule_id,
                Proposal.action_type == action_type,
            )
            .distinct()
            .order_by(Case.id)
            .limit(3)
        )
        active = session.scalar(
            select(Skill)
            .where(
                Skill.status == "APPROVED",
                Skill.source_rule_id == rule_id,
                Skill.action_type == action_type,
            )
            .order_by(Skill.version.desc())
        )
        candidates.append(
            SkillCandidate(
                rule_id=rule_id,
                action_type=action_type,
                case_count=case_count,
                example_case_ids=list(session.scalars(example_statement)),
                active_skill_version=active.version if active else None,
            )
        )
    return candidates


def propose_skill(
    session: Session,
    *,
    candidate: SkillCandidate,
    generate: Callable[..., SkillProposalOutput] | None = None,
) -> Skill:
    """Ask Ops Analyst for a skill proposal and store it as PROPOSED."""
    risk = effective_risk(candidate.action_type)
    if risk == "forbidden":
        raise ValueError("Forbidden actions cannot become skills")

    pattern_match = session.scalar(
        select(Skill)
        .where(
            Skill.source_rule_id == candidate.rule_id,
            Skill.action_type == candidate.action_type,
        )
        .order_by(Skill.id.desc())
    )
    feedback: dict[str, Any] | None = None
    if pattern_match is not None:
        stats = get_skill_stats(session, pattern_match.id)
        if stats is not None:
            feedback = {
                "previous_version": pattern_match.version,
                "hits": stats.hits,
                "accepted": stats.accepted,
                "edited": stats.edited,
                "rejected": stats.rejected,
                "approval_rate": stats.approval_rate,
                "edit_rate": stats.edit_rate,
                "health": stats.health,
            }

    examples = _example_context(session, candidate.example_case_ids)
    output = OpsAnalystAgent(generate=generate).propose(
        rule_id=candidate.rule_id,
        action_type=candidate.action_type,
        case_count=candidate.case_count,
        examples=examples,
        feedback=feedback,
    )

    previous = session.scalar(
        select(Skill)
        .where(Skill.name == output.name)
        .order_by(Skill.version.desc())
    )
    name = output.name
    if pattern_match is not None:
        name = pattern_match.name
        previous = session.scalar(
            select(Skill)
            .where(Skill.name == name)
            .order_by(Skill.version.desc())
        )
    version = (previous.version + 1) if previous is not None else 1

    skill = Skill(
        name=name,
        trigger_json={
            "rule_id": candidate.rule_id,
            "action_type": candidate.action_type,
            "condition": output.trigger_condition,
            "min_cases": candidate.case_count,
        },
        action_json={
            "action_type": candidate.action_type,
            "summary": output.action_summary,
        },
        risk_tier=risk,
        version=version,
        status="PROPOSED",
        examples_json=examples,
        hit_count=0,
        source_rule_id=candidate.rule_id,
        action_type=candidate.action_type,
    )
    session.add(skill)
    session.flush()

    record_event(
        session,
        event_type="skill.proposed",
        payload={
            "skill_id": skill.id,
            "name": skill.name,
            "version": skill.version,
            "rule_id": candidate.rule_id,
            "action_type": candidate.action_type,
            "case_count": candidate.case_count,
        },
    )
    return skill


def approve_skill(
    session: Session,
    *,
    skill_id: int,
    actor: User,
) -> Skill:
    require_permission(actor, "skill.approve")
    approver_id = actor.email
    skill = session.get(Skill, skill_id)
    if skill is None:
        raise ValueError(f"Skill {skill_id} not found")
    if skill.status == "APPROVED":
        return skill

    previous_versions = session.scalars(
        select(Skill).where(
            Skill.name == skill.name,
            Skill.status == "APPROVED",
            Skill.id != skill.id,
        )
    )
    for previous in previous_versions:
        previous.status = "SUPERSEDED"

    skill.status = "APPROVED"
    skill.approved_at = utcnow()
    record_event(
        session,
        event_type="skill.approved",
        actor_type="human",
        actor_id=approver_id,
        payload={
            "skill_id": skill.id,
            "name": skill.name,
            "version": skill.version,
            "approver_role": actor.role,
        },
    )
    session.flush()
    return skill


def reject_skill(
    session: Session,
    *,
    skill_id: int,
    actor: User,
) -> Skill:
    require_permission(actor, "skill.reject")
    approver_id = actor.email
    skill = session.get(Skill, skill_id)
    if skill is None:
        raise ValueError(f"Skill {skill_id} not found")

    skill.status = "REJECTED"
    record_event(
        session,
        event_type="skill.rejected",
        actor_type="human",
        actor_id=approver_id,
        payload={
            "skill_id": skill.id,
            "name": skill.name,
            "approver_role": actor.role,
        },
    )
    session.flush()
    return skill


def match_skills_for_case(
    session: Session,
    view: CaseView,
) -> list[Skill]:
    """Match approved skills once per case and link the matching proposal."""
    skills = list(
        session.scalars(
            select(Skill)
            .where(
                Skill.status == "APPROVED",
                Skill.source_rule_id == view.exception.rule_id,
            )
            .order_by(Skill.id.asc())
        )
    )
    for skill in skills:
        existing = session.scalar(
            select(SkillMatch).where(
                SkillMatch.skill_id == skill.id,
                SkillMatch.case_id == view.case.id,
            )
        )
        if existing is not None:
            continue

        proposal = None
        if skill.action_type:
            proposal = session.scalar(
                select(Proposal)
                .where(
                    Proposal.case_id == view.case.id,
                    Proposal.action_type == skill.action_type,
                )
                .order_by(Proposal.id.desc())
            )
        approval = None
        if proposal is not None:
            approval = session.scalar(
                select(Approval).where(
                    Approval.proposal_id == proposal.id
                )
            )
        outcome = "PENDING"
        decided_at = None
        if proposal is not None and approval is not None:
            outcome, decided_at = outcome_for_approval(proposal, approval)

        match = SkillMatch(
            skill_id=skill.id,
            case_id=view.case.id,
            proposal_id=proposal.id if proposal is not None else None,
            action_type=skill.action_type or "",
            outcome=outcome,
            decided_at=decided_at,
        )
        session.add(match)
        session.flush()
        skill.hit_count += 1
        record_event(
            session,
            event_type="skill.matched",
            case_id=view.case.id,
            payload={
                "skill_id": skill.id,
                "match_id": match.id,
                "name": skill.name,
                "version": skill.version,
                "proposal_id": match.proposal_id,
                "outcome": outcome,
            },
        )
    session.flush()
    return skills


def list_skills(
    session: Session,
    *,
    status: str | None = None,
) -> list[Skill]:
    statement = select(Skill).order_by(Skill.id.desc())
    if status is not None:
        statement = statement.where(Skill.status == status)
    return list(session.scalars(statement))


def get_skill(session: Session, skill_id: int) -> Skill | None:
    return session.get(Skill, skill_id)


def _example_context(
    session: Session,
    case_ids: list[int],
) -> list[dict[str, Any]]:
    examples: list[dict[str, Any]] = []
    for case_id in case_ids:
        view = get_case_view(session, case_id)
        if view is None:
            continue
        examples.append(
            {
                "case_id": view.case.id,
                "entity_id": view.exception.entity_id,
                "rule_id": view.exception.rule_id,
                "severity": view.exception.severity,
                "evidence": view.exception.evidence_json,
            }
        )
    return examples
