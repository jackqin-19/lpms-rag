"""Ordered exact-text comparison of retained units, not a semantic or full-PDF diff."""
from difflib import SequenceMatcher
from itertools import zip_longest


def compare_units(before, after):
    if len(before)+len(after)>8000:raise ValueError('片段过多，暂不支持在线差异比较，请使用原件对照')
    rows=[];summary={'unchanged':0,'changed':0,'added':0,'removed':0,'availability_changed':0}
    def item(unit):
        return {'id':unit['id'],'content':unit['content'],'location':unit['location'],
                'withheld':unit.get('metadata',{}).get('retrieval_status')=='withheld'}
    matcher=SequenceMatcher(None,[unit['content'] for unit in before],[unit['content'] for unit in after])
    for operation,left,right,start,end in matcher.get_opcodes():
        old=before[left:right];new=after[start:end]
        if operation=='equal':
            for a,b in zip(old,new):
                if item(a)['withheld']!=item(b)['withheld']:
                    rows.append({'kind':'availability_changed','before':item(a),'after':item(b)});summary['availability_changed']+=1
                else:summary['unchanged']+=1
            continue
        for a,b in zip_longest(old,new):
            kind='changed' if a and b else 'removed' if a else 'added'
            rows.append({'kind':kind,'before':item(a) if a else None,'after':item(b) if b else None});summary[kind]+=1
    return summary,rows
