"""Local original-text checks and literal attachment labels; no model calls."""
from html.parser import HTMLParser
from itertools import groupby
from pathlib import Path
import re
import unicodedata
import xml.etree.ElementTree as ET

from rag_system.documents.paragraphs import description_body, patent_paragraphs


def compact(text):
    return re.sub(r'\s+', '', text)


class VisibleHTML(HTMLParser):
    def __init__(self):
        super().__init__(); self.parts = []; self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in ('script', 'style'): self.hidden += 1

    def handle_endtag(self, tag):
        if tag in ('script', 'style'): self.hidden = max(0, self.hidden-1)

    def handle_data(self, data):
        if not self.hidden: self.parts.append(data)


def attachment_mentions(text):
    """Literal labels, not assertions that referenced figures were verified."""
    found = []
    for match in re.finditer(r'(图|表|式)\s*[（(]?\s*(\d{1,3})([a-z]?)\s*[）)]?|\b(Fig(?:ure)?\.?|Table|Equation)\s+(\d{1,3})([a-z]?)', text, re.I):
        kind = match[1] or {'table': '表', 'equation': '式'}.get(match[4].lower(), '图')
        number = match[2] or match[5]
        suffix = match[3] or match[6] or ''
        key = kind+number+suffix.lower()
        if key not in found: found.append(key)
    return found


class SourceIndex:
    def __init__(self, path):
        self.path = Path(path)
        self.pages, self.clauses, self.xml_nodes, self.labels = {}, {}, {}, {}
        self.xml_paragraphs = []
        suffix = self.path.suffix.lower()
        if suffix == '.pdf':
            from pypdf import PdfReader
            reader = PdfReader(self.path)
            self.pages = {i: page.extract_text() or '' for i, page in enumerate(reader.pages, 1)}
            for is_description, group in groupby(self.pages.items(), key=lambda pair: description_body(pair[1]) is not None):
                if is_description:
                    records = patent_paragraphs([{'pdf_page': n, 'text': text} for n, text in group])
                    for record in records:
                        if record['clause']: self.clauses[record['clause']] = record
            # Only isolated figure/table captions on a line. Inline mentions
            # and equations cannot establish an attachment's actual location.
            for page, text in self.pages.items():
                for match in re.finditer(r'(?m)^\s*(图|表)\s*(\d{1,3})([a-z]?)\s*$', text):
                    key = match[1]+match[2]+match[3].lower()
                    self.labels.setdefault(key, []).append({'pdf_page': page, 'label': key, 'kind': 'source_page'})
                for match in re.finditer(r'[（(]\s*(\d{1,3})\s*[)）](?=\s*(?:\n|$))', text):
                    preceding = text[max(0, match.start()-180):match.start()]
                    # A number alone is not an equation. Require an adjacent
                    # mathematical expression; keep it a locator candidate.
                    if re.search(r'[=＝∑Σ√]', preceding):
                        key = '式'+match[1]
                        self.labels.setdefault(key, []).append({'pdf_page': page, 'label': key, 'kind': 'equation_number_candidate'})
            self.text = '\n'.join(self.pages.values())
        elif suffix == '.xml':
            root = ET.parse(self.path).getroot()
            self.text = ' '.join(root.itertext())
            self.xml_nodes = {node.get('id'): ' '.join(node.itertext()) for node in root.iter() if node.get('id')}
            def walk(node, path):
                if node.tag.split('}')[-1] == 'p' and '/body' in path:
                    self.xml_paragraphs.append((path, ' '.join(node.itertext())))
                counts = {}
                for child in node:
                    tag = child.tag.split('}')[-1]; counts[tag] = counts.get(tag, 0)+1
                    walk(child, path+'/'+tag+'['+str(counts[tag])+']')
            walk(root, '/'+root.tag.split('}')[-1])
            for node in root.iter():
                tag = node.tag.split('}')[-1]
                if tag not in ('fig', 'table-wrap'): continue
                label = next((child for child in node if child.tag.split('}')[-1] == 'label'), None)
                if label is not None and node.get('id'):
                    mentions = attachment_mentions(''.join(label.itertext()))
                    for key in mentions:
                        self.labels.setdefault(key, []).append({'xml_id': node.get('id'), 'label': key, 'kind': 'source_xml_node'})
        elif suffix in ('.html', '.htm'):
            html = VisibleHTML(); html.feed(self.path.read_text(encoding='utf-8-sig'))
            self.text = ' '.join(html.parts)
        elif suffix in ('.txt', '.md'):
            self.text = self.path.read_text(encoding='utf-8-sig')
        elif suffix == '.docx':
            from rag_system.documents.parser import parse_document
            parsed = parse_document(self.path.name, self.path.read_bytes())
            self.text = '\n'.join(section.text for section in parsed.sections)
        else:
            raise ValueError('不支持的原件格式：'+suffix)
        self.normalized = compact(self.text)

    def check(self, content, metadata):
        if metadata.get('entity_type') == 'translation_auxiliary':
            return {'status': 'translation_not_original', 'locator_verified': False}
        pages = metadata.get('pdf_pages') or ([metadata['pdf_page']] if metadata.get('pdf_page') else [])
        bad_pages = [page for page in pages if page not in self.pages]
        if bad_pages: return {'status': 'invalid_page', 'locator_verified': False}
        clause = metadata.get('clause')
        if clause:
            record = self.clauses.get(clause)
            if record is None: return {'status': 'clause_not_located', 'locator_verified': False}
            actual_pages = {span['pdf_page'] for span in record['source_spans']}
            page_match = bool(pages) and set(pages) <= actual_pages
            texts, kind = [record['content']], 'numbered_paragraph'
        elif pages:
            texts, kind, page_match = ['\n'.join(self.pages[page] for page in pages)], 'pdf_page', True
        else:
            parent = metadata.get('parent_id')
            node = self.xml_nodes.get(parent)
            texts, kind, page_match = [node if node is not None else self.text], 'xml_id' if node else 'whole_original', bool(node)
        needle = compact(content)
        exact = any(needle and needle in compact(text) for text in texts)
        if not exact and pages and len(pages) > 1:
            # Remove only the identified NRC running footer at page edges,
            # rather than allowing arbitrary gaps in technical paragraphs.
            cleaned = []
            for page in pages:
                lines = self.pages[page].splitlines()
                cleaned.extend(line for i, line in enumerate(lines) if not (
                    (i < 3 or i >= len(lines)-3) and
                    re.match(r'\s*(?:9900\s+Mechanical|Issue\s+Date:|[-–]\s*\d+\s*[-–])', line, re.I)))
            if needle and needle in compact('\n'.join(cleaned)):
                texts = ['\n'.join(cleaned)]; exact = True; kind = 'pdf_pages_running_footer_removed'
        locator = {}
        if exact and not pages and kind == 'whole_original':
            matches = [(path, text) for path, text in self.xml_paragraphs if needle in compact(text)]
            if len(matches) == 1:
                locator = {'xml_path': matches[0][0]}; page_match = True; kind = 'xml_paragraph_path'
            elif not self.xml_paragraphs:
                start = self.normalized.find(needle)
                locator = {'normalized_text_start': start, 'normalized_text_end': start+len(needle)}
                page_match = start >= 0; kind = 'original_visible_text_offset'
        layout = any(needle and unicodedata.normalize('NFKC', needle) in unicodedata.normalize('NFKC', compact(text)) for text in texts)
        return {'status': 'matched' if exact else ('layout_match_review' if layout else 'not_matched'),
                'locator_verified': bool(page_match), 'method': kind,
                'resolved_locator': locator,
                'semantic_independence_verified': False, 'professional_applicability_verified': False}
