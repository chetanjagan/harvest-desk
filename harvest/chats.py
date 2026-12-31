"""Saved chats, kept in one SQLite file.

Each turn stores the events that were streamed to the page. Opening a chat replays
them, so an old answer still shows its evidence, sums and checks.
"""
import json
import sqlite3
import uuid
from contextlib import closing
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS chats (id TEXT PRIMARY KEY, title TEXT NOT NULL, changed TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS turns (
    id INTEGER PRIMARY KEY, chat_id TEXT NOT NULL REFERENCES chats(id) ON DELETE CASCADE,
    question TEXT NOT NULL, answer TEXT NOT NULL, events TEXT NOT NULL);
"""


class Chats:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        with closing(self._open()) as db:
            db.executescript(SCHEMA)

    def _open(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path)
        db.execute("PRAGMA foreign_keys = ON")
        return db

    def all(self) -> list[dict]:
        with closing(self._open()) as db:
            rows = db.execute("SELECT id, title FROM chats ORDER BY changed DESC, rowid DESC LIMIT 100")
            return [{"id": i, "title": t} for i, t in rows]

    def turns(self, chat_id: str) -> list[dict]:
        with closing(self._open()) as db:
            rows = db.execute("SELECT question, answer, events FROM turns WHERE chat_id = ? ORDER BY id", (chat_id,))
            return [{"question": q, "answer": a, "events": json.loads(e)} for q, a, e in rows]

    def save(self, chat_id: str | None, question: str, events: list[dict]) -> str:
        """Add a finished turn, starting a chat if needed. Returns the chat's id."""
        redone = [i for i, e in enumerate(events) if e["type"] == "rewrite"]
        if redone:  # keep only the final draft
            events = [e for i, e in enumerate(events) if e["type"] != "token" or i > redone[-1]]
        answer = "".join(e["text"] for e in events if e["type"] == "token")
        slim, written = [], False
        for e in events:  # the answer is stored as one piece, not word by word
            if e["type"] != "token":
                slim.append(e)
            elif not written:
                slim.append({"type": "token", "text": answer})
                written = True
        with closing(self._open()) as db, db:
            known = chat_id and db.execute("SELECT 1 FROM chats WHERE id = ?", (chat_id,)).fetchone()
            if not known:
                chat_id = uuid.uuid4().hex
                db.execute("INSERT INTO chats (id, title) VALUES (?, ?)", (chat_id, question[:80]))
            db.execute("UPDATE chats SET changed = strftime('%Y-%m-%d %H:%M:%f') WHERE id = ?", (chat_id,))
            db.execute("INSERT INTO turns (chat_id, question, answer, events) VALUES (?, ?, ?, ?)",
                       (chat_id, question, answer, json.dumps(slim, ensure_ascii=False)))
        return chat_id

    def remove(self, chat_id: str) -> None:
        with closing(self._open()) as db, db:
            db.execute("DELETE FROM chats WHERE id = ?", (chat_id,))
