"""The guided skills: in the kit zip, well formed, site downloads up to date, and the blind check does what it says.

    python tests/test_kit_skills.py
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import build_kit_downloads as B  # noqa: E402

SKILLS = ROOT / "kit" / ".claude" / "skills"
CHECK = SKILLS / "reproduce-a-result" / "scripts" / "blind_check.py"


def run(cmd: str, d: Path) -> tuple[int, str]:
    r = subprocess.run([sys.executable, str(CHECK), cmd, str(d)], capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


def test_skills_are_well_formed():
    for d in SKILLS.iterdir():
        head = yaml.safe_load(re.match(r"---\n(.*?)\n---\n", (d / "SKILL.md").read_text(encoding="utf-8"), re.S)[1])
        assert head["name"] == d.name and 0 < len(head["description"]) <= 1024, d.name


def test_downloads_are_current():
    for name, files in (("ledger-skills.zip", B.skills_files()), ("example-kit.zip", B.example_files())):
        z = zipfile.ZipFile(ROOT / "site" / name)
        assert {n: z.read(n) for n in z.namelist()} == files, f"run scripts/build_kit_downloads.py: {name} is stale"
    assert "transfer-kit/ledger.yaml" in files and "transfer-kit/START-HERE.md" in files


def test_source_info():
    z = zipfile.ZipFile(ROOT / "site" / "example-kit.zip")
    info = json.loads(z.read("transfer-kit/source.json"))
    assert info["title"] == "Target-Aware Linear Regression Under Distribution Shift"
    assert info["paper_url"].endswith("2606.22775") and "github.com/" in info["code_url"] and info["commit"] == "ab25485"
    start = z.read("transfer-kit/START-HERE.md").decode()
    assert all(info[k] in start for k in ("title", "paper_url", "code_url", "commit"))
    assert B.P.arxiv_id("https://arxiv.org/pdf/2606.22775v2") == "2606.22775"
    assert B.P.arxiv_id("", "arXiv:2606.22775v2 [stat.ME] 23 Jun 2026") == "2606.22775"
    assert B.P.arxiv_id("", "see arXiv:2301.09633 for details") is None        # a citation, not the stamp


def test_blind_check():
    with tempfile.TemporaryDirectory() as t:
        d = Path(t)
        (d / "cases.py").write_text("FUNCTION = 'f'\nRTOL = 1e-6\nATOL = 1e-9\nCASES = ["
                                    "{'id': 'same', 'inputs': {'x': 1.0}}, {'id': 'off', 'inputs': {'x': 2.0}},"
                                    "{'id': 'nan', 'inputs': {'x': 3.0}}, {'id': 'broken', 'inputs': {'x': -1.0}}]\n")
        (d / "implementation.py").write_text("def f(x):\n    return {'a': [x, float('nan')]}\n")
        assert run("compare", d)[0] == 1                                   # not frozen yet
        assert run("freeze", d)[0] == 0
        assert run("freeze", d)[0] == 1                                    # only once
        (d / "reference.py").write_text("def f(x):\n    if x < 0:\n        raise ValueError('no')\n"
                                        "    return {'a': [x + (x == 2.0) * 0.1, float('nan')]}\n")
        code, out = run("compare", d)
        assert code == 0 and "SCORE: 2 of 3 cases" in out and "(1 not scored)" in out, out
        (d / "implementation.py").write_text("def f(x):\n    return 0\n")
        code, out = run("compare", d)
        assert code == 1 and "Changed after the freeze" in out, out
    with tempfile.TemporaryDirectory() as t:                               # the authors' code is already there
        d = Path(t)
        for f in ("cases.py", "implementation.py", "reference.py"):
            (d / f).write_text("FUNCTION = 'f'\nCASES = [{'id': 'a', 'inputs': {}}]\ndef f():\n    return 1\n")
        assert run("freeze", d)[0] == 1


if __name__ == "__main__":
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f()
            print("ok", k)
