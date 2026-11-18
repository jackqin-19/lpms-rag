"""Explicit one-time SQLite to PostgreSQL migration; original files stay put."""
import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from django.conf import settings
from django.core.management.base import BaseCommand
from django.core.management.color import no_style
from django.db import connection, transaction
from backend.knowledge.models import Source, Revision, Unit, Event

class Command(BaseCommand):
    def add_arguments(self,parser):parser.add_argument('--source',default=str(settings.BASE_DIR/'data/knowledge.db'))
    @transaction.atomic
    def handle(self,*args,**options):
        source=Path(options['source']).resolve()
        if not source.is_file():raise ValueError('迁移源不存在；不会创建空白旧库')
        if Event.objects.filter(action='legacy_import_completed').exists():
            self.stdout.write('已执行过显式迁移，本次不重复导入。');return
        if Revision.objects.exists():raise ValueError('目标库已有资料且没有迁移完成记录；请先检查，不能覆盖现有版本')
        with sqlite3.connect(source.as_uri()+'?mode=ro',uri=True) as old:
            old.row_factory=sqlite3.Row
            sources=[dict(row) for row in old.execute('SELECT * FROM rag_sources')]
            revisions=[dict(row) for row in old.execute('SELECT rowid source_order,* FROM rag_revisions ORDER BY rowid')]
            units=[dict(row) for row in old.execute('SELECT * FROM rag_units ORDER BY revision_id,sequence')]
            events=[dict(row) for row in old.execute('SELECT * FROM rag_events ORDER BY id')]
        by_source={s['id']:s['filename'] for s in sources}
        for row in revisions:
            original=settings.KNOWLEDGE_ORIGINALS/(row['sha256']+row['original_suffix'])
            if not original.is_file() or hashlib.sha256(original.read_bytes()).hexdigest()!=row['sha256']:
                raise ValueError('原件缺失或指纹不匹配，迁移已取消')
        Source.objects.bulk_create([Source(**row) for row in sources])
        revision_rows=[]
        for row in revisions:
            metadata=json.loads(row['metadata'])
            known=by_source[row['source_id']] in ('CN107544337B.pdf','CN113447977A.pdf')
            metadata.setdefault('domain','loose_parts' if known else 'unassigned')
            metadata.setdefault('language','zh' if known else 'unknown')
            metadata.setdefault('material_type','patent' if known else 'reference')
            metadata.setdefault('access_status','publicly_available' if known else 'unconfirmed')
            revision_rows.append(Revision(**{k:row[k] for k in ('id','source_id','title','version','equipment','condition','sha256','original_suffix','body','parser','status')},
                metadata=metadata,warnings=json.loads(row['warnings']),qualified=bool(row['qualified']),sequence=row['source_order']))
        Revision.objects.bulk_create(revision_rows)
        for row in revisions:
            Revision.objects.filter(pk=row['id']).update(created_at=datetime.fromisoformat(row['created_at']).replace(tzinfo=timezone.utc))
        Unit.objects.bulk_create([Unit(**{k:row[k] for k in ('id','revision_id','heading','location','content','embed_model','sequence')},
            metadata=json.loads(row['metadata']),vector=json.loads(row['vector']) if row['vector'] else None) for row in units],batch_size=200)
        Event.objects.bulk_create([Event(id=row['id'],revision_id=row['revision_id'],action=row['action'],detail=json.loads(row['detail'])) for row in events],batch_size=300)
        restored=[]
        for row in events:
            event=Event(id=row['id']);event.created_at=datetime.fromisoformat(row['created_at']).replace(tzinfo=timezone.utc);restored.append(event)
        Event.objects.bulk_update(restored,['created_at'],batch_size=300)
        for sql in connection.ops.sequence_reset_sql(no_style(),[Event]):
            with connection.cursor() as cursor:cursor.execute(sql)
        # Fingerprint/body checks happen before the transaction is committed.
        for row in units:
            copied=Unit.objects.get(pk=row['id'])
            if copied.content!=row['content'] or copied.metadata!=json.loads(row['metadata']):raise ValueError('迁移后知识单元不一致')
        Event.objects.create(action='legacy_import_completed',detail={'sources':len(sources),'revisions':len(revisions),
            'units':len(units),'vectors':sum(bool(row['vector']) for row in units),'source_database_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),
            'note':'原文、原件指纹、版本状态和向量保留；两份已核实专利补登记领域/语言/资料类型。'})
        self.stdout.write(self.style.SUCCESS(f'已迁移 {len(sources)} 份资料、{len(revisions)} 个版本、{len(units)} 个单元（包含历史版本）'))
