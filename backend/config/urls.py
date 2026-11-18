from django.urls import path
from backend.knowledge import views

urlpatterns=[
 path('api/bootstrap',views.bootstrap),path('api/status',views.status),path('api/documents',views.documents),
 path('api/worker-health',views.worker_health),
 path('api/document/<str:document_id>',views.document),
 path('api/document/<str:document_id>/units',views.units),path('api/document/<str:document_id>/history',views.history),
 path('api/document/<str:document_id>/export',views.export),path('api/original/<str:document_id>',views.original),
 path('api/ask',views.ask),path('api/retrieve',views.retrieve),path('api/ingest',views.ingest),
 path('api/publish',views.publish),path('api/withdraw',views.withdraw),path('api/reindex',views.reindex),
 path('api/tasks',views.tasks),path('api/task/<str:task_id>',views.task),
]
