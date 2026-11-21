"""Repeatable local evaluation; never ingest or publish evaluation text.

Checks locate frozen source passages and software constraints. They do NOT
automatically judge engineering applicability or support of every model claim.
Detailed reports stay in an ignored local output directory.
"""
import argparse
import copy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from rag_system.application import Rag
from rag_system.config import load_config
from rag_system.models.client import REFUSAL


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def environment_snapshot(config, code_root=ROOT):
    code_root = Path(code_root)
    code = fingerprint({str(path.relative_to(code_root)): hashlib.sha256(path.read_bytes()).hexdigest()
                        for path in sorted((code_root / "rag_system").rglob("*.py"))})
    signatures = {"embedding": None, "answer": None}
    embed_url = urllib.parse.urlparse(config["embedding"]["base_url"])
    answer_url = urllib.parse.urlparse(config["llm"]["base_url"])
    if embed_url.hostname in ("localhost", "127.0.0.1", "::1"):
        try:
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            with opener.open(config["embedding"]["base_url"].rstrip("/")+"/api/tags", timeout=10) as response:
                tags = json.load(response).get("models", [])
            digests = {item.get("name", item.get("model")): item.get("digest") for item in tags}
            for kind, name in (("embedding", config["embedding"]["model"]), ("answer", config["llm"]["model"])):
                if kind == "answer" and (embed_url.hostname, embed_url.port) != (answer_url.hostname, answer_url.port):
                    continue
                signatures[kind] = digests.get(name) or digests.get(name+":latest")
        except (OSError, ValueError):
            pass  # Other model adapters may not expose digests; do not invent one.
    return {"code_sha256": code, "model_signatures": signatures}


def evidence_groups(case):
    return ([{"source": case["source"], "clauses": group} for group in case.get("required_groups", [])]
            + case.get("required_evidence", []))


def matches_group(version, metadata, group):
    """Freeze a patent clause or a JATS paragraph, always in its source version."""
    locators=[metadata,*metadata.get('parts',[])]
    return version == group["source"] and any(
        locator.get("clause") in group.get("clauses", [])
        or locator.get("parent_id") in group.get("parents", []) for locator in locators)


def alias_suite(suite):
    """Derive query-only aliases independently of the production normalizer.

    Preserve source/locator expectations. These are same-family robustness
    checks, not additional independent business questions or new knowledge.
    """
    result = {**copy.deepcopy(suite), "id": suite["id"]+"-identifier-aliases", "cases": []}
    pattern = re.compile(r"CN(\d{7,12})([A-Z]\d?)")
    formats = {
        "lower": lambda match: match.group().lower(),
        "spaced": lambda match: "CN " + match.group(1) + " " + match.group(2),
        "fullwidth": lambda match: "".join(chr(ord(c)+0xFEE0) for c in match.group()),
    }
    for case in suite["cases"]:
        if not pattern.search(case["question"]):
            continue
        for name, transform in formats.items():
            variant = copy.deepcopy(case)
            variant.update(id=case["id"]+"-"+name, derived_from=case["id"],
                           question=pattern.sub(transform, case["question"]))
            result["cases"].append(variant)
    result["purpose"] = "公开号大小写、空格和全角的同题变体；只改变问题，不改变预期出处。"
    return result


