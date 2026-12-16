"""Slice 3: agent proposals, schema validation, cache and fallback."""

import pytest

from services.agents import (
    AgentAnalysis,
    CatalogAgent,
    LLMInvalidResponse,
    ProposalOption,
)
from services.cases import get_case_audit, list_case_views
from services.data_loader import load_demo_catalog
from services.db.models import AgentRun, Proposal
from services.ingestion import ingest_catalog
from services.metrics import get_metrics
from sqlalchemy import func, select


def _case(session):
    ingest_catalog(session, load_demo_catalog(), filename="demo.csv")
    session.commit()
    return list_case_views(session)[0].case


def _analysis(case_id: int) -> AgentAnalysis:
    return AgentAnalysis(
        agent="catalog",
        case_id=case_id,
        diagnosis="The product name is missing.",
        confidence=0.9,
        impact="The item cannot be published cleanly.",
        proposals=[
            ProposalOption(
                option_id="note",
                action="add_note",
                title="Record finding",
                risk="safe",
                reversible=True,
                requires_approval=False,
                rationale="Rule catalog.missing_name is deterministic.",
                payload={"note": "Missing name"},
                sources=["exception.evidence"],
            ),
            ProposalOption(
                option_id="draft",
                action="draft_supplier_message",
                title="Draft clarification",
                risk="review",
                reversible=True,
                requires_approval=True,
                rationale="The evidence field name is empty.",
                payload={"field": "name"},
                sources=["exception.evidence"],
            ),
            ProposalOption(
                option_id="correct",
                action="update_catalog_field",
                title="Correct name",
                risk="restricted",
                reversible=True,
                requires_approval=True,
                rationale="Changing the catalog needs approval.",
                payload={"field": "name", "value": None},
                sources=["exception.evidence"],
            ),
        ],
    )


def test_valid_llm_response_is_persisted(session):
    case = _case(session)

    def fake_generate(prompt, schema, *, system_prompt=None):
        assert "CASE CONTEXT" in prompt
        return _analysis(case.id)

    run, proposals = CatalogAgent(generate=fake_generate).analyze(
        session,
        case_id=case.id,
    )
    session.commit()

    assert run.used_fallback is False
    assert run.status == "COMPLETED"
    assert run.observation is not None
    assert run.observation.latency_ms >= 0
    assert run.observation.provider == "custom"
    assert run.observation.schema_valid is True
    assert run.observation.failure_kind is None
    assert len(proposals) == 3
    assert all(proposal.status == "PROPOSED" for proposal in proposals)
    assert session.scalar(select(func.count()).select_from(AgentRun)) == 1
    assert session.scalar(select(func.count()).select_from(Proposal)) == 3

    events = get_case_audit(session, case.id)
    assert any(event.event_type == "agent.run_completed" for event in events)


def test_analysis_is_cached_for_identical_inputs(session):
    case = _case(session)
    calls = []

    def fake_generate(prompt, schema, *, system_prompt=None):
        calls.append(prompt)
        return _analysis(case.id)

    agent = CatalogAgent(generate=fake_generate)
    first_run, _ = agent.analyze(session, case_id=case.id)
    second_run, second_proposals = agent.analyze(session, case_id=case.id)
    session.commit()

    assert len(calls) == 1
    assert first_run.id == second_run.id
    assert len(second_proposals) == 3
    assert session.scalar(select(func.count()).select_from(AgentRun)) == 1
    metrics = get_metrics(session)
    assert metrics["agent_runs"] == 1
    assert metrics["agent_cache_hits"] == 1
    assert metrics["cache_hit_rate"] == 0.5
    events = get_case_audit(session, case.id)
    assert any(event.event_type == "agent.cache_hit" for event in events)


def test_llm_failure_uses_rule_based_fallback(session):
    case = _case(session)

    def broken_generate(prompt, schema, *, system_prompt=None):
        raise RuntimeError("provider down")

    run, proposals = CatalogAgent(generate=broken_generate).analyze(
        session,
        case_id=case.id,
    )
    session.commit()

    assert run.used_fallback is True
    assert run.status == "FALLBACK"
    assert "provider down" in run.error
    assert run.observation is not None
    assert run.observation.failure_kind == "runtime_error"
    assert run.observation.schema_valid is None
    assert len(proposals) >= 3
    assert any(proposal.risk_tier == "safe" for proposal in proposals)
    assert all(proposal.action_type for proposal in proposals)


def test_wrong_agent_is_rejected_and_falls_back(session):
    case = _case(session)

    def wrong_agent(prompt, schema, *, system_prompt=None):
        analysis = _analysis(case.id)
        return analysis.model_copy(update={"agent": "invoice"})

    run, _ = CatalogAgent(generate=wrong_agent).analyze(
        session,
        case_id=case.id,
    )
    session.commit()

    assert run.used_fallback is True
    assert "expected 'catalog'" in run.error
    assert run.observation is not None
    assert run.observation.failure_kind == "contract_error"
    assert run.observation.schema_valid is True


def test_invalid_llm_response_records_schema_failure(session):
    case = _case(session)

    def invalid_generate(prompt, schema, *, system_prompt=None):
        raise LLMInvalidResponse("malformed JSON")

    run, _ = CatalogAgent(generate=invalid_generate).analyze(
        session,
        case_id=case.id,
    )
    session.commit()

    assert run.used_fallback is True
    assert run.observation is not None
    assert run.observation.failure_kind == "invalid_response"
    assert run.observation.schema_valid is False
    metrics = get_metrics(session)
    assert metrics["schema_valid_rate"] == 0.0


def test_schema_requires_a_safe_option():
    with pytest.raises(ValueError, match="low risk"):
        AgentAnalysis(
            agent="catalog",
            case_id=1,
            diagnosis="Test",
            confidence=0.5,
            impact="Test",
            proposals=[
                ProposalOption(
                    option_id="one",
                    action="update_catalog_field",
                    title="Change",
                    risk="restricted",
                    reversible=True,
                    requires_approval=True,
                    rationale="Test",
                ),
                ProposalOption(
                    option_id="two",
                    action="mark_duplicate",
                    title="Duplicate",
                    risk="restricted",
                    reversible=True,
                    requires_approval=True,
                    rationale="Test",
                ),
                ProposalOption(
                    option_id="three",
                    action="reject_source",
                    title="Reject",
                    risk="restricted",
                    reversible=True,
                    requires_approval=True,
                    rationale="Test",
                ),
            ],
        )
