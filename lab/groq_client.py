"""GroqCloud client (OpenAI-compatible chat completions) with a rate-limit-aware model router.

Keys of other services (OpenAI, Anthropic, Gemini, OpenRouter, or any compatible one) go through the same client with
one model at a time: see providers.py.

Free plan (console.groq.com/docs/rate-limits, 2026-11-13): gpt-oss-120b, gpt-oss-20b and qwen3.8-27b each allow
30 requests/min, 1K requests/day, 8K tokens/min and 200K tokens/day. A request bigger than the tokens-per-minute
limit is refused outright (HTTP 413), so on the free plan every request must stay small (see agent.py, lean mode),
and the router spreads the work across models: it reads Groq's x-ratelimit-* headers after every call, counts each
model's tokens for the day, and sends each request to a model that has room, switching when one runs out.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import threading
import time
from pathlib import Path

import requests

from providers import GROQ, chat_models, default_model, provider_of

OTHER_TPM = 200_000             # assumed for other services until their headers say more
THINK_ROOM = 4000               # other services' models may think inside the completion cap: room for that
_DROP: dict[str, set] = {}      # learned: request fields a model refused

# USD per million tokens (input, output). console.groq.com/docs/models, 2026-11-13.
PRICES = {
    "openai/gpt-oss-120b": (0.15, 0.60),
    "openai/gpt-oss-20b": (0.075, 0.30),
    "qwen/qwen3.8-27b": (0.80, 4.00),
}
MAX_COMPLETION = {"qwen/qwen3.8-27b": 16384}
_OUT_CAP: dict[str, int] = {}  # learned: models that refused on output tokens per minute get shorter replies
FREE_TPM = 8000
FREE_TPD = 200_000
QUOTA_FILE = Path(os.environ.get("LEDGER_LAB_WORKSPACES") or Path(__file__).resolve().parents[1] / "workspaces") \
    / "_quota.json"


class Cancelled(Exception):
    pass


class GroqError(Exception):
    pass


class ModelOut(GroqError):
    """A client pinned to one model found that model out of today's tokens (raised instead of a long wait, so the
    caller can move the work to another model)."""

    def __init__(self, model: str, wait: float):
        super().__init__(f"{model} is out of today's free tokens (back in about {_fmt_wait(wait)})")
        self.model, self.wait = model, wait


class QuotaPaused(GroqError):
    """Every allowed model is out of quota for a long time (usually the daily limit). Resume later."""


_EST: dict[str, float] = {}    # per model: Groq's real prompt tokens / our estimate (tokenisers differ; code runs dense)
_OUT: dict[str, float] = {}    # per model: a running average of completion tokens, for booking the minute window
# Measured 14 Nov 2026 on all three free models: Groq's minute limit charges prompt + actual completion tokens, and it
# does not refuse a request whose completion cap exceeds what is left. So the router books the expected reply, not the
# cap; booking the cap cost 15-25 s of waiting on every call.


def book_out(model: str, cap: int) -> int:
    return int(min(cap, max(300, 1.5 * _OUT.get(model, 900))))


def learn_out(model: str, completion_tokens: int):
    if not completion_tokens:
        return
    _OUT[model] = round(0.7 * _OUT.get(model, float(completion_tokens)) + 0.3 * completion_tokens)
    with _QLOCK:
        q = load_quota()
        q["out"] = {**q.get("out", {}), model: _OUT[model]}
        save_quota(q)


def _raw_est(messages, tools=None) -> int:
    n = sum(len(m.get("content") or "") + len(json.dumps(m.get("tool_calls") or "")) for m in messages)
    n += len(json.dumps(tools)) if tools else 0
    return int(n / 3.3) + 20 * len(messages)


def est_tokens(messages, tools=None, model: str | None = None) -> int:
    """Prompt tokens a request will cost on `model`, from its length, scaled by what Groq counted so far."""
    return int(_raw_est(messages, tools) * _EST.get(model or "", 1.0))


def learn_estimate(model: str, messages, tools, prompt_tokens: int):
    raw = _raw_est(messages, tools)
    if raw > 500 and prompt_tokens:
        ratio = min(2.0, max(0.85, prompt_tokens / raw))      # measured 0.72 on all three models; 0.85 keeps a margin
        _EST[model] = round(0.7 * _EST.get(model, 1.0) + 0.3 * ratio, 3)
        with _QLOCK:
            q = load_quota()
            q["est"] = {**q.get("est", {}), model: _EST[model]}   # kept across restarts and days
            save_quota(q)


class Usage:
    """Token and dollar totals, per label (stage or arm) and overall. Thread-safe."""

    def __init__(self, data: dict | None = None):
        self.lock = threading.Lock()
        self.data = data or {}

    def add(self, label: str, model: str, usage: dict) -> None:
        pin, pout = PRICES.get(model, (0.0, 0.0))            # other services: tokens are counted, prices are not known here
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


def split_keys(s: str | None) -> list[str]:
    """One key, or several separated by commas, spaces or new lines. Each key is its own Groq organisation's
    quota only if it was made in a different organisation (two keys of one organisation share limits)."""
    out = []
    for k in re.split(r"[\s,;]+", s or ""):
        if k and k not in out:
            out.append(k)
    return out


def key_id(key: str) -> str:
    """A short fingerprint, so quota files and logs never hold the key itself."""
    return hashlib.sha256(key.encode()).hexdigest()[:8]


def lane_name(key: str, model: str) -> str:
    return f"{key_id(key)}|{model}"


_QLOCK = threading.Lock()


def load_quota() -> dict:
    try:
        q = json.loads(QUOTA_FILE.read_text())
    except Exception:  # noqa: BLE001
        q = {}
    today = dt.date.today().isoformat()
    if q.get("date") != today:
        q = {"date": today, "headers": q.get("headers", {}), "est": q.get("est", {}), "out": q.get("out", {}),
             "blocked": {k: v for k, v in q.get("blocked", {}).items() if v > time.time()}}
    for f in ("tokens", "requests", "lanes", "headers", "blocked"):
        q.setdefault(f, {})
    return q


def save_quota(q: dict):
    QUOTA_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = QUOTA_FILE.with_suffix(f".{threading.get_ident()}.tmp")
    tmp.write_text(json.dumps(q))
    tmp.replace(QUOTA_FILE)


def observe_headers(lane: str, headers):
    """Remember the latest rate-limit headers per lane (key + model), for the router and the budget bars."""
    keys = ("x-ratelimit-limit-tokens", "x-ratelimit-remaining-tokens", "x-ratelimit-reset-tokens",
            "x-ratelimit-limit-requests", "x-ratelimit-remaining-requests", "x-ratelimit-reset-requests")
    seen = {k: headers.get(k) for k in keys if headers.get(k)}
    if not seen:
        return
    with _QLOCK:
        q = load_quota()
        q["headers"][lane] = {**seen, "at": time.time()}
        save_quota(q)


def record_usage(lane: str, tokens: int):
    model = lane.split("|", 1)[1]
    with _QLOCK:
        q = load_quota()
        q["lanes"][lane] = q["lanes"].get(lane, 0) + tokens
        q["tokens"][model] = q["tokens"].get(model, 0) + tokens
        q["requests"][model] = q["requests"].get(model, 0) + 1
        save_quota(q)


def persist_block(lane: str, until: float):
    with _QLOCK:
        q = load_quota()
        q["blocked"][lane] = until
        save_quota(q)


def quota_report(keys: list[str] | None = None) -> dict:
    """Per model, summed over the given keys (or every key seen today): tokens this app used, the daily budget,
    and what Groq's latest headers said about the minute window and the requests left today."""
    q = load_quota()
    out = {"date": q["date"], "models": {}}
    now = time.time()
    ids = {key_id(k) for k in keys} if keys else None
    other = keys and provider_of(keys[0]) is not GROQ
    seen = sorted({ln.split("|", 1)[1] for ln in list(q["headers"]) + list(q["lanes"]) if ln.split("|", 1)[0] in (ids or ())})
    for m in (seen if other else PRICES):
        lanes = sorted({ln for ln in list(q["headers"]) + list(q["lanes"]) if ln.endswith("|" + m)
                        and (ids is None or ln.split("|", 1)[0] in ids)})
        if not lanes:
            out["models"][m] = {"used_today": 0, "requests_today": 0, "daily_budget": FREE_TPD, "tpm": None,
                                "tpm_left": None, "rpd": None, "rpd_left": None, "rpd_reset_s": None,
                                "seen_s_ago": None, "free": True, "keys": 0, "blocked_s": 0}
            continue
        tpm = tpm_left = rpd = rpd_left = 0
        free, ages, resets = True, [], []
        for ln in lanes:
            h = q["headers"].get(ln, {})
            t = float(h.get("x-ratelimit-limit-tokens") or (OTHER_TPM if other else FREE_TPM))
            free = free and t < 50000 and not other
            age = now - h.get("at", now)
            left = float(h.get("x-ratelimit-remaining-tokens") or t)
            tpm += t
            tpm_left += min(t, left + age * t / 60)                # Groq refills the minute bucket continuously
            rpd += float(h.get("x-ratelimit-limit-requests") or 0)
            rpd_left += float(h.get("x-ratelimit-remaining-requests") or 0)
            if h:
                ages.append(age)
                resets.append(_secs(h.get("x-ratelimit-reset-requests")))
        blocked = max([q["blocked"].get(ln, 0) - now for ln in lanes] + [0])
        out["models"][m] = {
            "used_today": sum(q["lanes"].get(ln, 0) for ln in lanes), "requests_today": q["requests"].get(m, 0),
            "daily_budget": FREE_TPD * len(lanes) if free else None, "keys": len(lanes),
            "tpm": int(tpm), "tpm_left": int(tpm_left), "rpd": int(rpd) or None, "rpd_left": int(rpd_left) if rpd else None,
            "rpd_reset_s": min(resets) if resets else None, "seen_s_ago": round(min(ages)) if ages else None,
            "free": free, "blocked_s": round(blocked),
        }
    return out


