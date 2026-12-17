"""Slice 9: metrics dashboard and labelled rule evaluation."""

from services.agents import CatalogAgent
from services.cases import list_case_views, transition_case
from services.data_loader import load_demo_catalog
from services.drafts import generate_supplier_draft
from services.governance import record_approval
from services.ingestion import ingest_catalog
from services.metrics import (
    evaluate_agents,
    evaluate_catalog_rules,
    get_metrics,
    get_recent_agent_runs,
)


def test_empty_metrics_are_safe(session):
    metrics = get_metrics(session)

    assert metrics["cases_total"] == 0
    assert metrics["open_cases"] == 0
    assert metrics["median_time_to_close_hours"] is None
    assert metrics["edit_rate"] == 0.0
    assert metrics["fallback_rate"] == 0.0
    assert metrics["skill_outcomes"] == {}
    assert metrics["skill_pending"] == 0
    assert metrics["skill_approval_rate"] is None
    assert metrics["skill_edit_rate"] is None


def test_metrics_track_cases_approvals_and_fallbacks(session, operator):
    ingest_catalog(session, load_demo_catalog(), filename="demo.csv")
    session.commit()
    view = list_case_views(session)[0]

    def broken_generate(prompt, schema, *, system_prompt=None):
        raise RuntimeError("offline")

    _, proposals = CatalogAgent(generate=broken_generate).analyze(
        session,
        case_id=view.case.id,
    )
    note = next(p for p in proposals if p.action_type == "add_note")
    record_approval(
        session,
        proposal_id=note.id,
        decision="APPROVED",
        rationale="Logged the finding",
        actor=operator,
    )
    transition_case(
        session,
        case_id=view.case.id,
        new_status="RESOLVED",
        actor_id=operator.email,
        reason="Done",
    )
    generate_supplier_draft(
        session,
        case_id=view.case.id,
        generate=broken_generate,
        actor_id=operator.email,
    )
    session.commit()

    metrics = get_metrics(session)

    assert metrics["cases_total"] == 9
    assert metrics["closed_cases"] == 1
    assert metrics["median_time_to_close_hours"] is not None
    assert metrics["agent_runs"] == 1
    assert metrics["fallback_rate"] == 1.0
    assert metrics["approved"] == 1
    assert metrics["option_acceptance_rate"] == 1.0
    assert metrics["avg_agent_latency_ms"] is not None
    assert metrics["agent_failure_counts"] == [("runtime_error", 1)]
    assert metrics["drafts"] == 1

    recent = get_recent_agent_runs(session)
    assert len(recent) == 1
    assert recent[0]["provider"] == "custom"
    assert recent[0]["failure_kind"] == "runtime_error"

    agent_eval = evaluate_agents(session=session)
    assert agent_eval["case_count"] == 30
    assert agent_eval["label_match_rate"] == 1.0
    assert agent_eval["option_acceptance_rate"] == 1.0
    assert agent_eval["human_edit_rate"] == 0.0


def test_labelled_rule_eval_is_perfect_on_demo():
    evaluation = evaluate_catalog_rules()

    assert evaluation["precision"] == 1.0
    assert evaluation["recall"] == 1.0
    assert evaluation["f1"] == 1.0
    assert evaluation["true_positives"] == 9
    assert evaluation["false_positives"] == []
    assert evaluation["false_negatives"] == []
