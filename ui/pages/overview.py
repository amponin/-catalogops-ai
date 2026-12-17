"""Overview landing page: workflow guide, snapshot and shortcuts."""

from __future__ import annotations

import streamlit as st

from services.agents import get_llm_mode
from services.data_loader import load_demo_catalog, load_demo_invoices
from services.db import session_scope
from services.db.models import User
from services.ingestion import ingest_catalog, ingest_invoices
from services.overview import get_workspace_overview
from services.retrieval import seed_demo_knowledge

FLASH_KEY = "overview_flash"

WORKFLOW_STEPS = (
    (
        "1 · Rules detect",
        "Deterministic catalog and invoice checks open one case per exception.",
    ),
    (
        "2 · Agents explain",
        "Schema-validated proposals cite retrieved policy and show risk tiers.",
    ),
    (
        "3 · Humans decide",
        "Approve, edit, reject or escalate with role checks and a reason.",
    ),
    (
        "4 · Code applies",
        "Only approved actions run; every change is audited and feeds skills.",
    ),
)


def _navigate(page: str) -> None:
    st.session_state["workspace_page"] = page


def _seed_demo_catalog() -> str:
    with session_scope() as session:
        result = ingest_catalog(
            session,
            load_demo_catalog(),
            filename="demo_catalog.csv",
        )
    if not result.created:
        return (
            f"Demo catalog is already loaded as source #{result.source.id}; "
            "no duplicate rows or cases were created."
        )
    return (
        f"Loaded demo catalog: {len(result.cases)} cases from "
        f"{len(result.exceptions)} exceptions."
    )


def _seed_demo_invoices() -> str:
    with session_scope() as session:
        result = ingest_invoices(
            session,
            load_demo_invoices(),
            filename="sample_invoices.csv",
        )
    if not result.created:
        return (
            f"Demo invoices are already loaded as source #{result.source.id}; "
            "no duplicate rows or cases were created."
        )
    return (
        f"Loaded demo invoices: {len(result.cases)} cases from "
        f"{len(result.exceptions)} exceptions."
    )


def _seed_demo_knowledge() -> str:
    with session_scope() as session:
        added = seed_demo_knowledge(session)
    if added == 0:
        return "Demo knowledge documents are already loaded."
    return f"Loaded {added} demo knowledge documents."


def render(user: User) -> None:
    st.markdown("### Overview")
    st.caption(
        "Rules detect, agents explain and propose, humans decide, code applies — "
        "and every change is audited."
    )

    flash = st.session_state.pop(FLASH_KEY, None)
    if flash:
        st.success(flash)

    st.markdown("#### How it works")
    step_columns = st.columns(4)
    for column, (title, description) in zip(step_columns, WORKFLOW_STEPS):
        with column:
            st.markdown(f"**{title}**")
            st.caption(description)

    with session_scope() as session:
        snapshot = get_workspace_overview(session)

    st.markdown("#### Workspace snapshot")
    first = st.columns(4)
    with first[0]:
        st.metric("Open cases", snapshot.open_cases)
    with first[1]:
        st.metric("Closed cases", snapshot.closed_cases)
    with first[2]:
        st.metric("Imported sources", snapshot.sources)
    with first[3]:
        st.metric("Knowledge docs", snapshot.knowledge_docs)

    second = st.columns(4)
    with second[0]:
        st.metric("Agent runs", snapshot.agent_runs)
    with second[1]:
        st.metric("Approved skills", snapshot.skills_approved)
    with second[2]:
        st.metric("Pending skill feedback", snapshot.pending_skill_matches)
    with second[3]:
        st.metric("Supplier drafts", snapshot.drafts)

    st.caption(
        f"Signed in as {user.display_name} ({user.role}) · "
        f"AI mode: {get_llm_mode()}"
    )

    st.markdown("#### Quick start")
    if snapshot.cases_total == 0:
        st.info(
            "This workspace is empty. Load the bundled demo data below, or "
            "upload your own CSVs from Data intake or Invoice intake."
        )
    action_columns = st.columns(3)
    with action_columns[0]:
        if st.button("Load demo catalog", key="overview_load_catalog"):
            try:
                st.session_state[FLASH_KEY] = _seed_demo_catalog()
                st.rerun()
            except Exception as exc:
                st.error(f"Could not load the demo catalog: {exc}")
    with action_columns[1]:
        if st.button("Load demo invoices", key="overview_load_invoices"):
            try:
                st.session_state[FLASH_KEY] = _seed_demo_invoices()
                st.rerun()
            except Exception as exc:
                st.error(f"Could not load the demo invoices: {exc}")
    with action_columns[2]:
        if st.button("Load demo knowledge", key="overview_load_knowledge"):
            try:
                st.session_state[FLASH_KEY] = _seed_demo_knowledge()
                st.rerun()
            except Exception as exc:
                st.error(f"Could not load the demo knowledge: {exc}")

    st.markdown("#### Go to work")
    navigation = st.columns(4)
    with navigation[0]:
        st.button(
            "Case inbox",
            key="overview_go_cases",
            type="primary",
            on_click=_navigate,
            args=("Case inbox",),
        )
        st.caption("Review evidence, run agents and decide.")
    with navigation[1]:
        st.button(
            "Knowledge",
            key="overview_go_knowledge",
            on_click=_navigate,
            args=("Knowledge",),
        )
        st.caption("Search policy, playbook and supplier snippets.")
    with navigation[2]:
        st.button(
            "Skills",
            key="overview_go_skills",
            on_click=_navigate,
            args=("Skills",),
        )
        st.caption("Review skill candidates and feedback health.")
    with navigation[3]:
        st.button(
            "Metrics",
            key="overview_go_metrics",
            on_click=_navigate,
            args=("Metrics",),
        )
        st.caption("Track throughput, quality, eval and observability.")
