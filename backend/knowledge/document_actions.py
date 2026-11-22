"""Explicit document maintenance. Originals, prior versions and publication stay intact."""
import copy
import hashlib

from django.conf import settings
from django.db import transaction
from rest_framework.exceptions import NotFound, ValidationError

from backend.knowledge.models import Source, Revision, Unit, Event, ProcessingTask


@transaction.atomic
def edit_metadata(rag, revision_id, edit):
    current=Revision.objects.select_related('source').filter(pk=revision_id).first()
    if not current:raise NotFound('资料版本不存在')
    Source.objects.select_for_update().get(pk=current.source_id)
    current.refresh_from_db()
    if current.source.revisions.order_by('-sequence').first().id!=current.id:
        raise ValidationError('已有较新版本，请打开最新处理版本后修改登记信息')
    changes=edit.model_dump(exclude_none=True);note=changes.pop('note','')
    if 'domain' in changes:
        from backend.knowledge.categories import validate_categories
        from rag_system.contracts import category_metadata
        tags = category_metadata([] if changes['domain']=='unassigned' else [changes['domain']])
        validate_categories(tags['domains'])
        if 'domains' in current.metadata or current.metadata.get('domain') != changes['domain']:
            changes.update(tags)
    direct={'title','version','equipment','condition'}
    metadata=copy.deepcopy(current.metadata)
    values={key:getattr(current,key) for key in direct}
    changed={}
    for key,value in changes.items():
        if key in ('equipment','condition'):value=value or '*'
        before=values[key] if key in direct else metadata.get(key,'')
        if before!=value:changed[key]={'before':before,'after':value}
        if key in direct:values[key]=value
        else:metadata[key]=value
    if not changed:return {'id':current.id,'unchanged':True,'status':current.status}
    units=list(current.units.order_by('sequence'))
    prepared=[{'heading':values['title'] if unit.heading==current.title else unit.heading,
               'content':unit.content,'location':unit.location,'metadata':copy.deepcopy(unit.metadata)} for unit in units]
    document=rag.repository.document(current.id)
    result=rag.repository.create_revision(document['filename'],rag.repository.original_path(document).read_bytes(),
        values['title'],values['version'],values['equipment'],values['condition'],metadata,current.body,current.parser,current.warnings,prepared,
        source_id=current.source_id,processing=current.processing)
    new=list(Unit.objects.filter(revision_id=result['id']).order_by('sequence'));reused=0
    for before,after in zip(units,new):
        if (before.heading,before.content)==(after.heading,after.content):
            after.vector=before.vector;after.embed_model=before.embed_model;reused+=int(before.vector is not None)
    Unit.objects.bulk_update(new,['vector','embed_model'])
    Event.objects.create(revision_id=result['id'],action='metadata_edited',detail={
        'previous_revision_id':current.id,'changes':changed,'note':note,'vectors_reused':reused,'publication_unchanged':True})
    return {**result,'vectors_reused':reused,'previous_revision_id':current.id}


@transaction.atomic
def retry_ingest(task_id):
    task=ProcessingTask.objects.select_for_update().filter(pk=task_id).first()
    if not task:raise NotFound('处理任务不存在')
    if task.kind!='ingest' or task.status!='failed':raise ValidationError('只有失败的文件整理任务可以在这里重试')
    previous=task.retries.order_by('-created_at').first()
    if previous and previous.status in ('queued','running','completed'):return previous
    payload=copy.deepcopy(task.payload)
    digest=payload.get('sha256','');suffix=payload.get('suffix','')
    if len(digest)!=64 or any(char not in '0123456789abcdef' for char in digest) or suffix not in ('.pdf','.docx','.md','.txt'):
        raise ValidationError('原任务信息不完整，请重新上传原件')
    original=settings.KNOWLEDGE_ORIGINALS/(digest+suffix)
    if not original.is_file() or hashlib.sha256(original.read_bytes()).hexdigest()!=digest:
        raise ValidationError('原件缺失或校验不符，请重新上传正确原件')
    return ProcessingTask.objects.create(kind='ingest',label=task.label,payload=payload,retry_of=task)
