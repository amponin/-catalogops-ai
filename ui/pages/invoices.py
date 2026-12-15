"""Invoice intake."""

import pandas as pd
import streamlit as st
from pandas.errors import EmptyDataError

from services.data_loader import load_demo_invoices, load_invoices
from services.db import session_scope
from services.db.models import User
from services.exporter import dataframe_to_csv_bytes
from services.ingestion import ingest_invoices


def load_new_invoices(
    invoices: pd.DataFrame,
    filename: str,
    content: bytes | None = None,
) -> None:
    with session_scope() as session:
        result = ingest_invoices(
            session,
            invoices,
            filename=filename,
            content=content,
        )
    st.session_state["invoices"] = invoices
    st.session_state["invoice_exceptions"] = result.exceptions
    st.session_state["invoice_ingest_created"] = result.created
    st.session_state["invoice_ingest_source_id"] = result.source.id


def render(_user: User) -> None:
    st.markdown("### Invoice intake")

    columns = st.columns(2)
    with columns[0]:
        uploaded_file = st.file_uploader(
            "Upload invoice CSV",
            type=["csv"],
            key="invoice_upload",
        )
    with columns[1]:
        if st.button("Load demo invoices"):
            load_new_invoices(
                load_demo_invoices(),
                filename="sample_invoices.csv",
            )
            st.session_state["invoice_loaded_source"] = "demo"

    if uploaded_file is not None:
        uploaded_name = uploaded_file.name
        if (
            st.session_state.get("invoice_loaded_source")
            != f"upload:{uploaded_name}"
        ):
            try:
                invoices = load_invoices(uploaded_file)
                if invoices.empty:
                    st.error("The uploaded invoice file has no rows.")
                    st.stop()
                load_new_invoices(
                    invoices,
                    filename=uploaded_name,
                    content=uploaded_file.getvalue(),
                )
                st.session_state["invoice_loaded_source"] = (
                    f"upload:{uploaded_name}"
                )
            except EmptyDataError:
                st.error("The uploaded invoice file is empty.")
                st.stop()
            except Exception:
                st.error("The invoice file could not be read as CSV.")
                st.stop()

    if "invoices" not in st.session_state:
        st.info(
            "Upload an invoice CSV or click **Load demo invoices**. "
            "Each detected issue becomes a case in the inbox."
        )
        return

    invoices = st.session_state["invoices"]
    exceptions = st.session_state["invoice_exceptions"]

    if not st.session_state.get("invoice_ingest_created", True):
        st.warning(
            "This exact file was already ingested as source "
            f"#{st.session_state.get('invoice_ingest_source_id')}. "
            "No duplicate rows or cases were created."
        )
        st.markdown("#### Invoice preview")
        st.dataframe(invoices, use_container_width=True)
        st.info("Open **Case inbox** to work the existing cases.")
        return

    metrics = st.columns(3)
    with metrics[0]:
        st.metric("Invoice lines", len(invoices))
    with metrics[1]:
        st.metric("Exceptions", len(exceptions))
    with metrics[2]:
        st.metric("Cases created", len(exceptions))

    st.markdown("#### Invoice preview")
    st.dataframe(invoices, use_container_width=True)

    st.markdown("#### Invoice exceptions")
    if not exceptions:
        st.success("No invoice exceptions found.")
        return

    frame = pd.DataFrame(exceptions).drop(
        columns=["evidence"],
        errors="ignore",
    )
    if "observed" in frame.columns:
        frame["observed"] = frame["observed"].map(
            lambda value: "" if value is None else str(value)
        )
    st.dataframe(frame, use_container_width=True, hide_index=True)

    st.download_button(
        "Download invoice exception report",
        data=dataframe_to_csv_bytes(pd.DataFrame(exceptions)),
        file_name="invoice_exceptions.csv",
        mime="text/csv",
    )

    st.info("Open **Case inbox** to analyze and resolve invoice cases.")
