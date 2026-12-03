# Ledger Lab

> **Just opened a Codespace?** If VS Code asks whether you trust the authors of the files, click **Trust Folder & Continue**. A start page with your app link then opens next to this one.

Give it a paper and its code. Agents on [Groq](https://console.groq.com) (or with your OpenAI, Anthropic, Gemini or OpenRouter key) build a **verified claim ledger**: every claim and assumption with its quote, checked against the authors' code where they can, attacked by a second agent and settled from the evidence. You get the ledger back with a **transfer kit** for reusing the method: a transfer card, a reuse checklist, a code map and a compact digest. The ledger is the paper and code reorganised, plus more: the same claims, assumptions and code facts in about a tenth of the tokens, each pointing to its passage or line, plus statuses, checks, challenges and author questions. It is an add-on that helps a small model find and use the right parts of the paper and code, not a replacement for them. One click runs it all, and the page shows each step as it works. An optional test, the protocol from *Answering to Two Parties* (Study 1), measures whether the ledger helps.

Everything runs in your own Codespace or on your laptop. Your key stays in your browser tab and in memory during a run. It is never written to disk.

## Start

**Front page for students:** <https://ledger-lab-columbia.vercel.app> (the static page in `site/`, deployed to the Vercel project `ledger-lab`). It explains the steps and has an *Open in GitHub Codespaces* button. The full app cannot run on Vercel itself (runs take minutes and execute the authors' code), so it runs in each student's Codespace. The button opens a Codespace on `main`. After changing `site/`, redeploy it to that project.

**In a Codespace (nothing to install).** Click **Code → Codespaces → Create codespace** on this repository. On the create page, paste your Groq key into the `GROQ_API_KEY` secret (or an OpenAI key into `OPENAI_API_KEY`). `GROQ_API_KEY_2` is optional, for a key from a second Groq organisation. When the Codespace opens, click **Trust Folder & Continue** if asked. A start page (`START_HERE.md`, written by `scripts/codespace_welcome.sh` from `scripts/start_here.md`) opens with an **Open Ledger Lab** link to this Codespace's app; the terminal prints the same link. The badge at the top of the app should read *key from Codespace secret*. Without the secret, paste a key at the top of the page instead.

**On your laptop.** Python 3.10+ and `poppler` (for `pdftotext`; optional, the app falls back to `pypdf`).
```bash
git clone <this repository> ledger-lab && cd ledger-lab
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python lab/app.py                                      # open http://127.0.0.1:8000
```

**A Groq key.** Sign up at <https://console.groq.com>, open **API Keys**, create one. The free plan works (see below). A second key from another Groq organisation doubles the daily budget: paste both, separated by a comma.

**Another service's key.** The key box also takes an OpenAI, Anthropic, Gemini or OpenRouter key, recognised by how it starts. The page then lists that service's chat models and picks a small current one; choose another in the menu. Use keys from one service at a time. In a Codespace or `.env`, set `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY` or `OPENROUTER_API_KEY`. Any other OpenAI-compatible service works with `LLM_BASE_URL`, `LLM_API_KEY` and `LLM_MODEL` (see `.env.example`). These runs use the same small, bounded requests as the free plan, on one model, with no daily budget. **The service bills your account**: a build is about 135K tokens on gpt-oss, and more on a model that thinks at length. The app counts tokens but does not know these services' prices, so it shows no cost for them. Groq is what Ledger Lab has been tuned and measured on.

**Teaching it live.** [`teaching/live-session-deck-prompt.md`](teaching/live-session-deck-prompt.md) has a prompt for Claude Design that makes a slide deck for a 75-minute hands-on class, alternating teaching slides with "Do it now" steps in the app. [`teaching/live-session-deck.md`](teaching/live-session-deck.md) is the deck as taught, slide by slide with speaker notes, including the slide on what the ledger is: the paper and code reorganised, plus more, used next to them rather than instead of them. [`teaching/using-the-kit.md`](teaching/using-the-kit.md) walks through using the downloaded kit with Claude (the student page's [walkthrough](https://ledger-lab-columbia.vercel.app/tutorial.html) has the screenshots). [`teaching/after-the-kit.md`](teaching/after-the-kit.md) is what comes after the kit: checking the ledger, checking the fit to your problem, changing the method, a pilot and a reuse note.

## What you do

1. **New paper.** Paste an arXiv link (or upload the PDF) and the GitHub link to the authors' code (or upload a zip). Click **Build the ledger**. That is the last click: the build starts as soon as the paper and code are downloaded.
2. **Watch it run.** Six steps light up as they work, with live counts of claims, assumptions, checks, challenges, tokens and time:

   | Step | What happens | What it writes |
   |---|---|---|
   | Read the paper | each part of the paper (about 6,000 characters) becomes new claims and assumptions, each with a quote and a status | `ledger.yaml` |
   | Read the code | each part of each code file, with line numbers, becomes code facts; places where the code disagrees with the paper get a `-CODE` claim | `ledger.yaml` |
   | Run checks | one short script imports the authors' functions to test central claims; a passing check makes a claim MEASURED | `checks/`, then `ledger-v1.yaml` (frozen) |
   | Attack | a second agent attacks the claims six at a time, next to the paper text around their quotes | `adversary-round1.json` |
   | Settle | each challenge is upheld, narrowed, downgraded or sent to the authors | `ledger.yaml`, author questions |
   | Package the kit | one call writes the transfer card from the ledger, citing ids on every line; the rest is rearranged from the ledger with no model | the kit below |

   The **Activity** feed says what each part produced (with the new items and their statuses), shows the start of the model's own reasoning for each call, groups rate-limit pauses into one line that says which model is waiting and why, and adds a short **What happened** card when each stage finishes.
3. **Take the kit.** Tabs show each file; **Download the kit** gives them all as a zip:

   | File | What it is |
   |---|---|
   | `transfer-card.md` | what the method needs, what must not change, a go / no-go gate, the expected gain, where it breaks, and what to run afterwards |
   | `reuse-checklist.md` | assumptions to confirm (with how to check each), what you can rely on, what to treat with care, paper-vs-code differences, open author questions |
   | `code-map.md` | what the code does, file by file with line numbers |
   | `method_digest.md` | the whole ledger as compact text, for an assistant to read first, next to the paper and code |
   | `author-questions.md`, `ledger.yaml`, `ledger-v1.yaml`, `checks/`, `stats.json` | the rest |

   The zip also has `source.json` (the paper's title and link, the repository link and the commit), `START-HERE.md` and two guided skills for Claude (from `kit/`), which ask one question at a time:

   - [`use-this-method`](kit/.claude/skills/use-this-method/SKILL.md): does the method fit your problem? Ends with a decision, a pilot plan and a reuse note.
   - [`reproduce-a-result`](kit/.claude/skills/reproduce-a-result/SKILL.md): is the ledger enough to rebuild a function? It writes the function from the kit alone, freezes it, and only then gets the authors' code and scores the two against each other. It is a simple, single-agent version of the reproduction step in executable-paper: one function, one attempt, and the blindness rests on instructions plus a hash check, not on a sandbox.

   The **Overview** tab shows how much smaller the outputs are than the paper and code, the tokens spent by step and by model, and how many reads of the digest pay back the build.
4. **Optional: test it.** The **Test it** tab runs Study 1: an independent agent that never sees the ledger writes questions with gold answers; **you review the gold answers and lock them**; then *closed book* (one paragraph), an *unverified summary* and the *ledger* answer from their own material only, and a blind grader scores every answer 0–2 and flags overclaims. Five arms (adding the final package and the raw paper and code) on the Developer plan. On one free key the test usually needs a second day or a second key.

## Saved sample runs (no key needed)

The home page lists finished builds shipped in `samples/`. **Open and replay** copies one into your projects and replays its build step by step in the live view, then shows its ledger, kit and overview, without a key or any tokens. A sample replays; it cannot be re-run.

To add one: build a paper, then `python scripts/save_sample.py workspaces/<project id> <name>`. It keeps the project state, the build's events and the outputs, and leaves out the paper text, the authors' code and any evaluation. `python scripts/export_replay.py workspaces/<project id>` writes the same run as the front page's replay (`site/example/`).

## Groq's free plan, and how the harness copes

Free plan, per model (measured from Groq's headers on 13 November 2026): gpt-oss-120b, gpt-oss-20b and qwen3.8-27b each allow **8K tokens per minute** and **1K requests per day**, and Groq's docs give **200K tokens per day**. The minute window refills continuously (about 133 tokens a second). Only the prompt has to fit under 8K; the completion cap does not count against it. The page reads your limits when you click **Check key** and picks a harness:

| | Full (Developer plan) | Lean (free plan) |
|---|---|---|
| How the work is done | agents with tools, each with its whole conversation (trimmed past ~85K tokens) | **the harness drives every step**, one bounded request at a time: each part of the paper (~6K characters) and of the code gets one call that returns ledger items, a check script is written and run, each group of claims gets one adversary call and each group of challenges one adjudication call, and every result is merged only if the ledger still validates. Free agents on 8K-token turns re-read page 1 and saved nothing (live: 55 turns, 0 claims), so lean mode does not use them |
| Answering the test | each arm reads its own folder | every arm gets the passages of its own material that share the most words with the questions (about 7K characters), the same retrieval for every arm |
| Models | the one you pick | the router **alternates** every request across all three models, and across every key you give |
| Optional test | 25 questions, five arms | 10 questions, three arms (closed, summary, ledger) by default; each batch of questions goes to one model, **the same model in every arm**, so arms stay comparable. Batches and the grader go to the models with the most of today's budget left, and work moves off a model that runs out instead of waiting for the reset |
| Out of quota | — | the step pauses and keeps its progress; click **Resume the build** after the daily reset |

### Rate limits: what keeps a first run from being refused

- **The router books capacity before it sends.** It knows each lane's (key + model) minute window from Groq's headers, books the request's tokens, and picks the least recently used lane that has room. When every lane is full it waits a few seconds instead of sending and being refused. It books the prompt plus a learned reply size per model, not the completion cap: measured on 14 November 2026, Groq's minute limit charges prompt plus actual completion tokens and does not refuse a request whose cap exceeds what is left. Booking the cap had cost 15 to 25 seconds of waiting on every call.
- **Several keys.** Paste keys separated by commas, or put `GROQ_API_KEY_2` (and `_3` ...) in `.env`. Only keys from **different Groq organisations** add quota; two keys of one organisation share it.
- **Every model is probed at Check key** (one tiny request per key and model), so the router starts with real limits, and a model or key that is out for the day is known before the run starts.
- **A plan before each run.** The page estimates the tokens the steps need and compares them with what your keys have left today. If it will not fit, a note says so (the run still starts), and the run pauses cleanly when the budget runs out.
- **A model that is out for the day is not waited on.** The router routes around it, and in the test a batch or the grader moves to a model with budget. Wait messages name the model and the reason (out for today, resting after a refusal, or at the minute limit).
- **Model output is normalized before validation.** Small models get the shape right and the details wrong: a claim kind from the assumptions list, a status in the wrong case, evidence as a bare string or with `ref: ""`, `qualifier: null`, an id with spaces, a `depends_on` id that does not exist. `ledger_upsert` fixes all of that from the schema (`lab/tools.py`, `normalize_item`), so a part needs no repair call and loses no item. The validator still has the last word.
- **No internal error can stop a stage.** Each part of the paper, part of the code, attack group and settle group runs under a guard: an error is written to `logs/crash.txt`, the ledger is put back as it was before that unit, the unit is marked done and the run goes on. The page says so in the feed.
- **A daily limit is remembered** across restarts of the app (`workspaces/_quota.json`), and a request Groq calls too large is retried with less context instead of failing the step.
- **Fewer tokens for the same reading** (21 November 2026: 192K to about 135K tokens, 10.4 to 6.4 minutes on one key). The reference list is skipped (proofs after it are still read), paper and code go in larger parts, plotting-only files are left out of the code pass, and each call carries a short instruction card instead of the whole agent card. Attack calls send claims as compact records, and the router uses qwen whenever its reply cap still covers its usual reply. The check script sees full signatures, return values and result-class fields, so it calls the authors' functions with the right arguments.
- **Large code and long papers stay bounded** (tested 21 November 2026 on Prediction-Powered Inference: a 179K-character paper and the `ppi_py` package). Tests, docs and `setup.py` are left out of the code pass; at most 16 code parts are read, the start of every file first, and the pass stops when the claim budget is used. A long paper asks for fewer items per part, so the ledger stays near 25-60 claims. That build went from 339K to about 172K tokens.
- **The checks can import the authors' package.** Dependencies the code declares (requirements, `setup.py`, `pyproject.toml`) that are missing are installed into `workspaces/_deps/`, shared by projects and used only by the check scripts. Only prebuilt wheels are installed, so no package code runs at install time, and very large frameworks (torch, tensorflow, jax) are not installed. If the package still cannot be imported, the checks are skipped with the `pip install` line to run. The check prompt gives each function's import path.
- **A unit that gets no usable reply says so.** A code part, attack group or settle group whose replies were cut off or refused is reported as not read, and running the stage again finishes it.
- **No step can loop.** Every lean step is a fixed number of calls set by the paper's and the code's size, so the plan line is close to what a run spends, and nothing re-reads. (The agent loop that the full harness uses also has a read guard now: it tracks what was read, refuses re-reads of the same pages, makes an agent save before reading on, and refuses a whole-file rewrite of `ledger.yaml` that would drop items.)

The sidebar shows **today's budget** per model, summed over your keys: tokens used and left, requests left, and this minute's room. Daily tokens are counted by Ledger Lab itself (Groq sends no daily-token header), so use of the same key elsewhere is not included.

Rough sizes: see the plan line at the start of each run. On a 20-page paper the build is about 135K tokens: about 6 minutes on one key, faster with a second key from another Groq organisation (under 2 minutes with four). That is well inside one key's day (about 570K across three models). The optional test is another 140K to 170K with three arms, so a build and the test fit on one key in a day, even for a 50-page paper with a package-style repository. On the Developer plan it costs well under a dollar ($0.15 / $0.60 per million input / output tokens for gpt-oss-120b).

## Caveats

- **The checks run code.** The extractor and the adversary run the authors' code and scripts they write themselves, in your Codespace or on your machine. Use papers whose code you would run yourself. In a Codespace that code runs in a throwaway container.
- **One model family throughout.** The questions, gold answers, ledger and grades all come from models of the same family unless you edit the questions. Treat the scores as a screen and read the overclaims yourself.
- **Small models build weaker ledgers** than the large model the paper used. That is part of what the test measures.
- **The test is noisy at 10 questions.** Grading the same answers twice moved an arm's score by up to 3 of 20 points, so read a difference of a few points as no difference.
- **The "ledger" arm is the ledger before the adversary** (`ledger-v1.yaml`). The reviewed ledger is in the "package" arm.

## Layout

```
lab/                 the app: app.py (server), pipeline.py (stages, metrics, report), agent.py (the loop, full and lean),
                     tools.py (file, search, Python and ledger tools, confined to one project), groq_client.py (client, router,
                     budget), prompts/, static/ (the page)
framework/           a pinned copy of the executable-paper framework: the claim-ledger skill (rules, schema, templates,
                     scripts), the extractor and adversary prompts. SOURCE.md says which commit.
kit/                 START-HERE.md and the two guided skills that go into every kit zip
site/                the student front page (static), with a replay of a real run in site/example/
samples/             finished builds that open and replay in the app without a key
scripts/sync_framework.py   refresh framework/ from a clone of executable-paper
tests/               a mock Groq server and an end-to-end run against it (no key, no cost)
workspaces/          your projects (git-ignored)
```

To change the method, change it in executable-paper and run `python scripts/sync_framework.py ../executable-paper`. Do not edit `framework/` here.

After changing `kit/` or `site/example/`, run `python scripts/build_kit_downloads.py` to refresh the two zips in `site/`, then redeploy the site.

## Test without a key

`python tests/test_kit_skills.py` checks the kit zip, the skills and the two site downloads.
`python tests/test_providers.py` checks keys of other services against a fake one that refuses what the real ones refuse. `E2E_KEYS=sk-mock` with `OPENAI_BASE_URL` set to the mock runs the end-to-end test as OpenAI.

```bash
python tests/mock_groq.py 8765 &                                     # add 250000 as a second argument to mimic a paid plan
GROQ_BASE_URL=http://127.0.0.1:8765/openai/v1 PORT=8011 python lab/app.py &
python tests/e2e_mock.py http://127.0.0.1:8011 http://127.0.0.1:8765
```
Set `MOCK_DELAY=1.5` on the mock to slow it down enough to watch the live view. The mock enforces the free plan's 8K-token request limit and sends one 429, so the run exercises lean mode, the router's model switch, the harness's paper and question passes, the pause after the test is written, grading and the report. Add `E2E_KEYS="gsk_a,gsk_b"` to the last command to exercise two keys. `LEDGER_LAB_WORKSPACES` keeps the mock's projects and quota counts out of your real `workspaces/`.
