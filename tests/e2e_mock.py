"""End-to-end drive of Ledger Lab against the mock Groq server (no key, no cost).

    python tests/mock_groq.py 8765 &
    LEDGER_LAB_WORKSPACES=/tmp/ll-mock GROQ_BASE_URL=http://127.0.0.1:8765/openai/v1 PORT=8011 python lab/app.py &
    python tests/e2e_mock.py http://127.0.0.1:8011 http://127.0.0.1:8765
"""
import io
import json
import os
import sys
import time
import zipfile

import fitz
import requests

APP = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8011"
MOCK = sys.argv[2] if len(sys.argv) > 2 else "http://127.0.0.1:8765"
H = {"X-Groq-Key": os.environ.get("E2E_KEYS", "gsk_mock_not_real")}   # E2E_KEYS="gsk_a,gsk_b" tests two keys

doc = fitz.open()
for i in range(3):
    pg = doc.new_page()
    pg.insert_text((50, 72), f"Toy shrinkage paper, page {i + 1}. Observations are independent. Shrinkage helps. "
                             "It is always better. " * 3, fontsize=9)
pdf = doc.tobytes()
zbuf = io.BytesIO()
with zipfile.ZipFile(zbuf, "w") as z:
    z.writestr("toy-repo/toy/__init__.py", "")
    z.writestr("toy-repo/toy/est.py", "def shrink(x, k=0.5):\n    m = sum(x) / len(x)\n    return k * m\n")

r = requests.post(f"{APP}/api/check-key", json={"model": "openai/gpt-oss-120b"}, headers=H).json()
print("check-key:", {k: r[k] for k in ("ok", "provider", "tpm", "free_tier_likely", "router_models")})
pid = requests.post(f"{APP}/api/projects", data={"name": "Toy"}, files={"paper": ("p.pdf", pdf, "application/pdf"),
                    "code_zip": ("c.zip", zbuf.getvalue(), "application/zip")}).json()["id"]
print("project", pid)


def wait(label):
    for _ in range(600):
        st = requests.get(f"{APP}/api/projects/{pid}").json()
        if not st["running"]:
            break
        time.sleep(1)
    print(f"--- {label}:", {k: v.get("status") for k, v in st["stages"].items()})
    for k, v in st["stages"].items():
        if v.get("error"):
            print("   ERROR", k, v["error"])
    return st


requests.post(f"{APP}/api/projects/{pid}/run", headers=H,
              json={"stages": ["extract", "challenge", "adjudicate", "render"], "model": "openai/gpt-oss-120b",
                    "options": {}}).raise_for_status()
time.sleep(1)
st = wait("build")
h = st["health"]
print("health:", {k: h[k] for k in ("claims", "assumptions", "by_status", "checks", "checks_passed", "challenges",
                                    "author_questions", "valid", "evidence_problems")}, "lean:", st.get("lean"))
stats = requests.get(f"{APP}/api/projects/{pid}/stats").json()
print("stats:", {"input": stats["input"]["tokens"], "outputs": stats["output_tokens"], "compression": stats["compression"],
                 "build_tokens": stats["spent"]["build_tokens"]})
kz = zipfile.ZipFile(io.BytesIO(requests.get(f"{APP}/api/projects/{pid}/kit.zip").content))
print("kit.zip:", sorted(kz.namelist())[:12])
assert {"transfer-kit/START-HERE.md", "transfer-kit/source.json", "transfer-kit/.claude/skills/use-this-method/SKILL.md",
        "transfer-kit/.claude/skills/reproduce-a-result/SKILL.md"} <= set(kz.namelist()), "the kit zip lacks the skills"
card = requests.get(f"{APP}/api/projects/{pid}/file", params={"path": "output/knowledge/transfer-card.md"}).text
assert "## Mechanism" in card and "## Go / no-go gate" in card, card[:400]
evs = [json.loads(x) for x in requests.get(f"{APP}/api/projects/{pid}/file", params={"path": "events.jsonl"}).text.splitlines()]
kinds = {}
for e in evs:
    kinds[e["kind"]] = kinds.get(e["kind"], 0) + 1
print("event kinds:", kinds)
dropped = [e["msg"] for e in evs if e["kind"] == "warn" and ("kept " in e["msg"] or "did not validate" in e["msg"] or "skipped" in e["msg"])]
assert not dropped, "items were dropped or parts skipped: " + " | ".join(dropped)[:400]
assert kinds.get("error", 0) == 0, "an error event was logged"
print("no dropped items, no repairs needed, no errors")
print("phases:", sorted({e["data"]["phase"] for e in evs if e["kind"] == "step"}))
print("results:", [e["msg"][:90] for e in evs if e["kind"] == "result"])
requests.post(f"{APP}/api/projects/{pid}/run", headers=H, json={"stages": ["questions", "answer", "grade"],
              "model": "openai/gpt-oss-120b", "options": {"lean": True, "n_questions": 10}}).raise_for_status()
time.sleep(1)
wait("questions (should pause)")
qs = json.loads(requests.get(f"{APP}/api/projects/{pid}/file", params={"path": "eval/questions.json"}).text)
qs[0]["gold"] = "Edited gold."
print("lock:", requests.put(f"{APP}/api/projects/{pid}/questions", json={"questions": qs, "lock": True}).json())
requests.post(f"{APP}/api/projects/{pid}/run", headers=H, json={"stages": ["answer", "grade"],
              "model": "openai/gpt-oss-120b", "options": {"lean": True,
                                                          "arms": ["closed", "summary", "ledger"]}}).raise_for_status()
time.sleep(1)
st = wait("answer+grade")
rep = json.loads(requests.get(f"{APP}/api/projects/{pid}/file", params={"path": "eval/report.json"}).text)
print("report:", rep["headline"], "|", rep["verdict"])
for f in rep["findings"]:
    print("  -", f[:140])
q = requests.get(f"{APP}/api/quota").json()
print("quota:", {m: (v["used_today"], v["daily_budget"], v["rpd_left"], v["tpm_left"]) for m, v in q["models"].items()})
print("cost:", st["usage"].get("_total"))
print("mock:", requests.get(f"{MOCK}/stats").json())
print("PID", pid)
