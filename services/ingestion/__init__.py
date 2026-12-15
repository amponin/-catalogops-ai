"""Ingestion package."""

from services.ingestion.invoice_service import (
    InvoiceIngestionResult,
    ingest_invoices,
)
from services.ingestion.service import IngestionResult, ingest_catalog
from services.ingestion.source_registry import (
    SourceRegistration,
    hash_bytes,
    hash_dataframe,
    register_source,
)

__all__ = [
    "IngestionResult",
    "InvoiceIngestionResult",
    "SourceRegistration",
    "hash_bytes",
    "hash_dataframe",
    "ingest_catalog",
    "ingest_invoices",
    "register_source",
]
