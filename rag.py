"""Compatibility import. New implementation lives in rag_system/."""
from rag_system.application import Rag
from rag_system.config import ROOT
from rag_system.retrieval.engine import cosine, tokens

__all__ = ["Rag", "ROOT", "cosine", "tokens"]
