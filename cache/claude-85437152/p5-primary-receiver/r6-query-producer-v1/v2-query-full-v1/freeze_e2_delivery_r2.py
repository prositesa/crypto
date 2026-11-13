"""Freeze CACHE delivery only after exact static/proof terminals; no product import."""
from pathlib import Path
import hashlib
import json

e = Path(__file__).parent
r = Path("C:/Users/NSDAA/CRYPTO")
w = r / ".claude/worktrees/wf_716d3a0b-6d1-1"
sha = lambda raw: hashlib.sha256(raw).hexdigest()
read = lambda path: json.loads(path.read_text(encoding="utf-8"))
inputs = {
    r / ".cache/p5-design/PLAN.md": "d89bdc11cbe75db335600f370718db711addc1f9de7547673d20bbfba7db30b2",
    r / ".cache/claude-85437152/lanes-20261112/results/p5-stage2-revise5.json": "db5fd110b61c759214dcbb31905d295be0ebcd21c92becef05da54ff51541fd0",
    r / ".cache/claude-85437152/p5-primary-receiver/root-takeover-20261113/ROOT_R6_IMPLEMENTATION_DECISIONS.json": "5e4caedd36640700e645d4c1baf717efc5b375d710dbbe974e17ad2865a12777",
    e / "READ_ONLY_PREFLIGHT.json": "0bd1dcb973b88cd77765d847a35a8153b3161faea112e267d703f6bd063315c9",
    e / "NATIVE_CATALOG_CONTRACT.json": "047df21928b3f7b9fa8d8e46e8de44d4b26b516af8a7482fa8bc58a42a1c2e34",
    e / "native-catalog-counterpart-v1/SOURCE_FREEZE.json": "f687d19d4e22fec72f19d8c5955654a200ba48e1b3eb4bc46eb270c062479022",
}
actual_inputs = {str(path): sha(path.read_bytes()) for path in inputs}
assert all(actual_inputs[str(path)] == value for path, value in inputs.items()), actual_inputs
r6 = r / ".cache/claude-85437152/lanes-20261112/results/p5-stage2-revise5.json"
r6_design = sha(read(r6)["revise6"]["design_markdown"].encode("utf-8"))
assert r6_design == "89877738b78d6f21d03f9fa2641919b2f33dd1ba049dc2804448564c28289abd"
actual_inputs[str(r6) + "#/revise6/design_markdown"] = r6_design
typed = read(e / "E2_MYPY6_RESULT.json")
assert typed["exit"] == 0 and typed["identity_qualified"]
assert read(e / "E2_MYPY6_LIVE_CONTEXT_AFTER.json")["same_all_inputs"]
for label in ("E2_STATIC16", "E2_TEST_STATIC7"):
    assert all(row["exit"] == 0 for row in read(e / (label + ".json")))
proof = read(e / "E2_SOURCE_PROOF_R2.json")
own = list(proof["files"])
pins = {name: sha((e / "candidate" / name).read_bytes()) for name in own}
assert all(value == typed["before"][name] == proof["files"][name]["after"] for name, value in pins.items())
native = e / "native-catalog-counterpart-v1/candidate_native_paper.py"
assert sha(native.read_bytes()) == typed["before"]["src/trader/risk/native_paper.py"] == "7c375bf3e71f9e284ad1956f929ee20c748d299031a25ea65ee800ac0503d1ed"
delivery = e / "delivery-e2-r2"
assert not delivery.exists()
for name in own:
    path = delivery / name
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = (e / "candidate" / name).read_bytes()
    path.write_bytes(raw)
    assert sha(path.read_bytes()) == pins[name]
context = read(e / "E2_MYPY6_START.json")["original_context"]
assert all(sha((w / name).read_bytes()) == value for name, value in context.items())

