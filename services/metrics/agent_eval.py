"""Labelled 30-case agent evaluation harness.

Deterministic fallback runs by default so page renders never spend LLM credits.
Pass ``live=True`` or a custom generator factory to evaluate model output.
"""

from __future__ import annotations

import hashlib
import statistics
from pathlib import Path
from typing import Any, Callable

import pandas as pd
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from services.agents import agent_for_case
from services.agents.llm_client import LLMUnavailable
from services.cases.case_repository import (
    CaseView,
    create_cases_from_exceptions,
    get_case_view,
)
from services.db.models import Base, Source
from services.metrics.service import get_metrics

AGENT_EVAL_PATH = Path("data") / "eval" / "agent_eval_cases.csv"
GenerateFn = Callable[..., Any]


def load_agent_eval_labels() -> list[dict[str, Any]]:
    """Load the labelled agent-evaluation cases from the golden CSV."""
    frame = pd.read_csv(AGENT_EVAL_PATH).fillna("")
    labels = frame.to_dict("records")
    for label in labels:
        label["label_id"] = int(label["label_id"])
    return labels


def evaluate_agents(
    session: Session | None = None,
    *,
    generate_factory: Callable[[CaseView], GenerateFn | None] | None = None,
    live: bool = False,
) -> dict[str, Any]:
    """Run the labelled cases and return quality and observability metrics.

    ``session`` is only used to read human approval/edit rates; eval cases run
    in a throwaway in-memory database and never pollute production data.
    """
    labels = load_agent_eval_labels()
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    results: list[dict[str, Any]] = []

    with Session(engine) as eval_session:
        case_ids = _seed_eval_cases(eval_session, labels)
        for label in labels:
            case_id = case_ids[label["label_id"]]
            view = get_case_view(eval_session, case_id)
            if view is None:
                raise ValueError(f"Eval case {case_id} was not created")

            if generate_factory is not None:
                generate = generate_factory(view)
                mode = "custom"
            elif live:
                generate = None
                mode = "live"
            else:
                generate = _deterministic_generate
                mode = "deterministic"

            agent = agent_for_case(view, generate=generate)
            run, proposals = agent.analyze(
                eval_session,
                case_id=case_id,
            )
            actual_actions = {proposal.action_type for proposal in proposals}
            expected_actions = {
                str(label[key])
                for key in (
                    "expected_safe_action",
                    "expected_review_action",
                    "expected_restricted_action",
                )
                if label.get(key)
            }
            agent_match = run.agent == label["expected_agent"]
            action_match = expected_actions <= actual_actions
            observation = run.observation
            results.append(
                {
                    "label_id": label["label_id"],
                    "case_id": case_id,
                    "rule_id": label["rule_id"],
                    "expected_agent": label["expected_agent"],
                    "actual_agent": run.agent,
                    "agent_match": agent_match,
                    "expected_actions": sorted(expected_actions),
                    "actual_actions": sorted(actual_actions),
                    "action_match": action_match,
                    "passed": agent_match and action_match,
                    "used_fallback": run.used_fallback,
                    "schema_valid": (
                        observation.schema_valid if observation else None
                    ),
                    "latency_ms": (
                        observation.latency_ms if observation else None
                    ),
                    "error": run.error,
                }
            )

    schema_values = [
        result["schema_valid"]
        for result in results
        if result["schema_valid"] is not None
    ]
    schema_valid_rate = (
        _ratio(sum(1 for value in schema_values if value), len(schema_values))
        if schema_values
        else None
    )
    latencies = [
        result["latency_ms"]
        for result in results
        if result["latency_ms"] is not None
    ]

    human_metrics = None
    if session is not None:
        metrics = get_metrics(session)
        human_metrics = {
            "option_acceptance_rate": metrics["option_acceptance_rate"],
            "human_edit_rate": metrics["edit_rate"],
            "approvals_total": metrics["approvals_total"],
        }

    return {
        "mode": mode if results else "deterministic",
        "case_count": len(results),
        "label_match_rate": _ratio(
            sum(1 for result in results if result["passed"]),
            len(results),
        ),
        "agent_match_rate": _ratio(
            sum(1 for result in results if result["agent_match"]),
            len(results),
        ),
        "action_match_rate": _ratio(
            sum(1 for result in results if result["action_match"]),
            len(results),
        ),
        "schema_valid_rate": schema_valid_rate,
        "fallback_rate": _ratio(
            sum(1 for result in results if result["used_fallback"]),
            len(results),
        ),
        "avg_latency_ms": (
            round(statistics.mean(latencies), 2) if latencies else None
        ),
        "option_acceptance_rate": (
            human_metrics["option_acceptance_rate"]
            if human_metrics
            else None
        ),
        "human_edit_rate": (
            human_metrics["human_edit_rate"] if human_metrics else None
        ),
        "human_metrics": human_metrics,
        "results": results,
    }


def _seed_eval_cases(
    session: Session,
    labels: list[dict[str, Any]],
) -> dict[int, int]:
    grouped: dict[str, list[dict[str, Any]]] = {}
    for label in labels:
        grouped.setdefault(str(label["source_type"]), []).append(label)

    case_ids: dict[int, int] = {}
    for source_type, group in grouped.items():
        source = Source(
            filename=f"agent_eval_{source_type}.csv",
            content_hash=hashlib.sha256(
                f"agent-eval-{source_type}".encode("utf-8")
            ).hexdigest(),
            row_count=len(group),
            source_type=source_type,
        )
        session.add(source)
        session.flush()
        exceptions = [
            {
                "rule_id": label["rule_id"],
                "entity_type": label["entity_type"],
                "entity_id": label["entity_id"],
                "severity": label["severity"],
                "field": label["field"] or None,
                "observed": label["observed"] or None,
                "evidence": {
                    "description": label["description"],
                    "eval_label_id": label["label_id"],
                },
            }
            for label in group
        ]
        cases = create_cases_from_exceptions(
            session,
            source_id=source.id,
            exceptions=exceptions,
        )
        for label, case in zip(group, cases):
            case_ids[label["label_id"]] = case.id
    return case_ids


def _deterministic_generate(
    prompt: str,
    schema: type,
    *,
    system_prompt: str | None = None,
) -> Any:
    raise LLMUnavailable("Deterministic agent eval mode; no LLM call made")


def _ratio(numerator: int, denominator: int) -> float:
    if denominator == 0:
        return 0.0
    return round(numerator / denominator, 3)
