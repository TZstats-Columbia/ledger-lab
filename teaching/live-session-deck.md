# Live session deck: Which claims can you trust?

The slides used in the live class, as text with the speaker notes, so the deck can be read, reviewed and changed with the repo. The presented deck is a private Claude artifact (Slides): https://claude.ai/artifact/732nQsBVfwUxMzYWXYSsX2. It was made from [`live-session-deck-prompt.md`](live-session-deck-prompt.md) and then edited. When you change the deck, update this file too.

28 slides, in order. Exported 4 December 2026.

## Section: why

Why a claim ledger: the problem, one ledger line, the status ladder and a quick quiz.

### 1. cover

> Live class · Ledger Lab
> Which claims can you trust?
> Building a verified claim ledger, live, together: the paper and its code reorganised, plus more.
> ledger-lab-columbia.vercel.app
> Bring a laptop and a free Groq key
> [Image: QR code for ledger-lab-columbia.vercel.app]
> Scan for the student page

Speaker notes:

• Welcome: today you build something, not just watch.
• By the end, each of you has a verified claim ledger for a real paper and its code, made by AI agents on your own laptop.
• Scan the QR code or type the link now; we use it in about ten minutes.
• No Groq key yet? You can still follow along with the saved sample run.

### 2. problem

> The problem
> You want to reuse a method from a paper. What goes wrong?
> hidden assumption
> It needs something the paper barely says
> The result holds only if, say, the data are Gaussian, stated once in a setup paragraph.
> only shown once
> One experiment, read as a rule
> “Beats the baseline” was shown in one simulation setting, then quoted as if it were general.
> paper vs code
> The code does something else
> A default or a formula in the code is not the one in the paper’s equations.
> Ask the room: when did a method you copied not behave as promised?

Speaker notes:

• Goal: reuse a method from a paper safely.
• Three common failures: a hidden assumption, a result shown once and read as general, and code that differs from the paper.
• None of these is necessarily a mistake in the paper; often we read it carelessly or the code quietly changed.
• Ask the room for 2–3 stories; listen for defaults, data assumptions, results that only held in the authors’ setting.
• Tell them: we will find each of these in today’s ledger.

### 3. card

> The idea
> One line of the ledger
> A-REG-gaussian-marginals
> ASSUMED_EXPLICIT · assumption
> The target marginals of the covariates X and the response Y are Gaussian.
> Evidence: a quote from the paper, at most 20 words, with where it is.
> id
> A stable name you can cite.
> status
> How well the claim is supported.
> statement
> One claim, in plain words.
> evidence
> A quote, or a file and line of the code.

Speaker notes:

• This is a real item from a build of today’s paper.
• Walk through the four parts: id, status, statement, evidence.
• The id is stable, so you can cite it in notes, code comments or a review.
• Status and evidence travel with the claim: you never have to remember where you read it or how strong it was.
• Evidence is always a short quote (≤ 20 words) or a file and line of the code: each line points back into the paper or the code, it does not replace them.

### 4. what-is

> What the ledger is
> Claim ledger = the paper and code, reorganised, plus more
> reorganised
> Everything mapped
> Every claim, assumption and code fact, each with its quote or its file and line. About 10× fewer tokens than the paper and code (9.6× in the class run).
> plus more
> What neither says alone
> How well each claim is supported, which checks ran the authors’ code, what the adversary challenged, and questions for the authors.
> an add-on
> Not a replacement
> A small model reads the ledger first to know what matters and where it is, then opens the exact passage or code line.
> Keep the paper and the code. The ledger is the map that tells you where to look in them.

Speaker notes:

• The one-line definition: claim ledger = reorganise (paper, code) + more.
• Reorganised: every claim, assumption and code fact is mapped with its evidence, so the whole method fits in about a tenth of the tokens (9.6× in the class run).
• Plus more: statuses, checks against the authors’ code, challenges and author questions; none of that is written in the paper or the code.
• An add-on, not a replacement: a small model with a tight context reads the ledger first, then pulls only the passages and lines it needs.
• Say it plainly: nobody should throw away the paper or the code; the ledger makes them easier to use.

