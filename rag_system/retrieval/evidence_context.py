"""Expand only explicit, fingerprint-bound original context within one revision."""
import hashlib


def original_group(row, siblings, context_lookup, budget):
    siblings=sorted(siblings,key=lambda item:item['sequence'])
    index=next(i for i,item in enumerate(siblings) if item['id']==row['id'])
    left=right=index
    while left and siblings[left-1]['sequence']+1==siblings[left]['sequence']:left-=1
    while right+1<len(siblings) and siblings[right]['sequence']+1==siblings[right+1]['sequence']:right+=1
    siblings=siblings[left:right+1]
    base=siblings if sum(len(item['content'])+1 for item in siblings)<=budget else [row]
    combined={item['id']:item for item in base};missing=[]
    checked=set()
    for item in base:
        for requirement in item['_unit'].get('context_requirements',[]):
            signature=(tuple(requirement.get('sequences',[])),requirement.get('content_sha256'))
            if signature in checked:continue
            checked.add(signature)
            sequences=requirement.get('sequences',[])
            found=[context_lookup.get((row['doc_id'],sequence)) for sequence in sequences]
            if (not sequences or len(set(sequences))!=len(sequences) or sequences!=sorted(sequences)
                    or not all(found) or hashlib.sha256('\n'.join(x['content'] for x in found).encode()).hexdigest()!=requirement.get('content_sha256')):
                missing.append({'clause':requirement.get('clause',''),'reason':'source_context_missing_or_changed'})
                continue
            combined.update({other['id']:other for other in found})
    group=sorted(combined.values(),key=lambda item:item['sequence'])
    if sum(len(item['content'])+1 for item in group)>budget:
        missing.append({'reason':'source_context_exceeds_budget'})
        group=base
    return group,siblings,missing
