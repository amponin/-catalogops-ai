"""Supplier draft output schema."""

from pydantic import BaseModel, Field


class SupplierDraftOutput(BaseModel):
    subject: str = Field(min_length=1, max_length=255)
    body: str = Field(min_length=1)
