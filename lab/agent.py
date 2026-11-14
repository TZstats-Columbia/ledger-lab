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
import re
from pathlib import Path

import yaml

from groq_client import Groq, RequestTooLarge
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


SAVE_EVERY = 2                 # lean: pages of a long file an agent may read before it must save what it learned
SAVING_TOOLS = {"note", "ledger_upsert", "write_file", "edit_file"}
LEDGER_KEYS = ("assumptions", "claims", "challenges", "author_questions")


class ReadGuard:
    """Lean mode keeps no conversation, so a model that saves nothing forgets what it read and starts over
    (seen live: 44 reads of one paper that never got past char 9,000, no notes, no claims). The guard, kept by the
    harness rather than trusted to the model:
      * tracks which character ranges of each file were read and shows the agent its position every turn;
      * after SAVE_EVERY pages of a long file with nothing saved, refuses the next read until the agent records
        what those pages held (a note, a ledger_upsert, a file write or any submit_* tool);
      * answers a re-read of a range already covered with where the unread part starts (asking twice in a row
        gets the text, so it never deadlocks); `search` stays free for checking one detail."""
    TAIL = re.compile(r"\[chars (\d+)-(\d+) of (\d+)")

    def __init__(self, state: dict | None = None, max_read: int = 3000):
        st = state or {}
        self.ranges: dict[str, list[list[int]]] = st.get("ranges", {})
        self.total: dict[str, int] = st.get("total", {})
        self.unsaved: int = st.get("unsaved", 0)
        self.last_refused: str | None = None
        self.max_read = max_read
        self.root: Path | None = None

    @staticmethod
    def _items(fp: Path) -> int:
        try:
            d = yaml.safe_load(fp.read_text(encoding="utf-8")) or {}
            return sum(len(d.get(k) or []) for k in LEDGER_KEYS)
        except Exception:  # noqa: BLE001
            return 0

    def state(self) -> dict:
        return {"ranges": self.ranges, "total": self.total, "unsaved": self.unsaved}

    @staticmethod
    def _norm(p) -> str:
        p = str(p or "").replace("\\", "/").strip()
        while p.startswith("./"):
            p = p[2:]
        return p.strip("/")

    def _merged(self, path):
        out = []
        for a, b in sorted(self.ranges.get(path, [])):
            if out and a <= out[-1][1]:
                out[-1][1] = max(out[-1][1], b)
            else:
                out.append([a, b])
        self.ranges[path] = out
        return out

    def next_unread(self, path) -> int | None:
        pos = 0
        for a, b in self._merged(path):
            if a > pos:
                break
            pos = max(pos, b)
        return None if path in self.total and pos >= self.total[path] else pos

    def _long(self, path) -> bool:
        return self.total.get(path, 0) > 2 * self.max_read

    def before(self, name: str, args: dict) -> str | None:
        """None to let the call through, or the text to return instead of running it."""
        if name == "write_file" and self._norm(args.get("path")).endswith("knowledge/ledger.yaml") and self.root:
            n = self._items(self.root / "output/knowledge/ledger.yaml")
            if n:
                try:
                    new = yaml.safe_load(str(args.get("content") or "")) or {}
                    m = sum(len(new.get(k) or []) for k in LEDGER_KEYS) if isinstance(new, dict) else 0
                except yaml.YAMLError:
                    m = 0
                if m < n:
                    return (f"REFUSED: ledger.yaml holds {n} items and this write has {m}; it would erase work. "
                            "Change the ledger with ledger_upsert (a YAML list of items) or edit_file (one field).")
            return None
        if name != "read_file":
            return None
        path = self._norm(args.get("path"))
        try:
            a = max(0, int(args.get("offset") or 0))
            b = a + min(int(args.get("limit") or self.max_read), self.max_read)
        except (TypeError, ValueError):
            return None
        sig = f"{path}:{a}"
        if sig == self.last_refused:                      # asked again right away: let it through
            self.last_refused = None
            return None
        if self.unsaved >= SAVE_EVERY and self._long(path):
            self.last_refused = None
            return (f"SAVE FIRST. You have read {self.unsaved} pages since you last saved anything, and next turn you "
                    "will not see them. Record what they contain now: ledger_upsert the claims and assumptions they "
                    "state (or note the facts, numbers and ids you need). Then continue with read_file "
                    f"path={path} offset={self.next_unread(path) or a}.")
        if path in self.total:
            b = min(b, self.total[path])
            if any(x <= a and b <= y for x, y in self._merged(path)):
                self.last_refused = sig
                nxt = self.next_unread(path)
                where = f"The first unread part starts at offset={nxt}." if nxt is not None else \
                    "You have read the whole file."
                return (f"ALREADY READ: chars {a}-{b} of {path} were read before; what you saved is in your notes and "
                        f"files. {where} To check one detail, use search with a short pattern. (Repeat this exact "
                        "call if you really need the text again.)")
        return None

    def after(self, name: str, args: dict, result: str):
        if name == "read_file":
            m = self.TAIL.search(result or "")
            if m:
                path = self._norm(args.get("path"))
                a, b, n = map(int, m.groups())
                self.ranges.setdefault(path, []).append([a, b])
                self.total[path] = n
                if self._long(path):
                    self.unsaved += 1
        elif (name in SAVING_TOOLS or name.startswith("submit_")) and not str(result).startswith(("ERROR", "REFUSED")):
            if not (name == "write_file" and self._norm(args.get("path")).endswith("knowledge/ledger.yaml")):
                self.unsaved = 0                               # rewriting the ledger header is not saving

    def progress(self, root: Path | None) -> str:
        lines = []
        for path in sorted(self.ranges):
            if not self._long(path):
                continue
            done = sum(b - a for a, b in self._merged(path))
            nxt = self.next_unread(path)
            lines.append(f"- {path}: read {done:,} of {self.total[path]:,} chars"
                         + (f"; next unread offset={nxt}" if nxt is not None else "; fully read"))
        if self.unsaved:
            lines.append(f"- pages read since you last saved: {self.unsaved} (save after {SAVE_EVERY})")
        led = (root / "output/knowledge/ledger.yaml") if root else None
        if led and led.exists():
            try:
                d = yaml.safe_load(led.read_text(encoding="utf-8")) or {}
                counts = {k: len(d.get(k) or []) for k in ("assumptions", "claims", "challenges", "author_questions")}
                lines.append("- ledger.yaml holds: " + ", ".join(f"{v} {k}" for k, v in counts.items()))
            except Exception:  # noqa: BLE001
                lines.append("- ledger.yaml does not parse; run validate_ledger")
        return "\n".join(lines)


