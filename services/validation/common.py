"""Shared helpers for deterministic validation rules."""

from __future__ import annotations

import math
from typing import Any


def clean_text(value: Any) -> str:
    if value is None:
        return ""
    text = str(value).strip()
    return "" if text.lower() == "nan" else text


def json_safe(value: Any) -> Any:
    """Convert pandas/numpy scalars into JSON-serializable values."""
    if value is None:
        return None
    if hasattr(value, "item"):
        value = value.item()
    if isinstance(value, float) and math.isnan(value):
        return None
    if isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, (list, tuple, set)):
        return [json_safe(item) for item in value]
    return str(value)


def build_issue(
    *,
    rule_id: str,
    entity_type: str,
    entity_id: str,
    severity: str,
    issue_type: str,
    description: str,
    suggested_action: str,
    field: str,
    observed: Any,
    evidence: dict[str, Any],
) -> dict[str, Any]:
    """Build a v3 exception while keeping the v2 UI keys available."""
    observed_value = json_safe(observed)
    return {
        "rule_id": rule_id,
        "entity_type": entity_type,
        "entity_id": entity_id,
        "sku": entity_id,
        "issue_type": issue_type,
        "severity": severity,
        "field": field,
        "observed": observed_value,
        "issue_description": description,
        "suggested_action": suggested_action,
        "evidence": {
            **evidence,
            "description": description,
        },
        "status": "Open",
    }
