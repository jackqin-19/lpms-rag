"""Read-only UI facts. Completeness is never inferred from publication or vectors."""
import re

from backend.knowledge.models import ProcessingTask, Unit


REASONS = {
    'source_internal_difference_pending_review':'原文不同条款的状态编码存在差异，待核对；未擅自决定哪条正确',
    'legal_or_generic_software_boilerplate':'通用法律或软件套话，暂不作为专业检索依据',
    'formula_symbol_mapping_incomplete':'公式符号与文字定义对应不完整，需查看原页',
    'source_content_issue_pending_review':'原文内容存在待核对问题，请对照原页',
    'incomplete_source_fragment':'原文片段不完整，暂不用于检索',
    'source_internal_inconsistency':'原文不同条款存在不一致，尚未确认如何解释',
    'source_internal_conflict':'原文不同条款存在不一致，尚未确认如何解释',
    'formula_symbols_missing':'公式符号或符号对应关系缺失',
    'formula_definition_incomplete':'公式定义不完整',
    'original_text_check_pending':'原文对照尚未完成',
    'boilerplate':'通用套话，暂不作为检索依据',
}


def coverage(document):
    parser = document.get('parser','')
    recorded = document.get('processing') or {}
    selected = parser == 'prepared-units'
    mode = 'selected' if selected else 'file_text' if parser in ('pypdf-text','utf8-text','python-docx-blocks') else 'unknown'
    return {'mode':mode,'label':{'selected':'选段入库 · 非全文','file_text':'文件文字提取 · 完整性待核对','unknown':'处理范围未记录'}[mode],
            'completeness_verified':False,'pdf_pages_total':recorded.get('pdf_pages_total'),
            'empty_pdf_pages':recorded.get('empty_pdf_pages'),
            'scope_note':document.get('metadata',{}).get('scope',''),
            'limits':('当前正文由已选片段组成；未收录内容不会参与检索。' if selected else
                      '已尝试读取文件文字；图片、复杂表格和公式不保证完整，文字存在不等于内容正确。' if mode=='file_text' else
                      '旧处理记录未说明覆盖范围，请对照原件确认。')}


def decorate_documents(documents, index_version):
    tasks = list(ProcessingTask.objects.filter(kind='reindex').order_by('-created_at'))
    result=[]
    for document in documents:
        item={**document,'coverage':coverage(document)}
        total=max(0,item.get('chunks',0)-item.get('withheld_chunks',0))
        ready=item.get('retrievable_embedded',0)
        task=next((task for task in tasks if task.payload.get('revision_id')==item['id']
                   and task.payload.get('index_version')==index_version),None)
        global_active=next((task for task in tasks if not task.payload.get('revision_id') and task.status in ('queued','running')),None)
        relevant=task if task and task.status in ('queued','running') else global_active or task
        if not item['published']:state='not_enabled'
        elif not total:state='no_content'
        elif ready>=total:state='ready'
        elif relevant and relevant.status in ('queued','running','failed'):state=relevant.status
        else:state='pending'
        item['retrieval_readiness']={'state':state,'keyword_ready':bool(item['published'] and total),
            'ready_chunks':ready,'total_chunks':total,'task_id':relevant.id if relevant else None,
            'task_error':relevant.error if relevant and state=='failed' else '',
            'label':{'not_enabled':'未启用','no_content':'无可检索片段','ready':'语义检索就绪','queued':'语义检索排队中',
                     'running':'语义检索准备中','failed':'语义检索准备失败','pending':'语义检索待准备'}[state]}
        item.pop('processing',None)
        result.append(item)
    return result


def reason_labels(metadata):
    reasons=metadata.get('resource_review',{}).get('withheld_reasons',[])
    return [REASONS.get(reason,reason) for reason in reasons] or ['暂停原因未登记，请查看处理记录并对照原文']


def reading_blocks(document):
    body=document['body'];blocks=[]
    if document.get('parser')=='prepared-units':
        for unit in Unit.objects.filter(revision_id=document['id']).order_by('sequence'):
            pages=unit.metadata.get('pdf_pages') or ([unit.metadata['pdf_page']] if unit.metadata.get('pdf_page') else [])
            blocks.append({'label':unit.location,'pdf_pages':pages,'text':unit.content,
                           'withheld':unit.metadata.get('retrieval_status')=='withheld','origin':'selected_unit',
                           'withheld_reasons':reason_labels(unit.metadata) if unit.metadata.get('retrieval_status')=='withheld' else []})
        return blocks
    recorded=document.get('processing',{}).get('blocks',[])
    for block in recorded:
        if 0<=block.get('start',-1)<=block.get('end',-1)<=len(body):
            blocks.append({'label':block['label'],'pdf_pages':[block['pdf_page']] if block.get('pdf_page') else [],
                           'text':body[block['start']:block['end']],'origin':'extracted_block'})
    if not blocks:
        markers=list(re.finditer(r'(?m)^【([^\n】]+)】\n',body))
        if markers:
            for i,marker in enumerate(markers):
                page=re.fullmatch(r'PDF第(\d+)页',marker.group(1))
                blocks.append({'label':marker.group(1),'pdf_pages':[int(page.group(1))] if page else [],
                               'text':body[marker.end():markers[i+1].start() if i+1<len(markers) else len(body)],'origin':'legacy_body'})
        else:blocks=[{'label':'已保存正文 · 未记录分页','pdf_pages':[],'text':body,'origin':'legacy_body'}]
    return blocks