def check_case(case, result, generated):
    evidence = result["evidence"]
    checks = []

    def add(name, passed):
        checks.append({"check": name, "passed": bool(passed)})

    if case.get("source"):
        add("source_scope", all(item["version"] == case["source"] for item in evidence))
    if case.get("sources_allowed"):
        add("source_scope", all(item["version"] in case["sources_allowed"] for item in evidence))
    for index, group in enumerate(evidence_groups(case), 1):
        matches = [item for item in evidence if matches_group(item["version"], item["unit_metadata"], group)]
        add(f"required_group_{index}", any(not item["unit_metadata"].get("clause_incomplete")
            and not item["unit_metadata"].get("source_incomplete") for item in matches))
    for clause, pages in case.get("required_pages", {}).items():
        add("pages_" + clause, any(item["unit_metadata"].get("clause") == clause
            and item["unit_metadata"].get("pdf_pages") == pages for item in evidence))
    if "max_evidence" in case:
        add("evidence_count", len(evidence) <= case["max_evidence"])
    if case.get("expect_empty"):
        add("empty_for_missing_source", not evidence)
    if case.get("expect_refusal") and not generated:
        checks.append({"check": "explicit_refusal", "passed": None, "reason": "未启用生成，本次不判断回答拒答"})
    if generated:
        add("generation_or_missing_evidence", result["mode"] in case.get("allowed_modes", ("本地模型生成", "缺少证据")))
        if case.get("expect_refusal"):
            add("explicit_refusal", result["answer"] == REFUSAL or (not evidence and result["mode"] == "缺少证据"))
        elif evidence_groups(case):
            add("not_refused", result["answer"] != REFUSAL and bool(evidence))
            refs = set(re.findall(r"\[(E\d+)\]", result["answer"]))
            add("valid_reference_ids", bool(refs) and refs <= {item["citation"] for item in evidence})
        for index, alternatives in enumerate(case.get("answer_markers", []), 1):
            add(f"answer_marker_{index}", any(marker in result["answer"] for marker in alternatives))
    return checks


def validate_suite(suite, rows):
    cases = suite.get("cases", [])
    if not cases or len({case["id"] for case in cases}) != len(cases):
        raise ValueError("评测问题不能为空，编号必须唯一")
    for code, sha in suite["sources"].items():
        source_rows = [row for row in rows if row["version"] == code and row["sha256"] == sha]
        if not source_rows:
            raise ValueError(f"评测资料缺失或原件指纹已变化：{code}；本次不能作同库对照")
    previous = set()
    for case in cases:
        if any(case_id not in previous for case_id in case.get("history_from", [])):
            raise ValueError("追问只能引用本轮已运行的前题：" + case["id"])
        previous.add(case["id"])
        if not evidence_groups(case) and not case.get("expect_refusal"):
            raise ValueError("每题必须有必要证据组或资料不足预期：" + case["id"])
        for group in evidence_groups(case):
            if not (group.get("clauses") or group.get("parents")) or not any(
                    matches_group(row["version"], json.loads(row["metadata"]), group) for row in rows):
                raise ValueError("必要证据组未在当前发布库找到：" + case["id"])


def run_suite(rag, suite, generated=False):
    rows = rag.repository.published_units()
    validate_suite(suite, rows)
    snapshot = [{"id": row["id"], "sha256": row["sha256"], "content_sha256": hashlib.sha256(row["content"].encode()).hexdigest(),
                 "metadata": row["metadata"], "embed_model": row["embed_model"], "vector_sha256": hashlib.sha256((row["vector"] or "").encode()).hexdigest()}
                for row in sorted(rows, key=lambda row: row["id"])]
    results = []
    for case in suite["cases"]:
        try:
            inputs = copy.deepcopy(case.get("inputs", {}))
            if case.get("history_from"):
                history = []
                for case_id in case["history_from"]:
                    previous = next(item for item in results if item["id"] == case_id)
                    if "result" not in previous:
                        raise ValueError("追问前题未完成：" + case_id)
                    history.append({"role": "user", "content": previous["question"]})
                    if generated:
                        history.append({"role": "assistant", "content": previous["result"]["answer"]})
                inputs["history"] = history
            result = rag.ask(case["question"], generate=generated, **inputs)
            checks = check_case(case, result, generated)
            assessed = [item["passed"] for item in checks if item["passed"] is not None]
            results.append({"id": case["id"], "group": case["group"], "question": case["question"],
                "derived_from": case.get("derived_from"),
                "passed": all(assessed) if assessed else None, "checks": checks,
                "answer_review": "not_reviewed" if generated else "not_generated", "result": result})
        except Exception as error:
            results.append({"id": case["id"], "passed": False, "error": str(error)[:500]})
        status = results[-1]["passed"]
        print(case["id"], "PENDING" if status is None else "PASS" if status else "FAIL", flush=True)
    return {"suite": suite["id"], "suite_purpose": suite.get("purpose", ""), "suite_sha256": fingerprint(suite), "snapshot_sha256": fingerprint(snapshot),
            "generated": generated, "cases": results, "passed": sum(item["passed"] is True for item in results),
            "failed": sum(item["passed"] is False for item in results), "pending": sum(item["passed"] is None for item in results),
            "total": len(results), "note": "仅自动检查冻结出处、数量和软件边界；逐结论支持与工程适用性未经自动验证。"}


