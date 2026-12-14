"""Operational metrics for the dashboard."""

from __future__ import annotations

import statistics
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from services.db.models import (
    AgentRun,
    Approval,
    Case,
    ExceptionRecord,
    Proposal,
    Skill,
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
        "top_rules": top_rules,
        "agent_runs": run_count,
        "fallback_rate": _rate(fallback_count, run_count),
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
        "drafts": session.scalar(
            select(func.count()).select_from(SupplierDraft)
        )
        or 0,
    }


def _rate(numerator: int, denominator: int) -> float:
    if denominator == 0:
        return 0.0
    return round(numerator / denominator, 3)
