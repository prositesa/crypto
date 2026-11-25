"""Record formatter-only preparation correction; source behavior is unchanged."""

import ast
import hashlib
import json
from pathlib import Path
import subprocess

A = Path(__file__).resolve().parent
W = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/mut-p6-r8-primary-01a20b61-never-merge")
P = "tests/unit/deploy/brain_process_controls.py"
r1 = (A / "mutant.py").read_bytes()
actual = (W / P).read_bytes()
assert ast.dump(ast.parse(r1), include_attributes=False) == ast.dump(ast.parse(actual), include_attributes=False)
before = (A / "before.py").read_bytes()
replacement = b'_raise_observation_failures(failures[::-1], "group signal observation and original call")'
needle = b'_raise_observation_failures(failures, "group signal observation and original call")'
assert actual.count(replacement) == 1
assert actual.replace(replacement, needle, 1) == before
(A / "mutant-preparation-r1.py").write_bytes(r1)
(A / "mutant.py").write_bytes(actual)
patch = subprocess.check_output(["git", "-C", str(W), "diff", "--full-index", "--", P])
(A / "PRIMARY_ORDER.full-index.patch").write_bytes(patch)
p = A / "SOURCE-GUARD.json"
guard = json.loads(p.read_bytes())
guard["mutant_sha256"] = hashlib.sha256(actual).hexdigest()
guard["patch_sha256"] = hashlib.sha256(patch).hexdigest()
guard["format_preparation_refusal"] = "R1 manually split a call that still fits original line limit; original Ruff format refused. Existing formatter restored one line, exact R1 AST and inverse preserved. No runtime had run."
p.write_text(json.dumps(guard, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"source_sha256": guard["mutant_sha256"], "patch_sha256": guard["patch_sha256"], "one_line_semantic_delta": True}))
