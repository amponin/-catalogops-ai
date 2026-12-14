"""Seed the local demo knowledge corpus."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from services.db.models import KnowledgeDoc
from services.retrieval.knowledge_repository import add_knowledge_doc

DEMO_KNOWLEDGE_PATH = Path("data/knowledge_docs.csv")


def seed_demo_knowledge(session: Session) -> int:
    """Add missing demo knowledge documents. Returns the number added."""
    if not DEMO_KNOWLEDGE_PATH.exists():
        return 0

    corpus = pd.read_csv(DEMO_KNOWLEDGE_PATH)
    existing_titles = set(
        session.scalars(select(KnowledgeDoc.title))
    )
    added = 0

    for _, row in corpus.iterrows():
        title = str(row.get("title", "")).strip()
        if not title or title in existing_titles:
            continue
        add_knowledge_doc(
            session,
            title=title,
            doc_type=str(row.get("doc_type", "policy")).strip() or "policy",
            category=_optional(row.get("category")),
            supplier=_optional(row.get("supplier")),
            content=str(row.get("content", "")).strip(),
        )
        added += 1

    return added


def _optional(value) -> str | None:
    if value is None or pd.isna(value):
        return None
    text = str(value).strip()
    return text or None
