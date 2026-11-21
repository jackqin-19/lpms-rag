"""Literal dataset/validation scope cues, never new evidence or task routing."""
import re


REQUEST = re.compile(r'数据集|数据.{0,8}来源|样本.{0,8}来源|验证|实证|现场|\bdataset\b|\bdata source\b|\breal case\b|\bvalidat\w*\b', re.I)
DATA = re.compile(r'数据|样本|验证|试验|\bdata(?:set)?s?\b|\bvalidat\w*\b|\bexperiment\w*\b', re.I)
SCOPE = re.compile(r'工业|仿真|模拟|实验室|未来|后续|\bindustrial\b|\bsynthetic\b|\bsimulat\w*\b|\blaboratory\b|\bfuture work\b', re.I)
BENCH_QUESTION = re.compile(r'(?:哪种|何种|什么|怎样的|规模).{0,12}(?:试验台|试验平台|实验台)|(?:什么|哪种|何种)平台.{0,8}(?:模拟|试验|实验)|(?:试验台|试验平台|实验台).{0,12}(?:类型|规模)|'
                            r'\b(?:what (?:kind|type|scale) of|which)\s+(?:experimental )?test (?:bench|rig)\b', re.I)
SCALED_BENCH = re.compile(r'(?:缩比|缩尺).{0,10}(?:平台|试验台|实验台)|\b(?:scaled[- ]down|reduced[- ]scale|subscale)\s+(?:experimental )?test (?:bench|rig)\b', re.I)


def validation_scope(question, evidence):
    bench_question = BENCH_QUESTION.search(question)
    if not REQUEST.search(question) and not bench_question:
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
            relevant = (bench_question and SCALED_BENCH.search(sentence)) or (REQUEST.search(question) and DATA.search(sentence) and SCOPE.search(sentence))
            if (relevant and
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
    refs = set(re.findall(r'\[(E\d+)\]', answer))
    sources = '\n'.join(e['content'] for e in evidence if e['citation'] in refs)
    if (BENCH_QUESTION.search(question) and SCALED_BENCH.search(sources)
            and not re.search(r'缩比|缩尺|按比例缩小|scaled[- ]down|reduced[- ]scale|subscale|smaller[- ]scale|downscaled', answer, re.I)):
        return ['问题询问试验台类型，所引原文明确说明了试验台与设备的尺度关系。保留原文的范围限定并引用相应原段。']
    if not re.search(r'数据.{0,8}来源|数据集|样本.{0,8}来源|\bdataset\b|\bdata source\b|\breal case\b', question, re.I):
        return []
    industrial = re.search(r'\bindustrial (?:control )?(?:valves?|equipment|pumps?)\b|工业(?:控制)?(?:阀|设备|泵)', sources, re.I)
    if (industrial and DATA.search(sources) and DATA.search(answer)
            and not re.search(r'工业|\bindustrial\b', answer, re.I)):
        return ['数据来源回答遗漏引用原文的工业设备范围；按原句保留数据来自何种设备，核电现场验证若为未来工作须分别说明']
    return []
