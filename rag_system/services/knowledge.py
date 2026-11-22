"""Knowledge ingestion, review, revision publication, indexing and export."""
import hashlib
import json
from pathlib import Path
import re

from rag_system.contracts import SourceMetadata
from rag_system.documents.chunker import split_document
from rag_system.documents.parser import parse_document
from rag_system.retrieval.engine import cosine


def count_body(units):
    """Conservative sentence deduplication; no locator/source metadata is counted."""
    seen, count = set(), 0
    for unit in units:
        metadata=unit.get('metadata',{})
        if isinstance(metadata,str):metadata=json.loads(metadata)
        if metadata.get('retrieval_status')=='withheld':continue
        for sentence in re.split(r"[。！？；]", unit["content"]):
            normalized = re.sub(r"\s+", "", sentence)
            if normalized and normalized not in seen:
                seen.add(normalized)
                count += len(re.findall(r"[\u4e00-\u9fff]", normalized))
    return count


class KnowledgeService:
    def __init__(self, repository, client, config, model_lock):
        self.repository, self.client, self.config, self.model_lock = repository, client, config, model_lock

    def ingest(self, filename, raw, title="", version="", equipment="*", condition="*", published=False, metadata=None, source_id=None, new_source=False):
        filename = Path(filename.replace("\\", "/")).name
        if not filename or len(filename) > 240:
            raise ValueError("文件名无效")
        if len(raw) > 20_000_000:
            raise ValueError("单文件上限20MB")
        if not version.strip():
            raise ValueError("请填写资料版本")
        if published:
            raise ValueError("资料必须先导入、核对，再单独发布；不支持绕过核对自动发布")
        metadata = SourceMetadata.model_validate(metadata or {}).model_dump(exclude_none=True)
        if source_id and new_source:
            raise ValueError('新增资料和更新已有资料不能同时选择')
        parsed = parse_document(filename, raw)
        units = split_document(parsed, title or filename)
        blocks, parts, offset = [], [], 0
        for section in parsed.sections:
            prefix = f'【{section.label}】\n'
            start = offset + len(prefix)
            blocks.append({'label':section.label,'pdf_page':section.pdf_page,'start':start,
                           'end':start+len(section.text),'text_chars':len(section.text.strip())})
            part = prefix + section.text
            parts.append(part);offset += len(part)+2
        processing = {'schema_version':1,'mode':'file_text','blocks':blocks,
                      'pdf_pages_total':len(parsed.sections) if parsed.parser=='pypdf-text' else None,
                      'empty_pdf_pages':[s.pdf_page for s in parsed.sections if s.pdf_page and not s.text.strip()],
                      'completeness_verified':False}
        return self.repository.create_revision(filename, raw, title.strip() or filename, version.strip(),
            equipment.strip() or "*", condition.strip() or "*", metadata,
            "\n\n".join(parts), parsed.parser, parsed.warnings, units,
            source_id=source_id,new_source=new_source,processing=processing)

    def ingest_prepared(self, source, units, raw):
        if hashlib.sha256(raw).hexdigest() != source["sha256"]:
            raise ValueError("原件哈希不匹配")
        if not units or any(unit["source_id"] != source["id"] for unit in units):
            raise ValueError("知识单元来源不匹配")
        prepared = []
        for index, unit in enumerate(units):
            if unit.get("content_sha256") and hashlib.sha256(unit["content"].encode()).hexdigest() != unit["content_sha256"]:
                raise ValueError("知识单元正文指纹不匹配")
            metadata = {key: unit[key] for key in ("clause", "chapter", "heading", "pdf_page", "pdf_pages", "source_spans", "source_incomplete", "printed_page", "entity_type", "relations", "attachments", "content_sha256") if key in unit}
            metadata["sequence"] = index
            metadata["parent_id"] = unit.get("parent_id") or unit.get("clause") or f"prepared-{index}"
            location = unit.get("location") or f'PDF第{unit.get("pdf_page", "未知")}页 · 条款{unit.get("clause", "未知")}'
            prepared.append({"content": unit["content"], "heading": unit.get("heading", source["title"]),
                             "location": location, "metadata": metadata})
        metadata = {key: source[key] for key in ("code", "date", "notice_url", "download_url", "publisher", "scope", "collection", "usage_note", "domain", "domains", "language", "material_type", "access_status") if key in source}
        metadata["source_kind"] = source.get("source_kind", "public_notice" if "通报" in source.get("collection", "") else "reference")
        metadata["applicability_status"] = "unknown"
        return self.repository.create_revision(Path(source["original_path"]).name, raw, source["title"], source["code"],
            "*", "*", metadata, "\n\n".join(unit["content"] for unit in units), "prepared-units",
            ["外部整理单元已检查输入指纹；尚需对照原件核对正文、定位、相关性与适用范围"], prepared)

    def reindex(self):
        model = self.config["embedding"].get("index_version", self.config["embedding"]["model"])
        count = 0
        with self.model_lock:
            rows = self.repository.pending_vectors(model)
            for index in range(0, len(rows), 4):
                batch = rows[index:index+4]
                vectors = self.client.embed([row["heading"] + "\n" + row["content"] for row in batch])
                if len(vectors) != len(batch):
                    raise ValueError("embedding返回数量不匹配")
                for vector in vectors:
                    cosine(vector, vector)
                    if not any(vector):
                        raise ValueError("embedding返回全零向量，未写入索引")
                self.repository.save_vectors(batch, vectors, model)
                count += len(batch)
        return {"indexed": count, "model": self.config["embedding"]["model"], "index_version": model}

    def status(self):
        model = self.config["embedding"].get("index_version", self.config["embedding"]["model"])
        documents = self.repository.documents(model)
        live = [item for item in documents if item["published"]]
        units = [unit for unit in self.repository.published_units()
                 if json.loads(unit["source_metadata"]).get("source_kind") not in ("example", "public_notice")]
        qualified = [unit for unit in units if unit["qualified"]]
        return {"documents": len({item["source_id"] for item in documents}), "revisions": len(documents),
            "published": len(live), "pending_review": sum(item["status"] == "draft" for item in documents),
            "chunks": sum(item["chunks"] for item in live), "embedded": sum(item["embedded"] for item in live),
            "withheld_chunks":sum(item.get('withheld_chunks',0) for item in live),
            "retrievable_chunks":sum(item['chunks']-item.get('withheld_chunks',0) for item in live),
            "body_han_chars": count_body(units), "qualified_body_han_chars": count_body(qualified),
            "body_count_method": "当前已发布知识正文，按句去空白去重，统计基本汉字，排除元数据；合格计数另需人工登记依据。",
            "llm_model": self.config["llm"]["model"], "llm_url": self.config["llm"]["base_url"],
            "embedding_model": self.config["embedding"]["model"],
            "embedding_device": "CPU" if self.config["embedding"].get("cpu_only") else "自动",
            "note": "知识库为空，尚无可检索资料。" if not live else "发布仅代表本机核对；工程适用性、合格正文登记与合同验收分别确认。"}

    def export(self, revision_id):
        document = self.repository.document(revision_id)
        rows = self.repository.units_for_revision(revision_id)
        units = [{"id": row["id"], "source_revision": revision_id, "location": row["location"],
                  "content": row["content"], "metadata": json.loads(row["metadata"])} for row in rows]
        document.pop("body", None)
        return {"schema_version": "1.0", "source": document, "units": units,
                "count_note": "导出不自动确认资料适用性或合同验收状态"}

    def export_markdown(self, revision_id):
        bundle = self.export(revision_id)
        document = bundle["source"]
        output = [f'# {document["title"]}', "", f'版本：{document["version"]}',
                  f'状态：{document["status"]}', f'原件 SHA-256：{document["sha256"]}', ""]
        for unit in bundle["units"]:
            output.extend([f'## {unit["metadata"].get("heading", "知识条目")}',
                           f'出处：{unit["location"]}', f'单元：{unit["id"]}', "", unit["content"], ""])
        return "\n".join(output)
