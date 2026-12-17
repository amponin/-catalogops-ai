"""Skill matching, human-outcome feedback and effectiveness stats."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from services.audit.repository import record_event
from services.db.models import Approval, Proposal, Skill, SkillMatch, utcnow

OUTCOMES = ("PENDING", "ACCEPTED", "EDITED", "REJECTED")


@dataclass(frozen=True)
class SkillStats:
    skill_id: int
    hits: int
    accepted: int
    edited: int
    rejected: int
    pending: int
    approval_rate: float | None
    edit_rate: float | None
    health: str


def approved_skills_for_rule(session: Session, rule_id: str) -> list[Skill]:
    """Return approved skills that match a deterministic rule id."""
    return list(
        session.scalars(
            select(Skill)
            .where(
                Skill.status == "APPROVED",
                Skill.source_rule_id == rule_id,
            )
            .order_by(Skill.id.asc())
        )
    )


def skill_context(session: Session, rule_id: str) -> list[dict[str, Any]]:
    """Compact approved-skill context passed to future agents."""
    return [
        {
            "id": skill.id,
            "name": skill.name,
            "version": skill.version,
            "action_type": skill.action_type,
            "action_summary": (skill.action_json or {}).get("summary"),
            "risk_tier": skill.risk_tier,
        }
        for skill in approved_skills_for_rule(session, rule_id)
    ]


def outcome_for_approval(
    proposal: Proposal,
    approval: Approval,
) -> tuple[str, Any]:
    """Map one proposal decision to a skill feedback outcome."""
    if approval.decision == "REJECTED":
        return "REJECTED", approval.decided_at or utcnow()
    edited = (
        approval.edited_payload_json is not None
        and approval.edited_payload_json != proposal.payload_json
    )
    return (
        "EDITED" if edited else "ACCEPTED",
        approval.decided_at or utcnow(),
    )


def record_skill_feedback(
    session: Session,
    *,
    proposal: Proposal,
    approval: Approval,
) -> list[SkillMatch]:
    """Record human feedback on pending skill matches for a proposal."""
    matches = list(
        session.scalars(
            select(SkillMatch).where(
                SkillMatch.case_id == proposal.case_id,
                SkillMatch.action_type == proposal.action_type,
                SkillMatch.outcome == "PENDING",
                or_(
                    SkillMatch.proposal_id == proposal.id,
                    SkillMatch.proposal_id.is_(None),
                ),
            )
        )
    )
    if not matches:
        return []

    outcome, decided_at = outcome_for_approval(proposal, approval)
    for match in matches:
        if match.proposal_id is None:
            match.proposal_id = proposal.id
        match.outcome = outcome
        match.decided_at = decided_at
        record_event(
            session,
            event_type="skill.feedback_recorded",
            case_id=proposal.case_id,
            actor_type="human",
            actor_id=approval.approver_id,
            payload={
                "skill_id": match.skill_id,
                "match_id": match.id,
                "proposal_id": proposal.id,
                "decision": approval.decision,
                "outcome": outcome,
                "edited": outcome == "EDITED",
            },
        )
    session.flush()
    return matches


def get_skill_stats(session: Session, skill_id: int) -> SkillStats | None:
    return get_skill_stats_map(session, [skill_id]).get(skill_id)


def get_skill_stats_map(
    session: Session,
    skill_ids: list[int],
) -> dict[int, SkillStats]:
    """Aggregate skill outcomes and derive approval/edit rates + health."""
    if not skill_ids:
        return {}

    skills = {
        skill.id: skill
        for skill in session.scalars(
            select(Skill).where(Skill.id.in_(skill_ids))
        )
    }
    counts: dict[int, dict[str, int]] = {
        skill_id: {outcome: 0 for outcome in OUTCOMES}
        for skill_id in skill_ids
    }
    rows = session.execute(
        select(SkillMatch.skill_id, SkillMatch.outcome, func.count())
        .where(SkillMatch.skill_id.in_(skill_ids))
        .group_by(SkillMatch.skill_id, SkillMatch.outcome)
    ).all()
    for skill_id, outcome, count in rows:
        counts[skill_id][outcome] = count

    stats: dict[int, SkillStats] = {}
    for skill_id in skill_ids:
        outcome_counts = counts[skill_id]
        accepted = outcome_counts["ACCEPTED"]
        edited = outcome_counts["EDITED"]
        rejected = outcome_counts["REJECTED"]
        pending = outcome_counts["PENDING"]
        total_matches = accepted + edited + rejected + pending
        skill = skills.get(skill_id)
        hits = max(total_matches, skill.hit_count if skill else 0)
        decided = accepted + edited + rejected
        approval_rate = (
            _ratio(accepted + edited, decided) if decided else None
        )
        edit_rate = _ratio(edited, decided) if decided else None
        stats[skill_id] = SkillStats(
            skill_id=skill_id,
            hits=hits,
            accepted=accepted,
            edited=edited,
            rejected=rejected,
            pending=pending,
            approval_rate=approval_rate,
            edit_rate=edit_rate,
            health=_health(decided, approval_rate, edit_rate),
        )
    return stats


def list_skill_matches_for_case(
    session: Session,
    case_id: int,
) -> list[dict[str, Any]]:
    rows = session.execute(
        select(SkillMatch, Skill)
        .join(Skill, Skill.id == SkillMatch.skill_id)
        .where(SkillMatch.case_id == case_id)
        .order_by(SkillMatch.id.desc())
    ).all()
    return [
        {
            "match_id": match.id,
            "skill_id": skill.id,
            "case_id": match.case_id,
            "name": skill.name,
            "version": skill.version,
            "action_type": match.action_type,
            "outcome": match.outcome,
            "proposal_id": match.proposal_id,
        }
        for match, skill in rows
    ]


def list_skill_matches_for_skill(
    session: Session,
    skill_id: int,
    *,
    limit: int = 10,
) -> list[dict[str, Any]]:
    rows = session.execute(
        select(SkillMatch, Skill)
        .join(Skill, Skill.id == SkillMatch.skill_id)
        .where(SkillMatch.skill_id == skill_id)
        .order_by(SkillMatch.id.desc())
        .limit(limit)
    ).all()
    return [
        {
            "match_id": match.id,
            "case_id": match.case_id,
            "skill_id": skill.id,
            "name": skill.name,
            "version": skill.version,
            "action_type": match.action_type,
            "outcome": match.outcome,
            "proposal_id": match.proposal_id,
        }
        for match, skill in rows
    ]


def _health(
    decided: int,
    approval_rate: float | None,
    edit_rate: float | None,
) -> str:
    if decided < 3:
        return "new"
    if (
        approval_rate is not None
        and edit_rate is not None
        and approval_rate >= 0.75
        and edit_rate <= 0.25
    ):
        return "healthy"
    return "review"


def _ratio(numerator: int, denominator: int) -> float:
    if denominator == 0:
        return 0.0
    return round(numerator / denominator, 3)
