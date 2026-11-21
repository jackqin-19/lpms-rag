"""Original-text context references; never rewrite a fragment into an explanation."""
from collections import defaultdict


def attach_context(resources, documents, reviews):
    by_revision = defaultdict(list)
    for row in resources:
        by_revision[row['source_revision_id']].append(row)
        row['required_context'] = []
        row['context_review'] = 'not_recorded'
        row['adjacent_context'] = []
    for group in by_revision.values():
        for index, row in enumerate(group):
            if 'context_dependency_review' in row['quality_flags']:
                row['adjacent_context'] = [item['unit_id'] for item in group[max(0,index-2):index+3]
                    if item is not row and item['knowledge_role']==row['knowledge_role']]
        for row in group:
            for requirement in row.get('registered_context_requirements',[]):
                matches=[other for other in group if other.get('member_sequences')==requirement.get('sequences')
                         and other['content_sha256']==requirement.get('content_sha256')]
                if len(matches)!=1:raise ValueError('运行库已登记上下文与本次导出正文不一致')
                row['required_context'].append(matches[0]['unit_id'])
            if row['required_context']:row['context_review']=row.get('registered_context_review','not_recorded')
    for rule in reviews.get('context_rules', []):
        revisions = [key for key,doc in documents.items() if doc['sha256']==rule.get('original_sha256')]
        if (len(revisions)!=1 or not rule.get('reviewer_role') or not rule.get('review_scope')
                or rule.get('professional_acceptance') is not False):
            raise ValueError('上下文规则缺少唯一原件或开发核对范围；不能代替专业签收')
        group=by_revision[revisions[0]]
        def locate(clause):
            found=[row for row in group if row['source_locator'].get('clause')==clause]
            if len(found)!=1:raise ValueError('上下文原文段号缺失或不唯一：'+str(clause))
            return found[0]
        anchors=[locate(clause) for clause in rule.get('anchors', [])]
        supports=[locate(clause) for clause in rule.get('supports', [])]
        if not anchors or not supports or len(supports)>16:raise ValueError('上下文规则必须提供有限的原文锚点和补充段')
        if len({row['knowledge_role'] for row in anchors+supports})!=1:
            raise ValueError('上下文规则不能自动混合不同原文章节角色')
        for anchor in anchors:
            for support in supports:
                if support['unit_id']==anchor['unit_id']:continue
                if support['count_eligibility']!='candidate':raise ValueError('排除或未核对条目不能自动补为上下文')
                if support['unit_id'] not in anchor['required_context']:anchor['required_context'].append(support['unit_id'])
            anchor['context_review']='source_structure_compared_not_professional_acceptance'
            anchor.setdefault('context_review_scopes',[]).append(rule['review_scope'])
    return resources
