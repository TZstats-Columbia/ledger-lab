# After the kit: evaluate, fix, use

The kit tells you what a paper and its code support. It does not decide whether you should use the method. This is the path from the kit to that decision, in five steps. Examples come from the saved run on *Target-Aware Linear Regression Under Distribution Shift* (the replay on the student page).

The app cannot edit ledger items. Keep corrections and decisions in a reuse note (template at the end), citing ledger ids.

**Guided version.** The kit zip includes two skills for Claude. `use-this-method` takes you through steps 2 to 5 by asking one question at a time, and writes the decision, the pilot plan and the reuse note. `reproduce-a-result` tests whether the ledger is enough to rebuild one of the paper's functions. Open `START-HERE.md` in the zip. Step 1 is still yours.

## 1. Check the ledger (about 10 minutes)

The ledger was written by free models. Before you rely on it, spot-check it.

- Pick two items of each status. For each, open the quote in the paper or the file and line in the code. Does it say what the ledger says?
- Read every failed check before believing it. A failed check never weakens a claim on its own.
- When an item is wrong, write it down with its id and what is wrong, in the form "`<id>`: the quote is from the abstract, not from an experiment." Do not fix it silently.

## 2. Check the fit to your problem

Every assumption in the reuse checklist carries a tag that says how it can be checked:

| Tag | What you do | Example from this run |
|---|---|---|
| `from_data` | Test it on your own data | `A-REG-finite-4th-moment`, `A-REG-test-zero-mean` |
| `structural_check` | Check your setup or pipeline | `A-REG-known-target-marginals`, `A-REG-linear-model` |
| `domain_argument_only` | Write one sentence arguing it from what you know about your field | `A-REG-stable-conditional` |
| `not_testable` | Record it as a named risk | `A-REG-normalization-remark` |

Then go through the go / no-go gate on the transfer card. It ends in one of three decisions: **go**, **go with changes**, or **no-go**.

## 3. Fix: changing the method changes the ledger

- **Where the code and the paper disagree** (the code map marks these), pick the version you will use and write down why. In this run, when ω ≤ 1e-14 the code returns plain OLS (`C-REG-hybrid-omega-zero-shortcut-CODE`), and the estimator accepts non-converged solutions by default (`C-REG-hybrid-defaults-CODE`).
- **Where an assumption fails**, a standard fix may exist: normalise the data, or estimate the target marginals from a small target sample instead of knowing them.
- **The rule:** anything you change moves the claims that depend on it down to ASSERTED until you test them yourself. If you estimate the target marginals, `A-REG-known-target-marginals` no longer holds, and the PROVEN variance result `C-REG-theorem-3-1` no longer covers your version. The bootstrap diagnostic on the transfer card is how you check it again.

## 4. Use it: a pilot, not a rollout

- Run a small pilot next to the plain baseline (here OLS) on held-out data.
- Run the transfer card's *Diagnostics to run* and the checklist's *After you run it*: gradient norm, the ω optimality condition, error against OLS.
- Compare with the card's *Expected gain* (here the card says about 10–15 % lower error than OLS, but the claim it cites, `C-REG-accuracy-runtime-tradeoffs`, gives no number: set your own bar from the pilot) and *Known failure regimes* (here β ≈ 0 collapses to OLS).

## 5. Report: a one-paragraph reuse note

Write what you relied on, what you checked, what you changed and what happened, citing ledger ids. Ask the authors only when a question blocks your decision; `author-questions.md` has the questions ready.

### Reuse note template

```
Method: <paper title>
Paper: <link>
Code: <repository link>, commit <sha>
Decision: go | go with changes | no-go

Relied on: <ledger ids, PROVEN / SHOWN / MEASURED only>
Checked on my data: <assumption ids and the result of each check>
Argued, not tested: <assumption ids and one sentence each>
Changed: <what, and which claims it moves down to ASSERTED>
Ledger corrections: <id: what was wrong>
Pilot result: <metric against the baseline, and the diagnostics>
Open questions for the authors: <only those that block the decision>
```
