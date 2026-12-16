"""Slice 13: 30-case agent evaluation harness."""

from services.agents import LLMInvalidResponse
from services.agents.fallbacks import build_catalog_fallback
from services.agents.invoice_fallbacks import build_invoice_fallback
from services.metrics import evaluate_agents, load_agent_eval_labels


def test_agent_eval_has_30_labelled_cases():
    labels = load_agent_eval_labels()

    assert len(labels) == 30
    assert len({label["label_id"] for label in labels}) == 30
    assert {label["expected_agent"] for label in labels} == {
        "catalog",
        "invoice",
    }
    assert all(label["rule_id"] for label in labels)
    assert all(label["expected_safe_action"] for label in labels)


def test_deterministic_agent_eval_matches_all_labels():
    result = evaluate_agents()

    assert result["mode"] == "deterministic"
    assert result["case_count"] == 30
    assert result["label_match_rate"] == 1.0
    assert result["agent_match_rate"] == 1.0
    assert result["action_match_rate"] == 1.0
    assert result["schema_valid_rate"] is None
    assert result["fallback_rate"] == 1.0
    assert result["option_acceptance_rate"] is None
    assert result["human_edit_rate"] is None
    assert len(result["results"]) == 30


def test_agent_eval_tracks_schema_validity_and_fallbacks():
    def factory(view):
        if (
            view.exception.rule_id == "catalog.missing_name"
            and view.exception.entity_id == "SAFE-002"
        ):
            def invalid(prompt, schema, *, system_prompt=None):
                raise LLMInvalidResponse("invalid schema")

            return invalid

        if view.source.source_type == "invoice":
            def fake_invoice(prompt, schema, *, system_prompt=None):
                return build_invoice_fallback(view)

            return fake_invoice

        def fake_catalog(prompt, schema, *, system_prompt=None):
            return build_catalog_fallback(view)

        return fake_catalog

    result = evaluate_agents(generate_factory=factory)

    assert result["mode"] == "custom"
    assert result["case_count"] == 30
    assert result["label_match_rate"] == 1.0
    assert result["schema_valid_rate"] == 0.967
    assert result["fallback_rate"] == 0.033
