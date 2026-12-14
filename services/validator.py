"""Backward-compatible v2 validator import path."""

from services.validation.catalog_rules import validate_catalog, validate_columns

__all__ = ["validate_catalog", "validate_columns"]