### 5. ladder

> Statuses, strongest first
> How well is it supported?
> PROVEN
> The paper proves it.
> SHOWN
> A figure, table or experiment in the paper shows it.
> MEASURED
> A check that ran the authors’ code confirms it.
> DERIVED
> Follows from other ledger items.
> CODE_FACT
> What the code actually does, with file and line.
> ASSERTED
> Stated, with no proof or evidence here.
> ASSUMED_EXPLICIT
> An assumption the paper states.
> ASSUMED_IMPLICIT
> An assumption relied on but never stated.
> CONTESTED
> A challenge against it is still unresolved.

Speaker notes:

• Read top to bottom: strongest support first.
• Green = supported by the paper or by running the code (PROVEN, SHOWN, MEASURED).
• Blue = structure and the code itself (DERIVED, CODE_FACT).
• Amber = be careful: stated without support, or assumed (ASSERTED, ASSUMED_*).
• Red = under dispute (CONTESTED).
• Ask: which would you rely on without checking? Aim for the habit: only the green ones.

### 6. quiz

> Quick quiz · call it out
> Which status does each get?
> “Under Assumption 3.4 the estimator is consistent (Theorem 2).”
> PROVEN
> “In our simulations, the hybrid estimator beats OLS.”
> SHOWN, in those simulations
> “The method extends naturally to classification.”
> ASSERTED
> Three sentences in the style of a regression paper. Click to reveal each answer.

Speaker notes:

• Read each sentence aloud; let the room call out a status before you click.
• 1 → PROVEN: a theorem with stated assumptions.
• 2 → SHOWN, but only for the simulated settings: the ledger keeps that scope with the claim.
• 3 → ASSERTED: a typical conclusion sentence with nothing behind it.
• Say clearly: these are illustrative sentences, not quotes from today’s paper.

## Section: setup

Everyone opens a Codespace and starts a build, and we read the live page together.

### 7. do-codespace

> Do it now · 1 of 3
> about 5 min
> Open your Codespace
> Open ledger-lab-columbia.vercel.app
> Click Open in GitHub Codespaces
> Paste your Groq key into GROQ_API_KEY
> Click Create codespace
> If asked, click Trust Folder & Continue
> On the start page, click Open Ledger Lab
> [Image: QR code for ledger-lab-columbia.vercel.app]
> Scan to open ledger-lab-columbia.vercel.app
> Stuck?
> No key yet? In the app, click Open and replay on the saved run. It needs no key.
> Check: the badge at the top should say key from Codespace secret.

Speaker notes:

• Do it together on the projector, one step at a time (about 5 min).
• QR code or link → Open in GitHub Codespaces → paste the Groq key into GROQ_API_KEY → Create codespace.
• If VS Code asks, click Trust Folder & Continue; then Open Ledger Lab on the start page.
• Check: the badge at the top of the app says ‘key from Codespace secret’.
• Most common problem: key pasted with a space or into the wrong secret.
• No key? Open and replay the saved run; they can follow the whole session with it.
• A phone is fine for reading the site, but the Codespace needs a laptop.

### 8. six-steps

> While your Codespace starts
> Six steps, from the paper to the kit
> 1
> Read the paper
> Each part becomes claims and assumptions, each with a quote.
> 2
> Read the code
> Code facts with file and line; flags where code and paper disagree.
> 3
> Run checks
> A short script calls the authors’ functions to test central claims.
> 4
> Attack
> A second agent tries to break claims, a few at a time.
> 5
> Settle
> Each challenge: stands, narrowed, weakened, left open, or sent to the authors.
> 6
> Package the kit
> Transfer card, reuse checklist, code map and a compact digest to read next to the paper and code.

Speaker notes:

• Use the 1–2 minutes while Codespaces start.
• Steps 1–3 build the ledger: read the paper, read the code, run checks.
• Steps 4–5 are adversarial: a second agent attacks, the evidence decides.
• Step 6 writes the kit they take home.
• Point out: each step will light up on their own screen in a few minutes.

### 9. framework

