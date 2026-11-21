"""Conservative answer layout and partial recovery, never a support proof."""
import re

from rag_system.retrieval.question_parts import explicit_question_parts
from rag_system.retrieval.selection import text_key
from rag_system.services.grounding import grounding_issues


COMPARISON = r'比较|对比|区别|差异|分别|\bcompare|\bdifference|\beach\b'
SHARED = r'至少|以下|上述|前者|后者|除非|仅当|仅适用|只适用|仅在|只在|前提|中的一项|at least|following|unless|provided that|only applies|subject to'


def compact_repeated_claims(answer, evidence, question):
    """Remove exact repeated wording only; retain the first citation unchanged."""
    if (re.search(COMPARISON, question, re.I) or explicit_question_parts(question)
            or re.search(SHARED, answer, re.I) or re.search(r'[“”"`]|(?m:^\s*[-*#]|^\s*\d+[.)、])', answer)):
        return answer, 0
    by_id = {e['citation']: e.get('doc_id') for e in evidence}
    seen, deleted, cursor = set(), [], 0
    previous_claims=[]
    originals={e['citation']:e['content'] for e in evidence}
    def literal(text):return re.sub(r'\s+|所述|上述','',text)
    for match in re.finditer(r'\[E\d+\](?:[ \t]*\[E\d+\])*', answer):
        wording=answer[cursor:match.start()].strip(' \t\r\n。.;；')
        key = text_key(wording)
        references=re.findall(r'E\d+', match.group())
        sources = {by_id.get(ref) for ref in references}
        if len(key) >= 4 and len(sources) == 1 and None not in sources:
            identity = (key, next(iter(sources)))
            # A question-label followed by an already quoted literal operation
            # adds no new fact. Do not collapse semantic similarity or scope.
            labelled=re.fullmatch(r'([^。；;\n]{2,60}?(?:关系|方法|步骤|操作))(?:是|为|在于)(.+)',wording)
            contained=False
            if labelled and len(references)==1 and literal(labelled[1]) in literal(question):
                tail=literal(labelled[2]);lead=labelled[1]
                if (len(tail)>=20 and not re.search(r'条件|如果|除非|仅|只|前提|例如|示例|不能|不是|并非|不代表',lead)
                        and tail in literal(originals.get(references[0],''))):
                    contained=any(refs==references and tail in old for old,refs in previous_claims)
            if identity in seen or contained:
                deleted.append((cursor, match.end()))
            else:previous_claims.append((literal(wording),references))
            seen.add(identity)
        cursor = match.end()
    for left, right in reversed(deleted):
        answer = answer[:left] + answer[right:]
    return answer, len(deleted)


def recover_independent_blocks(answer, evidence, question):
    """Keep unchanged complete blocks after failed repair, with an explicit gap.

    Shared headers, lists, comparisons and dependent prose are deliberately not
    recoverable. Passing textual checks does not establish semantic support.
    """
    if re.search(COMPARISON, question, re.I) or re.search(SHARED, answer, re.I):
        return None
    blocks = [line.strip() for line in answer.splitlines() if line.strip()]
    if not 2 <= len(blocks) <= 12:
        return None
    # A cited condition-only header can govern later lines. Never delete it
    # while retaining conclusions that would then lose their shared scope.
    if re.search(r'(?:^|\n)[^\n。]{1,45}(?:条件下|工况下|期间|时|之后|以后|后|下)\s*(?:\[E\d+\])+[。.;；]?(?:\n|$)', answer):
        return None
    by_id = {e['citation']: e for e in evidence}
    kept, omitted, unresolved = [], 0, set()
    for block in blocks:
        refs = set(re.findall(r'\[(E\d+)\]', block))
        if (not refs or not refs <= by_id.keys() or
                re.search(r'^[\s]*[-*#]|^\d+[.)、]|[“”"`]', block) or
                re.match(r'因此|所以|此外|其中|其|这|该|同样|相反|相比之下|上述|前者|后者|(?:this|these|it|also|therefore|however|at|under|when|if)\b', block, re.I) or
                not re.search(r'(?:\[E\d+\][。.;；!！]?|[。.!！])$', block)):
            return None
        sources = [by_id[ref] for ref in refs]
        incomplete = any(e.get('unit_metadata', {}).get('clause_incomplete') or
                         e.get('unit_metadata', {}).get('source_incomplete') for e in sources)
        if incomplete or grounding_issues(block, sources, question):
            omitted += 1
            unresolved.update(refs)
        else:
            kept.append(block)
    if not kept or not omitted:
        return None
    text = '\n'.join(kept)
    if grounding_issues(text, evidence, question):
        return None
    references = sorted(unresolved, key=lambda value: int(value[1:]))
    gap = ('未完成部分：其余解释未能可靠生成，本次未采用；对应原文见' +
           ''.join('['+ref+']' for ref in references) + '。上文仅保留部分回答。')
    if not re.search(r'[\u4e00-\u9fff]', question):
        gap = ('Incomplete answer: the remaining explanation was not retained. Review the original passage(s) ' +
               ''.join('['+ref+']' for ref in references) + '. Only part of the answer is provided above.')
    return text+'\n\n'+gap, {'used': True, 'retained_blocks': len(kept), 'omitted_blocks': omitted,
        'unresolved_references': references, 'retained_text_chars': len(text), 'semantic_support_proven': False}
