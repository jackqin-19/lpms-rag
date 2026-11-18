"""Compatibility import; model adapters live in rag_system/models/."""
from rag_system.models.client import ModelClient, REFUSAL, post_json

__all__ = ["ModelClient", "REFUSAL", "post_json"]
