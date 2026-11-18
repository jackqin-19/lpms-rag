"""Evaluate immutable committed RAG code against the current local corpus.

No checkout/reset, ingestion, server launch or model download. Source snapshots
and full results stay under ignored output/evaluations for reproducibility.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path
import re
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.dont_write_bytecode = True


def verify_snapshot(snapshot, archive):
    """A revision marker alone cannot prove reused source files are unchanged."""
    with zipfile.ZipFile(io.BytesIO(archive)) as bundle:
        expected = {name: bundle.read(name) for name in bundle.namelist() if not name.endswith("/")}
    for name, content in expected.items():
        path = (snapshot / name).resolve()
        if not path.is_relative_to(snapshot.resolve()) or not path.is_file() or path.read_bytes() != content:
            raise ValueError("代码快照与指定提交不一致：" + name)
    extra = {str(path.relative_to(snapshot)).replace("\\", "/") for path in (snapshot / "rag_system").rglob("*.py")} - set(expected)
    if extra:
        raise ValueError("代码快照含提交之外的Python文件")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--suite", type=Path, default=ROOT / "docs/evaluation/public_patents_v2.json")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--generate", action="store_true")
    parser.add_argument("--aliases", action="store_true")
    args = parser.parse_args()
    output = args.output.resolve()
    store = (ROOT / "output/evaluations").resolve()
    if not output.is_relative_to(store) or output.exists():
        parser.error("使用output/evaluations中的新文件名，不能覆盖已有报告")
    database = ROOT / "data/knowledge.db"
    if not database.is_file():
        parser.error("知识库不存在；不创建或导入评测知识")
    commit = subprocess.check_output(["git", "rev-parse", "--verify", "--end-of-options", args.revision+"^{commit}"], cwd=ROOT, text=True).strip()
    if not re.fullmatch(r"[0-9a-f]{40,64}", commit):
        raise ValueError("提交标识无效")
    snapshot = (store / ("code_"+commit[:12])).resolve()
    if not snapshot.is_relative_to(store):
        raise ValueError("代码快照路径超出指定目录")
    archive = subprocess.check_output(["git", "archive", "--format=zip", commit, "rag_system", "config.json"], cwd=ROOT)
    if snapshot.exists():
        if (snapshot / "revision.txt").read_text(encoding="utf-8") != commit:
            raise ValueError("已有快照标识不匹配；不覆盖文件")
    else:
        snapshot.mkdir(parents=True)
        with zipfile.ZipFile(io.BytesIO(archive)) as bundle:
            for name in bundle.namelist():
                if not (snapshot / name).resolve().is_relative_to(snapshot):
                    raise ValueError("快照包含不安全路径")
            bundle.extractall(snapshot)
        (snapshot / "revision.txt").write_text(commit, encoding="utf-8")
    verify_snapshot(snapshot, archive)
    # Import old modules first in this separate process. Importing the current
    # evaluator afterwards reuses those modules, without mixing implementations.
    sys.path.insert(0, str(snapshot))
    from rag_system.application import Rag
    from rag_system.config import load_config
    import rag_system.application as implementation
    if not Path(implementation.__file__).resolve().is_relative_to(snapshot):
        raise RuntimeError("没有加载隔离版本，停止评测")
    sys.path.insert(0, str(ROOT / "scripts"))
    import evaluate_rag as evaluation
    evaluator = ROOT / "scripts/evaluate_rag.py"
    evaluator_sha = hashlib.sha256(evaluator.read_bytes()).hexdigest()
    config = load_config()
    before = evaluation.environment_snapshot(config, snapshot)
    suite = json.loads(args.suite.read_text(encoding="utf-8"))
    if args.aliases:
        suite = evaluation.alias_suite(suite)
    report = evaluation.run_suite(Rag(config, database=database), suite, args.generate)
    report.update(created_at=datetime.now(timezone.utc).isoformat(), config=config, **before,
        evaluator_sha256=evaluator_sha,
        run_consistent=before == evaluation.environment_snapshot(config, snapshot)
            and evaluator_sha == hashlib.sha256(evaluator.read_bytes()).hexdigest(),
        commit=commit, code_dirty=False, execution_kind="isolated_git_snapshot")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({key: report[key] for key in ("passed", "failed", "pending", "total", "run_consistent")}, ensure_ascii=False))
    return 1 if report["failed"] or not report["run_consistent"] else 0


if __name__ == "__main__":
    sys.exit(main())
