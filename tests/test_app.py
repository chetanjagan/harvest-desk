"""Runs the whole app, from the web request to the answer, against a scripted Ollama."""
import json

import httpx
import pytest
from fastapi.testclient import TestClient

from harvest import config
from harvest.library import split
from harvest.ollama import Ollama
from harvest.server import create_app
from tests.fake_ollama import create_fake

MAIZE = "I have 12 tonnes of maize at 15.5% moisture and we agreed ₹2,200 per quintal. What will I be paid?"


@pytest.fixture
def desk(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.delenv("HARVEST_PROFILE", raising=False)
    fake = create_fake()
    client = TestClient(create_app(Ollama("http://ollama", httpx.ASGITransport(app=fake)), tmp_path))
    client.fake = fake
    assert client.post("/api/samples").status_code == 200
    return client


def ask(desk, question, path="/api/ask", **more):
    reply = desk.post(path, json={"question": question, **more})
    return [json.loads(line) for line in reply.text.splitlines()]


def pick(events, kind):
    return [e for e in events if e["type"] == kind]


def test_full_run_with_second_search(desk):
    events = ask(desk, MAIZE)
    assert [e["agent"] for e in pick(events, "start")] == ["retrieval", "reasoning", "retrieval", "reasoning", "response"]
    assert len({e["model"] for e in pick(events, "start")}) == 3
    assert "deduction" in pick(events, "sent_back")[0]["missing"]
    final = pick(events, "notes")[-1]
    assert [r["result"] for r in final["results"]] == [2155, 258600]
    assert "77 is not in the evidence" in final["refused"][0]["why"]
    done = pick(events, "done")[0]
    assert done["answered"] and not done["check"]["untraced"] and not done["check"]["bad_citations"]


def test_highlight_positions_match_the_passage(desk):
    events = ask(desk, MAIZE)
    passages = {p["id"]: p for e in pick(events, "passages") for p in e["items"]}
    for e in pick(events, "notes")[-1]["evidence"]:
        assert passages[e["passage_id"]]["text"][e["start"]:e["end"]] == e["quote"]


def test_sum_with_an_uncited_rule_gets_the_rule_cited(desk):
    """Seen with qwen2.5:3b: a correct sum, but the sentence behind it was not picked."""
    final = pick(ask(desk, "The agent forgot to pick the rule. Maize at 15.5% moisture, 12 tonne lot, ₹2,200, deduction?"), "notes")[-1]
    assert [r["result"] for r in final["results"]] == [2155, 258600]
    assert any("deduct ₹30" in e["quote"] for e in final["evidence"])


def test_answer_with_a_stray_figure_is_rewritten_once(desk):
    events = ask(desk, "stray figure maize grade moisture")
    assert "999" in pick(events, "rewrite")[0]["why"]
    assert not pick(events, "done")[0]["check"]["untraced"]
    saved = desk.get("/api/chats/" + pick(events, "saved")[0]["chat_id"]).json()["turns"][0]
    assert saved["answer"] == "It is Grade B [1]."


def test_total_left_out_twice_is_written_by_code(desk):
    """Seen with gemma3:1b: "Grade B. You will be paid ₹2,200 per quintal", with no total."""
    events = ask(desk, "lazy writer: 12 tonnes of maize at 15.5% moisture, ₹2,200 per quintal. What will I be paid?")
    assert len(pick(events, "rewrite")) == 2
    saved = desk.get("/api/chats/" + pick(events, "saved")[0]["chat_id"]).json()["turns"][0]["answer"]
    assert "2,58,600" in saved and "Grade B" in saved and "[1]" in saved and "paid ₹2,200" not in saved
    assert not pick(events, "done")[0]["check"]["untraced"]


def test_unknown_topic_is_not_answered_and_third_model_is_not_called(desk):
    events = ask(desk, "What is the maize price in Chicago today?")
    assert not pick(events, "done")[0]["answered"]
    assert all("format" in r for r in desk.fake.state.requests)


def test_response_agent_never_sees_raw_passages(desk):
    ask(desk, MAIZE)
    writing = [r for r in desk.fake.state.requests if "format" not in r]
    assert len(writing) == 1 and "Large lots" not in writing[0]["messages"][-1]["content"]


def test_history_reaches_the_retrieval_agent(desk):
    chat = pick(ask(desk, MAIZE), "saved")[0]["chat_id"]
    desk.fake.state.requests.clear()
    ask(desk, "Can it go in an open truck in July?", chat_id=chat)
    assert "12 tonnes of maize" in desk.fake.state.requests[0]["messages"][-1]["content"]


def test_chats_are_saved_reopened_and_deleted(desk):
    events = ask(desk, MAIZE)
    chat = pick(events, "saved")[0]["chat_id"]
    ask(desk, "Can it go in an open truck in July?", chat_id=chat)
    listed = desk.get("/api/status").json()["chats"]
    assert listed == [{"id": chat, "title": MAIZE[:80]}]
    turns = desk.get(f"/api/chats/{chat}").json()["turns"]
    assert len(turns) == 2
    assert turns[0]["answer"] == "".join(e["text"] for e in pick(events, "token"))
    assert pick(turns[0]["events"], "notes") == pick(events, "notes")
    assert desk.delete(f"/api/chats/{chat}").json()["chats"] == []
    assert desk.get(f"/api/chats/{chat}").json()["turns"] == []


def test_failed_answers_are_not_saved(desk):
    desk.post("/api/models", json={"agent": "response", "model": "nope:1b"})
    assert pick(ask(desk, MAIZE), "error")
    assert desk.get("/api/status").json()["chats"] == []


def test_hindi_answer_is_checked_like_an_english_one(desk):
    events = ask(desk, MAIZE, language="Hindi")
    assert "2,58,600" in "".join(e["text"] for e in pick(events, "token"))
    check = pick(events, "done")[0]["check"]
    assert check["citations"] == 2 and not check["untraced"] and not check["bad_citations"]
    nothing = ask(desk, "What is the maize price in Chicago today?", language="Hindi")
    assert "दस्तावेज़" in pick(nothing, "token")[0]["text"]
    assert desk.post("/api/ask", json={"question": "x", "language": "Klingon"}).status_code == 400


def test_comparison_uses_one_model_and_reports_untraced_figures(desk):
    done = pick(ask(desk, MAIZE, "/api/compare"), "done")[0]
    assert done["model"] == "qwen2.5:7b" and done["untraced"] == [264000]


def test_document_can_be_read(desk):
    parts = desk.get("/api/documents/03-transport.md").json()["passages"]
    assert any("Open trucks" in p["text"] for p in parts)
    assert desk.get("/api/documents/none.md").status_code == 404


def test_missing_model_gives_the_command_to_fix_it(desk):
    desk.post("/api/models", json={"agent": "reasoning", "model": "nope:1b"})
    assert "ollama pull nope:1b" in pick(ask(desk, MAIZE), "error")[0]["message"]


def test_documents_can_be_added_replaced_removed_and_survive_a_restart(desk, tmp_path):
    for _ in range(2):
        r = desk.post("/api/documents", files={"file": ("../note.txt", "Neem cake costs ₹40 per kilogram.".encode())})
        assert r.json() == {"name": "note.txt", "passages": 1}
    again = TestClient(create_app(Ollama("http://ollama", httpx.ASGITransport(app=desk.fake)), tmp_path))
    names = [d["name"] for d in again.get("/api/status").json()["documents"]]
    assert names.count("note.txt") == 1 and len(names) == 6
    for name in names:
        again.delete(f"/api/documents/{name}")
    assert again.get("/api/status").json()["documents"] == []
    assert again.post("/api/samples").status_code == 200


def test_bad_uploads_are_explained(desk):
    assert "PDF, Markdown" in desk.post("/api/documents", files={"file": ("a.exe", b"x")}).json()["detail"]
    assert "damaged" in desk.post("/api/documents", files={"file": ("a.pdf", b"not a pdf")}).json()["detail"]
    assert "No readable text" in desk.post("/api/documents", files={"file": ("a.txt", b" ")}).json()["detail"]


def test_other_host_names_are_refused(desk):
    assert desk.get("/api/status", headers={"host": "evil.example"}).status_code == 400


def test_split_keeps_all_text_within_the_size_limit():
    text = "\n\n".join(f"Paragraph {i}. " + "word " * 60 for i in range(12))
    parts = split(text, 500)
    assert all(len(p) <= 700 for p in parts)
    assert all(any(f"Paragraph {i}." in p for p in parts) for i in range(12))


def test_ollama_not_running(tmp_path):
    client = TestClient(create_app(Ollama("http://127.0.0.1:9"), tmp_path))
    assert "ollama serve" in client.get("/api/status").json()["problem"]
