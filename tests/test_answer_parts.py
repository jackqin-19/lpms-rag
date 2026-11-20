import unittest
from unittest.mock import patch

from rag_system.config import load_config
from rag_system.models.client import AnswerValidationError, OpenAIChatClient
from rag_system.models.streaming import Cancellation, GenerationCancelled
from rag_system.services.answer_parts import compact_repeated_claims, recover_independent_blocks
from rag_system.services.grounding import grounding_issues
from tests.helpers import RagTestCase


def sources():
    return [dict(doc_id='synthetic', citation=f'E{i}', title='Synthetic source', version='TEST',
                 equipment='', condition='', location='Synthetic section',
                 source_metadata={'language': 'en'}, unit_metadata={}, selection_required=True, content=text)
            for i, text in enumerate(('Synthetic alpha value is 1.', 'Synthetic beta value is 2.'), 1)]


def response(text, finish='stop'):
    return {'choices': [{'message': {'content': text}, 'finish_reason': finish}], 'usage': {'completion_tokens': 20}}


class IndependentAnswerTests(unittest.TestCase):
    def test_english_sentence_final_number_is_checked_without_decimal_confusion(self):
        self.assertFalse(grounding_issues('模拟甲值为1[E1]。', sources()[:1]))
        evidence = sources()[:1]; evidence[0]['content'] = 'Synthetic alpha value is 1.5.'
        self.assertTrue(grounding_issues('模拟甲值为1[E1]。', evidence))
        self.assertFalse(grounding_issues('模拟甲值为1.5[E1]。', evidence))

    def test_failed_repair_retains_only_independent_unchanged_block(self):
        client = OpenAIChatClient(load_config())
        draft = '模拟甲值为99[E1]。\n模拟乙值为2[E2]。'
        with patch.object(client, '_complete', side_effect=[response(draft), response(draft)]) as complete:
            answer, usage = client.generate('模拟甲值和乙值各是多少？', {}, {}, sources())
        self.assertEqual(complete.call_count, 2)
        self.assertTrue(answer.startswith('模拟乙值为2[E2]。\n\n'))
        self.assertNotIn('99', answer)
        self.assertIn('未完成部分', answer)
        self.assertEqual(usage['answer_partial_fallback']['unresolved_references'], ['E1'])
        self.assertFalse(usage['answer_partial_fallback']['semantic_support_proven'])
        self.assertFalse(usage['answer_repair']['completed'])
        self.assertEqual(usage['generation_evidence_citations'], ['E1', 'E2'])

    def test_truncated_or_invalid_citation_drafts_are_not_recovered(self):
        client = OpenAIChatClient(load_config())
        for draft, finish in [('模拟甲值为99[E1]。\n模拟乙值为2[E2]。', 'length'),
                              ('模拟甲值为99[E99]。\n模拟乙值为2[E2]。', 'stop')]:
            with self.subTest(finish=finish), patch.object(client, '_complete',
                    side_effect=[response(draft, finish), response(draft, finish)]):
                with self.assertRaises(AnswerValidationError):
                    client.generate('模拟甲值和乙值各是多少？', {}, {}, sources())

    def test_shared_qualifiers_lists_comparisons_and_dependent_prose_stay_whole(self):
        good = '模拟乙值为2[E2]。'
        for draft, question in [
                ('以下至少一项成立[E1]。\n模拟甲值为99[E1]。\n'+good, '模拟值？'),
                ('- 模拟甲值为99[E1]。\n- '+good, '模拟值？'),
                ('模拟甲值为99[E1]。\n其对应乙值为2[E2]。', '模拟值？'),
                ('在模拟温度99条件下[E1]。\n模拟甲值为99[E1]。\n'+good, '模拟值？'),
                ('仅适用模拟温度99[E1]。\n模拟甲值为99[E1]。\n'+good, '模拟值？'),
                ('At a synthetic temperature 99[E1].\nSynthetic beta value is 2[E2].', 'Synthetic values?'),
                ('模拟甲值为99[E1]。\n'+good, '对比两种模拟值的差异？'),
                ('模拟甲值为99[E1]。'+good, '模拟值？'),
                ('模拟甲值为99[E1]。\n模拟乙值为88[E2]。', '模拟值？')]:
            with self.subTest(draft=draft):
                self.assertIsNone(recover_independent_blocks(draft, sources(), question))

    def test_incomplete_source_cannot_supply_retained_block(self):
        evidence = sources()
        evidence[1]['unit_metadata']['clause_incomplete'] = True
        self.assertIsNone(recover_independent_blocks('模拟甲值为99[E1]。\n模拟乙值为2[E2]。', evidence, '模拟值？'))

    def test_full_success_does_not_enter_partial_recovery(self):
        client = OpenAIChatClient(load_config())
        valid = '模拟甲值为1[E1]。\n模拟乙值为2[E2]。'
        with patch.object(client, '_complete', return_value=response(valid)) as complete:
            answer, usage = client.generate('模拟甲值和乙值各是多少？', {}, {}, sources())
        self.assertEqual(complete.call_count, 1)
        self.assertEqual(answer, valid)
        self.assertNotIn('answer_partial_fallback', usage)

    def test_cancellation_during_failed_repair_does_not_return_partial_answer(self):
        client = OpenAIChatClient(load_config()); cancel = Cancellation()
        draft = '模拟甲值为99[E1]。\n模拟乙值为2[E2]。'
        calls = []
        def complete(*_args, **_kwargs):
            calls.append(True)
            if len(calls) == 2: cancel.cancel()
            return response(draft)
        with patch.object(client, '_complete', side_effect=complete):
            with self.assertRaises(GenerationCancelled):
                client.generate('模拟值是多少？', {}, {}, sources(), cancel=cancel)
        self.assertEqual(len(calls), 2)

    def test_exact_duplicate_compaction_keeps_first_reference_without_inference(self):
        draft = '模拟冲击信号[E1]；模拟冲击信号[E2]。'
        client = OpenAIChatClient(load_config())
        with patch.object(client, '_complete', return_value=response(draft)) as complete:
            answer, usage = client.generate('模拟报警类别是什么？', {}, {}, sources())
        self.assertEqual(complete.call_count, 1)
        self.assertEqual(answer, '模拟冲击信号[E1]。')
        self.assertEqual(usage['answer_compaction']['removed_exact_duplicates'], 1)

    def test_compaction_preserves_conditions_units_sources_and_explicit_comparison(self):
        for draft in ('条件甲为模拟类别[E1]；条件乙为模拟类别[E2]。',
                      '模拟电压1.0V[E1]；模拟电压10V[E2]。',
                      '模拟功率1mW[E1]；模拟功率1MW[E2]。',
                      '以下至少一项：模拟类别[E1]；模拟类别[E2]。'):
            self.assertEqual(compact_repeated_claims(draft, sources(), '模拟类别？'), (draft, 0))
        draft = '模拟类别[E1]；模拟类别[E2]。'
        evidence = sources(); evidence[1]['doc_id'] = 'another-source'
        self.assertEqual(compact_repeated_claims(draft, evidence, '模拟类别？'), (draft, 0))
        self.assertEqual(compact_repeated_claims(draft, sources(), '分别对比模拟类别？'), (draft, 0))
        self.assertEqual(compact_repeated_claims(draft, sources(), '模拟类别是什么？另一条件类别是什么？'), (draft, 0))

    def test_unrequested_repeated_formula_uses_single_concise_repair(self):
        evidence = sources()[:1]
        evidence[0]['content'] = '模拟趋势扩大为甲结果，缩小为乙结果；表达式含ΔTa、ΔTb、ΔTc。'
        long = '模拟趋势扩大为甲结果[E1]。依据ΔTa、ΔTb和ΔTc的模拟表达式展开[E1]。'
        concise = '模拟趋势扩大为甲结果，缩小为乙结果[E1]。'
        client = OpenAIChatClient(load_config())
        with patch.object(client, '_complete', side_effect=[response(long), response(concise)]) as complete:
            answer, _ = client.generate('模拟趋势扩大或缩小时如何判断？', {}, {}, evidence)
        self.assertEqual(complete.call_count, 2)
        self.assertEqual(answer, concise)
        self.assertIn('省略额外长公式', complete.call_args.args[0]['messages'][-1]['content'])
        with patch.object(client, '_complete', return_value=response(long)) as complete:
            client.generate('请解释模拟趋势公式中的变量', {}, {}, evidence)
        self.assertEqual(complete.call_count, 1)
        quoted = evidence[0]['content']+'[E1]'
        with patch.object(client, '_complete', return_value=response(quoted)) as complete:
            answer, _ = client.generate('请逐字摘录原文', {}, {}, evidence)
        self.assertEqual(complete.call_count, 1)
        self.assertEqual(answer, quoted)

    def test_failed_style_repair_preserves_original_without_extra_retries(self):
        evidence = sources()[:1]
        evidence[0]['content'] = '模拟趋势扩大为甲结果，表达式含ΔTa、ΔTb、ΔTc。'
        original = '模拟趋势扩大为甲结果[E1]。依据ΔTa、ΔTb和ΔTc的模拟表达式展开[E1]。'
        client = OpenAIChatClient(load_config())
        for bad in (response(original), response('模拟新增数值99[E1]。')):
            with self.subTest(bad=bad), patch.object(client, '_complete',
                    side_effect=[response(original), bad]) as complete:
                answer, usage = client.generate('模拟趋势如何判断？', {}, {}, evidence)
            self.assertEqual(complete.call_count, 2)
            self.assertEqual(answer, original)
            self.assertEqual(usage['answer_compaction']['concise_repair'], 'not_adopted')
            self.assertNotIn('answer_partial_fallback', usage)

    def test_content_repair_is_usable_even_if_optional_style_is_not_compact(self):
        evidence = sources()[:1]
        evidence[0]['content'] = '模拟值为1，表达式含ΔTa、ΔTb、ΔTc。'
        repaired = '模拟值为1[E1]。依据ΔTa、ΔTb和ΔTc的模拟表达式展开[E1]。'
        client = OpenAIChatClient(load_config())
        with patch.object(client, '_complete', side_effect=[response('模拟值为99[E1]。'), response(repaired)]) as complete:
            answer, usage = client.generate('模拟结果是什么？', {}, {}, evidence)
        self.assertEqual(complete.call_count, 2)
        self.assertEqual(answer, repaired)
        self.assertTrue(usage['answer_repair']['completed'])


