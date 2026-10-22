"""Pure source/AST/raw-receipt closure; never import or execute the candidate."""

import ast
import copy
import difflib
import hashlib
import json
from pathlib import Path

BASE = Path(__file__).resolve().parent
REPO = BASE.parents[5]
REL = "tests/unit/binance_read/test_scope_law.py"
OUT = BASE / "source-static-packet-linux-01a16039-v1.json"
assert not OUT.exists()


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path):
    return json.loads(path.read_bytes())


def write_json(path, value):
    path.write_bytes((json.dumps(value, indent=2, ensure_ascii=True) + "\n").encode())


def dump(node):
    return ast.dump(node, include_attributes=False)


original_path = BASE / "preimage" / REL
candidate_path = BASE / "candidate" / REL
original_raw = original_path.read_bytes()
candidate_raw = candidate_path.read_bytes()
assert (REPO / REL).read_bytes() == original_raw
assert sha(original_path) == "d62509a5851efaff4d700c64fe55a5bcff9737a086feed23bc3e35ac4bf40a5f"
assert sha(candidate_path) == "ae9f1204917e1c5e99e2409ba5bd7240eecb7639e226baec58b34be875dd2d72"
old = ast.parse(original_raw)
new = ast.parse(candidate_raw)
old_functions = {node.name: node for node in old.body if isinstance(node, ast.FunctionDef)}
new_functions = {node.name: node for node in new.body if isinstance(node, ast.FunctionDef)}
new_names = set(new_functions) - set(old_functions)
assert new_names == {"allowed_import_roots_for_source",
    "test_only_the_exact_client_digest_import_gets_the_one_root_grant",
    "test_the_digest_grant_rejects_every_wider_import_form",
    "test_the_digest_grant_is_not_a_package_or_basename_exception",
    "test_the_exact_digest_grant_does_not_hide_an_unrelated_forbidden_import",
    "test_the_actual_client_uses_the_one_exact_digest_grant_and_no_other_root"}
changed = "test_the_package_imports_nothing_outside_its_allow_list"
for name in old_functions:
    if name != changed:
        assert dump(old_functions[name]) == dump(new_functions[name]), name
reconstructed = copy.deepcopy(new)
reconstructed.body = [node for node in reconstructed.body
    if not (isinstance(node, ast.FunctionDef) and node.name in new_names)]
target = next(node for node in reconstructed.body if isinstance(node, ast.FunctionDef) and node.name == changed)
assert len(target.body) == 2 and isinstance(target.body[1], ast.Assert)
comparison = target.body[1].test
assert isinstance(comparison, ast.Compare) and len(comparison.comparators) == 1
assert dump(comparison.comparators[0]) == dump(ast.parse("allowed_import_roots_for_source(path, source)", mode="eval").body)
comparison.comparators[0] = ast.Name(id="ALLOWED_IMPORT_ROOTS", ctx=ast.Load())
assert dump(reconstructed) == dump(old)
allowed_old = next(node for node in old.body if isinstance(node, ast.Assign)
    and any(isinstance(t, ast.Name) and t.id == "ALLOWED_IMPORT_ROOTS" for t in node.targets))
allowed_new = next(node for node in new.body if isinstance(node, ast.Assign)
    and any(isinstance(t, ast.Name) and t.id == "ALLOWED_IMPORT_ROOTS" for t in node.targets))
assert dump(allowed_old) == dump(allowed_new)
allowed_text_old = ast.get_source_segment(original_raw.decode(), allowed_old).encode()
allowed_text_new = ast.get_source_segment(candidate_raw.decode(), allowed_new).encode()
assert allowed_text_old == allowed_text_new
assert dump(old_functions["imported_roots"]) == dump(new_functions["imported_roots"])
old_asserts = [node for node in ast.walk(old) if isinstance(node, ast.Assert)]
restored_asserts = [node for node in ast.walk(reconstructed) if isinstance(node, ast.Assert)]
assert [dump(node) for node in old_asserts] == [dump(node) for node in restored_asserts]
forecasts = {}
for name in sorted(new_names):
    if name.startswith("test_"):
        function = new_functions[name]
        count = 1
        for decorator in function.decorator_list:
            if isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute) and decorator.func.attr == "parametrize":
                assert isinstance(decorator.args[1], (ast.List, ast.Tuple))
                count *= len(decorator.args[1].elts)
        forecasts[name] = count
