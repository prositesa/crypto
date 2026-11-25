"""Bind the one exact source delta and explicit return to the actual commit."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess

p = argparse.ArgumentParser()
p.add_argument("--repo", type=Path, required=True)
p.add_argument("--head", required=True)
a = p.parse_args()
A = Path(__file__).resolve().parent
W = a.repo
P = "scripts/linux_default_ca_control.py"
head = subprocess.check_output(["git", "-C", str(W), "rev-parse", "HEAD"]).decode().strip()
assert head == a.head == "668524e03da69429624980dbed85b4436f4f765d"
guard = json.loads((A / "SOURCE-GUARD.json").read_bytes())
assert hashlib.sha256((W / P).read_bytes()).hexdigest() == guard["after_sha256"]
static = json.loads((A / "ACTUAL-STATIC.json").read_bytes())
assert static["status"] == "ACTUAL_REAL_PATH_NORMAL_STRICT_STATIC_GREEN"
assert all(row["exit"] == 0 for row in static["checks"])
allowed = {P, "docs/HANDOFF.md", "docs/spec/lessons.md", "docs/spec/mistakes-ledger.md"}
names = subprocess.check_output(["git", "-C", str(W), "diff", "--name-only"]).decode().splitlines()
assert set(names) == allowed
assert (W / "docs/HANDOFF.md").read_bytes().startswith(b"- **P6 DEFAULT BOOTSTRAP HELPER RETURN")
assert guard["whole_inverse_byte_exact"] is True
print(json.dumps({"status": "EXACT_SOURCE1_DOCS3_AND_RETURN_PREFLIGHT_GREEN", "head": head}))
