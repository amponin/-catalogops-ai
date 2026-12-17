"""Ops Analyst agent for skill proposals."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable

from services.agents.llm_client import generate_json
from services.agents.skill_schema import SkillProposalOutput
from services.governance.risk_router import effective_risk

GenerateFn = Callable[..., SkillProposalOutput]
PROMPT_PATH = (
    Path(__file__).parent / "prompts" / "ops_analyst.md"
)
SYSTEM_PROMPT = (
    "You are a careful operations analyst. "
    "Return schema-valid JSON only."
)


class OpsAnalystAgent:
    def __init__(self, generate: GenerateFn | None = None) -> None:
        self._generate = generate or generate_json

    def propose(
        self,
        *,
        rule_id: str,
        action_type: str,
        case_count: int,
        examples: list[dict[str, Any]],
        feedback: dict[str, Any] | None = None,
    ) -> SkillProposalOutput:
        context: dict[str, Any] = {
            "rule_id": rule_id,
            "action_type": action_type,
            "resolved_case_count": case_count,
            "examples": examples,
        }
        if feedback:
            context["previous_skill_feedback"] = feedback
        prompt = (
            PROMPT_PATH.read_text(encoding="utf-8")
            + "\n\nPATTERN CONTEXT\n"
            + json.dumps(context, indent=2, default=str)
        )
        try:
            output = self._generate(
                prompt,
                SkillProposalOutput,
                system_prompt=SYSTEM_PROMPT,
            )
        except Exception:
            output = self._fallback(
                rule_id=rule_id,
                action_type=action_type,
                case_count=case_count,
            )

        return output

    def _fallback(
        self,
        *,
        rule_id: str,
        action_type: str,
        case_count: int,
    ) -> SkillProposalOutput:
        risk = effective_risk(action_type)
        return SkillProposalOutput(
            name=f"Resolve {rule_id} with {action_type}",
            trigger_condition=(
                f"When {rule_id} fires and {action_type} has been approved "
                f"for at least {case_count} resolved cases."
            ),
            action_summary=(
                f"Offer {action_type} as the default resolution path for "
                f"{rule_id}."
            ),
            action_type=action_type,
            risk_tier=risk if risk != "forbidden" else "restricted",
            rationale=(
                f"{case_count} resolved cases show the same rule and action "
                "combination. The operator still approves every application."
            ),
        )
