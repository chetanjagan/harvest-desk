"""The web server: serves the page and streams agent events to it."""
import asyncio
import json
import logging
import time
from pathlib import Path
from typing import AsyncIterator

from fastapi import FastAPI, HTTPException, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import agents, config
from .chats import Chats
from .library import Library
from .ollama import Ollama, OllamaError

STATIC = Path(__file__).parent / "static"
log = logging.getLogger("harvest")
MAX_UPLOAD = 20 * 1024 * 1024


class Question(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    chat_id: str | None = None
    language: str = "English"


class ModelChoice(BaseModel):
    agent: str
    model: str


def create_app(ollama: Ollama | None = None, data_dir: Path | None = None) -> FastAPI:
    app = FastAPI(title="Harvest Desk")
    # The app is for this computer only, so refuse requests that arrive under other names.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"])
    ollama = ollama or Ollama()
    library = Library((data_dir or config.DATA_DIR) / "library", ollama)
    chats = Chats((data_dir or config.DATA_DIR) / "chats.db")
    models = config.load_models()
    writing = asyncio.Lock()

    def is_installed(model: str, installed: list[str]) -> bool:
        return model in installed or f"{model}:latest" in installed

    async def add(name: str, data: bytes) -> int:
        async with writing:
            try:
                return await library.add(name, data, models["embedding"])
            except (ValueError, OllamaError) as e:
                raise HTTPException(400, str(e)) from e
            except Exception as e:  # pypdf raises many kinds of error on damaged files
                raise HTTPException(400, f"{name} could not be read. The file may be damaged.") from e

    @app.get("/api/status")
    async def status() -> dict:
        try:
            installed, problem = await ollama.installed(), None
        except OllamaError as e:
            installed, problem = [], str(e)
        return {
            "problem": problem,
            "models": models,
            "installed": installed,
            "missing": [] if problem else sorted({m for m in models.values() if not is_installed(m, installed)}),
            "documents": library.documents(),
            "chats": chats.all(),
            "languages": list(agents.LANGUAGES),
        }

    @app.post("/api/models")
    async def choose_model(choice: ModelChoice) -> dict:
        if choice.agent not in ("retrieval", "reasoning", "response"):
            raise HTTPException(400, "Unknown agent.")
        models[choice.agent] = choice.model
        config.save_models(models)
        return models

    @app.post("/api/documents")
    async def upload(file: UploadFile) -> dict:
        name = Path((file.filename or "").replace("\\", "/")).name
        if not name.lower().endswith((".pdf", ".md", ".txt")):
            raise HTTPException(400, "Add a PDF, Markdown or text file.")
        data = await file.read(MAX_UPLOAD + 1)
        if len(data) > MAX_UPLOAD:
            raise HTTPException(400, "That file is larger than 20 MB.")
        return {"name": name, "passages": await add(name, data)}

    @app.post("/api/samples")
    async def samples() -> dict:
        for path in sorted(config.SAMPLE_DIR.glob("*.md")):
            await add(path.name, path.read_bytes())
        return {"documents": library.documents()}

    @app.get("/api/documents/{name}")
    async def read(name: str) -> dict:
        if not (passages := library.read(name)):
            raise HTTPException(404, f"{name} is not in the library.")
        return {"name": name, "passages": passages}

    @app.delete("/api/documents/{name}")
    async def remove(name: str) -> dict:
        async with writing:
            library.remove(name)
        return {"documents": library.documents()}

    @app.get("/api/chats/{chat_id}")
    async def open_chat(chat_id: str) -> dict:
        return {"turns": chats.turns(chat_id)}

    @app.delete("/api/chats/{chat_id}")
    async def delete_chat(chat_id: str) -> dict:
        chats.remove(chat_id)
        return {"chats": chats.all()}

    def stream(events: AsyncIterator[dict]) -> StreamingResponse:
        async def lines():
            try:
                async for event in events:
                    yield json.dumps(event, ensure_ascii=False) + "\n"
            except OllamaError as e:
                log.warning("Stopped: %s", e)
                yield json.dumps({"type": "error", "message": str(e)}) + "\n"

        return StreamingResponse(lines(), media_type="application/x-ndjson")

    @app.post("/api/ask")
    async def ask(body: Question) -> StreamingResponse:
        if body.language not in agents.LANGUAGES:
            raise HTTPException(400, "Unknown language.")

        async def events():
            history = chats.turns(body.chat_id) if body.chat_id else []
            seen, started = [], time.perf_counter()
            async for event in agents.answer(body.question, history, library, ollama, dict(models), body.language):
                seen.append(event)
                if event["type"] != "done":
                    yield event
            # Saved before the page hears "done", so the chat list is up to date by then.
            yield {"type": "saved", "chat_id": chats.save(body.chat_id, body.question, seen)}
            yield seen[-1]
            log.info("Answered in %.1f s, evidence found: %s", time.perf_counter() - started, seen[-1]["answered"])

        return stream(events())

    @app.post("/api/compare")
    async def compare(body: Question) -> StreamingResponse:
        return stream(agents.single_model(body.question, library, ollama, models["reasoning"]))

    app.mount("/static", StaticFiles(directory=STATIC), name="static")

    @app.get("/")
    async def page() -> FileResponse:
        return FileResponse(STATIC / "index.html")

    return app
