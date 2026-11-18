import copy
import json
from pathlib import Path
import tempfile
import unittest

from rag_system.application import Rag
from rag_system.config import load_config


class FakeClient:
    def __init__(self):
        self.embed_calls = []
        self.generate_calls = []

    def embed(self, texts):
        self.embed_calls.append(list(texts))
        return [[1.0, 0.5, 0.25] for _ in texts]

    def generate(self, question, conditions, facts, evidence):
        self.generate_calls.append((question, conditions, facts, evidence))
        return "模拟回答，不是工程结论。[E1]", {"total_tokens": 20}


class RagTestCase(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="rag-upgrade-test-")
        self.addCleanup(self.temp.cleanup)
        self.client = FakeClient()
        self.config = copy.deepcopy(load_config())
        self.rag = Rag(self.config, database=Path(self.temp.name) / "knowledge.db", client=self.client)

    def add_document(self, text, filename="manual.md", version="v1", publish=True, **kwargs):
        result = self.rag.ingest(filename, text.encode(), version=version, **kwargs)
        if publish:
            self.rag.publish(result["id"], acknowledge_warnings=True)
        return result
