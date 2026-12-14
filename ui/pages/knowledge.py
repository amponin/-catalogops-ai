"""Knowledge base and retrieval search."""

import pandas as pd
import streamlit as st

from services.db import session_scope
from services.db.models import User
from services.retrieval import (
    add_knowledge_doc,
    count_documents,
    list_documents,
    search_knowledge,
    seed_demo_knowledge,
)


def render(_user: User) -> None:
    st.markdown("### Knowledge base")

    flash = st.session_state.pop("knowledge_flash", None)
    if flash:
        st.success(flash)

    changed = False

    with session_scope() as session:
        header = st.columns([2, 1, 1])
        with header[0]:
            st.metric("Documents", count_documents(session))
        with header[1]:
            if st.button("Load demo knowledge"):
                added = seed_demo_knowledge(session)
                st.session_state["knowledge_flash"] = (
                    f"Added {added} demo knowledge documents."
                )
                changed = True

        with st.expander("Add a knowledge document"):
            title = st.text_input("Title", key="knowledge_title")
            doc_type = st.selectbox(
                "Document type",
                ["policy", "playbook", "supplier_note", "other"],
                key="knowledge_type",
            )
            category = st.text_input(
                "Category (optional)",
                key="knowledge_category",
            )
            supplier = st.text_input(
                "Supplier (optional)",
                key="knowledge_supplier",
            )
            content = st.text_area(
                "Content",
                key="knowledge_content",
                height=180,
            )
            if st.button("Save document", key="knowledge_save"):
                if not title.strip() or not content.strip():
                    st.error("Title and content are required.")
                else:
                    add_knowledge_doc(
                        session,
                        title=title,
                        doc_type=doc_type,
                        content=content,
                        category=category or None,
                        supplier=supplier or None,
                    )
                    st.session_state["knowledge_flash"] = (
                        f"Saved '{title}'."
                    )
                    changed = True

        st.markdown("#### Search")
        query = st.text_input(
            "Query",
            value="missing price",
            key="knowledge_query",
        )
        filter_columns = st.columns(3)
        with filter_columns[0]:
            doc_type_filter = st.selectbox(
                "Filter type",
                ["All", "policy", "playbook", "supplier_note", "other"],
                key="knowledge_filter_type",
            )
        with filter_columns[1]:
            category_filter = st.text_input(
                "Filter category",
                key="knowledge_filter_category",
            )
        with filter_columns[2]:
            supplier_filter = st.text_input(
                "Filter supplier",
                key="knowledge_filter_supplier",
            )

        results = search_knowledge(
            session,
            query=query,
            doc_type=None if doc_type_filter == "All" else doc_type_filter,
            category=category_filter or None,
            supplier=supplier_filter or None,
            limit=5,
        )

        if not results:
            st.warning("No knowledge documents matched.")
        else:
            for result in results:
                st.markdown(f"**{result['title']}** · {result['doc_type']}")
                st.caption(
                    f"doc:{result['id']} · "
                    f"{result.get('category') or 'no category'} · "
                    f"{result.get('supplier') or 'no supplier'}"
                )
                st.write(result["snippet"])

        st.markdown("#### Documents")
        documents = list_documents(session)
        if documents:
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "ID": document.id,
                            "Title": document.title,
                            "Type": document.doc_type,
                            "Category": document.category or "",
                            "Supplier": document.supplier or "",
                        }
                        for document in documents
                    ]
                ),
                use_container_width=True,
                hide_index=True,
            )
        else:
            st.info("No knowledge documents yet.")

    if changed:
        st.rerun()
