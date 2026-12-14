"""Knowledge document storage with SQLite FTS5 retrieval."""

from __future__ import annotations

import re
from typing import Any

from sqlalchemy import func, select, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from services.db.models import KnowledgeDoc

FTS_TABLE = "knowledge_docs_fts"


def add_knowledge_doc(
    session: Session,
    *,
    title: str,
    doc_type: str,
    content: str,
    category: str | None = None,
    supplier: str | None = None,
) -> KnowledgeDoc:
    """Store one knowledge document and index it for search."""
    document = KnowledgeDoc(
        title=title.strip(),
        doc_type=doc_type.strip(),
        content=content.strip(),
        category=category.strip() if category else None,
        supplier=supplier.strip() if supplier else None,
    )
    session.add(document)
    session.flush()

    if ensure_fts(session):
        indexed = session.execute(
            text(f"SELECT 1 FROM {FTS_TABLE} WHERE rowid = :id"),
            {"id": document.id},
        ).first()
        if indexed is None:
            session.execute(
                text(
                    f"INSERT INTO {FTS_TABLE}(rowid, title, content) "
                    "VALUES (:id, :title, :content)"
                ),
                {
                    "id": document.id,
                    "title": document.title,
                    "content": document.content,
                },
            )
    return document


def search_knowledge(
    session: Session,
    *,
    query: str,
    doc_type: str | None = None,
    category: str | None = None,
    supplier: str | None = None,
    limit: int = 3,
) -> list[dict[str, Any]]:
    """Search knowledge docs with FTS5, falling back to LIKE."""
    if ensure_fts(session) and _tokens(query):
        try:
            return _fts_search(
                session,
                query=query,
                doc_type=doc_type,
                category=category,
                supplier=supplier,
                limit=limit,
            )
        except OperationalError:
            pass

    return _like_search(
        session,
        query=query,
        doc_type=doc_type,
        category=category,
        supplier=supplier,
        limit=limit,
    )


def ensure_fts(session: Session) -> bool:
    """Create and synchronize the FTS index. Return False if unavailable."""
    bind = session.get_bind()
    if bind.dialect.name != "sqlite":
        return False

    try:
        session.execute(
            text(
                f"CREATE VIRTUAL TABLE IF NOT EXISTS {FTS_TABLE} "
                "USING fts5(title, content)"
            )
        )
        session.execute(
            text(
                f"INSERT INTO {FTS_TABLE}(rowid, title, content) "
                "SELECT id, title, content FROM knowledge_docs "
                f"WHERE id NOT IN (SELECT rowid FROM {FTS_TABLE})"
            )
        )
        return True
    except OperationalError:
        return False


def count_documents(session: Session) -> int:
    return session.scalar(select(func.count()).select_from(KnowledgeDoc)) or 0


def list_documents(session: Session) -> list[KnowledgeDoc]:
    return list(
        session.scalars(
            select(KnowledgeDoc).order_by(KnowledgeDoc.id.desc())
        )
    )


def _fts_search(
    session: Session,
    *,
    query: str,
    doc_type: str | None,
    category: str | None,
    supplier: str | None,
    limit: int,
) -> list[dict[str, Any]]:
    fts_query = " OR ".join(_tokens(query))
    statement = text(
        f"""
        SELECT d.id, d.title, d.doc_type, d.category, d.supplier,
               snippet({FTS_TABLE}, 1, '[', ']', '…', 24) AS snippet,
               bm25({FTS_TABLE}) AS rank
        FROM {FTS_TABLE}
        JOIN knowledge_docs d ON d.id = {FTS_TABLE}.rowid
        WHERE {FTS_TABLE} MATCH :query
          AND (:doc_type IS NULL OR d.doc_type = :doc_type)
          AND (:category IS NULL OR d.category = :category)
          AND (:supplier IS NULL OR d.supplier = :supplier)
        ORDER BY rank
        LIMIT :limit
        """
    )
    rows = session.execute(
        statement,
        {
            "query": fts_query,
            "doc_type": doc_type,
            "category": category,
            "supplier": supplier,
            "limit": limit,
        },
    ).mappings()
    return [dict(row) for row in rows]


def _like_search(
    session: Session,
    *,
    query: str,
    doc_type: str | None,
    category: str | None,
    supplier: str | None,
    limit: int,
) -> list[dict[str, Any]]:
    statement = select(KnowledgeDoc).order_by(KnowledgeDoc.id.desc())
    if query.strip():
        pattern = f"%{query.strip()}%"
        statement = statement.where(
            KnowledgeDoc.title.ilike(pattern)
            | KnowledgeDoc.content.ilike(pattern)
        )
    if doc_type:
        statement = statement.where(KnowledgeDoc.doc_type == doc_type)
    if category:
        statement = statement.where(KnowledgeDoc.category == category)
    if supplier:
        statement = statement.where(KnowledgeDoc.supplier == supplier)

    documents = list(session.scalars(statement.limit(limit)))
    return [
        {
            "id": document.id,
            "title": document.title,
            "doc_type": document.doc_type,
            "category": document.category,
            "supplier": document.supplier,
            "snippet": document.content[:300],
            "rank": None,
        }
        for document in documents
    ]


def _tokens(query: str) -> list[str]:
    return re.findall(r"[A-Za-z0-9_]+", query)
