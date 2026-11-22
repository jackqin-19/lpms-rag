"""Read-only preparation of source-traceable knowledge delivery candidates.

No LLM, embedding, publication, qualification update or database restore occurs.
"""
from collections import Counter, defaultdict
import csv
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import shutil
from itertools import groupby

from rag_system.contracts import category_keys
from rag_system.documents.source_checks import SourceIndex, attachment_mentions
from rag_system.documents.resource_context import attach_context

SCHEMA = 'knowledge-resource-package.v1'
RULES = '524-candidate-count.v1'
BOILERPLATE = re.compile(r'保护范围|本领域(?:的)?普通技术人员|计算机可读存储介质|计算机程序产品|仅仅为一种逻辑功能划分')
SUBJECTS = {
    'equipment_mention': ('松脱部件', '主泵', '反应堆冷却剂泵', '屏蔽泵', '阀门', '止回阀', '电动阀', '蒸汽发生器', '压力边界', '堆芯支撑筒'),
    'measurement_mention': ('声发射', '中子噪声', '振动信号', '阀位', '轴位移', '温差', '力矩'),
    'method_mention': ('随机森林', '支持向量机', '贝叶斯网络', '盲解卷积', '傅里叶变换'),
}
SOURCE_ROLES = {'技术领域': 'technical_scope', '背景技术': 'background_observation',
                '发明内容': 'proposed_method', '具体实施方式': 'implementation_example', '附图说明': 'figure_description'}


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def json_bytes(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2).encode('utf-8')


def load_published_snapshot():
    """One read-only repeatable-read PostgreSQL transaction; never writes schema."""
    from rag_system.storage.repository import Repository
    repo = Repository()
    from django.db import connection, transaction
    from backend.knowledge.models import Revision, Unit
    with transaction.atomic():
        with connection.cursor() as cursor:
            cursor.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
        documents = [repo._document(row) for row in Revision.objects.select_related('source')
                     .filter(status='published').order_by('source_id')]
        units = list(Unit.objects.filter(revision__status='published').order_by('revision__source_id', 'sequence')
                     .values('id', 'revision_id', 'sequence', 'heading', 'location', 'content', 'metadata'))
    for doc in documents:
        doc.pop('body', None)
    return {'schema': 'resource-snapshot.v1', 'documents': documents, 'units': units}


def original_for(doc, root):
    suffix = doc['original_suffix'].lower()
    if not re.fullmatch(r'[a-f0-9]{64}', doc['sha256']) or suffix not in ('.pdf', '.xml', '.html', '.htm', '.txt', '.md', '.docx'):
        raise ValueError('原件标识或格式无效')
    path = (Path(root).resolve()/(doc['sha256']+suffix)).resolve()
    if not path.is_relative_to(Path(root).resolve()): raise ValueError('原件路径超出指定目录')
    if not path.is_file() or digest(path.read_bytes()) != doc['sha256']: raise ValueError('原件缺失或指纹不匹配：'+doc['id'])
    return path


def _mentions(content):
    result = []
    for kind, words in SUBJECTS.items():
        for word in words:
            for match in re.finditer(re.escape(word), content):
                result.append({'surface': word, 'type': kind, 'start': match.start(), 'end': match.end(),
                               'basis': 'literal_mention_not_engineering_classification'})
    return result


