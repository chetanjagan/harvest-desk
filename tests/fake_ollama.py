"""A stand-in for Ollama that speaks the same HTTP API with scripted replies.

It lets the tests check the pipeline without downloading models. It says nothing about
how good the real models are; use eval/run.py for that.

Run it by itself to work on the page:  python -m tests.fake_ollama   (port 11500)
"""
import asyncio
import json
import re
import zlib

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, StreamingResponse

from harvest.library import words

MODELS = ["llama3.2:3b", "qwen2.5:7b", "gemma3:4b", "nomic-embed-text:latest"]


def embed(text: str) -> list[float]:
    """Bag of hashed words, so texts that share words are close together."""
    vector = [1e-6] * 512
    for w in words(text):
        vector[zlib.crc32(w.encode()) % 512] += 1
    return vector


GRADE = "Maize is Grade B when moisture is above 14.0% and up to 16.0%"
RULE = "For Grade B maize, deduct ₹30 per quintal"


def pick(prompt: str, *starts: str) -> dict:
    """Numbers of the listed sentences that start with the given words."""
    return {"sentences": [int(n) for n, text in re.findall(r"(?m)^(\d+)\. (.*)", prompt) if text.startswith(starts)]}


def verdict(answered: str, finding: str = "", missing: str = "", *sums: tuple[str, str]) -> dict:
    return {"finding": finding, "answered": answered, "missing": missing,
            "calculations": [{"label": a, "expression": b} for a, b in sums]}


def script(kind: str, prompt: str) -> dict | str:
    p = prompt.lower()
    if kind == "plan":
        question = re.findall(r"Question: (.*)", prompt)[-1]
        if "still missing" in p:
            return {"question": question, "queries": ["Grade B maize moisture deduction per quintal"]}
        if "12 tonnes" in p.split("question:")[-1]:
            return {"question": question, "queries": ["maize grade moisture limits", "maize broken kernels grade"]}
        return {"question": question, "queries": [question]}
    question = p.split("question:")[-1]
    if kind == "pick":
        if "12 tonnes" in question:
            return pick(prompt, GRADE) if p.count("\nfrom ") <= 5 else pick(prompt, GRADE, RULE)
        if "open truck" in question:
            return pick(prompt, "Open trucks are not", "Grade B and Grade C maize must")
        if "forgot to pick" in question or "stray figure" in question:
            return pick(prompt, GRADE)
        return {"sentences": []}
    if kind == "verdict":
        sums = [("Price per quintal in ₹", "2200 - (15.5 - 14.0) * 30"), ("Total for 12 tonnes in ₹", "2155 * 12 * 10")]
        if "12 tonnes" in question:
            if RULE.lower() not in p:
                return verdict("partly", "15.5% falls in Grade B.", "the price deduction for Grade B maize")
            return verdict("fully", "15.5% is between 14.0% and 16.0%, so it is Grade B.", "", *sums, ("Bonus", "2155 + 77"))
        if "forgot to pick" in question:
            return verdict("fully", "It is Grade B.", "", *sums)
        if "stray figure" in question:
            return verdict("fully", "It is Grade B.")
        if "open truck" in question:
            return verdict("fully", "July is in the rainy season, when open trucks are not allowed.")
        return verdict("not at all", "", "a passage about this topic")
    if "lazy writer" in p:
        return "The maize is Grade B. You will be paid ₹2,200 per quintal [1] [2]."
    if "stray figure" in p:
        return "It is Grade B [1]." if "your last draft" in p else "You get ₹999 [1]."
    if kind == "single":
        return "You will be paid ₹2,64,000 for 12 tonnes." if "12 tonnes" in p else "The passages do not mention this."
    if "12 tonnes" in p and kind == "hindi":
        return "आपका मक्का ग्रेड B है और 12 टन के लिए आपको **₹२,५८,६००** मिलेंगे [१]। हर क्विंटल का भाव ₹2,200 से घटकर ₹2,155 हो जाता है [2]।"
    if "12 tonnes" in p:
        return ("Your maize is Grade B, and you will be paid **₹2,58,600** for 12 tonnes [1].\n\n"
                "At 15.5% moisture it is 1.5 points above the 14.0% limit. Grade B loses ₹30 per quintal for each point, "
                "so the price drops from ₹2,200 to ₹2,155 per quintal [2].")
    return "No. Open trucks are not allowed in July [1]. The maize must reach the buyer within 24 hours of loading [2]."


def create_fake(delay: float = 0) -> FastAPI:
    app = FastAPI()
    app.state.requests = []

    @app.get("/api/tags")
    async def tags():
        return {"models": [{"name": m} for m in MODELS]}

    @app.post("/api/show")
    async def show():
        return {"capabilities": ["completion"]}

    @app.post("/api/embed")
    async def embeddings(request: Request):
        return {"embeddings": [embed(t) for t in (await request.json())["input"]]}

    @app.post("/api/chat")
    async def chat(request: Request):
        body = await request.json()
        app.state.requests.append(body)
        if body["model"] not in MODELS:
            return JSONResponse({"error": "model not found"}, 404)
        end = {"done": True, "eval_count": 60, "eval_duration": 2_000_000_000, "load_duration": 100_000_000}
        prompt = body["messages"][-1]["content"]
        if "format" in body:
            await asyncio.sleep(delay * 25)
            fields = body["format"]["properties"]
            kind = "plan" if "queries" in fields else "pick" if "sentences" in fields else "verdict"
            return {"message": {"content": json.dumps(script(kind, prompt))}, **end}

        system = body["messages"][0]["content"]
        kind = "single" if "using only the passages" in system else "hindi" if "in Hindi" in system else "write"

        async def tokens():
            for piece in re.findall(r"\S+\s*", script(kind, prompt)):
                await asyncio.sleep(delay)
                yield json.dumps({"message": {"content": piece}, "done": False}) + "\n"
            yield json.dumps({"message": {"content": ""}, **end}) + "\n"
        return StreamingResponse(tokens(), media_type="application/x-ndjson")

    return app


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(create_fake(delay=0.05), host="127.0.0.1", port=11500, log_level="warning")
