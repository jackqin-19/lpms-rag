"""Classification labels are catalog metadata, independent of publication and indexing."""
import unicodedata
import uuid

from django.db import transaction
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework.exceptions import NotFound

from backend.knowledge.models import DocumentCategory, Event, Revision, Source
from rag_system.contracts import CategoryName, CategoryAssignment, category_keys, category_metadata

DOMAINS = [
    {'key':'loose_parts','label':'松脱部件','subtitle':'一回路松脱部件状态监测与故障诊断','keywords':['Loose parts monitoring','Impact localization','Acoustic emission']},
    {'key':'rotating','label':'主泵与旋转机械','subtitle':'主泵及其他旋转机械状态监测与故障诊断','keywords':['Reactor coolant pump','Rotating machinery','Condition monitoring']},
    {'key':'valves','label':'关键阀门','subtitle':'一回路关键阀门状态监测与故障诊断','keywords':['Valve diagnostics','Acoustic monitoring','Actuator condition']},
    {'key':'other_primary','label':'其他关键设备','subtitle':'一回路其他关键设备状态监测与故障诊断','keywords':['Primary circuit','Equipment diagnostics','Structural health monitoring']},
]


def normalized(label):
    return " ".join(unicodedata.normalize("NFKC", label).split()).casefold()


def catalog():
    return DOMAINS + list(DocumentCategory.objects.order_by("label").values("key", "label"))


def validate_categories(keys):
    custom = set(keys) - {d["key"] for d in DOMAINS}
    if custom and DocumentCategory.objects.filter(pk__in=custom).count() != len(custom):
        raise ValueError("所选分类不存在，请刷新分类列表")


@api_view(["GET", "POST"])
def categories(request):
    if request.method == "GET":
        return Response(catalog())
    label = CategoryName.model_validate(request.data).label
    name = normalized(label)
    if not name or name in {normalized(d["label"]) for d in DOMAINS} | {"待分类", "待归类", "全部方向", "全部分类", "全部设备方向"}:
        raise ValueError("分类名称已存在或已保留")
    row, created = DocumentCategory.objects.get_or_create(normalized_label=name,
        defaults={"key": "cat_" + uuid.uuid4().hex, "label": label})
    if not created:
        raise ValueError("已有同名分类")
    return Response({"key": row.key, "label": row.label}, status=201)


@api_view(["POST"])
@transaction.atomic
def assign_categories(request, document_id):
    assignment = CategoryAssignment.model_validate(request.data)
    source_id = Revision.objects.filter(pk=document_id).values_list("source_id", flat=True).first()
    if not source_id:
        raise NotFound("资料版本不存在")
    Source.objects.select_for_update().get(pk=source_id)
    row = Revision.objects.select_for_update().get(pk=document_id)
    before = category_keys(row.metadata)
    after = category_metadata(assignment.domains)
    validate_categories(after["domains"])
    if before != after["domains"]:
        if before != assignment.previous:
            return Response({"detail":"分类已更新，请关闭窗口并重新打开后再修改"}, status=409)
        row.metadata = {**row.metadata, **after}
        row.save(update_fields=["metadata"])
        Event.objects.create(revision=row, action="categories_changed", detail={"before":before, "after":after["domains"]})
    return Response({"id":row.id, **after})
