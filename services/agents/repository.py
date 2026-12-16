"""Persistence for agent runs and proposals."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from services.agents.schemas import AgentAnalysis
from services.audit.repository import record_event
from services.db.models import AgentObservation, AgentRun, Proposal
from services.governance.risk_router import effective_risk


def get_cached_run(
    session: Session,
    *,
    case_id: int,
    agent: str,
    input_hash: str,
) -> tuple[AgentRun, list[Proposal]] | None:
    """Return a previous run for identical inputs, if present."""
    run = session.scalar(
        select(AgentRun)
        .where(
            AgentRun.case_id == case_id,
            AgentRun.agent == agent,
            AgentRun.input_hash == input_hash,
        )
        .order_by(AgentRun.id.desc())
    )
    if run is None:
        return None
    record_event(
        session,
        event_type="agent.cache_hit",
        case_id=case_id,
        payload={"agent_run_id": run.id, "agent": agent},
    )
    return run, get_run_proposals(session, run.id)


def save_agent_run(
    session: Session,
    *,
    case_id: int,
    agent: str,
    input_hash: str,
    analysis: AgentAnalysis,
    used_fallback: bool,
    error: str | None = None,
    observation: dict[str, Any] | None = None,
) -> AgentRun:
    """Persist one analysis and its proposals, then audit the run."""
    run = AgentRun(
        case_id=case_id,
        agent=agent,
        input_hash=input_hash,
        status="FALLBACK" if used_fallback else "COMPLETED",
        used_fallback=used_fallback,
        diagnosis=analysis.diagnosis,
        confidence=analysis.confidence,
        impact=analysis.impact,
        error=error,
    )
    session.add(run)
    session.flush()

    details = observation or {}
    session.add(
        AgentObservation(
            agent_run=run,
            latency_ms=int(details.get("latency_ms") or 0),
            provider=details.get("provider"),
            model=details.get("model"),
            prompt_tokens=details.get("prompt_tokens"),
            completion_tokens=details.get("completion_tokens"),
            schema_valid=details.get("schema_valid"),
            failure_kind=details.get("failure_kind"),
        )
    )

    for option in analysis.proposals:
        risk = effective_risk(option.action)
        session.add(
            Proposal(
                case_id=case_id,
                agent_run_id=run.id,
                option_id=option.option_id,
                action_type=option.action,
                title=option.title,
                risk_tier=risk,
                reversible=option.reversible,
                requires_approval=(
                    option.requires_approval or risk != "safe"
                ),
                payload_json=option.payload,
                rationale=option.rationale,
                sources_json=option.sources,
                status="PROPOSED",
            )
        )
    session.flush()

    record_event(
        session,
        event_type="agent.run_completed",
        case_id=case_id,
        payload={
            "agent_run_id": run.id,
            "agent": agent,
            "used_fallback": used_fallback,
            "proposal_count": len(analysis.proposals),
            "diagnosis": analysis.diagnosis,
            "latency_ms": details.get("latency_ms"),
            "provider": details.get("provider"),
            "model": details.get("model"),
            "failure_kind": details.get("failure_kind"),
            "schema_valid": details.get("schema_valid"),
        },
    )
    return run


def get_run_proposals(session: Session, run_id: int) -> list[Proposal]:
    """Return proposals for one agent run."""
    statement = (
        select(Proposal)
        .where(Proposal.agent_run_id == run_id)
        .order_by(Proposal.id)
    )
    return list(session.scalars(statement))


def get_latest_agent_run(
    session: Session,
    *,
    case_id: int,
    agent: str | None = None,
) -> AgentRun | None:
    """Return the newest agent run for a case."""
    statement = select(AgentRun).where(AgentRun.case_id == case_id)
    if agent is not None:
        statement = statement.where(AgentRun.agent == agent)
    return session.scalar(statement.order_by(AgentRun.id.desc()))