ledger_path = e / "SOURCE_ACTION_LEDGER_WIP.json"
old_ledger = ledger_path.read_bytes()
(e / "SOURCE_ACTION_LEDGER_R1.json").write_bytes(old_ledger)
ledger = json.loads(old_ledger)
ledger["historical_initial_status"] = ledger["status"]
ledger["status"] = "CACHE_DELIVERY_SOURCE_REVIEW_PENDING_RUNTIME_UNRUN"
ledger["candidate_pins"] = pins
ledger["steps"] += [{'action': 'final compiled guard audit R1 retained', 'result': 'R1/source review pending not accepted. Four len loads including nested genexpr plus tuple type alias before original census. R1_RETIRED and retired-e2-r1-evidence preserve every R1 manifest artifact exact; no whole batch replay.'}, {'action': 'closed primitive delta R2', 'result': 'Original length_of=len retained; all guard lengths and tuple kind closed. Actual active pending-Q checker+reader truthful-len donor0 and healthy SourceDATA restoration. STATIC16/TEST7PASS; paired Mypy6PASS5 identity and full livecontext2089 unchanged.'}, {'action': 'compiled R2 primitive proof', 'result': 'E2_PRIMITIVE_GUARD_PROOF_R2 lists13 actual Code objects incl repeated genexprs by qualname+line, zero LOAD_GLOBAL/NAME. No runtime probe.'}, {'action': 'freeze helper preparation failure2', 'result': 'PowerShell quoting rejected a Python -c helper generation (SyntaxError; incidental nonexistent command names); no file/source or delivery written. Follow-on freeze script absent exit2. Replaced with explicit stdlib cache script and checked each exit before dependent freeze. FREEZE_PREPARATION_FAILURE2 retained. No readiness/commit inferred.'}]
ledger["pending"] = ["one integrated final twofences+controls independent review", "Root atomic integration Store4+Native7c preserving current Clock context", "Root meaningful actual3 + affected old QUERY tests under proper leases; then required gates/acceptance", "PROTECT_FILL checkpoint/fullhook and UNKNOWN reconciliation outside slice remain held"]
ledger["runtime"] = "UNRUN-PENDING-LINUX"
ledger_path.write_text(json.dumps(ledger, indent=2) + "\n", encoding="utf-8")
artifacts = ["E2_PRIMITIVE_GUARD_PROOF_R2.json", "R1_RETIRED.json", "E2_STATIC12.json", "E2_STATIC2.json", "E2_SOURCE_PROOF_R2.json", "E2_STORE4_R2.patch", "E2_STATIC16.json", "E2_TEST_STATIC7.json", "E2_MYPY6_RESULT.json", "E2_MYPY6_START.json", "E2_MYPY6_LIVE_CONTEXT_AFTER.json", "SOURCE_ACTION_LEDGER_WIP.json", "MODEL_SQL_PREPARATION_REFUSED.json"]
manifest = {
    "format": "root.r6-e2-store4-delivery.v1", "owner": "/root/recovery_source", "root_claim": ledger["root_claim"],
    "status": "SOURCE_STATIC_DELIVERY_BATCH_REVIEW_PENDING_ALL_RUNTIME_UNRUN", "delivery": str(delivery), "pins": pins,
    "physical_originals": {name: proof["files"][name]["before"] for name in own},
    "accepted_inputs": actual_inputs,
    "artifacts": {name: sha((e / name).read_bytes()) for name in artifacts},
    "paired_native": {"path": str(native), "sha256": sha(native.read_bytes()), "separate_owner": "/root/maintenance_recovery", "freeze": "f687d19d4e22fec72f19d8c5955654a200ba48e1b3eb4bc46eb270c062479022"},
    "current_context_files": len(context), "current_context_equal_before_after": True,
    "literal_selectors": proof["literal_selectors"], "mode_ids": ["commit", "body_rollback", "budget_cut"],
    "review_debt": "Final three fence deltas + actual dedicated controls pending ONE integrated final review; unchanged prior source review reused.",
    "actual_integration_impacts": ["query_lifecycle post_commit old before+1 outbox assumption must count actualQ+completion rows", "receiver_reads old pending==debts expectation must reflect genuine E2 completion; Root owns existing test leases"],
    "acceptance_debt": proof["honest_debt"], "physical_changes": False, "runtime": "UNRUN_PENDING_LINUX",
}
(e / "E2_SOURCE_FREEZE_R2.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"freeze": sha((e / "E2_SOURCE_FREEZE_R2.json").read_bytes()), "delivery": str(delivery), "pins": pins, "patch": manifest["artifacts"]["E2_STORE4_R2.patch"]}))
