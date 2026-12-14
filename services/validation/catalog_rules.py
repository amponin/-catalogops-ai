"""Deterministic catalog validation rules.

Rules detect and describe the problem. They never decide on a resolution and
never call an LLM.
"""

from __future__ import annotations

import re
from typing import Any

import pandas as pd

from services.validation.common import (
    build_issue as _issue,
    clean_text as _text,
    json_safe as _json_safe,
)
from services.validation_rules import REQUIRED_COLUMNS

EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

RULE_MISSING_COLUMNS = "catalog.missing_columns"
RULE_MISSING_SKU = "catalog.missing_sku"
RULE_DUPLICATE_SKU = "catalog.duplicate_sku"
RULE_MISSING_NAME = "catalog.missing_name"
RULE_MISSING_CATEGORY = "catalog.missing_category"
RULE_INVALID_PRICE = "catalog.invalid_price"
RULE_INVALID_STOCK = "catalog.invalid_stock"
RULE_MISSING_SUPPLIER_EMAIL = "catalog.missing_supplier_email"
RULE_INVALID_SUPPLIER_EMAIL = "catalog.invalid_supplier_email"


def validate_columns(catalog: pd.DataFrame) -> list[str]:
    """Return required columns missing from the catalog."""
    return [
        column for column in REQUIRED_COLUMNS if column not in catalog.columns
    ]


def validate_catalog(catalog: pd.DataFrame) -> list[dict[str, Any]]:
    """Return one exception record for each catalog problem."""
    missing_columns = validate_columns(catalog)

    if missing_columns:
        return [
            _issue(
                rule_id=RULE_MISSING_COLUMNS,
                entity_type="source",
                entity_id="catalog",
                severity="high",
                issue_type="Missing columns",
                description=(
                    "The catalog is missing required columns: "
                    + ", ".join(missing_columns)
                ),
                suggested_action=(
                    "Ask the supplier to provide the missing columns."
                ),
                field="columns",
                observed=missing_columns,
                evidence={"missing_columns": missing_columns},
            )
        ]

    duplicate_skus = _duplicate_skus(catalog)
    exceptions: list[dict[str, Any]] = []

    for row_index, row in catalog.iterrows():
        sku = _text(row.get("sku"))
        name = _text(row.get("name"))
        category = _text(row.get("category"))
        supplier_email = _text(row.get("supplier_email"))

        price = pd.to_numeric(row.get("price"), errors="coerce")
        stock = pd.to_numeric(row.get("stock"), errors="coerce")

        if not sku:
            exceptions.append(
                _item_issue(
                    rule_id=RULE_MISSING_SKU,
                    sku="N/A",
                    severity="high",
                    issue_type="Missing SKU",
                    description="The product does not have a SKU.",
                    suggested_action=(
                        "Ask the supplier to provide a unique SKU."
                    ),
                    field="sku",
                    observed=row.get("sku"),
                    row_index=row_index,
                )
            )
            continue

        if sku in duplicate_skus:
            exceptions.append(
                _item_issue(
                    rule_id=RULE_DUPLICATE_SKU,
                    sku=sku,
                    severity="high",
                    issue_type="Duplicate SKU",
                    description="This SKU appears more than once.",
                    suggested_action=(
                        "Ask the supplier to confirm the correct SKU."
                    ),
                    field="sku",
                    observed=sku,
                    row_index=row_index,
                )
            )

        if not name:
            exceptions.append(
                _item_issue(
                    rule_id=RULE_MISSING_NAME,
                    sku=sku,
                    severity="medium",
                    issue_type="Missing product name",
                    description="The product name is missing.",
                    suggested_action=(
                        "Ask the supplier to provide the product name."
                    ),
                    field="name",
                    observed=row.get("name"),
                    row_index=row_index,
                )
            )

        if not category:
            exceptions.append(
                _item_issue(
                    rule_id=RULE_MISSING_CATEGORY,
                    sku=sku,
                    severity="medium",
                    issue_type="Missing category",
                    description="The product category is missing.",
                    suggested_action=(
                        "Ask the supplier to confirm the product category."
                    ),
                    field="category",
                    observed=row.get("category"),
                    row_index=row_index,
                )
            )

        if pd.isna(price):
            exceptions.append(
                _item_issue(
                    rule_id=RULE_INVALID_PRICE,
                    sku=sku,
                    severity="high",
                    issue_type="Invalid price",
                    description="The price is missing or is not a number.",
                    suggested_action=(
                        "Ask the supplier to confirm the price and currency."
                    ),
                    field="price",
                    observed=row.get("price"),
                    row_index=row_index,
                )
            )
        elif price <= 0:
            exceptions.append(
                _item_issue(
                    rule_id=RULE_INVALID_PRICE,
                    sku=sku,
                    severity="high",
                    issue_type="Invalid price",
                    description="The price must be greater than zero.",
                    suggested_action=(
                        "Ask the supplier to provide a valid positive price."
                    ),
                    field="price",
                    observed=row.get("price"),
                    row_index=row_index,
                )
            )

        if pd.isna(stock):
            exceptions.append(
                _item_issue(
                    rule_id=RULE_INVALID_STOCK,
                    sku=sku,
                    severity="medium",
                    issue_type="Invalid stock",
                    description="The stock value is missing or invalid.",
                    suggested_action=(
                        "Ask the supplier to confirm the stock quantity."
                    ),
                    field="stock",
                    observed=row.get("stock"),
                    row_index=row_index,
                )
            )
        elif stock < 0:
            exceptions.append(
                _item_issue(
                    rule_id=RULE_INVALID_STOCK,
                    sku=sku,
                    severity="medium",
                    issue_type="Invalid stock",
                    description="Stock cannot be negative.",
                    suggested_action=(
                        "Ask the supplier to confirm the stock quantity."
                    ),
                    field="stock",
                    observed=row.get("stock"),
                    row_index=row_index,
                )
            )

        if not supplier_email:
            exceptions.append(
                _item_issue(
                    rule_id=RULE_MISSING_SUPPLIER_EMAIL,
                    sku=sku,
                    severity="high",
                    issue_type="Missing supplier email",
                    description="The supplier email is missing.",
                    suggested_action=(
                        "Ask the supplier to provide a contact email."
                    ),
                    field="supplier_email",
                    observed=row.get("supplier_email"),
                    row_index=row_index,
                )
            )
        elif not EMAIL_PATTERN.match(supplier_email):
            exceptions.append(
                _item_issue(
                    rule_id=RULE_INVALID_SUPPLIER_EMAIL,
                    sku=sku,
                    severity="high",
                    issue_type="Invalid supplier email",
                    description="The supplier email format is invalid.",
                    suggested_action=(
                        "Ask the supplier to confirm a valid email address."
                    ),
                    field="supplier_email",
                    observed=row.get("supplier_email"),
                    row_index=row_index,
                )
            )

    return exceptions


def _duplicate_skus(catalog: pd.DataFrame) -> set[str]:
    counts = catalog["sku"].astype(str).str.strip().value_counts()
    return set(counts[counts > 1].index)


def _item_issue(
    *,
    rule_id: str,
    sku: str,
    severity: str,
    issue_type: str,
    description: str,
    suggested_action: str,
    field: str,
    observed: Any,
    row_index: Any,
) -> dict[str, Any]:
    return _issue(
        rule_id=rule_id,
        entity_type="catalog_item",
        entity_id=sku,
        severity=severity,
        issue_type=issue_type,
        description=description,
        suggested_action=suggested_action,
        field=field,
        observed=observed,
        evidence={
            "row_index": _json_safe(row_index),
            "field": field,
            "observed": _json_safe(observed),
        },
    )
