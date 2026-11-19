"""Conservative textual checks, not a semantic proof or expert review."""
import re


def normalize_quantified_list(answer, evidence):
    """Move a shared qualifier above one simple same-source bullet list.

    This changes answer layout only, never source text or independent lists.
    Leave ambiguous/multi-source structures untouched for normal verification.
    """
    lines = answer.splitlines()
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
    original_texts = [re.sub(r'\s+','',e['content']) for e in evidence]
    for quote in re.finditer(r'(?:原文|文献)[^。\n“"]{0,16}(?:指出|写道|提到|记载|表述)[：:，,]?\s*[“"]([^”"\n]{8,})[”"]',answer):
        if not any(re.sub(r'\s+','',quote.group(1)) in source for source in original_texts):
            issues.append('声称逐字引文的文字未出现在本轮原文中')
    for paragraph in re.split(r'\n\s*\n', answer):
        refs = re.findall(r'\[(E\d+)\]', paragraph)
        if not refs:
            continue  # Citation presence is checked separately by the adapter.
        source = '\n'.join(by_id.get(ref, '') for ref in refs)
        text = re.sub(r'\[E\d+\]', '', paragraph)
        if re.search(r'判断条件|还要求哪些条件|需要哪些条件|全部条件',question) and re.search(r'时间阈值内[^。]*且',source):
            if not re.search(r'时间|时限|时段|期限',answer):
                issues.append('条件回答遗漏了引用原文的时间限制')
        # Negated claims can correctly say a document does not establish a
        # quantity; do not treat that as an assertion of a new numeric fact.
        if not re.search(r'未(?:提供|说明|规定)|不能|无法|不代表|不一定|并非', text):
            pattern = r'(?<![A-Za-z0-9.])\d+(?:\.\d+)?(?:\s*[%％])?(?![\d.])'
            def canonical(value):
                return re.sub(r'\s','',value).replace('％','%').lstrip('0') or '0'
            values = re.findall(pattern, text)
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
    return list(dict.fromkeys(issues))
