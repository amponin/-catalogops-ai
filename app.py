import os

import streamlit as st
from dotenv import load_dotenv

from services.agents import get_llm_mode
from services.auth import can, ensure_bootstrap_admin
from services.db import init_db, session_scope
from ui.auth import get_current_user, sign_out
from ui.pages import (
    admin,
    cases,
    drafts,
    intake,
    invoices,
    knowledge,
    login,
    metrics,
    overview,
    skills,
)

load_dotenv()


def _load_streamlit_secrets() -> None:
    """Make Streamlit Cloud secrets visible to the env-based config layer."""
    try:
        for key, value in st.secrets.items():
            if isinstance(value, str) and key not in os.environ:
                os.environ[key] = value
    except Exception:
        # No secrets configured locally; .env or the process env is enough.
        pass


_load_streamlit_secrets()

st.set_page_config(
    page_title="CatalogOps AI",
    page_icon="📦",
    layout="wide",
)

init_db()

with session_scope() as session:
    ensure_bootstrap_admin(session)
    user = get_current_user(session)

if user is None:
    login.render()
    st.stop()

st.title("CatalogOps AI")
st.caption("Human-in-the-loop catalog & order operations desk")

ai_status = get_llm_mode()
if "Production" in ai_status:
    st.success(f"🤖 Connected · {ai_status}")
else:
    st.info(f"🧭 Rule-based fallback active · {ai_status}")

PAGES = {
    "Overview": overview.render,
    "Case inbox": cases.render,
    "Data intake": intake.render,
    "Invoice intake": invoices.render,
    "Knowledge": knowledge.render,
    "Supplier drafts": drafts.render,
    "Skills": skills.render,
    "Metrics": metrics.render,
}
if can(user, "user.manage"):
    PAGES["Users"] = admin.render

page_names = list(PAGES)
if st.session_state.get("workspace_page") not in page_names:
    st.session_state["workspace_page"] = page_names[0]

selected_page = st.sidebar.radio(
    "Workspace",
    page_names,
    key="workspace_page",
)

st.sidebar.divider()
st.sidebar.caption(f"Signed in as {user.display_name}")
st.sidebar.caption(f"{user.email} · {user.role}")
if st.sidebar.button("Sign out"):
    sign_out()
    st.rerun()

PAGES[selected_page](user)