class LeanMemory:
    def __init__(self, path: Path | None, resume: bool):
        self.path = path
        self.notes: list[str] = []
        self.exchanges: list[list[dict]] = []      # each: [assistant, tool, tool, ...]
        self.turn = 0
        self.guard_state = None
        if resume and path and path.exists():
            d = json.loads(path.read_text(encoding="utf-8"))
            self.notes, self.exchanges, self.turn = d["notes"], d["exchanges"], d["turn"]
            self.guard_state = d.get("reads")
        self.guard: ReadGuard | None = None

    def save(self, finished=None):
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps({"notes": self.notes, "exchanges": self.exchanges[-4:], "turn": self.turn,
                                             "finished": finished,
                                             "reads": self.guard.state() if self.guard else None},
                                            ensure_ascii=False), encoding="utf-8")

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

    def build(self, system: str, task: str, budget_chars: int, turns_left: int, progress: str = "") -> list[dict]:
        notes = "\n".join(self.notes) or "(none yet)"
        prog = f"\n\n# Progress (kept by the harness)\n{progress}" if progress else ""
        head = [{"role": "system", "content": system},
                {"role": "user", "content": f"{task}\n\n# Your notes so far (only these and your files carry over "
                                            f"between turns)\n{notes}{prog}\n\n[{turns_left} turns left]"}]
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


def _call(box, c, label, log, cap=None, guard: ReadGuard | None = None):
    name = c["function"]["name"]
    try:
        args = json.loads(c["function"].get("arguments") or "{}")
    except json.JSONDecodeError:
        return "ERROR: arguments were not valid JSON; resend the call"
    if not isinstance(args, dict):
        return "ERROR: arguments must be a JSON object"
    brief = {k: (v[:80] + "…" if isinstance(v, str) and len(v) > 80 else v) for k, v in args.items()}
    log("tool", f"{label}: {name} {json.dumps(brief, ensure_ascii=False)[:300]}")
    refusal = guard.before(name, args) if guard else None
    if refusal:
        log("info", f"{label}: {refusal.split('.')[0].lower()} (read guard)")
        return refusal
    result = box.call(name, args)
    if guard:
        guard.after(name, args, result)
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
    mem.guard = ReadGuard(mem.guard_state, box.max_read)
    mem.guard.root = getattr(box, "root", None)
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
        msgs = mem.build(sys_msg, task, budget, left, mem.guard.progress(getattr(box, "root", None)))
        try:
            msg = client.chat(msgs, label=label, tools=box.schemas(), effort=effort, max_tokens=LEAN_COMPLETION)
        except RequestTooLarge:
            # the token estimate ran low for this text (code and tables tokenise densely): send less and retry
            floor = len(system) + len(task) + 3000
            if budget <= floor:
                raise
            budget = max(floor, int(budget * 0.75))
            mem.turn -= 1
            log("wait", f"{label}: request was over the minute limit; trimming the context to {budget} chars")
            continue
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
        ex = [a] + [{"role": "tool", "tool_call_id": c["id"],
                     "content": _call(box, c, label, log, LEAN_TOOL_CHARS, mem.guard)} for c in calls]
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
