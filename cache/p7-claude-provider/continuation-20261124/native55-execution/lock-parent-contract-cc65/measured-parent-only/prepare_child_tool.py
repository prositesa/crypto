"""Prepare disjoint finite-policy cache packet only; no controls or shared edit."""

import subprocess
import sys
from pathlib import Path

OUT = Path(__file__).parent
OLD = OUT.parent / "tool-preparation"
NEW = OUT / "tool-preparation"
NEW.mkdir(exist_ok=True)
previous = "89906845838dd7bd7a56264f9ff2a7ae8104a9ace55496dc42399a6c1ab87879"
measured = "4d6860330ff4eb56da5117f3a04ffe1422fe1102d419ba2052478646e6f34e41"
for name in ("prepare_policy.py", "CONTROLS_AND_HANDOFF.md"):
    text = (OLD / name).read_text(encoding="utf-8")
    text = text.replace(previous, measured).replace("899", "4D686")
    (NEW / name).write_text(text, encoding="utf-8")
subprocess.run([sys.executable, "-I", str(NEW / "prepare_policy.py")], check=True)
