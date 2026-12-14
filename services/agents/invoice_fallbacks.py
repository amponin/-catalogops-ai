"""Deterministic fallback proposals for invoices."""

from __future__ import annotations

from typing import Any

from services.agents.schemas import AgentAnalysis, ProposalOption
from services.cases.case_repository import CaseView


def build_invoice_fallback(
    view: CaseView,
    *,
    retrieved: list[dict[str, Any]] | None = None,
) -> AgentAnalysis:
    exception = view.exception
    evidence = exception.evidence_json or {}
    description = evidence.get("description", "The invoice needs review.")
    field = exception.field or "record"
    entity = exception.entity_id
    rule_id = exception.rule_id

    sources = ["exception.evidence"]
    sources.extend(
        f"doc:{document['id']}" for document in (retrieved or [])
    )

    if rule_id == "invoice.missing_columns":
        options = [
            _option(
                "note",
                "add_note",
                "Record finding and keep case open",
                "safe",
                sources,
                f"The invoice source failed rule {rule_id}. Log it without "
                "changing supplier data.",
                {"note": f"{rule_id}: {description}"},
                requires_approval=False,
            ),
            _option(
                "request_file",
                "request_source_correction",
                "Request a corrected invoice file",
                "review",
                sources,
                "A corrected upload is the safest way to fix a source-level "
                "invoice failure.",
                {
                    "source_id": view.source.id,
                    "filename": view.source.filename,
                    "request": description,
                },
            ),
            _option(
                "reject_source",
                "reject_source",
                "Reject this invoice source",
                "restricted",
                sources,
                "Rejecting a source prevents bad invoice data from being used, "
                "but needs explicit approval.",
                {"source_id": view.source.id, "reason": description},
            ),
        ]
    elif rule_id == "invoice.duplicate_invoice_number":
        options = [
            _option(
                "note",
                "add_note",
                "Record finding and keep case open",
                "safe",
                sources,
                "The duplicate invoice number is a deterministic finding.",
                {"note": f"{rule_id} on {entity}: {description}"},
                requires_approval=False,
            ),
            _option(
                "draft",
                "draft_supplier_message",
                "Ask the supplier which invoice is valid",
                "review",
                sources,
                "The supplier should confirm the correct invoice before one "
                "line is marked duplicate.",
                {
                    "entity_id": entity,
                    "field": "invoice_number",
                    "request": description,
                },
            ),
            _option(
                "mark_duplicate",
                "mark_invoice_duplicate",
                "Mark this invoice line as duplicate",
                "restricted",
                sources,
                "Marking an invoice duplicate affects payment review, so it "
                "requires approval and a reason.",
                {"entity_id": entity, "invoice_number": entity},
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
                "without changing the invoice.",
                {"note": f"{rule_id} on {entity}: {description}"},
                requires_approval=False,
            ),
            _option(
                "draft",
                "draft_supplier_message",
                "Draft an invoice clarification request",
                "review",
                sources,
                "A draft asks the supplier to confirm the invoice value before "
                "any correction is saved.",
                {
                    "entity_id": entity,
                    "field": field,
                    "request": description,
                },
            ),
            _option(
                "correct",
                "update_invoice_field",
                f"Correct {field} after manual confirmation",
                "restricted",
                sources,
                "Changing invoice data affects payment review, so it requires "
                "an explicit operator decision and reason.",
                {
                    "entity_id": entity,
                    "field": field,
                    "value": None,
                },
            ),
        ]

    return AgentAnalysis(
        agent="invoice",
        case_id=view.case.id,
        diagnosis=f"{rule_id} flagged {entity}: {description}",
        confidence=0.6,
        impact=(
            f"{exception.severity} severity invoice issue in "
            f"{view.source.filename}; unresolved issues can delay or "
            "misstate payment review."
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
