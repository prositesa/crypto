"""Freeze the finite doc-only source/static evidence without executing project code."""

import ast
import copy
import hashlib
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
OLD = HERE.parent
ROOT = next(p for p in HERE.parents if (p / "docs/HANDOFF.md").is_file())
SOURCE = "src/trader_domain/brain_calibration_cohort.py"
TEST = "tests/unit/brain/test_calibration_cohort.py"


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def pin(path: Path) -> dict[str, object]:
    raw = path.read_bytes()
    return {"path": path.relative_to(ROOT).as_posix(), "sha256": sha(raw), "bytes": len(raw)}


def write(name: str, data: object) -> None:
    target = HERE / name
    assert not target.exists(), name
    target.write_bytes((json.dumps(data, indent=2, ensure_ascii=True) + "\n").encode("ascii"))


def without_docs(tree: ast.AST) -> str:
    tree = copy.deepcopy(tree)
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.body and isinstance(node.body[0], ast.Expr):
                value = node.body[0].value
                if isinstance(value, ast.Constant) and isinstance(value.value, str):
                    node.body.pop(0)
    return ast.dump(tree, include_attributes=False)


source_pins = json.loads((HERE / "source-pins.json").read_bytes())
assert len(source_pins) == 29
for relative, digest in source_pins.items():
    assert sha((HERE / "source" / relative).read_bytes()) == digest, relative
original = (OLD / "source" / SOURCE).read_bytes()
candidate = (HERE / "source" / SOURCE).read_bytes()
assert sha(original) == "4b68cf9bbb6e94bb8338ead592ab479d2b474337ce5554a6fd44b10d7e529a1c"
assert sha(candidate) == "69c9237f7f0c6721b86a4ed19845555f4b03e05ee56241c36df3216e6457f399"
assert without_docs(ast.parse(original)) == without_docs(ast.parse(candidate))
assert sha((HERE / "source" / TEST).read_bytes()) == "2d5f3186e9a4356de800424530aa2d911d975d3831d3975da6244cf4f866f177"
assert (OLD / "source" / TEST).read_bytes() == (HERE / "source" / TEST).read_bytes()
base = json.loads((OLD / "base-pins.json").read_bytes())
for relative, digest in base.items():
    assert sha((ROOT / relative).read_bytes()) == digest
    assert sha((OLD / "source" / relative).read_bytes()) == digest
    assert source_pins[relative] == digest
preimages = json.loads((HERE / "preimages-and-closure.json").read_bytes())
for relative, value in preimages["immutable_originals"].items():
    assert pin(OLD / relative) == value
green = json.loads((HERE / "statics-run0002/receipt.json").read_bytes())
assert green["status"] == "CHANGED_SOURCE_STATIC_GREEN"
assert green["source_before"] == green["source_after"] == source_pins
assert [row["label"] for row in green["results"]] == ["ruff-check", "ruff-format-check", "mypy-strict"]
for row in green["results"]:
    assert row["exit"] == 0
    for stream in ("stdout", "stderr"):
        raw = (HERE / "statics-run0002" / (row["label"] + "." + stream + ".txt")).read_bytes()
        assert sha(raw) == row[stream + "_sha256"] and len(raw) == row[stream + "_bytes"]
red = json.loads((HERE / "statics-run0001/receipt.json").read_bytes())
assert red["status"] == "STATIC_RED_PRESERVED_NO_REWRITE"
assert red["source_before"] == red["source_after"] == source_pins
assert red["results"][0]["exit"] == 1
assert "shebang-missing-executable-file" in (HERE / "statics-run0001/ruff-check.stdout.txt").read_text()

old_tree, new_tree = ast.parse(original), ast.parse(candidate)
imports = lambda tree: [ast.dump(n, include_attributes=False) for n in ast.walk(tree)
                        if isinstance(n, (ast.Import, ast.ImportFrom))]
assert imports(old_tree) == imports(new_tree)
project_modules = sorted({n.module for n in ast.walk(new_tree)
                          if isinstance(n, ast.ImportFrom) and n.module and n.module.startswith("trader")})
