"""Scripted stand-in for Groq's chat API, for testing Ledger Lab without a key.

Free-plan behaviour: x-ratelimit headers say 8K tokens/minute, any request estimated over 8K tokens gets HTTP 413
(so lean mode must stay under), and the very first chat call gets a 429 so the router has to switch models.
"""
import asyncio
import json
import os
import re
import sys
import uuid
from collections import defaultdict

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
import uvicorn

TPM = int(sys.argv[2]) if len(sys.argv) > 2 else 8000
app = FastAPI()
steps = defaultdict(int)
stats = {"calls": 0, "max_est": 0, "by_model": defaultdict(int), "by_key": defaultdict(int), "first429": False, "413": 0}


def hdr(model):
    return {"x-ratelimit-limit-tokens": str(TPM), "x-ratelimit-remaining-tokens": str(TPM - 500),
            "x-ratelimit-reset-tokens": "2.5s", "x-ratelimit-limit-requests": "1000",
            "x-ratelimit-remaining-requests": str(1000 - stats["by_model"][model]), "x-ratelimit-reset-requests": "8h2m"}


def call(name, **args):
    return {"id": "call_" + uuid.uuid4().hex[:8], "type": "function",
            "function": {"name": name, "arguments": json.dumps(args)}}


def reply(model, content="", calls=None):
    msg = {"role": "assistant", "content": content}
    if "gpt-oss" in model:
        msg["reasoning"] = "Mock reasoning: I look at what this part states and keep only items it supports."
    if calls:
        msg["tool_calls"] = calls
    return JSONResponse({"choices": [{"message": msg, "finish_reason": "tool_calls" if calls else "stop"}],
                         "usage": {"prompt_tokens": 1500, "completion_tokens": 300, "total_tokens": 1800}},
                        headers=hdr(model))


HEADER = """schema: claim-ledger/v1
paper: {title: Toy shrinkage paper, id: 'toy:2026', code: local zip, commit: unversioned}
notation: {k: shrinkage factor}
assumptions: []
claims: []
challenges: []
author_questions: []
transfer_card: {mechanism: shrink the mean toward zero by k, inputs_contract: [a sample], invariants_to_preserve: [k in (0,1)], validity_gate: [check k], expected_gain: lower MSE when the mean is small, known_failure_regimes: [large means], diagnostics: [compare MSE]}
"""
ASSUMPTIONS = """- id: A-IID
  text: Observations are i.i.d.
  origin: explicit
  testable: from_data
  source: [{loc: Sec 2, quote: observations are independent}]
  status: ASSUMED_EXPLICIT
"""
CLAIMS = """- id: C-SH-DEF
  text: The estimator multiplies the sample mean by k = 0.5.
  kind: design
  status: CODE_FACT
  source: [{loc: 'toy/est.py:L1-L3'}]
  evidence: [{type: code, ref: 'toy/est.py:L1-L3'}]
  depends_on: [A-IID]
- id: C-SH-MSE
  text: Shrinkage lowers MSE when the true mean is 0.
  kind: empirical
  status: MEASURED
  source: [{loc: Sec 3, quote: shrinkage helps}]
  evidence: [{type: check, ref: chk-mse}]
  depends_on: [A-IID]
- id: C-SH-ALL
  text: Shrinkage is always better.
  kind: interpretive
  status: ASSERTED
  source: [{loc: Sec 5, quote: always better}]
  evidence: [{type: proof, ref: Sec 5, note: stated without proof}]
"""
CHECK = """import json, random
from toy.est import shrink
random.seed(0)
x=[random.gauss(0,1) for _ in range(50)]
m=sum(x)/len(x)
print(json.dumps({"check": "chk-mse", "claims": ["C-SH-MSE"], "pass": abs(shrink(x)) <= abs(m), "result": shrink(x)}))
"""


@app.get("/openai/v1/models")
def models():
    return JSONResponse({"data": [{"id": m} for m in ["openai/gpt-oss-120b", "openai/gpt-oss-20b", "qwen/qwen3.8-27b"]]},
                        headers=hdr("openai/gpt-oss-120b"))