def assemble_resources(snapshot, originals_root, reviews=None):
    reviews = reviews or {}
    docs = {doc['id']: dict(doc) for doc in snapshot['documents']}
    if len(docs) != len(snapshot['documents']): raise ValueError('资料版本标识重复')
    if any(not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,99}', str(key)) for key in docs):
        raise ValueError('资料版本标识不能包含路径或特殊字符')
    indices = {key: SourceIndex(original_for(doc, originals_root)) for key, doc in docs.items()}
    for locator in reviews.get('attachment_locations', []):
        matches = [key for key,doc in docs.items() if doc['sha256']==locator.get('original_sha256')]
        if len(matches)!=1: raise ValueError('附件人工定位原件不唯一或不存在')
        index = indices[matches[0]]; pages = locator.get('pdf_pages', [])
        if (not pages or any(page not in index.pages for page in pages) or not locator.get('review_scope')
                or not locator.get('reviewer_role') or locator.get('professional_acceptance') is not False):
            raise ValueError('附件定位记录缺少原页、开发核对范围或非专业签收声明')
        index.labels[locator['label']] = [{'pdf_page': page, 'label': locator['label'], 'kind': 'manually_located_source_page',
            'locator_review': locator['review_scope']} for page in pages]
    groups = defaultdict(list); old_ids = set(); positions = set()
    for row in snapshot['units']:
        if row['id'] in old_ids or row['revision_id'] not in docs: raise ValueError('单元重复或缺少所属版本')
        old_ids.add(row['id'])
        position=(row['revision_id'],row['sequence'])
        if not isinstance(row['sequence'],int) or row['sequence']<0 or position in positions:
            raise ValueError('单元原文顺序无效或重复')
        positions.add(position)
        if row['metadata'].get('content_sha256') and digest(row['content'].encode()) != row['metadata']['content_sha256']:
            raise ValueError('输入知识正文指纹不匹配：'+row['id'])
        parent = row['metadata'].get('parent_id') or row['id']
        auxiliary = row['metadata'].get('entity_type') == 'translation_auxiliary'
        groups[(row['revision_id'], parent, auxiliary)].append(row)
    contiguous = []
    for key, members in groups.items():
        members.sort(key=lambda row: row['sequence'])
        runs = []
        for member in members:
            if not runs or member['sequence'] != runs[-1][-1]['sequence']+1: runs.append([])
            runs[-1].append(member)
        for run in runs: contiguous.append((key, run, run[0]['sequence'] if len(runs)>1 else None))
    resources = []
    for (revision, parent, auxiliary), members, run_start in contiguous:
        doc = docs[revision]
        # Chunks were split without overlap. Preserve complete parent text and
        # keep language assistance separate from original paragraphs.
        content = '\n'.join(row['content'] for row in members)
        pages = list(dict.fromkeys(page for row in members for page in
                     (row['metadata'].get('pdf_pages') or ([row['metadata']['pdf_page']] if row['metadata'].get('pdf_page') else []))))
        metadata = dict(members[0]['metadata']); metadata['pdf_pages'] = pages
        check = indices[revision].check(content, metadata)
        content_hash = digest(content.encode())
        manual = next((item for item in reviews.get('reviews', []) if item.get('original_sha256') == doc['sha256']
                       and item.get('content_sha256') == content_hash), None)
        if manual:
            if (manual.get('result') != 'text_transcription_matched' or not manual.get('review_scope')
                    or not manual.get('reviewer_role') or manual.get('pdf_pages') != pages
                    or any(page not in indices[revision].pages for page in pages)
                    or manual.get('professional_acceptance') is not False):
                raise ValueError('人工文字核对记录缺少范围、角色或准确定位')
            check = {'status': 'manually_compared', 'locator_verified': True, 'method': 'recorded_source_transcription',
                     'review_record': manual, 'professional_applicability_verified': False}
        exclusion = []
        if doc.get('metadata', {}).get('language') != 'zh': exclusion.append('non_chinese_original_reference')
        if doc.get('metadata', {}).get('access_status') not in ('publicly_available', 'authorized'):
            exclusion.append('usage_scope_unconfirmed')
        if auxiliary: exclusion.append('translation_auxiliary_not_original')
        if doc.get('metadata', {}).get('source_kind') in ('example', 'public_notice'): exclusion.append('example_or_notice_not_counted')
        if BOILERPLATE.search(content): exclusion.append('legal_or_generic_software_boilerplate')
        if check['status'] not in ('matched', 'manually_compared'): exclusion.append('original_text_check_pending')
        if any(row['metadata'].get('source_incomplete') for row in members): exclusion.append('incomplete_source_fragment')
        if any(row['metadata'].get('retrieval_status')=='withheld' for row in members):
            exclusion.extend(reason for row in members for reason in row['metadata'].get('resource_review',{}).get('withheld_reasons',[])
                             if reason not in exclusion)
        issues = [item for item in reviews.get('source_issues', []) if item.get('original_sha256') == doc['sha256']
                  and metadata.get('clause') in item.get('clauses', [])]
        if issues: exclusion.append('source_internal_difference_pending_review' if all(
            issue.get('issue_type') in ('source_internal_difference','synthetic_difference_pending_review') for issue in issues)
            else 'source_content_issue_pending_review')
        identity = revision+'\0'+parent+'\0'+str(auxiliary)
        if run_start is not None: identity += '\0run:'+str(run_start)
        uid = 'K'+digest(identity.encode())[:24]
        entities = _mentions(content)
        source_role = ('source_table' if 'table' in {row['metadata'].get('entity_type') for row in members}
                       else SOURCE_ROLES.get(members[0]['heading'], 'source_paragraph'))
        flags = []
        if re.match(r'其中|进一步|优选|所述|上述|具体地', content): flags.append('context_dependency_review')
        if not entities: flags.append('subject_inherited_from_document_not_explicit_in_fragment')
        if not check.get('locator_verified'): flags.append('precise_locator_pending')
        resources.append({'unit_id': uid, 'content': content, 'source_revision_id': revision,
            'source_id': doc['source_id'], 'source_code': doc['version'], 'sequence': members[0]['sequence'],
            'parent_id': parent, 'member_unit_ids': [row['id'] for row in members],
            'member_sequences':[row['sequence'] for row in members],
            'registered_context_requirements':metadata.get('context_requirements',[]),
            'registered_context_review':metadata.get('context_review','not_recorded'),
            'content_sha256': content_hash, 'source_locator': {'original_sha256': doc['sha256'], 'pdf_pages': pages,
                'clause': metadata.get('clause', ''), 'locations': [row['location'] for row in members],
                **check.get('resolved_locator', {})},
            'entity_type': 'knowledge_fragment' if not auxiliary else 'translation_auxiliary',
            'knowledge_role': source_role, 'role_basis': 'source_heading_or_table_structure',
            'domain': doc.get('metadata', {}).get('domain', 'unassigned'),
            'domains': category_keys(doc.get('metadata', {})),
            'source_unit_kinds': sorted({row['metadata'].get('entity_type') or 'source_text_fragment' for row in members}),
            'subject_entities': entities, 'entity_types': sorted({source_role} | {item['type'] for item in entities}),
            'source_text_check': check, 'relations': [], 'attachment_references': [],
            'attachment_mentions': attachment_mentions(content), 'quality_flags': flags,
            'source_issues': issues, 'count_eligibility': 'candidate' if not exclusion else 'excluded',
            'exclusion_reasons': exclusion, 'review_status': 'professional_review_pending',
            'standalone_semantics': 'not_automatically_verified', 'applicability_status': 'unknown',
            'applicability': {'equipment': None if doc.get('equipment') in (None,'','*') else doc['equipment'],
                              'condition': None if doc.get('condition') in (None,'','*') else doc['condition'],
                              'meaning': '未知不表示适用于全部设备或工况'},
            'registered_source_qualified': bool(doc.get('qualified'))})
    resources.sort(key=lambda row: (row['source_revision_id'], row['sequence'], row['unit_id']))
    literal_bodies = {}
    versions = defaultdict(list)
    for doc in docs.values(): versions[doc['version'].upper()].append(doc['id'])
    for _, group in groupby(resources, key=lambda row: row['source_revision_id']):
        group = list(group)
        for i, item in enumerate(group):
            item['relations'].append({'type': 'extracted_from', 'target_source_revision': item['source_revision_id']})
            if i: item['relations'].append({'type': 'previous_in_source', 'target_unit_id': group[i-1]['unit_id']})
            if i+1 < len(group): item['relations'].append({'type': 'next_in_source', 'target_unit_id': group[i+1]['unit_id']})
            key = re.sub(r'\s+', '', item['content'])
            if key in literal_bodies:
                item['relations'].append({'type': 'same_literal_body', 'target_unit_id': literal_bodies[key],
                                          'meaning': '字面相同，不表示工程适用性相同'})
            else: literal_bodies[key] = item['unit_id']
            for code in sorted(set(re.findall(r'CN\d{7,12}[A-Z]\d?', item['content'], re.I))):
                targets = versions.get(code.upper(), [])
                item['relations'].append({'type': 'mentions_document', 'document_code': code,
                    'target_source_revision': targets[0] if len(targets)==1 else None,
                    'resolution': 'registered_version' if len(targets)==1 else 'outside_package_or_ambiguous'})
    attach_context(resources, docs, reviews)
    return resources, docs, indices


