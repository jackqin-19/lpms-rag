from django.urls import path
from backend.knowledge import views
from backend.knowledge import chat, categories

urlpatterns=[
 path('api/categories',categories.categories),
 path('api/document/<str:document_id>/categories',categories.assign_categories),
 path('api/bootstrap',views.bootstrap),path('api/status',views.status),path('api/documents',views.documents),
 path('api/worker-health',views.worker_health),
 path('api/document/<str:document_id>',views.document),
 path('api/document/<str:document_id>/metadata',views.edit_document_metadata),
 path('api/document/<str:document_id>/compare',views.compare_document),
 path('api/document/<str:document_id>/page/<int:page>',views.original_page),
 path('api/document/<str:document_id>/units',views.units),path('api/document/<str:document_id>/history',views.history),
 path('api/document/<str:document_id>/export',views.export),path('api/original/<str:document_id>',views.original),
 path('api/ask',views.ask),path('api/retrieve',views.retrieve),path('api/ingest',views.ingest),
 path('api/publish',views.publish),path('api/withdraw',views.withdraw),path('api/reindex',views.reindex),
 path('api/tasks',views.tasks),path('api/task/<str:task_id>',views.task),
 path('api/task/<str:task_id>/retry',views.retry_task),
 path('api/conversations',chat.conversations),path('api/conversations/<str:conversation_id>',chat.conversation),
 path('api/conversations/<str:conversation_id>/turns',chat.turns),
 path('api/turns/<str:turn_id>',chat.turn),path('api/turns/<str:turn_id>/cancel',chat.cancel_turn),
 path('api/turns/<str:turn_id>/events',chat.turn_events),path('api/model-test',views.model_test),
]
