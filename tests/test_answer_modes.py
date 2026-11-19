"""User selection controls retrieval; models need only text completions."""
from unittest.mock import patch

from rag_system.models.client import OpenAIChatClient
from tests.helpers import RagTestCase


class AnswerModeTests(RagTestCase):
    def test_disabled_knowledge_never_retrieves_even_for_a_professional_question(self):
        with patch.object(self.client, 'generate_chat', return_value=('模型直接回答', {})) as model, \
             patch.object(self.rag.retriever, 'retrieve', side_effect=AssertionError('不应检索')), \
             patch.object(self.client, 'embed', side_effect=AssertionError('不应编码')):
            result = self.rag.ask('CN107544337B有哪些信号类别？', use_knowledge=False)
        model.assert_called_once()
        self.assertEqual(result['answer'], '模型直接回答')
        self.assertTrue(result['stats']['retrieval_skipped'])
        self.assertEqual(result['evidence'], [])
        self.assertEqual(result['notices'], [])

    def test_enabled_knowledge_retrieves_original_question_before_generation(self):
        self.add_document('模拟阀门资料，需核对原件。')
        events = []
        original_retrieve = self.rag.retriever.retrieve
        def retrieve(context):
            events.append(('retrieve', context.question))
            return original_retrieve(context)
        def generate(question, conditions, facts, evidence, stats):
            events.append(('generate', question))
            self.assertTrue(evidence)
            return '模拟结论。[E1]', {}
        with patch.object(self.rag.retriever, 'retrieve', side_effect=retrieve), \
             patch.object(self.client, 'generate_chat', side_effect=AssertionError('不应由模型决定')), \
             patch.object(self.client, 'generate_with_knowledge', side_effect=generate):
            result = self.rag.ask('模拟阀门', use_knowledge=True)
        self.assertEqual(events, [('retrieve', '模拟阀门'), ('generate', '模拟阀门')])
        self.assertFalse(result['stats']['retrieval_skipped'])
        self.assertEqual(result['validation']['reference_ids'], 'checked')

    def test_omitted_switch_defaults_to_retrieval(self):
        with patch.object(self.rag.retriever, 'retrieve', wraps=self.rag.retriever.retrieve) as retrieve:
            result = self.rag.ask('你好')
        retrieve.assert_called_once()
        self.assertFalse(result['stats']['retrieval_skipped'])

    def test_empty_result_can_explain_gap_and_answer_ordinary_part(self):
        with patch.object(self.client, 'generate_with_knowledge', return_value=('知识库未找到相关依据；1+1等于2。', {})) as model:
            result = self.rag.ask('CN999999999A讲什么？另外1+1等于几？')
        self.assertEqual(model.call_args.args[3], [])
        self.assertEqual(model.call_args.args[4]['missing_document_ids'], ['CN999999999A'])
        self.assertIn('1+1等于2', result['answer'])
        self.assertEqual(result['evidence'], [])

    def test_only_retrieve_overrides_disabled_switch_without_chat(self):
        with patch.object(self.client, 'generate_chat', side_effect=AssertionError('不应生成')), \
             patch.object(self.client, 'generate_with_knowledge', side_effect=AssertionError('不应生成')):
            result = self.rag.ask('资料查询', generate=False, use_knowledge=False)
        self.assertFalse(result['stats']['retrieval_skipped'])
        self.assertEqual(result['response_kind'], 'knowledge')

    def test_both_modes_work_without_tool_call_support_or_extra_tools(self):
        self.config['llm']['supports_tools'] = False
        self.config['llm']['extra_body'] = {'tools': [{'type': 'function'}], 'tool_choice': 'auto'}
        chat = OpenAIChatClient(self.config)
        from rag_system.models.client import REFUSAL
        response = {'choices': [{'message': {'content': REFUSAL}}]}
        with patch('rag_system.models.client.post_json', return_value=response) as post:
            chat.generate_chat('你好', {}, {})
            chat.generate_with_knowledge('模拟问题', {}, {}, [], {})
        self.assertEqual(post.call_count, 2)
        for call in post.call_args_list:
            payload = call.args[1]
            self.assertNotIn('tools', payload)
            self.assertNotIn('tool_choice', payload)
            self.assertEqual([m['role'] for m in payload['messages']], ['system', 'user'])

    def test_unsolicited_tool_request_is_never_executed(self):
        chat = OpenAIChatClient(self.config)
        response = {'choices': [{'message': {'tool_calls': [{'function': {'name': 'anything'}}]}}]}
        with patch('rag_system.models.client.post_json', return_value=response):
            with self.assertRaises(RuntimeError):
                chat.generate_chat('测试', {}, {})

    def test_unknown_evidence_reference_falls_back_to_original(self):
        self.add_document('模拟阀门资料。')
        chat = OpenAIChatClient(self.config)
        response = {'choices': [{'message': {'content': '模拟结论[E9]'}}]}
        with patch.object(self.client, 'generate_with_knowledge', side_effect=chat.generate_with_knowledge), \
             patch('rag_system.models.client.post_json', return_value=response):
            result = self.rag.ask('模拟阀门')
        self.assertEqual(result['mode'], '原文摘录')
        self.assertTrue(any(n['code'] == 'generation_fallback' for n in result['notices']))

    def test_empty_result_model_failure_preserves_source_gap(self):
        with patch.object(self.client, 'generate_with_knowledge', side_effect=RuntimeError('模拟离线')):
            result = self.rag.ask('CN999999999A讲什么？')
        self.assertIn('CN999999999A', result['answer'])
        self.assertEqual(result['mode'], '缺少证据')
        self.assertTrue(any(n['code'] == 'generation_fallback' for n in result['notices']))
