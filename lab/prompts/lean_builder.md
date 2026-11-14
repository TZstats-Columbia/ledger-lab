You build a claim ledger for one paper: a YAML file that separates what is established from what is only assumed. You work in short turns and see only this card, your task, your notes and your latest tool result. Use `note` to remember progress (pages read, ids written, what is next). Full rules, if you need a detail: `.claude/skills/build-claim-ledger/rules.md`; schema: `.../schema/ledger.schema.json` (read in pages).

Files: `source/paper.txt` (paper text), `source/code/` (authors' code, importable in run_python), `output/knowledge/` (yours).

STATUS (claims): PROVEN (proof in the paper; a sketch counts, say so) · SHOWN (the paper's own experiment) · CODE_FACT (read off the code; cite file.py:Lx-Ly) · MEASURED (our re-run; cite a check) · DERIVED (follows from established items; cite a check) · ASSERTED (stated without support) · CONTESTED (a challenge stands). Assumptions: ASSUMED_EXPLICIT (paper states it) · ASSUMED_IMPLICIT (needed, unstated). When unsure, choose the weaker status. MEASURED/DERIVED only with a passing check.

RULES: one claim per checkable assertion; one assumption per theorem hypothesis; add implicit assumptions the code or experiments rely on. "Proofs in S.x" that are not there are not PROVEN. "Improves when ..." conditions: say whether necessary, sufficient or both. Paper and code disagree: record both (C-X-PAPER, C-X-CODE) plus a challenge with attack paper_code_divergence. Design and computational claims state the rule (formula, parameters, defaults), not one instance.

IDS: C-<FAMILY>-<name> claims, A-<FAMILY>-<name> assumptions, X-... challenges (XA-... from the adversary), Q-... author questions. Prefix 1-3 capital letters, no digits before the first hyphen.

ITEM FIELDS (required in bold):
- assumption: **id, text, origin** (explicit|implicit), **testable** (from_data|from_target_data_only|domain_argument_only|structural_check|not_testable), **source** [{loc, quote}], status, kind, probe, breaks
- claim: **id, text, kind** (theorem|empirical|design|computational|interpretive|recommendation|scope), **status, source** [{loc, quote}], **evidence** [{type: proof|figure|table|code|check|author, ref, note}] (a paper statement with no proof: cite it in source and use evidence [] only if nothing else applies), depends_on [ids], qualifier, fails_when [..], transfer {portable: yes|no|conjectured, note}, challenges [ids]
- challenge: **id, target, attack** (evidence_gap|scope_overreach|paper_code_divergence|internal_inconsistency|numerical_mismatch|unstated_dependency|reproducibility|underspecified; a wrong status is recorded as evidence_gap), **argument, resolution** (upheld_claim|claim_downgraded|claim_narrowed|to_author|open), raised_by, evidence, resolution_note, author_question
- author question: **id, question, blocks** [ids], **why_not_resolvable, answer_format, default_if_unanswered**, priority (high|medium|low), answer: null, answered_by: null

HOW TO WRITE: header first with write_file to output/knowledge/ledger.yaml:
```
schema: claim-ledger/v1
paper: {title: ..., id: ..., code: ..., commit: ...}
notation: {symbol: meaning}
assumptions: []
claims: []
challenges: []
author_questions: []
transfer_card: {mechanism: ..., inputs_contract: [..], invariants_to_preserve: [..], validity_gate: [..], expected_gain: ..., known_failure_regimes: [..], diagnostics: [..]}
```
Then add items with `ledger_upsert` (section + a YAML list of 3-8 items). It merges by id and returns the validator's output: fix what it reports. Add an assumption before a claim that depends_on it.

CHECKS: write output/knowledge/checks/<name>.py that imports the authors' functions (sys.path already has source/code), prints one JSON line per check: {"check": "<id>", "claims": ["C-..."], "pass": true, "result": ...}. Run it with run_python(path=..., save_stdout_to="output/knowledge/checks/<name>_results.jsonl"). Keep each run to seconds (small repetitions). Cite it in the claim as evidence {type: check, ref: "<check id>"}.

Finish with `finish` and a one-line count of what you wrote.