@app.get("/stats")
def get_stats():
    return stats


@app.post("/openai/v1/chat/completions")
async def chat(req: Request):
    b = await req.json()
    model = b["model"]
    await asyncio.sleep(float(os.environ.get("MOCK_DELAY", "0")))      # MOCK_DELAY=1.5 to watch a run live
    est = int((sum(len(m.get("content") or "") + len(json.dumps(m.get("tool_calls") or "")) for m in b["messages"])
               + len(json.dumps(b.get("tools") or ""))) / 3.3)
    stats["calls"] += 1
    stats["max_est"] = max(stats["max_est"], est)
    if est > TPM:
        stats["413"] += 1
        return JSONResponse({"error": {"message": f"Request too large: {est} tokens > {TPM} TPM"}}, status_code=413,
                            headers=hdr(model))
    if not stats["first429"] and b["messages"][-1]["content"] != "Reply with OK.":
        stats["first429"] = True
        return JSONResponse({"error": {"message": "Rate limit reached for model on tokens per minute (TPM)"}},
                            status_code=429, headers={**hdr(model), "retry-after": "3"})
    stats["by_model"][model] += 1
    stats["by_key"][req.headers.get("authorization", "")[-4:]] += 1
    system = b["messages"][0]["content"] if b["messages"][0]["role"] == "system" else ""
    user = next((m["content"] for m in b["messages"] if m["role"] == "user"), "")
    tools = {t["function"]["name"] for t in b.get("tools") or []}

    if "Grade answer sets blind" in system:
        ids = re.findall(r"^## (Q\d+):", user, re.M)
        letters = re.findall(r"^\[([A-Z])\] support", user, re.M)
        out = {}
        for q in ids:
            out[q] = {}
            for L in sorted(set(letters)):
                s = (ord(L) + int(q[1:])) % 3
                out[q][L] = {"score": s, "overclaim": s == 0 and L == "Y", "note": f"mock {s}"}
        return reply(model, json.dumps(out))
    if not tools and "Reply with ONLY a JSON object with two keys" in user:   # lean paper pass, one part
        i = re.search(r"Part (\d+) of", user).group(1)
        # the shapes small models really send (seen live 14 Nov 2026): a kind from the wrong list, status in the
        # wrong case, evidence as a bare string or with ref "", qualifier null, an id with spaces
        return reply(model, json.dumps({
            "assumptions": [{"id": f"A-MK-P{i}", "text": f"Mock assumption from part {i}.", "origin": "explicit",
                             "testable": "from_data_only", "kind": "statistical", "status": "explicit", "probe": None,
                             "source": [{"loc": f"part {i}", "quote": "Observations are independent"}]}],
            "claims": [{"id": f"C-MK-P{i}", "text": f"Mock claim from part {i}.", "kind": "statistical",
                        "status": "asserted", "source": [{"loc": f"part {i}", "quote": "Shrinkage helps"}],
                        "evidence": [{"type": "author", "ref": "", "note": ""}, "Theorem 1"], "qualifier": None,
                        "depends_on": [f"A-MK-P{i}", "A-NOT-THERE"], "transfer": {"portable": True, "note": None}}]}))
    if not tools and "Propose 0-3 test questions" in user:                   # lean question pass, one part
        i = int(re.search(r"Source part (\d+) of", user).group(1))
        cats = ["facts", "stated_vs_assumed", "traps", "escalation", "visitor_fit"]
        return reply(model, json.dumps([{"id": "x", "category": cats[(i * 4 + j) % 5],
                                         "question": f"Mock question {i}.{j}?", "gold": "Mock gold.",
                                         "status": "asserted", "must": ["point"], "overclaim_if": "", "where": "Sec 1"}
                                        for j in range(4)]))
    if not tools and user.startswith("Code part"):                           # lean code pass, one part
        m = re.search(r"source/code/(\S+) lines (\d+)-(\d+)", user)
        rel, a = m.group(1), m.group(2)
        cid = "C-CODE-" + re.sub(r"[^A-Za-z]", "", rel.split(".")[0]).upper()[:10] + "-L" + a
        return reply(model, json.dumps({"claims": [{"id": cid, "text": f"Mock code fact from {rel}.", "kind": "computational",
                                                    "status": "CODE_FACT", "source": [{"loc": f"{rel}:L{a}", "quote": "def"}],
                                                    "evidence": [{"type": "code", "ref": f"{rel}:L{a}"}]}]}))
    if not tools and user.startswith("Write ONE short Python check script"):  # lean checks
        ids = re.findall(r"^(C-[\w-]+) \[", user, re.M)
        script = ("import json\nprint(json.dumps({'check': 'S1_mock', 'claims': %r, 'pass': True, 'result': 1}))\n"
                  % ids[:1])
        return reply(model, "```python\n" + script + "```")
    if not tools and "Reply with ONLY a JSON object {\"answers\"" in user:  # lean answering, one batch
        ids = re.findall(r"^(Q\d+)\. ", user, re.M)
        return reply(model, json.dumps({"answers": [{"id": i, "answer": f"Mock answer to {i}", "support": "assumed",
                                                      "cite": "x"} for i in ids]}))
    if not tools and user.startswith("Claims group"):                        # lean adversary, one group
        ids = re.findall(r"^- id: (C-[\w-]+)", user, re.M) or re.findall(r"\bid: (C-[\w-]+)", user)
        ch = [{"id": "XA-ALL", "target": "C-SH-ALL" if "C-SH-ALL" in ids else ids[0], "attack": "scope_overreach",
               "argument": "Not always.", "evidence": []}] if ids else []
        return reply(model, json.dumps({"new_challenges": ch, "missed_items": [], "verified_ok": ids[1:2]}))
    if not tools and user.startswith("Mode: adjudicate. Settle"):            # lean adjudication, one group
        cid = re.search(r'"id": "(XA-[\w-]+)"', user).group(1)
        tgt = re.search(r'"target": "(C-[\w-]+)"', user).group(1)
        return reply(model, json.dumps({
            "challenges": [{"id": cid, "target": tgt, "attack": "scope_overreach", "argument": "Not always.",
                            "raised_by": "adversary", "resolution": "to_author", "resolution_note": "scope is the authors' call",
                            "author_question": "Q-SCOPE"}],
            "claims": [],
            "author_questions": [{"id": "Q-SCOPE", "question": "Is the claim meant only for small means?", "blocks": [tgt],
                                  "why_not_resolvable": "intended scope is the authors' call", "answer_format": "yes/no",
                                  "default_if_unanswered": "read it narrowly", "priority": "high"}]}))
    if not tools and user.startswith("Write the TRANSFER CARD"):              # transfer card pass
        ids = re.findall(r"^((?:C|A)-[\w-]+) \[", user, re.M)[:2] or ["C-X"]
        tag = " [" + ", ".join(ids) + "]"
        return reply(model, json.dumps({
            "mechanism": "Shrink the mean toward zero to trade bias for variance." + tag,
            "inputs_contract": ["Independent observations" + tag], "invariants_to_preserve": ["Keep k in (0, 1)" + tag],
            "validity_gate": ["Check observations are independent" + tag], "expected_gain": "Lower error; ASSERTED" + tag,
            "known_failure_regimes": ["Large true mean" + tag], "diagnostics": ["Compare error with and without" + tag]}))
    if not tools and "Pick exactly" in user:                                  # lean question pass, selection
        n = int(re.search(r"Pick exactly (\d+)", user).group(1))
        return reply(model, json.dumps(re.findall(r"^(c\d+) ", user, re.M)[:n]))
    if not tools:
        return reply(model, "Mock text: " + user[:80].replace("\n", " "))

    key = (system[:200], user.split("# Your notes so far")[0][:300])   # lean turns append notes; ignore them
    k = steps[key]
    steps[key] += 1

    if "submit_questions" in tools:
        n = int(re.search(r"Write (\d+) questions", user).group(1))
        cats = ["facts", "stated_vs_assumed", "traps", "escalation", "visitor_fit"]
        qs = [{"id": f"Q{i + 1}", "category": cats[i % 5], "question": f"Mock question {i + 1}?",
               "gold": "Mock gold.", "status": "asserted", "must": ["point"], "overclaim_if": "", "where": "Sec 1"}
              for i in range(n)]
        if k == 0:
            return reply(model, "", [call("read_file", path="source/paper.txt")])
        if k == 1:
            return reply(model, "", [call("submit_questions", questions=qs)])
        return reply(model, "", [call("finish", summary="questions done")])
    if "submit_answers" in tools:
        ids = re.findall(r"^(Q\d+)\. ", user, re.M)
        if k == 0:
            return reply(model, "", [call("list_files")])
        if k == 1:
            return reply(model, "", [call("submit_answers", answers=[{"id": i, "answer": f"Mock answer to {i}",
                                                                       "support": "assumed", "cite": "x"} for i in ids])])
        return reply(model, "", [call("finish", summary="answered")])
    if "adversary" in system.lower() and "write_file" in tools and "ledger_upsert" not in tools:
        adv = {"new_challenges": [{"id": "XA-ALL", "target": "C-SH-ALL", "attack": "scope_overreach",
                                   "argument": "Not always.", "evidence": []}],
               "disputed_resolutions": [], "missed_items": [], "author_question_audit": [], "verified_ok": ["C-SH-DEF"]}
        if k == 0:
            return reply(model, "", [call("read_file", path="output/knowledge/ledger.yaml")])
        if k == 1:
            return reply(model, "", [call("write_file", path="output/knowledge/adversary-round1.json",
                                          content=json.dumps(adv))])
        return reply(model, "", [call("finish", summary="1 challenge")])
    if "ledger_upsert" in tools:
        if "Mode: adjudicate" in user:
            ch = """- id: XA-ALL
  target: C-SH-ALL
  attack: scope_overreach
  argument: Not always.
  resolution: to_author
  author_question: Q-SCOPE
"""
            aq = """- id: Q-SCOPE
  question: Is 'always better' meant only for small means?
  blocks: [C-SH-ALL]
  why_not_resolvable: intended scope is the authors' call
  answer_format: yes/no
  default_if_unanswered: read it as small means only
  priority: high
"""
            seq = [call("note", text="adjudicating XA-ALL") if "note" in tools else call("list_files"),
                   call("ledger_upsert", section="author_questions", items_yaml=aq),
                   call("ledger_upsert", section="challenges", items_yaml=ch),
                   call("finish", summary="XA-ALL to author")]
            return reply(model, "", [seq[min(k, 3)]])
        if "(fix)" in user or "no longer validates" in user:
            return reply(model, "", [call("finish", summary="nothing to fix")])
        seq = [call("read_file", path="source/paper.txt"),
               call("write_file", path="output/knowledge/ledger.yaml", content=HEADER),
               call("ledger_upsert", section="assumptions", items_yaml=ASSUMPTIONS),
               call("write_file", path="output/knowledge/checks/mse.py", content=CHECK),
               call("run_python", path="output/knowledge/checks/mse.py",
                    save_stdout_to="output/knowledge/checks/mse_results.jsonl"),
               call("ledger_upsert", section="claims", items_yaml=CLAIMS),
               call("validate_ledger"),
               call("finish", summary="1 assumption, 3 claims, 1 check")]
        if "note" in tools and k == 2:
            return reply(model, "noting", [call("note", text="header written; next assumptions")])
        kk = k if not ("note" in tools and k > 2) else k - 1
        return reply(model, "", [seq[min(kk, len(seq) - 1)]])
    return reply(model, "", [call("finish", summary="nothing")])


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=int(sys.argv[1]) if len(sys.argv) > 1 else 8765, log_level="warning")