> The full framework
> Build the ledger, reproduce from it, transfer it
> [Image: Flow diagram of the full framework. Row 1, build the claim ledger with a large model: paper and code, draft ledger, check results, challenges from an adversary, claim ledger, knowledge files, and questions to the author, whose answers are merged back. Row 2, reproduce a result: five small-model agents plan, implement, score and investigate over up to five rounds, and revise the ledger when it caused a failure. Row 3, transfer check: your problem and the knowledge files give a framing, your answers, and a design.]

Speaker notes:

• This is the whole framework from the paper; today we run a slice of it.
• Colours say who acts: blue is a large model, red the adversary in a fresh context, green a small model, grey a script, purple the student, orange the author.
• Row 1, build the ledger (once per paper): extract claims, check them with the authors’ code, challenge, adjudicate, then render the knowledge files. Questions can go to the author and the answers are merged back.
• Row 2, reproduce a result: five small-model agents plan, implement, score and investigate, up to five rounds; if the ledger caused a failure, it is revised.
• Row 3, transfer check: describe your own problem; a small model frames it with the knowledge files, you answer, and it writes a design.
• Next slide: what today’s demo keeps, simplifies and leaves out.

### 10. simplified

> Simplified for today
> What the demo keeps, and what it leaves out
> Full framework
> Today in Ledger Lab
> SIMPLIFIED
> 1 · Build the ledger with a large model and agents with tools
> The same five actions as six fixed steps, by small free models, one bounded request at a time
> SIMPLIFIED
> Checks for the central claims
> One check script, repaired at most twice
> PARTLY
> Ask the author, merge the answers back
> Author questions written; nothing merged back
> LEFT OUT
> 2 · Reproduce a result: five agents, up to five rounds, revise the ledger
> An optional 10-question test instead (Study 1)
> PARTLY
> 3 · Transfer check: framing, your answers, a design
> Transfer card, reuse checklist and code map; the rest you do by hand, after the kit

Speaker notes:

• Map the diagram onto what they are running today, row by row.
• Row 1 is kept in spirit: extract, check, challenge, adjudicate, render; but small free models do it in six fixed steps, because Groq’s free plan allows 8K tokens a minute and small models as free agents looped (55 turns, 0 claims).
• Checks: one model-written script, repaired at most twice, instead of a check per central claim.
• Author loop: the questions are written; nobody answers them in class, so nothing is merged back.
• Row 2, reproduction, is left out: it takes many agent rounds. The optional Study 1 test stands in as a cheaper check of whether the ledger helps.
• Row 3: the kit gives the transfer card and checklist; the ‘After the kit’ slides later are the hand-done version of the transfer check.
• Takeaway: a teaching slice; expect a weaker ledger than the paper’s.

### 11. do-build

> Do it now · 2 of 3
> 1 min, then it runs
> Start a build
> The New paper form opens already filled in with today’s paper
> Check its two links match the ones below
> Click Build the ledger. That is the last click.
> arxiv.org/abs/2606.22775
> github.com/TZstats-Columbia/target-aware-linear-regression
> It takes about 3 minutes with several keys, about 6 on one free key.

Speaker notes:

• The New paper form is already filled in with this paper and its code; nothing to paste.
• Everyone checks the two links, then presses Build the ledger together.
• Own paper later: Clear the example, then give its links, or upload a PDF and a zip.
• Paper: Target-Aware Linear Regression Under Distribution Shift (arXiv 2606.22775), with its public code.
• Build the ledger is the last click: from here the agents work and we teach.
• Expect about 3 minutes with several keys, about 6 on one free key.
• A long pause: read the message under the step dots; a speed-limit pause is normal.

### 12. watching

> What you are watching
> Target-aware regression
> 2:12 elapsed · 105K of about 128K planned
> 1
> steps 1–4 done, step 5 running
> 1
> STEP 5 OF 6 · Settle. Each challenge is weighed against the paper, the code and the checks.
> 2
> Read the paper
> 36 claims · 12 assumptions
> Read the code
> 24 code facts
> Run checks
> 0 of 3 passed
> Attack
> 10 challenges
> Settle
> running…
> Package
> waiting
> 3
> 60 claims · 12 assumptions · 0/3 checks passed · 10 challenges
> 4
> Pausing 15 s for Groq’s free-plan speed limit. This is normal; the run resumes on its own.
> 1
> Step dots and banner: which step runs, and why.
> 2
> Step cards: what each step found.
> 3
> Counts that grow as it works.
> 4
> Pauses are normal: about 8,000 tokens a minute per model on the free plan.

