"""Metrics dashboard and rule evaluation."""

import pandas as pd
import streamlit as st

from services.db import session_scope
from services.db.models import User
from services.metrics import evaluate_catalog_rules, get_metrics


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

        st.caption(
            f"Proposals stored: {metrics['proposals']} · "
            f"Supplier drafts: {metrics['drafts']}"
        )
