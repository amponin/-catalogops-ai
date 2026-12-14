"""Schema for an Ops Analyst skill proposal."""

from pydantic import BaseModel, Field


class SkillProposalOutput(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    trigger_condition: str = Field(min_length=1)
    action_summary: str = Field(min_length=1)
    action_type: str = Field(min_length=1, max_length=100)
    risk_tier: str
    rationale: str = Field(min_length=1)