Speaker notes:

• Have them point at the same parts on their own screens.
• 1: step dots and banner say which step runs and why.
• 2: step cards show what each step found.
• 3: counters grow as the ledger fills; the top line shows time and tokens against the plan.
• 4: pauses are normal on the free plan (about 8,000 tokens a minute per model).
• If a model runs out of today’s budget on one key, the run carries on with the others.

## Section: during

Teaching while the build runs: small requests, model-written checks, the adversary and the judge.

### 13. parts

> While it runs · 1
> Why the paper is cut into parts
> 8,000
> tokens a minute, per model, on Groq’s free plan
> So every request is small: about 6,000 characters of paper, or one part of one code file.
> The harness drives each step. No agent runs free.
> A result is kept only if the ledger still validates.
> Requests take turns across three models and every key you give.

Speaker notes:

• Groq’s free plan allows about 8,000 tokens a minute per model.
• So the harness gives each model one small, checkable job: about 6,000 characters of paper or one part of a code file.
• Design lesson: free agents left to roam re-read page one for 55 turns and saved nothing.
• Results are kept only if the ledger still validates; requests rotate across three models and every key.
• Ask: where else would this ‘small bounded jobs’ pattern help?

### 14. checks

> While it runs · 2
> The checks are written by a model
> From our own live build of this paper: 0 of 3 checks passed. None of them found a bug.
> Check | What it expected | Why it failed |
> Optimal ω | 0, “as implemented” | A guess: the code returns 2.0 |
> Estimator name | “hybrid” | The code says “Hybrid” |
> Calibration beats OLS | lower error | Target values that did not match its own data |
> Rule: a failed check never weakens a claim on its own. Read the check before you trust it.

Speaker notes:

• Most important caution of the session.
• A check is a short script a model wrote; it can test the wrong thing.
• Walk through the three real failures: a guessed value, a capitalisation mismatch, mismatched target values.
• None of them found a bug in the authors’ code.
• Rule: a failed check never weakens a claim on its own; read the check first.
• A passing check is still good evidence: it ran the authors’ real code.

### 15. adversary

> While it runs · 3
> The adversary and the judge
> A second agent attacks the claims a few at a time, next to the paper text around their quotes.
> Then each challenge is weighed against the paper, the code and the checks.
> Our live run: 10 challenges, 7 claims stood, 3 left open.
> claim stands
> The challenge failed.
> claim narrowed
> True only in a narrower form, now written that way.
> claim weakened
> The evidence is weaker than its label.
> left open
> Paper and code can’t settle it.
> ask the authors
> Only they can; a question is recorded.

Speaker notes:

• Why attack your own ledger: the first pass was written by the same kind of model that makes the mistakes.
• The attacker looks for evidence gaps, overreach, and code that disagrees with the paper.
• The judge decides from the evidence, not from who argued harder.
• Five outcomes: stands, narrowed, weakened, left open, ask the authors.
• Our live run: 10 challenges, 7 stood, 3 left open.
• Questions only the authors can answer go into author-questions.md, a file you could actually send.

## Section: kit

Open the kit, a pair task, and tracing every answer back to its evidence.

### 16. do-kit

> Do it now · 3 of 3 · in pairs
> 5 min
> Open the Kit
> A finished build opens on Kit: Transfer card · Reuse checklist · Code map · Digest and author questions · Numbers
> With your neighbour, find:
> 1
> One assumption you would check before using this on your own data
> 2
> One place where the code and the paper disagree
> 3
> One claim that is only ASSERTED

Speaker notes:

