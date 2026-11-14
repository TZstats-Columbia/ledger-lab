"""The agentic loop: a Groq model calls tools until it calls `finish` (or runs out of turns).

Two harness modes:
  full  (paid plan): the whole conversation is re-sent each turn; old tool output is trimmed past ~85k tokens.
  lean  (free plan, 8K tokens/minute): every request must fit under the minute limit, so nothing accumulates.
        Each turn sends the system card, the task, the agent's own notes (a `note` tool) and only the most recent
        tool exchanges that fit. Memory lives in the notes and in the files the agent writes. State is saved after
        every turn, so a run stopped by the daily limit resumes where it left off.
"""
from __future__ import annotations

import json
from pathlib import Path

from groq_client import Groq
from tools import Toolbox, _fn

CONTEXT_CHARS = 300_000        # full mode: about 85k tokens; gpt-oss-120b has a 131k window
KEEP_RECENT = 8
LEAN_COMPLETION = 2500         # completion cap per lean request (reasoning + tool call)
LEAN_TOOL_CHARS = 3500         # longest tool result kept in a lean turn
LEAN_NOTES_CHARS = 2500


def _size(messages):
    return sum(len(m.get("content") or "") + len(json.dumps(m.get("tool_calls") or "")) for m in messages)


def compact(messages: list[dict]) -> int:
    """Full mode: drop the bodies of old tool results once the conversation gets long."""
    if _size(messages) < CONTEXT_CHARS:
        return 0
    tool_idx = [i for i, m in enumerate(messages) if m["role"] == "tool"]
    dropped = 0
    for i in tool_idx[:-KEEP_RECENT]:
        c = messages[i].get("content") or ""
        if len(c) > 300 and not c.startswith("[old"):
            messages[i]["content"] = "[old tool output removed to save context; call the tool again if you need it]\n" \
                                     + c[:200]
            dropped += 1
            if _size(messages) < CONTEXT_CHARS * 0.7:
                break
    return dropped


def _shrink_args(call: dict) -> dict:
    a = call["function"].get("arguments") or "{}"
    if len(a) <= 400:
        return call
    return {**call, "function": {**call["function"], "arguments": json.dumps({"_omitted": f"{len(a)} chars, done"})}}