# Live state of every lane (one key + one model), shared by all routers in this process, so the build, the
# evaluation and the transfer step never overbook the same minute window.
_LANES: dict[str, dict] = {}
_LLOCK = threading.Lock()


def _lane_state(name: str) -> dict:
    st = _LANES.get(name)
    if st is None:
        st = _LANES[name] = {"tpm": None, "left": None, "at": 0.0, "rpd_left": None, "blocked_until": 0.0,
                             "inflight": 0, "last_used": 0.0, "busy": 0, "eff": 1.0}
        h = load_quota()["headers"].get(name)                  # warm start from the last headers we saw
        if h:
            try:
                st["tpm"] = int(float(h["x-ratelimit-limit-tokens"])) if h.get("x-ratelimit-limit-tokens") else None
                st["left"] = int(float(h["x-ratelimit-remaining-tokens"])) if h.get("x-ratelimit-remaining-tokens") else None
                st["rpd_left"] = int(float(h["x-ratelimit-remaining-requests"])) if h.get("x-ratelimit-remaining-requests") else None
                st["at"] = h.get("at", 0.0)
            except (ValueError, TypeError):
                pass
    return st


class Router:
    """Chooses a lane (key + model) for each request. It alternates: of the lanes that can take the request now,
    it picks the one used least recently, so the work rotates across models (and keys) instead of draining one
    model until Groq refuses. Before sending, it books the request's tokens against that lane's minute window
    (Groq refills the window continuously, about tpm/60 tokens a second), so even several runs in one process
    do not overbook a lane. Daily counts persist in workspaces/_quota.json, because limits are per organisation."""

    def __init__(self, models: list[str], daily_budget: int = FREE_TPD - 10_000, log=None,
                 keys: list[str] | None = None):
        self.models = models
        self.daily_budget = daily_budget
        self.log = log or (lambda *a, **k: None)
        self.keys: list[str] = []
        self.lanes: list[tuple[str, str, str]] = []
        if keys:
            self.set_keys(keys)

    def set_keys(self, keys: list[str]):
        if not _EST:
            _EST.update(load_quota().get("est", {}))          # learned token scales from earlier runs
        if not _OUT:
            _OUT.update(load_quota().get("out", {}))
        self.keys = list(keys)
        # interleave so that consecutive lanes differ in model first, then in key
        self.lanes = [(k, m, lane_name(k, m)) for m in self.models for k in self.keys]
        for k, _, n in self.lanes:
            if provider_of(k) is not GROQ:
                self.daily_budget = 10 ** 12                   # no free daily budget to keep to
                with _LLOCK:
                    _lane_state(n)["default_tpm"] = OTHER_TPM

    @staticmethod
    def _tpm(st) -> int:
        return st["tpm"] or st.get("default_tpm") or FREE_TPM

    def smallest_tpm(self) -> int:
        with _LLOCK:
            return min(self._tpm(_lane_state(n)) for _, _, n in self.lanes) if self.lanes else FREE_TPM

    def tpm(self, m: str) -> int:
        with _LLOCK:
            return min(self._tpm(_lane_state(n)) for _, mm, n in self.lanes if mm == m)

    @staticmethod
    def _avail(st, now) -> float:
        tpm = Router._tpm(st) * st.get("eff", 1.0)
        if st["left"] is None:
            base = tpm
        else:
            base = min(tpm, st["left"] - Router._tpm(st) * (1 - st.get("eff", 1.0))
                       + max(0.0, now - st["at"]) * tpm / 60)
        return base - st["inflight"]

    def pick(self, raw: int, cap: int = 0, min_out: int = 0):
        """((key, model, lane, need), 0) if a lane can take the request now, else (None, seconds until one can).
        `raw` is the unscaled prompt estimate; each model's need is raw x its learned scale + the completion cap.
        Models whose replies were capped below `min_out` (qwen's output limit) are used only if nothing else is."""
        # A model whose replies Groq capped (qwen's output-per-minute limit) is used only when the cap still fits
        # the reply this model usually gives, or when every other lane would wait more than 8 s anyway.
        # (the cap is compared with the usual reply plus 20%; comparing with the booking, 1.5x, left qwen idle
        # for whole builds once its cap had dropped to about 1,000 tokens: 21 Nov 2026, 3 of 39 calls)
        fits = {m: _OUT_CAP.get(m, 1 << 30) >= min(min_out or cap, int(1.2 * _OUT.get(m, 900))) for m in self.models}
        if min_out and any(fits.values()) and not all(fits.values()):
            keep = [ln for ln in self.lanes if fits[ln[1]]]
            full, self.lanes = self.lanes, keep
            try:
                got = self.pick(raw, cap)
            finally:
                self.lanes = full
            if got[0] is not None or got[1] < 8:
                return got
        q = load_quota()
        now, waits, ready = time.time(), [], []
        why: dict[str, str] = {}
        with _LLOCK:
            for key, m, n in self.lanes:
                need = int(raw * _EST.get(m, 1.0)) + book_out(m, cap)
                st = _lane_state(n)
                tpm = self._tpm(st)
                if need > tpm * 0.95:
                    continue                                   # can never fit this lane's minute window
                blocked = max(st["blocked_until"], q["blocked"].get(n, 0))
                if q["lanes"].get(n, 0) + need > self.daily_budget or st["rpd_left"] == 0:
                    waits.append(6 * 3600)                     # out for the day (as far as we can tell)
                    why.setdefault(m, "daily")
                    continue
                if blocked > now:
                    waits.append(blocked - now)
                    why.setdefault(m, "daily" if q["blocked"].get(n, 0) > now else "resting")
                    continue
                avail = self._avail(st, now)
                if avail < need:
                    waits.append((need - avail) / (tpm * st.get("eff", 1.0) / 60) + 0.5)
                    why[m] = "minute"
                    continue
                ready.append((st["last_used"], -(self.daily_budget - q["lanes"].get(n, 0)), key, m, n, need))
            if ready:
                ready.sort()
                _, _, key, m, n, need = ready[0]
                st = _lane_state(n)
                st["inflight"] += need
                st["last_used"] = now
                return (key, m, n, need), 0.0
        if not waits:
            raise GroqError(f"A request of ~{raw + cap} tokens is larger than every allowed model's tokens-per-minute "
                            "limit.")
        self.last_why = why
        return None, min(waits)

    def wait_reason(self) -> str:
        """Plain words for the last wait: which models are out for today, resting, or at their minute limit."""
        why = getattr(self, "last_why", {}) or {}
        short = lambda m: m.split("/")[-1]                       # noqa: E731
        parts = []
        for kind, words in (("daily", "out of today's tokens"), ("resting", "resting after a refusal"),
                            ("minute", "at the per-minute limit")):
            ms = [short(m) for m, k in why.items() if k == kind]
            if ms:
                parts.append(f"{', '.join(ms)} {'is' if len(ms) == 1 else 'are'} {words}")
        return "; ".join(parts) or "every model is at its minute limit"

    def release(self, lane: str, need: int, headers=None):
        """The request is answered (or failed): drop its booking and learn from Groq's headers."""
        with _LLOCK:
            st = _lane_state(lane)
            st["inflight"] = max(0, st["inflight"] - need)
        if headers is not None:
            _learn(lane, headers)

    def ok(self, lane: str):
        """A request on this lane succeeded: forget its busy streak, and slowly trust its headers again."""
        with _LLOCK:
            st = _lane_state(lane)
            st["busy"] = 0
            st["eff"] = min(1.0, st.get("eff", 1.0) + 0.02)

    def tighten(self, lane: str):
        """Groq refused on the minute limit although our booking said there was room: this lane's real limit is
        tighter than its headers show (seen on qwen). Use 15% less of its minute window, down to half."""
        with _LLOCK:
            st = _lane_state(lane)
            st["eff"] = max(0.5, round(st.get("eff", 1.0) * 0.85, 3))

    def busy(self, lane: str, said: str):
        """Groq refused without naming a limit (overloaded model): back off 15 s, 30 s, 60 s ... up to 5 min."""
        with _LLOCK:
            st = _lane_state(lane)
            st["busy"] += 1
            wait = min(300, 15 * 2 ** (st["busy"] - 1))
        self.block(lane, wait, f"{provider_of(self.keys[0]).label} is busy (HTTP 429: {said or 'no detail'})")

    def block(self, lane: str, seconds: float, why: str, daily: bool = False):
        until = time.time() + seconds
        with _LLOCK:
            _lane_state(lane)["blocked_until"] = until       # Groq's retry-after already says when it has room
        if daily:
            persist_block(lane, until)                         # survives a restart of the app
        kid, model = lane.split("|", 1)
        who = f"{model} (key {kid})" if len(self.keys) > 1 else model
        self.log("wait", f"{who}: {why}; resting it for {_fmt_wait(seconds)}")


