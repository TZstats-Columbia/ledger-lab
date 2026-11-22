"""Tools the agents call, confined to one project folder.

Paths are relative to the project root (source/, output/knowledge/, eval/ ...). The ledger skill folder
(framework/skills/build-claim-ledger/, seen by the agents as .claude/skills/build-claim-ledger/) is mapped
in read-only, so the agents read the same rules, schema and
templates Claude Code would.
"""
from __future__ import annotations

import hashlib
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
        code = self.root / "source" / "code"
        dp = self.root / ".deps_path"                          # dependencies installed for this code (pipeline)
        extra = [str(code / "src")] if (code / "src").is_dir() else []
        if dp.exists() and (Path(dp.read_text(encoding="utf-8").strip()) / ".done").exists():
            extra.append(dp.read_text(encoding="utf-8").strip())
        env["PYTHONPATH"] = os.pathsep.join([str(code)] + extra + [env.get("PYTHONPATH", "")])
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
        L = yaml.safe_load(fp.read_text(encoding="utf-8")) if fp.exists() else {}
        L = L or {}
        L.setdefault("schema", "claim-ledger/v1")
        for k in LEDGER_SECTIONS:
            L.setdefault(k, [])
        known = {x.get("id") for k in LEDGER_SECTIONS for x in L[k] if isinstance(x, dict)}
        known |= {x.get("id") for x in items if isinstance(x, dict)}
        items = [normalize_item(section, _unbool(x), known, getattr(self, "default_loc", None)) for x in items]
        items = [x for x in items if x]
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


# ---------------------------------------------------------------------------- normalizing model output
# Small models get the shape of a ledger item right and the details wrong: a kind from the wrong list, a status in
# the wrong case, evidence as a bare string, `ref: ""`, `qualifier: null`, ids with spaces. Each of those used to
# cost a repair call (more tokens, more waiting) or lose the item. Everything here is read from the schema, so
# the allowed values stay in step with the framework.
_SCHEMA = None


def _schema() -> dict:
    global _SCHEMA
    if _SCHEMA is None:
        _SCHEMA = json.loads((SKILL_DIR / "schema" / "ledger.schema.json").read_text(encoding="utf-8"))
    return _SCHEMA


def _props(section: str) -> dict:
    return _schema()["properties"][section]["items"].get("properties", {})


def _enum(section: str, field: str) -> list:
    return list((_props(section).get(field) or {}).get("enum") or [])


def _required(section: str) -> list:
    return list(_schema()["properties"][section]["items"].get("required") or [])


ID_RE = re.compile(r"^[A-Z]{1,3}-[A-Za-z0-9._-]+$")
PREFIX = {"assumptions": "A", "claims": "C", "challenges": "X", "author_questions": "Q"}
SYN = {
    ("claims", "kind"): {"statistical": "theorem", "theoretical": "theorem", "mathematical": "theorem", "lemma": "theorem",
                         "proposition": "theorem", "corollary": "theorem", "analytical": "theorem", "proof": "theorem",
                         "experimental": "empirical", "simulation": "empirical", "result": "empirical", "numerical": "empirical",
                         "methodological": "design", "method": "design", "algorithmic": "design", "algorithm": "design",
                         "implementation": "computational", "code": "computational", "definition": "interpretive",
                         "interpretation": "interpretive", "conceptual": "interpretive", "limitation": "scope",
                         "practical": "recommendation", "advice": "recommendation", "guidance": "recommendation"},
    ("claims", "status"): {"proved": "PROVEN", "theorem": "PROVEN", "demonstrated": "SHOWN", "empirical": "SHOWN",
                           "observed": "SHOWN", "simulated": "SHOWN", "stated": "ASSERTED", "claimed": "ASSERTED",
                           "assumed": "ASSERTED", "assumed_explicit": "ASSERTED", "assumed_implicit": "ASSERTED",
                           "conjectured": "ASSERTED", "hypothesized": "ASSERTED", "code": "CODE_FACT",
                           "codefact": "CODE_FACT", "verified": "MEASURED", "disputed": "CONTESTED"},
    ("assumptions", "origin"): {"stated": "explicit", "labelled": "explicit", "labeled": "explicit", "unstated": "implicit",
                                "needed": "implicit", "hidden": "implicit"},
    ("assumptions", "kind"): {"experimental": "experimental-design", "experimental_design": "experimental-design",
                              "design": "experimental-design", "statistics": "statistical", "distributional": "statistical",
                              "probabilistic": "statistical", "theoretical": "statistical", "model": "structural",
                              "mathematical": "structural", "regularity": "statistical", "numerical": "computational"},
    ("assumptions", "testable"): {"from_data_only": "from_data", "data": "from_data", "empirical": "from_data",
                                  "from_target_data": "from_target_data_only", "target_data": "from_target_data_only",
                                  "domain": "domain_argument_only", "domain_argument": "domain_argument_only",
                                  "argument": "domain_argument_only", "structural": "structural_check",
                                  "structure": "structural_check", "untestable": "not_testable", "none": "not_testable",
                                  "no": "not_testable", "not": "not_testable"},
    ("assumptions", "status"): {"explicit": "ASSUMED_EXPLICIT", "implicit": "ASSUMED_IMPLICIT", "assumed": "ASSUMED_EXPLICIT",
                                "asserted": "ASSUMED_EXPLICIT"},
    ("challenges", "attack"): {"missing_evidence": "evidence_gap", "no_evidence": "evidence_gap", "unsupported": "evidence_gap",
                               "overreach": "scope_overreach", "scope": "scope_overreach", "divergence": "paper_code_divergence",
                               "inconsistency": "internal_inconsistency", "mismatch": "numerical_mismatch",
                               "dependency": "unstated_dependency", "vague": "underspecified", "unclear": "underspecified"},
    ("challenges", "resolution"): {"upheld": "upheld_claim", "downgraded": "claim_downgraded", "narrowed": "claim_narrowed",
                                   "author": "to_author", "unresolved": "open"},
    ("author_questions", "priority"): {"critical": "high", "important": "high", "minor": "low", "normal": "medium"},
}
EVIDENCE_HINTS = [(r"\.py|code|L\d", "code"), (r"check", "check"), (r"fig", "figure"), (r"tab", "table"),
                  (r"thm|theorem|proof|lemma|prop|cor|eq|appendix|sec|derivation", "proof"), (r"author", "author")]


