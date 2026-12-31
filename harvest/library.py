"""The document library: split files into passages, store them, search them.

Search is hybrid. Vectors find passages with a similar meaning; BM25 finds exact words
such as "Grade B" or "14.0%". The two rankings are merged with reciprocal rank fusion.
"""
import hashlib
import io
import json
import math
import re
from collections import Counter
from pathlib import Path

import numpy as np
from pypdf import PdfReader

from .ollama import Ollama

PASSAGE_CHARS = 900
WORD = re.compile(r"\d+(?:[.,]\d+)*|\w+")
STOPWORDS = set("a an and are as at be by can do for from has how i in is it my of on or that the this to was what when which will with".split())


def words(text: str) -> list[str]:
    return [w for w in WORD.findall(text.lower()) if w not in STOPWORDS]


def read_file(name: str, data: bytes) -> list[tuple[str, str]]:
    """Return (label, text) sections. Labels are headings, or page numbers for PDFs."""
    if name.lower().endswith(".pdf"):
        pages = PdfReader(io.BytesIO(data)).pages
        return [(f"Page {i}", p.extract_text() or "") for i, p in enumerate(pages, 1)]
    sections, label, lines = [], "", []
    for line in data.decode("utf-8", errors="replace").splitlines():
        if heading := re.match(r"#{1,6}\s+(.*)", line):
            sections.append((label, "\n".join(lines)))
            label, lines = heading[1].strip(), []
        else:
            lines.append(line)
    sections.append((label, "\n".join(lines)))
    return sections


def split(text: str, size: int = PASSAGE_CHARS) -> list[str]:
    """Pack whole paragraphs into passages, falling back to sentences for long ones."""
    pieces = []
    for paragraph in re.split(r"\n\s*\n", text.strip()):
        if len(paragraph) <= size:
            pieces.append(paragraph.strip())
        else:
            for sentence in re.split(r"(?<=[.!?])\s+|\n", paragraph):
                pieces += [sentence[i : i + size] for i in range(0, len(sentence), size)]
    passages, current = [], ""
    for piece in filter(None, pieces):
        if current and len(current) + len(piece) > size:
            passages.append(current)
            # Repeat a short last paragraph so a rule and its exception stay together.
            tail = current.split("\n\n")[-1]
            current = tail if len(tail) < size / 4 and tail != current else ""
        current = f"{current}\n\n{piece}".strip()
    return passages + [current] if current else passages


class Library:
    def __init__(self, folder: Path, ollama: Ollama):
        self.folder, self.ollama = folder, ollama
        self.passages: list[dict] = []
        self.vectors = np.zeros((0, 0), dtype=np.float32)
        self.embedding_model = ""
        meta = folder / "library.json"
        if meta.exists():
            saved = json.loads(meta.read_text(encoding="utf-8"))
            self.passages, self.embedding_model = saved["passages"], saved["embedding_model"]
            self.vectors = np.load(folder / "vectors.npy")
        self._count_words()

    # ---------- storing ----------
    def _save(self) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        np.save(self.folder / "vectors.npy", self.vectors)
        (self.folder / "library.json").write_text(
            json.dumps({"embedding_model": self.embedding_model, "passages": self.passages}, ensure_ascii=False),
            encoding="utf-8",
        )

    def _count_words(self) -> None:
        self.counts = [Counter(words(f"{p['document']} {p['heading']} {p['text']}")) for p in self.passages]
        self.lengths = [sum(c.values()) for c in self.counts]
        self.containing = Counter(w for c in self.counts for w in c)

    def documents(self) -> list[dict]:
        return [{"name": n, "passages": c} for n, c in Counter(p["document"] for p in self.passages).items()]

    def read(self, name: str) -> list[dict]:
        return [p for p in self.passages if p["document"] == name]

    async def add(self, name: str, data: bytes, embedding_model: str) -> int:
        """Add a file, replacing any earlier version with the same name."""
        new = []
        for heading, text in read_file(name, data):
            for part in split(text):
                key = hashlib.sha1(f"{name}{heading}{part}".encode()).hexdigest()[:12]
                new.append({"id": key, "document": name, "heading": heading, "text": part})
        if not new:
            raise ValueError(f"No readable text found in {name}. Scanned PDFs need text recognition first.")
        fresh = np.array(
            # nomic-embed-text expects these task prefixes; other models ignore them.
            await self.ollama.embed(
                embedding_model, [f"search_document: {p['document']} / {p['heading']}\n{p['text']}" for p in new]
            ),
            dtype=np.float32,
        )
        if self.passages and self.embedding_model != embedding_model:
            raise ValueError("The library was built with a different embedding model. Remove the documents and add them again.")
        self._drop(name)
        self.vectors = np.vstack([self.vectors, fresh]) if self.passages else fresh
        self.passages += new
        self.embedding_model = embedding_model
        self._count_words()
        self._save()
        return len(new)

    def _drop(self, name: str) -> None:
        keep = [i for i, p in enumerate(self.passages) if p["document"] != name]
        self.passages = [self.passages[i] for i in keep]
        self.vectors = self.vectors[keep]

    def remove(self, name: str) -> None:
        self._drop(name)
        self._count_words()
        self._save()

    # ---------- searching ----------
    def _bm25(self, query: str, k1: float = 1.5, b: float = 0.75) -> list[float]:
        total, average = len(self.passages), sum(self.lengths) / max(len(self.lengths), 1) or 1
        scores = []
        for counts, length in zip(self.counts, self.lengths):
            score = 0.0
            for w in set(words(query)):
                if tf := counts.get(w, 0):
                    n = self.containing[w]
                    idf = math.log(1 + (total - n + 0.5) / (n + 0.5))
                    score += idf * tf * (k1 + 1) / (tf + k1 * (1 - b + b * length / average))
            scores.append(score)
        return scores

    async def search(self, queries: list[str], limit: int) -> list[dict]:
        """Run every query both ways and merge all the rankings: score = sum of 1 / (60 + rank)."""
        if not self.passages:
            return []
        asked = await self.ollama.embed(self.embedding_model, [f"search_query: {q}" for q in queries])
        fused, found_by = Counter(), {}
        for query, vector in zip(queries, asked):
            v = np.array(vector, dtype=np.float32)
            norms = np.linalg.norm(self.vectors, axis=1) * np.linalg.norm(v) + 1e-9
            by_meaning = np.argsort(-(self.vectors @ v) / norms)[:12]
            keyword = self._bm25(query)
            by_words = sorted((i for i, s in enumerate(keyword) if s > 0), key=lambda i: -keyword[i])[:12]
            for way, ranking in (("meaning", by_meaning), ("words", by_words)):
                for rank, i in enumerate(ranking, 1):
                    fused[int(i)] += 1 / (60 + rank)
                    if rank <= limit:
                        found_by.setdefault(int(i), set()).add(way)
        return [
            self.passages[i] | {"score": round(s, 4), "found_by": sorted(found_by.get(i, []))}
            for i, s in fused.most_common(limit)
        ]
