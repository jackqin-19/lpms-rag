"""Django ORM adapter with atomic version publication in PostgreSQL."""
import hashlib
import json
from pathlib import Path
import uuid
from django.conf import settings
from django.db import transaction
from django.db.models import Count, Max, Q
from backend.knowledge.models import Source, Revision, Unit, Event

def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True)

class PostgreSQLRepository:
    database = 'postgresql'

    def original_path(self, document):
        return settings.KNOWLEDGE_ORIGINALS / (document['sha256'] + document['original_suffix'])

    def _document(self, row):
        result = {field: getattr(row, field) for field in ('id','title','version','equipment','condition','sha256',
            'original_suffix','original_filename','processing','body','metadata','parser','warnings','status','qualified','source_id')}
        result.update(filename=row.original_filename or row.source.filename, source_filename=row.source.filename, created_at=row.created_at.isoformat(),
            updated_at=row.created_at.isoformat(), published=row.status=='published')
        return result

    @transaction.atomic
    def create_revision(self, filename, raw, title, version, equipment, condition, metadata, body, parser, warnings, units, source_id=None, new_source=False, processing=None):
        if source_id and new_source:raise ValueError('新增资料和更新已有资料不能同时选择')
        source = Source.objects.filter(pk=source_id).first() if source_id else Source.objects.filter(filename__iexact=filename).first()
        if source_id and source is None:raise ValueError('待更新资料不存在，请重新选择')
        if new_source and source is not None:raise ValueError('已存在同名资料，请选择“更新已有资料”或使用不同文件名')
        digest = hashlib.sha256(raw).hexdigest()
        original = settings.KNOWLEDGE_ORIGINALS / (digest + Path(filename).suffix.lower())
        original.parent.mkdir(parents=True, exist_ok=True)
        if not original.exists():
            try:
                with original.open('xb') as out: out.write(raw)
            except FileExistsError:
                pass
        if hashlib.sha256(original.read_bytes()).hexdigest() != digest:
            raise ValueError('留存原件指纹不匹配，停止入库')
        if source is None:
            source, created = Source.objects.get_or_create(id=hashlib.sha256(filename.casefold().encode()).hexdigest()[:20], defaults={'filename':filename})
            if new_source and not created:raise ValueError('已存在同名资料，请选择更新已有资料')
        Source.objects.select_for_update().get(pk=source.pk)
        old = source.revisions.order_by('-sequence').first()
        identity = dict(title=title,version=version,equipment=equipment,condition=condition,metadata=metadata,body=body,parser=parser,warnings=warnings,sha256=digest)
        comparable = [{k: unit[k] for k in ('heading','location','content','metadata')} for unit in units]
        if old and old.status != 'withdrawn' and (old.original_filename or source.filename)==filename and old.processing==(processing or {}) and all(getattr(old,k)==v for k,v in identity.items()):
            previous = list(old.units.order_by('sequence').values('heading','location','content','metadata'))
            if previous == comparable:
                return dict(id=old.id,source_id=source.id,unchanged=True,chunks=len(previous),status=old.status,warnings=old.warnings)
        sequence = (Revision.objects.aggregate(value=Max('sequence'))['value'] or 0)+1
        row = Revision.objects.create(id=uuid.uuid4().hex,source=source,original_suffix=Path(filename).suffix.lower(),original_filename=filename,processing=processing or {},sequence=sequence,**identity)
        Unit.objects.bulk_create([Unit(id=f'{row.id}-{index}', revision=row, sequence=index, **unit) for index,unit in enumerate(comparable)])
        Event.objects.create(revision=row,action='ingested',detail={'filename':filename,'version':version,'parser':parser,'warnings':warnings,'units':len(units)})
        return dict(id=row.id,source_id=source.id,unchanged=False,chunks=len(units),status='draft',warnings=warnings)

    def documents(self, embed_model):
        rows = Revision.objects.select_related('source').annotate(chunks=Count('units'),
            withheld_chunks=Count('units',filter=Q(units__metadata__retrieval_status='withheld')),
            embedded=Count('units',filter=Q(units__vector__isnull=False,units__embed_model=embed_model)),
            retrievable_embedded=Count('units',filter=Q(units__vector__isnull=False,units__embed_model=embed_model)&(Q(units__metadata__retrieval_status__isnull=True)|~Q(units__metadata__retrieval_status='withheld')))).order_by('-sequence')
        result=[]
        for row in rows:
            item=self._document(row);item.pop('body');item.update(chunks=row.chunks,embedded=row.embedded,withheld_chunks=row.withheld_chunks,retrievable_embedded=row.retrievable_embedded);result.append(item)
        return result

    def document(self, revision_id):
        row=Revision.objects.select_related('source').filter(pk=revision_id).first()
        if row is None:raise ValueError('资料版本不存在')
        return self._document(row)

    @transaction.atomic
    def publish(self, revision_id, acknowledge_warnings=False, count_as_qualified=False, review_note=''):
        row=Revision.objects.select_related('source').filter(pk=revision_id).first()
        if row is None:raise ValueError('资料版本不存在')
        Source.objects.select_for_update().get(pk=row.source_id)
        row=Revision.objects.select_for_update().get(pk=revision_id)
        if row.warnings and not acknowledge_warnings:raise ValueError('有解析提示，请对照原件核对并确认')
        if count_as_qualified and (not review_note.strip() or row.metadata.get('source_kind') in ('example','public_notice')):
            raise ValueError('计入合格正文需记录相关性和核对依据，示例和简报不计入')
        Revision.objects.filter(source_id=row.source_id,status='published').exclude(pk=row.pk).update(status='superseded')
        row.status='published';row.qualified=count_as_qualified;row.save(update_fields=['status','qualified'])
        Event.objects.create(revision=row,action='published',detail={'review_note':review_note,'warnings_acknowledged':acknowledge_warnings,'count_as_qualified':count_as_qualified,'meaning':'本机核对记录，不等于专家或采购方验收'})
        return {'published':True,'id':row.id}

    @transaction.atomic
    def withdraw(self, revision_id, reason):
        row=Revision.objects.filter(pk=revision_id).first()
        if row is None:raise ValueError('资料版本不存在')
        Source.objects.select_for_update().get(pk=row.source_id)
        Revision.objects.filter(pk=row.pk).update(status='withdrawn',qualified=False)
        Event.objects.create(revision=row,action='withdrawn',detail={'reason':reason})
        return {'withdrawn':True,'id':row.id}

    def events(self, revision_id):
        self.document(revision_id)
        return [{'id':row.id,'action':row.action,'detail':row.detail,'created_at':row.created_at.isoformat()}
                for row in Event.objects.filter(revision_id=revision_id).order_by('id')]

    def _unit(self,row):
        return {'id':row.id,'revision_id':row.revision_id,'heading':row.heading,'location':row.location,'content':row.content,
            'metadata':encode(row.metadata),'vector':encode(row.vector) if row.vector is not None else None,
            'embed_model':row.embed_model,'sequence':row.sequence}

    def units_for_revision(self, revision_id):
        return [self._unit(row) for row in Unit.objects.filter(revision_id=revision_id).order_by('sequence')]

    def published_units(self):
        output=[]
        for row in Unit.objects.select_related('revision__source').filter(revision__status='published').order_by('revision__source_id','sequence'):
            item=self._unit(row);rev=row.revision
            item.update(doc_id=rev.id,source_id=rev.source_id,title=rev.title,version=rev.version,equipment=rev.equipment,
                condition=rev.condition,sha256=rev.sha256,qualified=rev.qualified,source_metadata=encode(rev.metadata),filename=rev.original_filename or rev.source.filename)
            output.append(item)
        return output

    def pending_vectors(self,model):
        rows=Unit.objects.filter(revision__status='published').filter(Q(vector__isnull=True)|Q(embed_model__isnull=True)|~Q(embed_model=model)).order_by('revision__source_id','sequence')
        return [self._unit(row) for row in rows]

    @transaction.atomic
    def save_vectors(self,batch,vectors,model):
        for row,vector in zip(batch,vectors):Unit.objects.filter(pk=row['id']).update(vector=vector,embed_model=model)

    def audit_answer(self,question,evidence,mode,warnings,context):
        Event.objects.create(action='question_answered',detail={'question_sha256':hashlib.sha256(question.encode()).hexdigest(),
            'evidence':[{'unit_id':e['id'],'revision_id':e['doc_id'],'sha256':e['sha256']} for e in evidence],
            'mode':mode,'warning_count':len(warnings),'context_fields':sorted(context)})
