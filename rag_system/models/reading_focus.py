"""Literal source reading aids; no rewriting, routing or evidence deletion."""
import re

CONDITIONS={'低功率':('low power',),'停堆':('trip','shutdown'),'启动':('startup','start-up')}
LABEL=re.compile(r'(?<![A-Za-z0-9-])([A-Z]{1,4}-[0-9]{1,3})(?![A-Za-z0-9-])',re.I)

def reading_focus(question,evidence):
    if not evidence:return {}
    anchors=[m.group().casefold() for m in LABEL.finditer(question)]
    # An anchor in a secondary background paragraph must not displace primary evidence.
    anchors=[a for a in anchors if a in evidence[0]['content'].casefold()]
    conditions=[v for key,values in CONDITIONS.items() if key in question or any(term in question.casefold() for term in values) for v in values]
    decision=bool(re.search(r'能否|是否|can |does |is |suitable',question,re.I))
    result={}
    for item in evidence:
        if item.get('source_metadata',{}).get('language') not in ('en','bilingual'):continue
        selected=[]
        for sentence in re.split(r'(?<=[.!?])\s+(?=[A-Z])',item['content']):
            sentence=sentence.strip();lower=sentence.casefold()
            topic=anchors and any(a in lower for a in anchors) and conditions and any(c in lower for c in conditions)
            contrast=decision and bool(re.search(r'\bbut\b',sentence,re.I))
            if (topic or contrast) and sentence and sum(len(x) for x in selected)+len(sentence)<=1200:
                selected.append(sentence)
        if selected:result[item['citation']]=selected
    return result


def translation_terms(question,evidence):
    """A verified radiation term, scoped to source text; no engineering facts."""
    if not re.search(r'[\u4e00-\u9fff]',question):return {}
    result={}
    for item in evidence:
        text=item['content']
        if re.search(r'\bdecay(?:s|ed|ing)?\b',text,re.I) and re.search(r'radioactiv|nuclid|isotop|N-16',text,re.I):
            result[item['citation']]={'radioactive decay':'衰变（核素自身的过程）；不与信号衰减混用'}
    return result