class LeanMemory:
    def __init__(self, path: Path | None, resume: bool):
        self.path = path
        self.notes: list[str] = []
        self.exchanges: list[list[dict]] = []      # each: [assistant, tool, tool, ...]
        self.turn = 0
        if resume and path and path.exists():
            d = json.loads(path.read_text(encoding="utf-8"))
            self.notes, self.exchanges, self.turn = d["notes"], d["exchanges"], d["turn"]

    def save(self, finished=None):
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps({"notes": self.notes, "exchanges": self.exchanges[-4:], "turn": self.turn,
                                             "finished": finished}, ensure_ascii=False), encoding="utf-8")

    def note(self, args):
        text = str(args.get("text", "")).strip()
        if args.get("replace"):
            self.notes = [text] if text else []
        elif text:
            self.notes.append(text)
        joined = "\n".join(self.notes)
        while len(joined) > LEAN_NOTES_CHARS and len(self.notes) > 1:
            self.notes.pop(0)
            joined = "\n".join(self.notes)
        if len(joined) > LEAN_NOTES_CHARS:
            self.notes = [joined[-LEAN_NOTES_CHARS:]]
        return f"noted ({len(joined)}/{LEAN_NOTES_CHARS} chars). Oldest notes drop off when full; " \
               "rewrite them with replace=true to keep what matters."

    def build(self, system: str, task: str, budget_chars: int, turns_left: int) -> list[dict]:
        notes = "\n".join(self.notes) or "(none yet)"
        head = [{"role": "system", "content": system},
                {"role": "user", "content": f"{task}\n\n# Your notes so far (only these and your files carry over "
                                            f"between turns)\n{notes}\n\n[{turns_left} turns left]"}]
        room = budget_chars - _size(head)
        picked = []
        for i, ex in enumerate(reversed(self.exchanges)):
            ex2 = [ex[0] if i == 0 else {**ex[0], "tool_calls": [_shrink_args(c) for c in ex[0].get("tool_calls") or []]}]
            ex2 += ex[1:]
            if _size(ex2) > room:
                if i == 0:                                  # always keep the latest exchange, cut to fit
                    per = max(400, room // max(1, len(ex2) - 1) - 200)
                    ex2 = [ex2[0]] + [{**m, "content": m["content"][:per] + "\n[cut to fit the free plan's limit]"}
                                      for m in ex2[1:]]
                    picked = ex2
                break
            picked = ex2 + picked
            room -= _size(ex2)
        return head + picked


def run_agent(client: Groq, label: str, system: str, task: str, box: Toolbox, max_turns: int = 80,
              transcript: Path | None = None, log=None, effort: str = "medium", lean: bool = False,
              resume: bool = False) -> str:
    log = log or (lambda *a, **k: None)
    if lean:
        return _run_lean(client, label, system, task, box, max_turns, transcript, log, effort, resume)
    messages = [{"role": "system", "content": system}, {"role": "user", "content": task}]
    nudges = 0
    for turn in range(1, max_turns + 1):
        if compact(messages):
            log("info", f"{label}: trimmed old tool output to stay inside the context window")
        if turn == max_turns - 5:
            messages.append({"role": "user", "content": "You have 5 turns left. Save your work now, then call finish."})
        msg = client.chat(messages, label=label, tools=box.schemas(), effort=effort)
        messages.append({"role": "assistant", "content": msg.get("content") or "", "tool_calls": msg.get("tool_calls")})
        if msg.get("content"):
            log("think", f"{label}: {msg['content'][:600]}")
        calls = msg.get("tool_calls") or []
        if not calls:
            nudges += 1
            if nudges > 3:
                log("warn", f"{label}: the model stopped calling tools; ending this step")
                break
            messages.append({"role": "user", "content": "Continue with the tools. When the task is complete, "
                                                        "call finish with a short summary."})
            continue
        for c in calls:
            messages.append({"role": "tool", "tool_call_id": c["id"], "content": _call(box, c, label, log)})
        _save(transcript, messages)
        if box.finished:
            log("done", f"{label}: {box.finished[:500]}")
            return box.finished
    _save(transcript, messages)
    return box.finished or "stopped without calling finish"


def _call(box, c, label, log, cap=None):
    name = c["function"]["name"]
    try:
        args = json.loads(c["function"].get("arguments") or "{}")
    except json.JSONDecodeError:
        return "ERROR: arguments were not valid JSON; resend the call"
    brief = {k: (v[:80] + "…" if isinstance(v, str) and len(v) > 80 else v) for k, v in args.items()}
    log("tool", f"{label}: {name} {json.dumps(brief, ensure_ascii=False)[:300]}")
    result = box.call(name, args)
    if cap and len(result) > cap:
        result = result[:cap] + f"\n[... {len(result) - cap} more chars not shown; read in smaller pages]"
    return result


NOTE_SCHEMA = _fn("note", "Save a short note to your memory. In this mode you only see your notes, the task and the "
                  "latest tool result each turn, so note every fact, id and decision you will need later "
                  "(e.g. 'paper p1-3 done; claims C-SET-1..4 written; next: Sec 3').",
                  {"text": {"type": "string"}, "replace": {"type": "boolean"}}, ["text"])


def _run_lean(client, label, system, task, box, max_turns, transcript, log, effort, resume):
    mem = LeanMemory(transcript.with_suffix(".state.json") if transcript else None, resume)
    if resume and mem.turn:
        log("info", f"{label}: resuming at turn {mem.turn} with {len(mem.notes)} notes")
    box.extra["note"] = (NOTE_SCHEMA, mem.note)
    box.max_read = 3000
    tpm = client.tpm or 8000
    budget = int((tpm * 0.8 - LEAN_COMPLETION) * 3.2) - len(json.dumps(box.schemas()))
    if budget < len(system) + len(task) + 3000:
        raise RuntimeError(f"{label}: the system prompt is too long for a {tpm}-token minute limit")
    nudges = 0
    log_lines = []
    while mem.turn < max_turns:
        mem.turn += 1
        left = max_turns - mem.turn
        sys_msg = system + ("\n\nYou have 5 turns left: save your work and call finish." if left == 5 else "")
        msgs = mem.build(sys_msg, task, budget, left)
        msg = client.chat(msgs, label=label, tools=box.schemas(), effort=effort, max_tokens=LEAN_COMPLETION)
        a = {"role": "assistant", "content": (msg.get("content") or "")[:1500], "tool_calls": msg.get("tool_calls")}
        if msg.get("content"):
            log("think", f"{label} [{msg.get('_model', '')}]: {msg['content'][:400]}")
        calls = msg.get("tool_calls") or []
        if not calls:
            nudges += 1
            if nudges > 3:
                log("warn", f"{label}: the model stopped calling tools; ending this step")
                break
            mem.notes.append("(reminder to self: act through the tools; call finish when the task is complete)")
            mem.save()
            continue
        nudges = 0
        ex = [a] + [{"role": "tool", "tool_call_id": c["id"], "content": _call(box, c, label, log, LEAN_TOOL_CHARS)}
                    for c in calls]
        mem.exchanges.append(ex)
        mem.exchanges = mem.exchanges[-4:]
        log_lines.append(json.dumps(ex, ensure_ascii=False))
        mem.save(box.finished)
        if transcript:
            with open(transcript, "a", encoding="utf-8") as f:
                f.write(log_lines[-1] + "\n")
        if box.finished:
            log("done", f"{label}: {box.finished[:500]}")
            return box.finished
    return box.finished or "stopped without calling finish"


def _save(path: Path | None, messages):
    if path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join(json.dumps(m, ensure_ascii=False) for m in messages), encoding="utf-8")
