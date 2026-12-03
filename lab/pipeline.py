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
import hashlib
import html
import io
import json
import math
import os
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
from groq_client import (FREE_TPD, PRICES, Cancelled, Groq, GroqError, ModelOut, QuotaPaused, RequestTooLarge, Router,
                         Usage, check_key, lane_name, load_quota, split_keys)
from providers import GROQ, provider_of, scrub  # noqa: E402
from tools import FRAMEWORK, ROOT, SKILL_DIR, Toolbox, _fn, validate

WEB = Path(__file__).resolve().parent
WORKSPACES = Path(os.environ["LEDGER_LAB_WORKSPACES"]) if os.environ.get("LEDGER_LAB_WORKSPACES") else ROOT / "workspaces"
PROMPTS = WEB / "prompts"
K = "output/knowledge"

BUILD_STAGES = ["extract", "challenge", "adjudicate", "render"]
EVAL_STAGES = ["questions", "answer", "grade"]
STAGES = BUILD_STAGES + EVAL_STAGES
STAGE_TITLES = {
    "extract": "Read and check", "challenge": "Attack", "adjudicate": "Settle", "render": "Package the kit",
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

    def event(self, kind: str, msg: str, **data):
        rec = {"t": now(), "kind": kind, "msg": msg}
        if data:
            rec["data"] = data
        with open(self.root / "events.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")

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
            out.append({"id": d.name, "name": st.get("name"), "created": st.get("created"), "sample": bool(st.get("sample")),
                        "stages": {k: v.get("status") for k, v in st.get("stages", {}).items()}})
    return out


# =============================================================================== saved sample runs
SAMPLES = ROOT / "samples"
SAMPLE_SKIP = ("source", "arms", "eval", "logs")


def list_samples() -> list[dict]:
    """Finished builds shipped with the app (samples/<name>/), openable without a key."""
    out = []
    for d in sorted(SAMPLES.iterdir()) if SAMPLES.exists() else []:
        if (d / "project.json").exists():
            st = json.loads((d / "project.json").read_text(encoding="utf-8"))
            h = st.get("sample_summary") or {}
            out.append({"name": d.name, "title": st.get("name"), "paper_url": st.get("paper_url"),
                        "code_url": st.get("code_url"), "summary": h})
    return out


def open_sample(name: str) -> Project:
    """Copy a sample into workspaces as a new, read-only project; its events replay the build in the live view."""
    src = SAMPLES / name
    if not (src / "project.json").exists() or "/" in name or name.startswith("."):
        raise ValueError(f"no sample called {name!r}")
    pid = f"sample-{name}-{uuid.uuid4().hex[:4]}"
    shutil.copytree(src, WORKSPACES / pid)
    p = Project(pid)
    p.update(running=False, sample=True)
    return p


def save_sample(p: Project, name: str) -> Path:
    """Package a finished build as samples/<name>/: state, events and outputs; never the source or the evaluation."""
    dest = SAMPLES / name
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    st = p.state()
    s = run_stats(p)
    st.update(running=False, sample=True, sample_stats_input=s["input"],
              sample_summary={"claims": (s["ledger"] or {}).get("claims"), "assumptions": (s["ledger"] or {}).get("assumptions"),
                              "challenges": (s["ledger"] or {}).get("challenges"),
                              "established_pct": round(100 * ((s["ledger"] or {}).get("established_share") or 0)),
                              "compression": s["compression"].get("digest_vs_source"),
                              "build_tokens": s["spent"]["build_tokens"],
                              "minutes": round(sum((st["stages"].get(x) or {}).get("minutes") or 0 for x in BUILD_STAGES), 1)})
    for k in ("questions_locked", "eval_batch_models", "plan"):
        st.pop(k, None)
    for k in EVAL_STAGES:
        st["stages"].pop(k, None)
    (dest / "project.json").write_text(json.dumps(st, indent=2), encoding="utf-8")
    evs = [json.loads(x) for x in (p.root / "events.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    first = max((i for i, e in enumerate(evs) if e["kind"] == "stage" and e["msg"].startswith("▶ " + STAGE_TITLES["extract"])),
                default=0)
    keep = [e for e in evs[max(0, first - 3):] if e["kind"] != "debug"]
    (dest / "events.jsonl").write_text("".join(json.dumps(e, ensure_ascii=False) + "\n" for e in keep), encoding="utf-8")
    shutil.copytree(p.k, dest / K, ignore=shutil.ignore_patterns("_*.json", "__pycache__", "*.pyc"))
    return dest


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


def arxiv_id(url: str, text: str = "") -> str | None:
    """The arXiv id in a link, or else in the stamp arXiv prints on a PDF's first page."""
    m = re.search(r"arxiv\.org/(?:abs|pdf)/([\w.-]+/\d{7}|\d{4}\.\d{4,5})", url or "") or \
        re.search(r"arXiv:([\w.-]+/\d{7}|\d{4}\.\d{4,5})v\d+\s+\[", (text or "")[:8000])
    return m[1] if m else None


def arxiv_title(aid: str) -> str | None:
    """The paper's full title from its arXiv page, or None (no network, unknown id): never an error."""
    try:
        r = requests.get(f"https://arxiv.org/abs/{aid}", timeout=10, headers={"User-Agent": "ledger-lab/0.1 (research tool)"})
        m = re.search(r'<meta name="citation_title" content="([^"]+)"', r.text) if r.ok else None
        return " ".join(html.unescape(m[1]).split())[:300] if m else None
    except requests.RequestException:
        return None


def source_info(p: Project) -> dict:
    """What the kit is about: the paper's title and link, the authors' repository and the commit that was read."""
    st = p.state()
    title = st.get("title") or ((_ledger(p) or {}).get("paper") or {}).get("title") or st.get("title_guess") or st.get("name")
    return {"title": title, "paper_url": st.get("paper_url") or None, "code_url": st.get("code_url") or None,
            "commit": st.get("commit") or None, "code_links_in_paper": st.get("code_links_in_paper") or []}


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
        aid = arxiv_id(paper_url, text)
        full = arxiv_title(aid) if aid else None
        if aid and not paper_url:
            paper_url = f"https://arxiv.org/abs/{aid}"     # an uploaded PDF that came from arXiv
    except Exception:
        shutil.rmtree(p.root, ignore_errors=True)
        raise
    n_code = sum(1 for f in (src / "code").rglob("*")
                 if f.is_file() and ".git" not in f.parts and f.suffix in CODE_SUFFIXES)
    st = {"id": pid, "name": name or title, "title_guess": title, "title": full or title, "created": now(), "paper_url": paper_url,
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
                                        "claims": d.get("claims", []),
                                        "crashed": isinstance(d.get("result"), dict) and "error" in d["result"]
                                        and not d.get("pass")}
    return out


def _crashed(r: dict) -> bool:
    """A check that raised before it could test its claim (the template's emit of {"error": ...})."""
    return bool(r.get("crashed"))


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
        "checks_crashed": sum(1 for x in res.values() if _crashed(x)),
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
    """Runs stages in order. In lean mode (free plan) every request is kept under the minute limit and a Router
    alternates the requests across every model (and every key, if several were given). The evaluation stays
    fair while still rotating: each batch of questions is answered by one model, the same model in every arm,
    and the grader is pinned to one model. Set options["eval_rotation"] = "pinned" for one model throughout."""

    def __init__(self, project: Project, stages: list[str], key: str, model: str, options: dict):
        super().__init__(daemon=True)
        self.p, self.stages, self.options = project, stages, options
        self.cancel = threading.Event()
        self.usage = Usage(project.state().get("usage") or {})
        self.model = model
        self.key = key
        self.lean = options.get("lean")
        self.client = self.eval_client = None
        self.eval_models = [model]
        self.batch_map: dict[int, str] = {}
        self._batch_clients = {}

    def _make_clients(self):
        # the models to rotate across: from the page's key check, else from an earlier run of this project,
        # else ask Groq now (one tiny request per key and model, which also gives the router real headers)
        other = provider_of(self.key) is not GROQ
        if other:
            self.options["router_models"] = [self.model]       # another service: one model, the one picked
            self.lean = self.lean is not False
        self.options["router_models"] = self.options.get("router_models") or self.p.state().get("router_models")
        if self.lean is None or (self.lean and not self.options.get("router_models")):
            info = check_key(self.key, self.model)
            if not info.get("ok"):
                raise GroqError(f"key check failed: {info.get('error')}")
            if self.lean is None:
                self.lean = bool(info.get("lean"))
            self.options["router_models"] = self.options.get("router_models") or info.get("router_models")
        if self.options.get("router_models") and not other:
            self.p.update(router_models=self.options["router_models"])
        nkeys = len(split_keys(self.key))
        if self.lean:
            models = [m for m in (self.options.get("router_models") or [self.model]) if m in PRICES] or [self.model]
            models = [self.model] + [m for m in models if m != self.model]
            self.client = Groq(self.key, self.model, self.usage, self.cancel, log=self.log,
                               router=Router(models, log=self.log), max_tokens=4000)
            self.eval_client = Groq(self.key, self.model, self.usage, self.cancel, log=self.log,
                                    router=Router([self.model], log=self.log), max_tokens=4000)
            pinned = self.options.get("eval_rotation") == "pinned"
            self.eval_models = [self.model] if pinned else models
            if other:
                self.log("info", f"{provider_of(self.key).label}, {short_model(self.model)}: the work is split into small requests. "
                                 "This service bills your account for the tokens used.")
                return
            self.log("info", f"free plan, {nkeys} key{'s' if nkeys > 1 else ''}: the work is split into small requests "
                             f"that take turns on {', '.join(short_model(m) for m in models)}, so each stays under "
                             "Groq's per-minute limit"
                             + ("" if not any(s in self.stages for s in EVAL_STAGES) else
                                (f"; answers pinned to {self.model}" if pinned else
                                 "; in the test, each question batch is answered by one model, the same in every arm, "
                                 "and the grader is the model with the most budget left")))
        else:
            self.client = self.eval_client = Groq(self.key, self.model, self.usage, self.cancel, log=self.log)

    def headroom(self, m: str) -> int:
        """Tokens this model has left today across the keys (this app's own count; blocked lanes count as 0)."""
        q = load_quota()
        left = 0
        if provider_of(self.key) is not GROQ:
            return 10 ** 12
        for k in split_keys(self.key):
            ln = lane_name(k, m)
            if q["blocked"].get(ln, 0) > time.time():
                continue
            left += max(0, FREE_TPD - 10_000 - q["lanes"].get(ln, 0))
        return left

    def _eval_pool(self, need: int) -> list[str]:
        """Models for the evaluation, most budget first; those with less than `need` tokens left are skipped
        (a model the build used up would otherwise make the test wait for the daily reset)."""
        ms = sorted(self.eval_models, key=lambda m: -self.headroom(m))
        ok = [m for m in ms if self.headroom(m) >= need]
        return ok or ms[:1]

    def _batch_client(self, bi: int, label: str):
        """Lean evaluation: batch `bi` always goes to the same model, whatever the arm, so arms stay comparable."""
        if not self.lean:
            return self._labelled(label)
        m = self.batch_map.get(bi) or self.eval_models[bi % len(self.eval_models)]
        if m not in self._batch_clients:
            self._batch_clients[m] = Groq(self.key, m, self.usage, self.cancel, log=self.log,
                                          router=Router([m], log=self.log), max_tokens=4000, fail_fast_daily=True)
        return self._labelled(label, self._batch_clients[m])

    def _plan(self):
        """Say up front how many tokens the run needs against what the keys have left today."""
        if not self.lean:
            return
        est = estimate_run(self.p, self.stages, self.options, lean=True)
        if not est["total"]:
            return
        if provider_of(self.key) is not GROQ:
            self.log("info", f"plan: about {est['total'] // 1000}K tokens, plus the model's own thinking if it does that.")
            self.p.update(plan={"estimate": est, "capacity": None, "at": now()})
            return
        cap = capacity_today(self.key, self.client.router.models)
        # one free key moves about 22K tokens a minute across its three models (21-22 Nov 2026 runs)
        mins = max(1, math.ceil(est["total"] / (22000 * max(1, cap["keys"]))))
        line = (f"plan: about {mins} minute{'s' if mins != 1 else ''} and {est['total'] // 1000}K tokens for " + ", ".join(
            f"{STAGE_TITLES[s].lower()} {v // 1000}K" for s, v in est["stages"].items() if v)
                + f". Today's free budget left: about {cap['left'] // 1000}K across {cap['keys']} key(s) x "
                  f"{len(self.client.router.models)} models, as far as this app can count (use of the same key "
                  "elsewhere is not included).")
        self.log("info", line)
        if est["total"] > cap["left"]:
            self.log("warn", "This run needs more than today's free budget. It will pause when the budget runs out "
                             "and resume where it stopped after the daily reset. A second key from another Groq "
                             "organisation (comma-separated in the key box) doubles the budget.")
        self.p.update(plan={"estimate": est, "capacity": cap, "at": now()})

    def log(self, kind, msg):
        self.p.event(kind, msg)

    # ---- structured events for the live view ---------------------------------------
    def step(self, stage: str, phase: str, msg: str, i: int | None = None, n: int | None = None,
             items: list | None = None, **extra):
        """One unit of work finished (a part of the paper read, a group attacked ...), with what it produced."""
        data = {"stage": stage, "phase": phase, **extra}
        if i is not None:
            data.update(i=i, n=n)
        if items:
            data["items"] = items[:6]
            data["more"] = max(0, len(items) - 6)
        self.p.event("step", msg, **data)

    def think(self, m: dict | None, what: str = ""):
        """Show the start of the model's own reasoning for a call, when Groq returns it (gpt-oss does)."""
        r = (m or {}).get("reasoning") or ""
        if isinstance(r, str) and r.strip():
            txt = " ".join(r.split())
            self.p.event("think", txt[:360] + ("…" if len(txt) > 360 else ""), model=(m or {}).get("_model", ""),
                         what=what)

    def _items(self) -> dict:
        f = self.p.k / "ledger.yaml"
        L = (yaml.safe_load(f.read_text(encoding="utf-8")) or {}) if f.exists() else {}
        return {(sec, x.get("id")): x for sec in ("assumptions", "claims", "challenges", "author_questions")
                for x in L.get(sec) or [] if isinstance(x, dict)}

    def _changes(self, before: dict) -> list[dict]:
        """What a step added or changed in the ledger, briefly, for the activity feed."""
        out = []
        if not isinstance(before, dict):
            before = {}
        for (sec, iid), x in self._items().items():
            old = before.get((sec, iid))
            if old is None:
                change = "new"
            elif sec == "claims" and old.get("status") != x.get("status"):
                change = f"{old.get('status')} → {x.get('status')}"
            elif sec == "claims" and old.get("text") != x.get("text"):
                change = "narrowed"
            else:
                continue
            out.append({"sec": sec[:-1] if sec.endswith("s") else sec, "id": iid, "status": x.get("status")
                        or x.get("resolution") or x.get("priority"), "change": change,
                        "text": str(x.get("text") or x.get("argument") or x.get("question") or "")[:180]})
        return out

    def _save_usage(self):
        self.p.update(usage=self.usage.snapshot())

    def _ledger_text(self) -> str | None:
        f = self.p.k / "ledger.yaml"
        return f.read_text(encoding="utf-8") if f.exists() else None

    def _unit_crash(self, label: str, e: Exception, snap: str | None):
        """An internal error inside one part, group or check: record it, put the ledger back as it was before the
        unit started, and let the run go on with the next unit."""
        import traceback
        (self.p.root / "logs").mkdir(exist_ok=True)
        with open(self.p.root / "logs" / "crash.txt", "a", encoding="utf-8") as fh:
            fh.write(f"\n=== {now()} {label}\n{traceback.format_exc()}")
        if snap is not None:
            (self.p.k / "ledger.yaml").write_text(snap, encoding="utf-8")
        self.log("warn", f"{label}: skipped after an internal error ({type(e).__name__}: {str(e)[:120]}); "
                         "the run goes on (details in logs/crash.txt)")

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
            self._plan()
            for s in self.stages:
                if self.cancel.is_set():
                    break
                if s == "answer" and not self.p.state().get("questions_locked"):
                    self.log("warn", "The test questions are not locked yet. Review them in the 'Test it (optional)' tab, "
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
                    try:
                        story = stage_story(self.p, s)
                        if story:
                            self.p.event("result", story["text"], stage=s, numbers=story.get("numbers", {}))
                    except Exception:  # noqa: BLE001  (the story is a nicety; never fail a stage for it)
                        pass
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
                    self.log("info", "Paused: review the questions and gold answers in the 'Test it (optional)' tab, "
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

    def _json_card(self, adjudicate: bool = False) -> str:
        """The builder card cut to what a one-shot JSON call uses: statuses, rules, ids and item fields. The agent
        parts (tools, files, notes, how to write the file) and, outside Settle, the challenge and author-question
        fields are left out; they were repeated on every call and cost about 12K tokens a build."""
        card = self._lean_card("lean_builder.md").split("HOW TO WRITE:")[0]
        keep = []
        for para in card.split("\n\n"):
            if para.startswith(("You build a claim ledger", "Files:")):
                continue
            keep.append(para)
        card = "You build a claim ledger for one paper: YAML items that separate what is established from what " \
               "is only assumed.\n\n" + "\n\n".join(keep)
        if not adjudicate:
            card = "\n".join(ln for ln in card.splitlines()
                             if not ln.startswith(("- challenge:", "- author question:")))
        return card.strip()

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
        box = self._builder_box(write=[K])
        if self.lean:
            # Small models on short turns do not keep a read-then-record rhythm: left as free agents they re-read
            # page 1 and save nothing (live, 13 Nov 2026: 55 turns, 0 claims; then 19 turns on one code file, 0 claims).
            # So in lean mode the harness drives every step and the model answers one bounded request at a time.
            summary = "; ".join([self._lean_read_paper(box), self._lean_read_code(box), self._lean_checks(box)])
        else:
            summary = self._agent("extract", self._system("ledger-extractor.md", extra), task, box,
                                  int(self.options.get("max_turns", 90)), stage="extract")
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
            if self.lean:
                self._lean_fix(box, v, probs)
                continue
            fix = ("Mode: extract (fix). The ledger has problems. Fix every line below, re-run checks if needed, "
                   "and downgrade a status when its check cannot be made to pass.\n\nValidator:\n" + v[:3000] +
                   "\n\nEvidence audit:\n" + ("\n".join(probs[:30]) or "clean"))
            self._agent(f"extract-fix{attempt + 1}", self._system("ledger-extractor.md", extra), fix, box, 40,
                        lean_system=self._lean_card("lean_builder.md"))
        shutil.copy(self.p.k / "ledger.yaml", self.p.k / "ledger-v1.yaml")
        h = ledger_health(self.p)
        return (f"{h['claims']} claims, {h['assumptions']} assumptions, {h['checks_passed']}/{h['checks']} checks "
                f"passed, valid={h['valid']}. Frozen as ledger-v1.yaml. Agent: {summary[:200]}")

    def _lean_read_paper(self, box) -> str:
        """Lean extract, step 1, driven by the harness: one call per part of the paper. Each call sees the builder
        card, the ids already in the ledger and one part, and returns the NEW assumptions and claims that part
        states, which are merged with ledger_upsert. One repair call per part if the validator objects; a part that
        still fails is rolled back and logged. Progress is saved per part, so a paused run resumes mid-paper."""
        paper = (self.p.root / "source" / "paper.txt").read_text(encoding="utf-8", errors="replace")
        f = self.p.k / "ledger.yaml"
        prog_f = self.p.k / "_paper_pass.json"
        prog = json.loads(prog_f.read_text()) if prog_f.exists() else {"done": []}
        st = self.p.state()
        if not f.exists():
            title = st.get("title") or next((ln.strip() for ln in paper[:600].splitlines() if len(ln.strip()) > 12), st.get("name"))
            head = {"schema": "claim-ledger/v1",
                    "paper": {"title": title, "id": st.get("paper_url") or "uploaded PDF", "code": "source/code/",
                              "commit": st.get("commit"),
                              "extracted_by": f"{self.model} and others (Ledger Lab lean), {dt.date.today()}"},
                    "notation": {}, "assumptions": [], "claims": [], "challenges": [], "author_questions": [],
                    "transfer_card": {"mechanism": None, "inputs_contract": [], "invariants_to_preserve": [],
                                      "validity_gate": [], "expected_gain": None, "known_failure_regimes": [],
                                      "diagnostics": []}}
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(yaml.safe_dump(head, sort_keys=False, allow_unicode=True, width=120), encoding="utf-8")
        card = self._json_card()
        parts = paper_parts(paper)
        # a long paper gets fewer items per part, so the ledger stays near 25-60 claims (a 26-part paper gave 74
        # claims and 38 assumptions from the text alone at 6 per part: 21 Nov 2026)
        pc = max(2, min(6, round(48 / len(parts))))
        pa = max(1, min(6, round(22 / len(parts))))
        for i, (a, b) in enumerate(parts):
            if i in prog["done"]:
                continue
            _snap = self._ledger_text()
            try:
                L = yaml.safe_load(f.read_text(encoding="utf-8")) or {}
                ids = {k: [x.get("id") for x in L.get(k) or []] for k in ("assumptions", "claims")}
                have = "; ".join(f"{k}: {', '.join(v[-60:]) or 'none'}" for k, v in ids.items())
                ask = (f"Part {i + 1} of {len(parts)} of the paper (chars {a}-{b}). Ids already in the ledger: {have}.\n\n"
                       "Reply with ONLY a JSON object with two keys, \"assumptions\" and \"claims\", each a list of the NEW "
                       f"items this part states (at most {pa} assumptions and {pc} claims, the most important; "
                       "skip anything already listed, and skip references, "
                       "acknowledgements and boilerplate). Every item needs its required fields; source is "
                       "[{\"loc\": <section, page, equation or table>, \"quote\": <at most 20 words copied exactly>}]. "
                       "A claim that rests on an assumption lists it in depends_on (only ids that exist or that you add "
                       "here). transfer.portable is the string \"yes\", \"no\" or \"conjectured\". Status from what THIS "
                       "text shows: a theorem with a proof here is PROVEN, a statement with no support is ASSERTED, the "
                       "paper's own experiment is SHOWN. No MEASURED, DERIVED or CODE_FACT yet.\n\n"
                       f"--- paper chars {a}-{b} ---\n{paper[a:b]}")
                base = [{"role": "system", "content": card}, {"role": "user", "content": ask}]
                msgs = base
                backup = f.read_text(encoding="utf-8")
                note, got = "", {}
                box.default_loc = f"paper, characters {a}-{b}"
                before = self._items()
                for attempt in range(3):
                    try:
                        m = self.client.chat(msgs, label="extract", max_tokens=2500, effort="low", json_mode=True)
                    except (Cancelled, QuotaPaused):
                        raise
                    except GroqError as e:                       # e.g. a repair turn that grew too large: skip the part
                        note = f"Groq refused the request ({str(e)[:120]})"
                        break
                    self.think(m, f"paper part {i + 1}")
                    text = (m.get("content") or "").strip()
                    got = _json_obj(text)
                    # a repair turn is always base + the last reply (cut) + the feedback, so it never grows
                    if not got and m.get("_finish") == "length":
                        note = "the reply was cut off by the model's reply limit"
                        msgs = base + [{"role": "user", "content": "Your reply was cut off. Return at most 2 assumptions "
                                                                   "and 3 claims, the most important ones, with short "
                                                                   "quotes. JSON only."}]
                        continue
                    if not got:
                        note = "the reply was not a JSON object"
                        msgs = base + [{"role": "assistant", "content": text[:1500]},
                                       {"role": "user", "content": "That was not a JSON object. You have no tools here: do not "
                                                       "call any, everything you need is in the message above. Reply "
                                                       "with the JSON only."}]
                        continue
                    for sec in ("assumptions", "claims"):
                        items = [x for x in (got.get(sec) or []) if isinstance(x, dict) and x.get("id")]
                        if items:
                            box.call("ledger_upsert", {"section": sec, "items_yaml": yaml.safe_dump(items)})
                    v = validate(f)
                    if v.startswith("VALID"):
                        note = ""
                        break
                    note = "validator: " + v[:600]
                    f.write_text(backup, encoding="utf-8")       # roll back, then ask for a repair
                    msgs = base + [{"role": "assistant", "content": text[:1500]},
                                   {"role": "user", "content": f"The validator rejected these items:\n{v[:900]}\n\n"
                                                               "Return the corrected JSON object for the same items, JSON only."}]
                if note and got:
                    # keep every item that validates on its own; drop only the broken ones
                    kept = 0
                    for sec in ("assumptions", "claims"):
                        for it in [x for x in (got.get(sec) or []) if isinstance(x, dict) and x.get("id")]:
                            snap = f.read_text(encoding="utf-8")
                            box.call("ledger_upsert", {"section": sec, "items_yaml": yaml.safe_dump([it])})
                            if validate(f).startswith("VALID"):
                                kept += 1
                            else:
                                f.write_text(snap, encoding="utf-8")
                    self.log("warn", f"paper part {i + 1}/{len(parts)}: kept {kept} items that validate, dropped the rest "
                                     f"({note[:160]})")
                elif note:
                    f.write_text(backup, encoding="utf-8")
                    self.log("warn", f"paper part {i + 1}/{len(parts)} skipped: {note[:200]}")
                prog["done"].append(i)
                prog_f.write_text(json.dumps(prog))
                L = yaml.safe_load(f.read_text(encoding="utf-8")) or {}
                ch = self._changes(before)
                na, nc = len(L.get("assumptions") or []), len(L.get("claims") or [])
                n_a, n_c = sum(1 for x in ch if x["sec"] == "assumption"), sum(1 for x in ch if x["sec"] == "claim")
                self.step("extract", "paper", f"paper part {i + 1}/{len(parts)} read: "
                          + (f"{_n(n_a, 'assumption')} and {_n(n_c, 'claim')} added" if ch else "nothing new")
                          + f" (ledger: {na} assumptions, {nc} claims)", i + 1, len(parts), ch,
                          claims=nc, assumptions=na, where=f"characters {a:,}-{b:,}")
                self._save_usage()
            except (Cancelled, QuotaPaused, GroqError, RequestTooLarge):
                raise
            except Exception as e:  # noqa: BLE001
                self._unit_crash(f"paper part {i + 1}/{len(parts)}", e, _snap)
                prog["done"].append(i)
                prog_f.write_text(json.dumps(prog))
        L = yaml.safe_load(f.read_text(encoding="utf-8")) or {}
        return f"{len(L.get('claims') or [])} claims and {len(L.get('assumptions') or [])} assumptions from the text"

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
        if self.lean:
            summary = self._lean_adversary()
        else:
            summary = self._agent("challenge", self._system("ledger-adversary.md"), task, box,
                                  int(self.options.get("max_turns", 90)),
                                  lean_system=self._lean_card("lean_adversary.md"), stage="challenge")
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
        if self.lean:
            summary = self._lean_adjudicate(box)
        else:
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

    # ---- lean (free plan) passes driven by the harness ----------------------------------
    def _json_call(self, base: list[dict], label: str, max_tokens: int = 2500, attempts: int = 3) -> dict:
        """One JSON-object reply. A retry is base + the last reply (cut) + a short correction, so it never grows."""
        msgs = base
        for _ in range(attempts):
            try:
                m = self.client.chat(msgs, label=label, max_tokens=max_tokens, effort="low", json_mode=True)
            except (Cancelled, QuotaPaused):
                raise
            except GroqError as e:
                self.log("warn", f"{label}: Groq refused a request ({str(e)[:120]})")
                return {"_failed": "Groq refused the request"}
            self.think(m, label)
            text = (m.get("content") or "").strip()
            got = _json_obj(text)
            if got:
                return got
            if m.get("_finish") == "length":
                msgs = base + [{"role": "user", "content": "Your reply was cut off. Return fewer and shorter items, "
                                                           "the most important ones. JSON only."}]
                continue
            # what came back, so a lost unit can be diagnosed (22 Nov 2026: an Attack group lost with budget left)
            self.log("debug", f"{label}: {m.get('_model')} reply was not JSON (finish {m.get('_finish')}, "
                              f"{len(text)} chars): {text[:160]!r}")
            msgs = base + [{"role": "assistant", "content": text[:1200]},
                           {"role": "user", "content": "That was not a JSON object. You have no tools here: do not "
                                                       "call any, everything you need is in the message above. Reply "
                                                       "with the JSON only."}]
        # (21 Nov 2026: with gpt-oss out for the day, qwen's 800-token replies were cut off on every Attack group,
        # and each group was reported as "nothing broke")
        why = "the replies were cut off by the model's reply limit" if m.get("_finish") == "length" \
            else "the replies were not JSON"
        self.log("warn", f"{label}: no usable reply after {attempts} tries ({why})")
        return {"_failed": why}

    def _merge(self, box, got: dict, sections, label: str, repair: bool = True) -> int:
        """Upsert the returned items; if the ledger then fails validation, keep only the items that validate on
        their own. Returns how many items were kept."""
        f = self.p.k / "ledger.yaml"
        backup = f.read_text(encoding="utf-8")
        todo = [(sec, [x for x in (got.get(sec) or []) if isinstance(x, dict) and x.get("id")]) for sec in sections]
        n = sum(len(v) for _, v in todo)
        for sec, items in todo:
            if items:
                box.call("ledger_upsert", {"section": sec, "items_yaml": yaml.safe_dump(items)})
        v = validate(f)
        if v.startswith("VALID"):
            return n
        f.write_text(backup, encoding="utf-8")
        if repair:
            fixed = self._json_call([{"role": "user", "content":
                                      "These ledger items were rejected by the validator:\n" + v[:1200]
                                      + "\n\nItems:\n" + json.dumps({sec: items for sec, items in todo if items},
                                                                       ensure_ascii=False)[:4500]
                                      + "\n\nReturn the corrected items as ONLY a JSON object with the same keys and "
                                        "ids. Every id named in depends_on, challenges, target, blocks or "
                                        "author_question must exist in the ledger or be among these items."}], label)
            if fixed and not fixed.get("_failed"):
                return self._merge(box, fixed, sections, label, repair=False)
        kept = 0
        for sec, items in todo:
            for it in items:
                before = f.read_text(encoding="utf-8")
                box.call("ledger_upsert", {"section": sec, "items_yaml": yaml.safe_dump([it])})
                if validate(f).startswith("VALID"):
                    kept += 1
                else:
                    f.write_text(before, encoding="utf-8")
        if kept < n:
            first = next((ln for ln in v.splitlines()[1:] if ln.strip()), "")[:160]
            self.log("warn", f"{label}: kept {kept} of {n} items; {n - kept} did not validate ({first})")
        return kept

    def _snippets(self, items: list[dict], paper: str, per: int = 900) -> str:
        """The paper text around each item's quoted source, so a pass can check the wording against the paper."""
        out = []
        low = paper.lower()
        for it in items:
            for src in (it.get("source") or [])[:1]:
                q = str((src or {}).get("quote") or "").strip().lower()[:50] if isinstance(src, dict) else ""
                pos = low.find(q) if len(q) > 12 else -1
                if pos >= 0:
                    out.append(f"[{it.get('id')}] ...{paper[max(0, pos - per // 3):pos + 2 * per // 3]}...")
        return "\n\n".join(out)

    def _proofs(self, items: list[dict], paper: str, per: int = 450, limit: int = 1800) -> str:
        """Which results the paper proves (its "Proof of ..." headings), and the start of the proof of every result
        these items name. (22 Nov 2026: with only the text around a claim's quote, Attack and Settle downgraded
        PPI's appendix propositions for "no proof", though the paper proves them in the appendix.)"""
        heads = {}
        for m in _PROOF_HEAD.finditer(paper):
            heads.setdefault(_label(m.group(1), m.group(2)), m.end())
        if not heads:
            return ""
        out = ["The paper has proofs headed: " + ", ".join(f"Proof of {k}" for k in heads)[:700]]
        named = []
        for it in items:
            txt = " ".join([str(it.get("text") or "")] + [str((s or {}).get("loc") or "") + " " + str((s or {}).get("quote") or "")
                                                     for s in (it.get("source") or []) if isinstance(s, dict)])
            for m in _RESULT_REF.finditer(txt):
                lab = _label(m.group(1), m.group(2))
                if lab in heads and lab not in named:
                    named.append(lab)
        for lab in named:
            out.append(f"[Proof of {lab}] {paper[heads[lab]:heads[lab] + per].strip()} ...")
        return "\n\n".join(out)[:limit]

    def _checks_digest(self, limit: int = 2500) -> str:
        lines = []
        for fp in sorted((self.p.k / "checks").glob("*.jsonl")) if (self.p.k / "checks").exists() else []:
            lines += [ln[:300] for ln in fp.read_text(encoding="utf-8", errors="replace").splitlines()[:10]]
        return "\n".join(lines)[:limit] or "(no checks were run)"

    def _claims_index(self, limit: int = 3000, width: int = 90) -> str:
        L = yaml.safe_load((self.p.k / "ledger.yaml").read_text(encoding="utf-8")) or {}
        return "\n".join(f"{c.get('id')} [{c.get('status')}]: {str(c.get('text'))[:width]}"
                         for c in L.get("claims") or [])[:limit]

    def _lean_read_code(self, box) -> str:
        """Lean extract, step 2: one call per part of each code file (with line numbers), returning CODE_FACT
        claims cited by file:line and paper-vs-code divergences."""
        code = self.p.root / "source" / "code"
        files = sorted(code.rglob("*.py"), key=lambda f: f.name) if code.exists() else []
        support = [f for f in files if _support(f.relative_to(code).as_posix())]
        if support and len(support) < len(files):
            files = [f for f in files if f not in support]
            self.log("info", f"code pass: leaving out {len(support)} test, docs and setup file"
                             f"{'s' if len(support) > 1 else ''}")
        plots = [f for f in files if _plotting(f)]
        if plots and len(plots) < len(files):
            # figure scripts restate the experiments and cost several calls; the check script and the code map
            # still see them
            files = [f for f in files if f not in plots]
            self.log("info", f"code pass: skipping {len(plots)} plotting file{'s' if len(plots) > 1 else ''} "
                             f"({', '.join(f.name for f in plots)})")
        if not files:
            return "no code"
        prog_f = self.p.k / "_code_pass.json"
        prog = json.loads(prog_f.read_text()) if prog_f.exists() else {"done": []}
        card = self._json_card()
        parts = []
        for fp in files:
            rel = fp.relative_to(code).as_posix()
            lines = fp.read_text(encoding="utf-8", errors="replace").splitlines()
            cur, start, size = [], 1, 0
            for n, ln in enumerate(lines, 1):
                cur.append(f"L{n}: {ln}")
                size += len(ln) + 6
                if size > 6400:
                    parts.append((rel, start, n, "\n".join(cur)))
                    cur, start, size = [], n + 1, 0
            if cur and parts and parts[-1][0] == rel and size < 1500:
                r, a0, _, t0 = parts[-1]                      # fold a short tail into the file's last part
                parts[-1] = (r, a0, len(lines), t0 + "\n" + "\n".join(cur))
            elif cur:
                parts.append((rel, start, len(lines), "\n".join(cur)))
        if len(parts) > CODE_PARTS_MAX:
            # large code: the start of every file first (imports, main functions), then second parts, and so on
            byf: dict[str, list] = {}
            for pt in parts:
                byf.setdefault(pt[0], []).append(pt)
            rr, k = [], 0
            while len(rr) < len(parts):
                rr += [v[k] for v in byf.values() if k < len(v)]
                k += 1
            keep = set(map(id, rr[:CODE_PARTS_MAX]))
            self.log("info", f"code pass: {len(parts)} parts of code; reading {CODE_PARTS_MAX}, the start of every "
                             "file first")
            parts = [pt for pt in parts if id(pt) in keep]
        kept = failed = 0
        L0 = yaml.safe_load((self.p.k / "ledger.yaml").read_text(encoding="utf-8")) or {}
        budget = max(12, 60 - len(L0.get("claims") or []))   # the extractor aims at 25-60 claims in all
        for i, (rel, a, b, text) in enumerate(parts):
            key = f"{rel}:{a}"
            if key in prog["done"]:
                continue
            if prog.get("kept", 0) >= budget:
                self.step("extract", "code", f"claim budget reached ({budget} code facts); the remaining "
                          f"{len(parts) - i} code parts are not read", len(parts), len(parts))
                break
            _snap = self._ledger_text()
            try:
                left = len([1 for r, aa, _, _ in parts[i:] if f"{r}:{aa}" not in prog["done"]])
                per = max(1, min(3, round((budget - prog.get("kept", 0)) / max(1, left))))
                ask = (f"Code part {i + 1} of {len(parts)}: source/code/{rel} lines {a}-{b}. The ledger's claims so far:\n"
                       f"{self._claims_index(1500, 70)}\n\nReply with ONLY a JSON object {{\"claims\": [...]}} holding 0-{per} NEW "
                       "claims about what this code really does that a user of the method needs (defaults, formulas, "
                       "parameters, data generation, what a function returns; the most important first): status CODE_FACT, kind design or computational, source [{\"loc\": "
                       f"\"{rel}:L<a>-L<b>\", \"quote\": \"<= 20 words of the code\"}}], evidence [{{\"type\": \"code\", "
                       f"\"ref\": \"{rel}:L<a>-L<b>\"}}]. Where the code disagrees with a paper claim above, add a claim "
                       "with id ending -CODE that states what the code does and names the paper claim in its text. "
                       "Skip trivial plumbing (imports, argument parsing, plotting style).\n\n"
                       f"--- source/code/{rel} ---\n{text}")
                before = self._items()
                box.default_loc = f"{rel}:L{a}-L{b}"
                got = self._json_call([{"role": "system", "content": card}, {"role": "user", "content": ask}], "extract")
                if got.get("_failed"):
                    failed += 1
                    self.step("extract", "code", f"code part {i + 1}/{len(parts)} ({rel}) not read: {got['_failed']}; "
                              "running the build again reads it", i + 1, len(parts))
                    continue
                got["claims"] = (got.get("claims") or [])[:per]
                n_kept = self._merge(box, got, ("claims",), "code pass")
                kept += n_kept
                prog["kept"] = prog.get("kept", 0) + n_kept
                prog["done"].append(key)
                prog_f.write_text(json.dumps(prog))
                ch = self._changes(before)
                nc = len((yaml.safe_load((self.p.k / "ledger.yaml").read_text(encoding="utf-8")) or {}).get("claims") or [])
                self.step("extract", "code", f"code part {i + 1}/{len(parts)} ({rel} L{a}-L{b}) read: "
                          + (f"{_n(len(ch), 'code fact')} added" if ch else "nothing new"), i + 1, len(parts), ch,
                          claims=nc, where=f"{rel} lines {a}-{b}")
                self._save_usage()
            except (Cancelled, QuotaPaused, GroqError, RequestTooLarge):
                raise
            except Exception as e:  # noqa: BLE001
                self._unit_crash(f"code part {i + 1}/{len(parts)}", e, _snap)
                prog["done"].append(f"{rel}:{a}")
                prog_f.write_text(json.dumps(prog))
        return f"{kept} code claims from {len(files)} files" + (f" ({failed} parts not read)" if failed else "")

    def _lean_checks(self, box) -> str:
        """Lean extract, step 3: one call writes a short check script that imports the authors' functions; the
        harness runs it (two repairs at most), and passing checks are cited on their claims, which become MEASURED
        when they were only SHOWN or ASSERTED. A failed check changes no status; it is logged."""
        code = self.p.root / "source" / "code"
        if not code.exists() or not any(code.rglob("*.py")):
            return "no checks (no code)"
        res_rel = f"{K}/checks/lean_checks_results.jsonl"
        script_rel = f"{K}/checks/lean_checks.py"
        if not (self.p.root / res_rel).exists():
            missing = self._prepare_deps(code)
            if missing:
                self.log("warn", f"checks skipped: the authors' code needs {', '.join(missing)}, which could not be "
                                 f"installed here. Install with: pip install {' '.join(missing)} , then run the build "
                                 "again; the paper and code are still read and attacked.")
                self.step("extract", "checks", f"checks skipped: the code needs {', '.join(missing)}", 1, 1)
                return f"no checks (missing {', '.join(missing)})"
            sigs, where = [], {}
            for fp in sorted(code.rglob("*.py")):
                if _plotting(fp) or _support(fp.relative_to(code).as_posix()):
                    continue                                  # figure, test and docs helpers are not what a check calls
                mod = _module_name(code, fp)
                src = fp.read_text(encoding="utf-8", errors="replace").splitlines()
                for n, ln in enumerate(src, 1):
                    if ln.startswith(("def ", "class ")) or ln.startswith("    def "):
                        head = ln.strip()
                        if head.startswith("def ") and not head.rstrip().endswith(":"):
                            # a signature over several lines: join it, so the script sees every argument
                            for more in src[n:n + 25]:
                                head += " " + more.strip()
                                if more.rstrip().endswith(":"):
                                    break
                            head = re.sub(r"\(\s+", "(", re.sub(r"\s+\)", ")", re.sub(r",\s*\)", ")", head)))
                        sig = f"{mod}:L{n}: {head[:260]}"
                        # what it returns, so the script does not guess shapes (a check expected an intercept
                        # the code does not return: 21 Nov 2026, 0 of 3 checks passed)
                        ind = len(ln) - len(ln.lstrip())
                        for body in src[n:n + 80]:
                            if body.strip() and len(body) - len(body.lstrip()) <= ind and not body.lstrip().startswith(")"):
                                break
                            if body.strip().startswith("return "):
                                sig += f"  -> {body.strip()[7:90]}"
                                break
                        if ln.startswith("class "):                 # a result class: its fields give the shapes
                            fields = [b.strip()[:60] for b in src[n:n + 14]
                                      if re.match(r"^\s{4}\w+\s*:\s*\S", b) and "def " not in b][:8]
                            sig += f"  fields: {'; '.join(fields)}" if fields else ""
                        sigs.append(sig)
                        nm = re.match(r"(?:def|class)\s+(\w+)", head)
                        if nm and ind == 0:
                            where.setdefault(nm.group(1), mod)
            # public functions first: the private helpers would otherwise fill the space
            sigs.sort(key=lambda x: (": def _" in x or ":     def _" in x or ": class _" in x))
            tmpl = (SKILL_DIR / "templates" / "check_template.py").read_text(encoding="utf-8")
            L = yaml.safe_load((self.p.k / "ledger.yaml").read_text(encoding="utf-8")) or {}
            central = [c for c in L.get("claims") or [] if c.get("kind") in ("theorem", "empirical", "computational")
                       and c.get("status") in ("PROVEN", "SHOWN", "ASSERTED", "CODE_FACT")][:10]
            menu = "\n".join(f"{c['id']} [{c.get('status')}]: {str(c.get('text'))[:160]}" for c in central)
            # functions the claims (or their code citations) name come first, then public ones; and a package that
            # re-exports everything is said to (a check imported ppi_mean_ci from the wrong module: 21 Nov 2026)
            cited = menu + " " + " ".join(str(s_.get("loc")) for c in L.get("claims") or [] for s_ in c.get("source") or []
                                          if isinstance(s_, dict))
            def _rank(x):
                nm = re.search(r":L\d+: (?:def|class) (\w+)", x)
                named = bool(nm) and re.search(r"\b" + re.escape(nm.group(1)) + r"\b", cited) is not None
                return (not named, ": def _" in x or ":     def _" in x or ": class _" in x)
            sigs.sort(key=_rank)
            for pkg in _top_packages(code):
                init = next((b / pkg / "__init__.py" for b in (code, code / "src") if (b / pkg / "__init__.py").exists()), None)
                if init and "import *" in init.read_text(encoding="utf-8", errors="replace"):
                    sigs.insert(0, f"(`from {pkg} import <name>` works for every public function of {pkg} below)")
            tmpl = re.sub(r'^""".*?"""\s*', "", tmpl, flags=re.S)   # the docstring only costs tokens
            # numpy arrays in a result broke the template's default=float (numpy 2 refuses float() of an array):
            # every check of ppi_py failed in emit() on 21 Nov 2026. The prompt's copy converts them to lists.
            tmpl = tmpl.replace("default=float", 'default=lambda o: o.tolist() if hasattr(o, "tolist") else str(o)')
            base = [{"role": "user", "content":
                     "Write ONE short Python check script for these ledger claims, following the template: import the "
                     "authors' functions from source/code (already on sys.path), never copy them; at most 3 checks and "
                     "at most 70 lines, each check printing one JSON line with emit(); small sizes and few repetitions "
                     "so it runs in under 60 seconds; fix random seeds. Call functions exactly as their signatures "
                     "below say: an argument typed np.ndarray is a numpy array of the right shape (a mean vector "
                     "np.zeros(d), a covariance np.eye(d)), never a plain number. Functions often return arrays even for one value: turn a result into a number with np.ravel(x)[0].item(), never float(x) (numpy 2 refuses float() of an array that is not 0-d). "
                     "Each check tests what its claim says (a sign, an inequality, a limit, a number the paper "
                     "reports), on inputs that meet the claim's own assumptions: take any target or population "
                     "moments from the data the check generates, never invent them. Never guess a return value, a "
                     "default or a name string the claim does not state; compare names case-insensitively. Reply with ONLY the script in one ```python code block.\n\n# Claims\n" + menu[:2400]
                     + "\n\n# Functions in the code (each line starts with the module: `from <module> import <name>`; "
                     "-> what each returns)\n" + "\n".join(sigs)[:4600] + "\n\n# Template\n" + tmpl[:1600]}]
            msgs, out, best = base, "", None
            self.step("extract", "checks", f"writing a check script for {len(central)} central claims that calls "
                      "the authors' functions", 0, 1)
            for attempt in range(3):
                try:
                    m = self.client.chat(msgs, label="extract", max_tokens=4000, effort="low")
                    self.think(m, "check script")
                except (Cancelled, QuotaPaused):
                    raise
                except GroqError as e:
                    self.log("warn", f"checks: Groq refused ({str(e)[:120]})")
                    break
                text = m.get("content") or ""
                blk = re.search(r"```(?:python)?\s*\n(.*?)(?:```|$)", text, re.S)
                script = (blk.group(1) if blk else text).strip()
                complete = bool(blk) and text.rstrip().endswith("```")
                try:
                    compile(script, "lean_checks.py", "exec")
                    why = "" if complete or script else "The script was cut off."
                except SyntaxError as e:
                    why = f"The script does not parse ({e.msg}, line {e.lineno}); it was probably cut off."
                if why:
                    msgs = base + [{"role": "user", "content": why + " Write a SHORTER script: at most 2 checks, at "
                                                                  "most 50 lines, in one ```python block."}]
                    continue
                (self.p.root / script_rel).parent.mkdir(parents=True, exist_ok=True)
                (self.p.root / script_rel).write_text(script, encoding="utf-8")
                out = box.call("run_python", {"path": script_rel, "save_stdout_to": res_rel})
                lines = [x for x in (self.p.root / res_rel).read_text(encoding="utf-8", errors="replace").splitlines()
                         if x.strip().startswith("{")] if (self.p.root / res_rel).exists() else []
                crashed = [x for x in lines if '"error"' in x]
                if lines and (not crashed or attempt == 2):
                    break
                if lines:                                     # keep this run's results until a better one replaces them
                    best = (script, (self.p.root / res_rel).read_text(encoding="utf-8"))
                (self.p.root / res_rel).unlink(missing_ok=True)
                why = ("These checks crashed:\n" + "\n".join(crashed)[:1200]
                       + ("\nThey all fail the same way: usually an argument of the wrong type or shape (a number "
                          "where the signature says np.ndarray, or a vector where it wants a matrix)."
                          if len(crashed) > 1 and len({c.split('"error"')[-1][:80] for c in crashed}) == 1 else "")) \
                    if lines else \
                    ("Running it printed no check lines. Output:\n" + out[-1200:])
                if "0-dimensional arrays" in out + "\n".join(crashed):     # numpy 2 (PPI, 22 Nov 2026)
                    why += ("\nA function returned an array where the script expected one number: write "
                            "np.ravel(x)[0].item() instead of float(x), and unpack (lo, hi) = map(lambda v: "
                            "np.ravel(v)[0].item(), ci).")
                hint = [f"{nm} is defined in module {where[nm]}." for nm in
                        dict.fromkeys(re.findall(r"cannot import name '(\w+)'", out + "\n".join(crashed))) if nm in where]
                why += ("\n" + " ".join(hint)) if hint else ""
                msgs = base + [{"role": "assistant", "content": "```python\n" + script[:2500] + "\n```"},
                               {"role": "user", "content": why + "\n\nFix the calls (read the function signatures "
                                                           "above). Reply with the whole script in one ```python block."}]
            if not (self.p.root / res_rel).exists() and best:
                (self.p.root / script_rel).write_text(best[0], encoding="utf-8")     # fall back to the best run
                (self.p.root / res_rel).write_text(best[1], encoding="utf-8")
            if not (self.p.root / res_rel).exists():
                self.log("warn", "checks: no working check script; the ledger has no MEASURED claims")
                return "no checks ran"
        res = check_results(self.p.k)
        L = yaml.safe_load((self.p.k / "ledger.yaml").read_text(encoding="utf-8")) or {}
        byid = {c.get("id"): c for c in L.get("claims") or []}
        changed = []
        for cid_check, r in res.items():
            for cid in r["claims"]:
                c = byid.get(cid)
                if not c or not r["pass"]:
                    continue
                ev = c.setdefault("evidence", []) or []
                if not any(e.get("ref") == cid_check for e in ev if isinstance(e, dict)):
                    ev.append({"type": "check", "ref": cid_check, "note": f"passed ({r['file']})"})
                    c["evidence"] = ev
                if c.get("status") in ("SHOWN", "ASSERTED"):
                    c["status"] = "MEASURED"
                changed.append(c)
        if changed:
            self._merge(box, {"claims": list({c["id"]: c for c in changed}.values())}, ("claims",), "checks")
        crashed = [k for k, r in res.items() if not r["pass"] and _crashed(r)]
        failed = [k for k, r in res.items() if not r["pass"] and k not in crashed]
        if failed:
            self.log("warn", f"checks that failed (no status changed): {', '.join(failed[:8])}")
        if crashed:
            self.log("warn", f"checks that crashed before testing anything (no status changed): "
                             f"{', '.join(crashed[:8])}. A crash says nothing about the claim it meant to test")
        self.step("extract", "checks", f"ran the checks: {sum(r['pass'] for r in res.values())} of {len(res)} passed"
                  + (f", {len(crashed)} crashed" if crashed else ""),
                  1, 1, [{"sec": "check", "id": k, "status": "passed" if r["pass"] else "crashed" if _crashed(r) else "failed",
                          "change": "passed" if r["pass"] else "crashed" if _crashed(r) else "failed",
                          "text": ("supports " + ", ".join(r["claims"])) if r["claims"] else ""}
                         for k, r in res.items()])
        nc = sum(1 for r in res.values() if _crashed(r))
        return f"{sum(r['pass'] for r in res.values())}/{len(res)} checks passed" + (f" ({nc} crashed)" if nc else "")

    def _prepare_deps(self, code: Path) -> list[str]:
        """Make the authors' package importable for the checks. Dependencies the code declares (requirements,
        setup.py, pyproject) that this Python lacks are installed into workspaces/_deps/<hash>, shared by projects
        and used only by the check scripts. Only prebuilt wheels are installed, so no package code runs at install
        time; very large frameworks are not installed. Returns the modules still missing, if the import fails."""
        pkgs = _top_packages(code)
        if not pkgs:
            return []
        missing = [d for d in _declared_deps(code) if not _importable(_dist_module(d))]
        heavy = [d for d in missing if _dist_module(d) in HEAVY_DEPS]
        todo = [d for d in missing if d not in heavy]
        deps_dir = None
        if todo:
            deps_dir = WORKSPACES / "_deps" / hashlib.sha256(" ".join(sorted(todo)).encode()).hexdigest()[:10]
            if not (deps_dir / ".done").exists():
                self.step("extract", "checks", f"installing what the authors' code needs: {', '.join(todo)}", 0, 1)
                deps_dir.mkdir(parents=True, exist_ok=True)
                cons = deps_dir / "constraints.txt"
                frz = subprocess.run([sys.executable, "-m", "pip", "freeze", "--disable-pip-version-check"],
                                     capture_output=True, text=True, timeout=120)
                cons.write_text("\n".join(ln for ln in frz.stdout.splitlines() if "==" in ln) + "\n", encoding="utf-8")
                r = subprocess.run([sys.executable, "-m", "pip", "install", "--target", str(deps_dir),
                                    "--only-binary=:all:", "--disable-pip-version-check", "--no-input", "--quiet",
                                    "-c", str(cons), *todo], capture_output=True, text=True, timeout=900)
                if r.returncode == 0:
                    _prune_duplicates(deps_dir)
                    (deps_dir / ".done").write_text(now(), encoding="utf-8")
                    self.log("info", f"installed for the checks: {', '.join(todo)} (in workspaces/_deps)")
                else:
                    self.log("warn", f"could not install {', '.join(todo)}: {(r.stderr or r.stdout).strip()[-300:]}")
            (self.p.root / ".deps_path").write_text(str(deps_dir), encoding="utf-8")
        # does the package import now? (same environment as the check scripts)
        env = dict(scrub(dict(os.environ)), PYTHONPATH=os.pathsep.join(
            [str(code)] + ([str(code / "src")] if (code / "src").is_dir() else [])
            + ([str(deps_dir)] if deps_dir and (deps_dir / ".done").exists() else [])))
        miss = []
        for pkg in pkgs[:3]:
            r = subprocess.run([sys.executable, "-c", f"import {pkg}"], cwd=self.p.root, env=env, capture_output=True,
                               text=True, timeout=180)
            m = re.search(r"No module named '([\w.]+)'", r.stderr or "")
            if m and m.group(1).split(".")[0] not in pkgs:
                miss.append(m.group(1).split(".")[0])
        return sorted(set(miss))

    def _lean_fix(self, box, v: str, probs: list[str]):
        """Lean fix round: MEASURED/DERIVED without a passing check fall back to ASSERTED; anything the validator
        still rejects goes to one repair call for the items it names."""
        f = self.p.k / "ledger.yaml"
        L = yaml.safe_load(f.read_text(encoding="utf-8")) or {}
        bad = {re.match(r"(\S+) is ", x).group(1) for x in probs if re.match(r"(\S+) is ", x)}
        fixed = []
        for c in L.get("claims") or []:
            if c.get("id") in bad:
                c["status"] = "ASSERTED"
                fixed.append(c)
        if fixed:
            self._merge(box, {"claims": fixed}, ("claims",), "fix")
            self.log("info", f"fix: {len(fixed)} claims without a passing check set back to ASSERTED")
        v = validate(f)
        if v.startswith("VALID"):
            return
        L = yaml.safe_load(f.read_text(encoding="utf-8")) or {}
        named = []
        for sec, idx in re.findall(r"\['(\w+)', (\d+)", v):
            items = L.get(sec) or []
            if int(idx) < len(items):
                named.append((sec, items[int(idx)]))
        for sec, it in named[:6]:
            got = self._json_call([{"role": "user", "content":
                                    f"This ledger item fails validation:\n{v[:1200]}\n\nItem ({sec}):\n"
                                    + json.dumps(it, ensure_ascii=False)[:2500]
                                    + "\n\nReply with ONLY a JSON object {\"item\": <the corrected item, same id>}."}],
                                  "fix")
            if isinstance(got.get("item"), dict) and got["item"].get("id") == it.get("id"):
                self._merge(box, {sec: [got["item"]]}, (sec,), "fix")

    def _lean_adversary(self) -> str:
        """Lean adversary, driven by the harness: one call per group of claims, each seeing the claims, the paper
        text around their quotes and the check results, returning challenges, missed items and verified ids. The
        lean adversary does not run new scripts; it sees the extractor's check output instead."""
        L = yaml.safe_load((self.p.k / "ledger.yaml").read_text(encoding="utf-8")) or {}
        paper = (self.p.root / "source" / "paper.txt").read_text(encoding="utf-8", errors="replace")
        claims = L.get("claims") or []
        prog_f = self.p.k / "_adversary_pass.json"
        prog = json.loads(prog_f.read_text()) if prog_f.exists() else {
            "done": [], "new_challenges": [], "missed_items": [], "verified_ok": []}
        card = self._lean_card("lean_adversary.md").split("Write output/knowledge/adversary-round1.json")[0]
        attacks = ["evidence_gap", "scope_overreach", "paper_code_divergence", "internal_inconsistency",
                   "numerical_mismatch", "unstated_dependency", "reproducibility", "underspecified"]
        asm = "; ".join(f"{a.get('id')}: {str(a.get('text'))[:80]}" for a in (L.get("assumptions") or []))[:1400]
        checks = self._checks_digest(1500)
        groups = [claims[i:i + 6] for i in range(0, len(claims), 6)]
        failed = 0
        for gi, grp in enumerate(groups):
            if gi in prog["done"]:
                continue
            _snap = self._ledger_text()
            try:
                ids = [c.get("id") for c in grp]
                ask = (f"Claims group {gi + 1} of {len(groups)}. Attack each claim below. Reply with ONLY a JSON object: "
                       '{"new_challenges": [{"id": "XA-<FAMILY>-<name>", "target": "<claim id>", "attack": "<one of: '
                       + ", ".join(attacks) + '>", "argument": "concrete, from the text below", "evidence": [{"type": '
                       '"proof|figure|table|code|check", "ref": "...", "note": "..."}]}], "missed_items": [{"kind": '
                       '"claim|assumption", "text": "...", "source": "...", "proposed_status": "..."}], "verified_ok": '
                       '["<ids you attacked and could not break>"]}. At most 2 challenges, your strongest; no challenge '
                       f"without a concrete argument. You have no tools in this step (no files, no shell): everything you need "
                       "is below. Two rules: a claim the paper proves (see the proof headings below) is not an evidence gap because its proof is not in the excerpt; and the check results are short scripts a model wrote and ran once with one seed, so a failed check is a lead to name, never on its own a reason to doubt a proved result.\n\nAssumptions in the ledger: {asm}\n\nCheck results:\n{checks}\n\n# Claims\n"
                       + _compact_claims(grp)[:3600]
                       + "\n\n# Paper text around their quotes\n" + self._snippets(grp, paper, 500)[:3000]
                       + "\n\n# Proofs in the paper\n" + (self._proofs(grp, paper) or "(no proof headings found)"))
                got = self._json_call([{"role": "system", "content": card}, {"role": "user", "content": ask}],
                                      label="challenge")
                if got.get("_failed"):
                    failed += 1
                    self.step("challenge", "attack", f"group {gi + 1}/{len(groups)} not attacked: {got['_failed']}; "
                              "running Attack again finishes it", gi + 1, len(groups),
                              challenges=len(prog["new_challenges"]), verified=len(prog["verified_ok"]))
                    continue
                seen = {c["id"] for c in prog["new_challenges"]}
                n_before = len(prog["new_challenges"])
                for c in (got.get("new_challenges") or [])[:2]:
                    if isinstance(c, dict) and c.get("target") in ids and c.get("attack") in attacks and c.get("argument"):
                        cid = str(c.get("id") or "")
                        if not cid.startswith("XA-") or cid in seen:
                            cid = f"XA-{str(c['target']).replace('C-', '', 1)}-{len(seen) + 1}"
                        c["id"] = cid
                        seen.add(cid)
                        prog["new_challenges"].append(c)
                prog["missed_items"] += [m for m in got.get("missed_items") or [] if isinstance(m, dict)][:3]
                prog["verified_ok"] += [v for v in got.get("verified_ok") or [] if v in ids]
                prog["done"].append(gi)
                prog_f.write_text(json.dumps(prog, indent=2, ensure_ascii=False), encoding="utf-8")
                new = prog["new_challenges"][n_before:]
                self.step("challenge", "attack", f"group {gi + 1}/{len(groups)} attacked: "
                          + (f"{len(new)} challenge{'s' if len(new) != 1 else ''} raised" if new else "nothing broke")
                          + f" ({len(prog['new_challenges'])} so far)", gi + 1, len(groups),
                          [{"sec": "challenge", "id": c["id"], "status": c.get("attack"), "change": "new",
                            "target": c.get("target"), "text": str(c.get("argument"))[:180]} for c in new],
                          challenges=len(prog["new_challenges"]), verified=len(prog["verified_ok"]))
                self._save_usage()
            except (Cancelled, QuotaPaused, GroqError, RequestTooLarge):
                raise
            except Exception as e:  # noqa: BLE001
                self._unit_crash(f"group {gi + 1}/{len(groups)}", e, _snap)
                prog["done"].append(gi)
                prog_f.write_text(json.dumps(prog))
        out = {k: prog[k] for k in ("new_challenges", "missed_items", "verified_ok")}
        out["disputed_resolutions"], out["author_question_audit"] = [], []
        (self.p.k / "adversary-round1.json").write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
        if failed:
            self.log("warn", f"Attack: {failed} of {len(groups)} claim groups got no usable reply (usually today's "
                             "budget on the larger models is used up). Run Attack again later to finish them.")
        return f"lean adversary over {len(groups)} claim groups" + (f", {failed} not attacked" if failed else "")

    def _lean_adjudicate(self, box) -> str:
        """Lean adjudication, driven by the harness: one call per group of challenges (with the target claims and
        the paper text around them) returns the settled challenges, changed claims and author questions, merged
        with validation; then one call turns the adversary's missed items into ledger items where the text holds."""
        d = json.loads((self.p.k / "adversary-round1.json").read_text(encoding="utf-8"))
        paper = (self.p.root / "source" / "paper.txt").read_text(encoding="utf-8", errors="replace")
        card = self._json_card(adjudicate=True)
        prog_f = self.p.k / "_adjudicate_pass.json"
        prog = json.loads(prog_f.read_text()) if prog_f.exists() else {"done": [], "missed": False}
        chs = d.get("new_challenges") or []
        groups = [chs[i:i + 4] for i in range(0, len(chs), 4)]
        kept = failed = 0
        for gi, grp in enumerate(groups):
            if gi in prog["done"]:
                continue
            _snap = self._ledger_text()
            try:
                L = yaml.safe_load((self.p.k / "ledger.yaml").read_text(encoding="utf-8")) or {}
                byid = {c.get("id"): c for c in L.get("claims") or []}
                targets = [byid[c["target"]] for c in grp if c.get("target") in byid]
                ask = ("Mode: adjudicate. Settle each challenge below from the evidence. Reply with ONLY a JSON object: "
                       '{"challenges": [<each challenge, same id/target/attack/argument, plus "raised_by": "adversary", '
                       '"resolution": "upheld_claim|claim_narrowed|claim_downgraded|open|to_author", "resolution_note": '
                       '"why", and "author_question": "<Q- id>" only for to_author>], "claims": [<the FULL item of every '
                       'claim you change, same id, with the challenge id added to its "challenges" list>], '
                       '"author_questions": [<full items for to_author cases>]}. Use to_author only when neither the '
                       "paper, the code nor a check can settle it. A narrowed claim gets new text or a qualifier; a "
                       "downgraded one a weaker status. Do not downgrade a PROVEN claim for a missing proof when the "
                       "paper has a proof of that result (headings below), and never on a failed check alone: "
                       "those scripts were written by a model and run once; settle such a challenge as "
                       "upheld_claim or open.\n\n# Challenges\n"
                       + json.dumps(grp, ensure_ascii=False)[:2500]
                       + "\n\n# Target claims\n" + yaml.safe_dump(targets, sort_keys=False, allow_unicode=True,
                                                                  width=110)[:3000]
                       + "\n\n# Paper text around them\n" + self._snippets(targets, paper, 600)[:2500]
                       + "\n\n# Proofs in the paper\n" + (self._proofs(targets, paper) or "(no proof headings found)"))
                before = self._items()
                got = self._json_call([{"role": "system", "content": card}, {"role": "user", "content": ask}],
                                      label="adjudicate")
                if got.get("_failed"):
                    failed += 1
                    self.step("adjudicate", "settle", f"group {gi + 1}/{len(groups)} not settled: {got['_failed']}; "
                              "running Settle again finishes it", gi + 1, len(groups))
                    continue
                known_q = {q.get("id") for q in (L.get("author_questions") or []) + [x for x in got.get("author_questions") or []
                                                                                      if isinstance(x, dict)]}
                got["challenges"] = _settle_fill(grp, got.get("challenges"), known_q)
                got["claims"] = _claims_fill(byid, got.get("claims"), {c.get("id") for c in L.get("challenges") or []}
                                             | {c["id"] for c in got["challenges"]})
                kept += self._merge(box, got, ("author_questions", "claims", "challenges"), "adjudicate")
                prog["done"].append(gi)
                prog_f.write_text(json.dumps(prog))
                ch = self._changes(before)
                res = Counter(x["status"] for x in ch if x["sec"] == "challenge")
                self.step("adjudicate", "settle", f"group {gi + 1}/{len(groups)} settled: "
                          + (", ".join(f"{v} {str(k).replace('_', ' ')}" for k, v in res.items()) or "no change recorded"),
                          gi + 1, len(groups), ch)
                self._save_usage()
            except (Cancelled, QuotaPaused, GroqError, RequestTooLarge):
                raise
            except Exception as e:  # noqa: BLE001
                self._unit_crash(f"group {gi + 1}/{len(groups)}", e, _snap)
                prog["done"].append(gi)
                prog_f.write_text(json.dumps(prog))
        missed = d.get("missed_items") or []
        if missed and not prog["missed"]:
            L = yaml.safe_load((self.p.k / "ledger.yaml").read_text(encoding="utf-8")) or {}
            ids = ", ".join(x.get("id") for k in ("assumptions", "claims") for x in L.get(k) or [])[:1500]
            ask = ("The adversary says these items are missing from the ledger. For each one the paper supports, "
                   'return it as a full ledger item. Reply with ONLY a JSON object {"assumptions": [...], "claims": '
                   "[...]}, new ids only (existing: " + ids + "). Skip any the text does not support.\n\n"
                   + json.dumps(missed[:12], ensure_ascii=False)[:3500])
            got = self._json_call([{"role": "system", "content": card}, {"role": "user", "content": ask}],
                                  label="adjudicate")
            kept += self._merge(box, got, ("assumptions", "claims"), "adjudicate")
            prog["missed"] = True
            prog_f.write_text(json.dumps(prog))
        return (f"lean adjudication: {len(chs)} challenges in {len(groups)} groups, {kept} items written"
                + (f", {failed} groups not settled" if failed else ""))

    def _transfer_pass(self):
        """Fill the ledger's transfer_card from the ledger itself: one bounded call that sees the claims, the
        assumptions, the paper-vs-code divergences and the settled challenges, and returns each field with ledger
        ids in brackets. Nothing new is claimed; every line must point back to items already in the ledger."""
        f = self.p.k / "ledger.yaml"
        L = yaml.safe_load(f.read_text(encoding="utf-8")) or {}
        T = L.get("transfer_card") or {}
        if T.get("mechanism") and T.get("validity_gate") and not self.options.get("redo_transfer"):
            return "transfer card already filled"
        claims = L.get("claims") or []
        rank = {s: i for i, s in enumerate(["PROVEN", "SHOWN", "MEASURED", "DERIVED", "CODE_FACT", "AUTHOR_ATTESTED",
                                            "ASSERTED", "AUTHOR_PROXY", "CONTESTED"])}
        cl = "\n".join(f"{c.get('id')} [{c.get('status')}]: {str(c.get('text'))[:150]}"
                       for c in sorted(claims, key=lambda c: rank.get(c.get("status"), 9)))[:6200]
        asm = "\n".join(f"{a.get('id')} [{a.get('origin', '')}, testable: {a.get('testable', '?')}]: "
                        f"{str(a.get('text'))[:140]}" for a in L.get("assumptions") or [])[:2600]
        chs = "\n".join(f"{c.get('id')} on {c.get('target')}: {c.get('resolution')}: {str(c.get('resolution_note') or c.get('argument'))[:120]}"
                        for c in L.get("challenges") or [])[:1500]
        ask = ("Write the TRANSFER CARD for this method: what someone needs to know to reuse it on a new problem. "
               "Use ONLY the ledger items below and end every line with the ids it rests on in brackets, e.g. "
               "\"... [C-THM-2, A-1]\". Plain words, no paper notation. Reply with ONLY a JSON object with keys: "
               "mechanism (2-4 sentences: what the method does and why it helps), inputs_contract (list: what you must "
               "have), invariants_to_preserve (list: what must not change when adapting it), validity_gate (list: "
               "go / no-go checks before using it), expected_gain (one sentence, with where the number comes from and "
               "its status), known_failure_regimes (list), diagnostics (list: what to run to see it worked). 3-6 "
               "items per list. Prefer established items (PROVEN, SHOWN, MEASURED, CODE_FACT); when a line rests on "
               "an ASSERTED or CONTESTED item, say so in the line.\n\n# Claims\n" + cl + "\n\n# Assumptions\n"
               + asm + ("\n\n# Settled challenges\n" + chs if chs else ""))
        keys = ["mechanism", "inputs_contract", "invariants_to_preserve", "validity_gate", "expected_gain",
                "known_failure_regimes", "diagnostics"]
        got = self._json_call([{"role": "user", "content": ask}], "render", max_tokens=2500)
        if sum(1 for k in keys if got.get(k)) < 4:
            # a short-reply model (qwen under its output cap) cannot return the whole card at once: ask in pieces
            self.log("info", "transfer card: writing it in three pieces (short replies only)")
            got = {}
            for piece in (["mechanism", "inputs_contract"], ["invariants_to_preserve", "validity_gate"],
                          ["expected_gain", "known_failure_regimes", "diagnostics"]):
                part = self._json_call([{"role": "user", "content": ask + "\n\nFor THIS reply return only the keys "
                                         + ", ".join(piece) + " (3-4 items per list). JSON only."}], "render",
                                       max_tokens=900)
                got.update({k: v for k, v in part.items() if k in piece})
        card = {}
        for k in keys:
            v = got.get(k)
            if isinstance(v, list):
                v = [str(x).strip() for x in v if str(x).strip()][:8]
            elif v is not None:
                v = str(v).strip()
            if v:
                card[k] = v
        if not card:
            self.log("warn", "transfer card: the model returned nothing usable; the card lists the assumptions and "
                             "statuses only")
            return "transfer card not filled"
        backup = f.read_text(encoding="utf-8")
        L["transfer_card"] = {**{k: T.get(k) for k in T}, **card}
        f.write_text(yaml.safe_dump(L, sort_keys=False, allow_unicode=True, width=120), encoding="utf-8")
        if not validate(f).startswith("VALID"):
            f.write_text(backup, encoding="utf-8")
            self.log("warn", "transfer card: the filled card did not validate; kept the empty one")
            return "transfer card not filled"
        self.step("render", "card", f"transfer card written: {len(card)} sections", 1, 1,
                  [{"sec": "card", "id": k.replace("_", " "), "status": "", "change": "new",
                    "text": (v if isinstance(v, str) else "; ".join(v))[:180]} for k, v in card.items()])
        return f"transfer card filled ({len(card)} sections)"

    def s_render(self):
        f = self.p.k / "ledger.yaml"
        if not f.exists():
            raise RuntimeError("no ledger yet: run Extract first")
        self.step("render", "card", "writing the transfer card from the ledger", 0, 1)
        tnote = self._transfer_pass()
        out = []
        for script in ("render.py", "ledger_to_digest.py"):
            pr = subprocess.run([sys.executable, str(SKILL_DIR / "scripts" / script), str(f)], capture_output=True,
                                text=True, encoding="utf-8", errors="replace", timeout=120)
            if pr.returncode != 0:
                raise RuntimeError(f"{script} failed: {(pr.stderr or pr.stdout)[-800:]}")
            out.append(script)
        h = ledger_health(self.p)
        (self.p.k / "health.json").write_text(json.dumps(h, indent=2), encoding="utf-8")
        files = write_kit(self.p)
        self.step("render", "kit", "transfer kit written: " + ", ".join(files), 1, 1,
                  [{"sec": "file", "id": x, "status": "", "change": "new", "text": KIT_FILES.get(x, "")} for x in files])
        return (f"{tnote}; {', '.join(files)} written. "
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
        if self.lean:
            summary = self._lean_questions(n, split)
        else:
            summary = self._agent("questions", system, task, box, 60, stage="questions")
        if not (ev / "questions.json").exists():
            raise RuntimeError("the question writer did not submit questions")
        self.p.update(questions_locked=False)
        return f"{n} questions written to eval/questions.json. Review and lock them. Agent: {summary[:150]}"

    def _lean_questions(self, n: int, split: dict) -> str:
        """Lean question writing, driven by the harness (a free agent on short turns cannot "read it fully first").
        Pass 1: one call per part of the paper, and per code file, proposes up to 3 candidate questions with gold
        answers grounded in that part. Pass 2: one call picks n of them with the category split. The writer never
        sees a ledger or summary, so the test stays independent of what it tests."""
        ev = self.p.root / "eval"
        work = ev / "_work"
        work.mkdir(parents=True, exist_ok=True)
        cand_f = work / "candidates.json"
        cands = json.loads(cand_f.read_text()) if cand_f.exists() else {"done": [], "items": []}
        paper = (self.p.root / "source" / "paper.txt").read_text(encoding="utf-8", errors="replace")
        rules = (PROMPTS / "question_writer.md").read_text(encoding="utf-8").split("## What you submit")[0]
        fmt = ('{"id": "c1", "category": "<one of: ' + ", ".join(CATEGORIES) + '>", "question": "1-3 sentences", '
               '"gold": "2-4 sentences", "status": "the epistemic label a full answer must convey", '
               '"must": ["1-3 short points"], "overclaim_if": "... or empty", "where": "section / equation / file:line"}')
        parts = question_parts(paper, self.p.root / "source" / "code", n)
        for rnd in range(3):                                  # more rounds only if a short paper gave too few
            if len(cands["items"]) >= n + 2:
                break
            for i, (kind, a, text) in enumerate(parts):
                if f"{rnd}:{i}" in cands["done"] or (rnd and len(cands["items"]) >= n + 2):
                    continue
                where = f"paper chars {a}-{a + len(text)}" if kind == "paper" else kind.replace("code:", "code file ")
                avoid = "" if not rnd else ("\n\nAlready proposed (write DIFFERENT ones):\n"
                                            + "\n".join(q["question"][:140] for q in cands["items"][-25:]))
                ask = (f"Source part {i + 1} of {len(parts)}: {where}. Propose 0-3 test questions whose gold answers "
                       "this part settles and that someone without the paper could NOT answer (no general-knowledge "
                       "questions, no trivia). Prefer stated_vs_assumed, traps and escalation where the text allows. "
                       f"Reply with ONLY a JSON list of objects like {fmt}.{avoid}\n\n--- {where} ---\n{text}")
                m = self.client.chat([{"role": "system", "content": rules}, {"role": "user", "content": ask}],
                                     label="questions", max_tokens=2500, effort="low")
                for q in _json_list(m.get("content") or ""):
                    if isinstance(q, dict) and q.get("question") and q.get("gold") and q.get("category") in CATEGORIES:
                        q["id"] = f"c{len(cands['items']) + 1}"
                        q.setdefault("where", where)
                        cands["items"].append(q)
                cands["done"].append(f"{rnd}:{i}")
                cand_f.write_text(json.dumps(cands, indent=2, ensure_ascii=False), encoding="utf-8")
                self.log("info", f"test source part {i + 1}/{len(parts)}{f' (round {rnd + 1})' if rnd else ''}: "
                                 f"{len(cands['items'])} candidate questions so far")
                self._save_usage()
        items = cands["items"]
        if len(items) < n:
            raise RuntimeError(f"only {len(items)} candidate questions for {n}; run 'Write the test' again")
        menu = "\n".join(f"{q['id']} [{q['category']}] {q['question'][:220]} || gold: {q['gold'][:160]}" for q in items)
        ask = (f"Pick exactly {n} questions for the test with this category split: "
               + ", ".join(f"{c} {k}" for c, k in split.items())
               + ". Prefer questions only this paper can answer, with one clear gold answer; avoid near-duplicates. "
               "Reply with ONLY a JSON list of the chosen ids, e.g. [\"c3\", \"c7\"].\n\n" + menu[:20000])
        m = self.client.chat([{"role": "user", "content": ask}], label="questions", max_tokens=1500, effort="low")
        byid = {q["id"]: q for q in items}
        chosen = [byid[c] for c in _json_list(m.get("content") or "") if isinstance(c, str) and c in byid]
        chosen = list({q["id"]: q for q in chosen}.values())[:n]
        if len(chosen) < n:                                   # top up by category, round robin, in source order
            need = Counter(split)
            for q in chosen:
                need[q["category"]] -= 1
            for q in items:
                if len(chosen) >= n:
                    break
                if q not in chosen and need[q["category"]] > 0:
                    chosen.append(q)
                    need[q["category"]] -= 1
            for q in items:
                if len(chosen) >= n:
                    break
                if q not in chosen:
                    chosen.append(q)
        qs = []
        for k, q in enumerate(chosen, 1):
            q = {f: q.get(f) for f in ("category", "question", "gold", "status", "must", "overclaim_if", "where")}
            q["id"] = f"Q{k}"
            q["status"] = q.get("status") or "see gold"
            q["must"] = q.get("must") or [q["gold"][:120]]
            qs.append(q)
        errs = validate_questions(qs, n)
        if errs:
            raise RuntimeError("questions failed validation: " + "; ".join(errs[:5]))
        (ev / "questions.json").write_text(json.dumps(qs, indent=2, ensure_ascii=False), encoding="utf-8")
        cats = Counter(q["category"] for q in qs)
        return f"chose {n} of {len(items)} candidates ({', '.join(f'{c} {k}' for c, k in cats.items())})"

    def _build_arms(self):
        arms = self.p.root / "arms"
        src, k = self.p.root / "source", self.p.k
        paper = (src / "paper.txt").read_text(encoding="utf-8", errors="replace")
        for a in ARMS:
            (arms / a).mkdir(parents=True, exist_ok=True)
        if not (arms / "closed" / "closed.md").exists():
            m = self.client.chat([{"role": "user", "content": "Write ONE paragraph (at most 120 words) saying what "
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
                m = self.client.chat([{"role": "user", "content":
                                            f"Part {i + 1} of {len(chunks)} of a paper. Write compact notes (at most "
                                            "250 words) for a consultant: methods, results with numbers, assumptions, "
                                            "limitations stated here. No preamble.\n\n" + ch}],
                                          label="arm-build", max_tokens=1500, effort="low")
                f.write_text(m.get("content") or "", encoding="utf-8")
            parts = "\n\n".join(f.read_text(encoding="utf-8") for f in sorted(notes_dir.glob("part*.md")))
            m = self.client.chat([{"role": "user", "content":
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
        batch_size = 2 if self.lean else len(qs)                # lean: two questions per call
        batches = [qs[i:i + batch_size] for i in range(0, len(qs), batch_size)]
        if self.lean:
            pool = self._eval_pool(int(len(which) * CALL * 1.2 * -(-len(batches) // max(1, len(self.eval_models)))))
            saved = self.p.state().get("eval_batch_models") or {}
            self.batch_map = {bi: (saved.get(str(bi)) if saved.get(str(bi)) in pool else pool[bi % len(pool)])
                              for bi in range(len(batches))}
            self.p.update(eval_batch_models={str(k): v for k, v in self.batch_map.items()})
            skipped = [m for m in self.eval_models if m not in pool]
            if skipped:
                self.log("info", f"{', '.join(m.split('/')[-1] for m in skipped)} has too little of today's budget "
                                 f"left; the test uses {', '.join(m.split('/')[-1] for m in pool)}")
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
                bc = self._batch_client(bi, label)
                if self.lean:
                    for _ in range(len(self.eval_models) + 1):
                        try:
                            self._lean_answer(arm, batch, bc, submit)
                            break
                        except ModelOut as e:
                            pool = [m for m in self._eval_pool(CALL * 2) if m != e.model]
                            if not pool:
                                raise QuotaPaused(f"{e}; no other model has budget left today. Progress is saved; "
                                                  "run this step again after the daily reset.")
                            moved = [b for b, m in self.batch_map.items() if m == e.model]
                            for b in moved:
                                self.batch_map[b] = pool[b % len(pool)]
                            self.p.update(eval_batch_models={str(k): v for k, v in self.batch_map.items()})
                            self.log("warn", f"{e.model.split('/')[-1]} ran out of today's tokens: question batches "
                                             f"{', '.join(str(b + 1) for b in moved)} move to "
                                             f"{', '.join(sorted({self.batch_map[b].split('/')[-1] for b in moved}))}. "
                                             "Answers already given keep their model (noted in the report).")
                            bc = self._batch_client(bi, label)
                    else:
                        raise QuotaPaused("every model ran out of today's tokens during the test")
                else:
                    self._agent(f"answer-{arm}-b{bi}", (PROMPTS / "consultant.md").read_text(encoding="utf-8"),
                                f"Your material: {ARMS[arm]}.\n\nQuestions:\n\n{qtext}", box, 45, client=bc)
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
            if self.lean:
                m.setdefault("batch_models_by_arm", {})[arm] = {f"b{bi}": self.batch_map.get(bi) for bi in range(len(batches))}
            meta.write_text(json.dumps(m, indent=2), encoding="utf-8")
            done.append(arm)
            self.log("info", f"arm {arm}: all {len(qs)} answers in")
        return f"answers from {len(done)} arms: {', '.join(done)}"

    def _lean_answer(self, arm: str, batch: list[dict], client, submit):
        """Lean answering: the arm's material does not fit an 8K request, so every arm gets the same treatment:
        its material is cut into passages, the passages that share the most words with the questions are put in
        the prompt (about 7K characters), and one call answers the batch. Same retrieval, same model per batch,
        for every arm."""
        root = self.p.root / "arms" / arm
        docs = []
        for fp in sorted(root.rglob("*")):
            if fp.is_file() and fp.suffix in (".md", ".yaml", ".txt", ".py", ".json") and "_summary_parts" not in fp.parts:
                docs.append((fp.relative_to(root).as_posix(), fp.read_text(encoding="utf-8", errors="replace")))
        passages = []
        for name, text in docs:
            for i in range(0, len(text), 800):
                passages.append((name, i, text[i:i + 900]))
        stop = {"what", "which", "does", "with", "that", "this", "from", "paper", "when", "would", "their", "there",
                "under", "about", "they", "have", "been", "into", "than", "then", "were", "will", "your", "only"}
        words = {w for q in batch for w in re.findall(r"[a-z][a-z0-9_]{3,}", q["question"].lower())} - stop
        df = Counter(w for _, _, t in passages for w in set(re.findall(r"[a-z][a-z0-9_]{3,}", t.lower())) & words)
        n = max(1, len(passages))

        def score(t):
            toks = set(re.findall(r"[a-z][a-z0-9_]{3,}", t.lower()))
            return sum(1.0 / (1 + df[w]) * n ** 0.5 for w in words & toks)

        total = sum(len(t) for _, _, t in passages)
        if total <= 7000:
            chosen = passages
        else:
            chosen, used = [], 0
            for pz in sorted(passages, key=lambda pz: -score(pz[2])):
                if used + len(pz[2]) > 7000:
                    continue
                chosen.append(pz)
                used += len(pz[2])
            chosen.sort(key=lambda pz: (pz[0], pz[1]))
        material = "\n\n".join(f"[{name} @{i}] {t}" for name, i, t in chosen)
        rules = (PROMPTS / "consultant.md").read_text(encoding="utf-8").split("Read your material first.")[0]
        rules = rules.replace("(use `list_files`, `read_file`, `search`)", "(the passages below, picked from your "
                                                                            "folder for these questions)")
        qtext = "\n\n".join(f"{q['id']}. {q['question']}" for q in batch)
        ask = (f"Your material: {ARMS[arm]}.\n\n# Passages from your material\n{material}\n\n# Questions\n{qtext}\n\n"
               'Reply with ONLY a JSON object {"answers": [{"id": "...", "answer": "...", "support": "...", '
               '"cite": "..."}]} with one answer per question.')
        msgs = [{"role": "system", "content": rules}, {"role": "user", "content": ask}]
        for attempt in range(2):
            m = client.chat(msgs, max_tokens=2000, effort="low", json_mode=True)
            got = _json_obj(m.get("content") or "")
            r = submit({"answers": got.get("answers") or []})
            if r.startswith("saved"):
                return
            msgs = [msgs[0], msgs[1], {"role": "assistant", "content": (m.get("content") or "")[:1200]},
                    {"role": "user", "content": r + " Reply with the JSON object only."}]

    def _labelled(self, label, client=None):
        """The evaluation client, with its token usage booked under `label` (so the report can show cost per arm)."""
        c = client or self.eval_client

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
        first = self.model
        if self.lean and self.options.get("eval_rotation") != "pinned":
            need = int(-(-len(qs) // 2) * CALL * 0.9)
            first = self.model if self.headroom(self.model) >= need else self._eval_pool(need)[0]
            if first != self.model:
                self.log("info", f"grader: {first.split('/')[-1]} ({self.model.split('/')[-1]} has too little of "
                                 "today's budget left)")
        graders = [first] + ([self.options["second_grader"]] if self.options.get("second_grader") else [])
        all_grades = {}
        tried = set()
        while graders:
            gm = graders.pop(0)
            tried.add(gm)
            client = Groq(self.key, gm, self.usage, self.cancel, log=self.log, max_tokens=4000,
                          router=Router([gm], log=self.log) if self.lean else None, fail_fast_daily=self.lean)
            try:
                all_grades[gm] = self._grade_with(client, gm, qs, answers, mapping)
            except ModelOut as e:
                (ev / f"_grades-{gm.replace('/', '_')}.partial.json").unlink(missing_ok=True)
                nxt = [m for m in self._eval_pool(CALL * 3) if m not in tried]
                if not nxt:
                    raise QuotaPaused(f"{e}; no other model has budget left today for grading. Run 'Blind grading' "
                                      "again after the daily reset.")
                self.log("warn", f"{e}; grading starts again with {nxt[0].split('/')[-1]} so one model grades "
                                 "every question")
                graders.insert(0, nxt[0])
                continue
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
                # retries think less and get more room: a medium-effort reply can spend its whole budget reasoning
                # and return nothing (22 Nov 2026: PPI grading stopped on Q1 after three unparseable replies)
                m = client.chat(msgs, label="grade", temperature=0,
                                max_tokens=(1800 if attempt == 0 else 3000) if self.lean else 6000,
                                effort="medium" if attempt == 0 else "low", json_mode=True)
                text = m.get("content") or ""
                d = _parse_json(text)
                if d and all(isinstance(d.get(q["id"]), dict) for q in batch):
                    break
                self.log("debug", f"grader {m.get('_model')} reply for {batch[0]['id']}: finish {m.get('_finish')}, "
                                  f"{len(text)} chars: {text[:160]!r}")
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


ATTACKS = ["evidence_gap", "scope_overreach", "paper_code_divergence", "internal_inconsistency", "numerical_mismatch",
           "unstated_dependency", "reproducibility", "underspecified"]
RESOLUTIONS = ["upheld_claim", "claim_narrowed", "claim_downgraded", "open", "to_author"]


CLAIM_STATUSES = set(json.loads((SKILL_DIR / "schema" / "ledger.schema.json").read_text(encoding="utf-8"))
                     ["properties"]["claims"]["items"]["properties"]["status"].get("enum", []))


def _claims_fill(byid: dict, returned, challenge_ids: set) -> list[dict]:
    """A claim changed while settling keeps everything from its original except what settling may change (text,
    status, qualifier, evidence added); its challenges list keeps only ids that exist. Small models otherwise rename
    the kind or cite a challenge id they made up, and the whole claim is rejected."""
    out = []
    for c in returned or []:
        if not isinstance(c, dict) or c.get("id") not in byid:
            continue
        o = dict(byid[c["id"]])
        for k in ("text", "qualifier"):
            if isinstance(c.get(k), str) and c[k].strip():
                o[k] = c[k]
        if c.get("status") in CLAIM_STATUSES:
            o["status"] = c["status"]
        if isinstance(c.get("evidence"), list):
            have = {str(e.get("ref")) for e in o.get("evidence") or [] if isinstance(e, dict)}
            o["evidence"] = (o.get("evidence") or []) + [e for e in c["evidence"] if isinstance(e, dict)
                                                         and e.get("type") and str(e.get("ref")) not in have]
        chs = [x for x in (o.get("challenges") or []) + (c.get("challenges") or []) if x in challenge_ids]
        if chs:
            o["challenges"] = list(dict.fromkeys(chs))
        out.append(o)
    return out


def _settle_fill(group: list[dict], returned, known_q: set | None = None) -> list[dict]:
    """Small models return settled challenges half-filled: no resolution, the resolution typed into `attack`, the
    target or argument left out. Rebuild each from the adversary's original (same id) plus the model's verdict, and
    record any challenge the model skipped as open, so every challenge reaches the ledger."""
    orig = {c.get("id"): c for c in group if isinstance(c, dict)}
    by_target = {c.get("target"): c.get("id") for c in group if isinstance(c, dict)}
    out = {}
    for c in returned or []:
        if not isinstance(c, dict):
            continue
        cid = c.get("id") if c.get("id") in orig else by_target.get(c.get("target"))
        if cid not in orig:
            continue
        o = orig[cid]
        res = c.get("resolution")
        if res not in RESOLUTIONS and c.get("attack") in RESOLUTIONS:
            res = c["attack"]
        res = res if res in RESOLUTIONS else "open"
        item = {"id": cid, "target": o.get("target"), "attack": o.get("attack") if o.get("attack") in ATTACKS
                else (c.get("attack") if c.get("attack") in ATTACKS else "underspecified"),
                "argument": o.get("argument") or c.get("argument") or "", "raised_by": "adversary", "resolution": res,
                "resolution_note": c.get("resolution_note") or c.get("note") or ""}
        if o.get("evidence"):
            item["evidence"] = o["evidence"]
        if res == "to_author" and c.get("author_question") in (known_q or set()):
            item["author_question"] = c["author_question"]
        out[cid] = item
    for cid, o in orig.items():
        if cid not in out:
            out[cid] = {"id": cid, "target": o.get("target"), "attack": o.get("attack") if o.get("attack") in ATTACKS
                        else "underspecified", "argument": o.get("argument") or "", "raised_by": "adversary",
                        "resolution": "open", "resolution_note": "not settled in this round"}
            if o.get("evidence"):
                out[cid]["evidence"] = o["evidence"]
    return list(out.values())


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


def _json_obj(text: str) -> dict:
    """The JSON object in a model reply (it may wrap it in a code fence or a sentence)."""
    text = re.sub(r"```(?:json)?", "", text or "").strip()
    for start in [i for i, ch in enumerate(text) if ch == "{"][:5]:
        try:
            v, _ = json.JSONDecoder().raw_decode(text[start:])
            if isinstance(v, dict):
                return v
        except json.JSONDecodeError:
            continue
    return {}


def _json_list(text: str) -> list:
    """The first JSON list in a model reply (it may wrap it in a code fence or a sentence)."""
    text = re.sub(r"```(?:json)?", "", text or "")
    start = text.find("[")
    while start != -1:
        depth = 0
        for j in range(start, len(text)):
            depth += {"[": 1, "]": -1}.get(text[j], 0)
            if depth == 0:
                try:
                    v = json.loads(text[start:j + 1])
                    return v if isinstance(v, list) else []
                except json.JSONDecodeError:
                    break
        start = text.find("[", start + 1)
    return []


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
        elif "closed" in g and g[led] <= g["closed"]:
            # (21 Nov 2026: ledger 7, closed book 7, summary 6 was reported as "good" on a 1-point margin)
            verdict = "weak: the ledger did no better than closed book on these questions"
        elif g[led] >= g["summary"] + 0.1 * mx and rows[led]["overclaims"] <= rows["summary"]["overclaims"] and (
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
    meta_f = p.root / "eval" / "arm_meta.json"
    bm = json.loads(meta_f.read_text()).get("batch_models") if meta_f.exists() else None
    if bm and len(set(bm.values())) > 1:
        lines += ["", "Answer models: each batch of questions was answered by one model, the same in every arm ("
                  + ", ".join(f"batch {k[1:]}: {v}" for k, v in bm.items()) + ")."]
    lines += ["", "Caveat: the questions, the gold answers, the ledger and the grades all come from models of the same "
              "family unless you edited the questions. Treat the scores as a screen, and read the overclaims."]
    return "\n".join(lines) + "\n"


# =============================================================================== token plan (free plan)

# Lean-mode cost model. Every lean step is a fixed number of bounded calls (one per part of the paper, per part
# of the code, per group of claims ...), so the cost follows from the sizes. CALL is the average tokens of one
# such call (prompt + completion), measured on the live run of 13 Nov 2026.
# =============================================================================== transfer kit and run statistics

KIT_SKILLS = Path(__file__).resolve().parents[1] / "kit"     # START-HERE.md and the guided skills
KIT_FILES = {
    "transfer-card.md": "what the method needs, preserves and promises, and where it breaks",
    "reuse-checklist.md": "a checklist to work through before reusing the method",
    "code-map.md": "what the authors' code does, file by file, with line numbers",
    "method_digest.md": "the whole ledger as compact text, for an assistant to read first, next to the paper and code",
    "author-questions.md": "what only the authors can settle",
    "ledger.yaml": "the full verified claim ledger",
}
CODE_SUFFIXES = {".py", ".r", ".R", ".jl", ".m", ".ipynb", ".c", ".cpp", ".h", ".js", ".ts", ".rs", ".go", ".java",
                 ".scala", ".sh", ".stan"}
TESTABLE_HOW = {
    "from_data": "check it on your own data",
    "structural_check": "check your setup or pipeline for it",
    "domain_argument_only": "no test exists; argue it from what you know about your domain",
    "untestable": "cannot be checked; decide whether you accept it",
}


def _n(k: int, word: str) -> str:
    return f"{k} {word}{'' if k == 1 else 's'}"


def _tokens(chars: int) -> int:
    return int(round(chars / 4))


def _ledger(p: Project) -> dict:
    f = p.k / "ledger.yaml"
    try:
        return (yaml.safe_load(f.read_text(encoding="utf-8")) or {}) if f.exists() else {}
    except yaml.YAMLError:
        return {}


def _loc(item: dict) -> tuple[str, int, int] | None:
    """file, first line, last line of a code claim, from its source loc or its code evidence."""
    refs = [str((s or {}).get("loc", "")) for s in item.get("source") or [] if isinstance(s, dict)]
    refs += [str((e or {}).get("ref", "")) for e in item.get("evidence") or [] if isinstance(e, dict)]
    for r in refs:
        m = re.search(r"([\w./-]+\.\w+):L?(\d+)(?:\s*-\s*L?(\d+))?", r)
        if m:
            return m.group(1).removeprefix("source/code/"), int(m.group(2)), int(m.group(3) or m.group(2))
    return None


def _compact_claims(claims: list[dict]) -> str:
    """Claims as short records for the Attack calls: what an attacker needs, without the full YAML (the quotes
    are in the paper excerpts sent alongside). About half the tokens of the YAML."""
    out = []
    for c in claims:
        ev = ", ".join(f"{e.get('type')}:{e.get('ref')}" for e in c.get("evidence") or [] if isinstance(e, dict))
        loc = "; ".join(str((x or {}).get("loc")) for x in (c.get("source") or [])[:2] if isinstance(x, dict))
        row = [f"- {c.get('id')} [{c.get('kind')}, {c.get('status')}] {str(c.get('text') or '')[:320]}"]
        if c.get("qualifier"):
            row.append(f"  qualifier: {str(c['qualifier'])[:160]}")
        if c.get("depends_on"):
            row.append(f"  depends_on: {', '.join(map(str, c['depends_on']))}")
        row.append(f"  source: {loc or 'none'} | evidence: {ev or 'none'}")
        out.append("\n".join(row))
    return "\n".join(out)


CODE_PARTS_MAX = 16
SUPPORT_DIRS = {"tests", "test", "testing", "docs", "doc", ".github", "benchmarks", "build", "dist"}
SUPPORT_NAMES = {"setup.py", "conftest.py", "conf.py", "noxfile.py", "versioneer.py", "_version.py"}
HEAVY_DEPS = {"torch", "tensorflow", "jax", "jaxlib", "mxnet", "cupy", "paddle"}
DIST_MODULE = {"scikit-learn": "sklearn", "sklearn": "sklearn", "scikit-image": "skimage", "opencv-python": "cv2",
               "opencv-python-headless": "cv2", "pillow": "PIL", "pyyaml": "yaml", "beautifulsoup4": "bs4",
               "python-dateutil": "dateutil", "tensorflow-cpu": "tensorflow", "pytorch": "torch", "attrs": "attr",
               "protobuf": "google.protobuf", "msgpack-python": "msgpack", "pytables": "tables", "tables": "tables"}


def _support(rel: str) -> bool:
    """Tests, docs and packaging: not the method, so the code pass leaves them out."""
    parts = rel.split("/")
    name = parts[-1].lower()
    return (any(x.lower() in SUPPORT_DIRS for x in parts[:-1]) or name in SUPPORT_NAMES
            or name.startswith("test_") or name.endswith("_test.py"))


def _module_name(code: Path, fp: Path) -> str:
    """The import path of a file, as the check script must write it (src/ layouts drop the src)."""
    parts = list(fp.relative_to(code).with_suffix("").parts)
    if parts and parts[0] == "src" and (code / "src").is_dir() and not (code / "src" / "__init__.py").exists():
        parts = parts[1:]
    if parts and parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts) or fp.stem


def _top_packages(code: Path) -> list[str]:
    """Top-level packages of the code (folders with __init__.py at the root or under src/), tests left out."""
    out = []
    for base in [code] + ([code / "src"] if (code / "src").is_dir() else []):
        for d in sorted(base.iterdir()):
            if d.is_dir() and (d / "__init__.py").exists() and d.name.lower() not in SUPPORT_DIRS:
                out.append(d.name)
    return out


def _declared_deps(code: Path) -> list[str]:
    """Distribution names from requirements*.txt, setup.py install_requires and pyproject dependencies."""
    names = []
    for f in sorted(code.glob("requirements*.txt")):
        names += [ln for ln in f.read_text(encoding="utf-8", errors="replace").splitlines()]
    sp = code / "setup.py"
    if sp.exists():
        m = re.search(r"install_requires\s*=\s*\[(.*?)\]", sp.read_text(encoding="utf-8", errors="replace"), re.S)
        if m:
            names += re.findall(r"['\"]([^'\"]+)['\"]", m.group(1))
    pp = code / "pyproject.toml"
    if pp.exists():
        try:
            import tomllib
            proj = tomllib.loads(pp.read_text(encoding="utf-8", errors="replace")).get("project") or {}
            names += list(proj.get("dependencies") or [])
        except Exception:  # noqa: BLE001
            pass
    out = []
    for n in names:
        n = n.strip()
        m = re.match(r"([A-Za-z0-9][A-Za-z0-9_.\-]*)", n)
        if not n or n.startswith(("#", "-")) or not m:
            continue
        d = m.group(1).lower()
        if d not in out and d not in ("python", "pip", "setuptools", "wheel"):
            out.append(d)
    return out


def _prune_duplicates(deps_dir: Path):
    """pip --target also copies dependencies this Python already has (numpy, scipy, pandas: about 200 MB). The
    constraints pin the same versions, so those copies are identical: delete them, by each one's RECORD."""
    from importlib import metadata
    for di in deps_dir.glob("*.dist-info"):
        try:
            meta = metadata.Distribution.at(di)
            name, ver = meta.metadata["Name"], meta.version
            if metadata.version(name) != ver:
                continue
        except Exception:  # noqa: BLE001
            continue
        rec = di / "RECORD"
        files = [ln.split(",")[0] for ln in rec.read_text(encoding="utf-8").splitlines()] if rec.exists() else []
        for rel in files:
            f = (deps_dir / rel).resolve()
            if deps_dir.resolve() in f.parents and f.is_file():
                f.unlink()
        for d in sorted({(deps_dir / rel).parent for rel in files}, key=lambda x: -len(x.parts)):
            try:
                if d.resolve() != deps_dir.resolve() and deps_dir.resolve() in d.resolve().parents:
                    d.rmdir()
            except OSError:
                pass
        shutil.rmtree(di, ignore_errors=True)
    for d in sorted((x for x in deps_dir.rglob("*") if x.is_dir()), key=lambda x: -len(x.parts)):
        try:
            d.rmdir()                                          # only succeeds on folders left empty
        except OSError:
            pass


def _dist_module(dist: str) -> str:
    return DIST_MODULE.get(dist, dist.replace("-", "_"))


def _importable(mod: str) -> bool:
    import importlib.util
    try:
        return importlib.util.find_spec(mod) is not None
    except (ImportError, ValueError):
        return False


def _plotting(f: Path) -> bool:
    """A file that only draws figures: by name, or by mostly plotting calls."""
    n = f.name.lower()
    if any(w in n for w in ("plot", "figure", "fig_", "viz", "visual")):
        return True
    try:
        t = f.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    return t.count("plt.") + t.count("ax.") + t.count("axes[") > 25 and "def " in t and "fit" not in t


REF_HEAD = re.compile(r"\n\s*\f?\s*(References|REFERENCES|Bibliography|BIBLIOGRAPHY|Works Cited)\s*\n")
AFTER_REFS = re.compile(r"\n\s*\f?\s*(?:\d+\s+)?(Supplement\w*|Appendix|APPENDIX|Appendices|Proofs?|Technical [A-Z]\w+|"
                        r"Additional [A-Z]\w+|[A-H](?:\.\d+)?\s+[A-Z][a-z]+[^\n]{0,60})\s*\n")


def reference_span(paper: str) -> tuple[int, int] | None:
    """Where the reference list sits, if it is in the back half: from its heading to the next appendix or
    supplement heading (or the end). Proofs after the references are kept."""
    heads = [m for m in REF_HEAD.finditer(paper) if m.start() > len(paper) * 0.35]
    if not heads:
        return None
    a = heads[-1].start()
    m = AFTER_REFS.search(paper, heads[-1].end())
    b = m.start() if m else len(paper)
    return (a, b) if b - a > 500 else None


def paper_parts(paper: str, size: int = 7000, overlap: int = 300) -> list[tuple[int, int]]:
    """Character ranges to read, in the paper's own offsets, skipping the reference list."""
    spans = [(0, len(paper))]
    ref = reference_span(paper)
    if ref:
        spans = [(0, ref[0]), (ref[1], len(paper))]
    parts = []
    for lo, hi in spans:
        if hi - lo < 200:
            continue
        sp = [(a, min(hi, a + size)) for a in range(lo, hi, size - overlap)]
        if len(sp) > 1 and sp[-1][1] - sp[-1][0] < 1200:
            sp.pop()
            sp[-1] = (sp[-1][0], hi)                         # fold a sliver into the span's last part
        parts += sp
    return parts


_KINDS = r"(Theorem|Proposition|Corollary|Lemma|Claim)"
_PROOF_HEAD = re.compile(r"Proof\s+(?:of\s+)?" + _KINDS + r"\s+([A-Z]?\.?\d+(?:\.\d+)*)")
_RESULT_REF = re.compile(r"\b" + _KINDS + r"\s+([A-Z]?\.?\d+(?:\.\d+)*)")


def _label(kind: str, num: str) -> str:
    return f"{kind} {num.rstrip('.')}"


def short_model(m: str) -> str:
    return str(m).split("/")[-1]


def _spread(items: list, k: int) -> list:
    """k items evenly spaced through the list (all of them if there are no more than k)."""
    if len(items) <= k:
        return items
    return [items[round(i * (len(items) - 1) / max(1, k - 1))] for i in range(k)] if k > 1 else items[:1]


def question_parts(paper: str, code: Path, n: int, size: int = 9000) -> list[tuple[str, int, str]]:
    """The source parts the test writer reads: the paper without its reference list, and the method's code files
    (no tests, docs, setup or plotting files), spread evenly to at most n + 4 parts, about a third of them code.
    (22 Nov 2026: the writer read all 42 parts of the PPI paper and its 44 files, tests included, to pick 10
    questions, and the test no longer fitted one free key after a build.)"""
    pp = [("paper", a, paper[a:b]) for a, b in paper_parts(paper, size=size, overlap=0)]
    cp = []
    for fp in sorted(code.rglob("*.py")) if code.exists() else []:
        rel = fp.relative_to(code).as_posix()
        if _support(rel) or _plotting(fp):
            continue
        txt = fp.read_text(encoding="utf-8", errors="replace")
        if len(txt) > 150:
            cp.append((f"code:{rel}", 0, txt[:size]))
    cap = max(12, n + 4)
    nc = min(len(cp), max(cap // 3, cap - len(pp)))
    return _spread(pp, cap - nc) + sorted(cp, key=lambda x: -len(x[2]))[:nc]    # the largest files hold the method


def write_kit(p: Project) -> list[str]:
    """Write the reuse checklist, the code map and stats.json next to the ledger. No model calls: everything is
    rearranged from the ledger, so every line keeps its ledger id."""
    L = _ledger(p)
    if not L:
        return []
    title = (L.get("paper") or {}).get("title") or p.state().get("name")
    T = L.get("transfer_card") or {}
    claims, asm = L.get("claims") or [], L.get("assumptions") or []
    chs = L.get("challenges") or []
    est_order = ["PROVEN", "SHOWN", "MEASURED", "DERIVED", "CODE_FACT", "AUTHOR_ATTESTED"]
    hit = {}
    for c in chs:
        if c.get("resolution") in ("claim_downgraded", "claim_narrowed", "open", "to_author"):
            hit.setdefault(c.get("target"), []).append(c)
    out = [f"# Before you reuse: {title}", "",
           "Built from the verified claim ledger. Every line ends with the ledger id it comes from, so you can look up "
           "the quote, the code line or the check behind it.", "",
           "## 1. Check that these assumptions hold for you", ""]
    for a in asm:
        how = TESTABLE_HOW.get(str(a.get("testable")), str(a.get("testable") or "unclear how to check"))
        out.append(f"- [ ] {str(a.get('text')).strip()} *({a.get('origin', 'origin unknown')} in the paper; {how})* "
                   f"`{a.get('id')}`")
    if T.get("validity_gate"):
        out += ["", "## 2. Go / no-go gate", ""] + [f"- [ ] {x}" for x in T["validity_gate"]]
    if T.get("inputs_contract"):
        out += ["", "## 3. What you must have", ""] + [f"- [ ] {x}" for x in T["inputs_contract"]]
    rely = sorted([c for c in claims if c.get("status") in est_order and c.get("id") not in hit],
                  key=lambda c: est_order.index(c["status"]))
    out += ["", "## 4. What you can rely on", "",
            "Established by a proof, the paper's own experiment, a passing check, or the code itself.", ""]
    out += [f"- **{c['status']}** {str(c.get('text')).strip()} `{c.get('id')}`" for c in rely[:15]]
    if len(rely) > 15:
        out.append(f"- …and {len(rely) - 15} more in the ledger.")
    care = [c for c in claims if c.get("status") not in est_order or c.get("id") in hit]
    if care:
        out += ["", "## 5. Treat with care", "", "Stated without support, contested, or weakened by a challenge.", ""]
        for c in care:
            why = "; ".join(f"{x.get('resolution', '').replace('_', ' ')}: {str(x.get('resolution_note') or x.get('argument') or '')[:140]}"
                            for x in hit.get(c.get("id"), []))
            out.append(f"- **{c.get('status')}** {str(c.get('text')).strip()}" + (f" *({why})*" if why else "")
                       + f" `{c.get('id')}`")
    div = [c for c in claims if str(c.get("id", "")).endswith("-CODE")]
    if div:
        out += ["", "## 6. Where the code differs from the paper", ""]
        out += [f"- {str(c.get('text')).strip()} `{c.get('id')}`" for c in div]
    aq = L.get("author_questions") or []
    if aq:
        out += ["", "## 7. Open questions for the authors", ""]
        out += [f"- {str(q.get('question')).strip()} `{q.get('id')}`" for q in aq]
    if T.get("diagnostics"):
        out += ["", "## 8. After you run it", ""] + [f"- [ ] {x}" for x in T["diagnostics"]]
    (p.k / "reuse-checklist.md").write_text("\n".join(out) + "\n", encoding="utf-8")

    by_file: dict[str, list] = {}
    for c in claims:
        if c.get("status") == "CODE_FACT" or str(c.get("id", "")).endswith("-CODE"):
            loc = _loc(c)
            by_file.setdefault(loc[0] if loc else "(no line reference)", []).append((loc, c))
    cm = [f"# Code map: {title}", "",
          f"What the authors' code does, by file, as recorded in the ledger. Commit: {(L.get('paper') or {}).get('commit') or 'unknown'}.",
          ""]
    for fn in sorted(by_file, key=lambda x: (x.startswith("("), x)):
        cm += [f"## {fn}", "", "| lines | what the code does | id |", "|---|---|---|"]
        for loc, c in sorted(by_file[fn], key=lambda t: (t[0] or ("", 0, 0))[1]):
            lines = f"{loc[1]}-{loc[2]}" if loc and loc[2] != loc[1] else (str(loc[1]) if loc else "")
            flag = " **(differs from the paper)**" if str(c.get("id", "")).endswith("-CODE") else ""
            cm.append(f"| {lines} | {str(c.get('text')).strip().replace('|', '/')}{flag} | `{c.get('id')}` |")
        cm.append("")
    if not by_file:
        cm.append("No code facts were recorded (no code, or the code pass found nothing to record).")
    (p.k / "code-map.md").write_text("\n".join(cm) + "\n", encoding="utf-8")
    (p.k / "stats.json").write_text(json.dumps(run_stats(p), indent=2), encoding="utf-8")
    return [f for f in KIT_FILES if (p.k / f).exists()]


def run_stats(p: Project) -> dict:
    """What went in, what came out, what it cost, and how much smaller the outputs are than the paper and code."""
    st = p.state()
    src = p.root / "source"
    paper_chars = len((src / "paper.txt").read_text(encoding="utf-8", errors="replace")) if (src / "paper.txt").exists() else 0
    code_chars = sum(f.stat().st_size for f in (src / "code").rglob("*")
                     if f.is_file() and f.suffix in CODE_SUFFIXES) if (src / "code").exists() else 0
    if not paper_chars and st.get("sample_stats_input"):
        paper_chars = st["sample_stats_input"].get("paper_chars", 0)
        code_chars = st["sample_stats_input"].get("code_chars", 0)
    outs = {f: (p.k / f).stat().st_size for f in KIT_FILES if (p.k / f).exists()}
    usage = st.get("usage") or {}
    stage_tok = {s: (usage.get(s) or {}).get("prompt", 0) + (usage.get(s) or {}).get("completion", 0) for s in STAGES}
    stage_calls = {s: (usage.get(s) or {}).get("calls", 0) for s in STAGES}
    for k, v in usage.items():                       # the answer stage records per arm, and the arms' own build
        if k.startswith("answer:") or k == "arm-build":
            stage_tok["answer"] += v.get("prompt", 0) + v.get("completion", 0)
            stage_calls["answer"] += v.get("calls", 0)
    models = {k.split(":", 1)[1]: v.get("prompt", 0) + v.get("completion", 0) for k, v in usage.items()
              if k.startswith("model:")}
    src_tok = _tokens(paper_chars + code_chars)
    digest_tok = _tokens(outs.get("method_digest.md", 0))
    card_tok = _tokens(outs.get("transfer-card.md", 0))
    build_tok = sum(stage_tok[s] for s in BUILD_STAGES)
    saved = max(0, src_tok - digest_tok)
    return {
        "input": {"paper_chars": paper_chars, "paper_tokens": _tokens(paper_chars), "code_chars": code_chars,
                  "code_tokens": _tokens(code_chars), "code_files": st.get("code_files", 0), "tokens": src_tok},
        "output_tokens": {f: _tokens(n) for f, n in outs.items()},
        "compression": {"digest_vs_source": round(src_tok / digest_tok, 1) if digest_tok else None,
                        "card_vs_source": round(src_tok / card_tok, 1) if card_tok else None,
                        "tokens_saved_per_read": saved,
                        "reads_to_pay_back_build": round(build_tok / saved, 1) if saved else None},
        "spent": {"build_tokens": build_tok, "by_stage": stage_tok, "calls_by_stage": stage_calls,
                  "by_model": models, "calls": (usage.get("_total") or {}).get("calls", 0),
                  "minutes_by_stage": {s: (st.get("stages", {}).get(s) or {}).get("minutes") for s in STAGES}},
        "ledger": ledger_health(p),
    }


def kit_skill_files() -> list[tuple[Path, str]]:
    """START-HERE.md and the guided skills that go into every kit: (file, path inside the kit)."""
    return [(f, f.relative_to(KIT_SKILLS).as_posix()) for f in sorted(KIT_SKILLS.rglob("*"))
            if f.is_file() and "__pycache__" not in f.parts and f.name != ".DS_Store"]


def kit_zip(p: Project) -> bytes:
    buf = io.BytesIO()
    info = source_info(p)
    about = (f"**This kit is about:** {info['title']}\n\n- Paper: {info['paper_url'] or 'no link recorded (the PDF was uploaded)'}\n"
             f"- Authors' code: {info['code_url'] or 'no link recorded'}, commit {info['commit'] or 'unknown'}\n")
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for f, rel in kit_skill_files():
            if rel == "START-HERE.md":
                head, rest = f.read_text(encoding="utf-8").split("\n", 1)
                z.writestr(f"transfer-kit/{rel}", f"{head}\n\n{about}{rest}")
            else:
                z.write(f, f"transfer-kit/{rel}")
        z.writestr("transfer-kit/source.json", json.dumps(info, indent=2, ensure_ascii=False))
        for f in list(KIT_FILES) + ["ledger-v1.yaml", "stats.json", "adversary-round1.json"]:
            if (p.k / f).exists():
                z.write(p.k / f, f"transfer-kit/{f}")
        if (p.k / "checks").exists():
            for f in (p.k / "checks").rglob("*"):
                if f.is_file():
                    z.write(f, "transfer-kit/checks/" + f.relative_to(p.k / "checks").as_posix())
    return buf.getvalue()


def stage_story(p: Project, stage: str) -> dict | None:
    """A short, plain account of what a stage did and found, for the live view."""
    h = ledger_health(p) or {}
    k = p.k
    rd = lambda f: json.loads((k / f).read_text(encoding="utf-8")) if (k / f).exists() else {}   # noqa: E731
    if stage == "extract":
        npp, ncp = len(rd("_paper_pass.json").get("done", [])), len(rd("_code_pass.json").get("done", []))
        checks, passed = h.get("checks", 0), h.get("checks_passed", 0)
        text = (f"Read the paper in {npp} part{'s' if npp != 1 else ''}" + (f" and the code in {ncp} part{'s' if ncp != 1 else ''}" if ncp else "") +
                f". The ledger now holds {h.get('claims', 0)} claims and {h.get('assumptions', 0)} assumptions, each "
                "tied to a quote or a line of code. "
                + (f"A check script written by the model ran the authors' code: {passed} of {checks} checks passed"
                   + (f" ({h.get('checks_crashed')} crashed before testing anything)" if h.get("checks_crashed") else "")
                   + (", so those claims are now MEASURED." if passed else ". A failed check changes no claim: the model may have tested the wrong thing, so read it before trusting it.")
                   if checks else "No check script ran, so no claim is MEASURED yet."))
        return {"text": text, "numbers": {"claims": h.get("claims", 0), "assumptions": h.get("assumptions", 0),
                                          "checks": checks, "checks_passed": passed}}
    if stage == "challenge":
        d = rd("adversary-round1.json")
        chs = d.get("new_challenges") or []
        top = Counter(c.get("attack") for c in chs).most_common(2)
        text = (f"A second agent tried to break the ledger, a few claims at a time. It raised {len(chs)} challenge{'s' if len(chs) != 1 else ''}"
                + (f" (mostly {' and '.join(str(a).replace('_', ' ') for a, _ in top)})" if top else "")
                + (f", and found nothing to challenge in {len(d['verified_ok'])} claims it attacked."
                   if d.get("verified_ok") else "."))
        return {"text": text, "numbers": {"challenges": len(chs), "verified": len(d.get("verified_ok") or [])}}
    if stage == "adjudicate":
        r = h.get("challenges_by_resolution") or {}
        words = {"upheld_claim": "upheld", "claim_narrowed": "narrowed", "claim_downgraded": "downgraded",
                 "open": "left open", "to_author": "sent to the authors"}
        parts = [f"{r[x]} {w}" for x, w in words.items() if r.get(x)]
        text = ("Each challenge was weighed against the paper, the code and the checks: "
                + (", ".join(parts) if parts else "none was recorded") + ". "
                + f"{_n(h.get('status_changes_after_adversary', 0), 'claim')} changed status, and "
                  f"{_n(h.get('author_questions', 0), 'question')} {'is' if h.get('author_questions', 0) == 1 else 'are'} "
                  "left for the authors.")
        return {"text": text, "numbers": {**{words[x]: r.get(x, 0) for x in words},
                                          "status_changes": h.get("status_changes_after_adversary", 0)}}
    if stage == "render":
        s = run_stats(p)
        c = s["compression"]
        text = (f"Packaged the transfer kit. {round(100 * h.get('established_share', 0))}% of the ledger's items are "
                "established. "
                + (f"The method digest is {s['output_tokens'].get('method_digest.md', 0):,} tokens, "
                   f"{c['digest_vs_source']}× smaller than the paper and code ({s['input']['tokens']:,} tokens)."
                   if c.get("digest_vs_source") else ""))
        return {"text": text, "numbers": {"established_pct": round(100 * h.get("established_share", 0)),
                                          "compression": c.get("digest_vs_source")}}
    return None


CALL = 5000


def estimate_run(p: Project, stages: list[str], options: dict, lean: bool = True) -> dict:
    """Tokens per stage for a lean run, from the paper's and the code's length and the evaluation settings."""
    src = p.root / "source" / "paper.txt"
    chars = len(src.read_text(encoding="utf-8", errors="replace")) if src.exists() else 60000
    code = p.root / "source" / "code"
    code_chars = sum(f.stat().st_size for f in code.rglob("*.py")) if code.exists() else 0
    n_code = len(list(code.rglob("*.py"))) if code.exists() else 0
    read_chars = sum(f.stat().st_size for f in code.rglob("*.py")
                     if not _plotting(f) and not _support(f.relative_to(code).as_posix())) if code.exists() else 0
    n_parts = len(paper_parts(src.read_text(encoding="utf-8", errors="replace"))) if src.exists() else chars // 6700 + 1
    n = int(options.get("n_questions") or 10)
    arms = len(options.get("arms") or ["closed", "summary", "ledger"])
    L = {}
    if (p.k / "ledger.yaml").exists():
        try:
            L = yaml.safe_load((p.k / "ledger.yaml").read_text(encoding="utf-8")) or {}
        except yaml.YAMLError:
            L = {}
    claims = len(L.get("claims") or []) or min(60, max(20, chars // 1500))
    est = {
        # per-call costs measured on 21 Nov 2026 (target-aware paper, 77K characters, 6 code files): read and
        # check about 3.6K a call, attack 2.4K a group, settle 3.5K a group, the transfer card 3.5K
        "extract": int((n_parts + min(read_chars / 6000, CODE_PARTS_MAX) + 3) * 3600) if read_chars
        else int((n_parts + 1) * 3600),
        "challenge": int(-(-claims // 6) * 2400),
        "adjudicate": int((-(-claims // 6) * 2 / 4 + 1) * 3500),
        "render": 3500,
        # measured 22 Nov 2026 (target-aware paper, 3 arms, 10 questions): questions 53K for 15 calls, answer 64K,
        # grade 19K; the old formula said 65K / 112K / 20K
        "questions": int((len(question_parts(src.read_text(encoding="utf-8", errors="replace") if src.exists()
                                             else "x" * chars, code, n)) + 1) * 4000),
        "answer": int(arms * -(-n // 2) * CALL * 0.6 + (min(chars, 220000) / 11000 + 2) * CALL * 0.5),
        "grade": int(-(-n // 2) * CALL * 0.8),
    }
    st = p.state().get("stages", {})
    out = {s: (0 if st.get(s, {}).get("status") == "done" else est[s]) for s in stages if s in est}
    return {"stages": out, "total": sum(out.values()), "paper_chars": chars}


def capacity_today(key: str, models: list[str]) -> dict:
    """Free-plan tokens left today, summed over every key and model (this app's own daily count)."""
    q = load_quota()
    keys = split_keys(key)
    left = 0
    if keys and provider_of(keys[0]) is not GROQ:
        return {"left": 10 ** 12, "keys": len(keys), "models": 1}
    for k in keys:
        for m in models:
            ln = lane_name(k, m)
            if q["blocked"].get(ln, 0) > time.time():
                continue
            left += max(0, FREE_TPD - 10_000 - q["lanes"].get(ln, 0))
    return {"left": left, "keys": len(keys), "models": len(models)}


# =============================================================================== transfer check (try it)

def transfer(p: Project, key: str, model: str, scenario: str, answers: str = "") -> dict:
    sys.path.insert(0, str(FRAMEWORK))
    import transfer_prompts as tc                     # executable-paper's transfer-check rules and headings, verbatim
    usage = Usage(p.state().get("usage") or {})
    lean = bool(p.state().get("lean"))
    client = Groq(key, model, usage, max_tokens=3000 if lean else 6000,
                  router=Router([model] + [m for m in PRICES if m != model and provider_of(key) is GROQ]) if lean else None)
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
