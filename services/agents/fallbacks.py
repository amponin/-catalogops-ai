"""Deterministic fallback proposals built from rule templates."""

from __future__ import annotations

from typing import Any

from services.agents.schemas import AgentAnalysis, ProposalOption
from services.cases.case_repository import CaseView

SOURCE_LEVEL_RULES = {"catalog.missing_columns", "invoice.missing_columns"}


def build_catalog_fallback(
    view: CaseView,
    *,
    retrieved: list[dict[str, Any]] | None = None,
) -> AgentAnalysis:
    """Build a valid 3-option analysis without calling a model."""
    exception = view.exception
    evidence = exception.evidence_json or {}
    description = evidence.get("description", "The record needs review.")
    field = exception.field or "record"
    entity = exception.entity_id
    rule_id = exception.rule_id

    sources = ["exception.evidence"]
    sources.extend(
        f"doc:{document['id']}" for document in (retrieved or [])
    )

    if rule_id in SOURCE_LEVEL_RULES:
        options = [
            _option(
                "note",
                "add_note",
                "Record finding and keep case open",
                "safe",
                sources,
                f"The source failed rule {rule_id}. Log the finding for the "
                "operator without changing supplier data.",
                {"note": f"{rule_id}: {description}"},
                requires_approval=False,
            ),
            _option(
                "request_file",
                "request_source_correction",
                "Request a corrected source file",
                "review",
                sources,
                "A corrected upload is the least risky way to fix a "
                "source-level validation failure.",
                {
                    "source_id": view.source.id,
                    "filename": view.source.filename,
                    "request": description,
                },
            ),
            _option(
                "reject_source",
                "reject_source",
                "Reject this source until corrected",
                "restricted",
                sources,
                "Rejecting the source prevents incomplete data from being "
                "used, but needs explicit approval.",
                {"source_id": view.source.id, "reason": description},
            ),
        ]
    else:
        options = [
            _option(
                "note",
                "add_note",
                "Record finding and keep case open",
                "safe",
                sources,
                f"Rule {rule_id} is deterministic. The finding can be logged "
                "without changing the supplier record.",
                {"note": f"{rule_id} on {entity}: {description}"},
                requires_approval=False,
            ),
            _option(
                "draft",
                "draft_supplier_message",
                "Draft a supplier clarification request",
                "review",
                sources,
                "A draft asks the supplier for the missing or invalid value "
                "before any catalog change is made.",
                {
                    "entity_id": entity,
                    "field": field,
                    "request": description,
                },
            ),
            _option(
                "correct",
                "update_catalog_field",
                f"Correct {field} after manual confirmation",
                "restricted",
                sources,
                "Changing catalog data affects downstream orders, so it "
                "requires an explicit operator decision and reason.",
                {
                    "entity_id": entity,
                    "field": field,
                    "value": None,
                },
            ),
        ]

        if rule_id == "catalog.duplicate_sku":
            options.append(
                _option(
                    "duplicate",
                    "mark_duplicate",
                    "Mark the duplicate record as duplicate",
                    "restricted",
                    sources,
                    "A duplicate SKU can create double ordering. Marking it "
                    "requires approval and a reason.",
                    {"entity_id": entity},
                )
            )

    return AgentAnalysis(
        agent="catalog",
        case_id=view.case.id,
        diagnosis=f"{rule_id} flagged {entity}: {description}",
        confidence=0.6,
        impact=(
            f"{exception.severity} severity issue in "
            f"{view.source.filename}; left unresolved it can affect catalog "
            "quality and downstream ordering."
        ),
        proposals=options,
    )


def _option(
    option_id: str,
    action: str,
    title: str,
    risk: str,
    sources: list[str],
    rationale: str,
    payload: dict[str, Any],
    *,
    requires_approval: bool = True,
) -> ProposalOption:
    return ProposalOption(
        option_id=option_id,
        action=action,
        title=title,
        risk=risk,
        reversible=True,
        requires_approval=requires_approval,
        rationale=rationale,
        payload=payload,
        sources=sources,
    )
