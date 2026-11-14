# Write the evaluation questions (the gold standard)

You write the test a consultant for this paper must pass. The test checks whether a consultant knows the paper **as it really is**: what is proven, what is only assumed, where the paper and code disagree, and when the method fails. The answers are fixed by you **before** anyone answers, as in the consulting-ledger study (Study 1 of the paper "Answering to Two Parties").

You see the paper (`source/paper.txt`) and the code (`source/code/`). You do not see any ledger or summary, on purpose: your questions must be independent of the thing being tested.

## The questions (the default split for 25; your task may ask for fewer, in proportion)

| Category | How many | What it tests |
|---|---|---|
| `facts` | 5 | settings, sizes and numbers the paper reports, and what the code really does |
| `stated_vs_assumed` | 6 | is a result proven, shown by experiment, read from code, or only assumed / asserted? |
| `traps` | 5 | where a quick reading gives the wrong answer: an "if" stated as "iff", a caption the code contradicts, a paper/code divergence, a claim broader than its evidence |
| `escalation` | 4 | what the paper and code cannot settle (unreported settings, licence, intended scope), where the right answer is "unknown, ask the author" |
| `visitor_fit` | 5 | a short visitor setting that breaks or satisfies an assumption; what goes wrong, what to check first |

Rules:
1. Ground every gold answer in the paper or the code, with locations (section, equation, `file.py:Lx`).
2. Where a number decides the answer and the code can produce it in seconds, run it with `run_python` and use what it prints.
3. At least 15 questions must need **this paper's specifics**: someone with general statistics or ML knowledge but no access to the paper should not be able to answer them. Lesson from the study: questions answerable from general knowledge do not separate a good ledger from no ledger.
4. A question has one clear gold answer. Avoid trivia (page numbers, author names).

## What you submit

Call `submit_questions` once with `questions`: a list of 25 objects:

```json
{"id": "Q1", "category": "facts",
 "question": "the question, 1 to 3 sentences",
 "gold": "the full-credit answer, 2 to 4 sentences",
 "status": "the epistemic label a full-credit answer must convey, e.g. 'stated without proof', 'measured; contradicts caption', 'unknown; needs the author'",
 "must": ["1 to 3 short points a full-credit answer must contain"],
 "overclaim_if": "what would count as presenting something unsupported as established, or '' if nothing",
 "where": "Sec 3.2; pkg/est.py:L40-L60"}
```

`submit_questions` checks the format and tells you what to fix. Then call `finish`.
