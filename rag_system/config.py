"""Configuration and paths, independent of HTTP and inference implementations."""
import copy
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load_config(path=None):
    config = json.loads(Path(path or ROOT / "config.json").read_text(encoding="utf-8"))
    for section in ("llm", "embedding", "retrieval"):
        if not isinstance(config.get(section), dict):
            raise ValueError(f"配置缺少 {section}")
    if config.get("host", "127.0.0.1") not in ("127.0.0.1", "localhost", "::1"):
        raise ValueError("当前版本仅支持本机监听；项目环境部署需先配置身份与权限")
    return copy.deepcopy(config)
