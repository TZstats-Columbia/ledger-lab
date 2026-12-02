"""Ledger Lab: a web front end for building and testing claim ledgers with Groq.

    pip install -r requirements.txt
    python lab/app.py                 # then open http://127.0.0.1:8000

The Groq key is sent by the browser with each request that needs it and kept in memory only for the run
in progress. It is never written to disk. If .env holds GROQ_API_KEY (and optionally GROQ_API_KEY_2 and so on,
for keys from other Groq organisations), those are used when the page sends none.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import sys
from pathlib import Path

import yaml
from fastapi import FastAPI, File, Form, Header, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from sse_starlette.sse import EventSourceResponse

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pipeline as P  # noqa: E402
from groq_client import PRICES, GroqError, check_key, quota_report, resolve_model, split_keys  # noqa: E402
from providers import env_keys as _env_keys, provider_of  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
STATIC = Path(__file__).resolve().parent / "static"
app = FastAPI(title="Ledger Lab")
app.mount("/static", StaticFiles(directory=STATIC), name="static")
RUNNERS: dict[str, P.Runner] = {}


def _load_dotenv():
    f = ROOT / ".env"
    if f.exists():
        for line in f.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_load_dotenv()


def _key(header: str | None) -> str:
    k = (header or "").strip() or _env_keys()
    if not k:
        raise HTTPException(400, "No API key. Paste it in the box at the top of the page.")
    return k


def _project(pid: str) -> P.Project:
    p = P.Project(pid)
    if not p.state_path.exists() or "/" in pid or "\\" in pid or ".." in pid:
        raise HTTPException(404, "no such project")
    return p


@app.get("/")
def index():
    # stamp the script and stylesheet with their modification time, so a browser never runs a stale copy
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    for name in ("app.js", "app.css"):
        v = int((STATIC / name).stat().st_mtime)
        html = html.replace(f"/static/{name}", f"/static/{name}?v={v}")
    return Response(html, media_type="text/html", headers={"Cache-Control": "no-cache"})


@app.get("/api/config")
def config():
    return {"models": list(PRICES), "default_model": os.environ.get("GROQ_MODEL", "openai/gpt-oss-120b"),
            "key_in_env": bool(_env_keys()), "env_provider": provider_of(split_keys(_env_keys())[0]).id if _env_keys() else None, "in_codespace": os.environ.get("CODESPACES") == "true", "keys_in_env": len(split_keys(_env_keys())), "arms": P.ARMS, "stages": P.STAGES,
            "stage_titles": P.STAGE_TITLES, "build_stages": P.BUILD_STAGES, "eval_stages": P.EVAL_STAGES,
            "categories": P.CATEGORIES}


@app.post("/api/check-key")
async def api_check_key(request: Request, x_groq_key: str | None = Header(None)):
    body = await request.json()
    try:
        return await asyncio.to_thread(check_key, _key(x_groq_key), body.get("model") or "openai/gpt-oss-120b")
    except GroqError as e:
        raise HTTPException(400, str(e))


@app.get("/api/quota")
def quota(x_groq_key: str | None = Header(None)):
    """Today's Groq budget per model for the keys in use (the page's, else .env's): tokens this app used (Groq
    sends no tokens-per-day header), plus what the latest rate-limit headers said about the minute window."""
    keys = split_keys((x_groq_key or "").strip() or _env_keys())
    return quota_report(keys or None)


@app.get("/api/projects")
def projects():
    return P.list_projects()


@app.post("/api/projects")
async def new_project(name: str = Form(""), paper_url: str = Form(""), code_url: str = Form(""),
                      paper: UploadFile | None = File(None), code_zip: UploadFile | None = File(None),
                      ledger: UploadFile | None = File(None)):
    pdf = await paper.read() if paper and paper.filename else None
    cz = await code_zip.read() if code_zip and code_zip.filename else None
    ly = await ledger.read() if ledger and ledger.filename else None
    if pdf is not None and not pdf.startswith(b"%PDF"):
        raise HTTPException(400, "The paper file is not a PDF.")
    try:
        p = await asyncio.to_thread(P.create_project, name, pdf, paper_url, cz, code_url, ly)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(400, f"Could not set up the project: {e}")
    return {"id": p.id}


@app.get("/api/samples")
def samples():
    return P.list_samples()


@app.post("/api/samples/{name}/open")
def open_sample(name: str):
    try:
        return {"id": P.open_sample(name).id}
    except ValueError as e:
        raise HTTPException(404, str(e))


@app.get("/api/projects/{pid}")
def project(pid: str):
    p = _project(pid)
    st = p.state()
    st["running"] = pid in RUNNERS and RUNNERS[pid].is_alive()
    st["health"] = P.ledger_health(p)
    files = []
    for f in sorted(p.root.rglob("*")):
        rel = f.relative_to(p.root).as_posix()
        if f.is_file() and not rel.startswith(("source/code/", "arms/raw/code/", "logs/")) and "_scratch" not in rel:
            files.append({"path": rel, "size": f.stat().st_size})
    st["files"] = files
    st["has"] = {n: (p.root / n).exists() for n in ("eval/questions.json", "eval/report.json", f"{P.K}/ledger.yaml",
                                                    f"{P.K}/ledger-v1.yaml", "transfer/framing.md")}
    return st


@app.post("/api/projects/{pid}/run")
async def run(pid: str, request: Request, x_groq_key: str | None = Header(None)):
    p = _project(pid)
    if pid in RUNNERS and RUNNERS[pid].is_alive():
        raise HTTPException(409, "This project is already running.")
    if p.state().get("sample"):
        raise HTTPException(400, "This is a saved sample run; it replays but does not run. Start a new paper to build one.")
    body = await request.json()
    stages = [s for s in body.get("stages", []) if s in P.STAGES]
    if not stages:
        raise HTTPException(400, "no stages given")
    key = _key(x_groq_key)
    try:
        model = await asyncio.to_thread(resolve_model, key, body.get("model"))
    except GroqError as e:
        raise HTTPException(400, str(e))
    r = P.Runner(p, stages, key, model, body.get("options") or {})
    RUNNERS[pid] = r
    r.start()
    return {"started": stages}


@app.post("/api/projects/{pid}/plan")
async def plan(pid: str, request: Request, x_groq_key: str | None = Header(None)):
    """Tokens the given stages should need on the free plan, against what the keys have left today."""
    p = _project(pid)
    body = await request.json()
    stages = [s for s in body.get("stages", []) if s in P.STAGES]
    models = body.get("router_models") or list(PRICES)
    est = P.estimate_run(p, stages, body.get("options") or {})
    cap = P.capacity_today(_key(x_groq_key), [m for m in models if m in PRICES])
    return {"estimate": est, "capacity": cap, "fits": est["total"] <= cap["left"]}


@app.post("/api/projects/{pid}/stop")
def stop(pid: str):
    _project(pid)
    if pid in RUNNERS:
        RUNNERS[pid].cancel.set()
    return {"stopping": True}


@app.get("/api/projects/{pid}/events")
async def events(pid: str, request: Request, offset: int = 0):
    p = _project(pid)

    async def gen():
        nonlocal offset
        while True:
            if await request.is_disconnected():
                break
            evs, n = p.events(offset)
            for e in evs:
                yield {"event": "log", "data": json.dumps(e, ensure_ascii=False)}
            offset = n
            running = pid in RUNNERS and RUNNERS[pid].is_alive()
            yield {"event": "tick", "data": json.dumps({"offset": offset, "running": running})}
            await asyncio.sleep(1.5)

    return EventSourceResponse(gen())


@app.get("/api/projects/{pid}/file")
def file(pid: str, path: str):
    p = _project(pid)
    fp = (p.root / path).resolve()
    if not str(fp).startswith(str(p.root.resolve())) or not fp.is_file():
        raise HTTPException(404, "no such file")
    if fp.name == "mapping-private.json":
        raise HTTPException(403, "the blind mapping is shown in the report once grading is done")
    if fp.suffix == ".pdf":
        return FileResponse(fp, media_type="application/pdf")
    return PlainTextResponse(fp.read_text(encoding="utf-8", errors="replace"))


@app.get("/api/projects/{pid}/ledger")
def ledger(pid: str, which: str = "ledger.yaml"):
    p = _project(pid)
    if which not in ("ledger.yaml", "ledger-v1.yaml"):
        raise HTTPException(400, "bad ledger name")
    f = p.k / which
    if not f.exists():
        return JSONResponse(None)
    try:
        return yaml.safe_load(f.read_text(encoding="utf-8"))
    except yaml.YAMLError as e:
        raise HTTPException(500, f"ledger does not parse: {e}")


@app.get("/api/projects/{pid}/stats")
def stats(pid: str):
    """Input size, output sizes, tokens spent per stage and model, and how much smaller the kit is."""
    return P.run_stats(_project(pid))


@app.get("/api/projects/{pid}/kit.zip")
def kit(pid: str):
    p = _project(pid)
    if not (p.k / "ledger.yaml").exists():
        raise HTTPException(404, "no ledger yet")
    if not (p.k / "reuse-checklist.md").exists():
        P.write_kit(p)
    name = re.sub(r"[^A-Za-z0-9_-]+", "-", p.state().get("name") or pid).strip("-")[:60] or pid
    return Response(P.kit_zip(p), media_type="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="{name}-transfer-kit.zip"'})


@app.put("/api/projects/{pid}/questions")
async def save_questions(pid: str, request: Request):
    p = _project(pid)
    body = await request.json()
    qs = body.get("questions")
    errs = P.validate_questions(qs)
    if errs:
        raise HTTPException(400, "; ".join(errs[:8]))
    (p.root / "eval" / "questions.json").write_text(json.dumps(qs, indent=2, ensure_ascii=False), encoding="utf-8")
    locked = bool(body.get("lock"))
    if locked:
        for f in ("answers", ):
            d = p.root / "eval" / f
            if d.exists() and any(d.iterdir()):
                p.event("warn", "Questions changed after some arms answered: re-run 'Arms answer' with "
                                "'answer again' ticked so every arm sees the same test.")
    p.update(questions_locked=locked)
    p.event("info", "questions locked" if locked else "questions saved (not locked)")
    return {"locked": locked}


@app.post("/api/projects/{pid}/transfer")
async def api_transfer(pid: str, request: Request, x_groq_key: str | None = Header(None)):
    p = _project(pid)
    body = await request.json()
    try:
        return await asyncio.to_thread(P.transfer, p, _key(x_groq_key), resolve_model(_key(x_groq_key), body.get("model")),
                                       body.get("scenario", ""), body.get("answers", ""))
    except Exception as e:  # noqa: BLE001
        raise HTTPException(400, str(e))


if __name__ == "__main__":
    import uvicorn

    host = os.environ.get("HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", "8000"))
    print(f"Ledger Lab on http://{host}:{port}  (Ctrl+C to stop)")
    uvicorn.run(app, host=host, port=port, log_level="warning")
