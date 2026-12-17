"""Operational metrics for the dashboard."""

from __future__ import annotations

import statistics
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from services.db.models import (
    AgentObservation,
    AgentRun,
    Approval,
    AuditEvent,
    Case,
    ExceptionRecord,
    Proposal,
    Skill,
    SkillMatch,
    SupplierDraft,
)


def get_metrics(session: Session) -> dict[str, Any]:
    status_rows = session.execute(
        select(Case.status, func.count()).group_by(Case.status)
    ).all()
    status_counts = {status: count for status, count in status_rows}

    closed_cases = list(
        session.scalars(
            select(Case).where(Case.closed_at.isnot(None))
        )
    )
    durations = [
        (case.closed_at - case.created_at).total_seconds() / 3600
        for case in closed_cases
        if case.closed_at is not None and case.created_at is not None
    ]

    approvals = list(
        session.scalars(
            select(Approval).options(joinedload(Approval.proposal))
        )
    )
    approved = sum(1 for item in approvals if item.decision == "APPROVED")
    rejected = sum(1 for item in approvals if item.decision == "REJECTED")
    edited = sum(
        1
        for item in approvals
        if item.edited_payload_json is not None
        and item.edited_payload_json != item.proposal.payload_json
    )

    top_rules = session.execute(
        select(ExceptionRecord.rule_id, func.count())
        .group_by(ExceptionRecord.rule_id)
        .order_by(func.count().desc())
        .limit(10)
    ).all()

    run_count = session.scalar(select(func.count()).select_from(AgentRun)) or 0
    fallback_count = (
        session.scalar(
            select(func.count())
            .select_from(AgentRun)
            .where(AgentRun.used_fallback.is_(True))
        )
        or 0
    )
    schema_rows = session.execute(
        select(AgentObservation.schema_valid, func.count())
        .where(AgentObservation.schema_valid.isnot(None))
        .group_by(AgentObservation.schema_valid)
    ).all()
    schema_counts = {bool(value): count for value, count in schema_rows}
    schema_total = sum(schema_counts.values())
    schema_valid_rate = (
        _rate(schema_counts.get(True, 0), schema_total)
        if schema_total
        else None
    )
    avg_latency = session.scalar(
        select(func.avg(AgentObservation.latency_ms))
    )
    cache_hits = (
        session.scalar(
            select(func.count())
            .select_from(AuditEvent)
            .where(AuditEvent.event_type == "agent.cache_hit")
        )
        or 0
    )
    failure_rows = session.execute(
        select(AgentObservation.failure_kind, func.count())
        .where(AgentObservation.failure_kind.isnot(None))
        .group_by(AgentObservation.failure_kind)
        .order_by(func.count().desc())
    ).all()
    provider_rows = session.execute(
        select(
            AgentObservation.provider,
            AgentObservation.model,
            func.count(),
        )
        .group_by(AgentObservation.provider, AgentObservation.model)
        .order_by(func.count().desc())
    ).all()
    skill_outcome_rows = session.execute(
        select(SkillMatch.outcome, func.count()).group_by(SkillMatch.outcome)
    ).all()
    skill_outcomes = {
        outcome: count for outcome, count in skill_outcome_rows
    }
    skill_decided = sum(
        count
        for outcome, count in skill_outcomes.items()
        if outcome in {"ACCEPTED", "EDITED", "REJECTED"}
    )
    skill_approved = (
        skill_outcomes.get("ACCEPTED", 0)
        + skill_outcomes.get("EDITED", 0)
    )
    skill_edited = skill_outcomes.get("EDITED", 0)

    return {
        "cases_total": session.scalar(
            select(func.count()).select_from(Case)
        )
        or 0,
        "status_counts": status_counts,
        "open_cases": sum(
            count
            for status, count in status_counts.items()
            if status not in {"RESOLVED", "REJECTED", "DUPLICATE"}
        ),
        "closed_cases": len(closed_cases),
        "median_time_to_close_hours": (
            round(statistics.median(durations), 2) if durations else None
        ),
        "approvals_total": len(approvals),
        "approved": approved,
        "rejected": rejected,
        "edit_rate": _rate(edited, len(approvals)),
        "rejection_rate": _rate(rejected, len(approvals)),
        "option_acceptance_rate": _rate(approved, len(approvals)),
        "top_rules": top_rules,
        "agent_runs": run_count,
        "fallback_rate": _rate(fallback_count, run_count),
        "schema_valid_rate": schema_valid_rate,
        "avg_agent_latency_ms": (
            round(float(avg_latency), 2)
            if avg_latency is not None
            else None
        ),
        "agent_cache_hits": cache_hits,
        "cache_hit_rate": _rate(cache_hits, run_count + cache_hits),
        "agent_failure_counts": [
            (kind, count) for kind, count in failure_rows
        ],
        "agent_provider_counts": [
            (provider, model, count)
            for provider, model, count in provider_rows
        ],
        "proposals": session.scalar(
            select(func.count()).select_from(Proposal)
        )
        or 0,
        "skills_approved": session.scalar(
            select(func.count())
            .select_from(Skill)
            .where(Skill.status == "APPROVED")
        )
        or 0,
        "skill_hits": session.scalar(
            select(func.coalesce(func.sum(Skill.hit_count), 0))
        )
        or 0,
        "skill_outcomes": skill_outcomes,
        "skill_pending": skill_outcomes.get("PENDING", 0),
        "skill_approval_rate": (
            _rate(skill_approved, skill_decided)
            if skill_decided
            else None
        ),
        "skill_edit_rate": (
            _rate(skill_edited, skill_decided) if skill_decided else None
        ),
        "drafts": session.scalar(
            select(func.count()).select_from(SupplierDraft)
        )
        or 0,
    }


def get_recent_agent_runs(
    session: Session,
    *,
    limit: int = 10,
) -> list[dict[str, Any]]:
    """Return recent agent runs with their observability details."""
    statement = (
        select(AgentRun, AgentObservation)
        .outerjoin(
            AgentObservation,
            AgentObservation.agent_run_id == AgentRun.id,
        )
        .order_by(AgentRun.id.desc())
        .limit(limit)
    )
    rows = []
    for run, observation in session.execute(statement):
        rows.append(
            {
                "id": run.id,
                "case_id": run.case_id,
                "agent": run.agent,
                "status": run.status,
                "used_fallback": run.used_fallback,
                "provider": (
                    observation.provider if observation else None
                ),
                "model": observation.model if observation else None,
                "latency_ms": (
                    observation.latency_ms if observation else None
                ),
                "schema_valid": (
                    observation.schema_valid if observation else None
                ),
                "failure_kind": (
                    observation.failure_kind if observation else None
                ),
                "error": run.error,
                "created_at": run.created_at,
            }
        )
    return rows


def _rate(numerator: int, denominator: int) -> float:
    if denominator == 0:
        return 0.0
    return round(numerator / denominator, 3)
