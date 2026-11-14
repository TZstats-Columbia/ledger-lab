---
name: build-claim-ledger
description: Build a verified claim ledger from a paper and its code in source/ — extract claims and assumptions, check them by running the authors' code, have an independent adversary attack them, adjudicate, and render the author questions, transfer card and method digest into output/knowledge/. Use when asked to "build the claim ledger", "run step 2", or "extract the paper's knowledge". Also use when asked to "merge the author answers into the ledger" (step 6) or to "revise the ledger from the reproduction feedback" (step 7).
---

# Build the claim ledger (framework 1)

You are the **orchestrator**. The extractor and the adversary do the reading and writing; you schedule them, run the scripts, and keep the log. Rules for every step: `.claude/skills/build-claim-ledger/rules.md`. Steps 1–6 are the consulting-ledger pipeline (TZstats-Columbia) as published; step 7 and rules E1–E4 are this repository's extensions for reproduction.

Scripts live in `.claude/skills/build-claim-ledger/scripts/`; templates in `.claude/skills/build-claim-ledger/templates/`. Run everything from the repository root. Write everything under `output/knowledge/` (call it K). Never read `eval/` or `output/results/`.

## 0. Preflight
- `source/` must hold the paper (PDF, plus appendices and supplements if any) and the authors' code in `source/code/`. Stop and say what is missing.
- Record the code commit: `git -C source/code rev-parse --short HEAD` (or "unversioned").
- Create `K/checks/` and start `K/build_log.md`.

## 1. Extract
Call the **ledger-extractor** agent: "Mode: extract. Write K/ledger.yaml from source/, starting from the template." It writes the ledger and (step 2) the checks.

Then run `python .claude/skills/build-claim-ledger/scripts/validate.py K/ledger.yaml`. If it reports SCHEMA or DANGLING lines, send them back to the extractor and repeat until clean.

## 2. Check
Part of the extractor's task: one script per group of checks in `K/checks/`, each writing `K/checks/<name>_results.jsonl`. Confirm that every `DERIVED` or `MEASURED` claim cites a check id that exists in a results file, and that the check passed. List any that do not in the log and send them back.

Freeze the result: copy `K/ledger.yaml` to `K/ledger-v1.yaml`.

## 3. Challenge
Call the **ledger-adversary** agent (fresh context): "Round 1. Attack K/ledger.yaml. Write K/adversary-round1.json." Do not pass it anything from the extractor's conversation.

## 4. Adjudicate
Call the **ledger-extractor** again: "Mode: adjudicate. Round 1." It re-checks every finding in `K/adversary-round1.json` (with a script where a number is involved, saved as `K/checks/verify_adversary_r1.py` → `.jsonl`), then edits `K/ledger.yaml`: adds challenges with resolutions, changes statuses, adds missed items, and turns what nothing can settle into author questions with defaults. Every change cites the challenge id.

Validate again. A second adversary round is optional; run it if round 1 changed more than a quarter of the claim statuses.

## 5. Packet and outputs
```
python .claude/skills/build-claim-ledger/scripts/validate.py K/ledger.yaml
python .claude/skills/build-claim-ledger/scripts/render.py K/ledger.yaml          # author-questions.md, transfer-card.md
python .claude/skills/build-claim-ledger/scripts/ledger_to_digest.py K/ledger.yaml # method_digest.md
```

## 6. Merge (when answers arrive)
Store each answer verbatim in `author_questions[].answer` with `answered_by` (the author's name, or `AUTHOR_PROXY:<model>` if a stand-in answered), set the affected items to `AUTHOR_ATTESTED` only for real author answers, then re-run step 5.

## 7. Revise from reproduction feedback (extension E3; tutorial step 5 → step 2)
When reproduction runs report failures whose likely cause is `missing from ledger`, `ledger unclear` or `ledger wrong` (`output/results/*/ledger_feedback.md`):
1. Write `K/feedback-round<N>.md`: one item per problem, giving the ledger ids and the **kind** of detail missing (e.g. "the rule for the spectral cutoff on grids other than 64", "the filter's polynomial construction and parameters"). Copy no values, formulas or code from the feedback, the examples, the hidden checks or the runs: those come from `eval/`, and putting them in the ledger would leak the answers.
2. Call the **ledger-extractor**: "Mode: revise. Round N."
3. Call the **ledger-adversary** (fresh context) for a round focused on attack (i) `underspecified` over every design and computational claim, not only the ones in the feedback; then adjudicate as in step 4.
4. Validate, freeze as `K/ledger-v<version>.yaml`, re-render (step 5) and regenerate the knowledge files (`make_arms.py`).

## Finish
Tell the user: counts by status (from `validate.py`), the number of challenges and how they were resolved, the author questions by priority, and the paths in K.
