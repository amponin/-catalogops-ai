"""Apply approved proposals through code, never through the model."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from services.audit.repository import record_event
from services.cases.case_service import add_case_note
from services.db.models import Approval, CatalogItem, Invoice, Proposal
from services.governance.risk_router import effective_risk

EDITABLE_CATALOG_FIELDS = {
    "sku",
    "name",
    "category",
    "price",
    "currency",
    "stock",
    "supplier_email",
}

EDITABLE_INVOICE_FIELDS = {
    "invoice_number",
    "supplier_name",
    "sku",
    "quantity",
    "unit_price",
    "total",
    "currency",
    "due_date",
}


class ActionRejected(ValueError):
    """Raised when a proposal cannot be applied safely."""


def apply_proposal(
    session: Session,
    *,
    proposal: Proposal,
    approval: Approval | None,
    actor_id: str = "operator",
) -> dict[str, Any]:
    """Validate and apply one proposal. Caller owns the transaction."""
    risk = effective_risk(proposal.action_type)

    if risk == "forbidden":
        raise ActionRejected(
            f"Action '{proposal.action_type}' is forbidden"
        )

    if risk in {"review", "restricted"}:
        if approval is None or approval.decision != "APPROVED":
            raise ActionRejected(
                f"Action '{proposal.action_type}' requires approval"
            )
        if risk == "restricted" and not approval.rationale.strip():
            raise ActionRejected(
                "Restricted actions require an approval reason"
            )

    payload = (
        approval.edited_payload_json
        if approval is not None and approval.edited_payload_json is not None
        else proposal.payload_json
    )
    result = _dispatch(
        session,
        proposal=proposal,
        payload=payload,
        actor_id=actor_id,
    )

    record_event(
        session,
        event_type="action.applied",
        case_id=proposal.case_id,
        actor_type="human",
        actor_id=actor_id,
        payload={
            "proposal_id": proposal.id,
            "approval_id": approval.id if approval else None,
            "action": proposal.action_type,
            "risk": risk,
            "result": result,
        },
    )
    return result


def _dispatch(
    session: Session,
    *,
    proposal: Proposal,
    payload: dict[str, Any],
    actor_id: str,
) -> dict[str, Any]:
    action = proposal.action_type

    if action == "add_note":
        note = str(payload.get("note", "")).strip()
        if not note:
            raise ActionRejected("A note is required")
        add_case_note(
            session,
            case_id=proposal.case_id,
            note=note,
            actor_id=actor_id,
        )
        return {"note": note}

    if action in {"request_source_correction", "reject_source"}:
        record_event(
            session,
            event_type=f"source.{action}",
            case_id=proposal.case_id,
            actor_type="human",
            actor_id=actor_id,
            payload=payload,
        )
        return {"source_action": action}

    if action == "draft_supplier_message":
        record_event(
            session,
            event_type="draft.requested",
            case_id=proposal.case_id,
            actor_type="human",
            actor_id=actor_id,
            payload=payload,
        )
        return {"draft_requested": True}

    if action in {"update_catalog_field", "block_catalog_item", "mark_duplicate"}:
        item = _find_catalog_item(session, payload)
        if item is None:
            raise ActionRejected("The catalog item no longer exists")

        if action == "update_catalog_field":
            field = str(payload.get("field", ""))
            value = payload.get("value")
            if field not in EDITABLE_CATALOG_FIELDS:
                raise ActionRejected(f"Field '{field}' is not editable")
            if value is None or value == "":
                raise ActionRejected("An edited value is required")
            setattr(item, field, _coerce_catalog_value(field, value))
            return {"catalog_item_id": item.id, "field": field, "value": value}

        status = "BLOCKED" if action == "block_catalog_item" else "DUPLICATE"
        item.status = status
        return {"catalog_item_id": item.id, "status": status}

    if action in {"update_invoice_field", "mark_invoice_duplicate"}:
        invoice = _find_invoice(session, payload)
        if invoice is None:
            raise ActionRejected("The invoice line no longer exists")

        if action == "update_invoice_field":
            field = str(payload.get("field", ""))
            value = payload.get("value")
            if field not in EDITABLE_INVOICE_FIELDS:
                raise ActionRejected(f"Field '{field}' is not editable")
            if value is None or value == "":
                raise ActionRejected("An edited value is required")
            setattr(invoice, field, _coerce_invoice_value(field, value))
            return {"invoice_id": invoice.id, "field": field, "value": value}

        invoice.status = "DUPLICATE"
        return {"invoice_id": invoice.id, "status": "DUPLICATE"}

    raise ActionRejected(f"Action '{action}' is not implemented")


def _find_catalog_item(
    session: Session,
    payload: dict[str, Any],
) -> CatalogItem | None:
    entity_id = payload.get("entity_id") or payload.get("sku")
    if not entity_id:
        raise ActionRejected("A catalog item id or SKU is required")

    return session.scalar(
        select(CatalogItem)
        .where(CatalogItem.sku == str(entity_id))
        .order_by(CatalogItem.id.desc())
    )


def _find_invoice(
    session: Session,
    payload: dict[str, Any],
) -> Invoice | None:
    invoice_number = payload.get("invoice_number") or payload.get("entity_id")
    if not invoice_number:
        raise ActionRejected("An invoice number is required")

    return session.scalar(
        select(Invoice)
        .where(Invoice.invoice_number == str(invoice_number))
        .order_by(Invoice.id.desc())
    )


def _coerce_catalog_value(field: str, value: Any) -> Any:
    if field == "price":
        return float(value)
    if field == "stock":
        return int(value)
    return str(value).strip()


def _coerce_invoice_value(field: str, value: Any) -> Any:
    if field in {"quantity", "unit_price", "total"}:
        return float(value)
    return str(value).strip()
