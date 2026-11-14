# Ledger Lab

> **Just opened a Codespace?** If VS Code asks whether you trust the authors of the files, click **Trust Folder & Continue**. A start page with your app link then opens next to this one.

Give it a paper and its code. Ledger Lab builds a **verified claim ledger** with agents running on [Groq](https://console.groq.com), then **tests whether the ledger is any good** with the protocol from *Answering to Two Parties* (Study 1), then lets you **try the method on your own problem**.

Everything runs in your own Codespace or on your laptop. Your Groq key stays in your browser tab and in memory during a run. It is never written to disk.

## Start

**Front page for students:** <https://ledger-lab-columbia.vercel.app> (the static page in `site/`, deployed to the Vercel project `ledger-lab`). It explains the steps and has an *Open in GitHub Codespaces* button. The full app cannot run on Vercel itself (runs take minutes and execute the authors' code), so it runs in each student's Codespace. The button opens a Codespace on `main`. After changing `site/`, redeploy it to that project.

**In a Codespace (nothing to install).** Click **Code → Codespaces → Create codespace** on this repository. On the create page, paste your Groq key into the `GROQ_API_KEY` secret (required). `GROQ_API_KEY_2` is optional, for a key from a second Groq organisation. When the Codespace opens, click **Trust Folder & Continue** if asked. A start page (`START_HERE.md`, written by `scripts/codespace_welcome.sh` from `scripts/start_here.md`) opens with an **Open Ledger Lab** link to this Codespace's app; the terminal prints the same link. The badge at the top of the app should read *key from Codespace secret*. Without the secret, paste a key at the top of the page instead.

**On your laptop.** Python 3.10+ and `poppler` (for `pdftotext`; optional, the app falls back to `pypdf`).
```bash
git clone <this repository> ledger-lab && cd ledger-lab
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python lab/app.py                                      # open http://127.0.0.1:8000
```

**A Groq key.** Sign up at <https://console.groq.com>, open **API Keys**, create one. The free plan works (see below). A second key from another Groq organisation doubles the daily budget: paste both, separated by a comma. The team's guide to keys and credits: `docs/GROQ.md` in [executable-paper](https://github.com/TZstats-Columbia/executable-paper).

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

Free plan, per model (measured from Groq's headers on 13 November 2026): gpt-oss-120b, gpt-oss-20b and qwen3.8-27b each allow **8K tokens per minute** and **1K requests per day**, and Groq's docs give **200K tokens per day**. The minute window refills continuously (about 133 tokens a second). Only the prompt has to fit under 8K; the completion cap does not count against it. The page reads your limits when you click **Check key** and picks a harness:

| | Full (Developer plan) | Lean (free plan) |
|---|---|---|
| How the work is done | agents with tools, each with its whole conversation (trimmed past ~85K tokens) | **the harness drives every step**, one bounded request at a time: each part of the paper (~6K characters) and of the code gets one call that returns ledger items, a check script is written and run, each group of claims gets one adversary call and each group of challenges one adjudication call, and every result is merged only if the ledger still validates. Free agents on 8K-token turns re-read page 1 and saved nothing (live: 55 turns, 0 claims), so lean mode does not use them |
| Answering the test | each arm reads its own folder | every arm gets the passages of its own material that share the most words with the questions (about 7K characters), the same retrieval for every arm |
| Models | the one you pick | the router **alternates** every request across all three models, and across every key you give |
| Evaluation | 25 questions, five arms | 10 questions, three arms (closed, summary, ledger) by default; each batch of questions goes to one model, **the same model in every arm**, so arms stay comparable; grading is pinned to one model |
| Out of quota | — | the step pauses and keeps its progress; run it again after the daily reset |

### Rate limits: what keeps a first run from being refused

- **The router books capacity before it sends.** It knows each lane's (key + model) minute window from Groq's headers, books the request's tokens, and picks the least recently used lane that has room. When every lane is full it waits a few seconds instead of sending and being refused. A live run of 55 calls got no 429 at all.
- **Several keys.** Paste keys separated by commas, or put `GROQ_API_KEY_2` (and `_3` ...) in `.env`. Only keys from **different Groq organisations** add quota; two keys of one organisation share it.
- **Every model is probed at Check key** (one tiny request per key and model), so the router starts with real limits, and a model or key that is out for the day is known before the run starts.
- **A plan before each run.** The page estimates the tokens the steps need and compares them with what your keys have left today. If it will not fit, it says so before you start, and the run pauses cleanly when the budget runs out.
- **A daily limit is remembered** across restarts of the app (`workspaces/_quota.json`), and a request Groq calls too large is retried with less context instead of failing the step.
- **No step can loop.** Every lean step is a fixed number of calls set by the paper's and the code's size, so the plan line is close to what a run spends, and nothing re-reads. (The agent loop that the full harness uses also has a read guard now: it tracks what was read, refuses re-reads of the same pages, makes an agent save before reading on, and refuses a whole-file rewrite of `ledger.yaml` that would drop items.)

The sidebar shows **today's budget** per model, summed over your keys: tokens used and left, requests left, and this minute's room. Daily tokens are counted by Ledger Lab itself (Groq sends no daily-token header), so use of the same key elsewhere is not included.

Rough sizes: see the plan line at the start of each run. A full lean run on a 20-page paper is about 0.5-0.7M tokens, which fits in one day with two keys from different organisations (about 1.1M a day), or takes two days with one key. On the Developer plan it costs well under a dollar ($0.15 / $0.60 per million input / output tokens for gpt-oss-120b).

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
The mock enforces the free plan's 8K-token request limit and sends one 429, so the run exercises lean mode, the router's model switch, the harness's paper and question passes, the pause after the test is written, grading and the report. Add `E2E_KEYS="gsk_a,gsk_b"` to the last command to exercise two keys. `LEDGER_LAB_WORKSPACES` keeps the mock's projects and quota counts out of your real `workspaces/`.
