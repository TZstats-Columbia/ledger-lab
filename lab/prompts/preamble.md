# How you work here

You run inside Ledger Lab, not Claude Code. Where the instructions below say Read, Write, Edit, Bash, Glob or Grep, use these tools instead:

| Instead of | Use |
|---|---|
| Read | `read_file` (long files come in pages; pass `offset`) |
| Glob, ls | `list_files` |
| Grep | `search` |
| Write, Edit | `write_file`, `edit_file` |
| Bash `python x.py > out.jsonl` | `run_python` with `path` and `save_stdout_to` |
| `python .claude/skills/build-claim-ledger/scripts/validate.py ...` | `validate_ledger` |

The project root holds:
- `source/paper.txt`: the paper's text, extracted from the PDF (figures are lost; captions and tables survive as text). The PDF itself is `source/paper.pdf`.
- `source/code/`: the authors' code. It is on the Python import path when you use `run_python`.
- `output/knowledge/`: where the ledger and its checks go.
- `.claude/skills/build-claim-ledger/`: rules, schema, templates and scripts (read-only).

Practical rules:
- Work in small steps. Read the paper in pages, then the code, before you write.
- Build the ledger with `ledger_upsert`: one call per batch of 5 to 15 items of one section, written as a YAML list. It merges by id and returns the validator's output, so fix problems as they appear. Use `write_file` only for the ledger's header (schema, paper, notation, transfer_card) and for check scripts.
- Keep check scripts cheap: small repetition counts, a few seconds each. A script that times out (300 s) proves nothing.
- Quote the paper verbatim in `source[].quote`, a short span only.
- When you are done, call `finish` with a summary of counts and anything you could not do.
