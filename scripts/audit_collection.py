"""Read-only audit of the current store; never reimports historical sources."""
import argparse
from contextlib import closing
import hashlib
import json
import math
from pathlib import Path
import sqlite3
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from rag_system.services.knowledge import count_body


def audit(database):
    database = Path(database).resolve()
    if not database.exists():
        return {"passed": True, "library_empty": True, "documents": 0, "active_units": 0,
                "body_han_chars": 0, "qualified_body_han_chars": 0,
                "scope": "尚无数据库；未创建文件或导入资料"}
    with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if "rag_revisions" not in tables:
            raise ValueError("旧版数据库尚未迁移，请先使用升级后的本地服务打开；本检查不修改数据库")
        revisions = [dict(row) for row in db.execute("SELECT * FROM rag_revisions")]
        units = [dict(row) for row in db.execute("SELECT * FROM rag_units")]
        if db.execute("SELECT source_id FROM rag_revisions WHERE status='published' GROUP BY source_id HAVING count(*)>1").fetchone():
            raise ValueError("同一资料存在多个发布版本")
    revision_map = {row["id"]: row for row in revisions}
    for revision in revisions:
        original = database.parent / "originals" / (revision["sha256"] + revision["original_suffix"])
        if not original.is_file() or hashlib.sha256(original.read_bytes()).hexdigest() != revision["sha256"]:
            raise ValueError("原件缺失或指纹不一致：" + revision["id"])
    dimensions = {}
    for unit in units:
        if unit["revision_id"] not in revision_map:
            raise ValueError("知识单元缺少所属版本：" + unit["id"])
        metadata = json.loads(unit["metadata"])
        if metadata.get("content_sha256") and hashlib.sha256(unit["content"].encode()).hexdigest() != metadata["content_sha256"]:
            raise ValueError("知识正文指纹不一致：" + unit["id"])
        if unit["vector"]:
            vector = json.loads(unit["vector"])
            if not vector or not all(math.isfinite(value) for value in vector) or not any(vector):
                raise ValueError("向量无效：" + unit["id"])
            key = unit["embed_model"]
            if key in dimensions and dimensions[key] != len(vector):
                raise ValueError("相同embedding索引版本出现不同维度")
            dimensions[key] = len(vector)
    active = [unit for unit in units if revision_map[unit["revision_id"]]["status"] == "published"]
    countable = [unit for unit in active if json.loads(revision_map[unit["revision_id"]]["metadata"]).get("source_kind") not in ("example", "public_notice")]
    qualified = [unit for unit in countable if revision_map[unit["revision_id"]]["qualified"]]
    return {"passed": True, "library_empty": not active, "revisions": len(revisions),
        "originals_verified": len(revisions), "units_verified": len(units), "active_units": len(active),
        "body_han_chars": count_body(countable), "qualified_body_han_chars": count_body(qualified),
        "embedding_dimensions": dimensions,
        "scope": "原件与单元指纹、版本和计数检查；未自动验证工程适用性或回答结论"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", default=str(ROOT / "data" / "knowledge.db"))
    args = parser.parse_args()
    print(json.dumps(audit(args.database), ensure_ascii=False, indent=2))
