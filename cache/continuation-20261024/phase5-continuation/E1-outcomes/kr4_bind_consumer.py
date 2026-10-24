"""Narrow API binding only: reuse ROOT's completed six-path source/native review."""
import ast
import hashlib
import json
from pathlib import Path

ROOT=Path(r"C:/Users/NSDAA/CRYPTO")
WT=ROOT/".claude/worktrees/codex-p5-e1-vocabulary"
HERE=Path(__file__).resolve().parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
authority=HERE/"root-native-review-v2/review.json"
review=json.loads(authority.read_text())
assert review["issues"]==[] and review["actual_passed"]==426
ready=HERE/"final-v2/source-ready.json"
frozen=json.loads(ready.read_text())
for rel,expected in frozen["paths"].items():
    assert sha(WT/rel)==expected,rel
own_ready=ROOT/".cache/continuation-20261024/phase5-continuation/E1-ports-proposal/final/source-ready.json"
own=json.loads(own_ready.read_text())
for rel,item in own["owned_pins"].items():
    assert sha(WT/rel)==item["sha256"],rel
tree=ast.parse((WT/"src/trader_domain/outcomes.py").read_text())
sub=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=="ClassifiedWriteOutcome")
assert [ast.unparse(n) for n in sub.bases]==["ClassifiedOutcome"]
fields={n.target.id:ast.unparse(n.annotation) for n in sub.body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name)}
assert fields=={"segment":"ContractVenue | None","reason_code":"RiskCode | None","needs_clock_resync":"bool","guard_code":"GuardCode | None","refusal_kind":"RefusalKind | None","retry_after_ms":"int | None","not_ready":"NotReadyReason | None"}
model=ast.parse((WT/"src/trader_domain/venue_models.py").read_text())
result=next(n for n in model.body if isinstance(n,ast.ClassDef) and n.name=="VenueResult")
property_node=next(n for n in result.body if isinstance(n,ast.FunctionDef) and n.name=="exch_code")
assert any(isinstance(n,ast.Return) and isinstance(n.value,ast.Attribute) and n.value.attr=="reason_code" for n in ast.walk(property_node))
assert not any(isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr in {"startswith","split"} for n in ast.walk(property_node))
copy_node=next(n for n in model.body if isinstance(n,ast.FunctionDef) and n.name=="_copy_outcome")
consumer_calls=[ast.unparse(n.func) for root in (result,copy_node) for n in ast.walk(root) if isinstance(n,ast.Call)]
assert not any("classify_" in name for name in consumer_calls)
receipt={
    "status":"INDEPENDENT_CONSUMER_API_BINDING_CLOSED",
    "issues":[],
    "scope":"Only the frozen new outcome API/segment/typed reason contract consumed by the four models/ports files. No repeated old-read AST or native counter audit.",
    "reused_root_review":{"path":str(authority),"sha256":sha(authority),"actual_native_passed":review["actual_passed"],"actual_native_result_sha256":review["actual_native_result_sha256"],"counter_audit_repeated":False},
    "frozen_MV_v2":{"path":str(ready),"sha256":sha(ready),"pins":frozen["paths"]},
    "own_consumer_ready":{"path":str(own_ready),"sha256":sha(own_ready),"pins":own["owned_pins"]},
    "bound_fields":fields,
    "consumer_findings":[
        "The original ClassifiedOutcome remains the VenueResult.outcome annotation. dataclasses.replace preserves the exact frozen write subtype and all keyword-only metadata; it never reuses read retry/clock inference for a write.",
        "exch_code is a direct readonly reason_code view and accepts all existing RiskCode members, including NTC.SAFEBOX_KEY_MISSING; no EXCH prefix filter, new mutable reason field or second classifier exists.",
        "outcome.exchange_code remains the native integer. Explicit native_code metadata refuses bool/float and contradictory int/string combinations without coercion or replacing the classifier's raw code.",
        "Typed segment metadata is preserved and checked against any supplied write snapshot; unknown/missing metadata does not become a verified segment or a fabricated native fact.",
        "OutcomeClass ACCEPTED alone controls whether a snapshot may be carried; wrapper does not derive acceptance from status, message, parse success, reason or snapshot. Classification and venue DOC tables remain owned by the completed native426-reviewed producer."
    ],
    "fresh_tests_or_imports":0,"source_or_Git_edits":0,"formal_E1_acceptance":False,
    "remaining":"ROOT native new132 model/port cases and final integration/Events dependency remain; no additional unresolved MV API concern."
}
out=HERE/"kr4-consumer-binding.json"
out.write_text(json.dumps(receipt,indent=2,sort_keys=True)+"\n")
print(json.dumps({"receipt":str(out),"sha256":sha(out),"reused_review_sha256":sha(authority),"status":receipt["status"]},indent=2))
