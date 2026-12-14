import os

import streamlit as st
from dotenv import load_dotenv

from services.agents import get_llm_mode
from services.db import init_db
from ui.pages import cases, drafts, intake, invoices, knowledge, metrics, skills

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

st.title("CatalogOps AI")
st.subheader("Human-in-the-loop catalog & order operations desk")

ai_status = get_llm_mode()
if "Production" in ai_status:
    st.success(f"🤖 Connected: {ai_status}")
else:
    st.warning(f"⚠️ Failover Activated: {ai_status}")

PAGES = {
    "Case inbox": cases.render,
    "Data intake": intake.render,
    "Invoice intake": invoices.render,
    "Knowledge": knowledge.render,
    "Supplier drafts": drafts.render,
    "Skills": skills.render,
    "Metrics": metrics.render,
}

selected_page = st.sidebar.radio("Workspace", list(PAGES))
PAGES[selected_page]()
