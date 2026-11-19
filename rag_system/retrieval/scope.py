"""Parse explicit source/paragraph requests without rewriting the user question."""
from dataclasses import dataclass, field
import re
import unicodedata

PATENT = re.compile(r"(?<![A-Za-z0-9])CN\s*(\d(?:\s*\d){6,11})\s*([A-Z]\d?)(?![A-Za-z0-9])", re.I)
DOI = re.compile(r"(?<![A-Za-z0-9])10\.\d{4,9}/[-._;()/:A-Z0-9]+", re.I)
LOCATOR = re.compile(
    r"\[(?P<start>\d{4})\]\s*(?:至|到|[-–—~～])\s*\[(?P<end>\d{4})\]"
    r"|第\s*(?P<cstart>\d{1,4})\s*(?:至|到|[-–—~～])\s*(?P<cend>\d{1,4})\s*段"
    r"|\[(?P<single>\d{4})\]|第\s*(?P<chinese>\d{1,4})\s*段")


def normalized(text):
    return unicodedata.normalize("NFKC", text)


def mentions(text):
    text = normalized(text)
    hits = [("CN" + re.sub(r"\s+", "", match.group(1)) + match.group(2).upper(), match.start(), match.end())
            for match in PATENT.finditer(text)]
    for match in DOI.finditer(text):
        code = match.group().rstrip('.,;:').lower()
        while code.endswith(')') and code.count(')') > code.count('('):
            code = code[:-1]
        hits.append((code, match.start(), match.start()+len(code)))
    return sorted(hits, key=lambda item: item[1])


def patent_ids(text):
    return [code for code in document_ids(text) if code.startswith('CN')]


def document_ids(text):
    return list(dict.fromkeys(code for code, _, _ in mentions(text)))


def clause_ids(text):
    output = []
    for match in LOCATOR.finditer(normalized(text)):
        groups = match.groupdict()
        start = groups["start"] or groups["cstart"]
        if start is not None:
            left, right = int(start), int(groups["end"] or groups["cend"])
            if right < left or right-left >= 32:
                raise ValueError("段号范围应从小到大，每次最多指定32段")
            values = range(left, right+1)
        else:
            values = [int(groups["single"] or groups["chinese"])]
        output.extend(f"[{value:04d}]" for value in values)
    output = list(dict.fromkeys(output))
    if len(output) > 32:
        raise ValueError("每次最多指定32个说明书段号，请缩小范围")
    return output


@dataclass
class QueryScope:
    documents: list = field(default_factory=list)
    clauses: dict = field(default_factory=dict)
    segments: dict = field(default_factory=dict)
    unscoped_clauses: list = field(default_factory=list)
    ranking_question: str = ""


def parse_scope(question, titles=None):
    text = normalized(question)
    hits = mentions(text)
    # Only exact long registered titles resolve a source. A topic resemblance
    # must never silently filter out other literature.
    title_spans = []
    for title, code in (titles or {}).items():
        title = normalized(title)
        if len(title) < 20:
            continue
        left = text.lower().find(title.lower())
        if left >= 0 and not any(left < right and left+len(title) > start for _, start, right in hits):
            hits.append((code, left, left+len(title)))
            title_spans.append((left, left+len(title)))
    hits.sort(key=lambda item: item[1])
    ranking = text
    for left, right in sorted(title_spans, reverse=True):
        ranking = ranking[:left]+' '+ranking[right:]
    result = QueryScope(documents=list(dict.fromkeys(code for code, _, _ in hits)),
                        ranking_question=ranking.strip() or text)
    if not hits:
        result.unscoped_clauses = clause_ids(text)
        return result
    for index, (code, left, _) in enumerate(hits):
        right = hits[index+1][1] if index+1 < len(hits) else len(text)
        segment = text[left:right]
        result.segments[code] = result.segments.get(code, "") + segment
        result.clauses[code] = list(dict.fromkeys(result.clauses.get(code, []) + clause_ids(segment)))
    if len(result.documents) == 1:
        result.clauses[result.documents[0]] = clause_ids(text)
    elif len(hits) == len(result.documents) and result.clauses.get(hits[-1][0]):
        # "CN...B与CN...A的[0043]" shares the trailing locator. A separate
        # substantive question between IDs does not share that locator.
        connectors_only = all(re.fullmatch(r"[\s与和、及以,，]*", text[right:hits[index+1][1]])
                              for index, (_, _, right) in enumerate(hits[:-1]))
        if connectors_only:
            common = result.clauses[hits[-1][0]]
            result.clauses = {code: list(common) for code in result.documents}
    return result
