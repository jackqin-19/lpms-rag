"""Immutable revisions and units; publish switches the active revision atomically."""
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import sqlite3
import uuid

from rag_system.config import ROOT


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


class Repository:
    def __init__(self, database=None):
        self.database = str(database or ROOT / "data" / "knowledge.db")
        Path(self.database).parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS rag_sources (
                    id TEXT PRIMARY KEY, filename TEXT NOT NULL UNIQUE);
                CREATE TABLE IF NOT EXISTS rag_revisions (
                    id TEXT PRIMARY KEY, source_id TEXT NOT NULL REFERENCES rag_sources(id),
                    title TEXT NOT NULL, version TEXT NOT NULL, equipment TEXT NOT NULL,
                    condition TEXT NOT NULL, sha256 TEXT NOT NULL, original_suffix TEXT NOT NULL,
                    body TEXT NOT NULL, metadata TEXT NOT NULL, parser TEXT NOT NULL,
                    warnings TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'draft',
                    qualified INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
                CREATE UNIQUE INDEX IF NOT EXISTS rag_one_active_revision
                    ON rag_revisions(source_id) WHERE status='published';
                CREATE TABLE IF NOT EXISTS rag_units (
                    id TEXT PRIMARY KEY, revision_id TEXT NOT NULL REFERENCES rag_revisions(id),
                    heading TEXT NOT NULL, location TEXT NOT NULL, content TEXT NOT NULL,
                    metadata TEXT NOT NULL, vector TEXT, embed_model TEXT, sequence INTEGER NOT NULL);
                CREATE INDEX IF NOT EXISTS rag_units_revision ON rag_units(revision_id, sequence);
                CREATE TABLE IF NOT EXISTS rag_events (
                    id INTEGER PRIMARY KEY, revision_id TEXT, action TEXT NOT NULL,
                    detail TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
                CREATE TABLE IF NOT EXISTS rag_schema (key TEXT PRIMARY KEY, value TEXT NOT NULL);
            """)
            self._migrate_legacy(db)
            columns={row['name'] for row in db.execute('PRAGMA table_info(rag_revisions)')}
            if 'original_filename' not in columns:db.execute("ALTER TABLE rag_revisions ADD COLUMN original_filename TEXT NOT NULL DEFAULT ''")
            if 'processing' not in columns:db.execute("ALTER TABLE rag_revisions ADD COLUMN processing TEXT NOT NULL DEFAULT '{}'")

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.database, timeout=30)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        try:
            with db:
                yield db
        finally:
            db.close()

    def _event(self, db, revision_id, action, detail):
        db.execute("INSERT INTO rag_events(revision_id,action,detail) VALUES(?,?,?)",
                   (revision_id, action, encode(detail)))

    def _migrate_legacy(self, db):
        if db.execute("SELECT 1 FROM rag_schema WHERE key='legacy_migrated'").fetchone():
            return
        exists = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='documents'").fetchone()
        if exists:
            for old in db.execute("SELECT * FROM documents").fetchall():
                old = dict(old)
                sid, rid = old["id"], old["id"]
                metadata = json.loads(old.get("metadata") or "{}")
                metadata.setdefault("source_kind", "reference")
                metadata.setdefault("applicability_status", "unknown")
                db.execute("INSERT OR IGNORE INTO rag_sources(id,filename) VALUES(?,?)", (sid, old["filename"]))
                db.execute("INSERT INTO rag_revisions(id,source_id,title,version,equipment,condition,sha256,original_suffix,body,metadata,parser,warnings,status) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (rid, sid, old["title"], old["version"], old["equipment"], old["condition"], old["sha256"],
                     Path(old["filename"]).suffix.lower(), old["body"], encode(metadata), "legacy",
                     encode(["从旧版迁移，保留原状态；未重新核对解析和工程适用性"]), "published" if old["published"] else "draft"))
                for index, unit in enumerate(db.execute("SELECT * FROM chunks WHERE doc_id=? ORDER BY rowid", (rid,)).fetchall()):
                    unit = dict(unit)
                    db.execute("INSERT INTO rag_units(id,revision_id,heading,location,content,metadata,vector,embed_model,sequence) VALUES(?,?,?,?,?,?,?,?,?)",
                        (unit["id"], rid, unit["heading"], unit["location"], unit["content"], unit.get("metadata") or "{}",
                         unit["vector"], unit["embed_model"], index))
                self._event(db, rid, "legacy_migrated", {"qualified": False})
        db.execute("INSERT INTO rag_schema(key,value) VALUES('legacy_migrated','1')")

    def original_path(self, document):
        return Path(self.database).parent / "originals" / (document["sha256"] + document["original_suffix"])

    def create_revision(self, filename, raw, title, version, equipment, condition, metadata, body, parser, warnings, units, source_id=None, new_source=False, processing=None):
        if source_id and new_source:raise ValueError('新增资料和更新已有资料不能同时选择')
        digest = hashlib.sha256(raw).hexdigest()
        sid = hashlib.sha256(filename.casefold().encode()).hexdigest()[:20]
        original = Path(self.database).parent / "originals" / (digest + Path(filename).suffix.lower())
        original.parent.mkdir(parents=True, exist_ok=True)
        if not original.exists():
            original.write_bytes(raw)
        with self.connect() as db:
            # The filename is the logical-source key, not the revision key.
            source = (db.execute('SELECT id FROM rag_sources WHERE id=?',(source_id,)).fetchone() if source_id else
                      db.execute("SELECT id FROM rag_sources WHERE filename=? COLLATE NOCASE", (filename,)).fetchone())
            if source_id and not source:raise ValueError('待更新资料不存在，请重新选择')
            if new_source and source:raise ValueError('已存在同名资料，请选择更新已有资料')
            if source:
                sid = source["id"]
            else:
                db.execute("INSERT INTO rag_sources VALUES(?,?)", (sid, filename))
            old = db.execute("SELECT * FROM rag_revisions WHERE source_id=? ORDER BY rowid DESC LIMIT 1", (sid,)).fetchone()
            identity = {"sha256": digest, "title": title, "version": version, "equipment": equipment,
                        "condition": condition, "metadata": encode(metadata), "parser": parser}
            old_units = [] if not old else [dict(row) for row in db.execute(
                "SELECT heading,location,content,metadata FROM rag_units WHERE revision_id=? ORDER BY sequence", (old["id"],))]
            new_units = [{"heading": unit["heading"], "location": unit["location"], "content": unit["content"],
                          "metadata": encode(unit["metadata"])} for unit in units]
            if (old and old["status"] != "withdrawn" and (old['original_filename'] or filename)==filename and old['processing']==encode(processing or {}) and all(old[k] == value for k, value in identity.items())
                    and old["body"] == body and old["warnings"] == encode(warnings) and old_units == new_units):
                count = db.execute("SELECT count(*) FROM rag_units WHERE revision_id=?", (old["id"],)).fetchone()[0]
                return {"id": old["id"], "source_id": sid, "unchanged": True, "chunks": count,
                        "status": old["status"], "warnings": json.loads(old["warnings"])}
            rid = uuid.uuid4().hex
            db.execute("INSERT INTO rag_revisions(id,source_id,title,version,equipment,condition,sha256,original_suffix,body,metadata,parser,warnings) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                (rid, sid, title, version, equipment, condition, digest, Path(filename).suffix.lower(), body,
                 encode(metadata), parser, encode(warnings)))
            db.execute('UPDATE rag_revisions SET original_filename=?,processing=? WHERE id=?',(filename,encode(processing or {}),rid))
            for index, unit in enumerate(units):
                db.execute("INSERT INTO rag_units(id,revision_id,heading,location,content,metadata,sequence) VALUES(?,?,?,?,?,?,?)",
                    (f"{rid}-{index}", rid, unit["heading"], unit["location"], unit["content"], encode(unit["metadata"]), index))
            self._event(db, rid, "ingested", {"filename": filename, "version": version, "parser": parser,
                                             "warnings": warnings, "units": len(units)})
        return {"id": rid, "source_id": sid, "unchanged": False, "chunks": len(units), "status": "draft", "warnings": warnings}

    def documents(self, embed_model):
        with self.connect() as db:
            rows = db.execute("""SELECT r.*,s.filename,
                (SELECT count(*) FROM rag_units u WHERE u.revision_id=r.id) chunks,
                (SELECT count(*) FROM rag_units u WHERE u.revision_id=r.id AND u.vector IS NOT NULL AND u.embed_model=?) embedded
                FROM rag_revisions r JOIN rag_sources s ON s.id=r.source_id ORDER BY r.rowid DESC""", (embed_model,)).fetchall()
        output = []
        for row in rows:
            item = self._document(row)
            item.pop("body", None)
            output.append(item)
        return output

    def _document(self, row):
        item = dict(row)
        item["metadata"] = json.loads(item["metadata"])
        item["warnings"] = json.loads(item["warnings"])
        item["published"] = item["status"] == "published"
        item["updated_at"] = item["created_at"]
        item['source_filename']=item['filename']
        item['filename']=item.get('original_filename') or item['filename']
        item['processing']=json.loads(item.get('processing') or '{}')
        return item

    def document(self, revision_id):
        with self.connect() as db:
            row = db.execute("SELECT r.*,s.filename FROM rag_revisions r JOIN rag_sources s ON s.id=r.source_id WHERE r.id=?", (revision_id,)).fetchone()
        if not row:
            raise ValueError("资料版本不存在")
        return self._document(row)

    def publish(self, revision_id, acknowledge_warnings=False, count_as_qualified=False, review_note=""):
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT * FROM rag_revisions WHERE id=?", (revision_id,)).fetchone()
            if not row:
                raise ValueError("资料版本不存在")
            if json.loads(row["warnings"]) and not acknowledge_warnings:
                raise ValueError("此资料有解析提示，需先核对原件并明确确认这些提示")
            metadata = json.loads(row["metadata"])
            if count_as_qualified and (not review_note.strip() or metadata.get("source_kind") in ("example", "public_notice")):
                raise ValueError("计入合格正文需记录相关性、内容核对依据；流程示例和简短事件通报不计入")
            db.execute("UPDATE rag_revisions SET status='superseded' WHERE source_id=? AND status='published' AND id!=?", (row["source_id"], revision_id))
            db.execute("UPDATE rag_revisions SET status='published',qualified=? WHERE id=?", (int(count_as_qualified), revision_id))
            self._event(db, revision_id, "published", {"review_note": review_note,
                "warnings_acknowledged": acknowledge_warnings, "count_as_qualified": count_as_qualified,
                "meaning": "本机操作核对记录，不等同于专家或采购方验收"})
        return {"published": True, "id": revision_id}

    def withdraw(self, revision_id, reason):
        with self.connect() as db:
            if not db.execute("SELECT 1 FROM rag_revisions WHERE id=?", (revision_id,)).fetchone():
                raise ValueError("资料版本不存在")
            db.execute("UPDATE rag_revisions SET status='withdrawn',qualified=0 WHERE id=?", (revision_id,))
            self._event(db, revision_id, "withdrawn", {"reason": reason})
        return {"withdrawn": True, "id": revision_id}

    def events(self, revision_id):
        self.document(revision_id)
        with self.connect() as db:
            rows = db.execute("SELECT * FROM rag_events WHERE revision_id=? ORDER BY id", (revision_id,)).fetchall()
        return [{**dict(row), "detail": json.loads(row["detail"])} for row in rows]

    def published_units(self):
        with self.connect() as db:
            rows = db.execute("""SELECT u.*,r.id doc_id,r.source_id,r.title,r.version,r.equipment,r.condition,
                r.sha256,r.qualified,r.metadata source_metadata,COALESCE(NULLIF(r.original_filename,''),s.filename) filename
                FROM rag_units u JOIN rag_revisions r ON r.id=u.revision_id
                JOIN rag_sources s ON s.id=r.source_id WHERE r.status='published'
                ORDER BY r.source_id,u.sequence""").fetchall()
        return [dict(row) for row in rows]

    def pending_vectors(self, model):
        with self.connect() as db:
            rows = db.execute("""SELECT u.* FROM rag_units u JOIN rag_revisions r ON r.id=u.revision_id
                WHERE r.status='published' AND (u.vector IS NULL OR u.embed_model IS NULL OR u.embed_model!=?)
                ORDER BY r.source_id,u.sequence""", (model,)).fetchall()
        return [dict(row) for row in rows]

    def units_for_revision(self, revision_id):
        with self.connect() as db:
            return [dict(row) for row in db.execute("SELECT * FROM rag_units WHERE revision_id=? ORDER BY sequence", (revision_id,))]

    def save_vectors(self, batch, vectors, model):
        with self.connect() as db:
            for row, vector in zip(batch, vectors):
                db.execute("UPDATE rag_units SET vector=?,embed_model=? WHERE id=?", (encode(vector), model, row["id"]))

    def audit_answer(self, question, evidence, mode, warnings, context):
        # Do not write raw signal arrays, complete prompts or model answers into logs.
        with self.connect() as db:
            self._event(db, None, "question_answered", {
                "question_sha256": hashlib.sha256(question.encode()).hexdigest(),
                "evidence": [{"unit_id": e["id"], "revision_id": e["doc_id"], "sha256": e["sha256"]} for e in evidence],
                "mode": mode, "warning_count": len(warnings), "context_fields": sorted(context)})
