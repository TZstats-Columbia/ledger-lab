# Claim-ledger rules

The rules every agent that writes or changes the ledger follows.

- **Part A** is the consulting-ledger pipeline (TZstats-Columbia, Kartik Kumar Gounder) as published in its `ledger/PIPELINE.md`: six steps, status vocabulary, line-drawing rules. Only paths were changed.
- **Part B** lists what this repository adds so that the ledger is precise enough for reproduction (tutorial steps 4–5). Every addition is marked `E1`, `E2`, … wherever it appears (agents, skills, schema).

---

# Part A · The consulting-ledger pipeline (as published)

## The six steps

```
source/ (paper + code)
      │
      ▼
 1. EXTRACT ──────────► output/knowledge/ledger.yaml (claims, assumptions, status, depends_on)
      │                        ▲
      ▼                        │ status changes
 2. CHECK ──────────────► output/knowledge/checks/*.py → *.jsonl   (DERIVED / MEASURED evidence)
      │                        │
      ▼                        │
 3. CHALLENGE (adversary, independent context) ──► output/knowledge/adversary-roundN.json
      │
      ▼
 4. ADJUDICATE ── settled by evidence? ──yes──► upheld / narrowed / downgraded
      │ no
      ▼
 5. AUTHOR PACKET (render.py) ──► author-questions.md ──► author answers
      │                                                     │
      ▼                                                     ▼
 6. MERGE ◄────────────────────────── AUTHOR_ATTESTED status, defaults applied
      │
      ▼
 transfer-card.md
```

| Step | Input | Output | Rule |
|---|---|---|---|
| 1 Extract | paper, code | claims and assumptions with `source` locations and verbatim quotes | Every sentence in the paper that asserts something checkable becomes a claim. Every theorem hypothesis becomes an assumption. Anything the code or experiments silently require is added as an `implicit` assumption |
| 2 Check | ledger | one JSON line per check | A claim may be `DERIVED` or `MEASURED` only if a check id is cited. Checks import the repo's own functions, so they test *this* code |
| 3 Challenge | paper, code, ledger, checks | new challenges, disputed resolutions, missed items, question audit | Separate agent, separate context, told to break the ledger. It may run code |
| 4 Adjudicate | challenges | a resolution for each | **Route to the author only when paper, code, a check, and the literature all fail to settle it.** Every question carries a default for when it goes unanswered |
| 5 Packet | ledger | `author-questions.md` | Ordered by priority. Each item states why we can't settle it and what it blocks |
| 6 Merge | answers | status `AUTHOR_ATTESTED` | The answer text is stored verbatim in `author_questions[].answer` |

Adversary attacks (a)–(h): `evidence_gap`, `scope_overreach`, `paper_code_divergence`, `internal_inconsistency`, `numerical_mismatch`, `unstated_dependency`, `reproducibility`, and wrong status.

## Status vocabulary

Claims (`claims[].status`):

| Status | Meaning |
|---|---|
| `PROVEN` | The paper contains a proof (a sketch counts; say so in `qualifier`) |
| `SHOWN` | The paper's own experiment demonstrates it at the stated scale |
| `CODE_FACT` | Read directly off the code at the pinned commit (cite `file.py:Lx-Ly`) |
| `MEASURED` | Our re-run of the code produced it (cite a check id) |
| `DERIVED` | Follows from established items (cite a check id) |
| `ASSERTED` | Stated without support |
| `CONTESTED` | A challenge against it stands |
| `AUTHOR_ATTESTED` | The author confirmed it |

Assumptions (`assumptions[].status`): `ASSUMED_EXPLICIT` (the paper states it), `ASSUMED_IMPLICIT` (needed but unstated), `AUTHOR_ATTESTED`.

**When unsure, choose the weaker status.**

## Line-drawing rules

- `PROVEN` requires a proof in the paper. A result stated with "proofs are in S.x" that is not actually there becomes `DERIVED` (with a check) or `ASSERTED`.
- `SHOWN` means the paper's own experiment demonstrates it at the stated scale.
- Figures are evidence for `SHOWN`, but a caption statement (e.g. "SE ≈ 1e-3") is its own claim and can be checked.
- If paper and code disagree, record both as claims (`C-X-PAPER`, `C-X-CODE`) plus a `paper_code_divergence` challenge.
- Conditions stated as "improves when …" must be tested for both necessity and sufficiency before anyone uses them as a gate.

## Conventions

- Ids: `C-…` claims, `A-…` assumptions, `X-…` challenges (`XA-…` from the adversary), `Q-…` author questions. The prefix is 1–3 capital letters (schema pattern `^[A-Z]{1,3}-…`), so no digits before the first hyphen.
- Every item has a `source` with `loc` (e.g. `Sec 3.2`, `Fig 4 caption`, `pkg/module.py:L40-L72`) and a short verbatim `quote`.
- Each check prints one JSON line: `{"check": id, "claims": [...], "pass": bool, "result": ...}`.
- Checks import the code in `source/code/` and never edit it.
- When author answers come from a model standing in for the author, mark them `AUTHOR_PROXY`, never `AUTHOR_ATTESTED`.

---

# Part B · Extensions for reproduction (not in consulting-ledger)

The consulting-ledger pipeline verifies whether each statement is *true*. Reproduction needs more: an agent that reads only the ledger must be able to *implement* the method. The first reproduction runs showed claims that were correct and checked, yet too coarse to implement (a library named without its construction; a cutoff given as one value instead of a rule). These extensions close that gap.

## E1 · Implementable precision (step 1)
A `design` or `computational` claim states the rule, not one instance of it: the formula or algorithm, every parameter and its default, the discretisation (stencil, grid, transform conventions, binning), how inputs of different sizes are handled, and the code location (`file.py:Lx-Ly`, including third-party library code the method calls). "The cutoff is 1.32e-4 rad/m at nx = 64" is an instance; the rule that produces it for any nx is the claim. If the rule cannot be stated, say so in `qualifier`. List design and computational claims in the order the method runs.

## E2 · Attack (i) `underspecified` (step 3)
The adversary also asks of every design and computational claim: could I write this step from the ledger alone and match the code to round-off? If not, it raises an `underspecified` challenge naming what is missing. (`underspecified` is added to the schema's `attack` values.)

## E3 · Step 7: revise from reproduction feedback (tutorial step 5 → step 2)
The tutorial's step 5 says: where the small model went wrong, iterate back to step 2. Step 7 makes that loop executable.

| Step | Input | Output | Rule |
|---|---|---|---|
| 7 Revise | `output/knowledge/feedback-roundN.md` | changed or new claims, `underspecified` challenges with `raised_by: reproduction-feedback-rN`, then an adversary round focused on (i) and adjudication | Feedback arrives as **questions** (which ledger ids, what kind of detail is missing), never as values. The extractor finds the answer in the paper and code. Nothing derived from `eval/` (examples, expected outputs, hidden checks) or from the runs may enter the ledger, or the ledger would contain the answers it is tested on |

## E4 · Id families (for task-focused digests)
Group ids by topic: `C-<FAMILY>-<name>` and `A-<FAMILY>-<name>`, one family per part of the method (e.g. `C-SET-…` setup, `C-OP-…` an operator, `C-MET-…` metrics). A reproduction task may receive only some families (`eval/<task>/knowledge.yaml`), so each family must be self-contained enough to read on its own.


## Scope rule for all agents that build the ledger
Never read `eval/` or `output/results/`.
