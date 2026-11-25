"""Bind one semantic subject delta and unchanged existing oracle before commit."""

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
P = "tests/unit/deploy/brain_process_controls.py"
oracle = "tests/unit/deploy/test_brain_process_control_errors.py"
assert subprocess.check_output(["git", "-C", str(a.repo), "rev-parse", "HEAD"]).decode().strip() == a.head == "25e0bdd44e740a2c5b585fc85ca3502dbd0d26fc"
guard = json.loads((A / "SOURCE-GUARD.json").read_bytes())
assert hashlib.sha256((a.repo / P).read_bytes()).hexdigest() == guard["mutant_sha256"]
assert hashlib.sha256((a.repo / oracle).read_bytes()).hexdigest() == guard["unchanged_oracle_sha256"]
assert guard["whole_inverse_byte_exact"] is True
assert guard["all71_original_assertion_ASTs_held"] is True
static = json.loads((A / "ACTUAL-STATIC.json").read_bytes())
assert static["status"] == "ACTUAL_MUTANT_AST_RUFF_FORMAT_NORMAL_STRICT_MYPY1_GREEN"
assert static["source_sha256"] == guard["mutant_sha256"]
assert set(subprocess.check_output(["git", "-C", str(a.repo), "diff", "--name-only"]).decode().splitlines()) == {P, "docs/HANDOFF.md"}
print(json.dumps({"status": "ONE_SEMANTIC_ARG_AND_EXISTING_ORACLE_PREFLIGHT_GREEN", "never_merge": True}))