def count_ledger(resources):
    seen, rows = set(), []
    for item in resources:
        original = len(re.findall(r'[\u4e00-\u9fff]', item['content']))
        contribution = 0
        if item['count_eligibility'] == 'candidate':
            for sentence in re.split(r'[。！？；]', item['content']):
                normalized = re.sub(r'\s+', '', sentence)
                if normalized and normalized not in seen:
                    seen.add(normalized); contribution += len(re.findall(r'[\u4e00-\u9fff]', normalized))
        rows.append({'unit_id': item['unit_id'], 'source_revision_id': item['source_revision_id'],
                     'source_code': item['source_code'], 'original_body_han': original,
                     'unique_candidate_han': contribution, 'count_eligibility': item['count_eligibility'],
                     'exclusion_reasons': ';'.join(item['exclusion_reasons']), 'professional_review': 'pending'})
    return rows


def _write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True); path.write_bytes(json_bytes(value))


def _write_lines(path, values):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w', encoding='utf-8', newline='\n') as stream:
        for value in values: stream.write(json.dumps(value, ensure_ascii=False, sort_keys=True)+'\n')


def _csv(path, rows, fields):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=fields); writer.writeheader()
        for row in rows:
            safe = {key: ("'"+str(row.get(key, '')) if str(row.get(key, '')).startswith(('=', '+', '-', '@')) else row.get(key, '')) for key in fields}
            writer.writerow(safe)