def _learn(lane: str, headers):
    """Update a lane's live state from Groq's x-ratelimit-* headers, and remember them on disk."""
    with _LLOCK:
        st = _lane_state(lane)
        try:
            if headers.get("x-ratelimit-limit-tokens"):
                st["tpm"] = int(float(headers["x-ratelimit-limit-tokens"]))
            if headers.get("x-ratelimit-remaining-tokens"):
                st["left"] = int(float(headers["x-ratelimit-remaining-tokens"]))
                st["at"] = time.time()
            if headers.get("x-ratelimit-remaining-requests"):
                st["rpd_left"] = int(float(headers["x-ratelimit-remaining-requests"]))
        except ValueError:
            pass
    observe_headers(lane, headers)


def _fmt_wait(s: float) -> str:
    return f"{s:.0f}s" if s < 120 else f"{s / 60:.0f} min" if s < 7200 else f"{s / 3600:.1f} h"


def _retry_after(r) -> float:
    """Seconds to wait after a 429: the retry-after header, or 'try again in 2m59.5s' in the message."""
    try:
        ra = float(r.headers.get("retry-after") or 0)
    except ValueError:
        ra = 0.0
    m = re.search(r"try again in ((?:[\d.]+\s*(?:ms|h|m|s))+)", r.text)
    return max(ra, _secs(m.group(1)) if m else 0.0) or 20.0


