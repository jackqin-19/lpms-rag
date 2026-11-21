"""Conservative textual checks, not a semantic proof or expert review."""
import re


EXPANSION = re.compile(r'(?<![A-Za-z0-9])(?:\*\*)?([A-Z][A-Z0-9-]{1,11}s?)(?:\*\*)?\s*[（(]([^()（）\n]{4,100})[）)]')
STICKING_CRITERION_ISSUE = '请保留该卡滞判断的两个比较关系：逐项说明力矩信号与阈值的关系、阀位动作参数的取值，并保留时间条件'


def normalize_citations(answer):
    return re.sub(r'\[(E\d+(?:\s*[,，、]\s*E\d+)+)\]',
                  lambda match:''.join(f'[{ref}]' for ref in re.findall(r'E\d+',match[1])),answer)


def strip_unprovided_expansions(answer, evidence):
    """Delete only unprovided parenthetic expansions, keeping the source label.

    Do not invent a replacement or translate an unknown abbreviation. Other
    unsupported prose remains the reviewer's responsibility, not this check.
    """
    by_id = {e['citation']:e['content'] for e in evidence}
    def paragraph(match):
        text=match.group()
        source='\n'.join(by_id.get(ref,'') for ref in re.findall(r'\[(E\d+)\]',text))
        def replace(expansion):
            value=re.sub(r'\s+',' ',expansion.group(2)).strip().casefold()
            return expansion.group() if value in re.sub(r'\s+',' ',source).casefold() else expansion.group(1)
        return EXPANSION.sub(replace,text) if source else text
    return re.sub(r'[^\n]+(?:\n(?!\s*\n)[^\n]+)*',paragraph,answer)


def normalize_quantified_list(answer, evidence, question=''):
    """Move a shared qualifier above one simple same-source bullet list.

    This changes answer layout only, never source text or independent lists.
    Leave ambiguous/multi-source structures untouched for normal verification.
    """
    from rag_system.services.literal_answers import restore_optional_enumeration
    restored=restore_optional_enumeration(answer,evidence,question)
    if restored!=answer:return restored
    lines = answer.splitlines()
    listed=[line.strip() for line in lines if line.strip()]
    if len(listed)>=2:
        refs=[re.findall(r'\[(E\d+)\]',line) for line in listed]
        if all(len(ids)==1 and ids==refs[0] for ids in refs):
            source=next((e['content'] for e in evidence if e['citation']==refs[0][0]),'')
            optional=re.search(r'包括([^。]{5,600}?)中的至少一项',source)
            values=[re.sub(r'^\s*(?:[-*]|\d+[.、])\s*','',re.sub(r'\[E\d+\]','',line)).strip(' 。；;') for line in listed]
            remainder=optional[1] if optional else ''
            for value in sorted(values,key=len,reverse=True):
                if value:remainder=remainder.replace(value,'',1)
            remainder=re.sub(r'所述|上述|以下|以及|和|与|及|[、，\s]','',remainder)
            if optional and source.count('至少一项')==1 and not remainder and all(value and value in optional[1] for value in values):
                return '原文限定：以下信息中的至少一项。['+refs[0][0]+']\n'+answer
    indices = [i for i,line in enumerate(lines) if re.match(r'^\s*[-*] ',line)]
    if len(indices) < 2 or any(lines[i].strip() for i in range(indices[0],indices[-1]+1) if i not in indices):return answer
    refs = [re.findall(r'\[(E\d+)\]',lines[i]) for i in indices]
    if any(len(ids)!=1 or ids!=refs[0] for ids in refs):return answer
    source = next((e['content'] for e in evidence if e['citation']==refs[0][0]),'')
    if source.count('至少一项')!=1 or not re.search(r'包括[^。]+至少一项',source):return answer
    if any('至少一项' in lines[i] for i in indices[:-1]) or '中的至少一项' not in lines[indices[-1]]:return answer
    lead = '\n'.join(lines[:indices[0]])
    if '至少一项' in lead or not re.search(r'包括|来源',lead):return answer
    lines[indices[-1]] = lines[indices[-1]].replace('中的至少一项','',1)
    lines.insert(indices[0], '以下各项为同一组可选来源，要求为其中至少一项：')
    return '\n'.join(lines)


