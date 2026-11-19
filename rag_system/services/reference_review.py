"""Similarity-based citation hints, never automatic reference reassignment."""
import re


def claim_spans(answer):
    claims=[];start=0
    for match in re.finditer(r'\[E\d+\](?:[ \t]*\[E\d+\])*',answer):
        text=answer[start:match.start()].strip()
        if re.search(r'[A-Za-z0-9\u4e00-\u9fff]',text):
            claims.append({'id':f'C{len(claims)+1}','text':text,'start':match.start(),'end':match.end()})
        start=match.end()
    if re.search(r'[A-Za-z0-9\u4e00-\u9fff]',answer[start:]):
        claims.append({'id':f'C{len(claims)+1}','text':answer[start:].strip(),'start':len(answer),'end':len(answer)})
    return claims


def alignment_hints(answer, evidence, claims, vectors):
    from rag_system.retrieval.engine import cosine
    if len(vectors)!=len(claims)+len(evidence):raise ValueError('引用核对向量数量不匹配')
    by_id={e['citation']:e for e in evidence};hints=[]
    for index,claim in enumerate(claims):
        refs=re.findall(r'E\d+',answer[claim['start']:claim['end']])
        if not refs:continue
        scores={e['citation']:cosine(vectors[index],vectors[len(claims)+j]) for j,e in enumerate(evidence)}
        best=max(scores,key=scores.get);cited=max((scores.get(ref,-1) for ref in refs),default=-1)
        same_source=all(by_id.get(ref,{}).get('doc_id')==by_id[best]['doc_id'] for ref in refs)
        margin=.02 if same_source else .08
        if scores[best]>=.55 and best not in refs and scores[best]-cited>=margin:
            hints.append({'claim':claim['text'],'current_references':refs,'candidate_reference':best,
                'instruction':'此句与另一原段更接近，请回到原文核对并重新作答；相似度不是支持证明，不得据此新增事实。'})
    return hints
