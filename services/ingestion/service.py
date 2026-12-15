"""Catalog ingestion pipeline for Slice 1."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import pandas as pd
from sqlalchemy.orm import Session

from services.cases.case_repository import create_cases_from_exceptions
from services.db.models import Case, CatalogItem, Source
from services.ingestion.source_registry import (
    hash_bytes,
    hash_dataframe,
    register_source,
)
from services.validation import validate_catalog


@dataclass(frozen=True)
class IngestionResult:
    """Rows written by one catalog ingestion."""

    source: Source
    exceptions: list[dict]
    cases: list[Case]
    items: list[CatalogItem]
    created: bool = True


def ingest_catalog(
    session: Session,
    catalog: pd.DataFrame,
    *,
    filename: str,
    content: bytes | None = None,
    source_type: str = "catalog",
) -> IngestionResult:
    """Register a catalog, detect exceptions and open one case per exception.

    The caller owns the transaction. Use ``services.db.session_scope`` in
    application code, or commit explicitly in tests.
    """
    content_hash = (
        hash_bytes(content)
        if content is not None
        else hash_dataframe(catalog)
    )
    registration = register_source(
        session,
        filename=filename,
        content_hash=content_hash,
        row_count=len(catalog),
        source_type=source_type,
    )
    source = registration.source
    if not registration.created:
        return IngestionResult(
            source=source,
            exceptions=[],
            cases=[],
            items=[],
            created=False,
        )

    exceptions = validate_catalog(catalog)
    items = _persist_catalog_items(session, source.id, catalog)
    cases = create_cases_from_exceptions(
        session,
        source_id=source.id,
        exceptions=exceptions,
    )
    return IngestionResult(
        source=source,
        exceptions=exceptions,
        cases=cases,
        items=items,
        created=True,
    )


def _persist_catalog_items(
    session: Session,
    source_id: int,
    catalog: pd.DataFrame,
) -> list[CatalogItem]:
    items: list[CatalogItem] = []

    for row_number, (_, row) in enumerate(catalog.iterrows()):
        price = pd.to_numeric(row.get("price"), errors="coerce")
        stock = pd.to_numeric(row.get("stock"), errors="coerce")
        item = CatalogItem(
            source_id=source_id,
            row_number=row_number,
            sku=_optional_text(row.get("sku")),
            name=_optional_text(row.get("name")),
            category=_optional_text(row.get("category")),
            price=None if pd.isna(price) else float(price),
            currency=_optional_text(row.get("currency")),
            stock=None if pd.isna(stock) else int(stock),
            supplier_email=_optional_text(row.get("supplier_email")),
            raw_json={
                str(key): _json_safe(value) for key, value in row.items()
            },
        )
        session.add(item)
        items.append(item)

    session.flush()
    return items


def _optional_text(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text or text.lower() == "nan":
        return None
    return text


def _json_safe(value: Any) -> Any:
    if value is None:
        return None
    if hasattr(value, "item"):
        value = value.item()
    if isinstance(value, float) and pd.isna(value):
        return None
    if isinstance(value, (str, int, float, bool)):
        return value
    return str(value)
