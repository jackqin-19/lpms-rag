"""BM25 + dense retrieval. Preserve question hits when adding monitoring context."""
from rag_system.contracts import category_keys
import collections
import json
import math
import re
from dataclasses import replace

from rag_system.retrieval.selection import direct_alarm_branches, direct_inclusion, heading_fragment, patent_ids, repeated_passage, row_document_ids
from rag_system.retrieval.scope import parse_scope, PATENT, DOI
from rag_system.retrieval.question_parts import explicit_question_parts
from rag_system.retrieval.evidence_context import original_group


def query_language(text):
    text = DOI.sub('', PATENT.sub('', text))
    if re.search(r'[\u4e00-\u9fff]', text):return 'zh'
    return 'en' if re.search(r'[A-Za-z]{2,}', text) else ''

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


def _explicit_category_lookup(context, row):
    # Narrow evidence sufficiency rule: a named document, a request for its
    # categories, and an explicit counted enumeration in the leading paragraph.
    # Do not apply to causes, comparisons, procedures or monitoring-context Q&A.
    question = context.question
    code = row["_source"].get("code") or row["version"]
    return (not context.context_query and not context.prediction_query
        and len(patent_ids(question)) <= 1
        and len(code) >= 6 and (code.upper() in patent_ids(question) or code.casefold() in question.casefold())
        and re.search(r"哪些.*(?:类别|种类|类型)|(?:类别|种类|类型).*(?:哪些|什么)", question)
        and not re.search(r"为什么|原因|如何|怎么|比较|区别|是否|分别.*(?:依据|方法)", question)
        and re.search(r"类别|种类|类型", row["content"])
        and re.search(r"共[一二三四五六七八九十百\d]+[类种]", row["content"])
        and "、" in row["content"])


