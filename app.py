"""Local Django/DRF and React workspace entry point."""
import os
os.environ.setdefault('DJANGO_SETTINGS_MODULE','backend.config.settings')
from django.core.asgi import get_asgi_application
from rag_system.config import load_config

app = get_asgi_application()

if __name__ == "__main__":
    import uvicorn
    config = load_config()
    uvicorn.run(app, host=config.get("host", "127.0.0.1"), port=config.get("port", 8765))
