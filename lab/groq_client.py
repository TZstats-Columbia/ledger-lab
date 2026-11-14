"""GroqCloud client (OpenAI-compatible chat completions) with a rate-limit-aware model router.

Free plan (console.groq.com/docs/rate-limits, 2026-11-13): gpt-oss-120b, gpt-oss-20b and qwen3.8-27b each allow
30 requests/min, 1K requests/day, 8K tokens/min and 200K tokens/day. A request bigger than the tokens-per-minute
limit is refused outright (HTTP 413), so on the free plan every request must stay small (see agent.py, lean mode),
and the router spreads the work across models: it reads Groq's x-ratelimit-* headers after every call, counts each
model's tokens for the day, and sends each request to a model that has room, switching when one runs out.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import threading
import time
from pathlib import Path

import requests

BASE_URL = os.environ.get("GROQ_BASE_URL", "https://api.groq.com/openai/v1")

# USD per million tokens (input, output). console.groq.com/docs/models, 2026-11-13.
PRICES = {
    "openai/gpt-oss-120b": (0.15, 0.60),
    "openai/gpt-oss-20b": (0.075, 0.30),
    "qwen/qwen3.8-27b": (0.80, 4.00),
}
MAX_COMPLETION = {"qwen/qwen3.8-27b": 16384}
FREE_TPM = 8000
FREE_TPD = 200_000
QUOTA_FILE = Path(__file__).resolve().parents[1] / "workspaces" / "_quota.json"


class Cancelled(Exception):
    pass


class GroqError(Exception):
    pass


class QuotaPaused(GroqError):
    """Every allowed model is out of quota for a long time (usually the daily limit). Resume later."""


def est_tokens(messages, tools=None) -> int:
    n = sum(len(m.get("content") or "") + len(json.dumps(m.get("tool_calls") or "")) for m in messages)
    n += len(json.dumps(tools)) if tools else 0
    return int(n / 3.3) + 20 * len(messages)


class Usage:
    """Token and dollar totals, per label (stage or arm) and overall. Thread-safe."""

    def __init__(self, data: dict | None = None):
        self.lock = threading.Lock()
        self.data = data or {}

    def add(self, label: str, model: str, usage: dict) -> None:
        pin, pout = PRICES.get(model, (0.15, 0.60))
        p, c = usage.get("prompt_tokens", 0), usage.get("completion_tokens", 0)
        with self.lock:
            for key in (label, "_total", "model:" + model):
                d = self.data.setdefault(key, {"prompt": 0, "completion": 0, "calls": 0, "usd": 0.0})
                d["prompt"] += p
                d["completion"] += c
                d["calls"] += 1
                d["usd"] += (p * pin + c * pout) / 1e6

    def snapshot(self) -> dict:
        with self.lock:
            return {k: dict(v) for k, v in self.data.items()}


def _secs(s: str | None) -> float:
    """Groq reset headers look like '7.66s', '2m59.56s' or '1h2m3s'."""
    if not s:
        return 0.0
    total = 0.0
    for num, unit in re.findall(r"([\d.]+)\s*(ms|h|m|s)", s):
        total += float(num) * {"ms": 0.001, "h": 3600, "m": 60, "s": 1}[unit]
    return total


def observe_headers(m: str, headers):
    """Remember the latest rate-limit headers per model, for the budget bars in the page."""
    keys = ("x-ratelimit-limit-tokens", "x-ratelimit-remaining-tokens", "x-ratelimit-reset-tokens",
            "x-ratelimit-limit-requests", "x-ratelimit-remaining-requests", "x-ratelimit-reset-requests")
    seen = {k: headers.get(k) for k in keys if headers.get(k)}
    if not seen:
        return
    with _QLOCK:
        q = load_quota()
        q.setdefault("headers", {})[m] = {**seen, "at": time.time()}
        save_quota(q)


_QLOCK = threading.Lock()


def load_quota() -> dict:
    try:
        q = json.loads(QUOTA_FILE.read_text())
    except Exception:  # noqa: BLE001
        q = {}
    today = dt.date.today().isoformat()
    if q.get("date") != today:
        q = {"date": today, "tokens": {}, "requests": {}, "headers": q.get("headers", {})}
    q.setdefault("tokens", {})
    q.setdefault("requests", {})
    return q


def save_quota(q: dict):
    QUOTA_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = QUOTA_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(q))
    tmp.replace(QUOTA_FILE)


def quota_report() -> dict:
    """Per model: tokens this app used today, the daily budget, and what Groq's last headers said."""
    q = load_quota()
    out = {"date": q["date"], "models": {}}
    for m in PRICES:
        h = q.get("headers", {}).get(m, {})
        tpm = h.get("x-ratelimit-limit-tokens")
        free = not tpm or float(tpm) < 50000
        age = time.time() - h.get("at", 0) if h else None
        left_min = h.get("x-ratelimit-remaining-tokens")
        reset = _secs(h.get("x-ratelimit-reset-tokens"))
        if left_min is not None and age is not None and age > reset:
            left_min = tpm                                    # the minute window has passed since we looked
        out["models"][m] = {
            "used_today": q["tokens"].get(m, 0), "requests_today": q["requests"].get(m, 0),
            "daily_budget": FREE_TPD if free else None,
            "tpm": int(float(tpm)) if tpm else None,
            "tpm_left": int(float(left_min)) if left_min is not None else None,
            "rpd": int(float(h["x-ratelimit-limit-requests"])) if h.get("x-ratelimit-limit-requests") else None,
            "rpd_left": int(float(h["x-ratelimit-remaining-requests"])) if h.get("x-ratelimit-remaining-requests") else None,
            "rpd_reset_s": _secs(h.get("x-ratelimit-reset-requests")) if h else None,
            "seen_s_ago": round(age) if age is not None else None, "free": free,
        }
    return out



