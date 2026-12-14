"""Catalog agent."""

from __future__ import annotations

from typing import Any

from services.agents.base import BaseAgent
from services.agents.fallbacks import build_catalog_fallback
from services.agents.schemas import AgentAnalysis


class CatalogAgent(BaseAgent):
    name = "catalog"
    prompt_file = "catalog.md"
    system_prompt = (
        "You are a careful catalog operations analyst. "
        "Return schema-valid JSON only."
    )

    def build_fallback(
        self,
        view,
        *,
        retrieved: list[dict[str, Any]] | None = None,
    ) -> AgentAnalysis:
        return build_catalog_fallback(view, retrieved=retrieved)
