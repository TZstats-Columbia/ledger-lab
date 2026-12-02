"""Which service an API key belongs to, and how to talk to it.

Groq is the default and the one Ledger Lab is tuned for. Other services are reached through their OpenAI-compatible
chat endpoint, and recognised by how the key starts. A key is only ever sent to its own service: the address comes
from the table below (or LLM_BASE_URL in the environment), never from the page.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Provider:
    id: str
    label: str
    base: str
    prefix: str                      # how its keys start
    env: str                         # the environment variable (or Codespace secret) that holds a key
    default: str = ""                # pattern of the default model: a small current one; the highest version wins
    json_object: bool = True
    temperature: bool = True


GROQ = Provider("groq", "Groq", os.environ.get("GROQ_BASE_URL", "https://api.groq.com/openai/v1"), "gsk_", "GROQ_API_KEY")
OTHERS = [   # longest prefix first: OpenAI's "sk-" also starts Anthropic's and OpenRouter's keys
    # Claude 4.7 and later refuse a temperature, and the endpoint refuses json_object (platform.claude.com, 2026-12-03)
    Provider("anthropic", "Anthropic", os.environ.get("ANTHROPIC_OPENAI_BASE_URL", "https://api.anthropic.com/v1"), "sk-ant-",
             "ANTHROPIC_API_KEY", r"claude-haiku-[\d-]+", json_object=False, temperature=False),
    Provider("openrouter", "OpenRouter", "https://openrouter.ai/api/v1", "sk-or-", "OPENROUTER_API_KEY", r"openai/gpt-oss-120b"),
    Provider("openai", "OpenAI", os.environ.get("OPENAI_BASE_URL") or "https://api.openai.com/v1", "sk-", "OPENAI_API_KEY",
             r"gpt-[\d.]+-mini"),
    Provider("gemini", "Gemini", "https://generativelanguage.googleapis.com/v1beta/openai", "AIza", "GEMINI_API_KEY",
             r"gemini-[\d.]+-flash"),
]


def custom() -> Provider | None:
    """Any other OpenAI-compatible service: LLM_BASE_URL and LLM_API_KEY (and LLM_MODEL) in the environment."""
    base = os.environ.get("LLM_BASE_URL", "").strip().rstrip("/")
    return Provider("custom", "your LLM service", base, "", "LLM_API_KEY") if base else None


def provider_of(key: str) -> Provider:
    c = custom()
    if c and key and key == os.environ.get("LLM_API_KEY", "").strip():
        return c
    return next((p for p in OTHERS if key.startswith(p.prefix)), GROQ)


def env_keys() -> str:
    """The keys of one service from the environment: LLM_PROVIDER if set, else Groq, else the first one found."""
    groq = ",".join(os.environ[n] for n in ["GROQ_API_KEY"] + [f"GROQ_API_KEY_{i}" for i in range(2, 10)] + ["GROQ_API_KEYS"]
                    if os.environ.get(n, "").strip())
    found = {"groq": groq}
    c = custom()
    for p in OTHERS + ([c] if c else []):
        found[p.id] = os.environ.get(p.env, "").strip()
    want = os.environ.get("LLM_PROVIDER", "").strip().lower()
    return found.get(want) or next((k for k in found.values() if k), "")


_NOT_CHAT = re.compile(r"audio|realtime|image|tts|transcri|search|instruct|codex|-pro|embed|moderation|live|deep-research|"
                       r"whisper|dall|sora|veo|imagen|computer-use|robotics|aqa|lyria", re.I)


def chat_models(p: Provider, ids: list[str]) -> list[str]:
    """The ids that can plausibly do this job (no speech, image or embedding models), sorted."""
    ids = [i.removeprefix("models/") for i in ids]
    if p.id == "openai" and "api.openai.com" in p.base:
        ids = [i for i in ids if re.match(r"gpt-|o\d|chatgpt", i)]
    if p.id == "gemini":
        ids = [i for i in ids if i.startswith("gemini")]
    return sorted({i for i in ids if p.id in ("openrouter", "custom") or not _NOT_CHAT.search(i)})


def default_model(p: Provider, ids: list[str]) -> str:
    want = os.environ.get("LLM_MODEL", "").strip()
    if want and (want in ids or p.id == "custom"):
        return want
    hits = [i for i in ids if p.default and re.fullmatch(p.default, i)]
    version = lambda i: [int(n) for n in re.findall(r"\d+", i)]                    # noqa: E731
    return max(hits, key=version) if hits else (ids[0] if ids else "")


def scrub(env: dict) -> dict:
    """An environment for running the authors' code: without any key, token or password."""
    return {k: v for k, v in env.items() if not re.search(r"API_?KEY|TOKEN|SECRET|PASSWORD", k, re.I)}
