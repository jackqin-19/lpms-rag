import uuid
from django.db import models
from django.db.models import Q

def new_id():
    return uuid.uuid4().hex

class DocumentCategory(models.Model):
    key = models.CharField(max_length=40, primary_key=True)
    label = models.CharField(max_length=60)
    normalized_label = models.CharField(max_length=180, unique=True)


class Source(models.Model):
    id = models.CharField(primary_key=True, max_length=40)
    filename = models.CharField(max_length=240, unique=True)

class Revision(models.Model):
    id = models.CharField(primary_key=True, max_length=40, default=new_id)
    source = models.ForeignKey(Source, on_delete=models.PROTECT, related_name='revisions')
    title = models.CharField(max_length=240)
    version = models.CharField(max_length=120)
    equipment = models.CharField(max_length=120, default='*')
    condition = models.CharField(max_length=120, default='*')
    sha256 = models.CharField(max_length=64)
    original_suffix = models.CharField(max_length=12)
    original_filename = models.CharField(max_length=240, blank=True, default='')
    processing = models.JSONField(default=dict)
    body = models.TextField()
    metadata = models.JSONField(default=dict)
    parser = models.CharField(max_length=80)
    warnings = models.JSONField(default=list)
    status = models.CharField(max_length=20, default='draft', db_index=True)
    qualified = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    sequence = models.BigIntegerField(default=0)
    class Meta:
        constraints = [models.UniqueConstraint(fields=['source'], condition=Q(status='published'), name='knowledge_one_published_revision')]

class Unit(models.Model):
    id = models.CharField(primary_key=True, max_length=100)
    revision = models.ForeignKey(Revision, on_delete=models.PROTECT, related_name='units')
    heading = models.TextField()
    location = models.TextField()
    content = models.TextField()
    metadata = models.JSONField(default=dict)
    vector = models.JSONField(null=True)
    embed_model = models.CharField(max_length=160, null=True)
    sequence = models.PositiveIntegerField()
    class Meta:
        ordering = ['sequence']
        indexes = [models.Index(fields=['revision', 'sequence'])]

class Event(models.Model):
    revision = models.ForeignKey(Revision, null=True, on_delete=models.PROTECT)
    action = models.CharField(max_length=80)
    detail = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)

class ProcessingTask(models.Model):
    id = models.CharField(primary_key=True, max_length=40, default=new_id)
    kind = models.CharField(max_length=20)
    label = models.CharField(max_length=240)
    payload = models.JSONField(default=dict)
    status = models.CharField(max_length=20, default='queued', db_index=True)
    result = models.JSONField(default=dict)
    error = models.TextField(blank=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    retry_of = models.ForeignKey('self', null=True, blank=True, on_delete=models.SET_NULL, related_name='retries')
    created_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(null=True)
    finished_at = models.DateTimeField(null=True)
    lease_until = models.DateTimeField(null=True)
    updated_at = models.DateTimeField(auto_now=True)

class WorkerState(models.Model):
    name = models.CharField(primary_key=True, max_length=40)
    heartbeat = models.DateTimeField()
    task_id = models.CharField(max_length=40, blank=True)


class Conversation(models.Model):
    id = models.CharField(primary_key=True, max_length=40, default=new_id)
    owner = models.CharField(max_length=40, db_index=True)
    title = models.CharField(max_length=120, default='新对话')
    archived = models.BooleanField(default=False)
    deleted = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)


class ChatTurn(models.Model):
    id = models.CharField(primary_key=True, max_length=40, default=new_id)
    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name='turns')
    question = models.TextField()
    request = models.JSONField(default=dict)
    status = models.CharField(max_length=20, default='queued')
    answer = models.TextField(blank=True)
    result = models.JSONField(default=dict)
    error = models.CharField(max_length=240, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    class Meta:
        ordering = ['created_at', 'id']
        constraints = [models.UniqueConstraint(fields=['conversation'], condition=Q(status__in=['queued','running','cancelling']), name='knowledge_one_active_chat_turn')]