def pick_enum(section: str, field: str, value, default=None):
    allowed = _enum(section, field)
    if not allowed:
        return value
    v = str(value or "").strip()
    norm = v.lower().replace(" ", "_").replace("-", "_")
    for a in allowed:
        if norm == a.lower().replace("-", "_"):
            return a
    syn = SYN.get((section, field), {})
    if norm in syn:
        return syn[norm]
    for key, target in syn.items():          # "assumed explicit (paper)" -> ASSERTED
        if key and key in norm:
            return target
    return default


def _fix_id(section: str, item: dict) -> str:
    raw = re.sub(r"\s+", "-", str(item.get("id") or "").strip())
    raw = re.sub(r"[^A-Za-z0-9._-]", "", raw)
    m = re.match(r"^([A-Za-z]{1,3})-(.+)$", raw)
    if m:
        raw = m.group(1).upper() + "-" + m.group(2)
    if not ID_RE.match(raw):
        body = re.sub(r"[^A-Za-z0-9._-]", "", raw.replace("-", "_", 1)) or \
            re.sub(r"[^A-Za-z0-9]", "", str(item.get("text") or item.get("question") or item.get("argument") or ""))[:24] \
            or hashlib.sha1(json.dumps(item, sort_keys=True, default=str).encode()).hexdigest()[:8]
        raw = f"{PREFIX.get(section, 'C')}-{body}"
    return raw


def _sources(v, default_loc) -> list:
    out = []
    for x in (v if isinstance(v, list) else ([v] if v else [])):
        if isinstance(x, str) and x.strip():
            out.append({"loc": x.strip()[:160]})
        elif isinstance(x, dict):
            loc = str(x.get("loc") or x.get("location") or x.get("where") or "").strip()
            q = x.get("quote")
            d = {"loc": loc or (str(q).strip()[:80] if isinstance(q, str) and q.strip() else default_loc or "unspecified")}
            if isinstance(q, str) and q.strip():
                d["quote"] = q.strip()
            out.append(d)
    return out


def _evidence(v, fallback_ref: str) -> list:
    out = []
    types = _schema()["$defs"]["evidence"]["properties"]["type"]["enum"]
    for x in (v if isinstance(v, list) else ([v] if v else [])):
        if isinstance(x, str):
            x = {"type": None, "ref": x}
        if not isinstance(x, dict):
            continue
        t = str(x.get("type") or "").strip().lower()
        ref = str(x.get("ref") or x.get("location") or "").strip()
        if t not in types:
            hint = (t + " " + ref).lower()
            t = next((k for pat, k in EVIDENCE_HINTS if re.search(pat, hint)), None)
        if not t:
            continue
        d = {"type": t, "ref": ref or fallback_ref or "see source"}
        if isinstance(x.get("note"), str) and x["note"].strip():
            d["note"] = x["note"].strip()
        out.append(d)
    return out


