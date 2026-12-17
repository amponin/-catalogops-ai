"""Workspace overview snapshot for the landing page."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from services.db.models import KnowledgeDoc, Source
from services.metrics import get_metrics


@dataclass(frozen=True)
class WorkspaceOverview:
    """Small read-only summary of the current workspace."""

    cases_total: int
    open_cases: int
    closed_cases: int
    sources: int
    knowledge_docs: int
    agent_runs: int
    skills_approved: int
    pending_skill_matches: int
    drafts: int


def get_workspace_overview(session: Session) -> WorkspaceOverview:
    """Return workspace counts used by the Overview page."""
    metrics = get_metrics(session)
    sources = session.scalar(select(func.count()).select_from(Source)) or 0
    knowledge_docs = (
        session.scalar(select(func.count()).select_from(KnowledgeDoc)) or 0
    )
    return WorkspaceOverview(
        cases_total=metrics["cases_total"],
        open_cases=metrics["open_cases"],
        closed_cases=metrics["closed_cases"],
        sources=sources,
        knowledge_docs=knowledge_docs,
        agent_runs=metrics["agent_runs"],
        skills_approved=metrics["skills_approved"],
        pending_skill_matches=metrics["skill_pending"],
        drafts=metrics["drafts"],
    )
