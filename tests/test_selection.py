from rag_system.retrieval.context import build_context
from rag_system.contracts import AskRequest
from rag_system.retrieval.selection import direct_alarm_branches, patent_ids, repeated_passage, row_patent_ids
from tests.helpers import RagTestCase


CODE = "CN123456789B"
QUESTION = CODE + "在满足和不满足预设测试工况条件时，分别按什么条件报警？"
POSITIVE = "在工况信息满足预设测试工况条件，且振动信息满足第一预设条件的情况下，生成模拟部件报警信号。"
NEGATIVE = "在工况信息不满足预设测试工况条件，且振动信息满足第二预设条件的情况下，生成模拟部件报警信号。"


class SelectionTests(RagTestCase):
    def test_complete_two_branch_passage_is_used_without_filling_top_k(self):
        self.add_document("# 完整条款\n" + POSITIVE + NEGATIVE + "\n# 单步\n判断工况信息是否满足预设测试工况条件。", version=CODE)
        evidence, _, stats = self.rag.retrieve(QUESTION, semantic=False)
        self.assertEqual(len(evidence), 1)
        self.assertIn(POSITIVE, evidence[0]["content"])
        self.assertIn(NEGATIVE, evidence[0]["content"])
        self.assertTrue(stats["focused_condition_lookup"])

    def test_identifier_aliases_keep_category_lookup_consistent(self):
        self.add_document("# 清单\n模拟信号类别有甲类、乙类和丙类，共三类。\n# 背景\n模拟信号类别需要结合原文。", version=CODE)
        for alias in (CODE.lower(), "CN 123456789 B", "ＣＮ１２３４５６７８９Ｂ"):
            evidence, _, stats = self.rag.retrieve(alias + "有哪些信号类别？", semantic=False)
            self.assertEqual(len(evidence), 1)
            self.assertTrue(stats["focused_category_lookup"])

    def test_simple_inclusion_list_is_not_repeated_as_several_sources(self):
        content = "所述测试信息包括来源甲采集的信息、来源乙采集的信息，以及来源丙采集的信息中的至少一项。"
        self.add_document("# 完整清单\n" + content + "\n# 重复背景\n例如，来源甲和来源乙提供测试信息。", version=CODE)
        evidence, _, stats = self.rag.retrieve(CODE + "的测试信息可以包括哪些来源？", semantic=False)
        self.assertEqual(len(evidence), 1)
        self.assertIn("至少一项", evidence[0]["content"])
        self.assertTrue(stats["focused_inclusion_lookup"])

    def test_inclusion_question_with_extra_method_keeps_multi_evidence_path(self):
        self.add_document("# 清单\n测试信息包括甲、乙以及丙。\n# 方法\n测试信息的获取方法需另查原文。", version=CODE)
        evidence, _, stats = self.rag.retrieve(CODE + "的测试信息包括哪些来源，如何获取？", semantic=False)
        self.assertFalse(stats["focused_inclusion_lookup"])
        self.assertEqual(len(evidence), 2)

    def test_separate_branch_passages_both_remain(self):
        self.add_document("# 正向条款\n" + POSITIVE + "\n# 反向条款\n" + NEGATIVE, version=CODE)
        evidence, _, stats = self.rag.retrieve(QUESTION, semantic=False)
        self.assertEqual(len(evidence), 2)
        self.assertFalse(stats["focused_condition_lookup"])

    def test_numeric_explanatory_and_monitoring_questions_do_not_use_one_passage_rule(self):
        row = {"title": CODE, "version": CODE, "content": POSITIVE + NEGATIVE, "_source": {}}
        for question in (QUESTION + "为什么？", QUESTION + "具体阈值是多少？", QUESTION + "比较区别。"):
            self.assertFalse(direct_alarm_branches(build_context(AskRequest(question=question)), row))
        context = build_context(AskRequest(question=QUESTION, signal_facts={"source": "模拟测试", "features": [{"name": "峰值", "value": 1}]}))
        self.assertFalse(direct_alarm_branches(context, row))

    def test_one_branch_does_not_match_both_positive_and_negative(self):
        row = {"title": CODE, "version": CODE, "content": NEGATIVE, "_source": {}}
        self.assertFalse(direct_alarm_branches(build_context(AskRequest(question=QUESTION)), row))

    def test_negated_alarm_action_never_qualifies_as_a_positive_alarm_branch(self):
        context = build_context(AskRequest(question=QUESTION))
        for phrase in ("不生成", "不能生成", "不得生成", "未生成"):
            row = {"title": CODE, "version": CODE, "content": POSITIVE.replace("生成", phrase) + NEGATIVE, "_source": {}}
            self.assertFalse(direct_alarm_branches(context, row))

    def test_incomplete_parent_is_never_treated_as_complete_focused_answer(self):
        self.config['retrieval']['max_evidence_chars'] = 900
        self.add_document("# 单个长章节\n" + POSITIVE + NEGATIVE + "模拟补充说明。" * 180, version=CODE)
        evidence, _, stats = self.rag.retrieve(QUESTION, semantic=False)
        self.assertTrue(evidence[0]["unit_metadata"]["clause_incomplete"])
        self.assertFalse(stats["focused_condition_lookup"])

    def test_named_patent_scope_excludes_other_version_suffix(self):
        wanted = self.add_document("报警核查模拟条款。", filename="b.md", version=CODE)
        self.add_document("报警核查模拟条款。", filename="a.md", version="CN123456789A")
        evidence, _, stats = self.rag.retrieve(CODE + "报警核查", semantic=False)
        self.assertEqual([e["doc_id"] for e in evidence], [wanted["id"]])
        self.assertEqual(stats["requested_document_ids"], [CODE])

    def test_title_reference_cannot_override_registered_publication_code(self):
        row = {"_source": {"code": CODE}, "version": CODE, "filename": CODE + ".pdf",
               "title": CODE + "引用CN999999999A的对照说明"}
        self.assertEqual(row_patent_ids(row), {CODE})

    def test_two_named_documents_are_not_collapsed_by_single_document_category_rule(self):
        self.add_document("模拟信号类别有甲类、乙类和丙类，共三类。", filename="b.md", version=CODE)
        other = "CN123456789A"
        self.add_document("模拟信号类别有丁类、戊类和己类，共三类。", filename="a.md", version=other)
        evidence, _, stats = self.rag.retrieve(CODE + "与" + other + "分别有哪些信号类别？", semantic=False)
        self.assertEqual({e["version"] for e in evidence}, {CODE, other})
        self.assertFalse(stats["focused_category_lookup"])

    def test_unknown_named_patent_does_not_call_answer_model(self):
        self.add_document("报警核查模拟条款。", version=CODE)
        result = self.rag.ask("CN999999999A的报警核查条件是什么？")
        self.assertFalse(result["evidence"])
        self.assertEqual(result["mode"], "缺少证据")
        self.assertEqual(self.client.generate_calls, [])
        self.assertEqual(result["stats"]["missing_document_ids"], ["CN999999999A"])

    def test_partial_missing_comparison_returns_available_originals_without_generation(self):
        self.add_document("报警核查模拟条款。", version=CODE)
        result = self.rag.ask(CODE + "与CN999999999A的报警核查有何区别？", generate=False)
        self.assertTrue(result["evidence"])
        self.assertEqual(result["mode"], "原文摘录")
        self.assertEqual(self.client.generate_calls, [])
        self.assertTrue(any(n["code"] == "requested_document_missing" for n in result["notices"]))

    def test_code_can_be_found_in_filename_and_is_case_insensitive(self):
        wanted = self.add_document("报警核查模拟条款。", filename=CODE + ".md", version="2026-11")
        evidence, _, _ = self.rag.retrieve(CODE.lower() + "报警核查", semantic=False)
        self.assertEqual(evidence[0]["doc_id"], wanted["id"])
        self.assertEqual(patent_ids("资料" + CODE + "与" + CODE.lower()), [CODE])

    def test_numeric_and_operator_differences_never_normalize_to_duplicates(self):
        for left, right in (("阈值为1.0V。", "阈值为10V。"), ("数值为-1。", "数值为1。"),
                            ("条件为x≤1。", "条件为x≥1。"), ("条件不满足。", "条件满足。"),
                            ("阈值为1mV。", "阈值为1MV。"), ("数值为1(2)。", "数值为12。"),
                            ("模拟序列为1 0。", "模拟序列为10。"),
                            ("步骤104，模拟条款。", "步骤105，模拟条款。")):
            self.assertFalse(repeated_passage(right, [{"content": left}]))
        self.assertTrue(repeated_passage("模拟\n条款。", [{"content": "模拟条款。"}]))
