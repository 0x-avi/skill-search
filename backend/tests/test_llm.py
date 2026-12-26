"""Run the AI routes against a stand-in server, so a DSPy upgrade cannot quietly break it."""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from skill_search import llm
from skill_search.extract import COLUMNS

ANSWER = {
    **dict.fromkeys(COLUMNS, "null"),
    "company": "Wrong Name",
    "job_title": "Junior Python Engineer",
    "domain": "Web",
    "domain_specific_skills": '["Python", "React"]',
    "min_experience": "2",
}

requests = []


class FakeServer(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, body):
        data = json.dumps(body).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self.reply({"models": [{"name": "stub:latest"}]})

    def do_POST(self):
        if self.path != "/v1/chat/completions":
            return self.send_error(404)
        request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        requests.append((request["model"], self.headers["Authorization"]))
        prompt = "\n".join(m["content"] for m in request["messages"])
        names = [n for n in ANSWER if f"<{n}>" in prompt]
        text = "\n".join(
            f"<{n}/>" if ANSWER[n] == "null" else f"<{n}>\n{ANSWER[n]}\n</{n}>" for n in names
        )
        self.reply(
            {
                "id": "1",
                "object": "chat.completion",
                "created": 1,
                "model": request["model"],
                "choices": [
                    {
                        "index": 0,
                        "finish_reason": "stop",
                        "message": {"role": "assistant", "content": text},
                    }
                ],
                "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
            }
        )


@pytest.fixture
def server_url():
    import dspy

    # Saved answers from an earlier run would mean the server is never asked.
    dspy.configure_cache(enable_disk_cache=False, enable_memory_cache=False)
    server = HTTPServer(("127.0.0.1", 0), FakeServer)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()


def test_ollama_end_to_end(server_url):
    models = llm.list_models("ollama", api_base=server_url)
    assert models == ["stub:latest"]
    parse = llm.make_parser(llm.make_lm("ollama", models[0], api_base=server_url))
    row = parse({"title": "Dev", "company": "Acme", "description": "Python and React"})
    assert row["company"] == "Acme"
    assert row["job_title"] == "Junior Python Engineer"
    assert row["domain_specific_skills"] == ["Python", "React"]
    assert row["min_experience"] == 2
    assert row["education"] is None


def test_groq_end_to_end(server_url, monkeypatch):
    monkeypatch.setattr(llm, "GROQ_BASE", f"{server_url}/v1")
    parse = llm.make_parser(llm.make_lm("groq", "openai/gpt-oss-120b", api_key="test-key"))
    row = parse({"title": "Dev", "company": "Beta", "description": "Python"})
    assert row["job_title"] == "Junior Python Engineer"
    assert requests[-1] == ("openai/gpt-oss-120b", "Bearer test-key")


def test_groq_needs_a_key(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    with pytest.raises(ValueError, match="Groq API key"):
        llm.make_lm("groq", "openai/gpt-oss-120b")


def test_ollama_address_is_checked():
    with pytest.raises(ValueError, match="http"):
        llm.list_models("ollama", api_base="file:///etc")