class PartialResponseTests(RagTestCase):
    def test_qa_reports_partial_status_and_keeps_source_locations(self):
        self.add_document('# Alpha\nSynthetic alpha value is 1.\n# Beta\nSynthetic beta value is 2.',
                          metadata={'language': 'en'})
        evidence, _, _ = self.rag.retrieve('Synthetic alpha beta value', semantic=False)
        by_term = {name: next(e['citation'] for e in evidence if name in e['content']) for name in ('alpha', 'beta')}
        draft = f"模拟甲值为99[{by_term['alpha']}]。\n模拟乙值为2[{by_term['beta']}]。"
        self.rag.qa.client = OpenAIChatClient(self.config)
        with patch('rag_system.models.client.post_json', side_effect=[response(draft), response(draft)]) as complete:
            result = self.rag.ask('Synthetic alpha beta value')
        self.assertEqual(complete.call_count, 2)
        self.assertEqual(result['mode'], '本地模型生成')
        self.assertEqual(result['validation']['answer_completeness'], 'partial')
        self.assertEqual(result['validation']['claim_support'], 'not_automatically_verified')
        self.assertTrue(any(n['code'] == 'partial_answer_retained' for n in result['notices']))
        self.assertEqual([e['location'] for e in result['evidence']], [e['location'] for e in evidence])