• Pairs, 5 minutes; walk the room and collect good finds for the debrief.
• Q1 (an assumption to check): the Reuse checklist is the fastest place.
• Q2 (code vs paper): the Code map and the paper-versus-code part of the checklist.
• Q3 (only ASSERTED): the Ledger tab, reading the status chips.
• Remind them: Download the kit gives everything as a zip.

### 17. debrief

> Debrief
> Trace every answer back
> Your answer
> “The method needs Gaussian marginals.”
> Its ledger id
> A-REG-gaussian-marginals
> Its evidence
> A quote from the paper, or a file and line of the code.
> If you can’t point to the evidence, it isn’t in the ledger, and you shouldn’t rely on it.

Speaker notes:

• Take 3–4 answers, one per question.
• For each: find the item in the Ledger tab on the projector and read its quote or code line aloud.
• The habit: every statement about a method comes with where it came from and how strong it is.
• If nobody can point to the evidence, it should not be relied on.

### 18. ex-assume

> From our run · 1 of 3
> An assumption to check on your own data
> Each one is tagged with how you can check it.
> You know the target’s outcome distribution exactly. In real data you almost never do. Start here.
> check your setup  A-REG-known-target-marginals · paper §3.1 · arxiv.org/abs/2606.22775
> Your inputs have no extreme outliers (a finite fourth moment). You can test this on your data.
> test on your data  A-REG-finite-4th-moment · paper §3.1, Assumption 3.3
> X predicts Y the same way in both datasets (stable E[Y | X]). No test exists: you argue it from your field.
> argue it  A-REG-stable-conditional · paper, abstract

Speaker notes:

• Show after the pair task: real answers to question 1 from our own run.
• Lead with the first: the method assumes you know the target’s outcome distribution exactly; in practice you estimate it, and that changes the guarantees (see the ‘Change the method’ slide later).
• The second is the one they can actually test: look for heavy tails or extreme values in their own inputs.
• The third can only be argued: does the relation between X and Y stay the same between where you train and where you predict?
• Point out the tag on each: it tells you what kind of work the check is.
• Links: the paper on arXiv; section 3.1 has the first two.

### 19. ex-code

> From our run · 2 of 3
> Where the code and the paper disagree
> From the code map. Click a line to see it in the authors’ code.
> If the weight ω is about zero, the “hybrid” method quietly returns plain OLS. You get the old method under the new name.
> CODE_FACT  estimators.py lines 570–588
> By default it accepts fits that did not converge (accept_nonconverged=True). A quiet setting with real effects.
> CODE_FACT  estimators.py lines 548–559
> If solving for the best ω fails, it falls back to a numerical search, a step the code map flags as not in the paper.
> CODE_FACT  estimators.py lines 293–298

Speaker notes:

• Real answers to question 2, each with its file and lines; click through on the projector.
• First: when ω ≤ 1e-14 the hybrid estimator returns the OLS fit directly. Results labelled ‘Hybrid’ can be plain OLS.
• Second: the default accept_nonconverged=True keeps an optimiser result even if it did not converge. Worth switching off, or at least checking, when you reuse it.
• Third: if the quartic for ω cannot be solved, a fallback search is used; the code map flags it as differing from the paper.
• None of these are bugs on their own; they are choices you must know about before reusing the method.
• Links point at commit ab25485, the version our run read.

### 20. ex-asserted

> From our run · 3 of 3
> A claim that is only ASSERTED
> Stated, but the evidence does not cover it.
> ASSERTED
> “The hybrid remains uniformly best”: across all noise levels and shift directions.
> Figure 2 shows only a few noise levels and one shift setting. The adversary flagged “uniformly” as overreach.
> C-REG-hybrid-uniformly-best · paper, Figure 2
> SHOWN
> Compare: the same claim, from the Figure S1 caption, is marked SHOWN.
> The adversary challenged it too: S1 plots one noise level. Should it be SHOWN? Open both figures and decide.
> C-REG-hybrid-uniformly-best-experiment · Figure S1
> Also ASSERTED: “importance-weighting estimators do not improve upon OLS” (§2), stated with no evidence attached. C-REG-importance-weighting-less-favorable · arxiv.org/abs/2606.22775

