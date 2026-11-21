import hashlib
import json
import os
import time
from pathlib import Path
from datetime import timedelta
import importlib.metadata
from django.conf import settings
from django.db import connection, transaction
from django.http import FileResponse, HttpResponse
from django.middleware.csrf import get_token
from django.utils import timezone
from django.views.decorators.csrf import ensure_csrf_cookie
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework import serializers
from rest_framework.exceptions import NotFound
from rag_system.contracts import AskRequest, IngestRequest, SourceMetadata, PublishRequest, WithdrawRequest, ReindexRequest
from rag_system.services.knowledge import count_body
from backend.knowledge.models import ProcessingTask, Revision, Source, Unit, WorkerState
from backend.knowledge.service import get_rag
from backend.knowledge.document_presentation import decorate_documents, reading_blocks

DOMAINS = [
    {'key':'loose_parts','label':'松脱部件','subtitle':'一回路松脱部件状态监测与故障诊断','keywords':['Loose parts monitoring','Impact localization','Acoustic emission']},
    {'key':'rotating','label':'主泵与旋转机械','subtitle':'主泵及其他旋转机械状态监测与故障诊断','keywords':['Reactor coolant pump','Rotating machinery','Condition monitoring']},
    {'key':'valves','label':'关键阀门','subtitle':'一回路关键阀门状态监测与故障诊断','keywords':['Valve diagnostics','Acoustic monitoring','Actuator condition']},
    {'key':'other_primary','label':'其他关键设备','subtitle':'一回路其他关键设备状态监测与故障诊断','keywords':['Primary circuit','Equipment diagnostics','Structural health monitoring']},
]

def task_data(row):
    return {**{key:getattr(row,key) for key in ('id','kind','label','status','result','error','attempts','created_at','started_at','finished_at','updated_at')},
            'revision_id':row.payload.get('revision_id') or (row.result.get('id') if row.kind=='ingest' else None)}

def existing_document(document_id):
    try:return get_rag().document(document_id)
    except ValueError as error:raise NotFound(str(error))

@ensure_csrf_cookie
@api_view(['GET'])
def bootstrap(request):
    return Response({'csrf_token':get_token(request),'domains':DOMAINS,'workspace':'一回路设备知识平台','local_only':True})

@api_view(['GET'])
def status(request):
    rag=get_rag();state=rag.status()
    with connection.cursor() as cursor:cursor.execute('SHOW server_version');pg=cursor.fetchone()[0]
    worker=WorkerState.objects.filter(name='local-worker').first()
    alive=bool(worker and worker.heartbeat>timezone.now()-timedelta(seconds=20))
    documents=rag.documents();live=[d for d in documents if d['published']]
    directions=[]
    for direction in DOMAINS:
        docs=[d for d in documents if d['metadata'].get('domain')==direction['key']]
        published=[d for d in docs if d['published']]
        directions.append({**direction,'documents':len({d['source_id'] for d in docs}),
            'drafts':sum(d['status']=='draft' for d in docs),
            'published':len(published),'chunks':sum(d['chunks'] for d in published)})
    return Response({**state,'process_pid':os.getpid(),'app_version':'0.4.0','database':'PostgreSQL',
        'database_version':pg,'vector_search':'exact_cosine_cpu','directions':directions,
        'worker':{'online':alive,'task_id':worker.task_id if alive else ''},
        'tasks':{s:ProcessingTask.objects.filter(status=s).count() for s in ('queued','running','completed','failed')},
        'stack':{'django':importlib.metadata.version('Django'),'drf':importlib.metadata.version('djangorestframework'),
                 'react':'19.2.5','vite':'8.0.10','antd':'6.3.7'},
        'sources_scope':'公开中英文文献、专利说明书、公开设计文件/报告、已获准使用的出版著作'})

@api_view(['GET'])
def worker_health(request):
    row=WorkerState.objects.filter(name='local-worker',heartbeat__gt=timezone.now()-timedelta(seconds=20)).first()
    return Response({'online':bool(row)},status=200 if row else 503)

@api_view(['GET'])
def documents(request):
    rag=get_rag()
    return Response(decorate_documents(rag.documents(),rag.config['embedding'].get('index_version',rag.config['embedding']['model'])))

