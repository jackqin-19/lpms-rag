"""Stable Windows launcher entry point; HTTP handlers live in rag_system/api.py."""
from rag_system.api import create_app
from rag_system.config import load_config

app = create_app()

if __name__ == "__main__":
    import uvicorn
    config = load_config()
    uvicorn.run(app, host=config.get("host", "127.0.0.1"), port=config.get("port", 8765))
