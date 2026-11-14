# Ledger Lab

Give it a paper and its code. Ledger Lab builds a **verified claim ledger** with agents running on [Groq](https://console.groq.com), then **tests whether the ledger is any good** with the protocol from *Answering to Two Parties* (Study 1), then lets you **try the method on your own problem**.

Everything runs in your own Codespace or on your laptop. Your Groq key stays in your browser tab and in memory during a run. It is never written to disk.

## Start

**In a Codespace (nothing to install).** Click **Code → Codespaces → Create codespace** on this repository. When it opens, the app is already running: open the **Ports** tab and click the globe icon next to port 8000. Paste your Groq key at the top of the page.

**On your laptop.** Python 3.10+ and `poppler` (for `pdftotext`; optional, the app falls back to `pypdf`).
```bash
git clone <this repository> ledger-lab && cd ledger-lab
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python lab/app.py                                      # open http://127.0.0.1:8000
```

**A Groq key.** Sign up at <https://console.groq.com>, open **API Keys**, create one. The free plan works (see below). The team's guide to keys and credits: `docs/GROQ.md` in [executable-paper](https://github.com/TZstats-Columbia/executable-paper).

## What you do

1. **New paper.** Paste an arXiv link (or upload the PDF) and the GitHub link to the authors' code (or upload a zip).
2. **Build ledger.** Four steps, each an agent with tools:

   | Step | Who | Output |
   |---|---|---|
   | Extract and check | extractor agent; runs the authors' code | `ledger.yaml` with every claim and assumption and its status; check scripts and results; frozen as `ledger-v1.yaml` |
   | Adversary | a second agent, fresh context, told to break the ledger | `adversary-round1.json` |
   | Adjudicate | extractor agent | each challenge settled by evidence, or turned into an author question |
   | Packet | scripts | `author-questions.md`, `transfer-card.md`, `method_digest.md`, ledger health |

3. **Write the test.** An independent agent that never sees the ledger writes questions with gold answers: facts, stated vs. assumed, traps, escalation, visitor fit. **You review the gold answers and lock them.** A wrong gold answer makes every score on that question meaningless.
4. **Answer and grade.** Each arm answers the same questions from its own material only, then a blind grader scores every answer 0–2 and flags overclaims:

   | Arm | Material |
   |---|---|
   | closed | one paragraph about the paper |
   | summary | a one-pass summary of the paper, no checks, no adversary |
   | ledger | the ledger frozen before the adversary |
   | package | the final ledger, author questions, transfer card and digest |
   | raw | the paper text and the authors' code |

5. **Read the report.** Scores, overclaims, tokens per arm, a per-question heat map, and a plain reading:
   - **ledger vs. summary**: does verification beat a plain summary? (In the paper: 50 vs 38, and 0 vs 3 overclaims.)
   - **ledger vs. raw**: does the ledger keep what matters at a fraction of the reading?
   - **closed-book ceiling**: if closed book scores near the top, the questions test general knowledge, not the paper. Rewrite them around facts only this paper, or a check, can give.
6. **Try it.** Describe your own problem. The consultant sees only the transfer card and digest, and labels everything it carries over with its ledger status.

## Groq's free plan, and how the harness copes

Free plan, per model (console.groq.com/docs/rate-limits, November 2026): gpt-oss-120b, gpt-oss-20b and qwen3.8-27b each allow **8K tokens per minute** and **200K tokens per day** (30 requests per minute, 1K per day). A single request larger than 8K tokens is refused. The page reads your limits when you click **Check key** and picks a harness:

| | Full (Developer plan) | Lean (free plan) |
|---|---|---|
| Each turn sends | the whole conversation (trimmed past ~85K tokens) | a short rules card, the task, the agent's own notes, and only the latest tool result: always under the minute limit |
| Memory | the conversation | a `note` tool and the files the agent writes |
| Models | the one you pick | build steps rotate across all three models; a router reads Groq's rate-limit headers and counts each model's daily tokens, and sends each request where there is room |
| Evaluation | 25 questions, five arms | 10 questions, three arms (closed, summary, ledger) by default; arms and grader pinned to one model so the comparison is fair |
| Out of quota | — | the step pauses and keeps its progress; run it again after the daily reset |

The sidebar shows **today's budget** per model: tokens used and left of the 200K, requests left, and this minute's room. Daily tokens are counted by Ledger Lab itself (Groq sends no daily-token header), so use of the same key elsewhere is not included.

Rough sizes: a full build plus a quick test is about 0.5–1M tokens. On the free plan that is one to two days of quota. On the Developer plan it costs well under a dollar ($0.15 / $0.60 per million input / output tokens for gpt-oss-120b).

## Caveats

- **The checks run code.** The extractor and the adversary run the authors' code and scripts they write themselves, in your Codespace or on your machine. Use papers whose code you would run yourself. In a Codespace that code runs in a throwaway container.
- **One model family throughout.** The questions, gold answers, ledger and grades all come from models of the same family unless you edit the questions. Treat the scores as a screen and read the overclaims yourself.
- **Small models build weaker ledgers** than the large model the paper used. That is part of what the test measures.

## Layout

```
lab/                 the app: app.py (server), pipeline.py (stages, metrics, report), agent.py (the loop, full and lean),
                     tools.py (file, search, Python and ledger tools, confined to one project), groq_client.py (client, router,
                     budget), prompts/, static/ (the page)
framework/           a pinned copy of the executable-paper framework: the claim-ledger skill (rules, schema, templates,
                     scripts), the extractor and adversary prompts, the transfer-check prompts. SOURCE.md says which commit.
scripts/sync_framework.py   refresh framework/ from a clone of executable-paper
tests/               a mock Groq server and an end-to-end run against it (no key, no cost)
workspaces/          your projects (git-ignored)
```

To change the method, change it in executable-paper and run `python scripts/sync_framework.py ../executable-paper`. Do not edit `framework/` here.

## Test without a key

```bash
python tests/mock_groq.py 8765 &                                     # add 250000 as a second argument to mimic a paid plan
GROQ_BASE_URL=http://127.0.0.1:8765/openai/v1 PORT=8011 python lab/app.py &
python tests/e2e_mock.py http://127.0.0.1:8011 http://127.0.0.1:8765
```
The mock enforces the free plan's 8K-token request limit and sends one 429, so the run exercises lean mode, the router's model switch, the pause after the test is written, grading and the report.
