"""Build compact, hashable context for agent calls."""

from __future__ import annotations

import hashlib
import json
from typing import Any

from services.cases.case_repository import CaseView


def build_case_context(
    view: CaseView,
    *,
    retrieved: list[dict[str, Any]] | None = None,
    skills: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Return the small evidence payload sent to an agent."""
    return {
        "case": {
            "id": view.case.id,
            "status": view.case.status,
            "severity": view.case.severity,
        },
        "exception": {
            "rule_id": view.exception.rule_id,
            "entity_type": view.exception.entity_type,
            "entity_id": view.exception.entity_id,
            "severity": view.exception.severity,
            "field": view.exception.field,
            "observed": view.exception.observed,
            "evidence": view.exception.evidence_json,
        },
        "source": {
            "filename": view.source.filename,
            "source_type": view.source.source_type,
            "row_count": view.source.row_count,
        },
        "retrieved": retrieved or [],
        "skills": skills or [],
    }


def hash_context(context: dict[str, Any]) -> str:
    """Hash cached agent inputs deterministically."""
    encoded = json.dumps(
        context,
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()
