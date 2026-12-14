"""Case-aware retrieval helpers."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from services.cases.case_repository import CaseView
from services.db.models import CatalogItem
from services.retrieval.knowledge_repository import search_knowledge


def retrieve_for_case(
    session: Session,
    view: CaseView,
    *,
    limit: int = 3,
) -> list[dict[str, Any]]:
    """Find the most relevant policy/playbook snippets for one case."""
    item = session.scalar(
        select(CatalogItem)
        .where(CatalogItem.sku == view.exception.entity_id)
        .order_by(CatalogItem.id.desc())
    )

    terms = [
        view.exception.rule_id.replace(".", " ").replace("_", " "),
        view.exception.field or "",
        str(view.exception.evidence_json.get("description", "")),
    ]
    if item is not None:
        terms.extend(
            [
                item.category or "",
                item.supplier_email or "",
            ]
        )

    query = " ".join(term for term in terms if term)
    docs = search_knowledge(session, query=query, limit=limit)
    for document in docs:
        document["snippet"] = str(document.get("snippet", ""))[:300]
    return docs
