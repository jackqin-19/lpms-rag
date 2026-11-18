"""BM25 + dense retrieval. Preserve question hits when adding monitoring context."""
import collections
import json
import math
import re

STOP = {"什么", "哪些", "如何", "怎么", "是否", "可以", "需要", "这个", "我们", "一个", "哪里", "为什么"}


def tokens(text):
    output = []
    for term in re.findall(r"[a-z0-9_-]+|[\u4e00-\u9fff]+", text.lower()):
        if re.fullmatch(r"[\u4e00-\u9fff]+", term):
            output.extend(term[i:i+2] for i in range(len(term)-1) if term[i:i+2] not in STOP)
        else:
            output.append(term)
    return output


def cosine(a, b):
    if len(a) != len(b) or not a or not all(math.isfinite(x) for x in list(a) + list(b)):
        raise ValueError("向量维度或数值不匹配，请重建索引")
    norm = math.sqrt(sum(x*x for x in a) * sum(x*x for x in b))
    return sum(x*y for x, y in zip(a, b)) / norm if norm else 0.0


def bm25(rows, query, counts, lengths, average, df):
    terms, result = set(tokens(query)), []
    for row, count, length in zip(rows, counts, lengths):
        score = 0.0
        for term in terms:
            if count[term]:
                idf = math.log(1 + (len(rows)-df[term]+0.5)/(df[term]+0.5))
                score += idf * count[term] * 2.2 / (count[term]+1.2*(0.25+0.75*length/average))
        if score:
            result.append((row["id"], score))
    return sorted(result, key=lambda item: (-item[1], item[0]))


class RetrievalEngine:
    def __init__(self, repository, client, config):
        self.repository, self.client, self.config = repository, client, config

    def retrieve(self, context, semantic=True):
        rows = self.repository.published_units()
        rows = [row for row in rows if all(row[key] in ("", "*", value) for key, value in context.filters.items())]
        for row in rows:
            row["_unit"] = json.loads(row["metadata"])
            row["_source"] = json.loads(row["source_metadata"])
        rows = [row for row in rows if row["_source"].get("source_kind") != "example"]
        warnings = list(context.warnings)
        counts = [collections.Counter(tokens(row["title"] + " " + row["heading"] + " " + row["content"])) for row in rows]
        lengths = [sum(count.values()) for count in counts]
        average = sum(lengths)/max(1, len(rows)) or 1
        df = collections.Counter(term for count in counts for term in count)
        queries = [("question", context.question, 1.0)]
        if context.context_query:
            queries.append(("context", context.context_query, 0.5))
        if context.prediction_query:
            queries.append(("prediction", context.prediction_query, 0.2))
        scores, reasons, rankings, lexical_ids, dense_ids = collections.defaultdict(float), collections.defaultdict(set), {}, set(), set()
        candidate_k = self.config["retrieval"].get("candidate_k", 10)
        model = self.config["embedding"].get("index_version", self.config["embedding"]["model"])
        eligible = [row for row in rows if row["vector"] and row["embed_model"] == model]
        if len(eligible) != len(rows):
            warnings.append("有已发布资料尚未编码；当前仍可关键词检索，更新向量索引后启用语义检索。")

        def merge(ranking, key, weight):
            rankings[key] = ranking
            for index, (cid, _) in enumerate(ranking[:candidate_k], 1):
                scores[cid] += weight/(60+index)
                reasons[cid].add(key)

        for kind, query, weight in queries:
            ranking = bm25(rows, query, counts, lengths, average, df)
            lexical_ids.update(cid for cid, _ in ranking)
            merge(ranking, kind + ":keyword", weight)
        if semantic and eligible:
            try:
                vectors = self.client.embed([query for _, query, _ in queries])
                if len(vectors) != len(queries):
                    raise ValueError("问题向量数量不匹配")
                threshold = self.config["embedding"].get("min_similarity", 0.5)
                for (kind, _, weight), vector in zip(queries, vectors):
                    ranking = [(row["id"], cosine(vector, json.loads(row["vector"]))) for row in eligible]
                    ranking = sorted((item for item in ranking if item[1] >= threshold), key=lambda item: (-item[1], item[0]))
                    dense_ids.update(cid for cid, _ in ranking)
                    merge(ranking, kind + ":semantic", weight)
            except Exception as error:
                warnings.append("语义检索失败，保留关键词检索：" + str(error)[:180])
        order = sorted(scores, key=lambda cid: (-scores[cid], cid))
        # Reserve the strongest original-question candidate. A classification
        # prediction may add evidence, but cannot replace all question evidence.
        question_ids = {cid for key, ranking in rankings.items() if key.startswith("question:") for cid, _ in ranking[:candidate_k]}
        if question_ids:
            first = max(question_ids, key=lambda cid: (scores[cid], cid))
            order = [first] + [cid for cid in order if cid != first]
        lookup = {row["id"]: row for row in rows}
        parents = collections.defaultdict(list)
        for row in rows:
            parent = row["_unit"].get("parent_id") or row["_unit"].get("clause")
            if parent:
                parents[(row["doc_id"], parent)].append(row)
        out, seen = [], set()
        budget = self.config["retrieval"].get("max_evidence_chars", 1000)
        for cid in order:
            if cid in seen:
                continue
            row = lookup[cid]
            parent = row["_unit"].get("parent_id") or row["_unit"].get("clause")
            siblings = parents.get((row["doc_id"], parent), [row])
            group = siblings if sum(len(item["content"])+1 for item in siblings) <= min(budget, 900) else [row]
            content = "\n".join(item["content"] for item in group)
            if len(content) > budget:
                continue
            budget -= len(content)
            seen.update(item["id"] for item in group)
            unit = dict(row["_unit"])
            unit["clause_incomplete"] = len(group) < len(siblings)
            unit["parts"] = [{"id": item["id"], "location": item["location"], "pdf_page": item["_unit"].get("pdf_page")} for item in group]
            unit["pdf_pages"] = list(dict.fromkeys(item["pdf_page"] for item in unit["parts"] if item["pdf_page"]))
            if unit["pdf_pages"]:
                unit["pdf_page"] = unit["pdf_pages"][0]
            evidence = {key: row[key] for key in ("id", "doc_id", "source_id", "title", "filename", "version", "equipment", "condition", "sha256", "heading")}
            unknown = [key for key in context.filters if row[key] in ("", "*")]
            evidence.update(content=content, location="；".join(dict.fromkeys(item["location"] for item in group)),
                citation="E" + str(len(out)+1), source_metadata=row["_source"], unit_metadata=unit,
                match_reasons=sorted(reasons[cid]), applicability={"unknown_fields": unknown,
                    "status": row["_source"].get("applicability_status", "unknown")})
            out.append(evidence)
            if len(out) >= self.config["retrieval"].get("top_k", 3):
                break
        if any(e["applicability"]["unknown_fields"] or e["applicability"]["status"] == "unknown" for e in out):
            warnings.append("部分证据的工程适用性未确认；字段为空不代表适用于所有设备和工况。")
        if any(e["unit_metadata"]["clause_incomplete"] for e in out):
            warnings.append("部分章节超出当前证据长度预算，已标记片段不完整，请核对全文。")
        return out, warnings, {"lexical_candidates": len(lexical_ids), "semantic_candidates": len(dense_ids),
                               "vector_ready": len(eligible), "context": context.public()}