assert sum(forecasts.values()) == 18 and len(forecasts) == 5
client_path = REPO / "src/trader/adapters/binance/client.py"
assert sha(client_path) == "02a34d5fb883c427f2a08d61d4a340a6ef52efb79e9c963c1db01b364575c448"
client_tree = ast.parse(client_path.read_bytes())
client_imports = [node for node in ast.walk(client_tree) if isinstance(node, (ast.Import, ast.ImportFrom))]
roots = set()
hash_imports = []
for node in client_imports:
    names = ([alias.name for alias in node.names] if isinstance(node, ast.Import)
        else [node.module] if node.level == 0 and node.module is not None else [])
    roots.update(name.split(".")[0] for name in names)
    if any(name.split(".")[0] == "hashlib" for name in names):
        hash_imports.append(node)
allowed_roots = ast.literal_eval(allowed_old.value.args[0])
assert roots - allowed_roots == {"hashlib"}
assert len(hash_imports) == 1
assert dump(hash_imports[0]) == dump(ast.parse("from hashlib import sha256").body[0])

proof = {"status": "WHOLE_ORIGINAL_MODULE_INVERSE_AST_EXACT_ONE_ASSERT_RHS_ONLY",
    "original_sha256": sha(original_path), "candidate_sha256": sha(candidate_path),
    "original_function_count": len(old_functions), "other_original_functions_AST_exact": len(old_functions) - 1,
    "original_all_imports_constants_decorators_scanners_and_statements_preserved": True,
    "ALLOWED_IMPORT_ROOTS_byte_and_AST_exact": True,
    "ALLOWED_IMPORT_ROOTS_source_segment_sha256": hashlib.sha256(allowed_text_old).hexdigest(),
    "imported_roots_whole_AST_exact": True,
    "single_declared_original_assert_RHS": {"function": changed, "before": "ALLOWED_IMPORT_ROOTS",
        "after": "allowed_import_roots_for_source(path, source)"},
    "whole_module_reconstruction_steps": ["Remove exact helper and five new test functions", "Restore the one comparison RHS to original ALLOWED_IMPORT_ROOTS"],
    "all_original_assertions_exact_after_only_declared_RHS_inverse": True,
    "original_assert_nodes": len(old_asserts),
    "candidate_assert_nodes": sum(isinstance(node, ast.Assert) for node in ast.walk(new)),
    "new_families_forecast_only": forecasts, "new_case_forecast_not_collected": 18,
    "actual_client_source_AST_nonvacuity": {"sha256": sha(client_path), "outside_original_roots": ["hashlib"],
        "one_root_import_exactly_from_hashlib_import_sha256": True},
    "no_candidate_import_collection_functional_runtime": True}
write_json(BASE / "whole-original-inverse-proof-linux-01a16039-v1.json", proof)
(BASE / "candidate-final.diff").write_bytes("".join(difflib.unified_diff(
    original_raw.decode().splitlines(True), candidate_raw.decode().splitlines(True),
    fromfile=REL, tofile=REL)).encode())
frozen = BASE / "frozen-candidate" / REL
frozen.parent.mkdir(parents=True)
frozen.write_bytes(candidate_raw)
write_json(BASE / "candidate1-pins.json", {REL: sha(candidate_path)})

statics = load(BASE / "statics-v1/receipt.json")
assert statics["status"] == "SOURCE_STATIC_GREEN" and [row["exit"] for row in statics["tools"]] == [0, 0, 0]
assert statics["candidate_sha256"] == sha(candidate_path)
assert statics["product_imports_pytest_collection_functional_runs"] == 0
assert statics["closure_files"] == 119
closure = load(BASE / "statics-v1/closure-pins.json")
assert len(closure) == 119
for relative, record in closure.items():
    assert sha(BASE / "statics-v1/closure" / relative) == record["sha256"]
    assert sha(REPO / relative) == record["actual_preimage_sha256"]
for row in [statics["format_preparation"], *statics["tools"], *statics["versions"]]:
    for stream in ("stdout", "stderr"):
        assert sha(BASE / "statics-v1" / (row["label"] + "." + stream + ".txt")) == row[stream + "_sha256"]
