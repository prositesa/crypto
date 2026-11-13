"""Immutable one-function diagnostic delivery; Root alone integrates/runs it."""
from pathlib import Path
import hashlib
import json

e = Path(__file__).parent
w = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_716d3a0b-6d1-1")
sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
read = lambda path: json.loads(path.read_text(encoding="utf-8"))
name = "tests/unit/service/test_native_paper_primary_observed.py"
proof = read(e / "PROOF.json")
typed = read(e / "INTAKE_DIAG_MYPY1_RESULT.json")
assert typed["exit"] == 0 and typed["identity_qualified"] and typed["all_live_context_unchanged"]
assert all(row["exit"] == 0 for row in read(e / "STATIC2.json"))
assert sha(e / "candidate" / name) == proof["candidate_sha256"] == typed["before"][name]
assert sha(w / name) == proof["original_sha256"]
start = read(e / "INTAKE_DIAG_MYPY1_START.json")
assert all(sha(w / path) == value for path,value in start["context_before"].items())
delivery = e / "delivery" / name
assert not delivery.exists()
delivery.parent.mkdir(parents=True, exist_ok=True)
delivery.write_bytes((e / "candidate" / name).read_bytes())
artifacts = ["AUTHOR_CLAIM.json", "STATIC1.json", "STATIC2.json", "PROOF.json", "DIAGNOSTIC.patch", "INTAKE_DIAG_MYPY1_RESULT.json", "INTAKE_DIAG_MYPY1_START.json"]
data = {
    "owner": "/root/recovery_source", "Root_claim": "W2cffd7/mainba4c", "Root_claim_sha256": "13484edde2fb1931e7562cd0f0ab33c868dde7efef2adeac5027e3dbaca711c9",
    "status": "DIAGNOSTIC_ONE_FUNCTION_STATIC_FROZEN_RUNTIME_UNRUN",
    "logical": name, "only_function": "_prepare_original_primary_for_source_error",
    "original": proof["original_sha256"], "candidate": sha(delivery), "delivery": str(delivery),
    "artifacts": {path: sha(e / path) for path in artifacts},
    "existing_observer": proof["observer"],
    "Root_current_basis": "3561a37a12ae5e8ebb6dbf63f1045c52f15a5ea8; initiala186/orderc3b6 and product7 unchanged; observer227e.",
    "checks": "Ruff/format STATIC2 PASS1; Mypy actualPASS2 candidate+existingobserver, identity/full current2090 unchanged; wholeRAW/outsideAST exact; removal of localimport+with-wrapper restores ENTIRE original function AST; every original arg/assert/deadline/setting/return exact.",
    "deadline": "Original first three statements including sole deadline sample unchanged and BEFORE added import/observer; diagnostic consumes existing horizon, never shifts/replaces sample or adds clocks/refresh.",
    "history": "Initial import-before-sample draft was AST/Ruff only; STATIC1raw retained. Corrected ordering before Mypy/freeze; no runtime or physical changes.",
    "actual_measured_red": "Original6 failed before primaryapproval, targetE2 neverentered. Underlying collection exception UNMEASURED; same identityhash is not a cause. Four secondary lifetime errors retained separately.",
    "Root_next": "Integrate exact onefile only after hash validation; Root ONE literal commit-case diagnostic via existing wrapper7dbbc4bc/IR1d9a13e5; preserve first real exception/trace scalar output and all previous RED receipts; no broad6 rerun or guard/age/budget change.",
    "literal_selector": proof["literal_target"],
    "runtime": "UNRUN_PENDING_LINUX", "phase_acceptance": "OPEN", "physical_source_changes": False, "Git_operations": False,
}
p = e / "SOURCE_FREEZE.json"
p.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"freeze": sha(p), "candidate": sha(delivery), "patch": sha(e / "DIAGNOSTIC.patch"), "proof": sha(e / "PROOF.json"), "mypy": sha(e / "INTAKE_DIAG_MYPY1_RESULT.json")}))
