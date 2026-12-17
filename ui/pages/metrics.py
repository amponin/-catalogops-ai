"""Metrics dashboard and rule evaluation."""

import pandas as pd
import streamlit as st

from services.db import session_scope
from services.db.models import User
from services.metrics import (
    evaluate_agents,
    evaluate_catalog_rules,
    get_metrics,
    get_recent_agent_runs,
)


def render(_user: User) -> None:
    st.markdown("### Metrics")

    with session_scope() as session:
        metrics = get_metrics(session)

        first = st.columns(4)
        with first[0]:
            st.metric("Total cases", metrics["cases_total"])
        with first[1]:
            st.metric("Open cases", metrics["open_cases"])
        with first[2]:
            st.metric("Closed cases", metrics["closed_cases"])
        with first[3]:
            st.metric(
                "Median time to close",
                (
                    f"{metrics['median_time_to_close_hours']} h"
                    if metrics["median_time_to_close_hours"] is not None
                    else "n/a"
                ),
            )

        second = st.columns(4)
        with second[0]:
            st.metric("Approved", metrics["approved"])
        with second[1]:
            st.metric("Rejected", metrics["rejected"])
        with second[2]:
            st.metric("Edit rate", f"{metrics['edit_rate']:.0%}")
        with second[3]:
            st.metric("Rejection rate", f"{metrics['rejection_rate']:.0%}")

        third = st.columns(4)
        with third[0]:
            st.metric("Agent runs", metrics["agent_runs"])
        with third[1]:
            st.metric("Fallback rate", f"{metrics['fallback_rate']:.0%}")
        with third[2]:
            st.metric("Approved skills", metrics["skills_approved"])
        with third[3]:
            st.metric("Skill hits", metrics["skill_hits"])

        st.markdown("#### Cases by status")
        if metrics["status_counts"]:
            st.dataframe(
                pd.DataFrame(
                    [
                        {"Status": status, "Cases": count}
                        for status, count in sorted(
                            metrics["status_counts"].items()
                        )
                    ]
                ),
                use_container_width=True,
                hide_index=True,
            )
        else:
            st.info("No cases yet.")

        st.markdown("#### Top exception types")
        if metrics["top_rules"]:
            st.dataframe(
                pd.DataFrame(
                    [
                        {"Rule": rule_id, "Exceptions": count}
                        for rule_id, count in metrics["top_rules"]
                    ]
                ),
                use_container_width=True,
                hide_index=True,
            )
        else:
            st.info("No exceptions yet.")

        st.markdown("#### Skill feedback")
        skill_columns = st.columns(3)
        with skill_columns[0]:
            st.metric(
                "Skill approval rate",
                (
                    f"{metrics['skill_approval_rate']:.0%}"
                    if metrics["skill_approval_rate"] is not None
                    else "n/a"
                ),
            )
        with skill_columns[1]:
            st.metric(
                "Skill edit rate",
                (
                    f"{metrics['skill_edit_rate']:.0%}"
                    if metrics["skill_edit_rate"] is not None
                    else "n/a"
                ),
            )
        with skill_columns[2]:
            st.metric("Pending skill matches", metrics["skill_pending"])
        outcomes = metrics["skill_outcomes"]
        st.caption(
            f"Accepted {outcomes.get('ACCEPTED', 0)} · "
            f"Edited {outcomes.get('EDITED', 0)} · "
            f"Rejected {outcomes.get('REJECTED', 0)} · "
            f"Pending {outcomes.get('PENDING', 0)}"
        )

        st.markdown("#### Agent observability")
        observability = st.columns(4)
        with observability[0]:
            st.metric(
                "Schema-valid rate",
                (
                    f"{metrics['schema_valid_rate']:.0%}"
                    if metrics["schema_valid_rate"] is not None
                    else "n/a"
                ),
            )
        with observability[1]:
            st.metric(
                "Avg latency",
                (
                    f"{metrics['avg_agent_latency_ms']:.0f} ms"
                    if metrics["avg_agent_latency_ms"] is not None
                    else "n/a"
                ),
            )
        with observability[2]:
            st.metric("Cache hits", metrics["agent_cache_hits"])
        with observability[3]:
            st.metric(
                "Cache-hit rate",
                f"{metrics['cache_hit_rate']:.0%}",
            )

        if metrics["agent_provider_counts"]:
            st.caption("Runs by provider / model")
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "Provider": provider or "n/a",
                            "Model": model or "n/a",
                            "Runs": count,
                        }
                        for provider, model, count in metrics[
                            "agent_provider_counts"
                        ]
                    ]
                ),
                use_container_width=True,
                hide_index=True,
            )
        if metrics["agent_failure_counts"]:
            st.caption(
                "Failure kinds: "
                + ", ".join(
                    f"{kind} ({count})"
                    for kind, count in metrics["agent_failure_counts"]
                )
            )

        recent_runs = get_recent_agent_runs(session)
        if recent_runs:
            st.caption("Recent agent runs")
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "Case": run["case_id"],
                            "Agent": run["agent"],
                            "Status": run["status"],
                            "Provider": run["provider"] or "n/a",
                            "Model": run["model"] or "n/a",
                            "Latency ms": run["latency_ms"],
                            "Schema valid": (
                                ""
                                if run["schema_valid"] is None
                                else str(run["schema_valid"])
                            ),
                            "Failure": run["failure_kind"] or "",
                            "Error": run["error"] or "",
                        }
                        for run in recent_runs
                    ]
                ),
                use_container_width=True,
                hide_index=True,
            )

        st.markdown("#### Rule evaluation")
        st.caption(
            "Labelled demo expectations for catalog rules, compared with "
            "current deterministic output."
        )
        evaluation = evaluate_catalog_rules()
        eval_columns = st.columns(4)
        with eval_columns[0]:
            st.metric("Precision", f"{evaluation['precision']:.0%}")
        with eval_columns[1]:
            st.metric("Recall", f"{evaluation['recall']:.0%}")
        with eval_columns[2]:
            st.metric("F1", f"{evaluation['f1']:.0%}")
        with eval_columns[3]:
            st.metric(
                "True positives",
                (
                    f"{evaluation['true_positives']} / "
                    f"{evaluation['expected']}"
                ),
            )

        if evaluation["false_positives"]:
            st.warning(
                "False positives: "
                + ", ".join(
                    f"row {row} {rule}"
                    for row, rule in evaluation["false_positives"]
                )
            )
        if evaluation["false_negatives"]:
            st.warning(
                "False negatives: "
                + ", ".join(
                    f"row {row} {rule}"
                    for row, rule in evaluation["false_negatives"]
                )
            )

        st.markdown("#### Agent evaluation (30 labelled cases)")
        st.caption(
            "Deterministic fallback run by default; no LLM calls are made. "
            "Use `scripts/run_agent_eval.py --live` to measure live "
            "schema-valid rate."
        )
        agent_evaluation = evaluate_agents(session=session)
        agent_columns = st.columns(4)
        with agent_columns[0]:
            st.metric(
                "Label match",
                f"{agent_evaluation['label_match_rate']:.0%}",
            )
        with agent_columns[1]:
            st.metric(
                "Schema valid",
                (
                    f"{agent_evaluation['schema_valid_rate']:.0%}"
                    if agent_evaluation["schema_valid_rate"] is not None
                    else "n/a"
                ),
            )
        with agent_columns[2]:
            st.metric(
                "Option acceptance",
                (
                    f"{agent_evaluation['option_acceptance_rate']:.0%}"
                    if agent_evaluation["option_acceptance_rate"] is not None
                    else "n/a"
                ),
            )
        with agent_columns[3]:
            st.metric(
                "Human edit rate",
                (
                    f"{agent_evaluation['human_edit_rate']:.0%}"
                    if agent_evaluation["human_edit_rate"] is not None
                    else "n/a"
                ),
            )
        st.caption(
            f"Mode: {agent_evaluation['mode']} · "
            f"Cases: {agent_evaluation['case_count']} · "
            f"Fallback rate: {agent_evaluation['fallback_rate']:.0%}"
        )
        mismatches = [
            result
            for result in agent_evaluation["results"]
            if not result["passed"]
        ]
        if mismatches:
            st.warning(
                "Agent eval mismatches: "
                + ", ".join(
                    f"label {result['label_id']} {result['rule_id']}"
                    for result in mismatches
                )
            )

        st.caption(
            f"Proposals stored: {metrics['proposals']} · "
            f"Supplier drafts: {metrics['drafts']}"
        )
