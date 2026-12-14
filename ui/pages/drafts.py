"""Supplier draft review and export."""

import pandas as pd
import streamlit as st

from services.db import session_scope
from services.db.models import User
from services.drafts import list_drafts


def render(_user: User) -> None:
    st.markdown("### Supplier drafts")
    st.caption(
        "Drafts are stored for review only. CatalogOps never sends them."
    )

    with session_scope() as session:
        drafts = list_drafts(session)
        if not drafts:
            st.info(
                "No drafts yet. Open a case and click "
                "**Generate supplier draft**."
            )
            return

        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "ID": draft.id,
                        "Case": draft.case_id,
                        "Subject": draft.subject,
                        "Status": draft.status,
                        "Fallback": draft.used_fallback,
                    }
                    for draft in drafts
                ]
            ),
            use_container_width=True,
            hide_index=True,
        )

        draft_by_id = {draft.id: draft for draft in drafts}
        selected_id = st.selectbox(
            "Select a draft",
            list(draft_by_id),
            format_func=lambda draft_id: (
                f"#{draft_id} · {draft_by_id[draft_id].subject}"
            ),
        )
        draft = draft_by_id[selected_id]

        st.markdown(f"#### {draft.subject}")
        st.caption(f"Case #{draft.case_id} · {draft.status} · not sent")
        st.text_area(
            "Draft body",
            value=draft.body,
            height=260,
            key=f"draft_body_{draft.id}",
        )
        st.download_button(
            "Download draft (.txt)",
            data=f"{draft.subject}\n\n{draft.body}".encode("utf-8"),
            file_name=f"supplier_draft_case_{draft.case_id}.txt",
            mime="text/plain",
        )