@api_view(['GET'])
def document(request, document_id):
    rag=get_rag();doc=existing_document(document_id)
    listed=next(row for row in rag.documents() if row['id']==document_id)
    presented=decorate_documents([listed],rag.config['embedding'].get('index_version',rag.config['embedding']['model']))[0]
    return Response({**doc,**presented,'reading_blocks':reading_blocks(doc)})

@api_view(['GET'])
def units(request, document_id):
    existing_document(document_id)
    return Response(get_rag().knowledge.export(document_id)['units'])

@api_view(['GET'])
def history(request, document_id):
    rag=get_rag();doc=existing_document(document_id)
    return Response({'versions':[d for d in rag.documents() if d['source_id']==doc['source_id']],
                     'events':rag.repository.events(document_id)})

@api_view(['GET'])
def original(request, document_id):
    rag=get_rag();doc=existing_document(document_id);path=rag.repository.original_path(doc)
    if not path.is_file():return Response({'detail':'留存原件不存在'},status=404)
    response=FileResponse(path.open('rb'),as_attachment=False,filename=doc['filename'])
    if path.suffix.lower() in ('.html','.htm','.xml'):
        response['Content-Type']='text/plain; charset=utf-8'
        response['Content-Security-Policy']="sandbox; default-src 'none'"
    return response

@api_view(['GET'])
def original_page(request, document_id, page):
    from rag_system.documents.page_preview import render_original_page
    rag=get_rag();doc=existing_document(document_id);original=rag.repository.original_path(doc)
    if not original.is_file():raise NotFound('留存原件不存在')
    try:
        rendered=render_original_page(original,doc['sha256'],page,settings.KNOWLEDGE_PAGE_PREVIEWS,settings.PDF_PREVIEW_RENDERER)
    except RuntimeError as error:return Response({'detail':str(error)},status=503)
    response=FileResponse(rendered.open('rb'),content_type='image/png')
    response['Cache-Control']='private, max-age=3600'
    return response

@api_view(['GET'])
def export(request, document_id):
    existing_document(document_id)
    if request.query_params.get('format')=='md':
        return HttpResponse(get_rag().knowledge.export_markdown(document_id),content_type='text/markdown; charset=utf-8',
                            headers={'Content-Disposition':f'attachment; filename="knowledge-{document_id}.md"'})
    response=Response(get_rag().knowledge.export(document_id))
    response['Content-Disposition']=f'attachment; filename="knowledge-{document_id}.json"'
    return response

@api_view(['POST'])
def ask(request):
    contract=AskRequest.model_validate(request.data)
    return Response(get_rag().qa.ask(contract))

@api_view(['POST'])
def retrieve(request):
    contract=AskRequest.model_validate({**request.data,'generate':False})
    return Response(get_rag().qa.ask(contract))


@api_view(['POST'])
def model_test(request):
    rag=get_rag();start=time.perf_counter()
    try:
        with rag.model_lock:
            answer,_=rag.client.generate_chat('请仅回复：连接成功',{}, {})
        return Response({'connected':True,'model':rag.config['llm']['model'],'reply':answer,
            'elapsed_seconds':round(time.perf_counter()-start,2)})
    except Exception:
        return Response({'connected':False,'detail':'模型连接测试未完成，请核对本机模型服务和配置。'},status=503)

class UploadSerializer(serializers.Serializer):
    file=serializers.FileField()
    title=serializers.CharField(required=False,allow_blank=True,max_length=240,default='')
    version=serializers.CharField(max_length=120)
    equipment=serializers.CharField(required=False,allow_blank=True,default='*',max_length=120)
    condition=serializers.CharField(required=False,allow_blank=True,default='*',max_length=120)
    metadata=serializers.JSONField(required=False,default=dict)
    source_id=serializers.CharField(required=False,allow_null=True,max_length=40)
    new_source=serializers.BooleanField(required=False,default=False)
    def to_internal_value(self,data):
        unknown=set(data)-set(self.fields)
        if unknown:raise serializers.ValidationError({'detail':'未支持的字段：'+','.join(sorted(unknown))})
        return super().to_internal_value(data)
    def validate_file(self,value):
        if value.size>20_000_000:raise serializers.ValidationError('单文件上限20MB')
        if Path(value.name).suffix.lower() not in ('.pdf','.docx','.md','.txt'):
            raise serializers.ValidationError('支持PDF、DOCX、TXT、MD；扫描件需先OCR')
        return value

