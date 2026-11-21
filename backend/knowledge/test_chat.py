import asyncio
import threading
import time
from datetime import timedelta
from unittest.mock import patch

from django.test import TransactionTestCase
from django.utils import timezone
from rest_framework.test import APIClient
from backend.knowledge import chat
from backend.knowledge.models import ChatTurn, Conversation


class FakeQA:
    def __init__(self,block=False):self.calls=[];self.block=block;self.started=threading.Event()
    def ask(self,contract,on_delta=None,cancel=None,on_status=None):
        self.calls.append(contract);self.started.set()
        on_status({'phase':'generating'})
        if on_delta:on_delta('模拟')
        if self.block:
            while True:cancel.check();time.sleep(.01)
        if on_delta:on_delta('回答')
        return {'answer':'模拟回答','evidence':[],'stats':{'retrieval_skipped':not contract.use_knowledge},'notices':[],'mode':'模拟模型回答'}


class ChatApiTests(TransactionTestCase):
    def setUp(self):
        self.client=APIClient(enforce_csrf_checks=True)
        self.csrf=self.client.get('/api/bootstrap').data['csrf_token']
        self.headers={'HTTP_X_CSRFTOKEN':self.csrf}
        self.qa=FakeQA()
        self.rag=type('FakeRag',(),{'qa':self.qa})()
        self.patch=patch('backend.knowledge.chat.get_rag',return_value=self.rag);self.patch.start();self.addCleanup(self.patch.stop)
        self.addCleanup(self.stop_runs)
    def stop_runs(self):
        for run in list(chat.RUNS.values()):
            if not run.done.is_set():run.cancel.cancel();run.done.wait(3)
        chat.RUNS.clear()
    def post(self,path,data):return self.client.post('/api/'+path,data,format='json',**self.headers)
    def create(self):
        result=self.post('conversations',{});self.assertEqual(result.status_code,201);return result.data['id']
    def wait_turn(self,turn_id):
        run=chat.RUNS[turn_id];self.assertTrue(run.done.wait(5));return ChatTurn.objects.get(pk=turn_id)
    def test_conversation_persists_and_other_local_browser_cannot_read_it(self):
        cid=self.create()
        self.assertEqual(len(self.client.get('/api/conversations').data),1)
        self.assertEqual(APIClient().get('/api/conversations/'+cid).status_code,404)
        refreshed=APIClient();refreshed.cookies=self.client.cookies
        self.assertEqual(refreshed.get('/api/conversations/'+cid).status_code,200)
    def test_stream_is_async_and_final_result_is_saved(self):
        cid=self.create();response=self.post('conversations/'+cid+'/turns',{'question':'模拟提问','use_knowledge':False})
        self.assertEqual(response.status_code,202);row=self.wait_turn(response.data['id'])
        self.assertEqual(row.status,'completed');self.assertEqual(row.answer,'模拟回答')
        stream=self.client.get('/api/turns/'+row.id+'/events');self.assertTrue(stream.is_async)
        async def collect():return b''.join([part async for part in stream.streaming_content])
        raw=asyncio.run(collect());self.assertIn(b'event: delta',raw);self.assertIn(b'event: result',raw)
        stream.close()
    def test_followup_uses_only_completed_server_history(self):
        cid=self.create();first=self.post('conversations/'+cid+'/turns',{'question':'第一问'}).data['id'];self.wait_turn(first)
        ChatTurn.objects.create(conversation_id=cid,question='未完成问题',answer='不应成为历史',status='cancelled')
        second=self.post('conversations/'+cid+'/turns',{'question':'继续解释'}).data['id'];self.wait_turn(second)
        history=self.qa.calls[-1].history
        self.assertEqual([m.content for m in history],['第一问','模拟回答'])
        self.assertEqual(self.post('conversations/'+cid+'/turns',{'question':'注入历史','history':[]}).status_code,400)
    def test_cancel_stops_background_generation_and_preserves_incomplete_status(self):
        self.qa.block=True;cid=self.create();tid=self.post('conversations/'+cid+'/turns',{'question':'模拟长回答'}).data['id']
        self.assertTrue(self.qa.started.wait(3))
        self.assertEqual(self.post('turns/'+tid+'/cancel',{}).status_code,200)
        row=self.wait_turn(tid);self.assertEqual(row.status,'cancelled');self.assertFalse(row.result)
        self.assertNotIn('模拟长回答',[m['content'] for m in chat.history_for(cid)])
    def test_same_conversation_rejects_overlapping_turn(self):
        self.qa.block=True;cid=self.create();tid=self.post('conversations/'+cid+'/turns',{'question':'进行中'}).data['id']
        self.assertTrue(self.qa.started.wait(3))
        self.assertEqual(self.post('conversations/'+cid+'/turns',{'question':'重复提交'}).status_code,400)
        self.post('turns/'+tid+'/cancel',{});self.wait_turn(tid)
    def test_invalid_context_is_rejected_before_creating_turn(self):
        cid=self.create();result=self.post('conversations/'+cid+'/turns',{'question':'冲突','known_conditions':{'equipment':'A'},'business_context':{'equipment':'B'}})
        self.assertEqual(result.status_code,400);self.assertEqual(ChatTurn.objects.count(),0)
    def test_rename_archive_and_restore_do_not_delete_history(self):
        cid=self.create()
        self.assertEqual(self.client.patch('/api/conversations/'+cid,{'title':'新名称','archived':True},format='json',**self.headers).status_code,200)
        self.assertEqual(self.client.get('/api/conversations').data,[])
        self.assertEqual(self.client.get('/api/conversations?archived=1').data[0]['title'],'新名称')
        self.client.patch('/api/conversations/'+cid,{'archived':False},format='json',**self.headers)
        self.assertEqual(Conversation.objects.count(),1)
    def test_delete_moves_to_trash_and_restore_preserves_turns(self):
        cid=self.create()
        row=ChatTurn.objects.create(conversation_id=cid,question='模拟历史',answer='模拟已保存回答',status='completed')
        self.client.patch('/api/conversations/'+cid,{'archived':True},format='json',**self.headers)
        result=self.client.delete('/api/conversations/'+cid,**self.headers)
        self.assertEqual(result.status_code,200)
        self.assertEqual(self.client.get('/api/conversations').data,[])
        self.assertEqual(self.client.get('/api/conversations?archived=1').data,[])
        self.assertEqual(self.client.get('/api/conversations?deleted=1').data[0]['id'],cid)
        self.assertEqual(self.post('conversations/'+cid+'/turns',{'question':'不能继续'}).status_code,400)
        self.assertEqual(self.client.get('/api/turns/'+row.id).status_code,404)
        self.assertEqual(self.client.patch('/api/conversations/'+cid,{'title':'不允许编辑'},format='json',**self.headers).status_code,400)
        restored=self.client.patch('/api/conversations/'+cid,{'deleted':False},format='json',**self.headers)
        self.assertEqual(restored.status_code,200)
        self.assertFalse(restored.data['archived']);self.assertFalse(restored.data['deleted'])
        self.assertEqual(restored.data['turns'][0]['answer'],'模拟已保存回答')
        self.assertEqual(self.client.get('/api/conversations?deleted=1').data,[])
        self.assertEqual(self.client.get('/api/conversations').data[0]['id'],cid)
        self.assertEqual(ChatTurn.objects.count(),1)
    def test_delete_requires_owner_and_csrf_and_is_idempotent(self):
        cid=self.create()
        other=APIClient(enforce_csrf_checks=True);token=other.get('/api/bootstrap').data['csrf_token']
        self.assertEqual(other.delete('/api/conversations/'+cid,HTTP_X_CSRFTOKEN=token).status_code,404)
        self.assertEqual(self.client.delete('/api/conversations/'+cid).status_code,403)
        for _ in range(2):self.assertEqual(self.client.delete('/api/conversations/'+cid,**self.headers).status_code,200)
        self.assertEqual(Conversation.objects.count(),1)
    def test_cannot_delete_during_generation_but_can_after_stop(self):
        self.qa.block=True;cid=self.create();tid=self.post('conversations/'+cid+'/turns',{'question':'模拟长回答'}).data['id']
        self.assertTrue(self.qa.started.wait(3))
        self.assertEqual(self.client.delete('/api/conversations/'+cid,**self.headers).status_code,400)
        self.assertFalse(Conversation.objects.get(pk=cid).deleted)
        self.post('turns/'+tid+'/cancel',{});self.wait_turn(tid)
        self.assertEqual(self.client.delete('/api/conversations/'+cid,**self.headers).status_code,200)
    def test_stale_run_is_interrupted_instead_of_spinning_forever(self):
        cid=self.create();row=ChatTurn.objects.create(conversation_id=cid,question='模拟中断',status='running')
        ChatTurn.objects.filter(pk=row.id).update(updated_at=timezone.now()-timedelta(minutes=3))
        result=self.client.get('/api/turns/'+row.id)
        self.assertEqual(result.data['status'],'interrupted')
    def test_completed_answer_never_replaced_by_unchecked_partial_during_finalization(self):
        cid=self.create();row=ChatTurn.objects.create(conversation_id=cid,question='模拟定稿',answer='最终原文结果',status='completed')
        run=chat.Run();run.partial='尚未核对的草稿';chat.RUNS[row.id]=run
        result=self.client.get('/api/turns/'+row.id)
        self.assertEqual(result.data['answer'],'最终原文结果')
        run.done.set()
