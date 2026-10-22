"""Pin the exact namespace-only source closure and its sole focused runtime epoch."""

from pathlib import Path
import hashlib
import json

here = Path(__file__).resolve().parent
repo = here.parents[3]
def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def read(path):
    return json.loads(path.read_bytes())

assert not (here / "packet.json").exists()
pins = read(here / "pins.json")
assert len(pins) == 33
for relative, expected in pins.items():
    assert digest(here / "source" / relative) == expected
proof = read(here / "namespace-proof.json")
assert proof["source33_pins"] == pins and proof["base29_raw_exact"]
assert len(proof["new4"]) == 4 and not proof["foreign_project_edges"]
assert len(proof["production_graph"]) == 16
origins = read(here / "origins.json")
for relative, entry in origins["base29"].items():
    assert digest(here / "source" / relative) == entry["sha256"] == digest(repo / entry["path"])
statics = read(here / "runs/run0001/receipt.json")
runtime = read(here / "runs/run0002/receipt.json")
for receipt in (statics, runtime):
    assert receipt["exit"] == 0
    assert receipt["source_before"] == pins == receipt["source_after"]
    folder = here / ("runs/run0001" if receipt is statics else "runs/run0002")
    for stream in ("stdout", "stderr"):
        assert digest(folder / (receipt["label"] + "." + stream + ".txt")) == receipt[stream + "_sha256"]
assert len(statics["proof"]["tools"]) == 3
assert all(tool["exit"] == 0 for tool in statics["proof"]["tools"])
assert statics["proof"]["architecture_findings"] == []
assert runtime["production_import_proof"] is not None
actual = runtime["proof"]
assert (actual["cases"], actual["failures"], actual["errors"], actual["skips"]) == (33, 0, 0, 0)
assert actual["deselected"] == []
selected = read(here / "selected-node-families.json")
assert len(selected) == 12 and actual["selected_families"] == selected
family_counts = {}
for node in actual["collected"]:
    family = node.split("::", 1)[1].split("[", 1)[0]
    family_counts[family] = family_counts.get(family, 0) + 1
assert len(family_counts) == 12 and sum(family_counts.values()) == 33
assert sum(v for k, v in family_counts.items() if k in {n.split("::", 1)[1] for n in selected[:4]}) == 17
assert sum(v for k, v in family_counts.items() if k in {n.split("::", 1)[1] for n in selected[4:]}) == 16
peer = here / "namespace-source-independent-peer-r11-v1.json"
assert digest(peer) == "a5efb00d10780d60e81f9e2fe860e64bca41a916a4e7f7a99899aeef4b00c0f0"
external_paths = [
    ".cache/brain-design/quality-uplift-20261022/canonical-grounding-context-root-cache-scope.json",
    ".cache/brain-design/quality-uplift-20261022/canonical-grounding-context-placement-independent-review-linux-01a16039.json",
    ".cache/brain-design/quality-uplift-20261022/precall-canonical-placement-independent-review-r11-v1.json",
    ".cache/brain-design/quality-uplift-20261022/precall-canonical-placement-review-correction-r11-v1.json",
    ".cache/brain-design/quality-uplift-20261022/precall-grounded-context-v1/root-review-01a16039.json",
    ".cache/brain-design/quality-uplift-20261022/precall-grounded-context-v1/packet.json",
    ".cache/ai-tools/provider-subscription-audit-20261021/grounded-transport-v1/root-review-01a16039.json",
    ".cache/ai-tools/provider-subscription-audit-20261021/grounded-transport-v1/packet.json",
    ".cache/ai-tools/provider-subscription-audit-20261021/provider-dispatch-v2/root-review-01a16039.json",
]
external_paths += [entry["origin"] for entry in origins["new4"]]
external_paths += [origins["base29"]["src/trader_harness/providers/dispatch.py"]["path"]]
external = {p: digest(repo / p) for p in dict.fromkeys(external_paths)}
evidence = {p.relative_to(here).as_posix(): digest(p) for p in sorted(here.rglob("*"))
            if p.is_file() and p.name != "packet.json" and "__pycache__" not in p.parts}
