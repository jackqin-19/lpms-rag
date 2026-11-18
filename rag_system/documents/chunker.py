"""Split within structural units, recording parent, order and exact source spans."""
import hashlib
import re
from dataclasses import replace
from itertools import groupby

HEADING = re.compile(r"^(?:#{1,6}\s+(.+)|((?:\d+\.)*\d+\s+\S.{0,100}|第[一二三四五六七八九十百\d]+[章节条].{0,80}))$")


def _pieces(text, limit):
    start = 0
    while start < len(text):
        end = min(start + limit, len(text))
        if end < len(text):
            boundaries = list(re.finditer(r"[。！？；\n]", text[start + limit // 2:end]))
            if boundaries:
                end = start + limit // 2 + boundaries[-1].end()
        yield start, end, text[start:end]
        start = end


def _split_regular(parsed, title, max_chars=600):
    result, heading, parent = [], title, "intro"
    for section_index, section in enumerate(parsed.sections):
        previous_parent = parent
        text = section.text.replace("\r\n", "\n").replace("\r", "\n")
        pending, offsets = [], []
        cursor = 0

        def flush():
            if not pending:
                return
            content = "\n".join(pending)
            origin_start = offsets[0]
            for left, right, piece in _pieces(content, max_chars):
                start_line = text[:origin_start + left].count("\n") + 1
                end_line = text[:origin_start + max(left, right - 1)].count("\n") + 1
                result.append({"content": piece, "heading": heading,
                    "location": f"{section.label} · 提取文本行{start_line}–{end_line}",
                    "metadata": {"heading": heading, "parent_id": parent,
                        "pdf_page": section.pdf_page, "entity_type": section.kind,
                        "source_block": section_index, "start_line": start_line, "end_line": end_line,
                        "content_sha256": hashlib.sha256(piece.encode()).hexdigest(),
                        "relations": [], "attachments": []}})
            pending.clear()
            offsets.clear()

        if section.kind == "table":
            parent = f"table-{section_index}"
        for line in text.splitlines(keepends=True):
            clean = line.rstrip("\n")
            match = HEADING.match(clean.strip()) if section.kind != "table" else None
            if match:
                flush()
                heading = (match.group(1) or match.group(2)).strip()
                parent = f"section-{section_index}-{cursor}"
            elif clean.strip():
                pending.append(clean)
                offsets.append(cursor)
            elif pending:
                # Preserve paragraph breaks inside the section instead of treating
                # every PDF blank line as an independent engineering statement.
                pending.append("")
                offsets.append(cursor)
            cursor += len(line)
        flush()
        if section.kind == "table":
            parent = previous_parent
    if len(result) > 10000:
        raise ValueError("单文件知识单元超过10000个，请按章节拆分资料")
    for index, unit in enumerate(result):
        unit["metadata"]["sequence"] = index
    return result


def split_document(parsed, title, max_chars=600):
    from rag_system.documents.paragraphs import description_body, patent_paragraphs, paragraph_units
    result = []
    for numbered, sections in groupby(parsed.sections, key=lambda section:
            section.pdf_page is not None and description_body(section.text) is not None):
        sections = list(sections)
        if numbered:
            records = patent_paragraphs([{"pdf_page": section.pdf_page, "text": section.text} for section in sections])
            result.extend(paragraph_units(records, max_chars))
        else:
            result.extend(_split_regular(replace(parsed, sections=sections), title, max_chars))
    if not result:
        raise ValueError("没有提取到可使用正文")
    if len(result) > 10000:
        raise ValueError("单文件知识单元超过10000个，请按章节拆分资料")
    for index, unit in enumerate(result):
        unit["metadata"]["sequence"] = index
    return result
