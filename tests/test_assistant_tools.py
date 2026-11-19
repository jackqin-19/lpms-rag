from unittest.mock import patch
from tests.helpers import RagTestCase
from rag_system.models.client import OpenAIChatClient


class AssistantToolTests(RagTestCase):
    def test_direct_model_response_keeps_language_ability_without_any_retrieval(self):
        with patch.object(self.client,'begin_assistant',return_value=({'role':'assistant','content':'本地模型的普通回答'},{})) as model, \
             patch.object(self.rag.retriever,'retrieve',side_effect=AssertionError('不应检索')):
            result=self.rag.ask('任意普通问题')
        model.assert_called_once()
        self.assertEqual(result['answer'],'本地模型的普通回答')
        self.assertTrue(result['stats']['retrieval_skipped'])
        self.assertEqual(result['evidence'],[])
        self.assertEqual(result['notices'],[])

    def test_search_uses_original_question_and_preserves_model_reply(self):
        self.add_document('模拟阀门资料，需核对原件。')
        with patch.object(self.rag.retriever,'retrieve',wraps=self.rag.retriever.retrieve) as retrieve:
            result=self.rag.ask('模拟阀门')
        self.assertEqual(retrieve.call_args.args[0].question,'模拟阀门')
        self.assertTrue(result['evidence'])
        self.assertEqual(self.client.generate_calls[-1][0],'模拟阀门')

    def test_empty_tool_result_does_not_prevent_the_model_from_answering_other_content(self):
        with patch.object(self.client,'finish_assistant',return_value=('普通部分可以回答，指定文献尚未找到。',{})):
            result=self.rag.ask('普通问题与CN999999999A的资料问题')
        self.assertIn('普通部分可以回答',result['answer'])
        self.assertEqual(result['evidence'],[])

    def test_manual_retrieval_mode_never_calls_chat(self):
        with patch.object(self.client,'begin_assistant',side_effect=AssertionError('仅检索不应调用模型')):
            result=self.rag.ask('资料查询',generate=False)
        self.assertFalse(result['stats']['retrieval_skipped'])

    def test_only_knowledge_tool_is_exposed_and_unknown_tools_are_not_executed(self):
        chat=OpenAIChatClient(self.config)
        message={'role':'assistant','tool_calls':[{'id':'x','type':'function','function':{'name':'run_command','arguments':'{}'}}]}
        with patch('rag_system.models.client.post_json',return_value={'choices':[{'message':message}]}) as post:
            with self.assertRaises(RuntimeError):chat.begin_assistant('测试',{}, {})
        self.assertEqual([t['function']['name'] for t in post.call_args.args[1]['tools']],['search_knowledge'])

    def test_tool_arguments_cannot_introduce_actions_or_access_permissions(self):
        chat=OpenAIChatClient(self.config)
        message={'role':'assistant','tool_calls':[{'id':'x','type':'function','function':{'name':'search_knowledge','arguments':'{"delete":true}'}}]}
        with patch('rag_system.models.client.post_json',return_value={'choices':[{'message':message}]}):
            with self.assertRaises(RuntimeError):chat.begin_assistant('测试',{}, {})

    def test_direct_reply_cannot_invent_references(self):
        with patch.object(self.client,'begin_assistant',return_value=({'role':'assistant','content':'虚构出处[E9]'},{})):
            with self.assertRaises(RuntimeError):self.rag.ask('普通问题')