packet = {
    "status": "CACHE_ONLY_CANONICAL_NAMESPACE_NEW4_33_FOCUSED_X64_B_GREEN_PENDING_ROOT_REVIEW",
    "grant_sha256": external[external_paths[0]],
    "exact_new4": {row["path"]: pins[row["path"]] for row in origins["new4"]},
    "source33_pins": pins,
    "base29_raw_exact": origins["base29"],
    "whole_AST_proof": {"path": "namespace-proof.json", "sha256": digest(here / "namespace-proof.json"),
        "grounding_raw_exact": True, "other3_reverse_import_edges_and_nonimport_AST_exact": True,
        "test_functions": 46, "assertions": 146,
        "allowed_import_sort_and_whitespace_evidence": "history/import-format-operation/receipt.json"},
    "production_dependency_graph": {"modules": 16, "foreign_project_edges": [],
        "old_harness_context_grounding_absent": True,
        "dispatch": "raw-exact test fixture only; no canonical production dependency"},
    "statics": {"path": "runs/run0001/receipt.json", "sha256": digest(here / "runs/run0001/receipt.json"),
        "Ruff_check": 0, "Ruff_format_check": 0, "strict_mypy4": 0,
        "original_HYG_scope_findings": [], "grants_exemptions": [],
        "scanner_metadata_projection": "Original seven pinned architecture helper files; only tests.conftest PROJECT_ROOT projected to private fixture root, no actual conftest/fixtures executed."},
    "runtime": {"path": "runs/run0002/receipt.json", "sha256": digest(here / "runs/run0002/receipt.json"),
        "image": runtime["image"], "platform": "linux/amd64", "leg": "B", "python": "3.14.8",
        "uid": 1000, "HOME": "/home/tester", "network": "none", "root_project_mount": False,
        "account_mounts": False, "source_readonly_privatecopy": True,
        "fresh_production_import_before_test_fixtures": runtime["production_import_proof"],
        "selected_families": 12, "actual_cases": 33, "grounding": 17, "context": 16,
        "failures": 0, "errors": 0, "skips": 0, "deselected": 0,
        "selection": "Explicit node-family IDs with all existing parameter cases; collection33, not full138 followed by105 deselections.",
        "family_case_counts": family_counts, "collected_ids": actual["collected"],
        "no_A_ARM_full138_old87_or_foundation_rerun": True},
    "early_source_peer": {"path": peer.name, "sha256": digest(peer),
        "scope": "source/namespace/base/graph only; not donation of runtime review"},
    "history": {"initial_namespace_draft": "history/namespace-draft-source4",
        "import_sort_format_only": "history/import-format-operation",
        "source_or_test_behavior_repair": False, "functional_runtime_failure": False,
        "no_source_mutants_required_by_namespace_only_grant": True,
        "prior_75_63_runtime": "Preserved historical accepted source namespaces; no canonical138 runtime claim or mutant evidence transfer."},
    "limits": [
        "Exactly NEW4 source/tests plus raw-exact base29; no fifth product API, compatibility shim or actual adoption.",
        "No actual B6/B7/B8 assembly/callsite/socket/runner/journal/PackBuilder/prompt/clock/account/model action.",
        "No READY/STRONG/currentness/native source/time/CLI qualification/risk/ENTRY/economic authority.",
        "Existing internal parser repair messages are not public secret-free logs. Private Python owner slots remain conventions, not arbitrary introspection isolation or erasure.",
        "Root owns current actual freeze/HANDOFF/SAME2/git/sync/router and later claim/gates; none were changed or frozen as packet inputs here."
    ],
    "external_pins": external, "evidence_pins": evidence,
    "raw_hash_semantics": "Actual raw subprocess bytes saved with write_bytes; JSON UTF-8 read/write explicit."
}
raw = (json.dumps(packet, indent=2) + "\n").encode("utf-8")
(here / "packet.json").write_bytes(raw)
print(json.dumps({"packet": str(here / "packet.json"), "sha256": hashlib.sha256(raw).hexdigest(),
                  "evidence_pins": len(evidence), "external_pins": len(external),
                  "source33": len(pins), "actual_focused_cases": 33}, sort_keys=True))