def normalize_item(section: str, item: dict, known_ids: set, default_loc: str | None = None) -> dict | None:
    """Make a model's ledger item fit the schema wherever the fix is mechanical. Returns None if nothing can."""
    if not isinstance(item, dict) or section not in LEDGER_SECTIONS:
        return None
    x = {k: v for k, v in item.items() if v is not None}
    x["id"] = _fix_id(section, x)
    for k in ("text", "question", "argument", "qualifier", "note", "resolution_note", "probe", "breaks",
              "why_not_resolvable", "answer_format", "default_if_unanswered", "raised_by"):
        if k in x and not isinstance(x[k], str):
            x[k] = json.dumps(x[k], ensure_ascii=False) if isinstance(x[k], (dict, list)) else str(x[k])
    req = _required(section)
    if section in ("assumptions", "claims"):
        x["source"] = _sources(x.get("source"), default_loc) or [{"loc": default_loc or "unspecified"}]
        if section == "claims":
            x["status"] = pick_enum(section, "status", x.get("status"), "ASSERTED")
            by_status = {"PROVEN": "theorem", "SHOWN": "empirical", "MEASURED": "empirical", "CODE_FACT": "computational",
                         "DERIVED": "theorem"}
            x["kind"] = pick_enum(section, "kind", x.get("kind"), by_status.get(x["status"], "interpretive"))
            x["evidence"] = _evidence(x.get("evidence"), x["source"][0]["loc"])
            for k in ("depends_on", "challenges"):
                if k in x:
                    ids = x[k] if isinstance(x[k], list) else [x[k]]
                    ids = [i for i in ids if isinstance(i, str) and i in known_ids]
                    if ids:
                        x[k] = ids
                    else:
                        x.pop(k)
            if "fails_when" in x:
                fw = x["fails_when"] if isinstance(x["fails_when"], list) else [x["fails_when"]]
                x["fails_when"] = [str(i) for i in fw if isinstance(i, (str, int, float))] or None
            tr = x.get("transfer")
            if isinstance(tr, dict):
                tr = dict(tr)
                port = tr.get("portable")
                tr["portable"] = "yes" if port is True else "no" if port is False else pick_enum(
                    "claims", "transfer_portable", port) if False else (str(port).strip().lower() if port is not None else None)
                if tr.get("portable") not in ("yes", "no", "conjectured"):
                    tr.pop("portable", None)
                if not isinstance(tr.get("note"), str) or not tr["note"].strip():
                    tr.pop("note", None)
                x["transfer"] = tr or None
            elif "transfer" in x:
                x.pop("transfer")
        else:
            st = pick_enum(section, "status", x.get("status"))
            origin = pick_enum(section, "origin", x.get("origin"))
            if origin is None:
                origin = "implicit" if st == "ASSUMED_IMPLICIT" else "explicit"
            if st is None:
                st = "ASSUMED_IMPLICIT" if origin == "implicit" else "ASSUMED_EXPLICIT"
            x["origin"], x["status"] = origin, st
            x["testable"] = pick_enum(section, "testable", x.get("testable"), "domain_argument_only")
            kind = pick_enum(section, "kind", x.get("kind"))
            if kind:
                x["kind"] = kind
            else:
                x.pop("kind", None)
    elif section == "challenges":
        x["attack"] = pick_enum(section, "attack", x.get("attack"), "underspecified")
        x["resolution"] = pick_enum(section, "resolution", x.get("resolution"), "open")
        x.setdefault("argument", "")
        if x.get("author_question") not in known_ids:
            x.pop("author_question", None)
        if "evidence" in x:
            x["evidence"] = _evidence(x.get("evidence"), "") or None
    elif section == "author_questions":
        x["priority"] = pick_enum(section, "priority", x.get("priority"), "medium")
        blocks = x.get("blocks") if isinstance(x.get("blocks"), list) else [x.get("blocks")]
        x["blocks"] = [b for b in blocks if isinstance(b, str) and b in known_ids]
        x.setdefault("why_not_resolvable", "not settled by the paper, the code or a check")
        x.setdefault("answer_format", "short answer")
        x.setdefault("default_if_unanswered", "read the claim narrowly")
        for k in ("answer", "answered_by"):
            x.setdefault(k, None)
    # drop empty optional fields; keep required ones even when empty
    out = {}
    for k, v in x.items():
        if v is None and k in req:
            v = "" if k in ("text", "question", "argument") else v
        if v is None and k not in ("answer", "answered_by"):
            continue
        if isinstance(v, str) and not v.strip() and k not in req:
            continue
        out[k] = v
    if section == "claims" and "evidence" not in out:
        out["evidence"] = []
    return out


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
