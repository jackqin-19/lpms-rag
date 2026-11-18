import base64
import json
from pathlib import Path
import socket
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request

import uvicorn
from rag_system.api import create_app
from rag_system.config import load_config
from tests.helpers import FakeClient


class ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix="rag-api-test-")
        cls.client = FakeClient()
        cls.app = create_app(load_config(), database=Path(cls.temp.name) / "test.db", client=cls.client)
        listener = socket.socket()
        listener.bind(("127.0.0.1", 0))
        listener.listen(64)
        cls.port = listener.getsockname()[1]
        cls.listener = listener
        cls.server = uvicorn.Server(uvicorn.Config(cls.app, host="127.0.0.1", port=cls.port, log_level="error"))
        cls.thread = threading.Thread(target=cls.server.run, kwargs={"sockets": [listener]}, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.port}"
        cls.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        for _ in range(100):
            if cls.server.started:
                return
            time.sleep(0.05)
        raise RuntimeError("Temporary HTTP test server did not start")

    @classmethod
    def tearDownClass(cls):
        cls.server.should_exit = True
        cls.thread.join(timeout=10)
        cls.listener.close()
        cls.temp.cleanup()

    def request(self, path, payload=None, headers=None):
        raw = json.dumps(payload).encode() if payload is not None else None
        request = urllib.request.Request(self.base + path, raw, {"Content-Type": "application/json", **(headers or {})})
        try:
            response = self.opener.open(request, timeout=10)
        except urllib.error.HTTPError as error:
            response = error
        with response:
            body = response.read()
            value = json.loads(body) if "application/json" in response.headers.get("Content-Type", "") else body.decode()
            return response.status, value

    def test_home_and_split_frontend_assets_are_served(self):
        self.assertIn('/static/app.js', self.request('/')[1])
        self.assertEqual(self.request('/static/app.js')[0], 200)
        self.assertEqual(self.request('/static/styles.css')[0], 200)

    def test_typed_request_and_context_conflict(self):
        self.assertEqual(self.request('/api/ask', {"question": "核查", "signal_facts": {"true_label": "撞击"}})[0], 422)
        self.assertEqual(self.request('/api/ask', {"question": "核查", "known_conditions": {"equipment": "A"}, "business_context": {"equipment": "B"}})[0], 400)
        self.assertEqual(self.request('/api/ask', {"question": "核查"}, {"Origin": "https://unrelated.example"})[0], 403)

    def test_upload_review_retrieve_export_and_withdraw(self):
        code, result = self.request('/api/ingest', {"filename": "api-test.md", "version": "test-v1",
            "content_base64": base64.b64encode("# 示例\n传感器报警需要核对原件。".encode()).decode()})
        self.assertEqual(code, 200)
        rid = result['id']
        self.assertEqual(self.request('/api/publish', {"document_id": rid, "reviewed": False})[0], 400)
        self.assertEqual(self.request('/api/publish', {"document_id": rid, "reviewed": True})[0], 200)
        generated_before = len(self.client.generate_calls)
        code, result = self.request('/api/retrieve', {"question": "传感器报警", "generate": True,
            "business_context": {"channel_id": "模拟通道"}})
        self.assertEqual(code, 200)
        self.assertTrue(result['evidence'])
        self.assertEqual(len(self.client.generate_calls), generated_before)
        self.assertEqual(result['retrieval_context']['used_fields']['channel_id'], "模拟通道")
        self.assertEqual(self.request(f'/api/document/{rid}/export')[1]['schema_version'], "1.0")
        self.assertIn('原件 SHA-256', self.request(f'/api/document/{rid}/export?format=md')[1])
        self.assertEqual(self.request(f'/api/document/{rid}/history')[0], 200)
        self.assertEqual(self.request('/api/withdraw', {"document_id": rid, "reason": "测试结束"})[0], 200)
        self.assertEqual(self.request('/api/retrieve', {"question": "传感器报警"})[1]['evidence'], [])

    def test_status_has_separate_qualified_counter(self):
        code, result = self.request('/api/status')
        self.assertEqual(code, 200)
        self.assertEqual(result['qualified_body_han_chars'], 0)
        self.assertEqual(result['app_version'], '0.2.0')
