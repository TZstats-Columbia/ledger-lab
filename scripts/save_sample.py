"""Save a finished build as a sample run that anyone can open in the app without a key.

    python scripts/save_sample.py workspaces/<project id> <sample-name>

It copies the project's state, its build events and its outputs (ledger, checks, transfer kit) into
samples/<sample-name>/. The paper text, the authors' code and any evaluation are left out. In the app, the sample
appears under "Watch a saved run" on the home page and replays the build step by step.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "lab"))
import pipeline as P  # noqa: E402

if len(sys.argv) != 3:
    sys.exit(__doc__)
root = Path(sys.argv[1]).resolve()
P.WORKSPACES = root.parent
p = P.Project(root.name)
if not all((p.state()["stages"].get(s) or {}).get("status") == "done" for s in P.BUILD_STAGES):
    sys.exit("the build is not finished: every build stage must be done")
dest = P.save_sample(p, sys.argv[2])
size = sum(f.stat().st_size for f in dest.rglob("*") if f.is_file())
print(f"saved {dest} ({size / 1024:.0f} KB)")
