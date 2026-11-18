"""Lightweight parsers; unsupported layouts are reported rather than silently accepted."""
from dataclasses import dataclass, field
import io
from pathlib import Path


@dataclass
class Section:
    label: str
    text: str
    pdf_page: int | None = None
    kind: str = "text"


@dataclass
class ParsedDocument:
    sections: list[Section]
    parser: str
    warnings: list[str] = field(default_factory=list)


def parse_document(filename, raw):
    suffix = Path(filename).suffix.lower()
    if suffix in (".txt", ".md"):
        return ParsedDocument([Section("文本", raw.decode("utf-8-sig"))], "utf8-text")
    if suffix == ".pdf":
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(raw))
        sections, missing = [], []
        for number, page in enumerate(reader.pages, 1):
            text = page.extract_text() or ""
            sections.append(Section(f"PDF第{number}页", text, number))
            if not text.strip():
                missing.append(number)
        if len(missing) == len(sections):
            raise ValueError("PDF没有文字层，当前解析器不含OCR；请先OCR或人工整理，不能直接发布空白内容")
        warnings = ["PDF为文字层提取；阅读顺序、表格、公式和图片需对照原件核对"]
        if missing:
            warnings.append("以下PDF页没有提取到文字，可能为扫描页或图页：" + "、".join(map(str, missing)))
        return ParsedDocument(sections, "pypdf-text", warnings)
    if suffix == ".docx":
        from docx import Document
        from docx.table import Table
        document = Document(io.BytesIO(raw))
        sections, has_tables = [], False
        for index, block in enumerate(document.iter_inner_content(), 1):
            if isinstance(block, Table):
                has_tables = True
                rows = [[cell.text.replace("\n", " / ").replace("|", "\\|") for cell in row.cells] for row in block.rows]
                text = "\n".join(" | ".join(row) for row in rows)
                sections.append(Section(f"Word第{index}个正文块（表格）", text, kind="table"))
            else:
                text = block.text
                if block.style and block.style.name.startswith("Heading"):
                    text = "## " + text
                sections.append(Section(f"Word第{index}个正文块", text))
        warnings = ["Word页码无法从正文流确定；图片、页眉页脚、文本框未自动提取"]
        if has_tables:
            warnings.append("Word表格已按行保留；合并单元格、表头及表格适用条件需人工核对")
        return ParsedDocument(sections, "python-docx-blocks", warnings)
    raise ValueError("支持UTF-8 TXT、Markdown、文字PDF及DOCX；扫描件需另行OCR")
