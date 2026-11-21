"""Explicit resource-review synchronization. No startup hook or automatic approval."""
import copy
import hashlib
import json
from pathlib import Path

from rag_system.services.resource_export import verify_package

WITHHELD_REASONS = {'legal_or_generic_software_boilerplate', 'source_internal_difference_pending_review',
                    'source_content_issue_pending_review', 'incomplete_source_fragment'}


def build_sync_plan(package, snapshot):
    package=Path(package).resolve()
    verify_package(package)
    manifest_sha=hashlib.sha256((package/'manifest.json').read_bytes()).hexdigest()
    sources=json.loads((package/'metadata/sources.json').read_text(encoding='utf-8'))
    resources=[json.loads(line) for line in (package/'metadata/units.jsonl').read_text(encoding='utf-8').splitlines()]
    attachments={row['attachment_id']:row for row in json.loads((package/'metadata/attachments.json').read_text(encoding='utf-8'))}
    by_resource={row['unit_id']:row for row in resources}
    by_member={member:row for row in resources for member in row['member_unit_ids']}
    if sum(len(row['member_unit_ids']) for row in resources)!=len(by_member):raise ValueError('原检索片段不能属于多个规范单元')
    docs={row['id']:row for row in snapshot['documents']}
    units={row['id']:row for row in snapshot['units']}
    if set(by_member)!={uid for uid,row in units.items() if row['revision_id'] in {doc['id'] for doc in sources}}:
        raise ValueError('资源包与当前发布片段集合不一致；先重新导出，不套用到新版本')
    for resource in resources:
        content='\n'.join(units[uid]['content'] for uid in resource['member_unit_ids'])
        if hashlib.sha256(content.encode()).hexdigest()!=resource['content_sha256']:
            raise ValueError('运行库正文与冻结包不一致；不套用核对记录')
    plan=[]
    for source in sources:
        current=docs.get(source['id'])
        if not current or any(current.get(k)!=source.get(k) for k in ('source_id','version','sha256')):
            raise ValueError('资源包对应的发布版本已变化，不自动匹配另一版本')
        prepared=[]
        for unit in sorted((row for row in units.values() if row['revision_id']==source['id']),key=lambda row:row['sequence']):
            resource=by_member[unit['id']]
            metadata=copy.deepcopy(unit['metadata'])
            reasons=set(resource['exclusion_reasons']) & WITHHELD_REASONS
            if ('original_text_check_pending' in resource['exclusion_reasons']
                    and resource['entity_type']!='translation_auxiliary'):reasons.add('original_text_check_pending')
            metadata['retrieval_status']='withheld' if reasons else 'active'
            metadata['resource_review']={'manifest_sha256':manifest_sha,'unit_id':resource['unit_id'],
                'count_eligibility':resource['count_eligibility'],'exclusion_reasons':resource['exclusion_reasons'],
                'withheld_reasons':sorted(reasons),'source_text_check':resource['source_text_check']['status'],
                'professional_acceptance':False}
            metadata['context_requirements']=[]
            for uid in resource.get('required_context',[]):
                support=by_resource[uid]
                if support['source_revision_id']!=source['id']:raise ValueError('上下文不能跨版本补入')
                metadata['context_requirements'].append({'sequences':[units[x]['sequence'] for x in support['member_unit_ids']],
                    'content_sha256':support['content_sha256'],'clause':support['source_locator'].get('clause','')})
            metadata['context_review']=resource.get('context_review','not_recorded')
            metadata['source_attachments']=[{'label':ref['label'],'status':ref['status'],
                'locations':[{'original_sha256':attachments[aid]['original_sha256'],
                    **{k:attachments[aid][k] for k in ('pdf_page','xml_id','kind','payload_present') if k in attachments[aid]}}
                    for aid in ref.get('attachment_ids',[])]} for ref in resource['attachment_references']]
            prepared.append({**unit,'metadata':metadata})
        plan.append({'source_revision_id':source['id'],'source_id':source['source_id'],
                     'source_sha256':source['sha256'],'source_code':source['version'],'units':prepared})
    return {'schema':'resource-review-sync.v1','manifest_sha256':manifest_sha,'sources':plan,
            'scope':'显式复制为新处理版本；原正文不改、旧版保留、不得自动标为专业合格'}


def apply_sync_plan(plan, review_note, publish=False):
    if not review_note.strip():raise ValueError('同步需记录具体核对范围')
    from rag_system.storage.repository import Repository
    repo=Repository()
    from django.db import transaction
    from backend.knowledge.models import Source, Revision, Unit, Event
    results=[]
    with transaction.atomic():
        list(Source.objects.select_for_update().filter(id__in=[row['source_id'] for row in plan['sources']]).order_by('id'))
        # Check the whole plan before creating any revision or publishing one.
        for source in plan['sources']:
            current=Revision.objects.filter(pk=source['source_revision_id'],status='published',sha256=source['source_sha256']).first()
            if not current or current.source_id!=source['source_id']:raise ValueError('发布库已变化；同步计划失效')
            saved=list(current.units.order_by('sequence'))
            planned=source['units']
            if len(saved)!=len(planned) or any(
                    (old.id,old.sequence,old.heading,old.location,old.content)!=(new['id'],new['sequence'],new['heading'],new['location'],new['content'])
                    for old,new in zip(saved,planned)):
                raise ValueError('同步计划不能改写原文或片段顺序')
        for source in plan['sources']:
            document=repo.document(source['source_revision_id'])
            metadata={**document['metadata'],'resource_package_manifest':plan['manifest_sha256']}
            prepared=[{k:row[k] for k in ('heading','location','content','metadata')} for row in source['units']]
            result=repo.create_revision(document['filename'],repo.original_path(document).read_bytes(),document['title'],document['version'],
                document['equipment'],document['condition'],metadata,document['body'],document['parser'],document['warnings'],prepared,
                source_id=document['source_id'],processing=document.get('processing') or {})
            old_rows=list(Unit.objects.filter(revision_id=source['source_revision_id']).order_by('sequence'))
            new_rows=list(Unit.objects.filter(revision_id=result['id']).order_by('sequence'))
            for old,new in zip(old_rows,new_rows):
                if (old.heading,old.content)!=(new.heading,new.content):raise ValueError('编码输入不同，不能复用旧向量')
                new.vector=old.vector;new.embed_model=old.embed_model
            Unit.objects.bulk_update(new_rows,['vector','embed_model'])
            Event.objects.create(revision_id=result['id'],action='resource_review_synced',detail={
                'previous_revision_id':document['id'],'package_manifest_sha256':plan['manifest_sha256'],
                'professional_acceptance':False,'review_note':review_note,
                'withheld_units':sum(row['metadata']['retrieval_status']=='withheld' for row in source['units'])})
            if publish:repo.publish(result['id'],acknowledge_warnings=True,count_as_qualified=False,review_note=review_note)
            results.append({'previous_revision_id':document['id'],'revision_id':result['id'],
                'published':publish,'units':len(prepared),'vectors_reused':sum(row.vector is not None for row in new_rows)})
    return {'results':results,'professional_acceptance':False,'originals_modified':False}
