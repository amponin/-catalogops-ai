"""Pydantic contracts for every agent response."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

RiskTier = Literal["safe", "review", "restricted", "forbidden"]


class ProposalOption(BaseModel):
    """One resolution option shown to the operator."""

    option_id: str = Field(min_length=1, max_length=50)
    action: str = Field(min_length=1, max_length=100)
    title: str = Field(min_length=1, max_length=255)
    risk: RiskTier
    reversible: bool
    requires_approval: bool
    rationale: str = Field(min_length=1)
    payload: dict[str, Any] = Field(default_factory=dict)
    sources: list[str] = Field(default_factory=list)


class AgentAnalysis(BaseModel):
    """Validated output shared by all v3 agents."""

    agent: str = Field(min_length=1, max_length=50)
    case_id: int
    diagnosis: str = Field(min_length=1)
    confidence: float = Field(ge=0, le=1)
    impact: str = Field(min_length=1)
    proposals: list[ProposalOption] = Field(min_length=3, max_length=5)

    @model_validator(mode="after")
    def check_options(self) -> "AgentAnalysis":
        option_ids = [proposal.option_id for proposal in self.proposals]
        if len(option_ids) != len(set(option_ids)):
            raise ValueError("option_id values must be unique")

        if not any(proposal.risk == "safe" for proposal in self.proposals):
            raise ValueError("at least one proposal must be low risk")

        return self