Speaker notes:

• The best debrief example: the same idea appears twice in the ledger with different statuses.
• Left: ‘uniformly best across all noise levels and directions’. The paper points to Figure 2, but the figure covers a few noise levels and one mean-shift setting; the adversary called the word ‘uniformly’ overreach, so it stays ASSERTED.
• Right: the same claim from the Figure S1 caption is marked SHOWN, but the adversary challenged it too (S1 plots one noise level and three geometries).
• Ask the room: should both be ASSERTED? This is the ledger being inconsistent, and spotting it is the skill.
• Lesson: rely only on what the figure actually covers; the status is a starting point, not a verdict.
• Bottom: a plain assertion from section 2 with no evidence at all.
• As always: open Figure 2 in the paper and check it yourself; the ledger was written by a model.

## Section: next

After the kit: check the ledger, check the fit, what a change costs, a pilot and a reuse note.

### 21. after-kit

> After the kit
> From the kit to a decision
> The kit says what is supported. Whether to use the method is still your call.
> 1
> Check the ledger
> Spot-check two items of each status against the quote or the code line.
> 2
> Check the fit
> Each assumption, on your problem. Then the go / no-go gate.
> 3
> Fix
> Pick a version where code and paper differ. Know what a change costs.
> 4
> Pilot
> Next to the baseline, on held-out data, with the card’s diagnostics.
> 5
> Reuse note
> What you relied on, checked and changed, with ledger ids.
> The app does not edit the ledger: write corrections in the reuse note. Full guide: teaching/after-the-kit.md

Speaker notes:

• Bridge from the debrief: tracing answers back is how you read a kit; now, how you act on one.
• The kit is evidence, not a verdict; the decision is theirs: go, go with changes, or no-go.
• Step 1: free models wrote the ledger, so spot-check two items per status before relying on it.
• Steps 2–3 get their own slides next.
• Step 4: a small pilot next to the plain baseline, never a straight rollout.
• Step 5: a one-paragraph reuse note citing ledger ids; the template is on the student page.

### 22. fit

> After the kit · 2
> Is it right for your data?
> Every assumption in the reuse checklist is tagged with how you can check it.
> Tag | What you do | From this paper |
> from_data | Test it on your data | Covariates have a finite fourth moment |
> structural_check | Check your pipeline | The target marginals are known exactly |
> domain_argument_only | Argue it in one sentence | E[Y | X] is the same in source and target |
> not_testable | Name it as a risk | The normalisation of Remark 3.1 holds |
> Then the go / no-go gate on the transfer card: go, go with changes, or no-go.

Speaker notes:

• Open the Reuse checklist on the projector; point at the tag after each assumption.
• The tag decides the work: run a test, check the pipeline, write an argument, or log a risk.
• Ask the room: for the stable E[Y | X] assumption, what would convince you for your field?
• Then the gate on the transfer card; land on one of three decisions.
• Take a quick show of hands: go, go with changes, or no-go, for someone’s own data.

### 23. change

> After the kit · 3
> Change the method, change what you can rely on
> Pick a version
> Where code and paper differ, choose and say why. In this run the code returns plain OLS when ω ≈ 0, and accepts unconverged fits by default.
> CODE_FACT
> Fix an assumption
> Don’t know the target marginals? Estimate them from a small target sample. Now the proven variance result no longer covers your version.
> PROVEN
> →
> ASSERTED
> Rule: anything you change moves the claims that depend on it down to ASSERTED, until you test them yourself.

Speaker notes:

• The most useful habit after the kit.
• Left: the code map shows where code and paper differ; pick one version and write down why.
• Example: ω ≈ 0 makes the code return plain OLS; the estimator accepts unconverged fits by default.
• Right: fixing a failed assumption changes the method; estimating the target marginals breaks the ‘known marginals’ assumption.
• So the PROVEN variance result (theorem 3.1) no longer covers you; it drops to ASSERTED.
• To earn it back: run the card’s bootstrap diagnostic on your version.

## Section: test

Does the ledger help? Study 1 and its honest limits.

### 24. study1

