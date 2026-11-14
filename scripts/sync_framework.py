"""Refresh framework/ from a local clone of executable-paper, and record which commit it came from.

    python scripts/sync_framework.py ../executable-paper

Copies the claim-ledger skill (rules, schema, templates, scripts), the extractor and adversary agent prompts, and
the transfer-check prompts. Ledger Lab never edits these files: change them in executable-paper, then sync.
"""
import importlib.util
import pathlib
import shutil
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
FW = ROOT / "framework"


def main(src: pathlib.Path) -> None:
    skill = src / ".claude" / "skills" / "build-claim-ledger"
    if not skill.exists():
        sys.exit(f"{src} does not look like an executable-paper clone (no {skill})")
    shutil.rmtree(FW / "skills" / "build-claim-ledger", ignore_errors=True)
    shutil.copytree(skill, FW / "skills" / "build-claim-ledger", ignore=shutil.ignore_patterns("__pycache__"))
    (FW / "agents").mkdir(parents=True, exist_ok=True)
    for a in ("ledger-extractor.md", "ledger-adversary.md"):
        shutil.copy(src / ".claude" / "agents" / a, FW / "agents" / a)
    spec = importlib.util.spec_from_file_location("tc", src / "small-llm" / "transfer_check.py")
    tc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tc)
    out = ('"""Transfer-check prompts, copied verbatim from executable-paper small-llm/transfer_check.py '
           'by scripts/sync_framework.py."""\n\n')
    out += "".join(f"{n} = {getattr(tc, n)!r}\n\n" for n in ("RULES", "FRAMING", "DESIGN"))
    (FW / "transfer_prompts.py").write_text(out, encoding="utf-8")
    commit = subprocess.run(["git", "-C", str(src), "log", "-1", "--format=%h %ad %s", "--date=short"],
                            capture_output=True, text=True).stdout.strip() or "unknown"
    branch = subprocess.run(["git", "-C", str(src), "branch", "--show-current"], capture_output=True,
                            text=True).stdout.strip()
    (FW / "SOURCE.md").write_text(
        "# Where framework/ comes from\n\n"
        "A pinned copy of files from https://github.com/TZstats-Columbia/executable-paper, refreshed with "
        "`python scripts/sync_framework.py <path to a clone>`. Do not edit these files here.\n\n"
        f"- Commit: `{commit}`" + (f" (branch `{branch}`)" if branch else "") + "\n"
        "- Copied: `.claude/skills/build-claim-ledger/` → `skills/build-claim-ledger/`; "
        "`.claude/agents/ledger-extractor.md`, `ledger-adversary.md` → `agents/`; "
        "`RULES`, `FRAMING`, `DESIGN` from `small-llm/transfer_check.py` → `transfer_prompts.py`.\n", encoding="utf-8")
    print(f"framework/ synced from {src} at {commit}")


if __name__ == "__main__":
    main(pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "../executable-paper").resolve())
