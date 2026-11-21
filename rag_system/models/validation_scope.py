"""Literal dataset/validation scope cues, never new evidence or task routing."""
import re


REQUEST = re.compile(r'数据集|数据.{0,8}来源|样本.{0,8}来源|验证|实证|现场|\bdataset\b|\bdata source\b|\breal case\b|\bvalidat\w*\b', re.I)
DATA = re.compile(r'数据|样本|验证|试验|\bdata(?:set)?s?\b|\bvalidat\w*\b|\bexperiment\w*\b', re.I)
SCOPE = re.compile(r'工业|仿真|模拟|实验室|未来|后续|\bindustrial\b|\bsynthetic\b|\bsimulat\w*\b|\blaboratory\b|\bfuture work\b', re.I)


def validation_scope(question, evidence):
    if not REQUEST.search(question):
        return {}
    result = {}
    for item in evidence:
        metadata = item.get('unit_metadata', {})
        if metadata.get('clause_incomplete') or metadata.get('source_incomplete'):
            continue
        sentences = re.split(r'(?<=[。！？])|(?<=[.!?])\s+(?=[A-Z])', item['content'])
        selected = []
        for sentence in sentences:
            sentence = sentence.strip()
            if (DATA.search(sentence) and SCOPE.search(sentence) and
                    sentence not in selected and sum(map(len, selected)) + len(sentence) <= 900):
                selected.append(sentence)
        if selected:
            result[item['citation']] = selected
    return result


def validation_scope_issues(answer, evidence, question):
    """A narrow omission check, not an inference of plant applicability.

    Only flag an explicit request for the real dataset's origin when the
    cited original explicitly identifies industrial equipment. Do not require
    every retrieved qualifier in unrelated method/quantity answers.
    """
    if not re.search(r'数据.{0,8}来源|数据集|样本.{0,8}来源|\bdataset\b|\bdata source\b|\breal case\b', question, re.I):
        return []
    refs = set(re.findall(r'\[(E\d+)\]', answer))
    sources = '\n'.join(e['content'] for e in evidence if e['citation'] in refs)
    industrial = re.search(r'\bindustrial (?:control )?(?:valves?|equipment|pumps?)\b|工业(?:控制)?(?:阀|设备|泵)', sources, re.I)
    if (industrial and DATA.search(sources) and DATA.search(answer)
            and not re.search(r'工业|\bindustrial\b', answer, re.I)):
        return ['数据来源回答遗漏引用原文的工业设备范围；按原句保留数据来自何种设备，核电现场验证若为未来工作须分别说明']
    return []
