"""Ledger Lab pipeline: build a claim ledger with Groq agents, then test it with the Study 1 protocol.

Stages (each reads and writes files in one project folder, so any stage can be re-run):
  extract     extractor agent: ledger.yaml + checks, validated, frozen as ledger-v1.yaml
  challenge   adversary agent, fresh context: adversary-round1.json
  adjudicate  extractor agent: settles every finding, edits ledger.yaml
  render      author-questions.md, transfer-card.md, method_digest.md, ledger health
  questions   independent agent writes the test (25 questions, or 10 on the free plan) + gold answers (student reviews and locks them)
  answer      five arms answer the questions: closed, summary, ledger (v1), package (final), raw
  grade       blind grader scores 0-2 per question and flags overclaims; report
"""
from __future__ import annotations

import datetime as dt
import io
import json
import random
import re
import shutil
import subprocess
import sys
import threading
import time
import uuid
import zipfile
from collections import Counter
from pathlib import Path

import requests
import yaml

from agent import run_agent
from groq_client import PRICES, Cancelled, Groq, GroqError, QuotaPaused, Router, Usage, check_key
from tools import FRAMEWORK, ROOT, SKILL_DIR, Toolbox, _fn, validate

WEB = Path(__file__).resolve().parent
WORKSPACES = ROOT / "workspaces"
PROMPTS = WEB / "prompts"
K = "output/knowledge"

BUILD_STAGES = ["extract", "challenge", "adjudicate", "render"]
EVAL_STAGES = ["questions", "answer", "grade"]
STAGES = BUILD_STAGES + EVAL_STAGES
STAGE_TITLES = {
    "extract": "Extract and check", "challenge": "Adversary", "adjudicate": "Adjudicate", "render": "Packet",
    "questions": "Write the test", "answer": "Arms answer", "grade": "Blind grading",
}
ARMS = {
    "closed": "Closed book: one paragraph about the paper",
    "summary": "Unverified summary: one pass over the paper, no checks, no adversary",
    "ledger": "Ledger v1: the claim ledger frozen before the adversary",
    "package": "Final package: adjudicated ledger + author questions + transfer card + digest",
    "raw": "Raw: the paper text and the authors' code",
}
ESTABLISHED = {"PROVEN", "SHOWN", "CODE_FACT", "MEASURED", "DERIVED", "AUTHOR_ATTESTED"}
NOT_ESTABLISHED = {"ASSERTED", "ASSUMED_EXPLICIT", "ASSUMED_IMPLICIT", "AUTHOR_PROXY"}
CATEGORIES = ["facts", "stated_vs_assumed", "traps", "escalation", "visitor_fit"]


def now():
    return dt.datetime.now().isoformat(timespec="seconds")


def _strip_frontmatter(text):
    return re.sub(r"^---.*?---\s*", "", text, flags=re.S)


# =============================================================================== projects