@api_view(['POST'])
def ingest(request):
    if 'file' not in request.FILES:
        contract=IngestRequest.model_validate(request.data)
        import base64
        try:raw=base64.b64decode(contract.content_base64,validate=True)
        except ValueError:raise ValueError('文件编码无效')
        data=contract.model_dump(exclude={'content_base64'});metadata=data.pop('metadata')
        filename=Path(data.pop('filename').replace('\\','/')).name
        if len(raw)>20_000_000:raise ValueError('单文件上限20MB')
        if Path(filename).suffix.lower() not in ('.pdf','.docx','.md','.txt'):raise ValueError('不支持该文件类型')
    else:
        serializer=UploadSerializer(data=request.data);serializer.is_valid(raise_exception=True)
        data=dict(serializer.validated_data);file=data.pop('file');raw=file.read()
        filename=Path(file.name.replace('\\','/')).name
        metadata=data.pop('metadata')
    metadata=SourceMetadata.model_validate(metadata).model_dump()
    source_id=data.get('source_id')
    if source_id and data.get('new_source'):raise ValueError('新增资料和更新已有资料不能同时选择')
    if source_id and not Source.objects.filter(pk=source_id).exists():raise ValueError('待更新资料不存在，请重新选择')
    if data.get('new_source') and Source.objects.filter(filename__iexact=filename).exists():
        raise ValueError('已存在同名资料，请选择“更新已有资料”或使用不同文件名')
    digest=hashlib.sha256(raw).hexdigest();suffix=Path(filename).suffix.lower()
    path=settings.KNOWLEDGE_ORIGINALS/(digest+suffix);path.parent.mkdir(parents=True,exist_ok=True)
    if not path.exists():
        try:
            with path.open('xb') as out:out.write(raw)
        except FileExistsError:pass
    if hashlib.sha256(path.read_bytes()).hexdigest()!=digest:raise ValueError('原件指纹校验失败')
    task=ProcessingTask.objects.create(kind='ingest',label=filename,
        payload={'sha256':digest,'suffix':suffix,'filename':filename,**data,'metadata':metadata})
    return Response(task_data(task),status=202)

@api_view(['POST'])
def publish(request):
    data=PublishRequest.model_validate(request.data)
    if not data.reviewed:raise ValueError('请先核对原件、出处和适用范围')
    document = existing_document(data.document_id)
    with transaction.atomic():
        Source.objects.select_for_update().get(pk=document['source_id'])
        was_published = Revision.objects.select_for_update().get(pk=data.document_id).status == 'published'
        result = get_rag().publish(data.document_id,acknowledge_warnings=data.acknowledge_warnings,
            count_as_qualified=data.count_as_qualified,review_note=data.review_note)
        if not was_published:
            rag=get_rag()
            task = ProcessingTask.objects.create(kind='reindex',label='准备新启用资料的语义检索',payload={'revision_id':data.document_id,
                'index_version':rag.config['embedding'].get('index_version',rag.config['embedding']['model'])})
            result = {**result,'index_task_id':task.id}
    return Response(result)

@api_view(['POST'])
def withdraw(request):
    data=WithdrawRequest.model_validate(request.data)
    return Response(get_rag().withdraw(data.document_id,data.reason))

@api_view(['POST'])
def reindex(request):
    target=ReindexRequest.model_validate(request.data).document_id
    payload={}
    if target:
        doc=existing_document(target)
        if not doc['published']:raise ValueError('请先启用资料，再准备语义检索')
        rag=get_rag();payload={'revision_id':target,'index_version':rag.config['embedding'].get('index_version',rag.config['embedding']['model'])}
    tasks=ProcessingTask.objects.filter(kind='reindex',status__in=['queued','running'])
    active=(tasks.filter(payload__revision_id=target,payload__index_version=payload['index_version']).first() if target else tasks.first())
    if active:return Response(task_data(active),status=202)
    return Response(task_data(ProcessingTask.objects.create(kind='reindex',label='重新准备资料的语义检索' if target else '更新已发布资料的向量索引',payload=payload)),status=202)

@api_view(['GET'])
def tasks(request):
    return Response([task_data(row) for row in ProcessingTask.objects.order_by('-created_at')[:100]])

@api_view(['GET'])
def task(request, task_id):
    row=ProcessingTask.objects.filter(pk=task_id).first()
    return Response(task_data(row)) if row else Response({'detail':'任务不存在'},status=404)
