"""Supplier draft generation and caching. Drafts are never sent."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable

from sqlalchemy import select
from sqlalchemy.orm import Session

from services.agents.context import build_case_context, hash_context
from services.agents.draft_schema import SupplierDraftOutput
from services.agents.llm_client import generate_json
from services.audit.repository import record_event
from services.cases.case_repository import CaseView, get_case_view
from services.db.models import SupplierDraft

GenerateDraftFn = Callable[..., SupplierDraftOutput]
PROMPT_PATH = (
    Path(__file__).parent.parent / "agents" / "prompts" / "supplier_comms.md"
)
SYSTEM_PROMPT = (
    "You are a careful supplier operations assistant. "
    "Return schema-valid JSON only. Never send anything."
)


def generate_supplier_draft(
    session: Session,
    *,
    case_id: int,
    retrieved: list[dict[str, Any]] | None = None,
    generate: GenerateDraftFn | None = None,
    actor_id: str = "operator",
) -> SupplierDraft:
    """Generate or reuse a case draft. The application never sends it."""
    view = get_case_view(session, case_id)
    if view is None:
        raise ValueError(f"Case {case_id} not found")

    context = build_case_context(view, retrieved=retrieved)
    input_hash = hash_context(context)

    cached = get_cached_draft(session, case_id=case_id, input_hash=input_hash)
    if cached is not None:
        return cached

    generate_fn = generate or generate_json
    used_fallback = False
    try:
        output = generate_fn(
            _build_prompt(context),
            SupplierDraftOutput,
            system_prompt=SYSTEM_PROMPT,
        )
    except Exception:
        output = build_fallback_draft(view)
        used_fallback = True

    return _save_draft(
        session,
        view=view,
        input_hash=input_hash,
        output=output,
        used_fallback=used_fallback,
        actor_id=actor_id,
    )


def get_cached_draft(
    session: Session,
    *,
    case_id: int,
    input_hash: str,
) -> SupplierDraft | None:
    return session.scalar(
        select(SupplierDraft)
        .where(
            SupplierDraft.case_id == case_id,
            SupplierDraft.input_hash == input_hash,
        )
        .order_by(SupplierDraft.id.desc())
    )


def get_latest_draft(
    session: Session,
    case_id: int,
) -> SupplierDraft | None:
    return session.scalar(
        select(SupplierDraft)
        .where(SupplierDraft.case_id == case_id)
        .order_by(SupplierDraft.id.desc())
    )


def list_drafts(session: Session) -> list[SupplierDraft]:
    return list(
        session.scalars(
            select(SupplierDraft).order_by(SupplierDraft.id.desc())
        )
    )


def build_fallback_draft(view: CaseView) -> SupplierDraftOutput:
    exception = view.exception
    evidence = exception.evidence_json or {}
    description = evidence.get("description", "the record needs clarification")
    field = exception.field or "the affected field"
    entity = exception.entity_id
    subject = f"Clarification needed for {entity}"
    body = (
        f"Hello,\n\n"
        f"We are reviewing {entity} in {view.source.filename}. "
        f"{description}\n\n"
        f"Please confirm the correct value for {field} for {entity} "
        f"by [date].\n\n"
        f"Kind regards,\nCatalog Operations\n\n"
        f"Draft — not sent."
    )
    return SupplierDraftOutput(subject=subject, body=body)


def _save_draft(
    session: Session,
    *,
    view: CaseView,
    input_hash: str,
    output: SupplierDraftOutput,
    used_fallback: bool,
    actor_id: str,
) -> SupplierDraft:
    draft = SupplierDraft(
        case_id=view.case.id,
        input_hash=input_hash,
        subject=output.subject,
        body=output.body,
        status="DRAFT",
        used_fallback=used_fallback,
    )
    session.add(draft)
    session.flush()

    record_event(
        session,
        event_type="draft.created",
        case_id=view.case.id,
        actor_type="human",
        actor_id=actor_id,
        payload={
            "draft_id": draft.id,
            "used_fallback": used_fallback,
            "subject": draft.subject,
            "status": "DRAFT",
        },
    )
    return draft


def _build_prompt(context: dict[str, Any]) -> str:
    template = PROMPT_PATH.read_text(encoding="utf-8")
    return (
        f"{template}\n\nCASE CONTEXT\n"
        f"{json.dumps(context, indent=2, default=str)}"
    )
