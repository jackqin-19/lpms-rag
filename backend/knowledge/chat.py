"""Local persistent conversations; inference runs separately from SSE delivery."""
import asyncio
import json
import threading
import time
from datetime import timedelta

from django.db import close_old_connections, transaction
from django.db.models import Count
from django.http import StreamingHttpResponse
from django.utils import timezone
from pydantic import BaseModel, ConfigDict, Field
from rest_framework.decorators import api_view
from rest_framework.exceptions import NotFound, ValidationError, Throttled
from rest_framework.response import Response

from backend.knowledge.models import Conversation, ChatTurn
from backend.knowledge.service import get_rag
from rag_system.contracts import AskRequest
from rag_system.models.streaming import Cancellation, GenerationCancelled
from rag_system.retrieval.context import build_context


class ConversationEdit(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    title: str | None = Field(default=None, min_length=1, max_length=120)
    archived: bool | None = None


class ConversationChange(ConversationEdit):
    deleted: bool | None = None


class Run:
    def __init__(self):
        self.cancel = Cancellation()
        self.events = []
        self.lock = threading.Lock()
        self.done = threading.Event()
        self.partial = ''
        self.last_save = 0

    def emit(self, kind, data):
        with self.lock:
            self.events.append({'event':kind,'data':data,'id':len(self.events)+1})


RUNS = {}
RUNS_LOCK = threading.Lock()


def owner(request):
    if not request.session.session_key:
        request.session.create()
    return request.session.session_key


def conversation_for(request, conversation_id):
    row = Conversation.objects.filter(pk=conversation_id, owner=owner(request)).first()
    if not row:
        raise NotFound('对话不存在或不属于当前本机会话')
    return row


def turn_for(request, turn_id):
    row = ChatTurn.objects.filter(pk=turn_id, conversation__owner=owner(request), conversation__deleted=False).first()
    if not row:
        raise NotFound('回答记录不存在')
    return row


def reconcile(row):
    if row.status in ('queued','running','cancelling'):
        with RUNS_LOCK:
            active = row.id in RUNS and not RUNS[row.id].done.is_set()
        if not active and row.updated_at < timezone.now()-timedelta(seconds=90):
            row.status = 'interrupted'
            row.error = '生成服务已中断，可重新提问；已保存内容未作为完整回答。'
            row.save(update_fields=['status','error','updated_at'])
    return row


def turn_data(row):
    reconcile(row)
    with RUNS_LOCK:
        run = RUNS.get(row.id)
    partial = run.partial if run and not run.done.is_set() and row.status in ('queued','running','cancelling') else row.answer
    return {'id':row.id,'conversation_id':row.conversation_id,'question':row.question,'answer':partial,
        'status':row.status,'result':row.result,'error':row.error,'created_at':row.created_at,
        'use_knowledge':row.request.get('use_knowledge',True),'generate':row.request.get('generate',True),
        'knowledge_filters':row.request.get('knowledge_filters',{})}


@api_view(['GET','POST'])
def conversations(request):
    who = owner(request)
    if request.method == 'POST':
        edit = ConversationEdit.model_validate(request.data)
        row = Conversation.objects.create(owner=who,title=edit.title or '新对话')
        return Response({'id':row.id,'title':row.title},status=201)
    rows = Conversation.objects.filter(owner=who,deleted=request.query_params.get('deleted')=='1')
    if request.query_params.get('deleted') != '1':
        rows = rows.filter(archived=request.query_params.get('archived')=='1')
    rows = rows.annotate(turn_count=Count('turns')).order_by('-updated_at')[:100]
    return Response([{'id':r.id,'title':r.title,'archived':r.archived,'deleted':r.deleted,'turn_count':r.turn_count,'updated_at':r.updated_at} for r in rows])


@api_view(['GET','PATCH','DELETE'])
def conversation(request, conversation_id):
    row = conversation_for(request,conversation_id)
    if request.method in ('PATCH','DELETE'):
        changes = {'deleted':True} if request.method == 'DELETE' else ConversationChange.model_validate(request.data).model_dump(exclude_none=True)
        for old in row.turns.filter(status__in=['queued','running','cancelling']):reconcile(old)
        with transaction.atomic():
            row = Conversation.objects.select_for_update().get(pk=row.id)
            if changes.get('deleted') is True and row.turns.filter(status__in=['queued','running','cancelling']).exists():
                raise ValidationError('请先停止生成或等待回答完成，再删除对话')
            if row.deleted and changes != {'deleted':False} and request.method != 'DELETE':
                raise ValidationError('对话已在回收站，请先恢复')
            if changes.get('deleted') is False:
                changes['archived'] = False
            for key,value in changes.items():setattr(row,key,value)
            row.save()
        if request.method == 'DELETE':
            return Response({'id':row.id,'deleted':True})
    turns = list(row.turns.order_by('-created_at','-id')[:100])
    return Response({'id':row.id,'title':row.title,'archived':row.archived,'deleted':row.deleted,'turns':[turn_data(t) for t in reversed(turns)],
        'history_limit':100})


def history_for(conversation_id):
    rows = ChatTurn.objects.filter(conversation_id=conversation_id,status='completed').order_by('-created_at','-id')[:4]
    history = []
    for row in reversed(list(rows)):
        history.append({'role':'user','content':row.question})
        # A very long previous answer is omitted rather than cut into a false
        # complete statement. It remains available in the saved conversation.
        if row.answer and len(row.answer) <= 8000:
            history.append({'role':'assistant','content':row.answer})
    return history


def execute(turn_id, contract, history, run):
    close_old_connections()
    try:
        run.cancel.check()
        ChatTurn.objects.filter(pk=turn_id).update(status='running',updated_at=timezone.now())
        # Validate server-owned history with the same bounded input contract.
        contract = AskRequest.model_validate({**contract.model_dump(exclude={'history'}),'history':history})
        def delta(text):
            run.cancel.check()
            run.partial += text
            run.emit('delta',{'text':text})
            if time.monotonic()-run.last_save > 1:
                ChatTurn.objects.filter(pk=turn_id).update(answer=run.partial,updated_at=timezone.now())
                run.last_save = time.monotonic()
        result = get_rag().qa.ask(contract,on_delta=delta if contract.generate else None,cancel=run.cancel,
            on_status=lambda data:run.emit('phase',data))
        run.cancel.check()
        ChatTurn.objects.filter(pk=turn_id).update(status='completed',answer=result['answer'],result=result,updated_at=timezone.now())
        run.emit('result',result)
    except GenerationCancelled:
        ChatTurn.objects.filter(pk=turn_id).update(status='cancelled',answer=run.partial,
            error='已停止；未完成内容未经过最终引用检查。',updated_at=timezone.now())
        run.emit('cancelled',{'answer':run.partial})
    except Exception:
        # Never copy provider errors, prompts or original text into logs.
        error='本轮回答未完成，请检查模型连接后重试。'
        ChatTurn.objects.filter(pk=turn_id).update(status='failed',answer=run.partial,error=error,updated_at=timezone.now())
        run.emit('error',{'message':error})
    finally:
        row=ChatTurn.objects.filter(pk=turn_id).first()
        if row:Conversation.objects.filter(pk=row.conversation_id).update(updated_at=timezone.now())
        run.done.set()
        close_old_connections()


@api_view(['POST'])
def turns(request, conversation_id):
    row=conversation_for(request,conversation_id)
    if row.archived or row.deleted:
        raise ValidationError('对话已归档或移入回收站，请先恢复或新建对话')
    if 'history' in request.data:
        raise ValidationError('会话历史由服务读取，请只提交当前问题')
    contract=AskRequest.model_validate(request.data)
    build_context(contract)  # Reject inconsistent facts before creating a turn.
    for old in row.turns.filter(status__in=['queued','running','cancelling']):reconcile(old)
    with RUNS_LOCK:
        for key in list(RUNS):
            if RUNS[key].done.is_set():del RUNS[key]
        if sum(not r.done.is_set() for r in RUNS.values()) >= 4:
            raise Throttled(detail='本地模型正在处理其他请求，请稍后再试')
        with transaction.atomic():
            locked=Conversation.objects.select_for_update().get(pk=row.id)
            if locked.deleted or locked.archived:
                raise ValidationError('对话已归档或移入回收站，请先恢复或新建对话')
            if locked.turns.filter(status__in=['queued','running','cancelling']).exists():
                raise ValidationError('当前对话仍有回答进行中，请先等待或停止生成')
            history=history_for(row.id)
            turn=ChatTurn.objects.create(conversation=row,question=contract.question,request=contract.model_dump(exclude={'history'}))
            if row.title == '新对话':row.title=contract.question[:60]
            row.save()
        run=Run()
        RUNS[turn.id]=run
        threading.Thread(target=execute,args=(turn.id,contract,history,run),daemon=True).start()
    return Response({'id':turn.id,'conversation_id':row.id,'status':'queued'},status=202)


@api_view(['GET'])
def turn(request, turn_id):
    return Response(turn_data(turn_for(request,turn_id)))


@api_view(['POST'])
def cancel_turn(request, turn_id):
    row=turn_for(request,turn_id)
    with RUNS_LOCK:
        run=RUNS.get(row.id)
    if run and not run.done.is_set():
        run.cancel.cancel()
        ChatTurn.objects.filter(pk=row.id,status__in=['queued','running']).update(status='cancelling',updated_at=timezone.now())
    elif row.status in ('queued','running','cancelling'):
        row.status='interrupted';row.error='生成服务已中断，可重新提问。';row.save()
    return Response({'id':row.id,'status':'cancelling' if run and not run.done.is_set() else row.status})


def event_line(kind,data,event_id=None):
    return (('id: '+str(event_id)+'\n' if event_id else '')+'event: '+kind+'\ndata: '+json.dumps(data,ensure_ascii=False,default=str)+'\n\n').encode()


@api_view(['GET'])
def turn_events(request, turn_id):
    row=turn_for(request,turn_id)
    try:after=max(0,int(request.query_params.get('after','0')))
    except ValueError:raise ValidationError('事件位置无效')
    with RUNS_LOCK:
        run=RUNS.get(row.id)
    snapshot=turn_data(row)
    async def events():
        cursor=after
        if run:
            heartbeat=time.monotonic()
            while True:
                with run.lock:pending=list(run.events[cursor:])
                for item in pending:
                    cursor=item['id']
                    yield event_line(item['event'],item['data'],cursor)
                if run.done.is_set() and cursor >= len(run.events):break
                if time.monotonic()-heartbeat > 5:
                    yield b': keepalive\n\n';heartbeat=time.monotonic()
                await asyncio.sleep(0.05)
        elif snapshot['status']=='completed':
            yield event_line('result',snapshot['result'])
        elif snapshot['status'] in ('cancelled','interrupted','failed'):
            yield event_line('cancelled' if snapshot['status']=='cancelled' else 'error',{'answer':snapshot['answer'],'message':snapshot['error']})
        else:
            yield event_line('error',{'message':'生成连接已中断，请稍后重新打开此对话。'})
    response=StreamingHttpResponse(events(),content_type='text/event-stream')
    response['Cache-Control']='no-cache, no-transform'
    response['X-Accel-Buffering']='no'
    return response