def grounding_issues(answer, evidence, question=''):
    by_id = {e['citation']: e['content']+'\n'+e.get('location','')+'\n'+e.get('version','') for e in evidence}
    issues = []
    # Only identical adjacent cited wording from a single known document.
    # Similar meanings, different conditions, cross-source comparisons and
    # explicit passage comparisons must never be collapsed by this check.
    document_ids_for_check = {e.get('doc_id') for e in evidence}
    if (len(document_ids_for_check) == 1 and None not in document_ids_for_check
            and not re.search(r'比较|对比|分别|差异|区别|compare|difference', question, re.I)):
        previous = ''
        for sentence in re.split(r'[。；;\n]', answer):
            text = re.sub(r'\[E\d+\]', '', sentence).strip()
            if re.search(r'\[E\d+\]', sentence) and text:
                if text == previous:
                    issues.append('相邻结论逐字重复，请依据原文只回答一次，不按相似段落重复列举')
                    break
                previous = text
            elif text:
                previous = ''
    from rag_system.retrieval.scope import document_ids, mentions, normalized
    known=set(document_ids(question))
    for item in evidence:
        known.update(document_ids(item.get('version','')+' '+item.get('title','')+' '+item['content']))
    if set(document_ids(answer))-known:
        issues.append('回答出现本轮问题和原文均未包含的文献编号，请逐字使用已有资料编号')
    for paragraph in re.split(r'\n\s*\n', answer):
        refs = re.findall(r'\[(E\d+)\]', paragraph)
        if not refs:
            continue  # Citation presence is checked separately by the adapter.
        source = '\n'.join(by_id.get(ref, '') for ref in refs)
        text = re.sub(r'\[E\d+\]', '', paragraph)
        for expansion in EXPANSION.finditer(text):
            value = re.sub(r'\s+', ' ', expansion.group(2)).strip().casefold()
            if value not in re.sub(r'\s+', ' ', source).casefold():
                issues.append('缩略词展开未出现在引用原文中')
        if re.search(r'判断条件|还要求哪些条件|需要哪些条件|全部条件|判断依据|卡滞判断|卡滞.*依据',question) and re.search(r'时间阈值内[^。]*且',source):
            if not re.search(r'时间|时限|时段|期限',answer):
                issues.append('条件回答遗漏了引用原文的时间限制')
        if ('中的至少一项' in source and (len(refs)>1 or re.search(r'、|以及|(?m:^\s*[-*] )',text))
                and not re.search(r'至少|任一|任选|可选',text)):
            issues.append('列举信息来源时遗漏原文的至少一项限定，不能把可选来源写成全部必须具备')
        # Negated claims can correctly say a document does not establish a
        # quantity; do not treat that as an assertion of a new numeric fact.
        if not re.search(r'未(?:提供|说明|规定)|不能|无法|不代表|不一定|并非', text):
            # A sentence-final period is punctuation, not a decimal suffix.
            # Still forbid matching only the integer part of a decimal.
            pattern = r'(?<![A-Za-z0-9.])\d+(?:\.\d+)?(?:\s*[%％])?(?!\d|\.\d)'
            def canonical(value):
                return re.sub(r'\s','',value).replace('％','%').lstrip('0') or '0'
            # Alphanumeric labels such as GSI-23 and N-16 are identifiers,
            # not newly asserted numerical limits. Never strip bare numbers.
            numeric_text=re.sub(r'(?<![A-Za-z0-9_.-])[A-Za-z][A-Za-z0-9]*(?:[-_][A-Za-z0-9]+)+(?![A-Za-z0-9_-]|\.\d)','',text)
            values = re.findall(pattern, numeric_text)
            source_values = {canonical(value) for value in re.findall(pattern, source)}
            for value in values:
                if canonical(value) not in source_values:
                    issues.append('出现引用原文未包含的数值')
                    break
        # Newly added quantified possibilities and newly invented reasons are
        # risky even when they sound plausible. Prefer the original evidence.
        for clause in re.split(r'[。；\n]', text):
            if re.search(r'可能(?:有|存在|包含).{0,8}(?:多个|多种|唯一)|分别对应.{0,20}(?:方式|机制|定义)', clause):
                phrase = re.search(r'(?:多个|多种|唯一|方式|机制|定义)', clause)
                if phrase and phrase[0] not in source:
                    issues.append('新增数量推断或原因未在引用原文中找到对应表述')
            if re.search(r'\d', clause) and '可能' in source and re.search(r'只有|均为|全部|所有', clause):
                if not re.search(r'可能|例如|示例|如果|假设|不能|并非|未|不', clause):
                    issues.append('数值描述可能丢失原文限定条件')
    # Narrow translation/scope checks use the actual local citation, rather
    # than letting a different source elsewhere in a paragraph supply it.
    from rag_system.services.reference_review import claim_spans
    for claim in claim_spans(answer):
        refs=re.findall(r'E\d+',answer[claim['start']:claim['end']])
        cited_items = [item for item in evidence if item['citation'] in refs]
        # An earlier source number can never cover a later, standalone causal
        # assertion. Keep statements about missing evidence as ordinary gaps.
        paragraphs = re.split(r'\n\s*\n', claim['text'])
        for paragraph in (paragraphs[:-1] if refs else paragraphs):
            for sentence in re.split(r'[。！？]|(?<=[.!?])\s+', paragraph):
                if sentence.rstrip().endswith(('：', ':', '？', '?')):
                    continue
                if (re.search(r'原因(?:是|在于)|导致|因而|因此|根因|\b(?:because|therefore|caused by|root cause)\b', sentence, re.I)
                        and not re.search(r'未(?:说明|提供|给出|证实)|(?:无法|难以|不能)(?:确定|判断|据此|说明|推断)|'
                                          r'\b(?:insufficient evidence|cannot (?:determine|infer)|not (?:specified|established))\b', sentence, re.I)):
                    issues.append('另起的原因解释没有对应引用，请标出直接支持该解释的原段；资料未给原因时说明缺口')
        for quote in re.finditer(r'(?:原文|文献)[^。\n“"]{0,16}(?:指出|写道|提到|记载|表述)[：:，,]?\s*[“"]([^”"\n]{8,})[”"]', claim['text']):
            literal = re.sub(r'\s+', '', quote[1])
            if not any(literal in re.sub(r'\s+', '', item['content']) for item in cited_items):
                issues.append('逐字引文未出现在这句话所引的原文中，请核对引文和编号')
        # A direct attribution such as "CN…B指出" can be checked without
        # guessing whether a paraphrase and the source mean the same thing.
        for code, _, end in mentions(claim['text']):
            if not re.match(r'\s*(?:中(?:明确)?|明确)?(?:指出|记载|提出|报告|规定|写道|reports\b|states\b)', normalized(claim['text'])[end:], re.I):
                continue
            identified = set()
            for item in cited_items:
                identified.update(document_ids(' '.join([item.get('version', ''), item.get('title', ''),
                                                         (item.get('source_metadata') or {}).get('code', '')])))
                identified.update(document_ids(item['content']))
            if refs and code in known and code not in identified:
                issues.append(f'{code}的表述与本句引用的资料编号不一致，请分别列出各来源的结论')
        source='\n'.join(by_id.get(ref,'') for ref in refs)
        text=claim['text']
        if (re.search(r'直接变量', question) and re.search(r'直接变量', text)
                and re.search(r'不能|无法|不宜|不适[合用]', text)
                and re.search(r'indirect variable[^.]{0,180}cannot accurately predict', source, re.I)
                and not re.search(r'\bdirect variables?(?:(?![.!?]\s+[A-Z]).){0,160}?(?:not suitable|cannot)|power signal cannot', source, re.I | re.S)):
            issues.append('该原段的不能准确预测针对间接变量；请核对直接变量的限制和允许用途分别由哪一段说明')
        # A comparison may name both variables while omitting the predicates
        # that actually define the decision. Check the locally cited block.
        if (re.search(r'卡滞.{0,15}(?:判断|判定|依据|条件)|(?:判断|判定).{0,10}卡滞', question)
                and '卡滞' in text and '力矩' in source and '动作参数为零' in source
                and re.search(r'力矩信号达到.{0,3}力矩阈值', source)):
            zero = re.search(r'(?:为|等于|等於|是|=|＝)\s*(?:零|0)|零值', text)
            reaches = re.search(r'(?:达到|达到了|到达|达到或超过|触及|达|≥|>=).{0,6}(?:门限|阈值)', text)
            if not zero or not reaches:
                issues.append(STICKING_CRITERION_ISSUE)
        scope_note='请按原文陈述无需进一步行动的对象和范围，不作超出原文的范围概括'
        if re.search(r'will continue|仍将继续|继续开展',source,re.I):
            scope_note='请按原文分别陈述无需进一步行动的对象和范围，以及继续分析的对象和范围；两者不能合并'
        if re.search(r'no further action[\s\S]*analys',source,re.I):
            for statement in re.finditer(r'分析不再需要|不再需要[^。]{0,30}分析',text):
                prefix=text[max(0,statement.start()-20):statement.start()]
                if not re.search(r'(?:不|未|并非)(?:能|足以)?(?:表示|意味着|代表|说明|证明|认定)\s*$',prefix):
                    issues.append(scope_note)
            for statement in re.finditer(r'(?:no (?:longer )?need|eliminates? the need)[^.]{0,80}(?:perform|conduct|carry out)[^.]{0,80}analys',text,re.I):
                prefix=text[max(0,statement.start()-20):statement.start()]
                if not re.search(r'\b(?:not|never|cannot)\s*$',prefix,re.I):
                    issues.append(scope_note)
        if (re.search(r'N[- ]?16',text,re.I) and re.search(r'lower levels',source,re.I)
                and re.search(r'not considered reliable',source,re.I)
                and re.search(r'(?:不足以|无法|不能|难以|难于|很难)(?:有效|可靠|正常)?触发|cannot (?:trigger|activate)|unable to trigger',text,re.I)
                and not re.search(r'不能(?:说明|表示|据此)|不代表|不意味着|并非|未说明|不等于',text)):
            issues.append('低功率项只陈述原文事实：N-16水平较低，监测不可靠。其他工况单独依据对应原句陈述，保持简短')
        if re.search(r'N[- ]?16',text,re.I) and re.search(r'低功率.{0,8}(?:或|和|及).{0,8}(?:停堆|跳闸)[^。；\n]{0,60}(?:因为|由于|原因|不足|水平)',text):
            if re.search(r'not considered reliable at low power',source,re.I):
                issues.append('低功率与停堆是不同条件，请分别按对应原句解释，不能共用低功率原因')
        if re.search(r'校准(?:失效|失败)|calibration (?:fails|failed)',text,re.I) and not re.search(r'校准(?:失效|失败)|calibration (?:fails|failed)',source,re.I):
            issues.append('引用原文未说明校准失效，不要将监测指示可能不可靠扩大为校准失效')
        if re.search(r'N[- ]?16',text,re.I) and re.search(r'衰变|衰减|decay',text,re.I) and not re.search(r'decay|衰变|衰减',source,re.I):
            issues.append('所引原段未包含N-16衰变说明，请核对实际支持该句的引用')
        for clause in re.split(r'[。；;\n]',text):
            if re.search(r'风险(?:已经|已|均已|全部已)(?:得到处理|消除|解决)',clause) and not re.search(r'未|不|并非|是否|吗',clause):
                if not re.search(r'风险[^。]{0,20}(?:已消除|已经解决|已解决|得到处理)|risk[^.]{0,60}(?:eliminat|resolv|address)',source,re.I):
                    issues.append('引用原文未明确说明风险已经消除或解决，请保留原文的行动与分析范围')
    return list(dict.fromkeys(issues))
