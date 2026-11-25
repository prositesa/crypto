"""A result-only commit may not change the measured semantic mutant."""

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
assert subprocess.check_output(["git", "-C", str(a.repo), "rev-parse", "HEAD"]).decode().strip() == a.head == "809e4576db30b0d7bd1277a5e6bfd682d21a9610"
assert subprocess.check_output(["git", "-C", str(a.repo), "diff", "--name-only"]).decode().splitlines() == ["docs/HANDOFF.md"]
assert hashlib.sha256((a.repo / "tests/unit/deploy/brain_process_controls.py").read_bytes()).hexdigest() == "73dbb78a3b957febda6dea09c99ba5ac76d9e6d8e58b6bf40ed41eb6341224c1"
result = json.loads((A / "CAUSAL-INSPECTION.json").read_bytes())
assert result["outcomes"] == {"failed": 2, "passed": 9}
assert result["status"] == "GENUINE_SEMANTIC_MUTANT_KILLED_BY_TWO_UNCHANGED_ORACLES"
print(json.dumps({"status": "DOCS_ONLY_RESULT_BOUND_TO_ACTUAL_MUTANT", "source_code_held": True}))
