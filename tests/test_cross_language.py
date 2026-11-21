import unittest

from unittest.mock import patch
from tests.helpers import RagTestCase
from rag_system.services.grounding import normalize_quantified_list, grounding_issues


class CrossSourceAttributionTests(unittest.TestCase):
    evidence = [
        {'citation': 'E1', 'version': 'CN123456789A', 'content': '历史记录用于建立对照样本。'},
        {'citation': 'E2', 'version': 'CN987654321B', 'content': '实验台用于采集独立样本。'},
    ]

    def test_quote_present_elsewhere_is_still_wrong(self):
        answer = '原文写道：“历史记录用于建立对照样本”[E2]。'
        self.assertTrue(grounding_issues(answer, self.evidence))
        self.assertFalse(grounding_issues(answer.replace('E2', 'E1'), self.evidence))

    def test_each_named_source_needs_its_own_reference(self):
        answer = 'CN123456789A指出使用历史记录[E2]。CN987654321B报告了实验台样本[E1]。'
        self.assertTrue(grounding_issues(answer, self.evidence))
        correct = answer.replace('E2', 'TEMP').replace('E1', 'E2').replace('TEMP', 'E1')
        self.assertFalse(grounding_issues(correct, self.evidence))

    def test_comparison_needs_predicates_and_not_only_variable_names(self):
        row = {'citation':'E2', 'content':'卡滞：在第一时间阈值内，力矩信号达到一力矩阈值且阀位传感器动作参数为零。'}
        question = '泄漏初判和卡滞判断分别依据什么？'
        self.assertTrue(grounding_issues('卡滞判断依据力矩、阀位和时间阈值[E2]。', [row], question))
        self.assertFalse(grounding_issues('时间阈值内，卡滞判断要求力矩信号达到阈值，阀位传感器动作参数为零[E2]。', [row], question))

    def test_uncited_causal_tail_vs_evidence_gap(self):
        self.assertTrue(grounding_issues('实验台用于采集样本[E2]。因此误差消失。', self.evidence))
        self.assertFalse(grounding_issues('实验台用于采集样本[E2]。无法确定误差的根因。', self.evidence))

    def test_section_number_does_not_terminate_direct_variable_sentence(self):
        row = {'citation':'E1','content':'The indirect variable cannot accurately predict the outcome. '
               'The direct variables proposed in Section 2.2 are not suitable for prediction.'}
        self.assertFalse(grounding_issues('直接变量不适合用于预测[E1]。', [row], '直接变量适合用于预测吗？'))
        row['content'] = 'The indirect variable cannot accurately predict the outcome. Direct variables can assist.'
        self.assertTrue(grounding_issues('直接变量不适合用于预测[E1]。', [row], '直接变量适合用于预测吗？'))

    def test_repaired_comparison_can_retain_original_condition(self):
        from rag_system.services.literal_answers import restore_comparison_criterion
        row = {'citation': 'E2', 'version': 'CN987654321B',
               'content': '卡滞判断要求时间阈值内，力矩信号达到力矩阈值且阀位动作参数为零。'}
        question = 'CN123456789A和CN987654321B的卡滞判断依据分别是什么？'
        answer = 'CN123456789A使用时间记录[E1]。\nCN987654321B的卡滞判断依据力矩、阀位、时间阈值[E2]。'
        restored = restore_comparison_criterion(answer, [row], question)
        self.assertIn('“' + row['content'] + '”[E2]', restored)
        self.assertEqual(answer.splitlines()[0], restored.splitlines()[0])
        self.assertEqual(restore_comparison_criterion(answer, [{**row, 'version': 'CN123456789A'}], question), answer)


