"""The real adapter against a local fake OpenAI-compatible server (no network, no key cost)."""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from tests.conftest import CUSTOMER


class FakeOpenAI(BaseHTTPRequestHandler):
    reply = {}

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        FakeOpenAI.last_request = body
        user = body["messages"][1]["content"]
        cid = user.split("[", 1)[1].split(" |", 1)[0]  # first evidence chunk id
        content = FakeOpenAI.reply.get("content") or json.dumps(
            {"status": "answered", "answer": "Stub answer from evidence.", "citations": [cid]})
        resp = {"id": "x", "object": "chat.completion", "created": 0, "model": "stub-model",
                "choices": [{"index": 0, "finish_reason": "stop",
                             "message": {"role": "assistant", "content": content}}]}
        data = json.dumps(resp).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *a):
        pass


@pytest.fixture
def fake_server():
    srv = HTTPServer(("127.0.0.1", 0), FakeOpenAI)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{srv.server_port}/v1"
    srv.shutdown()


def test_openai_adapter_sends_rules_and_parses_json(make_client, fake_server):
    FakeOpenAI.reply = {}
    with make_client(llm_provider="openai", llm_api_key="test-key", llm_base_url=fake_server,
                     model_route="approved-model") as c:
        r = c.post("/ask", json={"question": "What is the cutoff time for an international transfer?"},
                   headers=CUSTOMER)
        body = r.json()
        assert r.status_code == 200 and body["outcome"] == "answered"
        assert body["model_used"] == "stub-model"
        sent = FakeOpenAI.last_request
        assert sent["model"] == "approved-model" and sent["messages"][0]["role"] == "system"
        assert "test-key" not in json.dumps(body)


def test_invented_citation_is_rejected(make_client, fake_server):
    FakeOpenAI.reply = {"content": json.dumps({"status": "answered", "answer": "x", "citations": ["FAKE-1"]})}
    with make_client(llm_provider="openai", llm_api_key="k", llm_base_url=fake_server) as c:
        r = c.post("/ask", json={"question": "What is the returned cheque fee?"}, headers=CUSTOMER)
        assert r.status_code == 502 and r.json()["error"]["category"] == "provider_error"
