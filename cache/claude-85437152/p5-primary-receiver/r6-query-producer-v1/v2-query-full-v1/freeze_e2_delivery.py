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
typed = read(e / "E2_MYPY5_RESULT.json")
assert typed["exit"] == 0 and typed["identity_qualified"]
assert read(e / "E2_MYPY5_LIVE_CONTEXT_AFTER.json")["same_all_inputs"]
for label in ("E2_STATIC15", "E2_TEST_STATIC6"):
    assert all(row["exit"] == 0 for row in read(e / (label + ".json")))
proof = read(e / "E2_SOURCE_PROOF.json")
own = list(proof["files"])
pins = {name: sha((e / "candidate" / name).read_bytes()) for name in own}
assert all(value == typed["before"][name] == proof["files"][name]["after"] for name, value in pins.items())
native = e / "native-catalog-counterpart-v1/candidate_native_paper.py"
assert sha(native.read_bytes()) == typed["before"]["src/trader/risk/native_paper.py"] == "7c375bf3e71f9e284ad1956f929ee20c748d299031a25ea65ee800ac0503d1ed"
delivery = e / "delivery-e2-r1"
assert not delivery.exists()
for name in own:
    path = delivery / name
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = (e / "candidate" / name).read_bytes()
    path.write_bytes(raw)
    assert sha(path.read_bytes()) == pins[name]
context = read(e / "E2_MYPY5_START.json")["original_context"]
assert all(sha((w / name).read_bytes()) == value for name, value in context.items())

