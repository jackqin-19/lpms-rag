"""HTTP boundary only. All use cases can be called without starting a web server."""
import base64
import binascii
from contextlib import asynccontextmanager
import json
import os
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from rag_system import __version__
from rag_system.application import Rag
from rag_system.config import ROOT, load_config
from rag_system.contracts import AskRequest, IngestRequest, PublishRequest, WithdrawRequest


def create_app(config=None, database=None, client=None):
    config = config or load_config()

    @asynccontextmanager
    async def lifespan(app):
        app.state.rag = Rag(config, database=database or os.environ.get("RAG_DATABASE"), client=client)
        yield

    app = FastAPI(title="本地专业知识库与RAG", version=__version__, lifespan=lifespan,
        description="资料处理、版本管理、上下文检索与本地模型联调；发布不代表工程适用性审定")
    app.mount("/static", StaticFiles(directory=ROOT / "web"), name="static")

    @app.middleware("http")
    async def local_requests(request: Request, call_next):
        if request.method == "POST" and request.headers.get("origin"):
            if request.headers["origin"] != "http://" + request.headers.get("host", ""):
                return JSONResponse({"detail": "仅接受同源本地请求"}, status_code=403)
        try:
            length = int(request.headers.get("content-length", "0"))
        except ValueError:
            return JSONResponse({"detail": "请求长度无效"}, status_code=400)
        if length < 0 or length > 28_000_000:
            return JSONResponse({"detail": "请求超过大小限制"}, status_code=413)
        return await call_next(request)

    @app.exception_handler(ValueError)
    async def value_error(request, error):
        return JSONResponse({"detail": str(error)}, status_code=400)

    @app.get("/")
    def home():
        return FileResponse(ROOT / "web" / "index.html")

    @app.get("/api/status")
    def status():
        return {**app.state.rag.status(), "process_pid": os.getpid(), "app_version": __version__}

    @app.get("/api/documents")
    def documents():
        return app.state.rag.documents()

    @app.get("/api/collection")
    def collection():
        def read(name, default):
            path = ROOT / "knowledge_sources" / name
            return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default
        # Historic counts are not exposed as current accepted knowledge.
        return {"count": {}, "sources": read("registry.json", []),
                "pending": read("supplementary_sources.json", []), "case_notice": read("case_notice.json", {})}

    @app.get("/api/document/{document_id}")
    def document(document_id: str):
        try:
            return app.state.rag.document(document_id)
        except ValueError as error:
            raise HTTPException(404, str(error)) from error

    @app.get("/api/document/{document_id}/history")
    def history(document_id: str):
        document = app.state.rag.document(document_id)
        return {"versions": [row for row in app.state.rag.documents() if row["source_id"] == document["source_id"]],
                "events": app.state.rag.repository.events(document_id)}

    @app.get("/api/document/{document_id}/export")
    def export(document_id: str, format: Literal["json", "md"] = "json"):
        knowledge = app.state.rag.knowledge
        if format == "md":
            return Response(knowledge.export_markdown(document_id), media_type="text/markdown",
                headers={"Content-Disposition": f'attachment; filename="knowledge-{document_id}.md"'})
        return JSONResponse(knowledge.export(document_id), headers={"Content-Disposition": f'attachment; filename="knowledge-{document_id}.json"'})

    @app.get("/api/original/{document_id}")
    def original(document_id: str):
        try:
            document = app.state.rag.document(document_id)
            path = app.state.rag.repository.original_path(document)
            if not path.is_file():
                raise ValueError("原件不存在")
            return FileResponse(path, filename=document["filename"])
        except ValueError as error:
            raise HTTPException(404, str(error)) from error

    @app.post("/api/ingest")
    def ingest(data: IngestRequest):
        try:
            raw = base64.b64decode(data.content_base64, validate=True)
        except binascii.Error as error:
            raise HTTPException(400, "文件编码无效") from error
        try:
            return app.state.rag.ingest(data.filename, raw, data.title, data.version,
                data.equipment, data.condition, metadata=data.metadata.model_dump())
        except ValueError:
            raise
        except Exception as error:
            raise HTTPException(400, "资料解析失败，请检查格式、加密或文件完整性：" + str(error)[:200]) from error

    @app.post("/api/publish")
    def publish(data: PublishRequest):
        if not data.reviewed:
            raise HTTPException(400, "请先核对正文、出处、版本和适用范围")
        return app.state.rag.publish(data.document_id, acknowledge_warnings=data.acknowledge_warnings,
            count_as_qualified=data.count_as_qualified, review_note=data.review_note)

    @app.post("/api/withdraw")
    def withdraw(data: WithdrawRequest):
        return app.state.rag.withdraw(data.document_id, data.reason)

    @app.post("/api/reindex")
    def reindex():
        try:
            return app.state.rag.reindex()
        except Exception as error:
            raise HTTPException(503, "索引更新失败：" + str(error)[:250]) from error

    @app.post("/api/retrieve")
    def retrieve(data: AskRequest):
        return app.state.rag.qa.ask(data.model_copy(update={"generate": False}))

    @app.post("/api/ask")
    def ask(data: AskRequest):
        return app.state.rag.qa.ask(data)

    return app
