import unittest
from rag_system.models.reading_focus import reading_focus, translation_terms

class ReadingFocusTests(unittest.TestCase):
    """All snippets are synthetic software fixtures, not engineering evidence."""
    def source(self,text,citation='E1'):
        return {'citation':citation,'content':text,'source_metadata':{'language':'en'}}
    def test_condition_quotes_are_literal_and_other_monitor_is_not_focused(self):
        text='Other monitors may vary. N-16 is unreliable at low power. Once a reactor trips, N-16 decays.'
        evidence=[self.source(text)]
        focus=reading_focus('N-16低功率或停堆有何局限？',evidence)['E1']
        self.assertEqual(len(focus),2)
        self.assertTrue(all(q in text for q in focus))
        self.assertEqual(evidence[0]['content'],text)
    def test_background_label_does_not_displace_primary_source(self):
        evidence=[self.source('Primary evidence.'),self.source('GSI-23 shutdown discussion.','E2')]
        self.assertFalse(reading_focus('GSI-23停堆说明？',evidence))
    def test_contrast_is_preserved_as_whole_sentence(self):
        text='This cannot be used alone, but can be an auxiliary variable.'
        self.assertEqual(reading_focus('能否单独使用？',[self.source(text)])['E1'],[text])
    def test_no_condition_or_decision_leaves_normal_source_unchanged(self):
        self.assertFalse(reading_focus('List signals.',[self.source('Signal definitions.')]))

    def test_english_query_uses_the_same_literal_condition_focus(self):
        text='N-16 is unreliable at low power. Once a reactor trips, N-16 decays.'
        focus=reading_focus('What happens to N-16 after a trip and at low power?',[self.source(text)])
        self.assertEqual(len(focus['E1']),2)

    def test_chinese_answer_repairs_long_english_prose_but_allows_requested_quote(self):
        from unittest.mock import patch
        from rag_system.config import load_config
        from rag_system.models.client import OpenAIChatClient
        evidence=[{'doc_id':'test','title':'Synthetic source','version':'TEST','equipment':'','condition':'','location':'fixture',
            'citation':'E1','content':'Synthetic original. This cannot be used alone but can be used as an auxiliary variable.'}]
        mixed={'choices':[{'message':{'content':'不能。This cannot be used alone but can be used as an auxiliary variable[E1].'},'finish_reason':'stop'}]}
        valid={'choices':[{'message':{'content':'不能单独使用，但可作为辅助变量[E1]。'},'finish_reason':'stop'}]}
        client=OpenAIChatClient(load_config())
        with patch.object(client,'_complete',side_effect=[mixed,valid]) as complete:
            answer,_=client.generate('能否单独使用？',{}, {},evidence)
        self.assertEqual(complete.call_count,2)
        self.assertIn('辅助',answer)
        with patch.object(client,'_complete',return_value=mixed) as complete:
            client.generate('请引用英文原句',{}, {},evidence)
        self.assertEqual(complete.call_count,1)

    def test_radiation_term_hint_does_not_rewrite_signal_decay(self):
        nuclear=[self.source('N-16 quickly decays after a reactor trip.')]
        self.assertIn('衰变',translation_terms('N-16怎么变化？',nuclear)['E1']['radioactive decay'])
        self.assertFalse(translation_terms('信号怎么变化？',[self.source('The vibration signal decays.')]))
        self.assertFalse(translation_terms('What happens to N-16?',nuclear))

    def test_low_level_unreliability_does_not_mean_impossible_response(self):
        from rag_system.services.grounding import grounding_issues
        evidence=[{'citation':'E1','content':'N-16 monitoring is not considered reliable at low power since lower levels of N-16 are available to trigger detector response.'}]
        self.assertTrue(grounding_issues('N-16水平不足以触发探测器[E1]。',evidence))
        self.assertTrue(grounding_issues('N-16无法有效触发探测器[E1]。',evidence))
        self.assertTrue(grounding_issues('N-16水平较低，难以触发探测器响应[E1]。',evidence))
        self.assertTrue(grounding_issues('N-16水平较低，很难有效触发探测器响应[E1]。',evidence))
        self.assertFalse(grounding_issues('N-16水平较低，低功率监测不可靠[E1]。',evidence))
        self.assertFalse(grounding_issues('不能据此说明N-16无法触发探测器[E1]。',evidence))

    def test_separate_however_half_is_not_highlighted_without_its_other_side(self):
        self.assertFalse(reading_focus('是否无需后续行动？',[self.source('A limited action is unnecessary. However, analysis continues.')]))

    def test_scope_repair_does_not_invent_a_continuation_absent_from_source(self):
        from rag_system.services.grounding import grounding_issues
        evidence=[{'citation':'E1','content':'No further action is necessary regarding coping analyses.'}]
        issues=grounding_issues('分析不再需要[E1]。',evidence)
        self.assertTrue(issues)
        self.assertFalse(any('继续分析' in message for message in issues))
