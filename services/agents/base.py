"""Shared agent orchestration: compact context, cache, retry, fallback."""

from __future__ import annotations

import json
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Callable

from sqlalchemy.orm import Session

from services.agents.context import build_case_context, hash_context
from services.agents.llm_client import generate_json
from services.agents.repository import (
    get_cached_run,
    get_run_proposals,
    save_agent_run,
)
from services.agents.schemas import AgentAnalysis
from services.cases.case_repository import get_case_view
from services.db.models import AgentRun, Proposal

GenerateFn = Callable[..., AgentAnalysis]


class BaseAgent(ABC):
    """Base class for all v3 agents."""

    name: str
    system_prompt: str
    prompt_file: str

    def __init__(self, generate: GenerateFn | None = None) -> None:
        self._generate = generate or generate_json

    def analyze(
        self,
        session: Session,
        *,
        case_id: int,
        retrieved: list[dict[str, Any]] | None = None,
    ) -> tuple[AgentRun, list[Proposal]]:
        """Analyze a case, reusing a cached run when inputs match."""
        view = get_case_view(session, case_id)
        if view is None:
            raise ValueError(f"Case {case_id} not found")

        context = build_case_context(view, retrieved=retrieved)
        input_hash = hash_context(context)

        cached = get_cached_run(
            session,
            case_id=case_id,
            agent=self.name,
            input_hash=input_hash,
        )
        if cached is not None:
            return cached

        prompt = self._build_prompt(context)
        try:
            analysis = self._generate(
                prompt,
                AgentAnalysis,
                system_prompt=self.system_prompt,
            )
            if analysis.agent != self.name:
                raise ValueError(
                    f"Agent returned '{analysis.agent}', expected '{self.name}'"
                )
            if analysis.case_id != case_id:
                raise ValueError("Agent returned a different case id")

            run = save_agent_run(
                session,
                case_id=case_id,
                agent=self.name,
                input_hash=input_hash,
                analysis=analysis,
                used_fallback=False,
            )
        except Exception as exc:
            analysis = self.build_fallback(view, retrieved=retrieved)
            run = save_agent_run(
                session,
                case_id=case_id,
                agent=self.name,
                input_hash=input_hash,
                analysis=analysis,
                used_fallback=True,
                error=str(exc),
            )

        return run, get_run_proposals(session, run.id)

    def _build_prompt(self, context: dict[str, Any]) -> str:
        prompt_path = Path(__file__).parent / "prompts" / self.prompt_file
        template = prompt_path.read_text(encoding="utf-8")
        context_json = json.dumps(
            context,
            indent=2,
            default=str,
        )
        return f"{template}\n\nCASE CONTEXT\n{context_json}"

    @abstractmethod
    def build_fallback(
        self,
        view,
        *,
        retrieved: list[dict[str, Any]] | None = None,
    ) -> AgentAnalysis:
        """Return a deterministic analysis when the model is unavailable."""