def check_key(key: str, model: str) -> dict:
    """Are the keys valid, which models do they have, and what are the limits (free plan or paid)? Sends one
    tiny request per key and model, so the router starts with real headers for every lane instead of guessing."""
    keys = split_keys(key)
    if not keys:
        return {"ok": False, "error": "no key"}
    one_provider(keys)
    if provider_of(keys[0]) is not GROQ:
        return check_other(keys, model)
    out = {"ok": True, "keys": len(keys), "per_key": [], "provider": "groq", "provider_label": "Groq"}
    model = model if model in PRICES else next(iter(PRICES))
    out["model"] = model
    ids_all = None
    for k in keys:
        h = {"Authorization": f"Bearer {k}"}
        r = requests.get(f"{GROQ.base}/models", headers=h, timeout=20)
        if r.status_code != 200:
            return {"ok": False, "error": f"key {key_id(k)}: HTTP {r.status_code}: {r.text[:200]}"}
        ids = sorted(m["id"] for m in r.json().get("data", []))
        ids_all = ids if ids_all is None else [i for i in ids_all if i in ids]
        info = {"key": key_id(k), "models": {}}
        for m in [model] + [x for x in PRICES if x != model and x in ids]:
            body = {"model": m, "messages": [{"role": "user", "content": "Reply with OK."}], "max_completion_tokens": 32}
            if "gpt-oss" in m:
                body["reasoning_effort"] = "low"
            if "qwen" in m:
                body["reasoning_effort"] = "none"
            rr = requests.post(f"{GROQ.base}/chat/completions", headers=h, timeout=60, json=body)
            _learn(lane_name(k, m), rr.headers)
            tpm = rr.headers.get("x-ratelimit-limit-tokens")
            info["models"][m] = {"status": rr.status_code, "tpm": int(float(tpm)) if tpm else None}
            if rr.status_code == 429:
                daily = _is_daily(rr.text, _retry_after(rr))
                info["models"][m]["daily_limit_reached"] = daily
                if daily:
                    persist_block(lane_name(k, m), time.time() + _retry_after(rr))
        out["per_key"].append(info)
    first = out["per_key"][0]["models"].get(model, {})
    out["models"] = ids_all
    out["model_available"] = model in ids_all
    out["tpm"] = first.get("tpm")
    out["free_tier_likely"] = bool(out["tpm"] and out["tpm"] < 50000)
    out["lean"] = out["free_tier_likely"]
    out["router_models"] = [m for m in PRICES if m in ids_all]
    if first.get("status") not in (200, None):
        out["chat_error"] = f"HTTP {first.get('status')} from {model}"
    return out