class Router:
    """Chooses a model for each request from what Groq's headers and our own daily counts say is left."""

    def __init__(self, models: list[str], daily_budget: int = FREE_TPD - 10_000, log=None):
        self.models = models
        self.daily_budget = daily_budget
        self.log = log or (lambda *a, **k: None)
        self.lock = threading.Lock()
        self.s = {m: {"tpm": None, "left": None, "reset_at": 0.0, "rpd_left": None, "blocked_until": 0.0}
                  for m in models}

    # daily counts persist across runs and projects (limits are per organisation)
    def used_today(self, m: str) -> int:
        return load_quota()["tokens"].get(m, 0)

    def tpm(self, m: str) -> int:
        return self.s[m]["tpm"] or FREE_TPM

    def smallest_tpm(self) -> int:
        return min(self.tpm(m) for m in self.models)

    def observe(self, m: str, headers):
        st = self.s[m]
        try:
            if headers.get("x-ratelimit-limit-tokens"):
                st["tpm"] = int(float(headers["x-ratelimit-limit-tokens"]))
            if headers.get("x-ratelimit-remaining-tokens"):
                st["left"] = int(float(headers["x-ratelimit-remaining-tokens"]))
                st["reset_at"] = time.time() + _secs(headers.get("x-ratelimit-reset-tokens"))
            if headers.get("x-ratelimit-remaining-requests"):
                st["rpd_left"] = int(float(headers["x-ratelimit-remaining-requests"]))
        except ValueError:
            pass
        observe_headers(m, headers)


    def block(self, m: str, seconds: float, why: str):
        self.s[m]["blocked_until"] = time.time() + seconds
        self.log("wait", f"{m}: {why}; resting it for {seconds:.0f}s")

    def pick(self, need: int) -> tuple[str | None, float]:
        """(model, 0) if one can take `need` tokens now, else (None, seconds until the soonest one can)."""
        now, waits = time.time(), []
        for m in self.models:
            st = self.s[m]
            if need > self.tpm(m):
                continue                                   # this request can never fit this model's minute limit
            if self.used_today(m) + need > self.daily_budget or st["rpd_left"] == 0:
                waits.append(6 * 3600)                     # out for the day (as far as we can tell)
                continue
            if st["blocked_until"] > now:
                waits.append(st["blocked_until"] - now)
                continue
            if st["left"] is not None and st["left"] < need and st["reset_at"] > now:
                waits.append(st["reset_at"] - now + 0.5)
                continue
            return m, 0.0
        if not waits:
            raise GroqError(f"A request of ~{need} tokens is larger than every allowed model's tokens-per-minute limit.")
        return None, min(waits)


def record_usage(m: str, tokens: int):
    with _QLOCK:
        q = load_quota()
        q["tokens"][m] = q["tokens"].get(m, 0) + tokens
        q["requests"][m] = q["requests"].get(m, 0) + 1
        save_quota(q)


def check_key(key: str, model: str) -> dict:
    """Is the key valid, is the model there, and what is the tokens-per-minute limit (free plan or paid)?"""
    h = {"Authorization": f"Bearer {key}"}
    r = requests.get(f"{BASE_URL}/models", headers=h, timeout=20)
    if r.status_code != 200:
        return {"ok": False, "error": f"HTTP {r.status_code}: {r.text[:200]}"}
    ids = sorted(m["id"] for m in r.json().get("data", []))
    out = {"ok": True, "model_available": model in ids, "models": ids}
    r = requests.post(f"{BASE_URL}/chat/completions", headers=h, timeout=60,
                      json={"model": model, "messages": [{"role": "user", "content": "Reply with OK."}],
                            "max_completion_tokens": 64})
    observe_headers(model, r.headers)
    tpm = r.headers.get("x-ratelimit-limit-tokens")
    out["tpm"] = int(float(tpm)) if tpm else None
    out["free_tier_likely"] = bool(out["tpm"] and out["tpm"] < 50000)
    out["router_models"] = [m for m in PRICES if m in ids]
    if r.status_code != 200:
        out["chat_error"] = f"HTTP {r.status_code}: {r.text[:200]}"
    return out


