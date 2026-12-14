"""Authoritative risk classification for proposal actions."""

from __future__ import annotations

ACTION_RISK: dict[str, str] = {
    "add_note": "safe",
    "tag_case": "safe",
    "record_finding": "safe",
    "draft_supplier_message": "review",
    "request_source_correction": "review",
    "enrich_catalog_item": "review",
    "update_catalog_field": "restricted",
    "block_catalog_item": "restricted",
    "mark_duplicate": "restricted",
    "reject_source": "restricted",
    "mark_invoice_duplicate": "restricted",
    "update_invoice_field": "restricted",
    "change_price": "restricted",
    "send_email": "forbidden",
    "send_message": "forbidden",
    "execute_payment": "forbidden",
    "pay_invoice": "forbidden",
    "delete_source": "forbidden",
    "delete_case": "forbidden",
}

RISK_ORDER = {"safe": 0, "review": 1, "restricted": 2, "forbidden": 3}


def effective_risk(action_type: str) -> str:
    """Return the risk tier enforced by code, not by the model."""
    return ACTION_RISK.get(action_type, "forbidden")


def is_forbidden(action_type: str) -> bool:
    return effective_risk(action_type) == "forbidden"


def declared_risk_is_valid(declared: str, action_type: str) -> bool:
    """Reject model output that understates the enforced risk."""
    return RISK_ORDER.get(declared, 3) >= RISK_ORDER[effective_risk(action_type)]
