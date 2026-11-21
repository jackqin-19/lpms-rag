"""Conservative literal-set recovery; no semantic guessing or source rewriting."""
import re


def restore_optional_enumeration(answer, evidence, question):
    """Restore a qualifier only for the exact complete source enumeration.

    Every source item must be present verbatim (ignoring source pronouns and
    layout only). Additional facts, conditions, subsets and other citations
    prevent recovery. The result quotes the original complete source sentence.
    """
    if (not re.search(r'列举|列出|有哪些|包括哪些|哪些', question)
            or re.search(r'前提|条件|示例|例子|比较|对比|区别|原因|为什么|如何|是否|能否|解释|分别|逐字|原句', question)):
        return answer
    refs=set(re.findall(r'\[(E\d+)\]',answer))
    if len(refs)!=1 or len({e.get('doc_id') for e in evidence})!=1:return answer
    citation=next(iter(refs))
    sources=[e for e in evidence if e['citation']==citation]
    if len(sources)!=1:return answer
    source=sources[0]
    if any(source.get('unit_metadata',{}).get(k) for k in ('clause_incomplete','source_incomplete')):return answer
    candidates=[]
    for line in source['content'].splitlines():
        found=re.fullmatch(r'\s*([^。；;：:\n]{2,50}?)包括([^。；;\n]{5,600}?)中的至少一项[。\s]*',line)
        if found:candidates.append((line.strip(),found[1],found[2]))
    if len(candidates)!=1:return answer
    sentence,subject,items_text=candidates[0]
    def literal(text):return re.sub(r'\s+|所述|上述','',text)
    subject=literal(subject)
    if subject not in literal(question):return answer
    items=[literal(item).strip('，, ') for item in re.split(r'、|，以及|以及|，',items_text)]
    if not 2<=len(items)<=8 or len(set(items))!=len(items) or any(len(item)<4 for item in items):return answer
    text=re.sub(r'\[E\d+\]','',answer)
    text='\n'.join(re.sub(r'^\s*(?:[-*]\s+|[1-8][.)、](?!\d)\s*)','',line) for line in text.splitlines())
    remainder=literal(text)
    if not all(item in remainder for item in items):return answer
    for item in sorted(items,key=len,reverse=True):remainder=remainder.replace(item,'')
    # Only source-bound subjects and generic enumeration syntax may remain.
    # Words such as "all", "must", negation, values and new scope survive
    # this whitelist and therefore prevent automatic recovery.
    for word in (subject,'信息来源','原文限定','原文列举','来源','包括','以下','其中','中的至少一项','至少一项','为','是','有','以及','和','与','及'):
        remainder=remainder.replace(word,'')
    number='一二三四五六七八'[len(items)-1]
    remainder=re.sub(r'(?:'+number+'|'+str(len(items))+r')(?:项|类)','',remainder)
    if re.sub(r'[\s，,。；;：:、]','',remainder):return answer
    quoted=sentence.rstrip('。')+'['+citation+']。'
    return answer if literal(answer)==literal(quoted) else '原文列举：'+quoted


def restore_comparison_criterion(answer, evidence, question):
    """Keep a supported comparison usable when its short, named criterion lost a predicate."""
    from rag_system.retrieval.scope import document_ids
    from rag_system.services.grounding import STICKING_CRITERION_ISSUE, grounding_issues

    named = set(document_ids(question))
    if len(named) < 2 or not re.search(r'判断|判定|依据|条件', question):
        return answer
    by_ref = {item['citation']: item for item in evidence}
    lines = answer.splitlines(keepends=True)
    for i, line in enumerate(lines):
        refs = re.findall(r'\[(E\d+)\]', line)
        if len(refs) != 1 or refs[0] not in by_ref:
            continue
        item = by_ref[refs[0]]
        codes = document_ids(line)
        source = item['content'].strip()
        if (len(codes) != 1 or codes[0] not in named or codes != document_ids(item.get('version', ''))
                or len(source) > 270 or '\n' in source or re.search(r'[。！？].+\[E', line)
                or any(item.get('unit_metadata', {}).get(k) for k in ('source_incomplete', 'clause_incomplete'))):
            continue
        problems = grounding_issues(line, [item], question)
        if problems == [STICKING_CRITERION_ISSUE]:
            ending = line[len(line.rstrip('\r\n')):]
            lines[i] = f'{codes[0]} 原文写道：“{source}”[{refs[0]}]。{ending}'
    return ''.join(lines)
