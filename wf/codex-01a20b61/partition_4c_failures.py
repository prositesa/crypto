"""Describe failed-input context for the financial owner; never diagnose by file names."""
import hashlib
import json
from pathlib import Path
import subprocess

C = Path("C:/Users/NSDAA/CRYPTO")
P5 = Path("C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO")
A = C / ".cache/integration/p6-phase-join-01a20b61/4c-terminal-inspection-v1"
HEAD = "4c2399027f0b965601146b8a547e6bbeddbb40fd"


def git(*args):
    return subprocess.check_output(["git", "-C", str(P5), *args])


current = git("rev-parse", "HEAD").decode().strip()
clean = not git("status", "--porcelain")
summary = json.loads((A / "summary.json").read_bytes())
failed = summary["steps"]["pytest-B"]["report"]["failures"]
buckets = {"P6_ARCHITECTURE": [], "P6_SCAFFOLD": [], "P6_SERVICE": [], "P5_PROTECTED": []}
for row in failed:
    name = row["id"]
    if "tests/architecture/test_import_contracts.py::" in name or "::test_no_import_time_side_effect_and_no_mutable_global_in_src" in name:
        owner = "P5_PROTECTED"
    elif name.startswith("tests/architecture/") or "test_binance_capabilities.py::" in name:
        owner = "P6_ARCHITECTURE"
    elif name.startswith("tests/unit/scaffold/"):
        owner = "P6_SCAFFOLD"
    elif any("/" + module + "::" in name for module in (
        "test_admin_composition.py", "test_app.py", "test_operating_reader.py",
        "test_production_execution_inputs.py", "test_selfcheck.py",
    )):
        owner = "P6_SERVICE"
    else:
        owner = "P5_PROTECTED"
    buckets[owner].append(row)
identities = {}
for path in sorted({row["id"].split("::")[0] for row in buckets["P5_PROTECTED"]}):
    before = git("show", HEAD + ":" + path)
    after = git("show", current + ":" + path)
    identities[path] = {"same_test_bytes": before == after,
                        "4c_sha256": hashlib.sha256(before).hexdigest(),
                        "P5_sha256": hashlib.sha256(after).hexdigest()}
source_changes = git("diff", "--name-only", HEAD, current, "--", "src/trader/risk", "src/trader/sys/service", "src/trader/store").decode().splitlines()
assert git("rev-parse", "HEAD").decode().strip() == current
proof = {
    "failed_head": HEAD, "current_P5_head": current, "current_P5_clean": clean,
    "counts": {name: len(rows) for name, rows in buckets.items()},
    "ownership_is_coordination_not_first_cause_diagnosis": True,
    "test_input_comparison": identities, "risk_service_store_source_changes": source_changes,
    "current_P5_runtime_outcome": "UNMEASURED_BY_THIS_OBSERVATION; old4c failures never transferred to current P5",
    "failures": buckets["P5_PROTECTED"],
}
(A / "P5-DEPENDENCY-CONTEXT.json").write_text(json.dumps(proof, indent=2, sort_keys=True) + "\n", encoding="utf-8")
print(json.dumps({"counts": proof["counts"], "P5_head": current, "P5_clean": clean,
                  "same_test_files": sum(row["same_test_bytes"] for row in identities.values()),
                  "different_test_files": sum(not row["same_test_bytes"] for row in identities.values()),
                  "risk_service_store_changed_files": len(source_changes)}))
