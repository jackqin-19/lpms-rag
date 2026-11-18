"""Synthetic fixtures only: page continuity, source spans and version integrity."""
import copy
import hashlib

from rag_system.documents.chunker import split_document
from rag_system.documents.parser import ParsedDocument, Section
from rag_system.documents.paragraphs import patent_paragraphs, paragraph_units
from tests.helpers import RagTestCase


class ParagraphTests(RagTestCase):
    def pages(self):
        return [
            {"pdf_page": 5, "text": "具体实施方式\n[0046] 前一段完整说明。\n[0047] 特征常常\n说 明 书 3/5 页\n5"},
            {"pdf_page": 6, "text": "是测试对象的定义。\n[0048] 后一段另有说明。\n说 明 书 4/5 页\n6"},
        ]

    def prepared(self, records=None):
        raw = b"synthetic PDF placeholder, not engineering evidence"
        source = {"id": "TEST", "sha256": hashlib.sha256(raw).hexdigest(),
                  "original_path": "fixture.pdf", "title": "分段测试", "code": "TEST2026"}
        units = [{"source_id": "TEST", "content": unit["content"], "heading": unit["heading"],
                  "location": unit["location"], **unit["metadata"]}
                 for unit in paragraph_units(records or patent_paragraphs(self.pages()))]
        return source, units, raw

    def test_cross_page_paragraph_is_complete_and_each_span_is_traceable(self):
        records = patent_paragraphs(self.pages())
        self.assertEqual([r["clause"] for r in records], ["[0046]", "[0047]", "[0048]"])
        record = records[1]
        self.assertEqual(record["content"], "特征常常是测试对象的定义。")
        self.assertEqual(record["heading"], "具体实施方式")
        self.assertFalse(record["source_incomplete"])
        for span in record["source_spans"]:
            fragment = record["content"][span["start"]:span["end"]]
            self.assertEqual(hashlib.sha256(fragment.encode()).hexdigest(), span["content_sha256"])
        source, units, raw = self.prepared(records)
        doc = self.rag.ingest_prepared(source, units, raw)
        self.rag.publish(doc["id"], acknowledge_warnings=True)
        evidence, _, _ = self.rag.retrieve("特征常常", semantic=False)
        self.assertEqual(evidence[0]["unit_metadata"]["pdf_pages"], [5, 6])
        self.assertFalse(evidence[0]["unit_metadata"]["clause_incomplete"])
        self.assertIn("第5、6页", evidence[0]["location"])

    def test_missing_page_never_joins_two_unrelated_fragments(self):
        pages = self.pages()
        pages[1]["pdf_page"] = 7
        records = patent_paragraphs(pages)
        self.assertEqual(records[1]["content"], "特征常常")
        self.assertTrue(records[1]["source_incomplete"])
        self.assertTrue(records[2]["source_incomplete"])
        self.assertEqual(records[2]["content"], "是测试对象的定义。")

    def test_normal_upload_path_assembles_numbered_pdf_without_dropping_other_pages(self):
        sections = [Section("PDF第1页", "封面测试正文", 1)] + [
            Section(f"PDF第{page['pdf_page']}页", page["text"], page["pdf_page"]) for page in self.pages()]
        units = split_document(ParsedDocument(sections, "synthetic"), "测试")
        self.assertIn("封面测试正文", [u["content"] for u in units])
        self.assertIn("特征常常是测试对象的定义。", [u["content"] for u in units])
        self.assertFalse(any("说 明 书" in u["content"] for u in units))

    def test_blank_pdf_page_does_not_block_later_numbered_paragraphs(self):
        sections = [Section("PDF第1页", "", 1)] + [
            Section(f"PDF第{p['pdf_page']}页", p["text"], p["pdf_page"]) for p in self.pages()]
        units = split_document(ParsedDocument(sections, "synthetic", ["空白页需核对"]), "测试")
        self.assertIn("特征常常是测试对象的定义。", [u["content"] for u in units])

    def test_same_raw_file_with_new_processing_creates_draft_and_keeps_original(self):
        source, units, raw = self.prepared()
        old = self.rag.ingest_prepared(source, units, raw)
        self.rag.publish(old["id"], acknowledge_warnings=True)
        changed = copy.deepcopy(units)
        changed[1]["location"] += " · 补充定位"
        new = self.rag.ingest_prepared(source, changed, raw)
        self.assertNotEqual(new["id"], old["id"])
        self.assertEqual(self.rag.document(old["id"])["status"], "published")
        self.assertTrue(self.rag.ingest_prepared(source, changed, raw)["unchanged"])
        self.rag.publish(new["id"], acknowledge_warnings=True)
        self.assertEqual(self.rag.document(old["id"])["status"], "superseded")
        self.assertEqual(self.rag.repository.original_path(self.rag.document(old["id"])).read_bytes(), raw)

    def test_long_paragraph_parts_share_parent_and_keep_all_page_numbers(self):
        records = patent_paragraphs(self.pages())
        units = paragraph_units(records[1:2], max_chars=8)
        self.assertGreater(len(units), 1)
        self.assertEqual(len({u["metadata"]["parent_id"] for u in units}), 1)
        self.assertEqual("".join(u["content"] for u in units), records[1]["content"])
        source, prepared, raw = self.prepared(records)
        # Exercise parent expansion with short pieces instead of page fragments.
        short = [{"source_id": "TEST", "content": u["content"], "heading": u["heading"],
                  "location": u["location"], **u["metadata"]} for u in units]
        doc = self.rag.ingest_prepared(source, short, raw)
        self.rag.publish(doc["id"], acknowledge_warnings=True)
        evidence, _, _ = self.rag.retrieve("特征常常", semantic=False)
        joined = evidence[0]
        self.assertEqual(joined["unit_metadata"]["pdf_pages"], [5, 6])
        self.assertFalse(joined["unit_metadata"]["clause_incomplete"])
        for span in joined["unit_metadata"]["source_spans"]:
            self.assertEqual(hashlib.sha256(joined["content"][span["start"]:span["end"]].encode()).hexdigest(), span["content_sha256"])
