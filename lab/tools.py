"""Tools the agents call, confined to one project folder.

Paths are relative to the project root (source/, output/knowledge/, eval/ ...). The ledger skill folder
(framework/skills/build-claim-ledger/, seen by the agents as .claude/skills/build-claim-ledger/) is mapped
in read-only, so the agents read the same rules, schema and
templates Claude Code would.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
FRAMEWORK = ROOT / "framework"            # pinned copy of the executable-paper framework (scripts/sync_framework.py)
SKILL_PREFIX = ".claude/skills/build-claim-ledger"   # the path the agents' instructions use
SKILL_DIR = FRAMEWORK / "skills" / "build-claim-ledger"
TEXT_EXT = {".py", ".md", ".txt", ".yaml", ".yml", ".json", ".jsonl", ".r", ".R", ".jl", ".m", ".cfg", ".toml", ".ini",
            ".sh", ".ipynb", ".csv", ".tex", ".rst", ".c", ".cpp", ".h", ".js", ".ts", ".stan", ""}
SKIP_DIRS = {".git", "__pycache__", ".ipynb_checkpoints", "node_modules", ".venv", "_cache"}
LEDGER_SECTIONS = ("assumptions", "claims", "challenges", "author_questions")


def _fn(name, desc, props, required=()):
    return {"type": "function", "function": {"name": name, "description": desc, "parameters": {
        "type": "object", "properties": props, "required": list(required)}}}


S = {"type": "string"}
I = {"type": "integer"}

SCHEMAS = {
    "list_files": _fn("list_files", "List files under a folder (recursive, up to 400 entries).",
                      {"path": S, "pattern": {"type": "string", "description": "optional glob, e.g. *.py"}}),
    "read_file": _fn("read_file", "Read a text file. Long files come back in pages: pass offset (a character "
                     "position) to read further.", {"path": S, "offset": I, "limit": I}, ["path"]),
    "search": _fn("search", "Regex search across text files under a folder. Returns path:line: text.",
                  {"pattern": S, "path": S}, ["pattern"]),
    "write_file": _fn("write_file", "Create or overwrite a file (allowed only in your output folders).",
                      {"path": S, "content": S}, ["path", "content"]),
    "edit_file": _fn("edit_file", "Replace one exact, unique piece of text in a file.",
                     {"path": S, "old": S, "new": S}, ["path", "old", "new"]),
    "run_python": _fn("run_python", "Run a Python script from the project root, with source/code on the import path. "
                      "Give `path` of a script you wrote, or `code` to run a snippet. stdout can be saved to a file "
                      "with `save_stdout_to` (e.g. output/knowledge/checks/x_results.jsonl). Timeout 300 s.",
                      {"path": S, "code": S, "save_stdout_to": S}),
    "ledger_upsert": _fn("ledger_upsert", "Add or replace ledger items by id in output/knowledge/ledger.yaml. "
                         "`items_yaml` is a YAML list of items for one section. Items with an existing id replace it. "
                         "Returns the validator's output.",
                         {"section": {"type": "string", "enum": list(LEDGER_SECTIONS)}, "items_yaml": S},
                         ["section", "items_yaml"]),
    "validate_ledger": _fn("validate_ledger", "Run the schema and reference validator on a ledger "
                           "(default output/knowledge/ledger.yaml).", {"path": S}),
    "finish": _fn("finish", "Call once, when your task is done, with a short summary of what you did.",
                  {"summary": S}, ["summary"]),
}


class ToolError(Exception):
    pass


class Toolbox:
    """`read` and `write` are lists of path prefixes (relative to root) the agent may read or write."""

    def __init__(self, root: Path, allowed: list[str], read: list[str], write: list[str], deny: list[str] = (),
                 extra: dict | None = None, log=None):
        self.root = root.resolve()
        self.allowed = allowed
        self.read_prefixes, self.write_prefixes, self.deny = read, write, list(deny)
        self.extra = extra or {}          # name -> (schema, callable(args) -> str)
        self.finished = None
        self.log = log or (lambda *a, **k: None)
        self.n_scratch = 0
        self.max_read = 40000             # lean mode lowers this to fit the free plan's minute limit

    # ---- schema ----
    def schemas(self) -> list[dict]:
        out = [SCHEMAS[n] for n in self.allowed if n in SCHEMAS]
        out += [s for s, _ in self.extra.values()]
        return out

    # ---- paths ----
    def _norm(self, p: str) -> str:
        p = (p or ".").replace("\\", "/").strip()
        while p.startswith("./"):
            p = p[2:]
        return p.strip("/") or "."

    def _resolve(self, p: str, mode: str) -> Path:
        rel = self._norm(p)
        if rel == SKILL_PREFIX or rel.startswith(SKILL_PREFIX + "/"):
            if mode != "read":
                raise ToolError("the skill folder is read-only")
            full = (SKILL_DIR / rel[len(SKILL_PREFIX):].lstrip("/")).resolve()
            if not str(full).startswith(str(SKILL_DIR.resolve())):
                raise ToolError("path outside the skill folder")
            return full
        full = (self.root / rel).resolve()
        if full != self.root and not str(full).startswith(str(self.root) + os.sep):
            raise ToolError(f"{p}: outside the project")
        for d in self.deny:
            if rel == d or rel.startswith(d.rstrip("/") + "/"):
                raise ToolError(f"{p}: you may not access {d}")
        prefixes = self.read_prefixes if mode == "read" else self.write_prefixes
        if not any(pre == "." or rel == pre or rel.startswith(pre.rstrip("/") + "/") for pre in prefixes):
            raise ToolError(f"{p}: not allowed for {mode}. Allowed: {', '.join(prefixes)}")
        return full

    # ---- dispatch ----
    def call(self, name: str, args: dict) -> str:
        try:
            if name in self.extra:
                return self.extra[name][1](args)
            if name not in self.allowed:
                raise ToolError(f"unknown tool {name}")
            return getattr(self, "t_" + name)(**args)
        except ToolError as e:
            return f"ERROR: {e}"
        except TypeError as e:
            return f"ERROR: bad arguments for {name}: {e}"
        except Exception as e:  # noqa: BLE001  (a tool failure must not kill the run)
            return f"ERROR: {type(e).__name__}: {e}"

    # ---- tools ----
    def t_list_files(self, path=".", pattern=None):
        base = self._resolve(path, "read")
        if base.is_file():
            return self._norm(path)
        out = []
        for dp, dns, fns in os.walk(base):
            dns[:] = sorted(d for d in dns if d not in SKIP_DIRS)
            for f in sorted(fns):
                fp = Path(dp) / f
                if pattern and not fp.match(pattern):
                    continue
                rel = fp.relative_to(SKILL_DIR if str(base).startswith(str(SKILL_DIR.resolve())) else self.root)
                if str(base).startswith(str(SKILL_DIR.resolve())):
                    rel = Path(SKILL_PREFIX) / rel
                try:
                    self._resolve(str(rel), "read")
                except ToolError:
                    continue
                out.append(f"{rel.as_posix()}  ({fp.stat().st_size} B)")
                if len(out) >= 400:
                    return "\n".join(out) + "\n[... more files; narrow the path or pattern]"
        return "\n".join(out) or "(empty)"

    def t_read_file(self, path, offset=0, limit=20000):
        fp = self._resolve(path, "read")
        if not fp.is_file():
            raise ToolError(f"{path}: no such file")
        if fp.suffix.lower() in {".pdf", ".png", ".jpg", ".zip", ".pkl", ".npy", ".npz", ".h5", ".nc"}:
            raise ToolError(f"{path}: binary file. The paper's text is in source/paper.txt")
        text = fp.read_text(encoding="utf-8", errors="replace")
        if fp.suffix == ".ipynb":
            try:
                nb = json.loads(text)
                text = "\n\n".join(f"# [{c['cell_type']} cell]\n" + "".join(c.get("source", [])) for c in nb["cells"])
            except Exception:  # noqa: BLE001
                pass
        limit = max(500, min(int(limit or 20000), self.max_read))
        offset = max(0, int(offset or 0))
        chunk = text[offset:offset + limit]
        tail = f"\n[chars {offset}-{offset + len(chunk)} of {len(text)}" + (
            f"; call read_file with offset={offset + len(chunk)} for more]" if offset + len(chunk) < len(text) else "]")
        return chunk + tail

    def t_search(self, pattern, path="."):
        try:
            rx = re.compile(pattern)
        except re.error as e:
            raise ToolError(f"bad regex: {e}")
        base = self._resolve(path, "read")
        hits = []
        files = [base] if base.is_file() else [Path(dp) / f for dp, dns, fns in os.walk(base)
                                              for f in fns if not any(s in dp for s in SKIP_DIRS)]
        for fp in files:
            if fp.suffix not in TEXT_EXT:
                continue
            rel = fp.relative_to(self.root).as_posix() if str(fp).startswith(str(self.root)) else fp.name
            try:
                self._resolve(rel, "read")
            except ToolError:
                continue
            try:
                for i, line in enumerate(fp.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
                    if rx.search(line):
                        hits.append(f"{rel}:{i}: {line.strip()[:200]}")
                        if len(hits) >= 120:
                            return "\n".join(hits) + "\n[... more hits; narrow the pattern]"
            except OSError:
                continue
        return "\n".join(hits) or "(no matches)"

    def t_write_file(self, path, content):
        fp = self._resolve(path, "write")
        fp.parent.mkdir(parents=True, exist_ok=True)
        fp.write_text(content, encoding="utf-8")
        self.log("file", f"wrote {self._norm(path)} ({len(content)} chars)")
        return f"wrote {self._norm(path)} ({len(content)} chars)"

    def t_edit_file(self, path, old, new):
        fp = self._resolve(path, "write")
        text = fp.read_text(encoding="utf-8")
        n = text.count(old)
        if n != 1:
            raise ToolError(f"`old` occurs {n} times in {path}; it must occur exactly once")
        fp.write_text(text.replace(old, new), encoding="utf-8")
        self.log("file", f"edited {self._norm(path)}")
        return f"edited {self._norm(path)}"

    def t_run_python(self, path=None, code=None, save_stdout_to=None):
        if code:
            self.n_scratch += 1
            rel = f"{self.write_prefixes[0].rstrip('/')}/_scratch/run_{self.n_scratch}.py"
            sp = self._resolve(rel, "write")
            sp.parent.mkdir(parents=True, exist_ok=True)
            sp.write_text(code, encoding="utf-8")
        elif path:
            sp = self._resolve(path, "read")
            rel = self._norm(path)
        else:
            raise ToolError("give `path` or `code`")
        env = dict(os.environ)
        for name in [n for n in env if n.startswith("GROQ_API_KEY")]:
            env.pop(name)                                   # the authors' code never needs a key
        env["PYTHONPATH"] = os.pathsep.join([str(self.root / "source" / "code"), env.get("PYTHONPATH", "")])
        env["PYTHONIOENCODING"] = "utf-8"
        env["MPLBACKEND"] = "Agg"
        self.log("run", f"python {rel}")
        try:
            p = subprocess.run([sys.executable, str(sp)], cwd=self.root, env=env, capture_output=True, text=True,
                               timeout=300, encoding="utf-8", errors="replace")
        except subprocess.TimeoutExpired:
            return "ERROR: timed out after 300 s. Use smaller settings (fewer repetitions) for checks."
        if save_stdout_to:
            op = self._resolve(save_stdout_to, "write")
            op.parent.mkdir(parents=True, exist_ok=True)
            op.write_text(p.stdout, encoding="utf-8")
        out = p.stdout[-6000:] if len(p.stdout) > 6000 else p.stdout
        err = p.stderr[-3000:] if len(p.stderr) > 3000 else p.stderr
        return f"exit code {p.returncode}\n--- stdout ---\n{out}\n--- stderr ---\n{err}" + (
            f"\n[stdout saved to {save_stdout_to}]" if save_stdout_to else "")

    def t_validate_ledger(self, path="output/knowledge/ledger.yaml"):
        fp = self._resolve(path, "read")
        return validate(fp)

    def t_ledger_upsert(self, section, items_yaml):
        fp = self._resolve("output/knowledge/ledger.yaml", "write")
        try:
            items = yaml.safe_load(items_yaml)
        except yaml.YAMLError as e:
            raise ToolError(f"items_yaml is not valid YAML: {e}")
        if isinstance(items, dict):
            items = items.get(section, [items])
        if not isinstance(items, list) or not all(isinstance(x, dict) and x.get("id") for x in items):
            raise ToolError("items_yaml must be a YAML list of mappings, each with an id")
        items = [_drop_empty(_unbool(x)) for x in items]
        L = yaml.safe_load(fp.read_text(encoding="utf-8")) if fp.exists() else {}
        L = L or {}
        L.setdefault("schema", "claim-ledger/v1")
        for k in LEDGER_SECTIONS:
            L.setdefault(k, [])
        cur = {x["id"]: i for i, x in enumerate(L[section])}
        added = replaced = 0
        for it in items:
            if it["id"] in cur:
                L[section][cur[it["id"]]] = it
                replaced += 1
            else:
                L[section].append(it)
                added += 1
        fp.parent.mkdir(parents=True, exist_ok=True)
        fp.write_text(yaml.safe_dump(L, sort_keys=False, allow_unicode=True, width=120), encoding="utf-8")
        self.log("debug", f"ledger {section}: +{added} new, {replaced} replaced")
        return f"{section}: {added} added, {replaced} replaced.\n" + validate(fp)

    def t_finish(self, summary):
        self.finished = summary or "done"
        return "ok"


def _drop_empty(x):
    """Small models fill optional fields with null or "" (qualifier: null, author_question: ""), which the schema
    rejects although leaving the field out is fine. Drop such fields so a good item is not thrown away for it."""
    if isinstance(x, dict):
        return {k: _drop_empty(v) for k, v in x.items() if v is not None and not (isinstance(v, str) and not v.strip())}
    if isinstance(x, list):
        return [_drop_empty(v) for v in x if v is not None]
    return x


def _unbool(x):
    """YAML 1.1 reads an unquoted yes / no / on / off as true / false, but the ledger schema wants the words
    (transfer.portable: yes|no|conjectured). Models write them unquoted all the time; turn them back."""
    if isinstance(x, dict):
        return {k: ("yes" if v is True else "no" if v is False else _unbool(v)) if k in ("portable",) else _unbool(v)
                for k, v in x.items()}
    if isinstance(x, list):
        return [_unbool(v) for v in x]
    return x


def validate(fp: Path) -> str:
    if not fp.exists():
        return "no ledger yet"
    p = subprocess.run([sys.executable, str(SKILL_DIR / "scripts" / "validate.py"), str(fp)], capture_output=True,
                       text=True, encoding="utf-8", errors="replace", timeout=120)
    out = (p.stdout + p.stderr).strip()
    lines = out.splitlines()
    if len(lines) > 60:
        out = "\n".join(lines[:50] + [f"[... {len(lines) - 55} more lines]"] + lines[-5:])
    return ("VALID\n" if p.returncode == 0 else "NOT VALID (fix SCHEMA / DANGLING lines)\n") + out
