"""Choose the right case agent from the exception type."""

from __future__ import annotations

from services.agents.base import BaseAgent
from services.agents.catalog import CatalogAgent
from services.agents.invoice import InvoiceAgent
from services.cases.case_repository import CaseView


def agent_for_case(view: CaseView, *, generate=None) -> BaseAgent:
    if (
        view.exception.entity_type == "invoice"
        or view.source.source_type == "invoice"
    ):
        return InvoiceAgent(generate=generate)
    return CatalogAgent(generate=generate)
