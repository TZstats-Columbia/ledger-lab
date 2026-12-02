"""Keys of other services: recognised, sent only to their own address, adapted to what each one refuses.

    python tests/test_providers.py
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

SEEN = []


class Fake(BaseHTTPRequestHandler):
    """Refuses what the real services refuse: a temperature on the thinking model, json_object on Anthropic."""

    def log_message(self, *a):
        pass

    def answer(self, code, body):
        raw = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        if "bad" in (self.headers.get("Authorization") or ""):
            return self.answer(401, {"error": {"message": "bad key"}})
        ids = ["claude-haiku-4-5-20251001", "claude-haiku-5-5", "claude-opus-5-5"] if "/anthropic" in self.path else \
              ["gpt-5-mini", "gpt-5.4-mini", "gpt-4o-mini-tts", "text-embedding-3-small", "gpt-5.4"]
        self.answer(200, {"data": [{"id": i} for i in ids]})

    def do_POST(self):
        b = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        SEEN.append((self.path, self.headers.get("Authorization"), b))
        if "broke" in self.headers["Authorization"]:
            return self.answer(429, {"error": {"message": "You exceeded your current quota", "code": "insufficient_quota"}})
        if "temperature" in b:
            return self.answer(400, {"error": {"message": "Unsupported value: 'temperature' does not support 0.3"}})
        if "/anthropic" in self.path and "response_format" in b:
            return self.answer(400, {"error": {"message": "response_format.type: json_object is not supported"}})
        self.answer(200, {"choices": [{"message": {"role": "assistant", "content": "{}"}, "finish_reason": "stop"}],
                          "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15}})


srv = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
threading.Thread(target=srv.serve_forever, daemon=True).start()
url = f"http://127.0.0.1:{srv.server_port}"
for k in [k for k in os.environ if k.endswith("API_KEY") or k.startswith(("GROQ_", "LLM_"))]:
    del os.environ[k]
os.environ.update(OPENAI_BASE_URL=url + "/openai", ANTHROPIC_OPENAI_BASE_URL=url + "/anthropic", GROQ_BASE_URL=url + "/groq",
                  LEDGER_LAB_WORKSPACES=tempfile.mkdtemp())
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lab"))
import groq_client as G  # noqa: E402
import providers as V  # noqa: E402


def test_recognised():
    for key, want in {"gsk_x": "groq", "sk-ant-x": "anthropic", "sk-or-v1-x": "openrouter", "sk-proj-x": "openai", "AIzaX": "gemini"}.items():
        assert V.provider_of(key).id == want, key


def test_check_picks_a_small_current_model():
    o = G.check_key("sk-proj-ok", "openai/gpt-oss-120b")
    assert o["ok"] and o["lean"] and o["model"] == "gpt-5.4-mini" and "chat_error" not in o, o
    assert o["models"] == ["gpt-5-mini", "gpt-5.4", "gpt-5.4-mini"], o["models"]
    assert G.check_key("sk-ant-ok", "")["model"] == "claude-haiku-5-5"
    assert not G.check_key("sk-bad", "")["ok"]
    broke = G.check_key("sk-broke", "gpt-5-mini")
    assert not broke["ok"] and "no credit" in broke["error"], broke


def test_requests_are_adapted():
    for key, model in (("sk-ok", "gpt-5.4"), ("sk-ant-ok", "claude-opus-5-5")):
        SEEN.clear()
        c = G.Groq(key, model, G.Usage(), router=G.Router([model]))
        assert c.chat([{"role": "user", "content": "json"}], "t", json_mode=True, max_tokens=1000)["content"] == "{}"
        n = len(SEEN)
        c.chat([{"role": "user", "content": "json"}], "t", json_mode=True, max_tokens=1000)
        assert len(SEEN) == n + 1, "the refusal was not remembered"
        assert all(a == f"Bearer {key}" and G.provider_of(key).id in p for p, a, _ in SEEN), SEEN
        assert SEEN[-1][2]["max_completion_tokens"] == 1000 + G.THINK_ROOM
    assert c.tpm == G.OTHER_TPM                                     # not slowed to Groq's free 8K a minute


def test_no_mixing_and_no_leaks():
    try:
        G.Groq("gsk_a,sk-b", "gpt-5-mini", G.Usage())
        raise SystemExit("mixed keys were accepted")
    except G.GroqError as e:
        assert "one service at a time" in str(e)
    assert V.scrub({"PATH": "/bin", "OPENAI_API_KEY": "x", "LLM_API_KEY": "x", "GITHUB_TOKEN": "x"}) == {"PATH": "/bin"}


def test_environment():
    os.environ["OPENAI_API_KEY"] = "sk-env"
    assert V.env_keys() == "sk-env"
    os.environ["GROQ_API_KEY"] = "gsk_env"
    assert V.env_keys() == "gsk_env"
    os.environ["LLM_PROVIDER"] = "openai"
    assert V.env_keys() == "sk-env"
    os.environ.update(LLM_BASE_URL="http://x/v1", LLM_API_KEY="sk-mine", LLM_PROVIDER="custom")
    assert V.env_keys() == "sk-mine" and V.provider_of("sk-mine").base == "http://x/v1" and V.provider_of("sk-env").id == "openai"


if __name__ == "__main__":
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f()
            print("ok", k)