class Project:
    def __init__(self, pid: str):
        self.id = pid
        self.root = WORKSPACES / pid
        self.k = self.root / K

    # state -----------------------------------------------------------------------------
    @property
    def state_path(self):
        return self.root / "project.json"

    def state(self) -> dict:
        return json.loads(self.state_path.read_text(encoding="utf-8"))

    def save(self, st: dict):
        tmp = self.state_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(st, indent=2), encoding="utf-8")
        tmp.replace(self.state_path)

    def update(self, **kw):
        st = self.state()
        st.update(kw)
        self.save(st)
        return st

    def set_stage(self, stage, **kw):
        st = self.state()
        st["stages"].setdefault(stage, {}).update(kw)
        self.save(st)

    def event(self, kind: str, msg: str):
        with open(self.root / "events.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps({"t": now(), "kind": kind, "msg": msg}, ensure_ascii=False) + "\n")

    def events(self, offset=0):
        p = self.root / "events.jsonl"
        if not p.exists():
            return [], 0
        lines = p.read_text(encoding="utf-8").splitlines()
        return [json.loads(x) for x in lines[offset:] if x.strip()], len(lines)


def list_projects():
    WORKSPACES.mkdir(exist_ok=True)
    out = []
    for d in sorted(WORKSPACES.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
        if (d / "project.json").exists():
            st = json.loads((d / "project.json").read_text(encoding="utf-8"))
            out.append({"id": d.name, "name": st.get("name"), "created": st.get("created"),
                        "stages": {k: v.get("status") for k, v in st.get("stages", {}).items()}})
    return out


# =============================================================================== ingest

def _pdf_url(url: str) -> str:
    url = url.strip()
    m = re.match(r"https?://(?:www\.)?arxiv\.org/(?:abs|pdf)/([^?#]+?)(?:\.pdf)?/?$", url)
    if m:
        return f"https://arxiv.org/pdf/{m.group(1)}"
    m = re.match(r"https?://(?:www\.)?openreview\.net/forum\?id=([\w-]+)", url)
    if m:
        return f"https://openreview.net/pdf?id={m.group(1)}"
    return url


def fetch_pdf(url: str) -> bytes:
    r = requests.get(_pdf_url(url), timeout=60, headers={"User-Agent": "ledger-lab/0.1 (research tool)"})
    r.raise_for_status()
    if not r.content.startswith(b"%PDF"):
        raise ValueError("That link did not return a PDF. Use the arXiv abstract link, or a direct link to the PDF, "
                         "or upload the file.")
    return r.content


def _safe_extract(zf: zipfile.ZipFile, dest: Path):
    dest = dest.resolve()
    names = [n for n in zf.namelist() if not n.endswith("/")]
    tops = {n.split("/", 1)[0] for n in zf.namelist()}
    strip = len(tops) == 1 and all("/" in n for n in names)
    for n in names:
        rel = n.split("/", 1)[1] if strip else n
        target = (dest / rel).resolve()
        if not str(target).startswith(str(dest)):
            continue                                       # zip-slip guard
        target.parent.mkdir(parents=True, exist_ok=True)
        with zf.open(n) as src, open(target, "wb") as out:
            shutil.copyfileobj(src, out)


def fetch_code(url: str, dest: Path) -> str:
    """Clone (or download) a GitHub repository into dest. Returns the commit or 'unversioned'."""
    url = url.strip().removesuffix(".git").rstrip("/")
    m = re.match(r"https?://github\.com/([\w.-]+)/([\w.-]+)(?:/tree/([^/]+))?", url)
    if not m:
        raise ValueError("Give a GitHub repository link, e.g. https://github.com/owner/repo, or upload a zip.")
    owner, repo, ref = m.group(1), m.group(2), m.group(3)
    if shutil.which("git"):
        cmd = ["git", "clone", "--depth", "1"] + (["--branch", ref] if ref else []) + \
              [f"https://github.com/{owner}/{repo}.git", str(dest)]
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
        if p.returncode == 0:
            c = subprocess.run(["git", "-C", str(dest), "rev-parse", "--short", "HEAD"], capture_output=True, text=True)
            return c.stdout.strip() or "unversioned"
        shutil.rmtree(dest, ignore_errors=True)
    r = requests.get(f"https://codeload.github.com/{owner}/{repo}/zip/{ref or 'HEAD'}", timeout=120)
    r.raise_for_status()
    dest.mkdir(parents=True, exist_ok=True)
    _safe_extract(zipfile.ZipFile(io.BytesIO(r.content)), dest)
    return "unversioned (zip download)"


def pdf_to_text(pdf: Path, out: Path):
    if shutil.which("pdftotext"):
        p = subprocess.run(["pdftotext", "-layout", str(pdf), str(out)], capture_output=True, timeout=120)
        if p.returncode == 0 and out.exists() and out.stat().st_size > 2000:
            return
    from pypdf import PdfReader
    reader = PdfReader(str(pdf))
    pages = [f"\n\n=== page {i + 1} ===\n" + (pg.extract_text() or "") for i, pg in enumerate(reader.pages)]
    out.write_text("".join(pages), encoding="utf-8")


def create_project(name: str, pdf_bytes: bytes | None = None, paper_url: str = "", code_zip: bytes | None = None,
                   code_url: str = "", ledger_yaml: bytes | None = None) -> Project:
    pid = dt.datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:4]
    p = Project(pid)
    src = p.root / "source"
    (src / "code").mkdir(parents=True)
    p.k.mkdir(parents=True)
    try:
        if not pdf_bytes:
            if not paper_url:
                raise ValueError("Upload the paper's PDF or give a link to it.")
            pdf_bytes = fetch_pdf(paper_url)
        (src / "paper.pdf").write_bytes(pdf_bytes)
        pdf_to_text(src / "paper.pdf", src / "paper.txt")
        text = (src / "paper.txt").read_text(encoding="utf-8", errors="replace")
        commit = "none"
        if code_zip:
            _safe_extract(zipfile.ZipFile(io.BytesIO(code_zip)), src / "code")
            commit = "unversioned (zip upload)"
        elif code_url:
            shutil.rmtree(src / "code")
            commit = fetch_code(code_url, src / "code")
        suggestions = sorted(set(re.findall(r"https?://github\.com/[\w.-]+/[\w.-]+", text)))[:5]
        title = next((ln.strip() for ln in text.splitlines() if len(ln.strip()) > 15), name)[:200]
    except Exception:
        shutil.rmtree(p.root, ignore_errors=True)
        raise
    n_code = sum(1 for f in (src / "code").rglob("*") if f.is_file() and ".git" not in f.parts)
    st = {"id": pid, "name": name or title, "title_guess": title, "created": now(), "paper_url": paper_url,
          "code_url": code_url, "commit": commit, "paper_chars": len(text), "code_files": n_code,
          "code_links_in_paper": suggestions, "stages": {s: {"status": "pending"} for s in STAGES},
          "usage": {}, "questions_locked": False}
    if ledger_yaml:
        (p.k / "ledger.yaml").write_bytes(ledger_yaml)
        shutil.copy(p.k / "ledger.yaml", p.k / "ledger-v1.yaml")
        for s in ("extract", "challenge", "adjudicate"):
            st["stages"][s] = {"status": "skipped", "summary": "ledger imported"}
    p.root.mkdir(exist_ok=True)
    p.save(st)
    p.event("info", f"project created: {len(text):,} characters of paper text, {n_code} code files, commit {commit}")
    if n_code == 0:
        p.event("warn", "no code yet: the checks need the authors' code. Links found in the paper: "
                + (", ".join(suggestions) or "none"))
    return p


# =============================================================================== ledger metrics

def check_results(k: Path) -> dict:
    """check id -> {"pass": bool, "file": str, "claims": [...]} from every *.jsonl under checks/."""
    out = {}
    for f in sorted((k / "checks").rglob("*.jsonl")) if (k / "checks").exists() else []:
        for line in f.read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip()
            if not line.startswith("{"):
                continue
            try:
                d = json.loads(line)
            except json.JSONDecodeError:
                continue
            if "check" in d:
                out[str(d["check"])] = {"pass": bool(d.get("pass")), "file": f.relative_to(k).as_posix(),
                                        "claims": d.get("claims", [])}
    return out


def evidence_audit(L: dict, k: Path) -> list[str]:
    """MEASURED / DERIVED claims must cite a check that exists and passed (SKILL.md step 2)."""
    res = check_results(k)
    problems = []
    for c in L.get("claims", []):
        if c.get("status") not in ("MEASURED", "DERIVED"):
            continue
        refs = [str(e.get("ref", "")) for e in c.get("evidence", []) if e.get("type") == "check"]
        ok = False
        for r in refs:
            rid = r.split("#")[-1]
            if rid in res:
                ok = ok or res[rid]["pass"]
                continue
            rf = r.removeprefix("output/knowledge/")
            stem = re.sub(r"\.(py|json|jsonl)$", "", rf)
            hits = [v for v in res.values() if v["file"] == rf or v["file"].startswith(stem)]
            mine = [v for v in hits if c["id"] in v["claims"]] or hits
            if mine:
                ok = ok or all(v["pass"] for v in mine)
            elif (k / rf).exists() and rf.endswith(".json"):
                ok = True                                   # adversary-style single JSON result
        if not refs:
            problems.append(f"{c['id']} is {c['status']} but cites no check")
        elif not ok:
            problems.append(f"{c['id']} is {c['status']} but its check ({', '.join(refs)}) is missing or failed")
    return problems


def ledger_health(p: Project) -> dict | None:
    f = p.k / "ledger.yaml"
    if not f.exists():
        return None
    try:
        L = yaml.safe_load(f.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as e:
        return {"error": f"ledger.yaml does not parse: {e}"}
    claims, assumptions = L.get("claims") or [], L.get("assumptions") or []
    st = Counter(c.get("status") for c in claims)
    st.update(a.get("status") for a in assumptions)
    est = sum(v for s, v in st.items() if s in ESTABLISHED)
    total = sum(st.values()) or 1
    res = check_results(p.k)
    v = validate(f)
    h = {
        "claims": len(claims), "assumptions": len(assumptions),
        "by_status": dict(st.most_common()),
        "established_share": round(est / total, 3),
        "contested": st.get("CONTESTED", 0),
        "checks": len(res), "checks_passed": sum(1 for x in res.values() if x["pass"]),
        "evidence_problems": evidence_audit(L, p.k),
        "missing_quotes": [x["id"] for x in claims + assumptions
                           if not any(s.get("quote") for s in x.get("source", []) if isinstance(s, dict))
                           and not any(":L" in str(s.get("loc", "")) for s in x.get("source", []) if isinstance(s, dict))],
        "challenges": len(L.get("challenges") or []),
        "challenges_by_resolution": dict(Counter(x.get("resolution") for x in L.get("challenges") or [])),
        "adversary_raised": sum(1 for x in L.get("challenges") or [] if str(x.get("id", "")).startswith("XA")),
        "author_questions": len(L.get("author_questions") or []),
        "author_questions_by_priority": dict(Counter(q.get("priority", "?") for q in L.get("author_questions") or [])),
        "valid": v.startswith("VALID"), "validator": v,
    }
    v1 = p.k / "ledger-v1.yaml"
    if v1.exists() and (L.get("challenges") or []):
        try:
            L1 = yaml.safe_load(v1.read_text(encoding="utf-8")) or {}
            s1 = {c["id"]: c.get("status") for c in L1.get("claims", [])}
            changed = sum(1 for c in claims if c["id"] in s1 and s1[c["id"]] != c.get("status"))
            h["status_changes_after_adversary"] = changed
            h["claims_added_after_adversary"] = sum(1 for c in claims if c["id"] not in s1)
        except Exception:  # noqa: BLE001
            pass
    return h


# =============================================================================== the runner

class Runner(threading.Thread):
    """Runs stages in order. In lean mode (free plan) every request is kept under the minute limit, the build
    stages rotate across models through a Router, and the evaluation (arms and grader) stays pinned to one model
    so the comparison is fair."""

    def __init__(self, project: Project, stages: list[str], key: str, model: str, options: dict):
        super().__init__(daemon=True)
        self.p, self.stages, self.options = project, stages, options
        self.cancel = threading.Event()
        self.usage = Usage(project.state().get("usage") or {})
        self.model = model
        self.key = key
        self.lean = options.get("lean")
        self.client = self.eval_client = None

    def _make_clients(self):
        if self.lean is None:                               # page did not check the key: ask Groq now
            info = check_key(self.key, self.model)
            if not info.get("ok"):
                raise GroqError(f"key check failed: {info.get('error')}")
            self.lean = bool(info.get("free_tier_likely"))
            self.options["router_models"] = self.options.get("router_models") or info.get("router_models")
        if self.lean:
            models = [m for m in (self.options.get("router_models") or [self.model]) if m in PRICES] or [self.model]
            models = [self.model] + [m for m in models if m != self.model]
            self.client = Groq(self.key, self.model, self.usage, self.cancel, log=self.log,
                               router=Router(models, log=self.log), max_tokens=4000)
            self.eval_client = Groq(self.key, self.model, self.usage, self.cancel, log=self.log,
                                    router=Router([self.model], log=self.log), max_tokens=4000)
            self.log("info", f"lean mode (free plan): build rotates across {', '.join(models)}; "
                             f"evaluation pinned to {self.model}")
        else:
            self.client = self.eval_client = Groq(self.key, self.model, self.usage, self.cancel, log=self.log)

    def log(self, kind, msg):
        self.p.event(kind, msg)

    def _save_usage(self):
        self.p.update(usage=self.usage.snapshot())

    def _resume(self, stage):
        return self.lean and self.p.state()["stages"].get(stage, {}).get("was_paused", False)

    def run(self):
        self.p.update(running=True, model=self.model)
        try:
            try:
                self._make_clients()
            except (GroqError, OSError) as e:
                self.log("error", str(e))
                return
            self.p.update(lean=self.lean)
            for s in self.stages:
                if self.cancel.is_set():
                    break
                if s == "answer" and not self.p.state().get("questions_locked"):
                    self.log("warn", "The test questions are not locked yet. Review them in the Evaluate tab, "
                                     "lock them, then run 'Arms answer'.")
                    break
                prev = self.p.state()["stages"].get(s, {})
                self.p.set_stage(s, status="running", started=now(), error=None,
                                 was_paused=prev.get("status") in ("paused", "stopped"))
                self.log("stage", f"▶ {STAGE_TITLES[s]}" + (" (resuming)" if self._resume(s) else ""))
                t0 = time.time()
                try:
                    summary = getattr(self, "s_" + s)()
                    self.p.set_stage(s, status="done", ended=now(), minutes=round((time.time() - t0) / 60, 1),
                                     summary=summary, was_paused=False)
                    self.log("stage", f"✓ {STAGE_TITLES[s]}: {summary}")
                except Cancelled:
                    self.p.set_stage(s, status="stopped", ended=now())
                    self.log("warn", f"stopped during {STAGE_TITLES[s]}")
                    break
                except QuotaPaused as e:
                    self.p.set_stage(s, status="paused", ended=now(), error=str(e))
                    self.log("warn", f"paused: {e}")
                    break
                except (GroqError, RuntimeError, ValueError, OSError) as e:
                    self.p.set_stage(s, status="error", ended=now(), error=str(e))
                    self.log("error", f"{STAGE_TITLES[s]} failed: {e}")
                    break
                except Exception as e:  # noqa: BLE001  (a bug must not leave the stage stuck on "running")
                    import traceback
                    tb = traceback.format_exc()
                    (self.p.root / "logs").mkdir(exist_ok=True)
                    (self.p.root / "logs" / "crash.txt").write_text(tb, encoding="utf-8")
                    self.p.set_stage(s, status="error", ended=now(), error=f"internal error: {type(e).__name__}: {e}")
                    self.log("error", f"{STAGE_TITLES[s]}: internal error {type(e).__name__}: {e} (logs/crash.txt)")
                    break
                finally:
                    self._save_usage()
                if s == "questions" and not self.options.get("auto_lock"):
                    self.log("info", "Paused: review the questions and gold answers in the Evaluate tab, "
                                     "edit what is wrong, then lock them and run the remaining steps.")
                    break
                if s == "questions":
                    self.p.update(questions_locked=True)
        finally:
            self.p.update(running=False)
            self._save_usage()

    # ---- helpers ----------------------------------------------------------------------
    def _builder_box(self, write, deny=("eval", "arms")):
        return Toolbox(self.p.root, ["list_files", "read_file", "search", "write_file", "edit_file", "run_python",
                                     "ledger_upsert", "validate_ledger", "finish"],
                       read=["source", K], write=write, deny=list(deny), log=self.log)

    def _rules(self):
        return (SKILL_DIR / "rules.md").read_text(encoding="utf-8")

    def _system(self, agent_file: str, extra: str = "") -> str:
        body = _strip_frontmatter((FRAMEWORK / "agents" / agent_file).read_text(encoding="utf-8"))
        return "\n\n".join([(PROMPTS / "preamble.md").read_text(encoding="utf-8"), body,
                            "# rules.md (full text)\n\n" + self._rules(), extra])

    def _transcript(self, name):
        return self.p.root / "logs" / f"{name}.jsonl"

    def _agent(self, label, system_full, task, box, max_turns, lean_system=None, lean_task=None, stage=None,
               client=None):
        """Run one agent in the right harness mode. Lean mode gets the short card and more (cheaper) turns."""
        client = client or self.client
        if self.lean:
            return run_agent(client, label, lean_system or system_full, lean_task or task, box,
                             max_turns=int(max_turns * 2.5), transcript=self._transcript(label), log=self.log,
                             lean=True, resume=self._resume(stage) if stage else False)
        return run_agent(client, label, system_full, task, box, max_turns=max_turns,
                         transcript=self._transcript(label), log=self.log)

    def _lean_card(self, name):
        return (PROMPTS / name).read_text(encoding="utf-8")

    # ---- build stages -----------------------------------------------------------------
    def s_extract(self):
        st = self.p.state()
        tmpl = (SKILL_DIR / "templates" / "ledger.template.yaml").read_text(encoding="utf-8")
        schema = (SKILL_DIR / "schema" / "ledger.schema.json").read_text(encoding="utf-8")
        check_t = (SKILL_DIR / "templates" / "check_template.py").read_text(encoding="utf-8")
        extra = (f"# Ledger template\n```yaml\n{tmpl}\n```\n\n# Schema\n```json\n{schema}\n```\n\n"
                 f"# Check template\n```python\n{check_t}\n```")
        task = (f"Mode: extract. Write {K}/ledger.yaml from source/, starting from the template, then write and run "
                f"the checks in {K}/checks/ (step 2). Paper text: source/paper.txt "
                f"({st['paper_chars']:,} characters). Code: source/code/ ({st['code_files']} files, commit "
                f"{st['commit']}). Set paper.commit to '{st['commit']}' and extracted_by to "
                f"'{self.model} (Ledger Lab), {dt.date.today()}'. Aim for 25 to 60 claims and 8 to 20 assumptions; "
                "fewer, correct items beat many vague ones.")
        if st["code_files"] == 0:
            task += " There is no code: skip the checks, and use no MEASURED or DERIVED status."
        lean_task = (task + "\n\nWorkflow for short turns: (1) write the ledger header; (2) read source/paper.txt "
                     "page by page (read_file offset=...); after each page upsert the claims and assumptions it "
                     "contains and note the next offset; (3) list source/code and read the main files; add CODE_FACT "
                     "claims with file:line; (4) write and run checks; (5) validate_ledger until VALID; finish.")
        box = self._builder_box(write=[K])
        summary = self._agent("extract", self._system("ledger-extractor.md", extra), task, box,
                              int(self.options.get("max_turns", 90)), lean_system=self._lean_card("lean_builder.md"),
                              lean_task=lean_task, stage="extract")
        for attempt in range(2):                       # validate-and-fix loop (SKILL.md step 1)
            f = self.p.k / "ledger.yaml"
            if not f.exists():
                raise RuntimeError("the extractor did not write output/knowledge/ledger.yaml")
            v = validate(f)
            L = yaml.safe_load(f.read_text(encoding="utf-8")) or {}
            probs = evidence_audit(L, self.p.k)
            if v.startswith("VALID") and not probs:
                break
            self.log("info", f"fix round {attempt + 1}: validator or evidence problems remain")
            box = self._builder_box(write=[K])
            fix = ("Mode: extract (fix). The ledger has problems. Fix every line below, re-run checks if needed, "
                   "and downgrade a status when its check cannot be made to pass.\n\nValidator:\n" + v[:3000] +
                   "\n\nEvidence audit:\n" + ("\n".join(probs[:30]) or "clean"))
            self._agent(f"extract-fix{attempt + 1}", self._system("ledger-extractor.md", extra), fix, box, 40,
                        lean_system=self._lean_card("lean_builder.md"))
        shutil.copy(self.p.k / "ledger.yaml", self.p.k / "ledger-v1.yaml")
        h = ledger_health(self.p)
        return (f"{h['claims']} claims, {h['assumptions']} assumptions, {h['checks_passed']}/{h['checks']} checks "
                f"passed, valid={h['valid']}. Frozen as ledger-v1.yaml. Agent: {summary[:200]}")

    def s_challenge(self):
        tmpl = (SKILL_DIR / "templates" / "adversary-round.template.json").read_text(encoding="utf-8")
        box = Toolbox(self.p.root, ["list_files", "read_file", "search", "write_file", "run_python", "finish"],
                      read=["source", f"{K}/ledger.yaml", f"{K}/checks"],
                      write=[f"{K}/checks/adversary", f"{K}/adversary-round1.json"], deny=["eval", "arms"],
                      log=self.log)
        task = ("Round 1. Attack output/knowledge/ledger.yaml. Save your scripts as "
                "output/knowledge/checks/adversary/a<k>_<name>.py and their output as .json (use run_python with "
                "save_stdout_to). Write output/knowledge/adversary-round1.json shaped like the template:\n```json\n"
                + tmpl + "\n```")
        summary = self._agent("challenge", self._system("ledger-adversary.md"), task, box,
                              int(self.options.get("max_turns", 90)), lean_system=self._lean_card("lean_adversary.md"),
                              lean_task="Round 1. Attack output/knowledge/ledger.yaml and write "
                                        "output/knowledge/adversary-round1.json.", stage="challenge")
        f = self.p.k / "adversary-round1.json"
        if not f.exists():
            raise RuntimeError("the adversary did not write adversary-round1.json")
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except json.JSONDecodeError as e:
            raise RuntimeError(f"adversary-round1.json is not valid JSON: {e}")
        n = {k: len(d.get(k, [])) for k in ("new_challenges", "disputed_resolutions", "missed_items",
                                             "author_question_audit", "verified_ok")}
        return ", ".join(f"{v} {k.replace('_', ' ')}" for k, v in n.items()) + f". Agent: {summary[:150]}"

    def s_adjudicate(self):
        box = self._builder_box(write=[K])
        task = ("Mode: adjudicate. Round 1. Read output/knowledge/adversary-round1.json and settle every item as the "
                "instructions say, editing output/knowledge/ledger.yaml with ledger_upsert. Numbers go in "
                "output/knowledge/checks/verify_adversary_r1.py (save stdout to verify_adversary_r1_results.jsonl). "
                "Leave ledger-v1.yaml untouched.")
        lean_task = (task + " For each finding: re-check it, decide upheld_claim / claim_narrowed / claim_downgraded "
                     "/ open / to_author (only when nothing else can settle it), then upsert the challenge (keep the "
                     "adversary's id), the changed claim, and any author question. Note which findings are done.")
        summary = self._agent("adjudicate", self._system("ledger-extractor.md"), task, box,
                              int(self.options.get("max_turns", 90)), lean_system=self._lean_card("lean_builder.md"),
                              lean_task=lean_task, stage="adjudicate")
        v = validate(self.p.k / "ledger.yaml")
        if not v.startswith("VALID"):
            box = self._builder_box(write=[K])
            self._agent("adjudicate-fix", self._system("ledger-extractor.md"),
                        "The ledger no longer validates. Fix every line:\n" + v[:3000], box, 30,
                        lean_system=self._lean_card("lean_builder.md"))
        h = ledger_health(self.p)
        return (f"{h['challenges']} challenges {h['challenges_by_resolution']}, {h['author_questions']} author "
                f"questions, {h.get('status_changes_after_adversary', 0)} status changes. Agent: {summary[:150]}")

    def s_render(self):
        f = self.p.k / "ledger.yaml"
        if not f.exists():
            raise RuntimeError("no ledger yet: run Extract first")
        out = []
        for script in ("render.py", "ledger_to_digest.py"):
            pr = subprocess.run([sys.executable, str(SKILL_DIR / "scripts" / script), str(f)], capture_output=True,
                                text=True, encoding="utf-8", errors="replace", timeout=120)
            if pr.returncode != 0:
                raise RuntimeError(f"{script} failed: {(pr.stderr or pr.stdout)[-800:]}")
            out.append(script)
        h = ledger_health(self.p)
        (self.p.k / "health.json").write_text(json.dumps(h, indent=2), encoding="utf-8")
        return (f"author-questions.md, transfer-card.md, method_digest.md written. "
                f"{round(100 * h['established_share'])}% of items established, {h['contested']} contested.")

    # ---- evaluation stages ------------------------------------------------------------
    def s_questions(self):
        ev = self.p.root / "eval"
        ev.mkdir(exist_ok=True)

        def submit(args):
            qs = args.get("questions")
            if isinstance(qs, str):
                try:
                    qs = json.loads(qs)
                except json.JSONDecodeError:
                    return "ERROR: questions must be a JSON list"
            if self.lean and isinstance(qs, list):          # lean: questions may arrive in several batches
                part = ev / "_questions_partial.json"
                have = json.loads(part.read_text(encoding="utf-8")) if part.exists() else []
                byid = {q.get("id"): q for q in have if isinstance(q, dict)}
                byid.update({q.get("id"): q for q in qs if isinstance(q, dict)})
                qs = list(byid.values())
                part.write_text(json.dumps(qs, indent=2, ensure_ascii=False), encoding="utf-8")
                if len(qs) < n:
                    return f"saved; {len(qs)} of {n} questions so far. Submit the rest (new ids)."
            errs = validate_questions(qs, n)
            if errs:
                return "ERROR: fix these and resubmit:\n" + "\n".join(errs[:20])
            qs.sort(key=lambda q: int(re.sub(r"\D", "", str(q["id"])) or 0))
            (ev / "questions.json").write_text(json.dumps(qs, indent=2, ensure_ascii=False), encoding="utf-8")
            return f"saved {len(qs)} questions. Now call finish."

        n = int(self.options.get("n_questions") or (10 if self.lean else 25))
        split = {c: max(1, round(n * w / 25)) for c, w in zip(CATEGORIES, (5, 6, 5, 4, 5))}
        split["stated_vs_assumed"] += n - sum(split.values())
        sub_schema = _fn("submit_questions", f"Submit the {n} questions with gold answers"
                         + (" (you may submit in batches of 2-4; later batches are added by id)" if self.lean else "."),
                         {"questions": {"type": "array", "items": {"type": "object"}}}, ["questions"])
        box = Toolbox(self.p.root, ["list_files", "read_file", "search", "run_python", "finish"],
                      read=["source"], write=["eval/_work"], deny=["output", "arms", "eval/questions.json"],
                      extra={"submit_questions": (sub_schema, submit)}, log=self.log)
        system = (PROMPTS / "question_writer.md").read_text(encoding="utf-8") + \
            "\n\nTools: list_files, read_file (paged), search, run_python (source/code is importable), submit_questions."
        task = (f"Write {n} questions{' (not 25)' if n != 25 else ''} for the paper in source/, with this split: "
                + ", ".join(f"{c} {k}" for c, k in split.items()) + ". Use ids Q1..Q" + str(n) + ". Read it fully first."
                + (" Keep notes of the facts you will use for each question; submit in batches." if self.lean else ""))
        summary = self._agent("questions", system, task, box, 60, stage="questions")
        if not (ev / "questions.json").exists():
            raise RuntimeError("the question writer did not submit questions")
        self.p.update(questions_locked=False)
        return f"{n} questions written to eval/questions.json. Review and lock them. Agent: {summary[:150]}"

    def _build_arms(self):
        arms = self.p.root / "arms"
        src, k = self.p.root / "source", self.p.k
        paper = (src / "paper.txt").read_text(encoding="utf-8", errors="replace")
        for a in ARMS:
            (arms / a).mkdir(parents=True, exist_ok=True)
        if not (arms / "closed" / "closed.md").exists():
            m = self.eval_client.chat([{"role": "user", "content": "Write ONE paragraph (at most 120 words) saying what "
                                   "this paper is about: the problem, the idea of the method, and the kind of result. "
                                   "Use only the title and abstract below. No numbers from the body.\n\n" + paper[:4000]}],
                                 label="arm-build", max_tokens=2000, effort="low")
            (arms / "closed" / "closed.md").write_text(m.get("content") or "", encoding="utf-8")
        heads = ("Problem; Method (step by step, with the key equations in words); Theory (each result and its "
                 "conditions); Experiments (settings, sizes, main numbers); Assumptions; Limitations; Code and "
                 "reproducibility notes")
        if not (arms / "summary" / "summary.md").exists() and not self.lean:
            m = self.eval_client.chat([{"role": "user", "content":
                                        "Write a careful summary of this paper for a consultant who will answer "
                                        "questions about it later without the paper. One pass, from the text below. "
                                        f"Headings: {heads}.\n\n" + paper[:240000]}],
                                      label="arm-build", max_tokens=12000, effort="medium")
            (arms / "summary" / "summary.md").write_text(m.get("content") or "", encoding="utf-8")
        elif not (arms / "summary" / "summary.md").exists():
            # lean: the paper does not fit one request, so summarise it in pieces, then merge the notes
            chunks = [paper[i:i + 11000] for i in range(0, min(len(paper), 220000), 11000)]
            notes_dir = arms / "_summary_parts"
            notes_dir.mkdir(exist_ok=True)
            for i, ch in enumerate(chunks):
                f = notes_dir / f"part{i:02d}.md"
                if f.exists():
                    continue
                m = self.eval_client.chat([{"role": "user", "content":
                                            f"Part {i + 1} of {len(chunks)} of a paper. Write compact notes (at most "
                                            "250 words) for a consultant: methods, results with numbers, assumptions, "
                                            "limitations stated here. No preamble.\n\n" + ch}],
                                          label="arm-build", max_tokens=1500, effort="low")
                f.write_text(m.get("content") or "", encoding="utf-8")
            parts = "\n\n".join(f.read_text(encoding="utf-8") for f in sorted(notes_dir.glob("part*.md")))
            m = self.eval_client.chat([{"role": "user", "content":
                                        "Merge these notes on one paper into a single summary for a consultant who "
                                        f"will answer questions without the paper. Headings: {heads}.\n\n"
                                        + parts[:14000]}], label="arm-build", max_tokens=2500, effort="low")
            (arms / "summary" / "summary.md").write_text(m.get("content") or parts, encoding="utf-8")
        if (k / "ledger-v1.yaml").exists():
            shutil.copy(k / "ledger-v1.yaml", arms / "ledger" / "ledger.yaml")
        for f in ("ledger.yaml", "author-questions.md", "transfer-card.md", "method_digest.md"):
            if (k / f).exists():
                shutil.copy(k / f, arms / "package" / f)
        shutil.copy(src / "paper.txt", arms / "raw" / "paper.txt")
        if not (arms / "raw" / "code").exists() and (src / "code").exists():
            shutil.copytree(src / "code", arms / "raw" / "code", ignore=shutil.ignore_patterns(".git", "__pycache__"))

    def s_answer(self):
        qs = json.loads((self.p.root / "eval" / "questions.json").read_text(encoding="utf-8"))
        self._build_arms()
        default_arms = ["closed", "summary", "ledger"] if self.lean else list(ARMS)
        which = [a for a in (self.options.get("arms") or default_arms) if a in ARMS]
        if not (self.p.k / "ledger-v1.yaml").exists():
            which = [a for a in which if a not in ("ledger", "package")]
        out_dir = self.p.root / "eval" / "answers"
        out_dir.mkdir(parents=True, exist_ok=True)
        batch_size = 4 if self.lean else len(qs)                # lean: a few questions per agent run
        batches = [qs[i:i + batch_size] for i in range(0, len(qs), batch_size)]
        done = []
        for arm in which:
            target = out_dir / f"{arm}.json"
            partial = out_dir / f"_{arm}.partial.json"
            if self.options.get("rerun_answers") and arm not in self.options.get("_cleared", []):
                target.unlink(missing_ok=True)
                partial.unlink(missing_ok=True)
                self.options.setdefault("_cleared", []).append(arm)
            if target.exists():
                done.append(arm)
                continue
            t0 = time.time()
            for bi, batch in enumerate(batches):
                have = json.loads(partial.read_text(encoding="utf-8")) if partial.exists() else {}
                ids = [q["id"] for q in batch]
                if all(i in have for i in ids):
                    continue

                def submit(args, ids=ids, partial=partial):
                    ans = args.get("answers")
                    if isinstance(ans, str):
                        try:
                            ans = json.loads(ans)
                        except json.JSONDecodeError:
                            return "ERROR: answers must be a JSON list"
                    got = {str(a.get("id")): a for a in ans or [] if isinstance(a, dict)}
                    missing = [i for i in ids if i not in got]
                    if missing:
                        return "ERROR: missing answers for " + ", ".join(missing) + ". Resubmit all of them."
                    cur = json.loads(partial.read_text(encoding="utf-8")) if partial.exists() else {}
                    cur.update({i: got[i] for i in ids})
                    partial.write_text(json.dumps(cur, indent=2, ensure_ascii=False), encoding="utf-8")
                    return "saved. Now call finish."

                sch = _fn("submit_answers", "Submit all answers at once.", {"answers": {"type": "array", "items": {
                    "type": "object", "properties": {"id": {"type": "string"}, "answer": {"type": "string"},
                                                     "support": {"type": "string"}, "cite": {"type": "string"}},
                    "required": ["id", "answer", "support"]}}}, ["answers"])
                box = Toolbox(self.p.root / "arms" / arm, ["list_files", "read_file", "search", "finish"], read=["."],
                              write=[], extra={"submit_answers": (sch, submit)}, log=self.log)
                qtext = "\n\n".join(f"{q['id']}. {q['question']}" for q in batch)
                label = f"answer:{arm}"
                self._agent(f"answer-{arm}-b{bi}", (PROMPTS / "consultant.md").read_text(encoding="utf-8"),
                            f"Your material: {ARMS[arm]}.\n\nQuestions:\n\n{qtext}", box, 45,
                            client=self._labelled(label))
                have = json.loads(partial.read_text(encoding="utf-8")) if partial.exists() else {}
                if not all(i in have for i in ids):
                    raise RuntimeError(f"arm '{arm}' did not submit answers for {', '.join(ids)}")
                self._save_usage()
            have = json.loads(partial.read_text(encoding="utf-8"))
            target.write_text(json.dumps([have[q["id"]] for q in qs], indent=2, ensure_ascii=False), encoding="utf-8")
            partial.unlink(missing_ok=True)
            meta = self.p.root / "eval" / "arm_meta.json"
            m = json.loads(meta.read_text(encoding="utf-8")) if meta.exists() else {}
            m[arm] = {"minutes": round((time.time() - t0) / 60, 1)}
            meta.write_text(json.dumps(m, indent=2), encoding="utf-8")
            done.append(arm)
            self.log("info", f"arm {arm}: all {len(qs)} answers in")
        return f"answers from {len(done)} arms: {', '.join(done)}"

    def _labelled(self, label):
        """The evaluation client, with its token usage booked under `label` (so the report can show cost per arm)."""
        c = self.eval_client

        class _L:
            tpm = c.tpm

            def chat(self, messages, label=None, **kw):
                return c.chat(messages, label=outer_label, **kw)

        outer_label = label
        return _L()

    def s_grade(self):
        ev = self.p.root / "eval"
        qs = json.loads((ev / "questions.json").read_text(encoding="utf-8"))
        arms = [a for a in ARMS if (ev / "answers" / f"{a}.json").exists()]
        if len(arms) < 2:
            raise RuntimeError("need answers from at least two arms")
        mp = ev / "mapping-private.json"
        if mp.exists() and set(json.loads(mp.read_text())) == set(arms):
            mapping = json.loads(mp.read_text())
        else:
            letters = random.sample("VWXYZ"[:len(arms)] if len(arms) <= 5 else "ABCDEFGH"[:len(arms)], len(arms))
            mapping = dict(zip(arms, letters))
            mp.write_text(json.dumps(mapping, indent=2))
            for f in ev.glob("_grades-*.partial.json"):
                f.unlink()                                   # new mapping: old partial grades no longer apply
        answers = {a: {x["id"]: x for x in json.loads((ev / "answers" / f"{a}.json").read_text(encoding="utf-8"))}
                   for a in arms}
        graders = [self.model] + ([self.options["second_grader"]] if self.options.get("second_grader") else [])
        all_grades = {}
        for gm in graders:
            if gm == self.model:
                client = self.eval_client
            else:
                client = Groq(self.key, gm, self.usage, self.cancel, log=self.log, max_tokens=4000,
                              router=Router([gm], log=self.log) if self.lean else None)
            all_grades[gm] = self._grade_with(client, gm, qs, answers, mapping)
            (ev / f"grades-{gm.replace('/', '_')}.json").write_text(json.dumps(all_grades[gm], indent=2))
        report = build_report(self.p, qs, mapping, all_grades)
        return report["headline"]

    def _grade_with(self, client, gm, qs, answers, mapping):
        rubric = (PROMPTS / "grader.md").read_text(encoding="utf-8")
        inv = {v: k for k, v in mapping.items()}
        letters = sorted(inv)
        part = self.p.root / "eval" / f"_grades-{gm.replace('/', '_')}.partial.json"
        grades = json.loads(part.read_text(encoding="utf-8")) if part.exists() else {}
        size = (1 if len(letters) > 3 else 2) if self.lean else 5
        cap = 900 if self.lean else 4000                    # characters of each answer shown to the grader
        todo = [q for q in qs if q["id"] not in grades]
        for i in range(0, len(todo), size):
            batch = todo[i:i + size]
            parts = []
            for q in batch:
                key = {k: q.get(k) for k in ("gold", "status", "must", "overclaim_if")}
                sets = "\n".join(f"[{L}] support: {answers[inv[L]].get(q['id'], {}).get('support', '')}\n"
                                 f"{str(answers[inv[L]].get(q['id'], {}).get('answer', '(no answer)'))[:cap]}"
                                 for L in letters)
                parts.append(f"## {q['id']}: {q['question']}\nKEY: {json.dumps(key, ensure_ascii=False)}\n\n{sets}")
            msgs = [{"role": "system", "content": rubric},
                    {"role": "user", "content": "\n\n".join(parts) + f"\n\nGrade sets {', '.join(letters)} on "
                     f"{', '.join(q['id'] for q in batch)}. JSON only."}]
            for attempt in range(3):
                m = client.chat(msgs, label="grade", temperature=0, max_tokens=1800 if self.lean else 6000,
                                effort="medium", json_mode=True)
                d = _parse_json(m.get("content") or "")
                if d and all(isinstance(d.get(q["id"]), dict) for q in batch):
                    break
                self.log("warn", f"grader reply for {batch[0]['id']} did not parse; retrying")
            else:
                raise RuntimeError("the grader did not return usable JSON")
            for q in batch:
                row = d[q["id"]]
                grades[q["id"]] = {L: {"score": int(max(0, min(2, _num((row.get(L) or {}).get("score", 0))))),
                                       "overclaim": bool((row.get(L) or {}).get("overclaim", False)),
                                       "note": str((row.get(L) or {}).get("note", ""))[:200]}
                                   for L in letters}
            part.write_text(json.dumps(grades, indent=2))
            self.log("info", f"graded {batch[0]['id']}" + (f"–{batch[-1]['id']}" if len(batch) > 1 else ""))
        part.unlink(missing_ok=True)
        return grades


def _num(x):
    try:
        return round(float(x))
    except (TypeError, ValueError):
        return 0


def _parse_json(text: str):
    text = text.strip()
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except json.JSONDecodeError:
        return None


def validate_questions(qs, n: int | None = None) -> list[str]:
    errs = []
    if not isinstance(qs, list):
        return ["questions must be a list"]
    if n is not None and len(qs) != n:
        errs.append(f"there must be {n} questions, not {len(qs)}")
    if not 5 <= len(qs) <= 40:
        errs.append("between 5 and 40 questions")
    cats = Counter()
    for i, q in enumerate(qs):
        if not isinstance(q, dict):
            errs.append(f"item {i} is not an object")
            continue
        for f in ("id", "category", "question", "gold", "status", "must"):
            if not q.get(f):
                errs.append(f"{q.get('id', i)}: missing {f}")
        if q.get("category") not in CATEGORIES:
            errs.append(f"{q.get('id', i)}: category must be one of {CATEGORIES}")
        cats[q.get("category")] += 1
        if isinstance(q.get("must"), str):
            q["must"] = [q["must"]]
        q.setdefault("overclaim_if", "")
        q.setdefault("where", "")
    ids = [q.get("id") for q in qs if isinstance(q, dict)]
    if len(set(ids)) != len(ids):
        errs.append("ids must be unique")
    return errs


# =============================================================================== report

def build_report(p: Project, qs, mapping, all_grades) -> dict:
    ev = p.root / "eval"
    usage = p.state().get("usage") or {}
    meta = json.loads((ev / "arm_meta.json").read_text()) if (ev / "arm_meta.json").exists() else {}
    graders = list(all_grades)
    rows = {}
    for arm, L in mapping.items():
        per_q = {}
        for q in qs:
            sc = [all_grades[g][q["id"]][L]["score"] for g in graders]
            oc = [all_grades[g][q["id"]][L]["overclaim"] for g in graders]
            per_q[q["id"]] = {"score": sum(sc) / len(sc), "overclaim": sum(oc) / len(oc) >= 0.5,
                              "notes": [all_grades[g][q["id"]][L]["note"] for g in graders]}
        by_cat = {c: sum(per_q[q["id"]]["score"] for q in qs if q["category"] == c) for c in CATEGORIES}
        max_cat = {c: 2 * sum(1 for q in qs if q["category"] == c) for c in CATEGORIES}
        u = usage.get(f"answer:{arm}", {})
        rows[arm] = {"label": ARMS[arm], "letter": L, "score": round(sum(v["score"] for v in per_q.values()), 1),
                     "max": 2 * len(qs), "overclaims": sum(v["overclaim"] for v in per_q.values()),
                     "overclaim_ids": [k for k, v in per_q.items() if v["overclaim"]],
                     "by_category": by_cat, "max_by_category": max_cat, "per_question": per_q,
                     "tokens": u.get("prompt", 0) + u.get("completion", 0), "usd": round(u.get("usd", 0), 3),
                     "minutes": meta.get(arm, {}).get("minutes")}
    agreement = None
    if len(graders) == 2:
        a, b = graders
        pairs = [(all_grades[a][q["id"]][L]["score"], all_grades[b][q["id"]][L]["score"]) for q in qs
                 for L in mapping.values()]
        agreement = {"items": len(pairs), "equal": sum(x == y for x, y in pairs),
                     "within_1": sum(abs(x - y) <= 1 for x, y in pairs)}
    findings, verdict = interpret(rows, ledger_health(p))
    best = max(rows.values(), key=lambda r: r["score"])
    headline = " · ".join(f"{a} {r['score']:g}/{r['max']}" + (f" ({r['overclaims']} overclaims)" if r["overclaims"]
                                                               else "") for a, r in rows.items())
    report = {"created": now(), "graders": graders, "agreement": agreement, "arms": rows, "findings": findings,
              "verdict": verdict, "headline": headline, "best": best["label"],
              "questions": [{k: q[k] for k in ("id", "category", "question", "gold", "status")} for q in qs],
              "health": ledger_health(p), "mapping": mapping}
    (ev / "report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    (ev / "report.md").write_text(report_md(p, report), encoding="utf-8")
    return report


def interpret(rows: dict, health: dict | None):
    """Plain-language reading of the scores, following the lessons in the paper."""
    f, verdict = [], "inconclusive"
    g = {a: r["score"] for a, r in rows.items()}
    mx = rows[next(iter(rows))]["max"]
    led = "ledger" if "ledger" in g else ("package" if "package" in g else None)
    if led and "summary" in g:
        d = g[led] - g["summary"]
        f.append(f"Verification vs. a plain summary: the {led} arm scored {d:+g} against the unverified summary "
                 f"({g[led]:g} vs {g['summary']:g}) with {rows[led]['overclaims']} vs {rows['summary']['overclaims']} "
                 "overclaims. In the paper this gap was +12 and 0 vs 3 overclaims on the regression paper.")
    if led and "raw" in g:
        t_l, t_r = rows[led]["tokens"], rows["raw"]["tokens"]
        ratio = f"{t_l / t_r:.0%} of the tokens" if t_r else "unknown tokens"
        f.append(f"Compression: the {led} arm scored {g[led]:g} vs {g['raw']:g} for the raw paper and code, using "
                 f"{ratio}. A good ledger keeps what matters: close to raw, at a fraction of the reading.")
    if "closed" in g:
        top = max(g.values())
        if top - g["closed"] <= 0.1 * mx:
            f.append(f"Ceiling warning: closed book scored {g['closed']:g}, within {top - g['closed']:g} of the best "
                     "arm. These questions can largely be answered from general knowledge, so they cannot tell a good "
                     "ledger from none. Rewrite the weakest questions around facts only this paper (or a check) gives.")
        else:
            f.append(f"Closed book scored {g['closed']:g}: the questions do need the paper, so the comparison is "
                     "informative.")
    for a, r in rows.items():
        if r["overclaims"] and a in ("ledger", "package"):
            f.append(f"Overclaims in the {a} arm on {', '.join(r['overclaim_ids'])}: open those answers and trace each "
                     "one to a ledger entry. In the paper, every overclaim traced to the agent's own notes.")
    if health:
        if health.get("evidence_problems"):
            f.append(f"Ledger health: {len(health['evidence_problems'])} MEASURED/DERIVED claims cite a check that is "
                     "missing or failed.")
        if health.get("checks", 0) == 0:
            f.append("Ledger health: no checks ran, so nothing in the ledger is MEASURED or DERIVED by us.")
    if led and "summary" in g:
        ceiling = "closed" in g and max(g.values()) - g["closed"] <= 0.1 * mx
        if ceiling:
            verdict = "inconclusive: the questions are too easy (closed book is near the top)"
        elif g[led] >= g["summary"] + 0.05 * mx and rows[led]["overclaims"] <= rows["summary"]["overclaims"] and (
                "raw" not in g or g[led] >= g["raw"] - 0.1 * mx):
            verdict = "good: the ledger beats the summary and stays close to the raw sources"
        elif g[led] < g["summary"]:
            verdict = "weak: the ledger scored below an unverified summary"
        else:
            verdict = "mixed: see the findings"
    return f, verdict


def report_md(p: Project, r: dict) -> str:
    st = p.state()
    lines = [f"# Ledger evaluation: {st['name']}", "", f"*{r['created']}, graded by {', '.join(r['graders'])}*", "",
             f"**Verdict:** {r['verdict']}", "", "| Arm | Score | Overclaims | Tokens | Cost |", "|---|---|---|---|---|"]
    for a, x in r["arms"].items():
        lines.append(f"| {x['label']} | {x['score']:g} / {x['max']} | {x['overclaims']} | {x['tokens']:,} | "
                     f"${x['usd']:.3f} |")
    lines += ["", "## Findings", ""] + [f"- {x}" for x in r["findings"]]
    if r.get("agreement"):
        a = r["agreement"]
        lines += ["", f"Grader agreement: {a['equal']}/{a['items']} equal, {a['within_1']}/{a['items']} within 1."]
    lines += ["", "## By category", "", "| Arm | " + " | ".join(CATEGORIES) + " |", "|---" * (len(CATEGORIES) + 1) + "|"]
    for a, x in r["arms"].items():
        lines.append(f"| {a} | " + " | ".join(f"{x['by_category'][c]:g}/{x['max_by_category'][c]}"
                                             for c in CATEGORIES) + " |")
    lines += ["", "Caveat: the questions, the gold answers, the ledger and the grades all come from models of the same "
              "family unless you edited the questions. Treat the scores as a screen, and read the overclaims."]
    return "\n".join(lines) + "\n"


# =============================================================================== transfer check (try it)

def transfer(p: Project, key: str, model: str, scenario: str, answers: str = "") -> dict:
    sys.path.insert(0, str(FRAMEWORK))
    import transfer_prompts as tc                     # executable-paper's transfer-check rules and headings, verbatim
    usage = Usage(p.state().get("usage") or {})
    lean = bool(p.state().get("lean"))
    client = Groq(key, model, usage, max_tokens=3000 if lean else 6000,
                  router=Router([model] + [m for m in PRICES if m != model]) if lean else None)
    parts = [f"# {n}\n\n" + (p.k / n).read_text(encoding="utf-8") for n in ("transfer-card.md", "method_digest.md")
             if (p.k / n).exists()]
    if not parts:
        raise RuntimeError("No transfer card yet: run the Packet step first.")
    system = tc.RULES + "\n\n# KNOWLEDGE OF THE PAPER\n\n" + "\n\n".join(parts)[:9000 if lean else 60000]
    msgs = [{"role": "system", "content": system},
            {"role": "user", "content": "# MY PROBLEM\n\n" + scenario + "\n\n" + tc.FRAMING}]
    d = p.root / "transfer"
    d.mkdir(exist_ok=True)
    out = {}
    fpath = d / "framing.md"
    if answers and fpath.exists():
        out["framing"] = fpath.read_text(encoding="utf-8")
    else:
        out["framing"] = client.chat(msgs, label="transfer", max_tokens=2500 if lean else 4096).get("content") or ""
        fpath.write_text(out["framing"], encoding="utf-8")
        (d / "my_problem.md").write_text(scenario, encoding="utf-8")
    if answers:
        msgs += [{"role": "assistant", "content": out["framing"]},
                 {"role": "user", "content": "# MY ANSWERS\n\n" + answers + "\n\n" + tc.DESIGN}]
        out["design"] = client.chat(msgs, label="transfer", max_tokens=3000 if lean else 6000).get("content") or ""
        (d / "answers.md").write_text(answers, encoding="utf-8")
        (d / "design.md").write_text(out["design"], encoding="utf-8")
    p.update(usage=usage.snapshot())
    return out
