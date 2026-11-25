"""One real observer semantic mutation, never merged into production."""

import ast
from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess

C = Path("C:/Users/NSDAA/CRYPTO")
W = C / ".claude/worktrees/mut-p6-r8-primary-01a20b61-never-merge"
A = Path(__file__).resolve().parent
CLAIM = "25e0bdd44e740a2c5b585fc85ca3502dbd0d26fc"
SUBJECT = "tests/unit/deploy/brain_process_controls.py"
ORACLE = "tests/unit/deploy/test_brain_process_control_errors.py"


def git(*args):
    return subprocess.check_output(["git", "-C", str(W), *args])


assert json.loads((A / "CLAIM-SYNC.json").read_bytes())["terminal"] is True
assert git("rev-parse", "HEAD").decode().strip() == CLAIM
assert not git("status", "--porcelain")
reuse = json.loads((A / "BASELINE-REUSE-PROOF.json").read_bytes())
assert reuse["status"] == "ACTUAL_RUNTIME_IMPORT_CLOSURE_AND_TEST_LOCK_INPUTS_EXACT"
before = (A / "before.py").read_bytes()
assert (W / SUBJECT).read_bytes() == before
assert (W / ORACLE).read_bytes() == (A / "oracle.py").read_bytes()
tree = ast.parse(before)
owner = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "RootProcessObservation")
method = next(n for n in owner.body if isinstance(n, ast.FunctionDef) and n.name == "_kill_group")
lines = before.splitlines(keepends=True)
span = b"".join(lines[method.lineno - 1 : method.end_lineno])
needle = b'_raise_observation_failures(failures, "group signal observation and original call")'
replacement = (
    b'_raise_observation_failures(\n'
    b'            failures[::-1], "group signal observation and original call"\n'
    b'        )'
)
assert span.count(needle) == 1
changed = span.replace(needle, replacement, 1)
after = b"".join(lines[:method.lineno - 1]) + changed + b"".join(lines[method.end_lineno:])
assert after.replace(replacement, needle, 1) == before
mutant = ast.parse(after)
assert Counter(ast.dump(n, include_attributes=False) for n in ast.walk(tree) if isinstance(n, ast.Assert)) == Counter(ast.dump(n, include_attributes=False) for n in ast.walk(mutant) if isinstance(n, ast.Assert))
compile(mutant, SUBJECT, "exec")
(W / SUBJECT).write_bytes(after)
(A / "mutant.py").write_bytes(after)
patch = git("diff", "--full-index", "--", SUBJECT)
(A / "PRIMARY_ORDER.full-index.patch").write_bytes(patch)
proof = {"status": "ONE_OWNER_CALL_ARGUMENT_MUTATED_NO_ORACLE_EDIT", "claim_head": CLAIM, "subject": SUBJECT, "owner": "RootProcessObservation._kill_group", "actual_semantic_change": "pass failures[::-1] rather than failures to the original aggregator; later mandatory callback error replaces initiating observation", "before_sha256": hashlib.sha256(before).hexdigest(), "mutant_sha256": hashlib.sha256(after).hexdigest(), "patch_sha256": hashlib.sha256(patch).hexdigest(), "whole_inverse_byte_exact": True, "unchanged_oracle_sha256": hashlib.sha256((W / ORACLE).read_bytes()).hexdigest(), "all71_original_assertion_ASTs_held": sum(isinstance(n, ast.Assert) for n in ast.walk(tree)) == 71, "other_source_modules_and_native_subjects": "HELD", "expected_existing_oracle": "_require_primary: assert actual is primary; mandatory original and owned FD retirement still actually happen", "healthy_baseline_reused_not_replayed": True, "runtime_result": "UNRUN", "never_merge": True}
(A / "SOURCE-GUARD.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
hf = W / "docs/HANDOFF.md"
row = ("- **P6 P2 ONE-CALL SEMANTIC MUTANT PREPARED / NEVER MERGE, 2026-11-25:** After claim25e0bdd4/push/terminal normal sync, ONLY RootProcessObservation._kill_group passes failures[::-1] to the unchanged aggregation helper. Whole inverse is exact; all71 subject assertions and oraclea761 remain held. This reinstates the actual later-mandatory-callback overwrite while still forwarding original cleanup once; it is not own-Code/DATA authentication or a fake UID subject. Healthy actual11ae6c/current99c7f6 reused after exact63 runtime import/config proof; no unchanged baseline replay. Actual real-path static and ONE original Linux x86 DIAG follow. Parent sourcea730/PR217 and nativeUID1101 coverage remain unchanged/open. Evidence p6-r8-primary-mutation-01a20b61/v1.\n\n").encode()
hf.write_bytes(row + hf.read_bytes())
print(json.dumps(proof))