ledger_path = e / "SOURCE_ACTION_LEDGER_WIP.json"
old_ledger = ledger_path.read_bytes()
(e / "SOURCE_ACTION_LEDGER_WIP_BEFORE_DELIVERY.json").write_bytes(old_ledger)
ledger = json.loads(old_ledger)
ledger["historical_initial_status"] = ledger["status"]
ledger["status"] = "CACHE_DELIVERY_SOURCE_REVIEW_PENDING_RUNTIME_UNRUN"
ledger["candidate_pins"] = pins
ledger["steps"] += [
    {"action": "preserve E2 WIP during actual65e MODEL/architecture RED", "result": "Root model1 expectation-only fix PASS1; type-only cycle paper245c integrated. All prior WIP retained; resumed exact245c via RESUME_245C.json. No replay of1480 GREEN."},
    {"action": "implement actual same-FULL source/capture/oneuse loan/SQL append/replay", "result": "New closed4 roles completed before Native declaration; original Work/Writer/currentSource/Q13/Saved/machine/actualQ/audit joins; zero prospective Q ids or caller-frame authority. Source math/receipts/markers/T0F0 projected exact245c."},
    {"action": "preserve preparation failures", "result": "apply_patch duplicate-path rejection and guessed-anchor assertions caused no writes. STATIC1-10 failed finite statement/complexity/style; raw snapshots available STATIC4 onward (not claimed for1-3). Style helper assertion+STATIC5 capture retained; moved PLW directive fixed. No readiness/commit after failures."},
    {"action": "E2_MYPY1", "result": "RED14 identity, original AuditHead.payload misuse/typing corrected; RAW logs retained. E2_MYPY2 PASS4 identity, original context2089."},
    {"action": "new actual SQL controls", "result": "Original _genuine_query actualP4/Engine/Source/Receiver, pendingQ excludes public index until replay, S0b pending SQL/rollback, oneuse/copy/foreign/refused old loans, actual budgetcut after first append, exact cause/markers/resources, new actual SQLite Writer cold reopen. Actual startup-grade audit append accounted, no fake sameAuditHead."},
    {"action": "test preparation", "result": "TEST_STATIC1 RED24 style/type-only; corrected and2PASS. E2_MYPY3 RED12 test-only import/narrowing, E2_MYPY4 RED1 indirect test export. Both preserve source4 clean. Defining import fix only; MYPY5 PASS5 identity/full livecontext2089 unchanged. No pytest/import/product execution."},
    {"action": "MODEL SQL draft refused", "result": "MODEL_SQL_PREPARATION_REFUSED.json preserves draft before execution. Original V2 refuses observed allH1; no valid same-publication V1+V2 positive manufactured. Final distinct genuineV2+MODEL V1 lower-reader join rolls back; original wrong-version refusal asserted; genuineV2 duplicate independently causal."},
    {"action": "independent source review Mypy2", "result": "Historical OPEN2 4cdae4bc retained. Retained Work.check before issue/validate member lookup + immutable operands_current function metadata before invocation fixed. STATIC13 RED assembly/complexity failure retained, STATIC14/15 PASS. Same real Work late-shadow donor0/restoration and same-object guard-Code refusal/control added. Final review pending."},
    {"action": "final projection/byteinverse/currentcontext", "result": "E2_SOURCE_PROOF exact every patch inverse byte;48 old Risk definitions rawtext+AST exact; all original Paper methods except Consume AST exact; new publisher projection restores entire original245c AST incl T0/F0/strict budgets/physical accounting. Newtest literal selector+mode param reserved-name check AST-only PASS."},
    {"action": "freeze preparation selector correction", "result": "First freeze exit1 before delivery: wrongly compared accepted R6 design898 to containing JSONdb5. FREEZE_PREPARATION_FAILURE1 retained; exact nested revise6.design_markdown SHA898 and containerdb5 both revalidated. No changed plan/source/acceptance."},
]
ledger["pending"] = ["one integrated final twofences+controls independent review", "Root atomic integration Store4+Native7c preserving current Clock context", "Root meaningful actual3 + affected old QUERY tests under proper leases; then required gates/acceptance", "PROTECT_FILL checkpoint/fullhook and UNKNOWN reconciliation outside slice remain held"]
ledger["runtime"] = "UNRUN-PENDING-LINUX"
ledger_path.write_text(json.dumps(ledger, indent=2) + "\n", encoding="utf-8")
artifacts = ["E2_SOURCE_PROOF.json", "E2_STORE4.patch", "E2_STATIC15.json", "E2_TEST_STATIC6.json", "E2_MYPY5_RESULT.json", "E2_MYPY5_START.json", "E2_MYPY5_LIVE_CONTEXT_AFTER.json", "SOURCE_ACTION_LEDGER_WIP.json", "MODEL_SQL_PREPARATION_REFUSED.json"]
manifest = {
    "format": "root.r6-e2-store4-delivery.v1", "owner": "/root/recovery_source", "root_claim": ledger["root_claim"],
    "status": "SOURCE_STATIC_DELIVERY_BATCH_REVIEW_PENDING_ALL_RUNTIME_UNRUN", "delivery": str(delivery), "pins": pins,
    "physical_originals": {name: proof["files"][name]["before"] for name in own},
    "accepted_inputs": actual_inputs,
    "artifacts": {name: sha((e / name).read_bytes()) for name in artifacts},
    "paired_native": {"path": str(native), "sha256": sha(native.read_bytes()), "separate_owner": "/root/maintenance_recovery", "freeze": "f687d19d4e22fec72f19d8c5955654a200ba48e1b3eb4bc46eb270c062479022"},
    "current_context_files": len(context), "current_context_equal_before_after": True,
    "literal_selectors": proof["literal_selectors"], "mode_ids": ["commit", "body_rollback", "budget_cut"],
    "review_debt": "Final two fence delta + actual dedicated controls pending ONE integrated final review; unchanged prior source review reused.",
    "actual_integration_impacts": ["query_lifecycle post_commit old before+1 outbox assumption must count actualQ+completion rows", "receiver_reads old pending==debts expectation must reflect genuine E2 completion; Root owns existing test leases"],
    "acceptance_debt": proof["honest_debt"], "physical_changes": False, "runtime": "UNRUN_PENDING_LINUX",
}
(e / "E2_SOURCE_FREEZE_R1.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"freeze": sha((e / "E2_SOURCE_FREEZE_R1.json").read_bytes()), "delivery": str(delivery), "pins": pins, "patch": manifest["artifacts"]["E2_STORE4.patch"]}))
