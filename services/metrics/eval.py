"""Small labelled evaluation for the deterministic catalog rules."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from services.data_loader import load_demo_catalog
from services.validation import validate_catalog

EXPECTATIONS_PATH = (
    Path("data") / "eval" / "catalog_rule_expectations.csv"
)


def evaluate_catalog_rules() -> dict[str, Any]:
    """Compare rule output with the labelled demo expectations."""
    catalog = load_demo_catalog()
    issues = validate_catalog(catalog)

    predicted = {
        (int(issue["evidence"]["row_index"]), issue["rule_id"])
        for issue in issues
        if "row_index" in issue.get("evidence", {})
    }

    expectations = pd.read_csv(EXPECTATIONS_PATH)
    expected = {
        (int(row["row_index"]), str(row["rule_id"]))
        for _, row in expectations.iterrows()
    }

    true_positives = len(predicted & expected)
    precision = _ratio(true_positives, len(predicted))
    recall = _ratio(true_positives, len(expected))
    f1 = (
        round(
            2 * precision * recall / (precision + recall),
            3,
        )
        if precision + recall
        else 0.0
    )

    return {
        "expected": len(expected),
        "predicted": len(predicted),
        "true_positives": true_positives,
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "false_positives": sorted(predicted - expected),
        "false_negatives": sorted(expected - predicted),
    }


def _ratio(numerator: int, denominator: int) -> float:
    if denominator == 0:
        return 0.0
    return round(numerator / denominator, 3)