class RetrievalEngine:
    def __init__(self, repository, client, config):
        self.repository, self.client, self.config = repository, client, config

    def retrieve(self, context, semantic=True):
        rows = self.repository.published_units()
        requested_revision=context.knowledge_filters.get('document_id')
        if requested_revision:rows=[row for row in rows if row['doc_id']==requested_revision]
        rows = [row for row in rows if all(row[key] in ("", "*", value) for key, value in context.filters.items())]
        for row in rows:
            row["_unit"] = json.loads(row["metadata"])
            row["_source"] = json.loads(row["source_metadata"])
        rows = [row for row in rows if row["_source"].get("source_kind") != "example"]
        rows = [row for row in rows if row['_unit'].get('retrieval_status')!='withheld']
        domain = context.knowledge_filters.get("domain")
        if domain:
            rows = [row for row in rows if domain in (category_keys(row["_source"]) or ["unassigned"])]
        language = context.knowledge_filters.get("language")
        if language:
            accepted = (language, "bilingual") if language in ("zh", "en") else (language,)
            rows = [row for row in rows if row["_source"].get("language", "unknown") in accepted]
        context_lookup={(row['doc_id'],row['sequence']):row for row in rows}
        warnings = list(context.warnings)
        notices = [{"code": "monitoring_context", "message": message, "display": "warning"} for message in warnings]

        def warn(code, message, display="warning"):
            warnings.append(message)
            notices.append({"code": code, "message": message, "display": display})
        if requested_revision and not rows:
            warn('selected_revision_unavailable','当前条件下所选文献版本没有可检索片段，请检查启用状态、筛选条件及暂停情况；不会查询其他版本。')
        titles, registered = {}, {}
        for row in rows:
            identifiers = row_document_ids(row)
            if len(identifiers) == 1:
                titles.setdefault(row['title'], set()).update(identifiers)
                code = next(iter(identifiers))
                registered[code] = code
        scope = parse_scope(context.question, {title: next(iter(ids)) for title, ids in titles.items() if len(ids) == 1}, registered)
        if requested_revision and not scope.documents and scope.unscoped_clauses:
            identifiers=set().union(*(row_document_ids(row) for row in rows)) if rows else set()
            if len(identifiers)==1:
                code=next(iter(identifiers))
                scope.documents=[code];scope.clauses={code:list(scope.unscoped_clauses)};scope.unscoped_clauses=[]
        requested = scope.documents
        explicit_locators = any(scope.clauses.values())
        available = set().union(*(row_document_ids(row) for row in rows)) if rows else set()
        missing = [code for code in requested if code not in available]
        missing_locators = [{"document": code, "clause": clause} for code, clauses in scope.clauses.items()
                            for clause in clauses if code in available and not any(
                                code in row_document_ids(row) and row["_unit"].get("clause") == clause for row in rows)]
        if requested:
            rows = [row for row in rows if any(code in row_document_ids(row) and
                    (not scope.clauses.get(code) or row["_unit"].get("clause") in scope.clauses[code]) for code in requested)]
        if scope.unscoped_clauses:
            rows = []
            warn("ambiguous_source_locator", "问题指定了段号，但未指定资料公开号；请同时给出CN专利编号，避免混用不同文献的同号段落。")
        if missing:
            warn("requested_document_missing", "当前可检索范围未找到指定资料版本：" + "、".join(missing) + "；不会用其他文献代替。")
        if missing_locators:
            warn("requested_locator_missing", "当前已发布知识中未找到指定段落：" + "、".join(item["document"]+item["clause"] for item in missing_locators)
                 + "；不以其他段落代替，不能据此判断原件不存在该段。")
        headings_skipped = 0
        if not explicit_locators:
            headings_skipped = sum(heading_fragment(row["content"]) for row in rows)
            rows = [row for row in rows if not heading_fragment(row["content"])]
        counts = [collections.Counter(tokens(row["title"] + " " + row["heading"] + " " + row["content"])) for row in rows]
        lengths = [sum(count.values()) for count in counts]
        average = sum(lengths)/max(1, len(rows)) or 1
        df = collections.Counter(term for count in counts for term in count)
        language = query_language(scope.ranking_question)
        source_languages = {row['_source'].get('language') for row in rows}
        cross_scoped = bool(requested and language and source_languages == ({'zh'} if language == 'en' else {'en'}))
        ranking_question = scope.ranking_question
        if cross_scoped:
            ranking_question = DOI.sub(' ', PATENT.sub(' ', ranking_question)).strip() or ranking_question
        # The original question keeps its own semantic recall route. A stripped
        # source label is useful for ranking content, but must not replace it.
        queries = [("question", context.question, 1.0)]
        if requested and scope.ranking_question != context.question:
            queries.append(("source_content", scope.ranking_question, 1.0))
        # A literal second question must not lose its topic to several nearly
        # identical hits for the first. Explicit source/locator allocation has
        # precedence; never mix per-document questions in a comparison.
        question_parts = (explicit_question_parts(scope.ranking_question)
                          if len(requested) <= 1 and not explicit_locators and not scope.unscoped_clauses else [])
        for index, part in enumerate(question_parts, 1):
            queries.append((f"question_part_{index}", part, 0.6))
        if context.context_query:
            queries.append(("context", context.context_query, 0.5))
        if context.prediction_query:
            queries.append(("prediction", context.prediction_query, 0.2))
        scores, reasons, rankings, lexical_ids, dense_ids = collections.defaultdict(float), collections.defaultdict(set), {}, set(), set()
        candidate_k = self.config["retrieval"].get("candidate_k", 10)
        model = self.config["embedding"].get("index_version", self.config["embedding"]["model"])
        eligible = [row for row in rows if row["vector"] and row["embed_model"] == model]
        # A whole bilingual comparison can be dominated by its first topic.
        # Rank the literal subquestion within its explicitly named document.
        foreign_segments = {}
        if len(requested) > 1:
            for code in requested:
                segment = DOI.sub(' ', PATENT.sub(' ', scope.segments.get(code, ''))).strip(' 和与及、/ ')
                source_langs = {r['_source'].get('language') for r in rows if code in row_document_ids(r)}
                if not scope.clauses.get(code) and (query_language(segment), source_langs) in (
                        ('zh', {'en'}), ('en', {'zh'})):
                    foreign_segments[code] = segment
        segment_heads = {}
        if len(eligible) != len(rows):
            warn("index_pending", "有已发布资料尚未编码；当前仍可关键词检索，更新向量索引后启用语义检索。", "detail")

        def merge(ranking, key, weight):
            rankings[key] = ranking
            for index, (cid, _) in enumerate(ranking[:candidate_k], 1):
                if not key.startswith('question_part_'):
                    scores[cid] += weight/(60+index)
                reasons[cid].add(key)

        for kind, query, weight in queries:
            ranking = bm25(rows, ranking_question if kind in ("question", "source_content") else query, counts, lengths, average, df)
            lexical_ids.update(cid for cid, _ in ranking)
            merge(ranking, kind + ":keyword", weight)
        question_similarities = {}
        semantic_succeeded = False
        if semantic and eligible:
            try:
                texts = [query for _, query, _ in queries] + list(foreign_segments.values())
                vectors = self.client.embed(texts)
                if len(vectors) != len(texts):
                    raise ValueError("问题向量数量不匹配")
                for code, vector in zip(foreign_segments, vectors[len(queries):]):
                    candidates = [r for r in eligible if code in row_document_ids(r)]
                    segment = foreign_segments[code]
                    if (re.search(r'模拟|试验|实验|测试', segment) and
                            re.search(r'(?:什么|哪种|何种|哪个).{0,8}(?:平台|试验台|实验台)', segment)):
                        apparatus = [r for r in candidates if re.search(
                            r'\b(?:test (?:bench|rig|platform)|experimental (?:setup|platform|rig))\b', r['content'], re.I)]
                        candidates = apparatus or candidates
                    ranking = [(cosine(vector, json.loads(r['vector'])), r['id']) for r in candidates]
                    if ranking:
                        best, cid = max(ranking, key=lambda result: (result[0], result[1]))
                        if best >= self.config['retrieval'].get('scoped_cross_language_min_similarity', 0.35):
                            segment_heads[code] = cid
                threshold = self.config["embedding"].get("min_similarity", 0.5)
                if cross_scoped:
                    threshold = min(threshold, self.config['retrieval'].get('scoped_cross_language_min_similarity',0.35))
                for (kind, _, weight), vector in zip(queries, vectors):
                    ranking = [(row["id"], cosine(vector, json.loads(row["vector"]))) for row in eligible]
                    if kind == 'question':question_similarities = dict(ranking)
                    ranking = sorted((item for item in ranking if item[1] >= threshold), key=lambda item: (-item[1], item[0]))
                    dense_ids.update(cid for cid, _ in ranking)
                    merge(ranking, kind + ":semantic", weight)
                semantic_succeeded = True
            except Exception as error:
                segment_heads.clear()
                warn("semantic_fallback", "语义检索失败，保留关键词检索：" + str(error)[:180])
        order = sorted(scores, key=lambda cid: (-scores[cid], cid))
        # Protect the strongest original-question keyword hit as well as the
        # fused ranking. Dense similarity must not eliminate an exact passage
        # merely because it falls below the embedding threshold.
        question_ids = {cid for key, ranking in rankings.items() if key.startswith("question:") for cid, _ in ranking[:candidate_k]}
        if question_ids:
            keyword_ranking = rankings.get("question:keyword", [])
            first = keyword_ranking[0][0] if keyword_ranking else max(question_ids, key=lambda cid: (scores[cid], cid))
            if cross_scoped:
                # In a named foreign-language document, an identifier token
                # (e.g. GSI-23) is a weak content match. Anchor the actual topic.
                content_ranking = rankings.get('source_content:semantic', []) or rankings.get('question:semantic', [])
                if content_ranking:
                    first = content_ranking[0][0]
            semantic_ranking = rankings.get("question:semantic", []) if not requested and not context.context_query and not context.prediction_query else []
            if semantic_ranking and next(row['doc_id'] for row in rows if row['id'] == first) != next(
                    row['doc_id'] for row in rows if row['id'] == semantic_ranking[0][0]):
                semantic_ranking = []
            leading = list(dict.fromkeys([first] + ([semantic_ranking[0][0]] if semantic_ranking else [])))
            order = leading + [cid for cid in order if cid not in leading]
        lookup = {row["id"]: row for row in rows}
        # Shared multi-digit numbers can anchor cross-language recall without
        # translating or rewriting a question. Keep original-route candidates.
        numbers = set(re.findall(r'(?<![A-Za-z0-9.])\d{2,}(?:\.\d+)?(?![0-9.])', ranking_question))
        if numbers and not requested and not context.context_query and not context.prediction_query and language:
            anchors = [row for row in rows if row['_source'].get('language') == ('en' if language == 'zh' else 'zh')
                and question_similarities.get(row['id'],-1) >= self.config['embedding'].get('min_similarity',0.5)
                and numbers & set(re.findall(r'(?<![A-Za-z0-9.])\d{2,}(?:\.\d+)?(?![0-9.])', row['content']))]
            if anchors:
                anchor = max(anchors, key=lambda row: (question_similarities[row['id']],scores[row['id']],row['id']))['id']
                order = [anchor] + [cid for cid in order if cid != anchor]
                reasons[anchor].add('question:cross_language_number')
        focused_candidate = next((cid for cid in order if cid in question_ids and
                            (_explicit_category_lookup(context, lookup[cid]) or direct_alarm_branches(context, lookup[cid])
                             or direct_inclusion(context, lookup[cid]))), None)
        if focused_candidate:
            order = [focused_candidate] + [cid for cid in order if cid != focused_candidate]
        protected, closed_sources = [], set()
        for code in requested:
            candidates = [row for row in rows if code in row_document_ids(row)]
            if scope.clauses.get(code):
                for clause in scope.clauses[code]:
                    match = next((row for row in candidates if row["_unit"].get("clause") == clause), None)
                    if match:
                        protected.append(match["id"])
                        reasons[match["id"]].add("question:locator")
            elif len(requested) > 1 and candidates:
                segment = scope.segments.get(code, context.question)
                content_segment = DOI.sub(' ',PATENT.sub(' ',segment)).strip(' 和与及、/ ')
                # A and B share a trailing predicate. A's source segment may
                # contain only its label; use the original common predicate.
                if not content_segment:
                    content_segment = ranking_question
                local_context = replace(context, question=code+' '+content_segment)
                ranked = bm25(rows, content_segment, counts, lengths, average, df)
                local_ids = [cid for cid, _ in ranked if code in row_document_ids(lookup[cid])]
                local_ids += [cid for cid in order if cid not in local_ids and code in row_document_ids(lookup[cid])]
                closed = next((cid for cid in local_ids if _explicit_category_lookup(local_context, lookup[cid])
                    or direct_alarm_branches(local_context, lookup[cid]) or direct_inclusion(local_context, lookup[cid])), None)
                head = closed or segment_heads.get(code) or next(iter(local_ids), None)
                if head:
                    protected.append(head)
                    reasons[head].add("question:source_segment")
                    if head == segment_heads.get(code):
                        reasons[head].add("question:source_segment_semantic")
                    if closed:
                        closed_sources.add(code)
        protected = list(dict.fromkeys(protected))
        part_heads, cross_part_alternatives = {}, []
        for index, _ in enumerate(question_parts, 1):
            key = f"question_part_{index}"
            ranking = rankings.get(key+":keyword", [])
            if cross_scoped:
                ranking = rankings.get(key+":semantic", []) or ranking
            elif semantic_succeeded:
                dense = {cid for cid, _ in rankings.get(key+':semantic', [])[:candidate_k]}
                ranking = [(cid, score) for cid, score in ranking if cid in dense]
            if ranking:
                part_heads[index] = ranking[0][0]
                if cross_scoped and len(ranking) > 1:
                    # Cross-language similarity can prefer a general process
                    # description over its explicit qualification. Retain one
                    # additional candidate for each literal question sentence.
                    cross_part_alternatives.append(ranking[1][0])
        if part_heads:
            # Supplement, do not replace the full-question context: keep its
            # anchor and strongest fused candidate before part candidates.
            # Semantic/keyword agreement rejects weak literal filler hits,
            # but is not proof that a passage answers the subquestion.
            original_order = sorted(scores, key=lambda cid: (-scores[cid], cid))
            original_heads = list(dict.fromkeys(order[:1] + original_order))[:2]
            protected = list(dict.fromkeys(protected + original_heads + list(part_heads.values()) + cross_part_alternatives))
        order = protected + [cid for cid in order if cid not in protected]
        parents = collections.defaultdict(list)
        for row in rows:
            parent = row["_unit"].get("parent_id") or row["_unit"].get("clause")
            if parent:
                parents[(row["doc_id"], parent)].append(row)
        out, seen = [], set()
        repeated_count, focused_lookup, focused_branches, focused_inclusion = 0, False, False, False
        budget = self.config["retrieval"].get("max_evidence_chars", 1000)
        evidence_limit = self.config["retrieval"].get("top_k", 3)
        if cross_scoped and question_parts:
            evidence_limit += len(question_parts)
        if order and lookup[order[0]]["_source"].get("language") in ("en","bilingual"):
            budget = self.config["retrieval"].get("max_english_evidence_chars", budget)
            if requested:
                evidence_limit = max(evidence_limit,self.config['retrieval'].get('named_english_top_k',4))
        for cid in order:
            if cid in seen:
                continue
            row = lookup[cid]
            parent = row["_unit"].get("parent_id") or row["_unit"].get("clause")
            siblings = sorted(parents.get((row["doc_id"], parent), [row]), key=lambda item: item["sequence"])
            group,siblings,missing_context = original_group(row,siblings,context_lookup,budget)
            if row['_unit'].get('entity_type')=='translation_auxiliary' and (len(group)<len(siblings)
                    or not any(item['_unit'].get('entity_type')!='translation_auxiliary' for item in group)):
                continue  # A generated translation can never replace its original evidence.
            content = "\n".join(item["content"] for item in group)
            if len(content) > budget:
                continue
            same_source = [item for item in out if item["doc_id"] == row["doc_id"]]
            if cid not in protected and repeated_passage(content, same_source):
                seen.update(item["id"] for item in group)
                repeated_count += 1
                continue
            budget -= len(content)
            seen.update(item["id"] for item in group)
            unit = dict(row["_unit"])
            unit["clause_incomplete"] = not {item['id'] for item in siblings}<={item['id'] for item in group} or bool(missing_context) or any(item["_unit"].get("source_incomplete", False) for item in group)
            unit['required_context_missing']=missing_context
            unit['context_included']=any(item['id'] not in {s['id'] for s in siblings} for item in group)
            attachments=[attachment for item in group for attachment in item['_unit'].get('source_attachments',[])]
            unit['source_attachments']=list({json.dumps(item,sort_keys=True):item for item in attachments}.values())
            if any(item["_unit"].get("source_spans") for item in group):
                unit["source_spans"], offset = [], 0
                for item in group:
                    for span in item["_unit"].get("source_spans", []):
                        unit["source_spans"].append({**span, "start": span["start"]+offset, "end": span["end"]+offset})
                    offset += len(item["content"]) + 1
            unit["parts"] = [{"id": item["id"], "location": item["location"], "pdf_page": item["_unit"].get("pdf_page"),
                              "clause":item['_unit'].get('clause'),"parent_id":item['_unit'].get('parent_id')} for item in group]
            unit["pdf_pages"] = list(dict.fromkeys(page for item in group for page in
                (item["_unit"].get("pdf_pages") or [item["_unit"].get("pdf_page")]) if page))
            if unit["pdf_pages"]:
                unit["pdf_page"] = unit["pdf_pages"][0]
            evidence = {key: row[key] for key in ("id", "doc_id", "source_id", "title", "filename", "version", "equipment", "condition", "sha256", "heading")}
            unknown = [key for key in context.filters if row[key] in ("", "*")]
            evidence.update(content=content, location="；".join(dict.fromkeys(item["location"] for item in group)),
                citation="E" + str(len(out)+1), source_metadata=row["_source"], unit_metadata=unit,
                selection_required=any(item["id"] in protected for item in group) or bool(
                    requested and row['_source'].get('language') in ('en','bilingual') and not same_source),
                match_reasons=sorted(reasons[cid]), applicability={"unknown_fields": unknown,
                    "status": row["_source"].get("applicability_status", "unknown")})
            out.append(evidence)
            if not explicit_locators and not question_parts and len(out) == 1 and not unit["clause_incomplete"] and _explicit_category_lookup(context, row):
                focused_lookup = True
                break
            if not explicit_locators and not question_parts and len(out) == 1 and not unit["clause_incomplete"] and direct_alarm_branches(context, {**row, "content": content}):
                focused_branches = True
                break
            if not explicit_locators and not question_parts and len(out) == 1 and not unit["clause_incomplete"] and direct_inclusion(context, {**row, "content": content}):
                focused_inclusion = True
                break
            if len(requested) > 1 and set(requested) <= closed_sources and all(any(
                    code in row_document_ids(lookup[item["id"]]) and not item["unit_metadata"]["clause_incomplete"]
                    for item in out) for code in requested):
                break
            if len(out) >= evidence_limit:
                break
        if any(e["applicability"]["unknown_fields"] or e["applicability"]["status"] == "unknown" for e in out):
            warn("applicability_unknown", "部分证据的工程适用性未确认；字段为空不代表适用于所有设备和工况。", "note")
        if any(e["unit_metadata"]["clause_incomplete"] for e in out):
            warn("incomplete_evidence", "部分原文未完整取回或来源边界待核对，已标记片段不完整，请核对全文。")
        uncovered_documents = [code for code in requested if code in available and not any(
            code in row_document_ids(lookup[item["id"]]) for item in out)]
        uncovered_locators = [{"document": code, "clause": clause} for code, clauses in scope.clauses.items()
            for clause in clauses if {"document": code, "clause": clause} not in missing_locators and code in available and not any(
                code in row_document_ids(lookup[item["id"]]) and (item["unit_metadata"].get("clause") == clause
                    or any(part.get('clause')==clause for part in item['unit_metadata']['parts']))
                and not item["unit_metadata"]["clause_incomplete"] for item in out)]
        if uncovered_documents or uncovered_locators:
            warn("required_evidence_uncovered", "当前证据预算或检索结果未覆盖全部指定资料/段落；返回已有原文，不生成完整结论。")
        selected_ids = {part['id'] for item in out for part in item['unit_metadata']['parts']}
        unselected_parts = [index for index in range(1, len(question_parts)+1)
                            if part_heads.get(index) not in selected_ids]
        if unselected_parts:
            warn("question_part_candidates_unselected", "部分子问未选入独立检索候选；这不代表已有原文未覆盖这些子问，仍需逐项核对。", "detail")
        return out, warnings, {"lexical_candidates": len(lexical_ids), "semantic_candidates": len(dense_ids),
                               "vector_ready": len(eligible), "context": context.public(), "notices": notices,
                               "repeated_passages_skipped": repeated_count, "focused_category_lookup": focused_lookup,
                               "focused_condition_lookup": focused_branches,
                               "focused_inclusion_lookup": focused_inclusion,
                               "question_part_count": len(question_parts),
                               "unselected_question_part_indices": unselected_parts,
                               "requested_document_ids": requested, "missing_document_ids": missing,
                               "requested_source_locators": scope.clauses,
                               "heading_fragments_skipped": headings_skipped,
                               "missing_source_locators": missing_locators, "uncovered_source_locators": uncovered_locators,
                               "uncovered_document_ids": uncovered_documents, "ambiguous_source_locators": scope.unscoped_clauses}
