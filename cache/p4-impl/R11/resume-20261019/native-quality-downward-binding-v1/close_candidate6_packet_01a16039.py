"""Freeze cache-only static preparation; retain all failed epochs without credit transfer."""

import hashlib
import json
import shutil
from pathlib import Path

here = Path(__file__).resolve().parent
repo = here.parents[4]
sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
grant = json.loads((here / "root-cache-scope.json").read_bytes())
source = here / "candidate6"
pins = {p: sha(source / p) for p in grant["paths6"]}
final = json.loads((here / "statics/run0003/receipt.json").read_bytes())
assert final["source6_pins"] == pins and final["exit"] == 0
assert [v["exit"] for v in final["proof"]["tools"]] == [0, 0, 0]
assert final["proof"]["original_HYG_scope_findings"] == []
assert final["functional_tests_executed"] == final["proof"]["functional_tests_executed"] == 0
assert final["proof"]["product_runtime_imports"] is False
for epoch in (1, 2, 3):
    run = here / "statics" / f"run{epoch:04}"
    receipt = json.loads((run / "receipt.json").read_bytes())
    assert sha(run / "stdout.txt") == receipt["stdout_sha256"]
    assert sha(run / "stderr.txt") == receipt["stderr_sha256"]
    assert receipt["assembly_after_exact"] is True
    for path, digest in receipt["assembly_pins"].items():
        assert sha(run / "assembly" / path) == digest
    assert receipt["proof"]["functional_tests_executed"] == 0
for relative, digest in grant["preimage_pins"].items():
    assert sha(here / "preimages" / relative) == digest
    assert sha(repo / relative) == digest

snapshot = here / "frozen-source6"
assert not snapshot.exists()
for path in pins:
    destination = snapshot / path
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source / path, destination)
    assert sha(destination) == pins[path]

evidence = []
for path in sorted(here.rglob("*")):
    if not path.is_file():
        continue
    relative = path.relative_to(here)
    if "assembly" in relative.parts or "__pycache__" in relative.parts:
        continue
    if relative.name.startswith(("candidate6-static-preparation-packet", "candidate6-evidence-pins")):
        continue
    # Independent peers may write concurrently; their own reports remain separate.
    if "peer" in relative.name or relative.name.startswith("completed-"):
        continue
    evidence.append({"path": relative.as_posix(), "sha256": sha(path), "bytes": path.stat().st_size})
manifest = here / "candidate6-evidence-pins-01a16039.json"
assert not manifest.exists()
manifest.write_bytes((json.dumps(evidence, indent=2) + "\n").encode("utf-8"))
packet = {
    "status": "CACHE_SOURCE6_STATIC_PREPARATION_CLOSED_NOT_ACTUAL_OR_RUNTIME_ACCEPTANCE",
    "grant_sha256": sha(here / "root-cache-scope.json"),
    "paths6_pins": pins,
    "preimage5_pins": grant["preimage_pins"],
    "actual_selected_preimages_still_exact_at_closure": True,
    "frozen_source6_snapshot": "frozen-source6",
    "evidence_manifest": {"path": manifest.name, "sha256": sha(manifest), "entries": len(evidence)},
    "source_proofs": {
        "root_source5_original_epoch": {"path": "candidate5-root-source-review.json", "sha256": sha(here / "candidate5-root-source-review.json")},
        "final_inverse_AST": {"path": "proof-epoch0003/candidate6-inverse-ast-proof-01a16039.json", "sha256": sha(here / "proof-epoch0003/candidate6-inverse-ast-proof-01a16039.json")},
        "publisher_typing_only_epoch": {"path": "publisher-typing-epoch-inverse-01a16039.json", "sha256": sha(here / "publisher-typing-epoch-inverse-01a16039.json")},
        "old_functions_exact_outside_declared_wiring_and_11_docs": 224,
        "old_SourceOperations_store_CAS_root_fields_and_lease_alias_exact": True,
        "old_cleanup_all_assertions_and_decorators_retained": True,
        "NEW85f_all_assertions_retained_plus_badkind_and_descriptor_controls": True
    },
    "statics": {
        "receipt": "statics/run0003/receipt.json", "sha256": sha(here / "statics/run0003/receipt.json"),
        "tools": ["Ruff check6 PASS", "Ruff format6 PASS", "strict mypy6 PASS"],
        "original_HYG_scope_findings": [], "new_waivers_or_grants": [],
        "python": final["proof"]["python"], "machine": final["proof"]["machine"],
        "uid": final["proof"]["uid"], "HOME": final["proof"]["HOME"],
        "network": "none", "image": final["image"], "seconds": final["seconds"],
        "original_conftest": "not executed; scanner PROJECT_ROOT metadata only",
        "functional_tests_or_collection_executed": 0, "product_runtime_imports": False
    },
    "preserved_history": [
        "NEWtest85f reviewed original -> 2910 adds initial bad kind and two descriptor cases; no old assertions removed.",
        "statics/run0001 RED: Ruff/format PASS, strict three errors (publisher Any-return, two test private reexports); HYG/scope empty.",
        "typing-epoch0002-before retains publisherdcb7 and NEW2910; typing alias/vars reader changes only.",
        "statics/run0002 RED: strict/format PASS; Ruff TC003 for test-only Callable import. HYG/scope empty.",
        "typing-epoch0003-before retains NEW6431 and original proof script; Callable moved under TYPE_CHECKING only.",
        "statics/run0003 GREEN applies only finalc71/d242 and other four exact files; no runtime claim inherited."
    ],
    "new_test_static_forecast_only": {"families": 8, "cases": 16, "collected_or_executed": 0},
    "next_root_owned_verification": "After independent source/static review and published actual6 claim/adoption, root chooses one actual focused native old module + NEW module + architecture/import/HYG then combined whole. No duplicate cache functional run authorized.",
    "limits": [
        "Closed metadata tuple anchors original class/functions; install first before source callbacks; reads outside publication CAS.",
        "No source world/readiness authority from metadata; no arbitrary Python private closure/global isolation claim.",
        "Initial held native predicate/store CAS and original three controller/root anchors remain unchanged.",
        "Held discard action remains off-lock; original winner/history/assertions preserved by fixture-only injection change.",
        "No actual source/docs/HF/SAME2/memory/git/sync/router/account/model/network changes by this cache preparation."
    ]
}
target = here / "candidate6-static-preparation-packet-01a16039.json"
assert not target.exists()
target.write_bytes((json.dumps(packet, indent=2) + "\n").encode("utf-8"))
print(json.dumps({"packet": str(target), "sha256": sha(target), "evidence_entries": len(evidence),
                  "evidence_sha256": sha(manifest), "static_receipt_sha256": sha(here / "statics/run0003/receipt.json"),
                  "source6_pins": pins, "functional_runs": 0}, sort_keys=True))
