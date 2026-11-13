"""Freeze exact claimed fixture candidate and static evidence; no runtime/Git."""
from pathlib import Path
import hashlib
import json

e = Path(__file__).parent
w = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_716d3a0b-6d1-1")
sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
read = lambda path: json.loads(path.read_text(encoding="utf-8"))
assert sha(e / "ROOT_CLAIM.json") == "3502e2e6b4ac3cd26f1cea6db07a7478facf93d08f6225ca8b5fb36f2d0db24c"
proof = read(e / "PROOF.json")
typed = read(e / "FRESH_INTAKE_MYPY1_RESULT.json")
assert typed["exit"] == 0 and typed["identity_qualified"] and typed["all_live_context_unchanged"]
assert all(row["exit"] == 0 for row in read(e / "STATIC1.json"))
name = proof["logical"]
assert sha(e / "candidate" / name) == proof["candidate"] == typed["before"][name]
assert sha(w / name) == proof["original"]
context = read(e / "FRESH_INTAKE_MYPY1_START.json")["context_before"]
assert all(sha(w/path) == value for path,value in context.items())
target = e / "delivery" / name
assert not target.exists()
target.parent.mkdir(parents=True, exist_ok=True)
target.write_bytes((e / "candidate" / name).read_bytes())
artifacts = ["ROOT_CLAIM.json", "AUTHOR_CLAIM.json", "MATCHED_ACTUAL_CAUSE.json", "PROOF.json", "FRESH_FIXTURE.patch", "STATIC1.json", "FRESH_INTAKE_MYPY1_RESULT.json", "FRESH_INTAKE_MYPY1_START.json"]
data = {
    "owner": "/root/recovery_source", "Root_claim": "W0d6615/main4564",
    "status": "EXACT_ONE_FUNCTION_FRESH_FIXTURE_STATIC_FROZEN_RUNTIME_UNRUN",
    "logical": name, "only_function": proof["only_function"],
    "original": proof["original"], "candidate": sha(target), "delivery": str(target),
    "artifacts": {name: sha(e/name) for name in artifacts},
    "checks": "Ruff/format STATIC1 PASS1; Mypy actualPASS2 candidate+existing227e observer/helper, sourceidentity+all2090 currentphysicalcontext unchanged; wholeRAW/outsideAST exact; ENTIRE original c4e function AST restored by removing ONLY new prep statements.",
    "preserved": "Originalfirst3statements/soledeadline sample occur before all imports/refresh/checks. Original diagnosticobserver/callargs/asserts/approval.verify/settingcompletion/return unchanged. No new clock/age/horizon/deadline/budget/grant/product API.",
    "fresh_producer": "Exact existing227e authentic samecollector/readshub/plansSource/controller + actualnewMARK + original NativePaperFunding.refresh; original3s capture+validate; peers restored/drained/stable; noWorks. No copied/synthetic input or new observation under existing Work.",
    "financial": "NoWork before/after; actualsameWriter transaction inactive before/after in original owner callback; existing physical audit/outbox/order/fill census equal; actual Root financialhead/books/receipts/contexts/records equal, only clock/market metadata may advance before selectedWork.",
    "actual_cause": "ONE measured PaperFundingUnavailableError_forecast530 with event4.203s/receipt4.038s >unchanged3s, other11true, originalobserverclean+retired. No credit other5unrerun or E2latencycause; E2body not yet reached.",
    "Root_next": "Integrate exactonefile; RootONE literal commit case first through existing wrapper; reuse already actualClocktripwirePASS1. Preserve any new actualage/timingfailure and delta; no auto-resample/waiver. Remaining changed/failed scopes only after actualresult.",
    "literal_selector": "tests/unit/store/test_paper_primary_effect_completion_v2_full.py::test_actual_query_v2_same_full_visibility_rollback_and_retirement[commit]",
    "runtime": "UNRUN_PENDING_LINUX", "phase_acceptance": "OPEN", "physical_changes": False, "Git_operations": False,
}
p = e / "SOURCE_FREEZE.json"
p.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"freeze": sha(p), "candidate": sha(target), "proof": sha(e / "PROOF.json"), "cause": sha(e / "MATCHED_ACTUAL_CAUSE.json"), "patch": sha(e / "FRESH_FIXTURE.patch"), "mypy": sha(e / "FRESH_INTAKE_MYPY1_RESULT.json")}))
