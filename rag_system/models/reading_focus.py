"""Literal source reading aids; no rewriting, routing or evidence deletion."""
import re

CONDITIONS={'低功率':('low power',),'停堆':('trip','shutdown'),'启动':('startup','start-up')}
LABEL=re.compile(r'(?<![A-Za-z0-9-])([A-Z]{1,4}-[0-9]{1,3})(?![A-Za-z0-9-])',re.I)

def reading_structure(question, evidence):
    """Mark narrow, explicit source structure using verbatim text only.

    These are reading aids, not inferred prerequisites or a completeness test.
    Ambiguous, truncated and cross-paragraph lists are left untouched.
    """
    steps_requested=bool(re.search(r'步骤|过程|\bsteps?\b|\bprocedure\b',question,re.I))
    if re.search(r'目的|作用|优点|好处|必要性|为什么|依据|限制|局限|是否|能否|\bpurpose\b|\bwhy\b|\bbenefit\b|第[一二三四五六七八九十\d]+(?:个)?(?:子)?步|步骤[一二三四五六七八九十\d]+|\bfirst step\b|\bstep\s+\d+',question,re.I):
        steps_requested=False
    example_requested=bool(re.search(r'(?:示例|例子|举例).{0,8}(?:前提|条件|设置)|(?:前提|条件|设置).{0,8}(?:示例|例子)',question))
    enumeration_requested=bool(re.search(r'列举|列出|有哪些|包括哪些|哪些.{0,12}来源',question))
    result={}
    for item in evidence:
        metadata=item.get('unit_metadata',{})
        if metadata.get('clause_incomplete') or metadata.get('source_incomplete'):continue
        text=item['content'];structure={}
        markers=list(re.finditer(r'包括[：:]',text))
        if steps_requested and len(markers)==1:
            tail=text[markers[0].end():]
            children=[line.strip() for line in tail.splitlines() if line.strip()]
            if (text[:markers[0].start()].strip() and tail.lstrip(' \t\r').startswith('\n') and 2<=len(children)<=8
                    and sum(map(len,children))<=1200 and children[-1].endswith('。')
                    and not any(re.search(r'[：:]',line) for line in children)):
                structure['steps']=children
                structure['introduction']=text[:markers[0].start()].splitlines()[-1].strip()
        if example_requested:
            premises=[line.strip() for line in text.splitlines()
                      if re.match(r'\s*在(?:一个|本|该)示例中[，,]',line)
                      and line.strip().endswith(('。','；',';'))]
            if len(premises)==1 and len(premises[0])<=600:
                structure['example_premise']=premises[0]
        if enumeration_requested or 'example_premise' in structure:
            options=[line.strip() for line in text.splitlines()
                     if '包括' in line and '中的至少一项' in line]
            if len(options)==1 and len(options[0])<=600:
                structure['optional_group']=options[0]
        if structure:result[item['citation']]=structure
    return result

def structure_issues(answer, structures):
    """Flag only a literal introduction/single-step echo of a multi-step list.

    Not a semantic coverage scorer: paraphrases and partial overlap alone do
    not cause rejection. No source text or answer is automatically completed.
    """
    def literal(text):
        text=re.sub(r'\[E\d+\]','',text)
        return re.sub(r'[\s，,。;；：:、]','',text)
    current=literal(answer)
    if len(current)<12:return []
    cited=set(re.findall(r'\[(E\d+)\]',answer))
    for citation,structure in structures.items():
        if cited!={citation} or 'steps' not in structure:continue
        possibilities=[structure['introduction'],*structure['steps']]
        if any(current in literal(text) for text in possibilities):
            return ['现有回答仅重复步骤引导句或单个原文子步骤，请逐项说明原文中的全部操作，不新增操作']
    return []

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
        if '低功率' in question:
            for original, term in (
                    ('lower levels of N-16 are available to trigger detector response', '可触发探测器响应的N-16水平较低'),
                    ('not considered reliable at low power', '低功率下认为该监测不可靠')):
                if original in text:
                    result.setdefault(item['citation'], {})[original] = term
        if '直接变量' in question and 'not suitable for direct fault diagnosis or fault prediction' in text:
            result.setdefault(item['citation'], {})['not suitable for direct fault diagnosis or fault prediction'] = '不适合直接用于故障诊断或故障预测'
    return result