class Groq:
    """One logical model client. With a Router it may send each call to a different model (lean / free mode);
    without one it always uses `model`."""

    def __init__(self, key: str, model: str, usage: Usage, cancel: threading.Event | None = None,
                 log=None, max_tokens: int = 16384, router: Router | None = None, max_wait: float = 1800):
        if not key:
            raise GroqError("No Groq API key. Paste one at the top of the page (docs/GROQ.md).")
        self.key, self.model, self.usage, self.router = key, model, usage, router
        self.cancel = cancel or threading.Event()
        self.log = log or (lambda *a, **k: None)
        self.max_tokens = max_tokens
        self.max_wait = max_wait

    @property
    def tpm(self) -> int | None:
        return self.router.smallest_tpm() if self.router else None

    def _sleep(self, seconds: float):
        for _ in range(int(seconds * 2) + 1):
            if self.cancel.is_set():
                raise Cancelled()
            time.sleep(0.5)

    def chat(self, messages: list[dict], label: str, tools: list[dict] | None = None, temperature: float = 0.3,
             max_tokens: int | None = None, effort: str = "medium", json_mode: bool = False) -> dict:
        clean = [_clean(m) for m in messages]
        cap = max_tokens or self.max_tokens
        waited = 0.0
        for attempt in range(40):
            if self.cancel.is_set():
                raise Cancelled()
            model = self.model
            if self.router:
                need = est_tokens(clean, tools) + min(cap, 4000)
                model, wait = self.router.pick(need)
                if model is None:
                    if wait > self.max_wait or waited + wait > 3 * self.max_wait:
                        raise QuotaPaused(f"All models are out of quota for about {wait / 60:.0f} more minutes "
                                          "(free plan daily limit). Progress is saved; run this step again later.")
                    self.log("wait", f"all models busy; waiting {wait:.0f}s for the minute limit to reset")
                    self._sleep(wait)
                    waited += wait
                    continue
            body = {"model": model, "messages": clean, "temperature": temperature,
                    "max_completion_tokens": min(cap, MAX_COMPLETION.get(model, 65536))}
            if tools:
                body["tools"] = tools
                body["tool_choice"] = "auto"
            if "gpt-oss" in model or "qwen" in model:
                body["reasoning_effort"] = effort if "gpt-oss" in model else ("none" if effort == "low" else "default")
            if "qwen" in model:
                body["reasoning_format"] = "parsed" if tools else "hidden"
            if json_mode:
                body["response_format"] = {"type": "json_object"}
            try:
                r = requests.post(f"{BASE_URL}/chat/completions", json=body,
                                  headers={"Authorization": f"Bearer {self.key}"}, timeout=900)
            except requests.RequestException as e:
                if attempt > 6:
                    raise GroqError(f"network error: {e}")
                self._sleep(5 * (attempt + 1))
                continue
            if self.router:
                self.router.observe(model, r.headers)
            else:
                observe_headers(model, r.headers)
            if r.status_code == 429:
                ra = float(r.headers.get("retry-after", 0) or 0) or 20
                text = r.text.lower()
                if self.router:
                    daily = "per day" in text or "tpd" in text or "rpd" in text or ra > 600
                    self.router.block(model, max(ra, 3600 if daily else ra), "daily limit reached" if daily
                                      else "minute limit reached")
                    continue
                if ra > self.max_wait:
                    raise QuotaPaused(f"Groq rate limit: retry after {ra / 60:.0f} minutes. Run this step again later.")
                self.log("wait", f"Groq HTTP 429; waiting {ra:.0f}s")
                self._sleep(ra)
                continue
            if r.status_code in (500, 502, 503, 504):
                self.log("wait", f"Groq HTTP {r.status_code}; retrying")
                self._sleep(min(60, 5 * 2 ** min(attempt, 4)))
                continue
            if r.status_code == 413 and self.router:
                self.router.block(model, 120, "request too large for this model's minute limit")
                continue
            if r.status_code == 400 and json_mode and "json" in r.text.lower():
                json_mode = False                         # some models refuse JSON mode; ask in plain text instead
                continue
            if r.status_code == 400 and "reasoning" in r.text.lower() and "reasoning_effort" in body:
                effort = "medium"
                continue
            break
        else:
            raise GroqError("Groq kept refusing the request (rate limits); try again later.")
        if r.status_code == 413:
            raise GroqError("Groq HTTP 413: this request is larger than your plan's tokens-per-minute limit. "
                            "Turn on lean mode (it is automatic when the key check finds the free plan).")
        if r.status_code != 200:
            raise GroqError(f"Groq HTTP {r.status_code}: {r.text[:500]}")
        data = r.json()
        u = data.get("usage", {})
        self.usage.add(label, model, u)
        record_usage(model, u.get("total_tokens", u.get("prompt_tokens", 0) + u.get("completion_tokens", 0)))
        msg = data["choices"][0]["message"]
        msg["_model"] = model
        return msg


def _clean(m: dict) -> dict:
    """Keep only the fields Groq accepts on input (it rejects `name`, and reasoning is not re-sent)."""
    out = {"role": m["role"], "content": m.get("content") or ""}
    if m.get("tool_calls"):
        out["tool_calls"] = [{"id": t["id"], "type": "function",
                              "function": {"name": t["function"]["name"], "arguments": t["function"]["arguments"]}}
                             for t in m["tool_calls"]]
    if m["role"] == "tool":
        out["tool_call_id"] = m["tool_call_id"]
    return out
