"""Source registration and file hashing."""

from __future__ import annotations

import hashlib

import pandas as pd
from sqlalchemy.orm import Session

from services.audit.repository import record_event
from services.db.models import Source


def hash_bytes(content: bytes) -> str:
    """Return the SHA-256 hash for raw file content."""
    return hashlib.sha256(content).hexdigest()


def hash_dataframe(catalog: pd.DataFrame) -> str:
    """Return a stable content hash when raw file bytes are unavailable."""
    content = catalog.to_csv(index=False).encode("utf-8")
    return hash_bytes(content)


def register_source(
    session: Session,
    *,
    filename: str,
    content_hash: str,
    row_count: int,
    source_type: str = "catalog",
) -> Source:
    """Register one uploaded source and audit the registration."""
    source = Source(
        filename=filename,
        content_hash=content_hash,
        row_count=row_count,
        source_type=source_type,
    )
    session.add(source)
    session.flush()

    record_event(
        session,
        event_type="source.registered",
        payload={
            "source_id": source.id,
            "filename": source.filename,
            "content_hash": source.content_hash,
            "row_count": source.row_count,
            "source_type": source.source_type,
        },
    )
    return source
