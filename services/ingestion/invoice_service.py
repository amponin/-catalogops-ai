"""Invoice ingestion pipeline for Slice 6."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import pandas as pd
from sqlalchemy.orm import Session

from services.cases.case_repository import create_cases_from_exceptions
from services.db.models import Case, Invoice, Source
from services.ingestion.source_registry import (
    hash_bytes,
    hash_dataframe,
    register_source,
)
from services.validation import validate_invoices


@dataclass(frozen=True)
class InvoiceIngestionResult:
    source: Source
    exceptions: list[dict]
    cases: list[Case]
    invoices: list[Invoice]
    created: bool = True


def ingest_invoices(
    session: Session,
    invoices: pd.DataFrame,
    *,
    filename: str,
    content: bytes | None = None,
) -> InvoiceIngestionResult:
    """Register an invoice file, validate it and open one case per issue."""
    content_hash = (
        hash_bytes(content)
        if content is not None
        else hash_dataframe(invoices)
    )
    registration = register_source(
        session,
        filename=filename,
        content_hash=content_hash,
        row_count=len(invoices),
        source_type="invoice",
    )
    source = registration.source
    if not registration.created:
        return InvoiceIngestionResult(
            source=source,
            exceptions=[],
            cases=[],
            invoices=[],
            created=False,
        )

    exceptions = validate_invoices(invoices)
    rows = _persist_invoices(session, source.id, invoices)
    cases = create_cases_from_exceptions(
        session,
        source_id=source.id,
        exceptions=exceptions,
    )
    return InvoiceIngestionResult(
        source=source,
        exceptions=exceptions,
        cases=cases,
        invoices=rows,
        created=True,
    )


def _persist_invoices(
    session: Session,
    source_id: int,
    invoices: pd.DataFrame,
) -> list[Invoice]:
    rows: list[Invoice] = []

    for row_number, (_, row) in enumerate(invoices.iterrows()):
        quantity = pd.to_numeric(row.get("quantity"), errors="coerce")
        unit_price = pd.to_numeric(row.get("unit_price"), errors="coerce")
        total = pd.to_numeric(row.get("total"), errors="coerce")
        invoice = Invoice(
            source_id=source_id,
            row_number=row_number,
            invoice_number=_optional_text(row.get("invoice_number")),
            supplier_name=_optional_text(row.get("supplier_name")),
            sku=_optional_text(row.get("sku")),
            quantity=None if pd.isna(quantity) else float(quantity),
            unit_price=None if pd.isna(unit_price) else float(unit_price),
            total=None if pd.isna(total) else float(total),
            currency=_optional_text(row.get("currency")),
            due_date=_optional_text(row.get("due_date")),
            raw_json={
                str(key): _json_safe(value) for key, value in row.items()
            },
        )
        session.add(invoice)
        rows.append(invoice)

    session.flush()
    return rows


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
