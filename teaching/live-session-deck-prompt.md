# Live session deck: Claude Design prompt

Paste everything inside the box below into Claude Design to generate the slides for a live, hands-on class on Ledger Lab. The deck alternates between teaching slides and **"Do it now"** slides where everyone switches to the app, so you can teach while students build their own ledger.

Student link: <https://ledger-lab-columbia.vercel.app>
Repository: <https://github.com/TZstats-Columbia/ledger-lab>

Before class (send to students two days ahead): make a free Groq account at <https://console.groq.com>, create an API key under **API Keys**, and keep it somewhere private. Check that every student can open a Codespace on the repository (it needs access to `TZstats-Columbia/ledger-lab`).

---

```text
Make a presentation deck for a live, hands-on class of about 75 minutes. I present it at the front of the room while 20–40 graduate students in statistics and data science follow along on their own laptops. The deck alternates between short teaching slides and "Do it now" slides, where everyone (me included) switches to the app and does one step. I teach what is happening while the app runs.

THE TOOL
Ledger Lab (student page: ledger-lab-columbia.vercel.app). You give it a research paper and the authors' code. AI agents on Groq's free plan read both and build a verified claim ledger: every claim and assumption in the paper, each with a short quote and a status saying how well it is supported. The agents run the authors' code to check central claims, a second agent attacks the ledger, and each challenge is settled from the evidence. The ledger is the paper and its code reorganised, plus more: every claim, assumption and code fact mapped to its quote or file and line, in about a tenth of the tokens, plus statuses, checks, challenges and author questions. It is an add-on that helps a small model find and use the right parts of the paper and code, never a replacement for them. Out comes a transfer kit for reusing the method safely: a transfer card, a reuse checklist, a code map and a compact method digest. An optional test (Study 1 of the paper "Answering to Two Parties") measures whether the ledger actually helps someone answer questions about the paper.

THE BIG IDEA TO TEACH
Reading a paper is not the same as knowing which of its claims you can rely on. A claim the paper proves, a claim it only shows in one experiment, a claim it merely asserts, and an assumption it never states are different things, and the code sometimes does something different from what the paper says. The ledger makes those differences explicit, each one tied to a quote or a line of code, so you can decide what is safe to reuse.

SESSION FLOW (one section per row; "DO IT NOW" means a full-screen action slide)
1. Title: "Which claims can you trust? Building a verified claim ledger, live." Subtitle: Ledger Lab, a paper and its code in, a verified ledger and a transfer kit out.
2. The problem (2 slides): you want to reuse a method from a paper. What breaks in practice: hidden assumptions, results shown on one dataset presented as general, code defaults that differ from the paper's formulas. Ask the room: "When did a method you copied from a paper not behave as promised?"
3. The ledger in one picture: a claim card with id, statement, quote, status chip and evidence (section of the paper or file and line of the code).
3b. What the ledger is: "Claim ledger = the paper and code, reorganised, plus more." Three cards: reorganised (everything mapped with its evidence, about 10× fewer tokens), plus more (statuses, checks, challenges, author questions), an add-on (a small model reads it first, then opens the exact passage or code line; keep the paper and code).
4. The status ladder, strongest to weakest, one line each:
   PROVEN (the paper proves it) · SHOWN (a figure, table or experiment shows it) · MEASURED (a check that ran the authors' code confirms it) · DERIVED (follows from other ledger items) · CODE_FACT (what the code actually does, with file and line) · ASSERTED (stated, no proof or evidence) · ASSUMED_EXPLICIT (a stated assumption) · ASSUMED_IMPLICIT (an assumption relied on but never stated) · CONTESTED (a challenge against it is unresolved).
5. Quick quiz slide (interactive, no answers shown until I click): three short sentences from a regression paper; students call out which status each gets. Example sentences: "Under Assumption 3.4 the estimator is consistent (Theorem 2)" → PROVEN; "In our simulations the hybrid estimator beats OLS" → SHOWN; "The method extends naturally to classification" → ASSERTED.
6. DO IT NOW: Open your Codespace. Steps: open ledger-lab-columbia.vercel.app → Open in GitHub Codespaces → paste your Groq key into GROQ_API_KEY → Create codespace → Trust Folder & Continue → click Open Ledger Lab. Show a small "Stuck?" box: no key yet → open the saved sample run with "Open and replay" (needs no key); the app badge should say "key from Codespace secret".
7. While Codespaces start (about 2 minutes): the six steps as a horizontal pipeline diagram, one short line each:
   1 Read the paper (each part becomes claims and assumptions with quotes) → 2 Read the code (code facts with line numbers, flags where code and paper disagree) → 3 Run checks (a short script calls the authors' functions to test central claims) → 4 Attack (a second agent tries to break claims, a few at a time) → 5 Settle (each challenge is upheld, narrowed, downgraded, left open or sent to the authors) → 6 Package the kit.
8. DO IT NOW: Start a build. Paste the paper link https://arxiv.org/abs/2606.22775 and the code link https://github.com/TZstats-Columbia/target-aware-linear-regression → Build the ledger. Note: the build takes about 3 minutes with several keys and about 6 minutes on one free key.
9. "What you are watching" (keep this slide up during the build): a labelled screenshot-style mock of the live page: step dots across the top, a banner saying which step is running and why, six step cards with progress bars, four counters (claims, assumptions, checks passed, challenges), the time-and-tokens line, and the Activity feed. Callout: "Pausing N s for Groq's free-plan speed limit… This is normal" means the free plan allows about 8,000 tokens a minute per model, and the app takes turns across three models.
10. Teach during the build (3 slides, one per stage as it lights up):
   a. Why the paper is cut into parts: every request must fit the free plan's 8K tokens a minute, so the harness drives one small, bounded request at a time and only keeps results that still validate.
   b. Checks are written by a model: a failed check can mean the model tested the wrong thing (guessed a value, mismatched a name). A failed check never downgrades a claim on its own; read it before trusting it.
   c. The adversary and the judge: why a second agent attacks the ledger, and the five outcomes (claim stands, narrowed, weakened, left open, ask the authors).
11. DO IT NOW: Open the Kit. The finished build opens on the Kit tab: Transfer card, Reuse checklist, Code map, Digest and author questions, Numbers. Pair task (5 minutes): with your neighbour, find (1) one assumption you would have to check before using this method on your own data, (2) one place where the code and the paper disagree, (3) one claim that is only ASSERTED.
12. Debrief: collect answers from 3–4 pairs. Show how each answer traces back to a quote or a line of code in the Ledger tab.
13. Does the ledger help? (Study 1, optional live): an independent agent writes 10 questions with gold answers; you review and lock them; then each "arm" answers from its own material only (closed book, an unverified summary, the ledger, and on paid plans the final package and the raw paper and code); a blind grader scores 0–2 per question and flags overclaims. Paper result on the regression paper: the ledger scored 12 points higher than an unverified summary, with 0 overclaims against 3. Our own runs are noisier: regrading the same answers moved scores by up to 3 of 20, and in one live run the raw paper and code scored 15/20 against the ledger's 10/20. Teach this honestly: one 10-question test cannot separate close arms.
14. Limits, honestly: free models make mistakes; checks written by a model are unreliable; the ledger is evidence you still have to read, not a verdict. Each free key gets about 200K tokens a day per model: one build fits easily, but the test may need a second key (from another Groq organisation) or the next day.
15. Your turn (homework): run Ledger Lab on a paper from your own field with public code; bring back one claim whose status surprised you and one item from the reuse checklist you would actually check.
16. Closing: the one-line takeaway: "Before you reuse a method, know which claims are proven, which are shown, which are only said, and which the code quietly changes."

DESIGN
- Clean, academic, high contrast, readable from the back of a lecture hall: big type, at most 5 short lines per slide, no paragraphs.
- Colour-code the statuses consistently on every slide: green for PROVEN/SHOWN/MEASURED, blue for CODE_FACT/DERIVED, amber for ASSERTED and assumptions, red for CONTESTED. Use the same colours for the challenge outcomes (stands = green, narrowed/weakened = amber, open/ask the authors = grey).
- "DO IT NOW" slides look different from teaching slides (a strong accent band, a large step number, the exact buttons to click in bold, and a small timer such as "3 min"), so students can see at a glance that it is time to act.
- Use simple diagrams, not stock photos: the six-step pipeline, the status ladder, the claim card, the arms of the test.
- Speaker notes on every slide: what to say in 2–4 sentences, what to point at on screen, and what to do if a student is stuck.
- Add a final appendix slide "If something goes wrong": no Groq key → Open and replay the saved sample; "out of today's tokens" → the run pauses and keeps its progress, click Resume the build after the reset or add a second key from another Groq organisation; Codespace will not start → pair up with a neighbour.
```
