"""Deterministic invoice validation rules."""

from __future__ import annotations

from typing import Any

import pandas as pd

from services.validation.common import (
    build_issue as _issue,
    clean_text as _text,
    json_safe as _json_safe,
)
from services.validation_rules import VALID_CURRENCIES

REQUIRED_INVOICE_COLUMNS = [
    "invoice_number",
    "supplier_name",
    "sku",
    "quantity",
    "unit_price",
    "total",
    "currency",
    "due_date",
]

RULE_MISSING_COLUMNS = "invoice.missing_columns"
RULE_MISSING_NUMBER = "invoice.missing_invoice_number"
RULE_DUPLICATE_NUMBER = "invoice.duplicate_invoice_number"
RULE_MISSING_SUPPLIER = "invoice.missing_supplier"
RULE_MISSING_SKU = "invoice.missing_sku"
RULE_INVALID_QUANTITY = "invoice.invalid_quantity"
RULE_INVALID_UNIT_PRICE = "invoice.invalid_unit_price"
RULE_INVALID_TOTAL = "invoice.invalid_total"
RULE_INVALID_CURRENCY = "invoice.invalid_currency"
RULE_INVALID_DUE_DATE = "invoice.invalid_due_date"


def validate_invoice_columns(catalog: pd.DataFrame) -> list[str]:
    return [
        column
        for column in REQUIRED_INVOICE_COLUMNS
        if column not in catalog.columns
    ]


def validate_invoices(catalog: pd.DataFrame) -> list[dict[str, Any]]:
    """Return one exception record for each invoice problem."""
    missing_columns = validate_invoice_columns(catalog)
    if missing_columns:
        return [
            _issue(
                rule_id=RULE_MISSING_COLUMNS,
                entity_type="source",
                entity_id="invoice_source",
                severity="high",
                issue_type="Missing invoice columns",
                description=(
                    "The invoice file is missing required columns: "
                    + ", ".join(missing_columns)
                ),
                suggested_action=(
                    "Ask the supplier to provide a corrected invoice file."
                ),
                field="columns",
                observed=missing_columns,
                evidence={"missing_columns": missing_columns},
            )
        ]

    duplicate_numbers = _duplicates(catalog["invoice_number"])
    exceptions: list[dict[str, Any]] = []

    for row_index, row in catalog.iterrows():
        invoice_number = _text(row.get("invoice_number"))
        entity_id = invoice_number or f"row-{row_index + 1}"
        supplier_name = _text(row.get("supplier_name"))
        sku = _text(row.get("sku"))
        currency = _text(row.get("currency"))
        quantity = pd.to_numeric(row.get("quantity"), errors="coerce")
        unit_price = pd.to_numeric(row.get("unit_price"), errors="coerce")
        total = pd.to_numeric(row.get("total"), errors="coerce")
        due_date = pd.to_datetime(row.get("due_date"), errors="coerce")

        if not invoice_number:
            exceptions.append(
                _invoice_issue(
                    RULE_MISSING_NUMBER,
                    entity_id,
                    "high",
                    "Missing invoice number",
                    "The invoice number is missing.",
                    "Ask the supplier for a unique invoice number.",
                    "invoice_number",
                    row.get("invoice_number"),
                    row_index,
                )
            )
        elif invoice_number in duplicate_numbers:
            exceptions.append(
                _invoice_issue(
                    RULE_DUPLICATE_NUMBER,
                    entity_id,
                    "high",
                    "Duplicate invoice number",
                    "This invoice number appears more than once.",
                    "Ask the supplier to confirm the correct invoice.",
                    "invoice_number",
                    invoice_number,
                    row_index,
                )
            )

        if not supplier_name:
            exceptions.append(
                _invoice_issue(
                    RULE_MISSING_SUPPLIER,
                    entity_id,
                    "high",
                    "Missing supplier",
                    "The supplier name is missing.",
                    "Ask the supplier to confirm the invoicing entity.",
                    "supplier_name",
                    row.get("supplier_name"),
                    row_index,
                )
            )

        if not sku:
            exceptions.append(
                _invoice_issue(
                    RULE_MISSING_SKU,
                    entity_id,
                    "high",
                    "Missing SKU",
                    "The invoice line has no SKU.",
                    "Ask the supplier to include the purchased SKU.",
                    "sku",
                    row.get("sku"),
                    row_index,
                )
            )

        if pd.isna(quantity) or quantity <= 0:
            exceptions.append(
                _invoice_issue(
                    RULE_INVALID_QUANTITY,
                    entity_id,
                    "high",
                    "Invalid quantity",
                    "The invoice quantity is missing or not positive.",
                    "Ask the supplier to confirm the invoiced quantity.",
                    "quantity",
                    row.get("quantity"),
                    row_index,
                )
            )

        if pd.isna(unit_price) or unit_price <= 0:
            exceptions.append(
                _invoice_issue(
                    RULE_INVALID_UNIT_PRICE,
                    entity_id,
                    "high",
                    "Invalid unit price",
                    "The invoice unit price is missing or not positive.",
                    "Ask the supplier to confirm the agreed unit price.",
                    "unit_price",
                    row.get("unit_price"),
                    row_index,
                )
            )

        if (
            not pd.isna(quantity)
            and not pd.isna(unit_price)
            and quantity > 0
            and unit_price > 0
        ):
            expected_total = float(quantity) * float(unit_price)
            if pd.isna(total) or abs(float(total) - expected_total) > 0.01:
                exceptions.append(
                    _invoice_issue(
                        RULE_INVALID_TOTAL,
                        entity_id,
                        "medium",
                        "Invoice total mismatch",
                        (
                            "The invoice total does not match quantity "
                            "times unit price."
                        ),
                        "Ask the supplier to correct the invoice total.",
                        "total",
                        row.get("total"),
                        row_index,
                        expected=round(expected_total, 2),
                    )
                )

        if currency.upper() not in VALID_CURRENCIES:
            exceptions.append(
                _invoice_issue(
                    RULE_INVALID_CURRENCY,
                    entity_id,
                    "medium",
                    "Invalid invoice currency",
                    "The invoice currency is missing or unsupported.",
                    "Ask the supplier to confirm the billing currency.",
                    "currency",
                    row.get("currency"),
                    row_index,
                )
            )

        if pd.isna(due_date):
            exceptions.append(
                _invoice_issue(
                    RULE_INVALID_DUE_DATE,
                    entity_id,
                    "medium",
                    "Invalid due date",
                    "The invoice due date is missing or not a valid date.",
                    "Ask the supplier to confirm the payment due date.",
                    "due_date",
                    row.get("due_date"),
                    row_index,
                )
            )

    return exceptions


def _invoice_issue(
    rule_id: str,
    entity_id: str,
    severity: str,
    issue_type: str,
    description: str,
    suggested_action: str,
    field: str,
    observed: Any,
    row_index: Any,
    *,
    expected: Any = None,
) -> dict[str, Any]:
    evidence = {
        "row_index": _json_safe(row_index),
        "field": field,
        "observed": _json_safe(observed),
    }
    if expected is not None:
        evidence["expected"] = expected
    return _issue(
        rule_id=rule_id,
        entity_type="invoice",
        entity_id=entity_id,
        severity=severity,
        issue_type=issue_type,
        description=description,
        suggested_action=suggested_action,
        field=field,
        observed=observed,
        evidence=evidence,
    )


def _duplicates(series: pd.Series) -> set[str]:
    values = series.astype(str).str.strip()
    values = values[values != ""]
    counts = values.value_counts()
    return set(counts[counts > 1].index)
