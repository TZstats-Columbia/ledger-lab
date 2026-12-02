"""Write the two downloads on the student page, from kit/ and the saved sample.

    python scripts/build_kit_downloads.py

site/ledger-skills.zip   START-HERE.md and the guided skills, for kits made before the zip included them
site/example-kit.zip     the class example's kit, as the app would export it
"""
from __future__ import annotations

import io
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "lab"))
import pipeline as P  # noqa: E402


def stable(files: dict[str, bytes]) -> bytes:
    """A zip that is byte-identical when its contents are: sorted names, fixed dates."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name in sorted(files):
            info = zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0))
            info.compress_type, info.external_attr = zipfile.ZIP_DEFLATED, 0o644 << 16
            z.writestr(info, files[name])
    return buf.getvalue()


def skills_files() -> dict[str, bytes]:
    return {f"ledger-skills/{rel}": f.read_bytes() for f, rel in P.kit_skill_files()}


def example_files() -> dict[str, bytes]:
    P.WORKSPACES = ROOT / "samples"
    z = zipfile.ZipFile(io.BytesIO(P.kit_zip(P.Project("target-aware-regression"))))
    return {n: z.read(n) for n in z.namelist()}


if __name__ == "__main__":
    for name, files in (("ledger-skills.zip", skills_files()), ("example-kit.zip", example_files())):
        (ROOT / "site" / name).write_bytes(stable(files))
        print(f"site/{name}: {len(files)} files")