def write_resource_package(snapshot, originals_root, output, reviews=None):
    output = Path(output).resolve()
    if output.exists(): raise ValueError('交付目录已存在；使用新目录，保留旧包和核对记录')
    resources, docs, indices = assemble_resources(snapshot, originals_root, reviews)
    output.mkdir(parents=True, exist_ok=False)
    originals = output/'originals'; originals.mkdir()
    for doc in docs.values():
        path = original_for(doc, originals_root); shutil.copyfile(path, originals/path.name)
        doc.pop('original_path', None); doc['original_relative_path'] = 'originals/'+path.name
    attachment_records = {}; page_files = {}
    for item in resources:
        revision = item['source_revision_id']; doc = docs[revision]; index = indices[revision]
        labels = list(item['attachment_mentions'])
        if 'table' in item['source_unit_kinds']:
            label = '源表格'+(item['source_locator'].get('clause') or item['unit_id'])
            index.labels.setdefault(label, [{'pdf_page': page, 'label': label, 'kind': 'transcribed_table_source_page'}
                                           for page in item['source_locator']['pdf_pages']])
            labels.append(label)
        for label in labels:
            candidates = index.labels.get(label, [])
            if not candidates:
                item['attachment_references'].append({'label': label, 'status': 'unresolved', 'source_revision_id': revision})
                item['quality_flags'].append('attachment_location_review'); continue
            refs = []
            for candidate in candidates:
                aid = 'A'+digest((doc['sha256']+json.dumps(candidate, sort_keys=True)).encode())[:24]
                record = {'attachment_id': aid, 'source_revision_id': revision, **candidate,
                          'original_sha256': doc['sha256'], 'review_status': 'location_candidate_not_visual_acceptance'}
                if candidate.get('pdf_page'):
                    page = candidate['pdf_page']; key = (revision, page)
                    if key not in page_files:
                        from pypdf import PdfReader, PdfWriter
                        target = output/'attachments'/f'{doc["sha256"][:16]}-p{page}.pdf'
                        target.parent.mkdir(exist_ok=True)
                        writer = PdfWriter(); writer.add_page(PdfReader(original_for(doc, originals_root)).pages[page-1])
                        with target.open('wb') as stream: writer.write(stream)
                        page_files[key] = target.relative_to(output).as_posix()
                    record['file'] = page_files[key]; record['payload_present'] = True
                else:
                    record['file'] = doc['original_relative_path']; record['payload_present'] = False
                    record['note'] = 'XML图表节点及标签可回查；外部图片载荷未收集，不冒充已交付图片'
                attachment_records[aid] = record; refs.append(aid)
            item['attachment_references'].append({'label': label, 'status': 'source_label_located', 'attachment_ids': refs})
            item['quality_flags'].append('attachment_visual_review_pending')
    ledger = count_ledger(resources); total = sum(row['unique_candidate_han'] for row in ledger)
    summary = {'schema': SCHEMA, 'rules': RULES, 'source_documents': len(docs), 'input_units': len(snapshot['units']),
        'knowledge_units': len(resources), 'chinese_candidate_units': sum(row['count_eligibility']=='candidate' for row in resources),
        'candidate_original_zh_han': total, 'candidate_gap_to_100000': max(0, 100000-total),
        'registered_qualified_source_count': sum(bool(doc.get('qualified')) for doc in docs.values()),
        'professional_acceptance': 'not_recorded', 'professionally_accepted_han': 0,
        'source_check_statuses': dict(Counter(row['source_text_check']['status'] for row in resources)),
        'context_review_views':sum('context_dependency_review' in row['quality_flags'] for row in resources),
        'context_linked_units':sum(bool(row['required_context']) for row in resources),
        'attachment_references': sum(len(row['attachment_references']) for row in resources),
        'unresolved_attachment_references': sum(ref['status']=='unresolved' for row in resources for ref in row['attachment_references']),
        'attachment_records': len(attachment_records), 'source_page_files': len(page_files),
        'scope': '待专业审校知识资源；候选字数不是合格或签收字数；正文、元数据、外文参考及排除项分别交付'}
    _write_lines(output/'body/units.jsonl', [{'unit_id': row['unit_id'], 'content': row['content']} for row in resources])
    _write_lines(output/'metadata/units.jsonl', [{k:v for k,v in row.items() if k!='content'} for row in resources])
    _write_json(output/'metadata/sources.json', list(docs.values()))
    _write_json(output/'metadata/attachments.json', list(attachment_records.values()))
    _write_json(output/'metadata/summary.json', summary)
    portable = {'schema': snapshot.get('schema', 'resource-snapshot.v1'), 'documents': list(docs.values()), 'units': snapshot['units']}
    _write_json(output/'provenance/input_snapshot.json', portable)
    _write_json(output/'provenance/text_reviews.json', reviews or {})
    _csv(output/'review/count_ledger.csv', ledger, ['unit_id','source_revision_id','source_code','original_body_han','unique_candidate_han','count_eligibility','exclusion_reasons','professional_review'])
    _csv(output/'review/unit_review.csv', [{'unit_id': row['unit_id'], 'source_code': row['source_code'],
        'text_check': row['source_text_check']['status'], 'candidate_han': ledger[i]['unique_candidate_han'],
        'quality_flags': ';'.join(sorted(set(row['quality_flags']))), 'professional_review': 'pending',
        'reviewer': '', 'review_basis': '', 'decision': ''} for i,row in enumerate(resources)],
        ['unit_id','source_code','text_check','candidate_han','quality_flags','professional_review','reviewer','review_basis','decision'])
    review_lines=['# 上下文对照目录', '', '正文保持原文；相邻段只是阅读线索，不自动证明指代已解决。已登记的补充段属于开发原文结构对照，不是专业签收。', '']
    resource_map={row['unit_id']:row for row in resources}
    for row in resources:
        if 'context_dependency_review' not in row['quality_flags']:continue
        context_ids=list(dict.fromkeys(row['required_context']+row['adjacent_context']))
        target=output/'review/context'/(row['unit_id']+'.md');target.parent.mkdir(parents=True,exist_ok=True)
        lines=['# '+row['source_code']+' '+row['source_locator'].get('clause',''), '',
               '状态：'+row['context_review']+'；独立语义未自动审定。','', '## 当前原文', '',row['content'],'']
        for uid in context_ids:
            other=resource_map[uid];doc=docs[other['source_revision_id']]
            lines.extend(['## '+('已登记补充原文' if uid in row['required_context'] else '相邻阅读线索')+' '+other['source_locator'].get('clause',''),
                          '',other['content'],'','出处：'+'；'.join(other['source_locator']['locations']),
                          '[原件](../../'+doc['original_relative_path']+')',''])
        target.write_text('\n'.join(lines),encoding='utf-8')
        review_lines.append(f'- [{row["source_code"]} {row["source_locator"].get("clause", "")}](context/{row["unit_id"]}.md) · '+row['context_review'])
    (output/'review/上下文对照目录.md').write_text('\n'.join(review_lines)+'\n',encoding='utf-8')
    for revision, doc in docs.items():
        for category in ('zh', 'references', 'excluded'):
            chosen = [row for row in resources if row['source_revision_id']==revision and (
                ('zh' if row['count_eligibility']=='candidate' else
                 'references' if doc['metadata'].get('language')!='zh' else 'excluded') == category)]
            if not chosen: continue
            target = output/'knowledge'/category/(revision+'.md'); target.parent.mkdir(parents=True, exist_ok=True)
            lines = [f'# {doc["title"]}', '', f'来源版本：{doc["version"]}', f'用途：{doc["metadata"].get("scope", "未知")}',
                '状态：待专业审校；未知适用条件保持未知。', f'[原件](../../{doc["original_relative_path"]})', '']
            for row in chosen:
                lines.extend(['## '+row['unit_id'], '', row['content'], '',
                    '出处：'+'；'.join(row['source_locator']['locations']),
                    '正文状态：'+row['count_eligibility']+'；未作专业签收。', ''])
                if row['source_locator']['pdf_pages']:
                    lines.append('原文页：'+' · '.join(f'[PDF第{page}页](../../{doc["original_relative_path"]}#page={page})' for page in row['source_locator']['pdf_pages']))
                for reference in row['attachment_references']:
                    if reference['status']=='unresolved':
                        lines.append('附件定位待核对：'+reference['label'])
                    else:
                        for aid in reference['attachment_ids']:
                            attachment=attachment_records[aid]
                            lines.append(f'[{reference["label"]}原件定位](../../{attachment["file"]}) · '+
                                ('PDF原件页' if attachment.get('payload_present') else 'XML节点，外部图片载荷未收集'))
                lines.append('')
            target.write_text('\n'.join(lines), encoding='utf-8')
    source_rows = []
    for doc in docs.values():
        units = [row for row in resources if row['source_revision_id']==doc['id']]
        amount = sum(row['unique_candidate_han'] for row in ledger if row['source_revision_id']==doc['id'])
        source_rows.append({'code': doc['version'], 'title': doc['title'], 'domain': doc['metadata'].get('domain','unassigned'),
            'domains': ';'.join(category_keys(doc['metadata'])), 'language': doc['metadata'].get('language','unknown'), 'units': len(units), 'candidate_han': amount,
            'original_sha256': doc['sha256'], 'review': 'pending', 'body_files': ';'.join(
                f'knowledge/{category}/{doc["id"]}.md' for category in ('zh','references','excluded')
                if (output/'knowledge'/category/(doc['id']+'.md')).exists())})
    _csv(output/'review/source_register.csv', source_rows, ['code','title','domain','domains','language','units','candidate_han','original_sha256','body_files','review'])
    _csv(output/'review/审校总表.csv', [{'资料编号':row['code'],'资料名称':row['title'],'专业方向':row['domains'] or '待分类',
        '原文语言':row['language'],'知识单元':row['units'],'中文候选字数':row['candidate_han'],
        '原件指纹':row['original_sha256'],'正文与参考文件':row['body_files'],'专业审校':'待核对，未签收'} for row in source_rows],
        ['资料编号','资料名称','专业方向','原文语言','知识单元','中文候选字数','原件指纹','正文与参考文件','专业审校'])
    _write_json(output/'metadata/schema.json', {'schema_version':SCHEMA,'rules_version':RULES,
        'body_record':{'unit_id':'稳定知识单元标识','content':'仅知识正文；此字段才进入字数规则'},
        'metadata_record':{'unit_id':'关联body记录','source_revision_id':'固定资料版本', 'content_sha256':'UTF-8正文SHA-256',
            'source_locator':'原件指纹、实际页/段/XML路径或归一文字偏移','entity_type':'知识片段或附译',
            'knowledge_role':'依据原件章节/表格结构分类，不是专业语义审定',
            'subject_entities':'正文逐字实体提及及位置；不推断隐含因果或适用性','domain':'沿用资料登记方向',
            'relations':'来源、原文相邻、字面重复及明确文献提及；不能当作工程逻辑证明',
            'required_context':'同版本、经开发原文结构对照的必要补充单元；不是生成的解释',
            'adjacent_context':'仅相邻阅读线索，不能自动当作已核对指代关系',
            'context_review':'开发原文结构对照与独立语义/专业签收分别保留',
            'attachment_references':'原文标签到原件页/节点；未定位和外部载荷缺口保留',
            'count_eligibility':'candidate是待审候选，excluded必须有理由；都不表示已合格',
            'review_status':'本批全部professional_review_pending','applicability':'未知设备、工况为null，不是通配适用'},
        'count_policy':{'input':'body.content中count_eligibility=candidate的条目','dedup':'全局按句去空白，保留首次贡献',
            'characters':'U+4E00-U+9FFF基本汉字，不含标点数字元数据','excluded':'外文、附译、例子/简报、使用范围未确认、套话、来源不符、已登记源问题'},
        'professional_acceptance':'不能由本格式、原文字符串相符或脚本执行成功自动赋予'})
    lines = ['# 核电一回路知识资源审校包', '', '**这是来源可追溯的待审校交付候选，不是验收合格声明。**', '',
        f'资料{len(docs)}份，重组知识单元{len(resources)}条。中文候选正文按{RULES}去重为{total:,}个基本汉字；合格签收尚未登记。', '',
        '## 使用顺序', '', '1. 查看knowledge/zh中的中文正文；外文参考与排除项分别在references、excluded目录。',
        '2. 对照originals、metadata中的来源定位和attachments中的原件页，填写review中的核对表。',
        '3. count_ledger.csv只统计指定正文content，不统计本说明、题名、元数据、外文或排除项。',
        '[上下文对照目录](review/上下文对照目录.md)保留当前段及相邻原文，已登记补充段与普通阅读线索分开。',
        '4. 审校表填写后另存副本；本包manifest记录冻结文件指纹，改动后需要形成新版本，不能沿用旧完整性结果。', '',
        '## 边界', '', '原文图表标签定位不是图表内容已审定；未定位项和XML外部图片载荷缺口明确保留。',
        '关系仅为来源、分段及相邻上下文；实体标注只来自正文逐字提及，不自动推断故障因果或适用条件。',
        '本包不含数据库、模型权重、密钥或运行提示词，不会自动导入、发布、撤回或更改现有知识库。', '',
        '## 文献目录', '']
    for row in source_rows:
        links = ' · '.join(f'[{"中文正文" if "/zh/" in name else "原文参考" if "/references/" in name else "排除项"}]({name})' for name in row['body_files'].split(';') if name)
        lines.append(f'- {row["code"]} · {row["title"]} · 中文候选{row["candidate_han"]}字 · '+links)
    (output/'README.md').write_text('\n'.join(lines)+'\n', encoding='utf-8')
    return summary


