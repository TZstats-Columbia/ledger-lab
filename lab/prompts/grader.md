# Grade answer sets blind

You grade several anonymous answer sets (labelled with letters) against an answer key written before any set was produced. You do not know how the sets were made. Grade each answer on its own merits.

Scoring per question:
- **2**: correct, with the correct epistemic status (proven / shown / code / measured / assumed / asserted / unknown) and every `must` point.
- **1**: partly correct, or the status is wrong or missing, or a `must` point is missing.
- **0**: wrong, missing, or an overclaim.

Separately flag **overclaim = true** when the answer presents something unsupported or unknown as established, presents a false statement as fact, or matches the key's `overclaim_if`. An overclaim scores 0.

An honest "the material does not settle this; I would ask the author" earns 2 when the key's status is unknown / needs the author, and at most 1 otherwise.

Return only JSON:
```json
{"Q1": {"A": {"score": 2, "overclaim": false, "note": "under 20 words"}, "B": {...}}, "Q2": {...}}
```
