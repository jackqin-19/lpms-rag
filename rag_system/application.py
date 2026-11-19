"""Composition root and backwards-compatible application facade."""
import threading

from rag_system.contracts import AskRequest
from rag_system.models.client import ModelClient
from rag_system.retrieval.context import build_context
from rag_system.retrieval.engine import RetrievalEngine
from rag_system.services.knowledge import KnowledgeService
from rag_system.services.qa import QAService
from rag_system.storage.repository import Repository


class Rag:
    def __init__(self, config, database=None, client=None):
        self.config = config
        self.client = client or ModelClient(config)
        self.repository = Repository(database)
        self.database = self.repository.database
        self.model_lock = threading.RLock()
        self.knowledge = KnowledgeService(self.repository, self.client, config, self.model_lock)
        self.retriever = RetrievalEngine(self.repository, self.client, config)
        self.qa = QAService(self.repository, self.retriever, self.client, config, self.model_lock)

    def db(self):
        return self.repository.connect()

    def ingest(self, *args, **kwargs):
        return self.knowledge.ingest(*args, **kwargs)

    def ingest_prepared(self, *args, **kwargs):
        return self.knowledge.ingest_prepared(*args, **kwargs)

    def documents(self):
        return self.repository.documents(self.config["embedding"].get("index_version", self.config["embedding"]["model"]))

    def document(self, document_id):
        return self.repository.document(document_id)

    def publish(self, document_id, **kwargs):
        return self.repository.publish(document_id, **kwargs)

    def withdraw(self, document_id, reason):
        return self.repository.withdraw(document_id, reason)

    def reindex(self):
        return self.knowledge.reindex()

    def status(self):
        return self.knowledge.status()

    def retrieve(self, question, conditions=None, semantic=True, signal_facts=None, business_context=None, knowledge_filters=None):
        request = AskRequest(question=question, known_conditions=conditions or {},
            signal_facts=signal_facts or {}, business_context=business_context or {}, knowledge_filters=knowledge_filters or {}, generate=False)
        with self.model_lock:
            return self.retriever.retrieve(build_context(request), semantic)

    def ask(self, question, conditions=None, signal_facts=None, generate=True, business_context=None, knowledge_filters=None, use_knowledge=True, history=None):
        request = AskRequest(question=question, known_conditions=conditions or {},
            signal_facts=signal_facts or {}, business_context=business_context or {}, knowledge_filters=knowledge_filters or {}, generate=generate, use_knowledge=use_knowledge, history=history or [])
        return self.qa.ask(request)
