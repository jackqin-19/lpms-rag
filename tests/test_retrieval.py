import copy
import json
import unittest
from unittest.mock import patch

from pydantic import ValidationError
from rag_system.contracts import AskRequest
from rag_system.models.client import ContextBudgetExceeded, ModelClient, OpenAIChatClient
from rag_system.retrieval.context import build_context
from tests.helpers import RagTestCase


class RetrievalTests(RagTestCase):
    def test_plain_question_works_without_monitoring_results(self):
        self.add_document("传感器报警应核查来源。")
        result = self.rag.ask("传感器报警", generate=False)
        self.assertTrue(result["evidence"])
        self.assertEqual(self.client.generate_calls, [])

    def test_measurement_and_features_can_add_retrieval_candidates(self):
        self.add_document("传感器峰值的定义需要结合原件核查。")
        self.assertEqual(self.rag.retrieve("这是什么", semantic=False)[0], [])
        facts = {"source": "模拟模块", "features": [{"name": "峰值", "value": 1.2, "unit": "V"}]}
        evidence, warnings, stats = self.rag.retrieve("这是什么", signal_facts=facts, semantic=False)
        self.assertTrue(evidence)
        self.assertIn("峰值", stats["context"]["context_query"])
        self.assertNotIn("1.2", stats["context"]["context_query"])

    def test_predictions_do_not_hard_filter_or_replace_original_question_hits(self):
        original = self.add_document("报警核查应检查干扰和自检来源。", filename="checks.md")
        self.add_document("撞击事件的测试说明。", filename="impact.md")
        facts = {"source": "模拟模块", "predictions": [{"label": "撞击", "confidence": 0.99, "source": "模拟分类器"}]}
        evidence, warnings, stats = self.rag.retrieve("报警核查", signal_facts=facts, semantic=False)
        self.assertEqual(evidence[0]["doc_id"], original["id"])
        self.assertNotIn("撞击", stats["context"]["filters"])
        self.assertTrue(any("预测" in warning for warning in warnings))

    def test_unknown_applicability_is_visible_and_mismatch_is_excluded(self):
        unknown = self.add_document("报警核查参考说明。", filename="reference.md")
        self.add_document("报警核查本机资料。", filename="other.md", equipment="另一设备")
        evidence, warnings, stats = self.rag.retrieve("报警核查", {"equipment": "当前设备"}, semantic=False)
        self.assertEqual([item["doc_id"] for item in evidence], [unknown["id"]])
        self.assertEqual(evidence[0]["applicability"]["unknown_fields"], ["equipment"])

    def test_conflicting_context_rejected_before_search(self):
        with self.assertRaisesRegex(ValueError, "不一致"):
            self.rag.ask("报警核查", conditions={"equipment": "A"}, business_context={"equipment": "B"})
        self.assertEqual(self.client.embed_calls, [])

    def test_raw_waveform_truth_label_and_nonfinite_values_rejected(self):
        for facts in ({"waveform": [1, 2, 3]}, {"true_label": "撞击"},
                      {"source": "test", "features": [{"name": "峰值", "value": float("nan")}]},
                      {"predictions": [{"label": "撞击", "source": "test"}]}):
            with self.assertRaises(ValidationError):
                AskRequest(question="核查", signal_facts=facts)

    def test_dense_queries_include_question_and_separate_context(self):
        self.add_document("报警峰值参考。")
        self.rag.reindex()
        facts = {"source": "模拟模块", "features": [{"name": "峰值", "value": 1}]}
        self.rag.retrieve("报警核查", signal_facts=facts)
        queries = self.client.embed_calls[-1]
        self.assertEqual(queries[0], "报警核查")
        self.assertTrue(any("监测背景" in query for query in queries))

    def test_embedding_failure_falls_back_to_keywords(self):
        self.add_document("传感器报警核查说明。")
        self.rag.reindex()
        with patch.object(self.client, "embed", side_effect=RuntimeError("offline")):
            evidence, warnings, stats = self.rag.retrieve("传感器报警")
        self.assertTrue(evidence)
        self.assertTrue(any("语义检索失败" in warning for warning in warnings))

    def test_embedding_index_version_change_requires_reencoding(self):
        self.add_document("传感器报警核查说明。")
        self.rag.reindex()
        self.assertEqual(self.rag.status()["embedded"], 1)
        self.config["embedding"]["index_version"] = "new-weights-test"
        self.assertEqual(self.rag.status()["embedded"], 0)
        self.assertEqual(self.rag.reindex()["indexed"], 1)
        self.assertEqual(self.rag.status()["embedded"], 1)

    def test_changed_answer_model_does_not_invalidate_vectors(self):
        self.add_document("传感器报警核查说明。")
        self.rag.reindex()
        self.config["llm"]["model"] = "future-local-model"
        self.assertEqual(self.rag.status()["embedded"], 1)

    def test_incomplete_parent_and_page_locators_are_preserved(self):
        text = "# 核查\n" + "传感器报警核查需要原始资料。" * 90
        result = self.add_document(text)
        evidence, warnings, stats = self.rag.retrieve("传感器报警", semantic=False)
        self.assertTrue(evidence[0]["unit_metadata"]["clause_incomplete"])
        self.assertIn("行", evidence[0]["location"])
        self.assertTrue(any("不完整" in warning for warning in warnings))

    def test_model_payload_keeps_question_facts_and_original_separate(self):
        self.add_document("报警核查需要查看原件。")
        evidence, _, _ = self.rag.retrieve("报警核查", semantic=False)
        chat = OpenAIChatClient(self.config)
        with patch("rag_system.models.client.post_json", return_value={"choices": [{"message": {"content": "测试回答。[E1]"}}]}) as post:
            chat.generate("报警核查", {"channel_id": "演示"}, {"source": "模拟"}, evidence)
        payload = json.loads(post.call_args.args[1]["messages"][1]["content"])
        self.assertEqual(payload["question"], "报警核查")
        self.assertEqual(payload["signal_facts"]["source"], "模拟")
        self.assertEqual(payload["evidence"][0]["original_text"], evidence[0]["content"])

    def test_source_metadata_is_deduplicated_without_changing_original_evidence(self):
        self.add_document("# 甲\n报警核查说明。\n# 乙\n报警核查补充说明。")
        evidence, _, _ = self.rag.retrieve("报警核查", semantic=False)
        self.assertEqual(len(evidence), 2)
        chat = OpenAIChatClient(self.config)
        with patch("rag_system.models.client.post_json", return_value={"choices": [{"message": {"content": "软件测试。[E1]"}}]}) as post:
            chat.generate("报警核查", {}, {}, evidence)
        payload = json.loads(post.call_args.args[1]["messages"][1]["content"])
        self.assertEqual(len(payload["sources"]), 1)
        for original, item in zip(evidence, payload["evidence"]):
            self.assertEqual(item["original_text"], original["content"])
            self.assertEqual(item["citation"], original["citation"])
            self.assertIn(item["source_id"], payload["sources"])

    def test_invalid_reference_is_rejected(self):
        self.add_document("报警核查需要查看原件。")
        evidence, _, _ = self.rag.retrieve("报警核查", semantic=False)
        chat = OpenAIChatClient(self.config)
        with patch("rag_system.models.client.post_json", return_value={"choices": [{"message": {"content": "错误引用。[E99]"}}]}):
            with self.assertRaisesRegex(RuntimeError, "有效引用"):
                chat.generate("核查", {}, {}, evidence)

    def test_empty_library_never_calls_generation(self):
        result = self.rag.ask("传感器报警")
        self.assertEqual(result["mode"], "缺少证据")
        self.assertEqual(self.client.generate_calls, [])

    def test_budget_retry_removes_whole_evidence_and_keeps_returned_citations_consistent(self):
        for index in range(3):
            self.add_document(f"报警核查第{index}份完整来源说明。", filename=f"source-{index}.md")
        attempts = []
        def generate(question, conditions, facts, evidence):
            attempts.append(evidence)
            if len(evidence) > 1:
                raise ContextBudgetExceeded("too long before HTTP")
            return "软件测试回答。[E1]", {}
        with patch.object(self.client, "generate", side_effect=generate):
            result = self.rag.ask("报警核查")
        self.assertEqual([len(items) for items in attempts], [3, 2, 1])
        self.assertEqual(len(result["evidence"]), 1)
        self.assertEqual(result["evidence"][0]["content"], attempts[0][0]["content"])
        self.assertEqual(result["stats"]["generation_evidence_count"], 1)
        self.assertTrue(any("预算受限" in warning for warning in result["warnings"]))

    def test_single_oversized_evidence_falls_back_without_losing_original(self):
        self.add_document("报警核查应保留原文。")
        with patch.object(self.client, "generate", side_effect=ContextBudgetExceeded("too long")):
            result = self.rag.ask("报警核查")
        self.assertEqual(result["mode"], "原文摘录")
        self.assertEqual(len(result["evidence"]), 1)
        self.assertIn("报警核查应保留原文。", result["answer"])
