"""Assemble numbered patent paragraphs before chunking, preserving page spans.

This adapter only recognises the description footer and [NNNN] numbering.
It does not infer missing sentences, OCR figures, or resolve engineering claims.
"""
import hashlib
import re

FOOTER = re.compile(r"\n说[\s　]*明[\s　]*书\s*\d+/\d+\s*页")
MARKER = re.compile(r"\[(\d{4})\]")
HEADINGS = re.compile(r"(?:^|\n)(技术领域|背景技术|发明内容|附图说明|具体实施方式)\s*(?=\n|$)")


def description_body(text):
    footer = FOOTER.search(text)
    return text[:footer.start()] if footer else None


def patent_paragraphs(pages):
    """Return one logical paragraph per record, joining only consecutive pages.

    Every fragment is checked against its page text after whitespace removal.
    Leading fragments without a preceding marker stay visible and incomplete.
    """
    records, current, heading, previous_page = [], None, "说明书", None
    for page in pages:
        number, text = page["pdf_page"], page["text"]
        body = description_body(text)
        if body is None:
            raise ValueError("编号段落适配器只接受有说明书页脚的页面")
        if previous_page is not None and number != previous_page + 1:
            if current:
                current["source_incomplete"] = True
            current = None
        markers = list(MARKER.finditer(body))
        fragments = [(None, 0, markers[0].start() if markers else len(body))]
        fragments.extend((f'[{match.group(1)}]', match.end(),
                          markers[i+1].start() if i+1 < len(markers) else len(body))
                         for i, match in enumerate(markers))
        for clause, left, right in fragments:
            raw = body[left:right]
            hits = list(HEADINGS.finditer(raw))
            content = re.sub(r"\s*\n\s*", "", HEADINGS.sub("\n", raw)).strip()
            if clause is not None:
                current = {"clause": clause, "heading": heading, "content": "", "source_spans": [],
                           "source_incomplete": False}
                records.append(current)
            if content:
                if re.sub(r"\s+", "", content) not in re.sub(r"\s+", "", text):
                    raise ValueError("段落片段与原文不匹配，停止处理")
                if current is None:
                    current = {"clause": "", "heading": heading, "content": "", "source_spans": [],
                               "source_incomplete": True}
                    records.append(current)
                start = len(current["content"])
                current["content"] += content
                current["source_spans"].append({"pdf_page": number, "start": start,
                    "end": len(current["content"]), "content_sha256": hashlib.sha256(content.encode()).hexdigest()})
            if hits:
                heading = hits[-1].group(1)
        previous_page = number
    records = [record for record in records if record["content"]]
    if records and not re.search(r"[。！？.!?；;：:]$", records[-1]["content"]):
        records[-1]["source_incomplete"] = True
    return records


def paragraph_units(records, max_chars=600):
    # Import here so the ordinary splitter remains usable without the adapter.
    from rag_system.documents.chunker import _pieces
    output = []
    for index, record in enumerate(records):
        pages = list(dict.fromkeys(span["pdf_page"] for span in record["source_spans"]))
        for left, right, content in _pieces(record["content"], max_chars):
            spans = []
            for span in record["source_spans"]:
                start, end = max(left, span["start"]), min(right, span["end"])
                if start < end:
                    fragment = record["content"][start:end]
                    spans.append({"pdf_page": span["pdf_page"], "start": start-left, "end": end-left,
                                  "content_sha256": hashlib.sha256(fragment.encode()).hexdigest()})
            part_pages = list(dict.fromkeys(span["pdf_page"] for span in spans))
            location = "PDF第" + "、".join(map(str, part_pages)) + "页 · 说明书" + (record["clause"] or "未编号续文")
            output.append({"content": content, "heading": record["heading"], "location": location,
                "metadata": {"heading": record["heading"], "clause": record["clause"],
                    "parent_id": f"paragraph-{pages[0]}-{index}-{record['clause']}",
                    "pdf_page": part_pages[0], "pdf_pages": part_pages, "source_spans": spans,
                    "source_incomplete": record["source_incomplete"], "entity_type": "numbered_paragraph",
                    "content_sha256": hashlib.sha256(content.encode()).hexdigest()}})
    return output