assert all(name.startswith("trader_domain.") for name in project_modules)
architecture = {
    "status": "SOURCE_AST_METADATA_ONLY_NOT_ARCHITECTURE_SCANNER_OR_ACTUAL_GATE",
    "changed_source": pin(HERE / "source" / SOURCE),
    "all_original_import_AST_exact": True,
    "project_imports": project_modules,
    "only_existing_pure_L0_project_imports": True,
    "all_nondoc_expressions_parameters_and_declarations_exact": True,
    "new_dependency_files": [],
    "base27_current_raw_exact": True,
    "base25_Python_AST_including_locations_exact": True,
    "source_closure": pin(HERE / "preimages-and-closure.json"),
    "current_namespace_feasibility_report": pin(ROOT / ".cache/p4-impl/R11/resume-20261019/native-quality-producer-v1/conditional-cohort-adoption-current-closure-worker-v1.json"),
    "prospective_paths_currently_absent": {name: not (ROOT / name).exists() for name in (SOURCE, TEST)},
    "no_new_package_phase_application_callback_network_clock_or_LE_activation": True,
    "no_runtime_import_collection_or_static_scanner_execution": True,
}
write("source-only-architecture-metadata.json", architecture)
external = {
    name: pin(OLD / name) for name in (
        "packet.json", "root-review-01a16039.json", "base-pins.json",
        "current-adoption-doc-only-root-grant-v1.json", "source/" + SOURCE, "source/" + TEST,
    )
}
external["conditional_current_closure"] = architecture["current_namespace_feasibility_report"]
evidence = {path.relative_to(HERE).as_posix(): {"sha256": sha(path.read_bytes()), "bytes": path.stat().st_size}
            for path in sorted(HERE.rglob("*")) if path.is_file()}
write("evidence-pins.json", evidence)
packet = {
    "schema": "r11.cohort.doc_only_source_static_preparation.v1",
    "status": "FROZEN_DOC_ONLY_SOURCE_STATIC_READY_FOR_ROOT_AND_DIFFERENT_PEER_REVIEW_NO_ACTUAL_GRANT",
    "author": "worker_failure_review / SAME R11 /01a16039",
    "source": pin(HERE / "source" / SOURCE),
    "test": pin(HERE / "source" / TEST),
    "source_count": 29,
    "base_dependency_count": 27,
    "prospective_actual_paths_only": [SOURCE, TEST],
    "new_source_hash_distinct_from_original": True,
    "changes": [
        "Module docstring names pure L0 original-journal recorded-facts audit, without implying a current consumer or an actual-adoption grant.",
        "Module prose correctly states warnings=error before strict revalidation and refusal, while preserving owner-trusted input / no arbitrary-object isolation or allocation guarantee.",
        "Behavior-only docstrings for _Group.ambiguous and CohortAudit.sha256; no observed documentation gate failure is claimed.",
    ],
    "proof": pin(HERE / "inverse-doc-only-proof.json"),
    "exact_nondoc_whole_AST": True,
    "inverse_named_docs_restores_whole_original_raw_and_AST_including_locations": True,
    "test_original_raw_exact": True,
    "base27_raw_and_base25_AST_current_closed_and_new_copies_exact": True,
    "original_closed_paths_unchanged": True,
    "architecture_review": pin(HERE / "source-only-architecture-metadata.json"),
    "changed_source_statics": {
        "receipt": pin(HERE / "statics-run0002/receipt.json"),
        "results": [{"label": row["label"], "exit": row["exit"]} for row in green["results"]],
        "image": green["image"],
        "same_locked_config_and_declared_dependency_closure": True,
        "target_only_changed_source": True,
        "raw_red_preserved": pin(HERE / "statics-run0001/receipt.json"),
        "RED_explanation": "Direct Windows bind exposed executable mode and Ruff reported missing shebang. New runner restores original copy-to-tmp/chmod0644 preparation; source bytes did not change between RED and GREEN. No rule exemption or source rewrite.",
        "tool_runtime_only_no_project_imports_scanner_collection_or_functional_runtime": True,
    },
    "external_pins": external,
    "evidence_manifest": pin(HERE / "evidence-pins.json"),
    "evidence_count": len(evidence),
    "runtime_credit": {
        "new_source_functional_executions": 0,
        "old74_and_causal_raw_artifacts": "Preserved in original locations; observations remain attributed only to original4b68/test2d5f epochs. No new raw-hash runtime claim or automatic transfer.",
        "actual_current_namespace_conftest_config_architecture_and_gate": "Not exercised or accepted. Any later actual claim/adoption/check requires root and different-peer scope review and separate release.",
    },
    "limitations": [
        "Recorded GENESIS-chain/head/join/conflict/coverage audit only; stored assertions are not source truth, authorship, availability or actual historical knowledge.",
        "Every observation stays TIMING_UNQUALIFIED and CLI_MAJOR_UNQUALIFIED. No qualified cohorts, effective-n, fit, scoring, calibration, Autopsy, Lessons, Champion/Challenger, LE opening or financial activation.",
        "No runtime consumer/ScoreBook/durable writer, original UTC/clock or provider/model authority is added by doc-only changes.",
        "No actual files, HANDOFF, SAME2, Git/refs/sync, router/manifest/account/model/network action.",
    ],
    "next": "Root and different peer independently review finite new source/static packet. No actual2 claim, adoption, runtime or prior74 rerun is authorized by this packet.",
}
write("source-static-packet.json", packet)
print(json.dumps({"packet": pin(HERE / "source-static-packet.json"), "evidence_count": len(evidence)}))