def one_provider(keys: list[str]):
    if len({provider_of(k).id for k in keys}) > 1:
        raise GroqError("Use keys from one service at a time: these belong to "
                        + " and ".join(sorted({provider_of(k).label for k in keys})) + ".")


def check_other(keys: list[str], model: str) -> dict:
    """The same check for a key of another service: its chat models, and one tiny request to the chosen one.
    These runs use the lean harness too (small, bounded requests), with one model and no daily budget."""
    p = provider_of(keys[0])
    out = {"ok": True, "keys": len(keys), "per_key": [], "provider": p.id, "provider_label": p.label, "lean": True,
           "free_tier_likely": False}
    h = {"Authorization": f"Bearer {keys[0]}"}
    r = requests.get(f"{p.base}/models", timeout=30, headers={"x-api-key": keys[0], "anthropic-version": "2023-06-01"}
                     if p.id == "anthropic" else h, params={"limit": 1000} if p.id == "anthropic" else None)
    if r.status_code in (400, 401, 403):
        return {"ok": False, "error": f"{p.label} refused the key: HTTP {r.status_code}", "provider_label": p.label}
    try:
        ids = chat_models(p, [m["id"] for m in r.json().get("data", [])]) if r.ok else []
    except ValueError:
        ids = []
    model = model if model in ids else default_model(p, ids) or model
    out.update(models=ids or [model], model=model, model_available=True, router_models=[model])
    for k in keys:
        usage = Usage()
        try:
            Groq(k, model, usage, max_wait=0).chat([{"role": "user", "content": "Reply with OK."}], "check", max_tokens=32, effort="low")
        except (GroqError, QuotaPaused) as e:
            if re.search(r"HTTP 40[123]|no credit", str(e)):
                return {"ok": False, "error": f"key {key_id(k)}: {str(e)[:200]}", "provider_label": p.label}
            out["chat_error"] = str(e)[:200]
        tpm = load_quota()["headers"].get(lane_name(k, model), {}).get("x-ratelimit-limit-tokens")
        out["per_key"].append({"key": key_id(k), "models": {model: {"tpm": int(float(tpm)) if tpm else None}}})
    out["tpm"] = out["per_key"][0]["models"][model]["tpm"]
    return out


