import hashlib
from unittest.mock import patch

from rag_system.models.client import ContextBudgetExceeded
from rag_system.retrieval.scope import clause_ids, parse_scope, patent_ids
from rag_system.retrieval.selection import heading_fragment
from tests.helpers import RagTestCase


B = "CN123456789B"
A = "CN987654321A"


class ScopeTests(RagTestCase):
    def add_clauses(self, clauses, code=B, filename=None):
        raw = ("synthetic source fixture " + code).encode()
        source = {"id": code, "sha256": hashlib.sha256(raw).hexdigest(), "original_path": filename or code+".pdf",
                  "title": "模拟定位资料 " + code, "code": code}
        units = [{"source_id": code, "content": content, "clause": clause, "pdf_page": index+1,
                  "heading": "模拟说明", "location": f"模拟PDF第{index+1}页{clause}"}
                 for index, (clause, content) in enumerate(clauses)]
        result = self.rag.ingest_prepared(source, units, raw)
        self.rag.publish(result["id"], acknowledge_warnings=True)
        return result

    def test_identifier_normalizes_fullwidth_and_layout_spaces(self):
        self.assertEqual(patent_ids("ＣＮ１２３４５６７８９Ｂ"), [B])
        self.assertEqual(patent_ids("CN 123 456 789 B"), [B])
        self.assertEqual(patent_ids(B + "1"), [B+"1"])

    def test_clause_ranges_are_expanded_in_order_and_bounded(self):
        self.assertEqual(clause_ids("[0022]–[0024]，第47段，第47段"), ["[0022]", "[0023]", "[0024]", "[0047]"])
        self.assertEqual(clause_ids("第1至3段"), ["[0001]", "[0002]", "[0003]"])
        for text in ("[0047]–[0022]", "[0001]至[9999]"):
            with self.assertRaises(ValueError): clause_ids(text)
        self.assertFalse(clause_ids("第5页、46维、2026年与[E1]"))

    def test_locators_are_bound_to_their_respective_documents(self):
        scope = parse_scope(B + "[0022]与" + A + "[0033]，再查" + B + "[0046]")
        self.assertEqual(scope.clauses, {B: ["[0022]", "[0046]"], A: ["[0033]"]})
        self.assertEqual(scope.documents, [B, A])

    def test_shared_trailing_locator_applies_to_both_listed_documents(self):
        self.assertEqual(parse_scope(B + "与" + A + "的[0043]有何区别？").clauses,
                         {B: ["[0043]"], A: ["[0043]"]})
        self.assertEqual(parse_scope(B + "有哪些类别？" + A + "的[0043]是什么？").clauses,
                         {B: [], A: ["[0043]"]})

    def test_missing_shared_locator_in_one_source_prevents_a_complete_comparison(self):
        self.add_clauses([("[0001]", "第一份模拟原文。")])
        self.add_clauses([("[0002]", "第二份其他段落。")], code=A)
        result = self.rag.ask(B + "和" + A + "的[0001]有何区别？", generate=False)
        self.assertEqual(result["mode"], "原文摘录")
        self.assertEqual(result["stats"]["missing_source_locators"], [{"document": A, "clause": "[0001]"}])
        self.assertFalse(self.client.generate_calls)

    def test_unscoped_locator_is_not_assigned_to_an_arbitrary_source(self):
        self.add_clauses([("[0001]", "模拟条款。")])
        result = self.rag.ask("说明书[0001]讲什么？")
        self.assertFalse(result["evidence"])
        self.assertEqual(self.client.generate_calls, [])
        self.assertEqual(result["stats"]["ambiguous_source_locators"], ["[0001]"])

    def test_exact_clause_works_even_without_keyword_or_vector_hits(self):
        self.add_clauses([("[0001]", "甲乙丙丁。"), ("[0002]", "戊己庚辛。")])
        evidence, _, _ = self.rag.retrieve("ＣＮ１２３４５６７８９Ｂ 第2段", semantic=False)
        self.assertEqual([e["unit_metadata"]["clause"] for e in evidence], ["[0002]"])
        self.assertIn("question:locator", evidence[0]["match_reasons"])
        self.assertTrue(evidence[0]["selection_required"])

    def test_missing_clause_never_uses_another_clause(self):
        self.add_clauses([("[0001]", "模拟原文。")])
        result = self.rag.ask(B + "[9999]讲什么？", generate=False)
        self.assertFalse(result["evidence"])
        self.assertEqual(self.client.generate_calls, [])
        self.assertEqual(result["stats"]["missing_source_locators"], [{"document": B, "clause": "[9999]"}])
        self.assertIn("已发布知识", result["answer"])

    def test_caption_is_not_used_as_a_standalone_answer_but_can_be_requested(self):
        self.add_clauses([("[0001]", "有效通道数据提取："), ("[0002]", "这是有效通道数据的模拟定义。")])
        evidence, _, stats = self.rag.retrieve(B + "有效通道数据如何定义？", semantic=False)
        self.assertEqual([e["unit_metadata"]["clause"] for e in evidence], ["[0002]"])
        self.assertEqual(stats["heading_fragments_skipped"], 1)
        evidence, _, _ = self.rag.retrieve(B + "第1段", semantic=False)
        self.assertEqual(evidence[0]["content"], "有效通道数据提取：")

    def test_condition_and_numeric_fragments_are_not_dropped_as_captions(self):
        self.assertTrue(heading_fragment("特征提取："))
        for text in ("仅在稳态条件下的处理方法：", "1.0V阈值处理方法：", "如果不满足条件时的处理步骤："):
            self.assertFalse(heading_fragment(text))

    def test_partly_missing_clauses_return_only_available_originals(self):
        self.add_clauses([("[0001]", "模拟原文。")])
        result = self.rag.ask(B + "[0001]与[9999]有什么区别？", generate=False)
        self.assertEqual(result["mode"], "原文摘录")
        self.assertEqual(len(result["evidence"]), 1)
        self.assertFalse(self.client.generate_calls)

    def test_explicitly_requested_identical_clauses_keep_both_locations(self):
        self.add_clauses([("[0001]", "重复模拟条款。"), ("[0002]", "重复模拟条款。")])
        evidence, _, _ = self.rag.retrieve(B + "比较[0001]和[0002]", semantic=False)
        self.assertEqual([e["unit_metadata"]["clause"] for e in evidence], ["[0001]", "[0002]"])

    def test_top_k_limit_is_explicit_and_prevents_a_complete_model_answer(self):
        self.add_clauses([(f"[{i:04d}]", f"第{i}个模拟条款。") for i in range(1, 5)])
        result = self.rag.ask(B + "请摘录[0001]–[0004]", generate=False)
        self.assertEqual(result["mode"], "原文摘录")
        self.assertEqual(result["stats"]["uncovered_source_locators"], [{"document": B, "clause": "[0004]"}])
        self.assertFalse(self.client.generate_calls)

    def test_source_segments_reserve_each_document_in_a_two_topic_request(self):
        self.add_clauses([("[0001]", "模拟信号类别有甲类、乙类和丙类，共三类。")])
        self.add_clauses([("[0002]", "测试信息包括甲来源、乙来源以及丙来源中的至少一项。")], code=A)
        evidence, _, _ = self.rag.retrieve(B + "有哪些信号类别？" + A + "的测试信息包括哪些来源？", semantic=False)
        self.assertEqual({e["version"] for e in evidence}, {B, A})
        self.assertEqual(len(evidence), 2)
        self.assertTrue(all(e["selection_required"] for e in evidence))

    def test_model_budget_never_drops_required_locator_evidence(self):
        self.add_clauses([("[0001]", "第一模拟条款。"), ("[0002]", "第二模拟条款。")])
        with patch.object(self.client, "generate", side_effect=ContextBudgetExceeded("test budget")) as generate:
            result = self.rag.ask(B + "请比较[0001]与[0002]")
        self.assertEqual(generate.call_count, 1)
        self.assertEqual(result["mode"], "原文摘录")
        self.assertEqual(len(result["evidence"]), 2)
        self.assertTrue(any(n["code"] == "required_context_fallback" for n in result["notices"]))

    def test_incomplete_parent_does_not_count_as_complete_locator_coverage(self):
        self.config['retrieval']['max_evidence_chars'] = 900
        self.add_clauses([("[0001]", "模拟长原文。"*100), ("[0001]", "模拟续文。"*100)])
        result = self.rag.ask(B + "请解释[0001]", generate=False)
        self.assertEqual(result["mode"], "原文摘录")
        self.assertTrue(result["stats"]["uncovered_source_locators"])
        self.assertFalse(self.client.generate_calls)

    def test_doi_scope_and_exact_title_are_version_bound(self):
        title = 'Synthetic Study of Reactor Monitoring Dataset Origins'
        code = '10.1234/SYNTHETIC.2026'
        wanted = self.add_document('模拟数据集来源说明。', filename='study.md', version=code, title=title)
        self.add_document('模拟数据集来源说明。', filename='other.md', version='10.1234/other')
        for question in (code+'的数据集来源？', title+'的数据集来源？'):
            evidence, _, stats = self.rag.retrieve(question, semantic=False)
            self.assertEqual({item['doc_id'] for item in evidence}, {wanted['id']})
            self.assertEqual(stats['requested_document_ids'], [code.lower()])
        missing = self.rag.ask('10.1234/missing的数据集来源？', generate=False)
        self.assertFalse(missing['evidence'])
        self.assertEqual(missing['stats']['missing_document_ids'], ['10.1234/missing'])

    def test_title_topic_similarity_does_not_resolve_a_source(self):
        title = 'Synthetic Study of Reactor Monitoring Dataset Origins'
        from rag_system.retrieval.scope import parse_scope
        scoped = parse_scope(title+'的数据来自哪里？', {title: '10.1234/mock'})
        self.assertNotIn(title, scoped.ranking_question)
        self.assertEqual(scoped.documents, ['10.1234/mock'])
        self.assertFalse(parse_scope('Reactor monitoring数据', {title: '10.1234/mock'}).documents)

    def test_doi_punctuation_preserves_balanced_suffix_parentheses(self):
        self.assertEqual(parse_scope('(https://doi.org/10.1234/Example).').documents, ['10.1234/example'])
        self.assertEqual(parse_scope('10.1234/example(abc)').documents, ['10.1234/example(abc)'])
