"""Final source/test-review receipt; frozen delivery/static evidence stay unchanged."""
from pathlib import Path
import hashlib
import json

e = Path(__file__).parent
f = e.parent
sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
freeze = e / "SOURCE_FREEZE.json"
assert sha(freeze) == "444ebd04e8502f4dfec63bf8739a5b29e4aafb33fc3931186a180073711d3ef1"
manifest = json.loads(freeze.read_text(encoding="utf-8"))
review = f / "independent-store4-review-v1/existing-tests-accounting-review-v1/INDEPENDENT_REVIEW.json"
assert sha(review) == "02a909a47e43fc0fd90a6aca331f9580865e105d4171602af934052f7101b28c"
for name, value in manifest["pins"].items():
    assert sha(e / "delivery" / name) == value
for name, value in manifest["artifacts"].items():
    assert sha(e / name) == value
data = {
    "owner": "/root/recovery_source", "Root_claim": manifest["Root_claim"],
    "status": "IR03_IR04_SOURCE_TEST_REVIEW_CLOSED2_OPEN0; PAIRED7_SOURCE_REVIEW_CLOSED_RUNTIME_PHASE_ACCEPTANCE_OPEN",
    "freeze": {"path": str(freeze), "sha256": sha(freeze)},
    "review": {"path": str(review), "sha256": sha(review)},
    "pins": manifest["pins"], "originals": manifest["originals"],
    "patch": {"path": str(e / "EXISTING_TESTS_ACCOUNTING.patch"), "sha256": sha(e / "EXISTING_TESTS_ACCOUNTING.patch")},
    "inverse": {"path": str(e / "OUTSIDE_FUNCTIONS_INVERSE_PROOF.json"), "sha256": sha(e / "OUTSIDE_FUNCTIONS_INVERSE_PROOF.json")},
    "meaningful_checks": "RuffSTATIC2 PASS2; pairedMYPY1 PASS7 identity/all live2089 same; wholeRAW inverse/outsideAST exact; all27 old assertion predicates except3explicit obsolete retained. No product imports or runtime executed.",
    "accounting": "Expected completion publicationIDs from captured original predebt rows + original replayed authentic Q + closed5 supportedkinds + original ownSTEP derive_v2; actual typed payload map compared afterward. Own-Q emptyeffects and ACKED state asserted. Unsupported remaining is original pretuple minus independently expectedIds, HELD UNKNOWN unchanged; financial cut bytes unchanged.",
    "source5_reused": manifest["paired5_unchanged"],
    "prior_source_review": "9dca08ff finalSource3 CLOSED3/0 reused unchanged; no Root/source5/Native edits from this repair.",
    "Root_next": "Integrate exact source4R2+Native7c+these2 old tests atomically; preserve current Clock/other owned work. Validate literal selectors against integrated AST and run new3 modes+these3 affected selectors through original Linux runner when Root's existing mutex/native sequencing permits. Preserve all current actual RED/UNKNOWN receipts; no routine1480 replay.",
    "selectors": manifest["selectors"],
    "physical_changes": False, "Git_operations": False, "runtime": "UNRUN_PENDING_LINUX", "phase5_complete": False,
}
p = e / "FINAL_REVIEW_RECEIPT.json"
p.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"path": str(p), "sha256": sha(p), "status": data["status"]}))
