import hashlib
from contextlib import closing
import io
import json
from pathlib import Path
import sqlite3
import unittest

from rag_system.documents.parser import parse_document
from rag_system.services.knowledge import count_body
from rag_system.storage.repository import Repository
from tests.helpers import RagTestCase


class KnowledgeTests(RagTestCase):
    def test_new_draft_does_not_replace_published_until_review(self):
        old = self.add_document("报警核查应查看旧版本资料。", version="v1")
        new = self.add_document("报警核查应查看新版本资料。", version="v2", publish=False)
        self.assertNotEqual(old["id"], new["id"])
        self.assertEqual(self.rag.repository.published_units()[0]["doc_id"], old["id"])
        self.rag.publish(new["id"])
        self.assertEqual(self.rag.document(old["id"])["status"], "superseded")
        self.assertEqual(self.rag.repository.published_units()[0]["doc_id"], new["id"])
        self.assertEqual(self.rag.repository.original_path(self.rag.document(old["id"])).read_bytes(), "报警核查应查看旧版本资料。".encode())

    def test_withdraw_excludes_search_without_deleting_history(self):
        result = self.add_document("传感器报警需要核查来源。")
        self.rag.withdraw(result["id"], "测试撤回")
        self.assertEqual(self.rag.retrieve("传感器报警", semantic=False)[0], [])
        self.assertEqual(self.rag.document(result["id"])["status"], "withdrawn")
        self.assertEqual(self.rag.repository.events(result["id"])[-1]["action"], "withdrawn")

    def test_repeated_upload_is_idempotent(self):
        a = self.add_document("报警核查条目。", publish=False)
        b = self.add_document("报警核查条目。", publish=False)
        self.assertEqual(a["id"], b["id"])
        self.assertTrue(b["unchanged"])

    def test_only_explicit_qualified_review_counts_towards_target(self):
        result = self.add_document("# 不应统计的元数据标题\n报警核查需要原始资料。")
        self.assertEqual(self.rag.status()["qualified_body_han_chars"], 0)
        with self.assertRaises(ValueError):
            self.rag.publish(result["id"], count_as_qualified=True)
        self.rag.publish(result["id"], count_as_qualified=True, review_note="测试用合格登记，非真实工程审核")
        self.assertEqual(self.rag.status()["qualified_body_han_chars"], len("报警核查需要原始资料"))

    def test_body_counter_deduplicates_sentences_and_ignores_metadata(self):
        units = [{"content": "传感器需要核查。报警需要核查。", "metadata": {"title": "标题不应计数"}},
                 {"content": "传感器需要核查。"}]
        self.assertEqual(count_body(units), len("传感器需要核查报警需要核查"))

    def test_public_notice_and_example_cannot_be_qualified(self):
        for kind in ("public_notice", "example"):
            result = self.add_document("本段为测试内容。", filename=kind+".md", metadata={"source_kind": kind})
            with self.assertRaises(ValueError):
                self.rag.publish(result["id"], count_as_qualified=True, review_note="不应允许")
        self.assertEqual(self.rag.retrieve("测试内容", semantic=False)[0][0]["source_metadata"]["source_kind"], "public_notice")

    def test_exports_have_units_locators_and_separate_metadata(self):
        result = self.add_document("# 核查\n测试正文需要核对原件。")
        bundle = self.rag.knowledge.export(result["id"])
        self.assertEqual(bundle["units"][0]["content"], "测试正文需要核对原件。")
        self.assertIn("location", bundle["units"][0])
        self.assertNotIn("vector", bundle["units"][0])
        self.assertIn("原件 SHA-256", self.rag.knowledge.export_markdown(result["id"]))

    def test_prepared_units_are_drafts_and_hash_checked(self):
        raw = b"original placeholder"
        source = {"id": "S1", "sha256": hashlib.sha256(raw).hexdigest(), "original_path": "original.md", "title": "测试", "code": "v1"}
        units = [{"id": "U1", "source_id": "S1", "content": "测试整理正文。", "location": "第1段"}]
        result = self.rag.ingest_prepared(source, units, raw)
        self.assertEqual(result["status"], "draft")
        self.assertEqual(self.rag.status()["published"], 0)
        with self.assertRaises(ValueError):
            self.rag.ingest_prepared(source, units, b"wrong")

    def test_word_table_and_paragraph_order_preserved(self):
        from docx import Document
        doc = Document()
        doc.add_heading("检查", level=1)
        doc.add_paragraph("表前正文")
        table = doc.add_table(rows=2, cols=2)
        table.cell(0, 0).text, table.cell(0, 1).text = "测点", "说明"
        table.cell(1, 0).text, table.cell(1, 1).text = "演示点", "演示内容"
        doc.add_paragraph("表后正文")
        raw = io.BytesIO()
        doc.save(raw)
        parsed = parse_document("sample.docx", raw.getvalue())
        texts = [section.text for section in parsed.sections]
        self.assertEqual(texts[1], "表前正文")
        self.assertIn("测点 | 说明", texts[2])
        self.assertEqual(texts[3], "表后正文")
        result = self.rag.ingest("sample.docx", raw.getvalue(), version="v1")
        with self.assertRaises(ValueError):
            self.rag.publish(result["id"])
        self.rag.publish(result["id"], acknowledge_warnings=True)

    def test_scan_without_text_rejected(self):
        from pypdf import PdfWriter
        writer = PdfWriter()
        writer.add_blank_page(width=300, height=400)
        raw = io.BytesIO()
        writer.write(raw)
        with self.assertRaisesRegex(ValueError, "OCR"):
            self.rag.ingest("scan.pdf", raw.getvalue(), version="v1")

    def test_legacy_migration_preserves_units_but_not_claimed_qualification(self):
        database = Path(self.temp.name) / "legacy.db"
        with closing(sqlite3.connect(database)) as db:
            db.executescript("""CREATE TABLE documents(id TEXT,filename TEXT,title TEXT,version TEXT,equipment TEXT,condition TEXT,published INTEGER,body TEXT,sha256 TEXT,metadata TEXT);
                CREATE TABLE chunks(id TEXT,doc_id TEXT,heading TEXT,location TEXT,content TEXT,vector TEXT,embed_model TEXT,metadata TEXT);""")
            db.execute("INSERT INTO documents VALUES(?,?,?,?,?,?,?,?,?,?)", ("old1", "old.md", "旧版", "v1", "*", "*", 1, "旧版正文", "0"*64, '{"body_han_chars":999999}'))
            db.execute("INSERT INTO chunks VALUES(?,?,?,?,?,?,?,?)", ("u1", "old1", "核查", "第1页", "旧版正文", None, None, "{}"))
            db.commit()
        repo = Repository(database)
        self.assertEqual(repo.document("old1")["status"], "published")
        self.assertEqual(repo.document("old1")["qualified"], 0)
        self.assertEqual(len(repo.published_units()), 1)
        self.assertEqual(len(Repository(database).published_units()), 1)
