"""Optional real-model smoke check in a temporary store; no engineering validation."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
import urllib.request

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from rag_system.application import Rag
from rag_system.config import load_config


def main(start_runtime=False):
    config = load_config()
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    runtime = Path(config["runtime"])
    env = os.environ.copy()
    env.update(OLLAMA_MODELS=str(runtime / "models"), OLLAMA_HOST="127.0.0.1:11434",
        OLLAMA_NO_CLOUD="1", OLLAMA_CONTEXT_LENGTH="4096", OLLAMA_NUM_PARALLEL="1",
        OLLAMA_MAX_LOADED_MODELS="2", OLLAMA_FLASH_ATTENTION="1", OLLAMA_KV_CACHE_TYPE="q8_0")

    def available():
        try:
            with opener.open("http://127.0.0.1:11434/api/version", timeout=1) as response:
                return response.status == 200
        except OSError:
            return False

    owned_process = None
    with TemporaryDirectory(prefix="rag-real-model-check-") as temp:
        with (Path(temp) / "runtime.log").open("wb") as log:
            try:
                if not available():
                    if not start_runtime:
                        raise RuntimeError("本地Ollama未运行；启动已有服务后重试，或明确使用--start-runtime")
                    owned_process = subprocess.Popen([str(runtime / "ollama" / "ollama.exe"), "serve"],
                        env=env, stdout=log, stderr=log, creationflags=subprocess.CREATE_NO_WINDOW)
                    for _ in range(40):
                        if available():
                            break
                        if owned_process.poll() is not None:
                            raise RuntimeError("本次测试启动的Ollama已退出，请检查模型运行环境")
                        time.sleep(0.5)
                    if not available():
                        raise RuntimeError("Ollama启动超时")
                with opener.open("http://127.0.0.1:11434/api/tags", timeout=5) as response:
                    names = {row["name"] for row in json.load(response)["models"]}
                if config["llm"]["model"] == "rag-qwen3:8b" and "rag-qwen3:8b" not in names:
                    if "qwen3:8b" not in names:
                        raise RuntimeError("缺少本地qwen3:8b权重，不自动下载")
                    subprocess.run([str(runtime / "ollama" / "ollama.exe"), "create", "rag-qwen3:8b", "-f", str(ROOT / "Modelfile")],
                        env=env, stdout=log, stderr=log, check=True, timeout=90, creationflags=subprocess.CREATE_NO_WINDOW)
                rag = Rag(config, database=Path(temp) / "check.db")
                text = "# 软件联调示例\n此资料仅用于软件测试，不是核电工程依据。示例要求核对资料版本、来源位置和引用编号。"
                result = rag.ingest("软件联调示例.md", text.encode(), version="software-test-only",
                    metadata={"source_kind": "reference", "usage_note": "软件联调模拟文本，不作为项目知识或工程依据"})
                rag.publish(result["id"])
                print("Temporary store prepared. Testing real CPU embedding...", flush=True)
                index = rag.reindex()
                print("Real embedding completed. Testing configured local chat model...", flush=True)
                answer = rag.ask("这份软件联调示例要求核对哪些项目？")
                report = {"index": index, "mode": answer["mode"], "evidence_count": len(answer["evidence"]),
                    "answer": answer["answer"], "warnings": answer["warnings"], "usage": answer["stats"]["usage"],
                    "scope": "真实模型接口的软件冒烟检查；全部资料为临时模拟文本，不是专业效果评测"}
                print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)
                if answer["mode"] != "本地模型生成":
                    raise RuntimeError("真实模型未完成带引用生成，请检查上面的回退原因")
            finally:
                if owned_process is not None:
                    for model in (config["llm"]["model"], config["embedding"]["model"]):
                        try:
                            subprocess.run([str(runtime / "ollama" / "ollama.exe"), "stop", model], env=env,
                                stdout=log, stderr=log, timeout=15, creationflags=subprocess.CREATE_NO_WINDOW)
                        except (OSError, subprocess.TimeoutExpired):
                            pass
                    owned_process.terminate()
                    try:
                        owned_process.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        owned_process.kill()
                        owned_process.wait(timeout=5)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start-runtime", action="store_true", help="测试期间启动已有本地Ollama；仅停止本次启动的服务")
    main(parser.parse_args().start_runtime)
