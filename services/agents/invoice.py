"""Invoice agent."""

from __future__ import annotations

from typing import Any

from services.agents.base import BaseAgent
from services.agents.invoice_fallbacks import build_invoice_fallback
from services.agents.schemas import AgentAnalysis


class InvoiceAgent(BaseAgent):
    name = "invoice"
    prompt_file = "invoice.md"
    system_prompt = (
        "You are a careful invoice operations analyst. "
        "Return schema-valid JSON only."
    )

    def build_fallback(
        self,
        view,
        *,
        retrieved: list[dict[str, Any]] | None = None,
    ) -> AgentAnalysis:
        return build_invoice_fallback(view, retrieved=retrieved)
