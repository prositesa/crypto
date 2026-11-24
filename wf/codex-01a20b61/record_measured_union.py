"""Record exact combined source/static evidence without claiming a qualifying pass."""
import hashlib
import json
from pathlib import Path
import subprocess

C = Path("C:/Users/NSDAA/CRYPTO")
R = C / ".claude/worktrees/p6-phase-join-01a20b61"
A = C / ".cache/integration/p6-phase-join-01a20b61"
HEAD = "8fc49877567ebf9f05362be66a931586be0b91ba"
BASE = "4c2399027f0b965601146b8a547e6bbeddbb40fd"
git = lambda *args: subprocess.check_output(["git", "-C", str(R), *args])
assert git("rev-parse", "HEAD").decode().strip() == HEAD and not git("status", "--porcelain")
pins, joins = {}, {}
for kind in ("scaffold", "architecture", "service"):
    plan_raw = (A / ("measured-join-plan-" + kind + ".json")).read_bytes()
    plan = json.loads(plan_raw)
    assert not set(pins) & set(plan["source_pins"])
    pins.update(plan["source_pins"])
    proof_path = A / plan["evidence_directory"] / "SOURCE-GUARD.json"
    proof_raw = proof_path.read_bytes()
    proof = json.loads(proof_raw)
    assert proof["all_other_product_test_bytes_held"] is True
    joins[kind] = {"incoming": plan["incoming"], "source_guard_sha256": hashlib.sha256(proof_raw).hexdigest()}
assert len(pins) == 20
for name, pin in pins.items():
    assert hashlib.sha256(git("show", HEAD + ":" + name)).hexdigest() == pin
changed = set(git("diff", "--name-only", BASE, HEAD).decode().splitlines())
assert changed - set(pins) <= {"docs/HANDOFF.md", "docs/spec/lessons.md", "docs/spec/mistakes-ledger.md"}
stdout_raw = (A / "union-static-8fc/stdout.txt").read_bytes()
stdout = stdout_raw.decode("utf-8")
assert "PREGATE GREEN (static)" in stdout and "FENCE-GUARD GREEN net_new=0 files_red=0 shim=0" in stdout
rows = stdout.splitlines()
scope = lambda prefix: json.loads(next(line[len(prefix):] for line in rows if line.startswith(prefix)))
B = scope("PREGATE-AFFECTED ")
leg_A = scope("PREGATE-LEG-A ")
assert len(B) == 62 and len(leg_A) == 4
record = {
    "status": "EXACT_REVIEWED_COMPONENT_UNION_STATIC_GREEN_FULL_RUNTIME_OPEN",
    "head": HEAD, "base_for_this_delta": BASE, "clean_pushed_branch": "codex/p6-phase-join-01a20b61",
    "source_pins": pins, "joins": joins, "all_other_product_test_bytes_held": True,
    "static": {"exit": 0, "python_files": 20, "changed_files": 23, "fence_net_new": 0,
               "stdout_sha256": hashlib.sha256(stdout_raw).hexdigest(), "selected_B": B, "required_A": leg_A},
    "component_diagnostics": {
        "architecture": "123PASS on1e/45db +ONLYcleanup1PASS on5cbf/c2c761; sameguardprod and otherinputs held",
        "scaffold": "18PASS on5b/1ecffe",
        "service": "14PASS onD48/f7f2",
        "invalid_selector_attempt": "D48A/937f7c: exit4,zeroexecuted; not productfailure or pass",
    },
    "source_review_scope": "Three exact component deltas only; final coherent phase source review not inferred",
    "whole_runtime": "NOT_RUN_ON_KNOWN_PROTECTED_INPUTS; old4c B RED90/PASS5455/SKIP1 immutablea7d",
    "P5_dependency_context": "54old4c protected rows; P5 current source differs, actual owner release/contextual join needed before new whole runtime",
    "native_default_installed_IMAGE_phase_finaltrain_release_deploy": "OPEN",
}
raw = (json.dumps(record, indent=2, sort_keys=True) + "\n").encode()
destination = A / "MEASURED-UNION-8FC.json"
assert not destination.exists()
destination.write_bytes(raw)
print(json.dumps({"head": HEAD, "source_paths": len(pins), "selected_B": len(B),
                  "required_A": len(leg_A), "record_sha256": hashlib.sha256(raw).hexdigest()}))
