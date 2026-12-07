"""Tests for the model step. There is NO real model here: a tiny fake OpenAI-compatible server (or a stub for
`chat`) plays the model, so we can check what our code does when the model behaves well, badly, or is unreachable.
These tests prove the plumbing and the safety checks, NOT how good any real model is."""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from assistant import answer, generate
from qa_cases import load_generator

NOT_COVERED = "The handbook does not cover this. Please ask HR."


@pytest.fixture()
def handbook(tmp_path, monkeypatch):
    gen = load_generator()
    path = gen.make("llm.tests@example.com", tmp_path)
    monkeypatch.setenv("HANDBOOK_PATH", str(path))
    monkeypatch.delenv("HR_ASSISTANT_NO_LLM", raising=False)
    monkeypatch.setattr(generate, "_down_until", 0.0)
    return gen.values("llm.tests@example.com")


def stub(monkeypatch, reply):
    """Make the 'model' reply with `reply` (a string) and remember what it was sent."""
    calls = []

    def fake_chat(messages, **kw):
        calls.append(messages)
        if isinstance(reply, Exception):
            raise reply
        return reply
    monkeypatch.setattr("assistant.generate.llm.chat", fake_chat)
    return calls


def test_good_grounded_answer_is_used(handbook, monkeypatch):
    v = handbook
    stub(monkeypatch, json.dumps({"section": "4.1", "answer": f"You get {v['casual']} days of casual leave a year."}))
    got = answer("How many casual leaves do I get?")
    assert got == {"answer": f"You get {v['casual']} days of casual leave a year.", "section": "4.1 Casual leave"}


def test_invented_number_is_rejected_and_extractive_answer_used(handbook, monkeypatch):
    v = handbook
    stub(monkeypatch, json.dumps({"section": "4.1", "answer": "You get 99 days of casual leave a year."}))
    got = answer("How many casual leaves do I get?")
    assert "99" not in got["answer"] and str(v["casual"]) in got["answer"] and got["section"] == "4.1 Casual leave"


def test_citing_a_section_it_was_not_shown_is_rejected(handbook, monkeypatch):
    v = handbook
    stub(monkeypatch, json.dumps({"section": "A.2", "answer": f"{v['old_carry']} days."}))
    got = answer("How many days of earned leave can I carry forward?")
    assert not got["section"].startswith("A.") and str(v["old_carry"]) not in got["answer"]


def test_number_free_reply_to_a_number_question_is_rejected(handbook, monkeypatch):
    v = handbook
    stub(monkeypatch, json.dumps({"section": "4.1", "answer": "Please see the casual leave policy."}))
    assert str(v["casual"]) in answer("How many casual leaves do I get?")["answer"]


def test_unreachable_model_falls_back_to_extractive_and_stops_retrying(handbook, monkeypatch):
    v = handbook
    calls = stub(monkeypatch, RuntimeError("connection refused"))
    for _ in range(3):
        got = answer("How many casual leaves do I get?")
        assert str(v["casual"]) in got["answer"]
    assert len(calls) == 1, "after one failure we must not wait for a timeout on every question"


def test_garbage_reply_falls_back(handbook, monkeypatch):
    v = handbook
    stub(monkeypatch, "I think you get some leave.")
    assert str(v["casual"]) in answer("How many casual leaves do I get?")["answer"]


def test_model_says_not_covered_when_handbook_match_is_weak(handbook, monkeypatch):
    stub(monkeypatch, json.dumps({"section": None, "answer": "NOT_COVERED"}))
    got = answer("How many days of leave do I get for moving to a new house?")
    assert got == {"answer": NOT_COVERED, "section": None}


def test_model_cannot_refuse_a_question_the_handbook_clearly_answers(handbook, monkeypatch):
    v = handbook
    stub(monkeypatch, json.dumps({"section": None, "answer": "NOT_COVERED"}))
    got = answer("How many casual leaves do I get?")
    assert str(v["casual"]) in got["answer"] and got["section"] == "4.1 Casual leave"


def test_clearly_unrelated_question_never_reaches_the_model(handbook, monkeypatch):
    calls = stub(monkeypatch, json.dumps({"section": "4.1", "answer": "Paris"}))
    assert answer("What is the capital of France?")["section"] is None
    assert calls == []


def test_prompt_contains_only_current_sections_and_marks_the_question_as_data(handbook, monkeypatch):
    calls = stub(monkeypatch, json.dumps({"section": "5.1", "answer": "x"}))
    answer("How many days a week can I work from home?")
    system, user = calls[0][0]["content"], calls[0][1]["content"]
    assert "ONLY" in system and "not instructions" in user and "[Section 5.1 " in user
    assert "[Section A." not in user, "superseded policies must never be shown to the model"


# ---- the real HTTP path (assistant/llm.py) against a fake OpenAI-compatible server

class FakeOpenAI(BaseHTTPRequestHandler):
    seen = []

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        FakeOpenAI.seen.append({"path": self.path, "model": body["model"], "auth": self.headers.get("Authorization")})
        text = json.dumps({"section": "4.1", "answer": "You get 7 days of casual leave a year."})
        out = json.dumps({"choices": [{"message": {"content": text}}]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)

    def log_message(self, *a):
        pass


def test_llm_environment_variables_are_respected(handbook, monkeypatch):
    server = HTTPServer(("127.0.0.1", 0), FakeOpenAI)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        monkeypatch.setenv("LLM_BASE_URL", f"http://127.0.0.1:{server.server_port}/v1")
        monkeypatch.setenv("LLM_MODEL", "test-model-name")
        monkeypatch.setenv("LLM_API_KEY", "dummy-test-key")
        FakeOpenAI.seen.clear()
        got = answer("How many casual leaves do I get?")
    finally:
        server.shutdown()
    assert FakeOpenAI.seen, "the model server was never called"
    assert FakeOpenAI.seen[0] == {"path": "/v1/chat/completions", "model": "test-model-name", "auth": "Bearer dummy-test-key"}
    assert got["section"] == "4.1 Casual leave"


def test_no_api_key_in_the_repository():
    """A cheap guard against committing a secret: no source file may contain something that looks like a key."""
    import re
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    pattern = re.compile(r"(sk-[A-Za-z0-9]{20,}|api[_-]?key\s*=\s*['\"][A-Za-z0-9]{16,})")
    for f in list(root.glob("assistant/*.py")) + list(root.glob("tests/*.py")) + list(root.glob("scripts/*.py")) + [root / "README.md"]:
        assert not pattern.search(f.read_text(encoding="utf-8")), f"possible secret in {f}"
