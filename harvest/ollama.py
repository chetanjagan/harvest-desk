"""A small client for the local Ollama server. Plain HTTP, no framework."""
import json
import logging
from typing import AsyncIterator, TypeVar

import httpx
from pydantic import BaseModel, ValidationError
from pydantic_core import from_json

from .config import CONTEXT_TOKENS, OLLAMA_URL

log = logging.getLogger("harvest")
T = TypeVar("T", bound=BaseModel)


class OllamaError(RuntimeError):
    """Something the person at the screen can act on."""


def _stats(chunk: dict) -> dict:
    """Ollama reports timings in nanoseconds."""
    seconds = chunk.get("eval_duration", 0) / 1e9
    tokens = chunk.get("eval_count", 0)
    return {
        "tokens": tokens,
        "tokens_per_second": round(tokens / seconds, 1) if seconds else None,
        "load_seconds": round(chunk.get("load_duration", 0) / 1e9, 1),
    }


def strict_schema(shape: type[BaseModel]) -> dict:
    """The JSON schema with every field required, so the model can't skip one."""
    schema = shape.model_json_schema()
    for part in [schema, *schema.get("$defs", {}).values()]:
        part["required"] = list(part["properties"])
    return schema


def read_json(text: str, shape: type[T]) -> T:
    """Read a reply, dropping list items that are incomplete instead of refusing everything."""
    start = text.find("{")
    if start < 0:
        raise ValueError("no JSON found")
    data = from_json(text[start:].rstrip().removesuffix("```"), allow_partial=True)
    for _ in range(50):
        try:
            return shape.model_validate(data)
        except ValidationError as e:
            broken = next((x["loc"] for x in e.errors() if len(x["loc"]) > 1), None)
            if not broken:
                raise
            del data[broken[0]][broken[1]]
    raise ValueError("too many incomplete items")


class Ollama:
    def __init__(self, url: str = OLLAMA_URL, transport: httpx.AsyncBaseTransport | None = None):
        # Loading a model from a slow disk can take minutes, so reads wait a long time.
        self.http = httpx.AsyncClient(
            base_url=url, transport=transport, timeout=httpx.Timeout(600, connect=5)
        )
        self._thinks: dict[str, bool] = {}

    async def _post(self, path: str, body: dict) -> dict:
        try:
            reply = await self.http.post(path, json=body)
        except httpx.ConnectError as e:
            raise OllamaError("Ollama is not running. Start the Ollama app, or run: ollama serve") from e
        except httpx.HTTPError as e:
            raise OllamaError(f"Lost the connection to Ollama ({type(e).__name__}).") from e
        if reply.status_code != 200:
            raise OllamaError(self._explain(reply.status_code, reply.text, body.get("model")))
        return reply.json()

    @staticmethod
    def _explain(status: int, text: str, model: str | None) -> str:
        if status == 404 and model:
            return f"The model {model} is not installed. Run: ollama pull {model}"
        try:
            text = json.loads(text).get("error", text)
        except (ValueError, AttributeError):
            pass
        return f"Ollama returned an error: {str(text)[:300]}"

    async def installed(self) -> list[str]:
        try:
            reply = await self.http.get("/api/tags", timeout=5)
            reply.raise_for_status()
        except httpx.HTTPError as e:
            raise OllamaError("Ollama is not running. Start the Ollama app, or run: ollama serve") from e
        return sorted(m["name"] for m in reply.json().get("models", []))

    async def embed(self, model: str, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for i in range(0, len(texts), 16):
            reply = await self._post("/api/embed", {"model": model, "input": texts[i : i + 16]})
            vectors += reply["embeddings"]
        return vectors

    async def _body(self, model: str, system: str, user: str, temperature: float, limit: int) -> dict:
        if model not in self._thinks:
            shown = await self._post("/api/show", {"model": model})
            self._thinks[model] = "thinking" in shown.get("capabilities", [])
        body = {
            "model": model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "options": {"temperature": temperature, "num_ctx": CONTEXT_TOKENS, "num_predict": limit},
            "keep_alive": "15m",
        }
        if self._thinks[model]:
            body["think"] = False  # keeps thinking models quick enough for a live demo
        return body

    async def ask_json(self, model: str, system: str, user: str, shape: type[T], limit: int) -> tuple[T, dict]:
        """Get a reply that fits a Pydantic model.

        Ollama restricts the output to the JSON schema, but a small model can still ramble
        until it is cut off. `read_json` keeps the complete parts of a cut-off reply. If
        nothing can be used, the model gets one more try. `limit` is the most tokens it may
        write: without a tight one, llama3.2:1b sometimes ran on for 40 seconds.
        """
        body = await self._body(model, system, user, temperature=0, limit=limit)
        body |= {"format": strict_schema(shape), "stream": False}
        for _ in range(2):
            reply = await self._post("/api/chat", body)
            text = reply["message"]["content"]
            try:
                return read_json(text, shape), _stats(reply)
            except ValueError as e:
                log.warning("%s sent an unusable reply (%s, stopped by: %s). It began: %s",
                            model, str(e).splitlines()[0], reply.get("done_reason"), text[:600])
            retry = {"role": "user", "content": "Reply again with complete JSON. Keep every text under 30 words."}
            body = body | {"messages": body["messages"] + [retry], "options": body["options"] | {"temperature": 0.4}}
        raise OllamaError(f"{model} did not return a usable reply. Ask again, or pick a larger model for this agent.")

    async def stream(self, model: str, system: str, user: str, temperature: float = 0) -> AsyncIterator[str | dict]:
        """Yield pieces of text, then one dict of timings."""
        body = await self._body(model, system, user, temperature, limit=350)
        try:
            async with self.http.stream("POST", "/api/chat", json=body | {"stream": True}) as reply:
                if reply.status_code != 200:
                    raise OllamaError(self._explain(reply.status_code, (await reply.aread()).decode(), model))
                async for line in reply.aiter_lines():
                    if not line.strip():
                        continue
                    chunk = json.loads(line)
                    if "error" in chunk:
                        raise OllamaError(f"Ollama returned an error: {chunk['error']}")
                    if text := chunk.get("message", {}).get("content"):
                        yield text
                    if chunk.get("done"):
                        yield _stats(chunk)
                        return
        except httpx.HTTPError as e:
            raise OllamaError(f"Lost the connection to Ollama ({type(e).__name__}).") from e
        raise OllamaError("Ollama stopped before the answer was finished.")