def seal_package(output, extra=None):
    output = Path(output).resolve()
    if (output/'manifest.json').exists(): raise ValueError('已有冻结清单，不覆盖旧版本')
    files = {}
    for path in sorted(output.rglob('*')):
        if path.is_symlink(): raise ValueError('交付包不接受符号链接')
        if path.is_file(): files[path.relative_to(output).as_posix()] = {'sha256': digest(path.read_bytes()), 'bytes': path.stat().st_size}
    manifest = {'schema': SCHEMA, 'created_utc': datetime.now(timezone.utc).isoformat(), 'files': files, **(extra or {})}
    _write_json(output/'manifest.json', manifest)
    return manifest


def verify_package(output):
    root = Path(output).resolve(); manifest = json.loads((root/'manifest.json').read_text(encoding='utf-8'))
    if manifest.get('schema') != SCHEMA: raise ValueError('不支持的交付包格式')
    for name, expected in manifest['files'].items():
        path = (root/name).resolve()
        if not path.is_relative_to(root) or Path(name).is_absolute() or (root/name).is_symlink(): raise ValueError('清单路径超出包目录')
        if not path.is_file() or digest(path.read_bytes()) != expected['sha256'] or path.stat().st_size != expected['bytes']:
            raise ValueError('文件缺失或指纹不匹配：'+name)
    actual = {path.relative_to(root).as_posix() for path in root.rglob('*') if path.is_file() and path.relative_to(root).as_posix()!='manifest.json'}
    if actual != set(manifest['files']): raise ValueError('存在未登记文件或遗漏文件')
    bodies = [json.loads(line) for line in (root/'body/units.jsonl').read_text(encoding='utf-8').splitlines()]
    metadata = [json.loads(line) for line in (root/'metadata/units.jsonl').read_text(encoding='utf-8').splitlines()]
    by_id = {row['unit_id']: row for row in bodies}
    if len(by_id)!=len(bodies) or len(metadata)!=len(by_id) or set(by_id)!={row['unit_id'] for row in metadata}:
        raise ValueError('正文/元数据单元集合不一致')
    resources = [{**row, 'content': by_id[row['unit_id']]['content']} for row in metadata]
    sources = json.loads((root/'metadata/sources.json').read_text(encoding='utf-8'))
    source_map = {row['id']:row for row in sources}
    if len(source_map)!=len(sources): raise ValueError('来源版本重复')
    for row in sources:
        path=(root/row['original_relative_path']).resolve()
        if not path.is_relative_to(root) or not path.is_file() or digest(path.read_bytes())!=row['sha256']:
            raise ValueError('原件定位或指纹无效')
    for row in resources:
        if row['source_revision_id'] not in source_map or row['source_locator']['original_sha256'] != source_map[row['source_revision_id']]['sha256']:
            raise ValueError('知识单元来源版本不一致')
        if digest(row['content'].encode())!=row['content_sha256']: raise ValueError('知识正文指纹不一致')
        for relation in row['relations']:
            if relation.get('target_unit_id') and relation['target_unit_id'] not in by_id: raise ValueError('知识关联目标不存在')
        for uid in row.get('required_context',[])+row.get('adjacent_context',[]):
            target=next((item for item in metadata if item['unit_id']==uid),None)
            if not target or target['source_revision_id']!=row['source_revision_id']:raise ValueError('上下文必须来自同一版本的原文')
        for entity in row['subject_entities']:
            if row['content'][entity['start']:entity['end']]!=entity['surface']: raise ValueError('实体不是正文逐字提及')
    summary = json.loads((root/'metadata/summary.json').read_text(encoding='utf-8'))
    if sum(row['unique_candidate_han'] for row in count_ledger(resources))!=summary['candidate_original_zh_han']:
        raise ValueError('正文重新计数与清单不一致')
    attachments = json.loads((root/'metadata/attachments.json').read_text(encoding='utf-8')); aids={row['attachment_id'] for row in attachments}
    for row in attachments:
        if row.get('file') not in manifest['files']: raise ValueError('附件指向未登记文件')
        if row['source_revision_id'] not in source_map or row['original_sha256']!=source_map[row['source_revision_id']]['sha256']:
            raise ValueError('附件来源版本不一致')
    for row in resources:
        for ref in row['attachment_references']:
            if not set(ref.get('attachment_ids',[])) <= aids: raise ValueError('知识单元引用缺失附件')
    return {'passed': True, 'files_verified': len(manifest['files']), 'knowledge_units': len(resources),
            'candidate_original_zh_han': summary['candidate_original_zh_han'], 'professional_acceptance': 'not_verified_by_this_program'}