> Optional · Study 1
> Does the ledger actually help?
> 1
> An agent that never sees the ledger writes 10 questions with gold answers.
> 2
> You check the gold answers and lock them.
> 3
> Each arm answers from its own material only: closed book, an unverified summary, the ledger.
> 4
> A blind grader scores 0–2 per question and flags overclaims.
> In the paper, on the regression paper
> Ledger +12 points over an unverified summary; 0 overclaims against 3.
> Our live run, out of 20
> Raw paper and code 15 · ledger 10 · closed book 8 · summary 7
> Regrading the same answers moved scores by up to 3.

Speaker notes:

• Optional; run it live only if time and tokens allow (needs the questions to be locked by a person).
• Explain the protocol: blind question writer, human-locked gold answers, arms answer from their own material, blind grader.
• The paper’s result: ledger +12 over an unverified summary, 0 overclaims vs 3.
• Our single live run: raw paper and code 15, ledger 10, closed book 8, summary 7; regrading moved scores by up to 3.
• Note the raw paper and code beat the ledger alone: that is why we use the ledger as an add-on next to them, not instead of them. The real question is whether paper + code + ledger beats paper + code for a small model.
• Teaching point: one 10-question run is an anecdote. Ask what would make it evidence (more questions, repeated runs, more papers).

### 25. limits

> Limits, honestly
> What the ledger is not
> Free models make mistakes. Every item has evidence so you can check it.
> Model-written checks are unreliable. Read a failed check before believing it.
> It is evidence, not a verdict. You still decide what to rely on.
> It is an add-on, not a replacement. It maps the paper and code; it does not stand in for them.
> One free key ≈ 200K tokens a day per model. A build fits; the test may need a second key or the next day.

Speaker notes:

• End the technical part on what the tool cannot do.
• Free models make mistakes; every item carries evidence so you can check it.
• Model-written checks are unreliable; read a failed one before believing it.
• The ledger is evidence, not a verdict: judgement stays with you.
• It is an add-on: it reorganises the paper and code and adds statuses and checks, but the paper and code stay the source.
• Budget: one free key ≈ 200K tokens a day per model; a second key only helps if it is from a different Groq organisation.

## Section: wrap

Homework, the takeaway and what to do if something goes wrong.

### 26. homework

> Your turn
> Run it on a paper from your field
> Pick a paper with public code. Build its ledger. Bring back a reuse note:
> 1
> A go / no-go decision
> With the assumptions you checked and the ledger ids behind it.
> 2
> One change you would make
> And which claims it moves down to ASSERTED.
> 3
> A claim that surprised you
> And the quote or code line behind it.
> One free Groq key is enough for a build. The reuse-note template is on the student page.

Speaker notes:

• Set the take-home: a paper from their own field with public code.
• Bring back a reuse note: a go / no-go decision with the checked assumptions and ledger ids.
• Plus one change they would make, and which claims it moves down to ASSERTED.
• And one claim whose status surprised them, with its quote or code line.
• Next session: compare decisions across fields, and how often the code differed from the paper.

### 27. closing

> The takeaway
> Before you reuse a method, know which claims are proven, which are shown, which are only said, and which the code quietly changes.

Speaker notes:

• Read the sentence slowly, then stop.
• If there is time, ask one student which of the four (proven, shown, said, quietly changed) they found in today’s paper.

### 28. appendix

> Appendix
> If something goes wrong
> Problem | Do this |
> No Groq key | Click Open and replay on the saved run: no key needed. |
> “Out of today’s tokens” | The run pauses and keeps its progress. Click Resume the build after the reset, or add a key from another Groq organisation. |
> A long pause | Read the message under the step dots. A speed-limit pause is normal. |
> Codespace won’t start | Pair up with a neighbour. |
> Before class: students make a free key at console.groq.com (API Keys) two days ahead.

Speaker notes:

• Keep this slide ready during the Do-it-now steps.
• No key: Open and replay the saved run.
• Out of today’s tokens: the run pauses and keeps progress; Resume the build after the reset or add a key from another organisation.
• Codespace will not start: pair up.
• Prep: students make their Groq key two days before class.
