"""Prepare next immutable cache receipt; retained R1 script stays byte exact."""
from pathlib import Path
import json

e = Path(__file__).parent
s = (e / "freeze_e2_delivery.py").read_text(encoding="utf-8")
for a, b in (
    ("E2_MYPY5", "E2_MYPY6"), ("E2_STATIC15", "E2_STATIC16"),
    ("E2_TEST_STATIC6", "E2_TEST_STATIC7"),
    ("E2_SOURCE_PROOF.json", "E2_SOURCE_PROOF_R2.json"),
    ("E2_STORE4.patch", "E2_STORE4_R2.patch"),
    ("delivery-e2-r1", "delivery-e2-r2"),
    ("E2_SOURCE_FREEZE_R1", "E2_SOURCE_FREEZE_R2"),
    ("SOURCE_ACTION_LEDGER_WIP_BEFORE_DELIVERY", "SOURCE_ACTION_LEDGER_R1"),
):
    s = s.replace(a, b)
a = s.index('ledger["steps"] += [')
b = s.index('ledger["pending"]', a)
steps = [
    {"action": "final compiled guard audit R1 retained", "result": "R1/source review pending not accepted. Four len loads including nested genexpr plus tuple type alias before original census. R1_RETIRED and retired-e2-r1-evidence preserve every R1 manifest artifact exact; no whole batch replay."},
    {"action": "closed primitive delta R2", "result": "Original length_of=len retained; all guard lengths and tuple kind closed. Actual active pending-Q checker+reader truthful-len donor0 and healthy SourceDATA restoration. STATIC16/TEST7PASS; paired Mypy6PASS5 identity and full livecontext2089 unchanged."},
    {"action": "compiled R2 primitive proof", "result": "E2_PRIMITIVE_GUARD_PROOF_R2 lists13 actual Code objects incl repeated genexprs by qualname+line, zero LOAD_GLOBAL/NAME. No runtime probe."},
    {"action": "freeze helper preparation failure2", "result": "PowerShell quoting rejected a Python -c helper generation (SyntaxError; incidental nonexistent command names); no file/source or delivery written. Follow-on freeze script absent exit2. Replaced with explicit stdlib cache script and checked each exit before dependent freeze. FREEZE_PREPARATION_FAILURE2 retained. No readiness/commit inferred."},
]
s = s[:a] + 'ledger["steps"] += ' + repr(steps) + "\n" + s[b:]
s = s.replace("artifacts = [", 'artifacts = ["E2_PRIMITIVE_GUARD_PROOF_R2.json", "R1_RETIRED.json", "E2_STATIC12.json", "E2_STATIC2.json", ')
s = s.replace("Final two fence delta + actual dedicated controls", "Final three fence deltas + actual dedicated controls")
(e / "freeze_e2_delivery_r2.py").write_text(s, encoding="utf-8")
(e / "FREEZE_PREPARATION_FAILURE2.json").write_text(json.dumps({
    "stage": "R2 helper generation BEFORE any delivery/ledger source write",
    "generation_exit": 1, "follow_on_absent_script_exit": 2,
    "cause": "PowerShell quoting of multiline Python -c text; Python SyntaxError, no helper generated. Not a product/source fault.",
    "correction": "Exact stdlib cache helper script, checked subprocess exits; no shell-built multiline Python.",
    "physical_changes": False, "runtime": "UNRUN_PENDING_LINUX",
}, indent=2) + "\n", encoding="utf-8")
