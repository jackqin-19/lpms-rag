from functools import lru_cache
from rag_system.application import Rag
from rag_system.config import load_config

@lru_cache(maxsize=1)
def get_rag():
    return Rag(load_config())