def resolve_model(key: str, model: str | None) -> str:
    """The model to use with this key: the one asked for if it belongs to the key's service, else its default."""
    keys = split_keys(key)
    one_provider(keys)
    groq = provider_of(keys[0]) is GROQ
    if groq:
        return model if model in PRICES else next(iter(PRICES))
    if model and (model not in PRICES or provider_of(keys[0]).id in ("openrouter", "custom")):
        return model
    info = check_other(keys[:1], "")
    if not info["ok"]:
        raise GroqError(info["error"])
    return info["model"]


def _is_daily(text: str, wait: float) -> bool:
    t = text.lower()
    return "per day" in t or "(tpd)" in t or "(rpd)" in t or wait > 600


class RequestTooLarge(GroqError):
    """Groq said the request alone is bigger than the minute limit (HTTP 413). The caller should send less."""


class Groq:
    """One logical model client. With a Router it may send each call to a different key and model (lean / free
    mode); without one it always uses `model` with the first key."""

    def __init__(self, key: str, model: str, usage: Usage, cancel: threading.Event | None = None,
                 log=None, max_tokens: int = 16384, router: Router | None = None, max_wait: float = 1800,
                 fail_fast_daily: bool = False):
        self.keys = split_keys(key)
        if not self.keys:
            raise GroqError("No API key. Paste one at the top of the page.")
        self.key, self.model, self.usage, self.router = self.keys[0], model, usage, router
        one_provider(self.keys)
        self.provider = provider_of(self.key)
        if router is not None and not router.keys:
            router.set_keys(self.keys)
        self.cancel = cancel or threading.Event()
        self.log = log or (lambda *a, **k: None)
        if router is not None:
            router.log = self.log
        self.max_tokens = max_tokens
        self.max_wait = max_wait
        self.fail_fast_daily = fail_fast_daily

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
        attempt = -1
        while True:
            attempt += 1                                  # counts real requests only; waiting is bounded by time
            if attempt >= 40:
                raise GroqError(f"{self.provider.label} kept refusing the request (rate limits); try again later.")
            if self.cancel.is_set():
                raise Cancelled()
            key, model, lane, need = self.key, self.model, lane_name(self.key, self.model), 0
            if self.router:
                picked, wait = self.router.pick(_raw_est(clean, tools), min(cap, 4000), min_out=min(cap, 2000))
                if picked is None:
                    if self.fail_fast_daily and wait > 120 and "daily" in (getattr(self.router, "last_why", {}) or {}).values():
                        raise ModelOut(self.router.models[0], wait)
                    if wait > self.max_wait or waited + wait > 3 * self.max_wait:
                        raise QuotaPaused(f"All models are out of quota for about {_fmt_wait(wait)} more "
                                          "(free plan daily limit). Progress is saved; run this step again later.")
                    if wait > 5:
                        self.log("wait", f"{self.router.wait_reason()}; waiting {_fmt_wait(wait)}")
                    self._sleep(wait)
                    waited += wait
                    attempt -= 1                          # a wait is not a request
                    continue
                key, model, lane, need = picked
            body = {"model": model, "messages": clean, "temperature": temperature,
                    "max_completion_tokens": min(cap, MAX_COMPLETION.get(model, 65536), _OUT_CAP.get(model, 65536))}
            if tools:
                body["tools"] = tools
                body["tool_choice"] = "auto"
            if "gpt-oss" in model or "qwen" in model:
                body["reasoning_effort"] = effort if "gpt-oss" in model else ("none" if effort == "low" else "default")
            if "qwen" in model:
                body["reasoning_format"] = "parsed" if tools else "hidden"
            if json_mode:
                body["response_format"] = {"type": "json_object"}
            if self.provider is not GROQ:
                self._other_body(body, effort)
            try:
                r = requests.post(f"{self.provider.base}/chat/completions", json=body,
                                  headers={"Authorization": f"Bearer {key}"}, timeout=900)
            except requests.RequestException as e:
                if self.router:
                    self.router.release(lane, need)
                if attempt > 6:
                    raise GroqError(f"network error: {e}")
                self._sleep(5 * (attempt + 1))
                continue
            if self.router:
                self.router.release(lane, need, r.headers)
            else:
                observe_headers(lane, r.headers)
            if r.status_code == 400 and self.provider is not GROQ and self._refused_field(model, body, r.text):
                continue
            if r.status_code == 429 and self.provider is not GROQ and \
                    re.search(r"insufficient_quota|credit balance|billing", r.text, re.I):
                raise GroqError(f"{self.provider.label} says this key has no credit left. Add credit to the account, "
                                "or use another key, then resume.")
            if r.status_code == 429:
                ra = _retry_after(r)
                daily = _is_daily(r.text, ra)
                limit = daily or "per minute" in r.text.lower() or "(tpm)" in r.text.lower()
                try:
                    said = str(r.json().get("error", {}).get("message", ""))[:140]
                except ValueError:
                    said = r.text[:140]
                if self.router and "output tokens" in r.text.lower():
                    # qwen also limits OUTPUT tokens per minute (no header for it): rest the lane for the whole
                    # window and ask this model for shorter replies from now on
                    if _OUT_CAP.get(model, 1 << 30) <= 800:
                        self.router.busy(lane, "output-token minute limit, replies already at the 800-token floor")
                        continue
                    _OUT_CAP[model] = max(800, int(body["max_completion_tokens"] * 0.75))
                    self.router.block(lane, max(ra, 60), f"output-token minute limit; replies capped at "
                                                         f"{_OUT_CAP[model]} tokens from now on")
                    continue
                if self.router:
                    if limit:
                        if not daily:
                            self.router.tighten(lane)
                        self.router.block(lane, max(ra, 3600) if daily and ra < 60 else ra,
                                          ("daily limit reached" if daily else "minute limit reached")
                                          + (f" ({self.provider.label}: {said})" if said else ""), daily=daily)
                    else:
                        self.router.busy(lane, said)
                    continue
                if ra > self.max_wait:
                    raise QuotaPaused(f"{self.provider.label} rate limit: retry after {_fmt_wait(ra)}. Run this step again later.")
                self.log("wait", f"{self.provider.label} HTTP 429; waiting {_fmt_wait(ra)}")
                self._sleep(ra)
                continue
            if r.status_code in (500, 502, 503, 504, 529):
                if attempt > 8:
                    raise GroqError(f"{self.provider.label} keeps failing (HTTP {r.status_code}); try again later.")
                self.log("wait", f"{self.provider.label} HTTP {r.status_code}; retrying")
                self._sleep(min(60, 5 * 2 ** min(attempt, 4)))
                continue
            if r.status_code == 413:
                raise RequestTooLarge(f"{self.provider.label} HTTP 413 from {model}: the request (~{est_tokens(clean, tools, model)} tokens "
                                      "estimated) is larger than the minute limit.")
            if r.status_code == 400 and json_mode and "json" in r.text.lower():
                json_mode = False                         # some models refuse JSON mode; ask in plain text instead
                continue
            if r.status_code == 400 and "called a tool" in r.text.lower() and attempt < 4:
                # gpt-oss sometimes tries a tool call in a request that offers none; Groq refuses it with HTTP 400
                # ("Tool choice is none, but model called a tool"). A resend usually answers (21 Nov 2026).
                temperature = max(0.1, temperature - 0.1)
                continue
            if r.status_code == 400 and "reasoning" in r.text.lower() and "reasoning_effort" in body:
                effort = "medium"
                continue
            break
        if r.status_code != 200:
            raise GroqError(f"{self.provider.label} HTTP {r.status_code}: {r.text[:500]}")
        if self.router:
            self.router.ok(lane)
        data = r.json()
        u = data.get("usage", {})
        learn_estimate(model, clean, tools, u.get("prompt_tokens", 0))
        learn_out(model, u.get("completion_tokens", 0))
        self.usage.add(label, model, u)
        record_usage(lane, u.get("total_tokens", u.get("prompt_tokens", 0) + u.get("completion_tokens", 0)))
        msg = data["choices"][0]["message"]
        msg["_model"] = model
        msg["_finish"] = data["choices"][0].get("finish_reason")     # "length" = cut off by the completion cap
        return msg


    def _other_body(self, body: dict, effort: str):
        """Adapt a request to a service other than Groq."""
        model, p = body["model"], self.provider
        for f in ("reasoning_format", "reasoning_effort"):
            body.pop(f, None)
        if re.match(r"(gpt-[5-9]|o\d|gemini)", model):
            body["reasoning_effort"] = "low" if effort == "low" else "medium"
        if body["max_completion_tokens"] <= 8000:
            body["max_completion_tokens"] += THINK_ROOM
        if not p.json_object:
            body.pop("response_format", None)
        if not p.temperature:
            body.pop("temperature", None)
        for f in _DROP.get(model, ()):
            if f == "max_completion_tokens":
                body["max_tokens"] = body.pop(f)
            else:
                body.pop(f, None)

    @staticmethod
    def _refused_field(model: str, body: dict, text: str) -> bool:
        """If the refusal names an optional field we sent, remember to leave it out for this model and say so."""
        for f in ("temperature", "reasoning_effort", "response_format", "max_completion_tokens"):
            if f in body and f in text:
                _DROP.setdefault(model, set()).add(f)
                return True
        return False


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
