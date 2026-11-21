"""Synthetic reading boundaries; fixtures are not engineering evidence."""
import copy
import json
import unittest
from unittest.mock import patch

from rag_system.config import load_config
from rag_system.models.client import AnswerValidationError, OpenAIChatClient
from rag_system.models.reading_focus import reading_structure, structure_issues


class ReadingStructureTests(unittest.TestCase):
    def source(self, text, **metadata):
        return {'citation':'E1','content':text,'unit_metadata':metadata}

    def test_steps_keep_every_literal_operation_in_order_and_do_not_rewrite_source(self):
        text='模拟方法的整理步骤包括：\n取得模拟输入；\n将输入与模拟状态对应，形成结果。'
        evidence=[self.source(text)];before=copy.deepcopy(evidence)
        self.assertEqual(reading_structure('模拟整理步骤如何形成结果？',evidence),
                         {'E1':{'steps':['取得模拟输入；','将输入与模拟状态对应，形成结果。'],
                                'introduction':'模拟方法的整理步骤'}})
        self.assertEqual(evidence,before)

    def test_unrequested_steps_and_ambiguous_or_truncated_lists_are_not_inferred(self):
        text='模拟步骤包括：\n模拟操作甲；\n模拟操作乙。'
        self.assertFalse(reading_structure('模拟结果的名称是什么？',[self.source(text)]))
        for invalid in (text[:-1],text+'\n其他内容包括：\n模拟丙。',text.replace('：\n','：')):
            with self.subTest(text=invalid):
                self.assertFalse(reading_structure('模拟步骤有哪些？',[self.source(invalid)]))
        for flag in ('clause_incomplete','source_incomplete'):
            self.assertFalse(reading_structure('模拟步骤有哪些？',[self.source(text,**{flag:True})]))
        self.assertFalse(reading_structure('第一个步骤如何操作？',[self.source(text)]))
        self.assertFalse(reading_structure('模拟步骤二如何操作？',[self.source(text)]))
        self.assertFalse(reading_structure('这些步骤的目的是什么？',[self.source(text)]))
        self.assertFalse(reading_structure('为什么要做这些步骤？',[self.source(text)]))
        self.assertFalse(reading_structure('模拟步骤有哪些？',[self.source('包括：\n模拟操作甲；\n模拟操作乙。')]))
        self.assertIn('steps',reading_structure('模拟步骤有哪些？',[self.source(text.replace('：\n','： \r\n'))])['E1'])

    def test_only_explicitly_requested_example_premise_is_marked_verbatim(self):
        premise='在一个示例中，模拟容器设置有模拟传感器；'
        evidence=[self.source(premise+'\n模拟信息可选甲或乙。')]
        self.assertEqual(reading_structure('请保留示例前提并列举模拟来源。',evidence),
                         {'E1':{'example_premise':premise}})
        self.assertFalse(reading_structure('简要列举模拟来源。',evidence))
        self.assertFalse(reading_structure('说明示例前提。',[self.source('未记录示例设置。')]))
        self.assertFalse(reading_structure('说明示例前提。',[self.source(premise+'\n'+premise)]))

    def test_plan_stays_with_its_own_citation(self):
        second=self.source('在一个示例中，模拟装置设置有模拟部件；')
        second['citation']='E2'
        result=reading_structure('保留示例前提。',[self.source('无示例设置。'),second])
        self.assertEqual(set(result),{'E2'})

    def test_example_and_optional_group_remain_separate_literal_source_spans(self):
        premise='在一个示例中，模拟装置设有模拟部件；'
        optional='所述模拟信息包括甲信息、乙信息和丙信息中的至少一项。'
        evidence=[self.source(premise+'\n'+optional)]
        plan=reading_structure('列举模拟来源并保留示例前提。',evidence)['E1']
        self.assertEqual(plan,{'example_premise':premise,'optional_group':optional})
        self.assertEqual(reading_structure('简要列举模拟来源。',evidence),{'E1':{'optional_group':optional}})
        self.assertNotIn('optional_group',reading_structure('保留示例前提。',
                         [self.source(premise+'\n'+optional+'\n'+optional)])['E1'])

    def test_model_request_preserves_original_and_regular_text_protocol(self):
        text='模拟步骤包括：\n取得模拟输入；\n将输入与模拟状态对应，形成结果。'
        evidence=[{**self.source(text),'doc_id':'synthetic','title':'模拟资料','version':'SIMULATED',
                   'equipment':'*','condition':'*','location':'模拟位置'}]
        response={'choices':[{'message':{'content':'取得模拟输入，再与模拟状态对应，形成结果[E1]。'},'finish_reason':'stop'}]}
        client=OpenAIChatClient(load_config())
        with patch.object(client,'_complete',return_value=response) as complete:
            client.generate('模拟步骤有哪些？',{}, {},evidence)
        payload=complete.call_args.args[0]
        current=json.loads(payload['messages'][-1]['content'])
        self.assertEqual(current['evidence'][0]['original_text'],text)
        self.assertEqual(current['evidence'][0]['reading_structure']['steps'][-1],'将输入与模拟状态对应，形成结果。')
        self.assertNotIn('tools',payload)
        self.assertEqual(complete.call_count,1)

    def test_literal_intro_or_single_step_echo_is_detected_but_paraphrases_are_not_rejected(self):
        text='对模拟输入进行转换并形成模拟结果；包括：\n将模拟信号转成模拟电压；\n模拟电压经滤波转换成数字信号；\n将数字信号进行模拟变换。'
        structure=reading_structure('处理步骤包括什么？',[self.source(text)])
        self.assertTrue(structure_issues('对模拟输入进行转换并形成模拟结果[E1]。',structure))
        self.assertTrue(structure_issues('模拟电压经滤波转换成数字信号[E1]。',structure))
        self.assertFalse(structure_issues('将模拟信号转成电压，再滤波转换成数字信号并作模拟变换[E1]。',structure))
        self.assertFalse(structure_issues('模拟电压经滤波转换成数字信号[E2]。',structure))

    def test_literal_check_preserves_decimal_points_and_signs(self):
        text='模拟操作步骤包括：\n模拟量10变为模拟信号；\n模拟信号经过滤波处理。'
        structure=reading_structure('模拟步骤有哪些？',[self.source(text)])
        self.assertFalse(structure_issues('模拟量1.0变为模拟信号[E1]。',structure))
        self.assertFalse(structure_issues('模拟量-10变为模拟信号[E1]。',structure))

    def test_incomplete_steps_use_one_repair_and_never_loop_or_keep_a_partial_step(self):
        text='对模拟输入进行转换并形成模拟结果；包括：\n将模拟信号转成模拟电压；\n模拟电压经滤波转换成数字信号；\n将数字信号进行模拟变换。'
        evidence=[{**self.source(text),'doc_id':'synthetic','title':'模拟资料','version':'SIMULATED',
                   'equipment':'*','condition':'*','location':'模拟位置'}]
        def response(answer):
            return {'choices':[{'message':{'content':answer},'finish_reason':'stop'}]}
        incomplete=response('模拟电压经滤波转换成数字信号[E1]。')
        complete_answer='将模拟信号转成模拟电压；模拟电压经滤波转换成数字信号；将数字信号进行模拟变换[E1]。'
        client=OpenAIChatClient(load_config())
        with patch.object(client,'_complete',side_effect=[incomplete,response(complete_answer)]) as complete:
            answer,usage=client.generate('处理步骤包括什么？',{}, {},evidence)
        self.assertEqual(complete.call_count,2);self.assertEqual(answer,complete_answer)
        self.assertTrue(usage['answer_repair']['completed'])
        with patch.object(client,'_complete',return_value=incomplete) as complete:
            with self.assertRaises(AnswerValidationError):client.generate('处理步骤包括什么？',{}, {},evidence)
        self.assertEqual(complete.call_count,2)

    def test_field_name_cannot_be_an_additional_reference_even_when_an_e_reference_exists(self):
        text='模拟信息包括甲信息、乙信息和丙信息中的至少一项。'
        evidence=[{**self.source(text),'doc_id':'synthetic','title':'模拟资料','version':'SIMULATED',
                   'equipment':'*','condition':'*','location':'模拟位置'}]
        invalid={'choices':[{'message':{'content':'甲信息[E1]。模拟信息包括甲信息、乙信息和丙信息中的至少一项[optional_group]。'},'finish_reason':'stop'}]}
        correct={'choices':[{'message':{'content':'模拟信息包括甲信息、乙信息和丙信息中的至少一项[E1]。'},'finish_reason':'stop'}]}
        client=OpenAIChatClient(load_config())
        with patch.object(client,'_complete',side_effect=[invalid,correct]) as complete:
            answer,usage=client.generate('列举模拟信息来源。',{}, {},evidence)
        self.assertEqual(complete.call_count,2)
        self.assertNotIn('[optional_group]',answer)
        self.assertTrue(usage['answer_repair']['completed'])
        with patch.object(client,'_complete',return_value=invalid) as complete:
            with self.assertRaises(AnswerValidationError):client.generate('列举模拟信息来源。',{}, {},evidence)
        self.assertEqual(complete.call_count,2)

    def test_literal_field_tag_in_requested_source_quote_is_not_misclassified_as_a_citation(self):
        text='模拟文档标签为[optional_group]。'
        evidence=[{**self.source(text),'doc_id':'synthetic','title':'模拟资料','version':'SIMULATED',
                   'equipment':'*','condition':'*','location':'模拟位置'}]
        response={'choices':[{'message':{'content':text+'[E1]'},'finish_reason':'stop'}]}
        with patch.object(OpenAIChatClient,'_complete',return_value=response) as complete:
            answer,_=OpenAIChatClient(load_config()).generate('逐字引用模拟文档标签。',{}, {},evidence)
        self.assertEqual(complete.call_count,1);self.assertIn('[optional_group]',answer)
