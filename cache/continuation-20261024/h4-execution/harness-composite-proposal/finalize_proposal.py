"""Source-only review/build of composite cache proposals; no harness/project imports."""
import ast
import copy
import difflib
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
H4 = ROOT.parent
PROJECT = H4.parents[2]
ARCHIVE = PROJECT / ".cache/continuation-20261024/linux-archives/P4-H4-041-BOUNDARY"
SOURCE = ARCHIVE / "source"
BASE = H4 / "harness-v2-scratch-only"
FILES = ("common.py", "host.py", "inner.py", "fresh_pytest.py")


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def encoded(value):
    return (json.dumps(value, indent=2, sort_keys=True, ensure_ascii=True) + "\n").encode("ascii")


def save(name, value):
    (ROOT / name).write_bytes(encoded(value))


def scopes(node, prefix=""):
    for child in ast.iter_child_nodes(node):
        name = prefix
        if isinstance(child, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            name = prefix + "." + child.name if prefix else child.name
            yield name, child
        yield from scopes(child, name)


def functions(raw):
    return {name: ast.dump(node, include_attributes=False) for name, node in scopes(ast.parse(raw))}


def apply_target(raw, target):
    app = target["application"]
    text = raw.decode("utf-8")
    start, end = 0, len(text)
    if app["scope"] is not None:
        found = [node for name, node in scopes(ast.parse(raw)) if name == app["scope"]]
        assert len(found) == 1
        node = found[0]
        lines = text.splitlines(keepends=True)
        first = min([node.lineno, *(d.lineno for d in getattr(node, "decorator_list", ()))])
        start, end = sum(map(len, lines[:first - 1])), sum(map(len, lines[:node.end_lineno]))
    piece = text[start:end]
    assert app["expected_matches"] == 1 and piece.count(app["old"]) == 1
    out = (text[:start] + piece.replace(app["old"], app["new"], 1) + text[end:]).encode("utf-8")
    assert out != raw
    compile(out, target["path"], "exec", dont_inherit=True)
    return out


manifest_raw = (ARCHIVE / "manifest.json").read_bytes()
manifest = json.loads(manifest_raw)
assert manifest["head"] == "cef0f2a9ab1b2dae56a2bbc97db867409796cc79"
assert len(manifest["files"]) == 1257
assert sha(manifest_raw) == "8cc3d6622de74f2f314e355c9d47d2d8469efe789af1559cd87ef03ee6c72630"
old_raw = {name: (BASE / name).read_bytes() for name in FILES}
new_raw = {name: (ROOT / name).read_bytes() for name in FILES}
for name, raw in new_raw.items():
    compile(raw, name, "exec", dont_inherit=True)
old_ast = {name: functions(raw) for name, raw in old_raw.items()}
new_ast = {name: functions(raw) for name, raw in new_raw.items()}
unchanged = {
    "common.py": ["sha", "encoded", "save", "read", "relative", "inside", "check_manifest", "inventory", "bytecode", "clean_private_bytecode", "_scopes", "changed_bytes", "node_matches", "module_name", "label_for"],
    "host.py": ["load_gate", "workspace", "project_path", "main"],
    "inner.py": ["load_gate", "processes", "run_command", "junit", "classify"],
    "fresh_pytest.py": ["main.origins", "main.RuntimeProof.pytest_collection_finish", "main.RuntimeProof.pytest_runtest_makereport"],
}
for name, keys in unchanged.items():
    for key in keys:
        assert old_ast[name][key] == new_ast[name][key], (name, key)


def calls(raw, attribute):
    return [ast.dump(node, include_attributes=False) for node in ast.walk(ast.parse(raw)) if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == attribute]


assert calls(old_raw["host.py"], "ContainerSpec") == calls(new_raw["host.py"], "ContainerSpec")
assert calls(old_raw["inner.py"], "child_environment") == calls(new_raw["inner.py"], "child_environment")
assert b"baseline_reuse" not in new_raw["inner.py"] + new_raw["host.py"]
for name in FILES:
    for forbidden in (b"expected_semantic_failure", b"expected_semantic_failures"):
        assert forbidden not in new_raw[name]
    assert (BASE / name).read_bytes() == old_raw[name]
diff = "".join("".join(difflib.unified_diff(old_raw[name].decode().splitlines(keepends=True), new_raw[name].decode().splitlines(keepends=True), fromfile="scratch-only/" + name, tofile="composite/" + name)) for name in FILES)
(ROOT / "source.patch").write_bytes(diff.encode("utf-8"))

map_path = H4 / "packs/r11-reviewed/holds-resolution-v2/catalogue-composite-proposed.json"
map_raw = map_path.read_bytes()
assert sha(map_raw) == "7f917d389714b672b70bba98111fa11ad55de400a91c4a843ea212cfbedb6b30"
maps = json.loads(map_raw)
assert maps["schema"] == "h4-composite-pack-v1" and len(maps["mutations"]) == 8
map_proofs = []
for row in maps["mutations"]:
    assert row["status"] == "READY" and len(row["targets"]) == 2
    assert [t["path"] for t in row["targets"]] == sorted({t["path"] for t in row["targets"]})
    descriptors = []
    for target in row["targets"]:
        raw = (SOURCE / target["path"]).read_bytes()
        assert sha(raw) == target["base_sha256"] == manifest["files"][target["path"]]
        changed = apply_target(raw, target)
        assert sha(changed) == target["candidate_mutant_sha256"]
        descriptors.append({"path": target["path"], "base_sha256": sha(raw), "mutant_sha256": sha(changed)})
    assert sha(encoded(descriptors)) == row["complete_payload_sha256"]
    map_proofs.append({"id": row["id"], "targets": descriptors, "complete_payload_sha256": row["complete_payload_sha256"], "both_scoped_candidates_compile_without_execution": True, "historical_second_site_execution_proven": False, "runtime_runs": 0, "credit": 0})
save("composite8-static-map-review.json", {"status": "CLOSED_STATIC_COMPLETE_PAYLOAD_IDENTITY_ONLY", "catalogue": str(map_path), "sha256": sha(map_raw), "rows": map_proofs, "no_oracle_or_runtime_acceptance_claim": True})

selector = "tests/unit/risk/test_engine_boundaries.py::test_zero_measured_impact_does_not_divide_by_zero_or_restrict_the_order"
test_path, test_name = selector.split("::")
test_raw = (SOURCE / test_path).read_bytes()
assert sha(test_raw) == manifest["files"][test_path]
test_nodes = dict(scopes(ast.parse(test_raw)))
assert test_name in test_nodes and "_approved" in test_nodes
oracle = ast.get_source_segment(test_raw.decode(), test_nodes[test_name])
helper = ast.get_source_segment(test_raw.decode(), test_nodes["_approved"])
assert "verify_approval(*case, answer)" in helper and "evaluate(*case)" in helper
authority = {"purpose": "harness-validation only, H4 credit zero", "fixture": "unchanged native _case / zero measured impact", "selector": selector, "test_sha256": sha(test_raw), "test_source": oracle, "approval_helper_source": helper, "expected": "pristine baseline PASS; two comment edits SURVIVED; restored fresh PASS", "no_product_or_fixture_changes": True, "native_runs": 0}
save("control-authority.json", authority)
targets, descriptors = [], []
for index, name in enumerate(("src/trader_domain/risk_evaluate.py", "src/trader_domain/risk_verify.py"), 1):
    raw = (SOURCE / name).read_bytes()
    assert sha(raw) == manifest["files"][name]
    text = raw.decode("utf-8")
    tree = ast.parse(raw)
    node = next(n for n in tree.body if isinstance(n, (ast.Import, ast.ImportFrom)))
    old = "".join(text.splitlines(keepends=True)[node.lineno - 1:node.end_lineno])
    assert text.count(old) == 1
    new = "# Composite harness validation: harmless target " + str(index) + ".\n" + old
    target = {"path": name, "base_sha256": sha(raw), "target_kind": "python_module", "application": {"kind": "scoped_replace", "scope": None, "old": old, "new": new, "expected_matches": 1}}
    changed = apply_target(raw, target)
    assert ast.dump(ast.parse(raw), include_attributes=False) == ast.dump(ast.parse(changed), include_attributes=False)
    target["candidate_mutant_sha256"] = sha(changed)
    targets.append(target)
    descriptors.append({"path": name, "base_sha256": sha(raw), "mutant_sha256": sha(changed)})
row = {"id": "COMPOSITE-VALIDATION-HARMLESS-TWO-COMMENTS", "origin": {"task": "H4-harness-validation", "id": "two-comments-no-financial-change", "catalogue": str(ROOT / "control-authority.json"), "sha256": sha((ROOT / "control-authority.json").read_bytes()), "row_index": 0}, "description": "Insert one comment in each of two native risk modules; both normalized ASTs identical", "requirement": "Prove complete two-file application/import/byte restoration without replaying accepted faults", "disposition": "Validation only, expected SURVIVED, H4 credit zero; runtime pending root review", "status": "READY", "targets": targets, "complete_payload_sha256": sha(encoded(descriptors)), "tests": [selector], "primary_nodes": [selector], "expected_assertion": {"any_message_contains": []}, "recheck_restored": True}
control = {"schema": "h4-composite-pack-v1", "pack_id": "composite-two-comment-validation", "source_head": manifest["head"], "source_manifest_sha256": sha(manifest_raw), "source_archive_sha256": manifest["archive_sha256"], "mutations": [row]}
save("control-harmless-two-comments.json", control)
bad = copy.deepcopy(control)
bad["mutations"][0]["targets"][1]["base_sha256"] = "0" * 64
save("control-wrong-second-pin.json", bad)
assert control["mutations"][0]["targets"][0] == bad["mutations"][0]["targets"][0]
second_good = copy.deepcopy(control["mutations"][0]["targets"][1])
second_bad = copy.deepcopy(bad["mutations"][0]["targets"][1])
assert second_good.pop("base_sha256") != second_bad.pop("base_sha256") and second_good == second_bad
save("control-expectations.json", {"status": "PROPOSED_NOT_EXECUTED", "harmless": {"catalogue": "control-harmless-two-comments.json", "baseline_cases": 1, "mutant_cases": 1, "restored_cases": 1, "distinct_cases": 1, "expected_status": "SURVIVED", "expected_two_target_modules": [t["path"] for t in targets], "required_all_two_target_hashes_and_complete_identity": True, "required_full_source_private_inventory_count": 1257, "credit": 0}, "wrong_second_pin": {"catalogue": "control-wrong-second-pin.json", "only_changed_json_leaf": "mutations[0].targets[1].base_sha256", "expected": "ValueError wrong target source pin from common.validate_pack during prepare before load_gate/output creation/Docker/native trial", "native_runs": 0, "credit": 0}, "legacy_schema_refusal": {"old_schema": "h4-pack-v1", "new_schema": "h4-composite-pack-v1", "single_target_fields_forbidden": ["path", "base_sha256", "application", "target_kind"]}})

receipt = {"status": "FROZEN_COMPOSITE_SOURCE_PROPOSAL_NOT_EXECUTED", "scope": str(ROOT), "source_head": manifest["head"], "source_manifest_sha256": sha(manifest_raw), "source_archive_sha256": manifest["archive_sha256"], "source_files": 1257, "base_driver": str(BASE), "base_driver_pins": {name: sha(raw) for name, raw in old_raw.items()}, "proposal_driver_pins": {name: sha(raw) for name, raw in new_raw.items()}, "source_patch_sha256": sha((ROOT / "source.patch").read_bytes()), "same_ast_functions": unchanged, "same_container_spec_ast": True, "same_child_environment_ast": True, "single_fault_classifier_and_actual_assertion_hook_exact_ast": True, "all_four_sources_compile_without_execution": True, "reuse_feature": False, "semantic_exception_expansion": False, "complete_payload_journal": "Exactly two validated originals backed up and exclusive journal written before either target write; complete aggregate and both actual writes verified before child", "restore": "Attempt both restorations even if one fails; per-target hashes plus full private inventory; outer finally attempts all originals; journal retained if any restore debt", "import_target_two_errors": "Both targets imported before configured; either import failure yields integrity error/INFRA and never kill", "schema_separation": "Separate composite pack/bundle/request/proof/result/journal schemas; legacy single-target fields forbidden", "controls_native_pending": True, "runtime_runs": 0, "acceptance_complete": False, "H4_credit": 0, "artifacts": {name: sha((ROOT / name).read_bytes()) for name in ("control-authority.json", "control-harmless-two-comments.json", "control-wrong-second-pin.json", "control-expectations.json", "composite8-static-map-review.json")}, "required_next": "Independent source/control review, then root prepares frozen native harmless two-target plus wrong-second-pin controls; only after native proof consider original eight complete faults"}
save("source-review.json", receipt)
print(json.dumps({"status": receipt["status"], "receipt_sha256": sha((ROOT / "source-review.json").read_bytes()), "pins": receipt["proposal_driver_pins"]}))