def compare_reports(current, baseline):
    compatible = all(current[key] == baseline[key] for key in ("suite_sha256", "snapshot_sha256", "generated"))
    compatible = compatible and all(current.get("config", {}).get(key) == baseline.get("config", {}).get(key)
                                    for key in ("llm", "embedding"))
    compatible = compatible and current.get("model_signatures") == baseline.get("model_signatures")
    compatible = compatible and current.get("evaluator_sha256") == baseline.get("evaluator_sha256")
    if current.get("run_consistent") is False or baseline.get("run_consistent") is False:
        raise ValueError("评测运行期间代码或模型发生变化，不能作稳定版本对照")
    if not compatible:
        raise ValueError("问题集、发布库快照、模型配置/指纹或生成模式不同，不能作直接回归对照")
    before = {case["id"]: case for case in baseline["cases"]}
    check_regressions = []
    for case in current["cases"]:
        previous_checks = {item["check"]: item["passed"] for item in before[case["id"]].get("checks", [])}
        for item in case.get("checks", []):
            if previous_checks.get(item["check"]) is True and item["passed"] is False:
                check_regressions.append({"id": case["id"], "check": item["check"]})
    return {"regressions": [case["id"] for case in current["cases"] if before[case["id"]]["passed"] is True and case["passed"] is False],
            "improved": [case["id"] for case in current["cases"] if before[case["id"]]["passed"] is False and case["passed"] is True],
            "check_regressions": check_regressions}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--suite", type=Path, default=ROOT / "docs/evaluation/public_patents_v2.json")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--baseline", type=Path)
    parser.add_argument("--generate", action="store_true")
    parser.add_argument("--aliases", action="store_true", help="从同一题派生公开号形式变体；不视作独立业务题")
    args = parser.parse_args()
    output = args.output.resolve()
    if not output.is_relative_to((ROOT / "output").resolve()):
        parser.error("完整结果仅允许写入本机output目录，不写入Git文档区")
    if output.exists():
        parser.error("结果文件已存在，请使用新文件名保留历史记录")
    config = load_config()
    suite = json.loads(args.suite.read_text(encoding="utf-8"))
    if args.aliases:
        suite = alias_suite(suite)
    before = environment_snapshot(config)
    evaluator_sha = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    rag = Rag(config)
    if not rag.documents():
        parser.error("PostgreSQL知识库为空；评测不会自动导入资料")
    report = run_suite(rag, suite, args.generate)
    report.update(created_at=datetime.now(timezone.utc).isoformat(), config=config,
                  **before, evaluator_sha256=evaluator_sha,
                  run_consistent=before == environment_snapshot(config) and evaluator_sha == hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                  commit=subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
                  code_dirty=bool(subprocess.check_output(["git", "status", "--porcelain"], cwd=ROOT, text=True)))
    if args.baseline:
        report["comparison"] = compare_reports(report, json.loads(args.baseline.read_text(encoding="utf-8")))
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({key: report[key] for key in ("passed", "failed", "pending", "total", "note")}, ensure_ascii=False))
    if "comparison" in report:
        print(json.dumps(report["comparison"], ensure_ascii=False))
    return 1 if report["failed"] else 0


if __name__ == "__main__":
    sys.exit(main())
