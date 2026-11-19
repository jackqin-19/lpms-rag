"""Conservative evidence selection rules; no generated text becomes evidence."""
import re
from rag_system.retrieval.scope import patent_ids, document_ids, registered_code


def row_patent_ids(row):
    # A reference mentioned in a title is not the document's authoritative ID.
    # Prefer registered code/version, then filename, then an unambiguous title.
    for value in (row["_source"].get("code", ""), row.get("version", ""),
                  row.get("filename", ""), row.get("title", "")):
        identifiers = patent_ids(str(value))
        if len(identifiers) == 1:
            return set(identifiers)
    return set()


def row_document_ids(row):
    for value in (row['_source'].get('code', ''), row.get('version', ''),
                  row.get('filename', ''), row.get('title', '')):
        identifiers = document_ids(str(value))
        if len(identifiers) == 1:
            return set(identifiers)
    for value in (row['_source'].get('code', ''), row.get('version', '')):
        code = registered_code(value)
        if code:
            return {code}
    return set()


def text_key(text):
    # Normalize layout whitespace only. Preserve decimal points, operators,
    # unit case, parentheses and step numbers, which can change the meaning.
    # The old alphanumeric-only key incorrectly made 1.0 and 10 identical.
    text = re.sub(r"(?<=[\u4e00-\u9fff])\s+(?=[\u4e00-\u9fff])", "", text)
    return re.sub(r"\s+", " ", text).strip()


def repeated_passage(content, selected):
    key = text_key(content)
    return any(key == text_key(item["content"]) or
               (len(key) >= 40 and key in text_key(item["content"])) for item in selected)


def heading_fragment(content):
    text = content.strip()
    return (len(text) <= 32 and bool(re.fullmatch(r"[\u4e00-\u9fffA-Za-z ]+(?:提取|流程|步骤|方法|示意)[:：]", text))
            and not re.search(r"若|如果|只有|仅|不得|必须|条件|工况|满足|除非", text))


def direct_alarm_branches(context, row):
    """A narrow, source-scoped lookup with both complete branches in one quote.

    This is a transparent LPMS query rule, not a general semantic entailment
    test. Numeric thresholds, explanations and multi-source questions stay on
    the ordinary multi-evidence path.
    """
    question = context.question
    requested = patent_ids(question)
    if (len(requested) != 1 or requested[0] not in row_patent_ids(row)
            or context.context_query or context.prediction_query
            or "分别" not in question or "报警" not in question
            or re.search(r"为什么|原因|原理|区别|比较|阈值|数值|多少|步骤|依据是否", question)):
        return False
    match = re.search(r"(?:满足[和与或、]不满足|不满足[和与或、]满足)([\u4e00-\u9fff]{2,16}?)(?:时|的情况下|，|,)", question)
    if not match:
        return False
    condition = re.escape(match.group(1))
    parts = re.split(r"[；;。]", row["content"].replace("所述", ""))
    def has_branch(negative):
        predicate = r"工况信息不满足" if negative else r"工况信息满足"
        return any(re.search(predicate + condition, part) and "振动信息满足" in part
                   and "预设条件" in part and "生成" in part and "报警信号" in part
                   and not re.search(r"不(?:应|得|会|能)?生成|未生成|禁止|不得报警|不报警", part) for part in parts)
    return has_branch(False) and has_branch(True)


def direct_inclusion(context, row):
    """Use one intact, explicitly enumerated inclusion list for a simple lookup.

    Preserve 'at least one' and other qualifiers in the original paragraph.
    Questions requesting methods, locations or extra explanations do not match.
    """
    requested = patent_ids(context.question)
    if (len(requested) != 1 or requested[0] not in row_patent_ids(row)
            or context.context_query or context.prediction_query
            or re.search(r"为什么|原因|如何|怎么|怎样|所有|全部|完整|比较|区别|阈值", context.question)):
        return False
    match = re.search(r"(?:的)?([\u4e00-\u9fff]{2,12}?)(?:可以|可)?包括哪些(?:来源|内容|信息|项目|部分)[？?。]?$", context.question)
    if not match:
        return False
    subject = match.group(1).removeprefix("的")
    text = row["content"].replace("所述", "")
    return subject + "包括" in text and "、" in text and ("以及" in text or "和" in text or "及" in text)
