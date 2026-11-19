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
    def test_exact_question_keyword_hit_survives_below_dense_threshold(self):
        exact = self.add_document("传感器峰值与阀门动作需要联合核查。", filename="exact.md")
        other = self.add_document("传感器峰值可供参考。", filename="generic.md")
        rows = self.rag.repository.published_units()
        self.rag.repository.save_vectors(rows, [[0, 1] if row["doc_id"] == exact["id"] else [1, 0]
                                               for row in rows], self.config["embedding"]["model"])
        with patch.object(self.client, "embed", return_value=[[1, 0]]):
            evidence, _, _ = self.rag.retrieve("传感器峰值与阀门动作")
        self.assertEqual(evidence[0]["doc_id"], exact["id"])
        self.assertEqual(evidence[0]["match_reasons"], ["question:keyword"])
        self.assertTrue(any(item["doc_id"] == other["id"] for item in evidence))

    def test_explicit_category_lookup_uses_direct_enumeration_but_not_for_comparisons(self):
        self.add_document("# 类别\n样例信号类别有甲类、乙类和丙类，共三类。\n# 流程\n样例信号类别需另按资料说明处理。",
                          version="TEST2026")
        evidence, _, stats = self.rag.retrieve("TEST2026提到哪些信号类别？", semantic=False)
        self.assertEqual(len(evidence), 1)
        self.assertIn("甲类、乙类", evidence[0]["content"])
        self.assertTrue(stats["focused_category_lookup"])
        evidence, _, stats = self.rag.retrieve("TEST2026提到哪些信号类别，如何比较区别？", semantic=False)
        self.assertFalse(stats["focused_category_lookup"])
        self.assertEqual(len(evidence), 2)

    def test_duplicate_passages_are_skipped_but_independent_sources_remain(self):
        self.add_document("# 甲\n报警核查需要原始来源。\n# 乙\n报警核查需要原始来源。")
        self.add_document("报警核查需要原始来源。", filename="independent.md")
        evidence, _, stats = self.rag.retrieve("报警核查", semantic=False)
        self.assertEqual(len(evidence), 2)
        self.assertEqual(len({e["doc_id"] for e in evidence}), 2)
        self.assertEqual(stats["repeated_passages_skipped"], 1)

    def test_routine_notices_are_details_but_generation_failure_stays_visible(self):
        self.add_document("报警核查需要原始资料。")
        good = self.rag.ask("报警核查")
        notices = {n["code"]: n for n in good["notices"]}
        self.assertEqual(notices["reference_ids_checked"]["display"], "detail")
        self.assertEqual(notices["applicability_unknown"]["display"], "note")
        self.assertEqual(len(good["warnings"]), len(good["notices"]))
        with patch.object(self.client, "generate", side_effect=RuntimeError("offline")):
            failed = self.rag.ask("报警核查")
        self.assertEqual(next(n for n in failed["notices"] if n["code"] == "generation_fallback")["display"], "warning")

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
        self.config['retrieval']['max_evidence_chars'] = 900
        text = "# 核查\n" + "传感器报警核查需要原始资料。" * 90
        result = self.add_document(text)
        evidence, warnings, stats = self.rag.retrieve("传感器报警", semantic=False)
        self.assertTrue(evidence[0]["unit_metadata"]["clause_incomplete"])
        self.assertIn("行", evidence[0]["location"])
        self.assertTrue(any("不完整" in warning for warning in warnings))

    def test_complete_parent_over_old_900_character_cap_is_reassembled(self):
        self.config['retrieval']['max_evidence_chars'] = 1600
        self.add_document('# 模拟完整章节\n' + '模拟监测资料。' * 180)
        evidence, _, _ = self.rag.retrieve('模拟监测资料', semantic=False)
        self.assertEqual(len(evidence), 1)
        self.assertGreater(len(evidence[0]['content']), 900)
        self.assertFalse(evidence[0]['unit_metadata']['clause_incomplete'])

    def test_strongest_semantic_passage_survives_many_weak_lexical_matches(self):
        self.config['retrieval']['top_k'] = 2
        semantic = self.add_document('# 模拟定义\n甲乙丙丁的模拟定义。\n# 模拟概述\n监测数据核查。', filename='semantic.md')
        for i in range(4):self.add_document('监测数据核查。', filename=f'lexical{i}.md')
        rows = self.rag.repository.published_units()
        self.rag.repository.save_vectors(rows, [[1, 0] if '甲乙丙丁' in row['content'] else [0, 1]
                                              for row in rows], self.config['embedding']['model'])
        first = next(row['id'] for row in rows if row['doc_id'] == semantic['id'] and '监测数据' in row['content'])
        others = [row['id'] for row in rows if row['doc_id'] != semantic['id']]
        with patch.object(self.client, 'embed', return_value=[[1, 0]]), patch(
                'rag_system.retrieval.engine.bm25', return_value=[(first, 1), *[(key, .9) for key in others]]):
            evidence, _, _ = self.rag.retrieve('监测数据核查')
        self.assertTrue(any('甲乙丙丁' in item['content'] for item in evidence))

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
        self.assertEqual(post.call_args.kwargs['timeout'], self.config['llm'].get('request_timeout', 60))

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

    def test_uncited_prefix_before_designated_refusal_is_discarded(self):
        from rag_system.models.client import REFUSAL
        chat = OpenAIChatClient(self.config)
        with patch('rag_system.models.client.post_json', return_value={'choices': [{'message': {
                'content': '前置说明甚至可能包含未经证明的数字999。'+REFUSAL}}]}):
            answer, _ = chat.generate('软件模拟问题', {}, {}, [])
        self.assertEqual(answer, REFUSAL)

    def test_empty_coverage_does_not_consume_source_budget(self):
        chat = OpenAIChatClient(self.config)
        from rag_system.models.client import REFUSAL
        self.add_document('Synthetic English evidence.', metadata={'language': 'en'})
        evidence, _, _ = self.rag.retrieve('Synthetic English evidence', semantic=False)
        with patch('rag_system.models.client.post_json', return_value={'choices': [{'message': {'content': REFUSAL}}]}) as post:
            chat.generate('模拟问题', {}, {}, evidence, retrieval_stats={'missing_document_ids': []})
        data = json.loads(post.call_args.args[1]['messages'][-1]['content'])
        self.assertEqual(data['retrieval_coverage'], {})
        self.assertEqual(data['question'], '模拟问题')

    def test_reference_only_lines_are_rejected_instead_of_treating_them_as_claim_support(self):
        self.add_document("报警核查需要查看原件。")
        evidence, _, _ = self.rag.retrieve("报警核查", semantic=False)
        chat = OpenAIChatClient(self.config)
        with patch("rag_system.models.client.post_json", return_value={"choices": [{"message": {"content": "模拟结论。\n[E1]"}}]}):
            with self.assertRaisesRegex(RuntimeError, "单独成行"):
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
