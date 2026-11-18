"""Single local worker with persistent jobs, leases and bounded retries."""
import hashlib
import time
import threading
from datetime import timedelta
from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import transaction, close_old_connections
from django.utils import timezone
from backend.knowledge.models import ProcessingTask, WorkerState
from backend.knowledge.service import get_rag

class Command(BaseCommand):
    help='处理本地资料导入与向量索引任务'
    def add_arguments(self,parser):parser.add_argument('--once',action='store_true')
    def handle(self,*args,**options):
        while True:
            close_old_connections();now=timezone.now()
            WorkerState.objects.update_or_create(name='local-worker',defaults={'heartbeat':now,'task_id':''})
            with transaction.atomic():
                expired=ProcessingTask.objects.filter(status='running',lease_until__lt=now)
                expired.filter(attempts__lt=2).update(status='queued',error='上次处理租约过期，等待恢复')
                expired.filter(attempts__gte=2).update(status='failed',error='处理已中断两次，请检查原件后重新导入',finished_at=now,lease_until=None)
                job=ProcessingTask.objects.select_for_update(skip_locked=True).filter(status='queued').order_by('created_at').first()
                if job:
                    job.status='running';job.started_at=now;job.attempts+=1;job.error='';job.lease_until=now+timedelta(minutes=2);job.save()
            if not job:
                if options['once']:break
                time.sleep(1);continue
            WorkerState.objects.update_or_create(name='local-worker',defaults={'heartbeat':now,'task_id':job.id})
            stop=threading.Event()
            def heartbeat():
                while not stop.wait(5):
                    try:
                        close_old_connections();now=timezone.now()
                        WorkerState.objects.update_or_create(name='local-worker',defaults={'heartbeat':now,'task_id':job.id})
                        ProcessingTask.objects.filter(pk=job.id,status='running').update(lease_until=now+timedelta(minutes=2))
                    finally:close_old_connections()
            pulse=threading.Thread(target=heartbeat,daemon=True);pulse.start()
            try:
                if job.kind=='ingest':
                    payload=dict(job.payload);digest=payload.pop('sha256');suffix=payload.pop('suffix')
                    raw=(settings.KNOWLEDGE_ORIGINALS/(digest+suffix)).read_bytes()
                    if hashlib.sha256(raw).hexdigest()!=digest:raise ValueError('待处理原件指纹不匹配')
                    result=get_rag().ingest(raw=raw,**payload)
                elif job.kind=='reindex':result=get_rag().reindex()
                else:raise ValueError('未知任务类型')
                job.result=result;job.status='completed'
            except Exception as error:
                job.status='failed';job.error=str(error)[:1000]
            finally:
                stop.set();pulse.join(timeout=3)
            job.finished_at=timezone.now();job.lease_until=None;job.save()
            if options['once']:break