assert sha(BASE / "statics-v1/closure/pyproject.toml") == statics["pyproject_sha256"]
format_proof = load(BASE / "statics-v1/format-whole-AST-proof.json")
assert format_proof["whole_module_AST_exact"] is True and format_proof["after"] == sha(candidate_path)
assert sha(BASE / "history/draft-v1" / REL) == format_proof["before"]
assert dump(ast.parse((BASE / "history/draft-v1" / REL).read_bytes())) == dump(new)

external = {
    "root_grant": {"path": "hash-import-policy-repair-root-grant-v1.json", "sha256": "201f0b8888d47e7229a8bb15dcce541a6de82c7bfb0377ea1136b480f9e69ac1"},
    "root_RED_review": {"path": "actual-focus-RED-completed-root-v1.json", "sha256": "b012553e2be00dcb283a4a7c3d515d7266e4fcb3614898782d67c5b54fd61e53"},
    "peer_RED_review": {"path": "actual-focus-RED-independent-completed-peer-r11-v1.json", "sha256": "e6f842d1afef5bf25c0213cbb3e575d24b75da576d8c2168b83dba74e6a6698e"}}
for item in external.values():
    assert sha(BASE.parent / item["path"]) == item["sha256"]
write_json(BASE / "external-basis-pins.json", external)
artifacts = [path for path in BASE.rglob("*") if path.is_file() and "mypy-cache" not in path.parts]
evidence = {path.relative_to(BASE).as_posix(): sha(path) for path in sorted(artifacts)}
write_json(BASE / "source-static-evidence-pins-linux-01a16039-v1.json", evidence)
packet = {"status": "CACHE_ONE_TEST_POLICY_REPAIR_SOURCE_STATIC_GREEN_ROOT_AND_PEER_REVIEW_REQUIRED",
    "exact_one_actual_candidate_path": REL, "candidate_sha256": sha(candidate_path),
    "original_sha256": sha(original_path), "frozen_candidate_rawexact": True,
    "external_basis": external,
    "inverse_proof": {"path": "whole-original-inverse-proof-linux-01a16039-v1.json", "sha256": sha(BASE / "whole-original-inverse-proof-linux-01a16039-v1.json")},
    "static_receipt": {"path": "statics-v1/receipt.json", "sha256": sha(BASE / "statics-v1/receipt.json"),
        "tools": [0, 0, 0], "strict_private_AST_closure": 119,
        "platform": "Windows existing locked venv, canonical Ruff stdin; not a Linux functional claim"},
    "evidence": {"path": "source-static-evidence-pins-linux-01a16039-v1.json",
        "sha256": sha(BASE / "source-static-evidence-pins-linux-01a16039-v1.json"), "count": len(evidence),
        "excluded": "Derived mypy analysis cache only; all original closure119, config, candidate/preimage/history/helpers/raw receipts included"},
    "new_test_families_forecast_not_executed": forecasts, "new_cases_forecast_not_collected": 18,
    "policy_addition_explicit": "Only exact PACKAGE_DIRECTORY/client.py, one hashlib-root import exactly ImportFrom(hashlib,0,[sha256,noalias]); global ALLOWED_IMPORT_ROOTS/scanner unchanged. Other forbidden roots remain forbidden.",
    "original_assertions_conservation": "All original assertions/bodies/decorators whole-AST exact except the single declared import-allowance assertion RHS; full inverse is exact.",
    "original_bad_import_and_readonly_law_tests_unchanged": True,
    "preparation_style_history": "Initialc6cf preserved; formatter changes only AST-exact layout to finalae9f; no known functional failure bypass.",
    "functional_import_collection_runs": 0,
    "actual_source_docs_memory_claim_sync_policy_changes": False,
    "next_root_only": "Checkpoint dual-closed original source9 RED and publish exact added-one-path claim before any actual adoption. Then normal affected scope-law module/dual audit/ordinary whole as root decides; no automatic rerun or current acceptance.",
    "authority_limit": "Read-only SHA256 of already bounded immutable response bytes, no network/credential/process/env/currentness/nativechronology/trading authority.",
    "closer": {"path": Path(__file__).name, "sha256": sha(Path(__file__))}}
write_json(OUT, packet)
print(json.dumps({"packet": OUT.name, "sha256": sha(OUT), "candidate_sha256": sha(candidate_path),
    "evidence_count": len(evidence), "original_functions": len(old_functions), "original_asserts": len(old_asserts),
    "new_cases_forecast_only": 18, "statics": [0, 0, 0]}))
