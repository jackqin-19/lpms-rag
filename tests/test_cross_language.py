import unittest
from unittest.mock import patch
from tests.helpers import RagTestCase
from rag_system.services.grounding import normalize_quantified_list, grounding_issues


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
