"""Correct an unexecuted workflow-only post-PASS schema assertion, without replay."""
from pathlib import Path
import ast
import hashlib
import json

R = Path("C:/Users/NSDAA/CRYPTO")
T = R / "_wf/codex-01a187fc/run_startup_vertical_healthy6_checked_20261113.py"
E = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/root-homes-pin-repair-v1"
sha = lambda raw: hashlib.sha256(raw).hexdigest()
old = T.read_bytes()
assert sha(old) == "0b520641b99befd24ceb9290d3c6cde04d5caa865f82e394c819ade572791cc0"
a = b'assert actual["failures"] == [] and actual["skips"] == []'
b = b'assert actual["failures"] == [] and actual["skips"] == {}'
assert old.count(a) == 1
new = old.replace(a, b, 1)
compile(ast.parse(new.decode("utf-8")), str(T), "exec")
saved = E / "ORCHESTRATOR.before-skip-schema-correction.py"
proof = E / "POSTPASS_SKIP_SCHEMA_CORRECTION.json"
assert not saved.exists() and not proof.exists()
saved.write_bytes(old)
assert T.read_bytes() == old
T.write_bytes(new)
proof.write_bytes((json.dumps({"before_sha256": sha(old), "after_sha256": sha(new),
    "status": "AST_COMPILE_ONLY_UNEXECUTED_POSTPASS_ASSERTION_CORRECTED",
    "measured_schema": "Actual canonical strict report/archive skips is a mapping, observed {}.",
    "actual_RED_unchanged": "Original HEALTHY6 exit1 stopped and archived before this PASS-only assertion, so its 1FAIL+5PASS result is unaffected.",
    "scope": "Own workflow only; canonical tools/source/Git/HANDOFF unchanged; no test or gate rerun."}, indent=2) + "\n").encode("utf-8"))
print(json.dumps({"after_sha256": sha(new), "proof_sha256": sha(proof.read_bytes()), "tests_rerun": False}))