class CrossLanguageTests(RagTestCase):
    def test_named_foreign_language_source_uses_content_not_identifier_match(self):
        wanted = self.add_document('模拟有效通道定义。', version='CN123456789B', metadata={'language':'zh'})
        self.add_document('Another synthetic reference.', filename='other.md', metadata={'language':'en'})
        rows = self.rag.repository.published_units()
        self.rag.repository.save_vectors(rows, [[.45,.893] for row in rows],self.config['embedding']['model'])
        with patch.object(self.client,'embed',side_effect=lambda texts:[[1,0] for _ in texts]) as embed:
            evidence,_,_ = self.rag.retrieve('In CN123456789B, what is an effective channel?')
        self.assertEqual({e['doc_id'] for e in evidence},{wanted['id']})
        self.assertIn('CN123456789B',embed.call_args.args[0][0])
        self.assertFalse(self.client.generate_calls)

    def test_cross_language_number_is_exact_and_keeps_original_candidates(self):
        original = self.add_document('模拟主泵时延为2000秒。', metadata={'language':'zh'})
        target = self.add_document('Synthetic delay experiment of 200 seconds.',filename='english.md', metadata={'language':'en'})
        self.add_document('Synthetic delay of 2000 seconds.',filename='other.md', metadata={'language':'en'})
        rows = self.rag.repository.published_units()
        self.rag.repository.save_vectors(rows,[[1,0] for row in rows],self.config['embedding']['model'])
        with patch.object(self.client,'embed',return_value=[[1,0]]):
            evidence,_,_=self.rag.retrieve('主泵时延200秒是怎样得到的？')
        self.assertEqual(evidence[0]['doc_id'],target['id'])
        self.assertIn(original['id'],{e['doc_id'] for e in evidence})
        self.assertIn('question:cross_language_number',evidence[0]['match_reasons'])

    def test_shared_quantifier_moves_above_list_without_changing_source(self):
        source={'citation':'E1','content':'模拟信息包括甲来源、乙来源以及丙来源中的至少一项。'}
        answer='信息包括以下来源：\n\n- 甲来源[E1]。\n- 乙来源[E1]。\n- 丙来源中的至少一项[E1]。'
        result=normalize_quantified_list(answer,[source])
        self.assertLess(result.index('至少一项'),result.index('- 甲'))
        self.assertNotIn('丙来源中的至少一项',result)
        self.assertEqual(source['content'],'模拟信息包括甲来源、乙来源以及丙来源中的至少一项。')
        self.assertEqual(normalize_quantified_list(answer.replace('乙来源[E1]','乙来源[E2]'),[source]),answer.replace('乙来源[E1]','乙来源[E2]'))

    def test_time_limit_is_required_for_complete_conditions_but_not_a_single_field(self):
        source={'citation':'E1','content':'模拟判断在第一时间阈值内，条件甲成立且条件乙为零。'}
        answer='条件乙为零[E1]。'
        self.assertTrue(grounding_issues(answer,[source],'还要求哪些条件？'))
        self.assertFalse(grounding_issues(answer,[source],'条件乙是什么？'))

    def test_metadata_translation_cannot_be_presented_as_an_original_quote(self):
        source={'citation':'E1','content':'We inserted a synthetic delay of 200 seconds.'}
        self.assertTrue(grounding_issues('原文明确指出：“我们人为加入了200秒延迟”[E1]。',[source]))
        self.assertFalse(grounding_issues('原文指出：“We inserted a synthetic delay of 200 seconds.”[E1]。',[source]))
        self.assertFalse(grounding_issues('实验人为加入了200秒延迟[E1]。',[source]))

    def test_descriptive_metadata_is_not_fed_as_original_evidence(self):
        import json
        from rag_system.models.client import OpenAIChatClient
        self.add_document('模拟文献正文。',equipment='模拟设备',condition='模拟工况',metadata={'scope':'模拟简介不作原文'})
        evidence,_,_=self.rag.retrieve('模拟文献正文',semantic=False)
        with patch('rag_system.models.client.post_json',return_value={'choices':[{'message':{'content':'模拟回答[E1]'}}]}) as post:
            OpenAIChatClient(self.config).generate('模拟问题',{}, {},evidence)
        data=json.loads(post.call_args.args[1]['messages'][-1]['content'])
        self.assertNotIn('模拟简介不作原文',json.dumps(data,ensure_ascii=False))
        source=next(iter(data['sources'].values()))
        self.assertEqual(source['applicability']['equipment'],'模拟设备')
        self.assertEqual(source['applicability']['condition'],'模拟工况')
        self.assertEqual(data['evidence'][0]['original_text'],evidence[0]['content'])

    def test_cross_language_anchor_requires_semantic_support(self):
        self.add_document('模拟主泵200秒延迟。',metadata={'language':'zh'})
        other=self.add_document('Synthetic 200 seconds unrelated text.',filename='foreign.md',metadata={'language':'en'})
        rows=self.rag.repository.published_units()
        self.rag.repository.save_vectors(rows,[[0,1] if row['doc_id']==other['id'] else [1,0] for row in rows],self.config['embedding']['model'])
        with patch.object(self.client,'embed',return_value=[[1,0]]):
            evidence,_,_=self.rag.retrieve('主泵200秒延迟是什么？')
        self.assertFalse(any('question:cross_language_number' in e['match_reasons'] for e in evidence))

if __name__=='__main__':unittest.main()
