"""Conservative textual checks, not a semantic proof or expert review."""
import re


def grounding_issues(answer, evidence):
    by_id = {e['citation']: e['content']+'\n'+e.get('location','')+'\n'+e.get('version','') for e in evidence}
    issues = []
    for paragraph in re.split(r'\n\s*\n', answer):
        refs = re.findall(r'\[(E\d+)\]', paragraph)
        if not refs:
            continue  # Citation presence is checked separately by the adapter.
        source = '\n'.join(by_id.get(ref, '') for ref in refs)
        text = re.sub(r'\[E\d+\]', '', paragraph)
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
