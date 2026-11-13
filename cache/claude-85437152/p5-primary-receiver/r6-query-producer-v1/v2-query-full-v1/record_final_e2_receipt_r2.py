"""Record final bounded review, preserving immutable source/static deliveries."""
from pathlib import Path
import hashlib
import json

e = Path(__file__).parent
sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
read = lambda path: json.loads(path.read_text(encoding="utf-8"))
freeze = e / "E2_SOURCE_FREEZE_R2.json"
assert sha(freeze) == "90bd24d5a877a5f9ae8ff19d7e8462edc6c72f9157869806283b105ed893c0a6"
m = read(freeze)
review = e / "independent-store4-review-v1/INDEPENDENT_INTEGRATED_REVIEW_FINAL.json"
assert sha(review) == "9dca08ffc46040e84cba6e0b3541ca8cf943723e4a9d04094fe9fc13af97a64f"
for name, value in m["pins"].items():
    assert sha(e / "delivery-e2-r2" / name) == value
for name, value in m["artifacts"].items():
    assert sha(e / name) == value
result = read(e / "E2_MYPY6_RESULT.json")
assert result["exit"] == 0 and result["identity_qualified"]
data = {
    "owner": "/root/recovery_source", "root_claim": m["root_claim"],
    "status": "OWNED_SOURCE_AND_NEW_CONTROL_BATCH_CLOSED3_OPEN0; INTEGRATION_OPEN2_RUNTIME_UNRUN",
    "freeze": {"path": str(freeze), "sha256": sha(freeze)},
    "delivery": str(e / "delivery-e2-r2"), "pins": m["pins"],
    "review": {"path": str(review), "sha256": sha(review)},
    "patch": {"path": str(e / "E2_STORE4_R2.patch"), "sha256": sha(e / "E2_STORE4_R2.patch")},
    "proof": {"path": str(e / "E2_SOURCE_PROOF_R2.json"), "sha256": sha(e / "E2_SOURCE_PROOF_R2.json")},
    "role_shapes": {"path": str(e / "E2_ROLE_SHAPES_R2.json"), "sha256": sha(e / "E2_ROLE_SHAPES_R2.json")},
    "paired_native": m["paired_native"],
    "meaningful_checks": {
        "Ruff": "Store STATIC16 +newtest STATIC7 PASS; unchanged RiskSTATIC12/ServiceSTATIC2 exact pins reused; NativeSTATIC2 counterpart reused",
        "Mypy": {"path": str(e / "E2_MYPY6_RESULT.json"), "sha256": sha(e / "E2_MYPY6_RESULT.json"), "exit": 0, "targets": 5, "identity_qualified": True, "all2089_current_context_inputs_equal": True},
        "AST_bytes": "48 original Risk definitions rawtext+AST exact; old Paper methods except Consume exact; whole defining publisher projection245c exact including strict T0/F0/budgets/markers/physical accounting; every patch inverse byte exact; literal3 selectors/param names parsed without imports",
        "disassembly": "Actual13 checker/reader/nested Code objects zero LOAD_GLOBAL/LOAD_NAME; repeated genexprs retained; proof39bdccd0",
        "runtime": "UNRUN_PENDING_LINUX; no pytest/product imports/native/PG/Docker/SSH from author/reviewer",
    },
    "closed_source_findings": [
        "Retained original Work.check Code/scope/kind before issue/validate Work operation lookup; authentic late shadow donor0/restoration controls",
        "operands_current full function metadata included in immutable surfaces before invocation; same-object Code donor refusal/restoration",
        "All four runtime len calls plus tuple type check use original closed length_of/tuple_of before any Source primitive-census dispatch; actual active-Q truthful-len donor0/restoration",
    ],
    "open_integration_only": [
        {"id": "IR03", "selector": "tests/unit/service/test_native_paper_query_lifecycle.py::test_genuine_query_failure_uses_actual_rollback_or_committed_receipt[post_commit]", "cause": "Old outbox before+1 assumes Q-only; actual new FULL emits Q+completion rows", "preserve": "same first exception; actual COMMITTED/RECEIPT; no order/fill changes; count exact real Q and independently verified completion rows, never synthetic receipts"},
        {"id": "IR04", "selector": "tests/unit/service/test_native_paper_receiver_reads.py::test_genuine_receiver_query_uses_one_active_read_and_original_writer_budget", "cause": "Old pending==debts and terminal.remaining==debts do not account for actual eligible E2 completed rows", "preserve": "exact genuine completed-row accounting and post-query pending; unsupported debt retained; HELD working UNKNOWN; original one loan/read/Writer budget/Saved/Q13/boot/retirement oracles"},
    ],
    "next_Root": [
        "Claim/reconcile exact two affected existing-test oracles under Root leases; no author edits to those files.",
        "Apply Store4 patch plus exact Native7c counterpart atomically against paper245c/Risk91b/Service7c6 originals; preserve current Clock/source and primarytest changes; verify expected current PR head/source bytes.",
        "Run only actual newly authored3 modes + affected changed old QUERY nodes through authoritative Linux runner, preserving current RED receipts. AST selectors checked; no old1480 routine replay.",
        "Keep PROTECT_FILL checkpoint/full hook unavailable and UNKNOWN reconciliation held; then required broader gates/review/verified merge/release for actual phase acceptance remain Root owned.",
    ],
    "literal_new_test": m["literal_selectors"][0], "modes": m["mode_ids"],
    "historical": "R1 retired before acceptance; source and every artifact preserved exact under retired-e2-r1-evidence. Preparation/static/type failures remain evidence; no fall-through qualified source or commit.",
    "physical_changes": False, "Git_operations": False, "phase5_complete": False,
}
p = e / "E2_DELIVERY_REVIEW_RECEIPT_R2.json"
p.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"path": str(p), "sha256": sha(p), "status": data["status"]}))
