"""Independent source/AST/evidence review. No candidate import or execution."""

import ast
import copy
import hashlib
import json
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
BASE = Path(__file__).resolve().parent
REL = "tests/unit/binance_read/test_scope_law.py"
OUT = BASE / "source-static-independent-peer-r11-v1.json"
EXPECTED_PACKET = "ba0272ba8cf6c44947378aa31a8fcf9deef230cc3ca8d156875a18c5e2bf8176"
EXPECTED_NEW = "ae9f1204917e1c5e99e2409ba5bd7240eecb7639e226baec58b34be875dd2d72"
EXPECTED_OLD = "d62509a5851efaff4d700c64fe55a5bcff9737a086feed23bc3e35ac4bf40a5f"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_json(path):
    return json.loads(path.read_bytes())


def tree_text(tree):
    return ast.dump(tree, include_attributes=False)


def checked_json(relative, expected):
    path = BASE / relative
    assert digest(path) == expected, relative
    return read_json(path)


assert not OUT.exists()
packet_path = BASE / "source-static-packet-linux-01a16039-v1.json"
assert digest(packet_path) == EXPECTED_PACKET
packet = read_json(packet_path)
assert packet["candidate_sha256"] == EXPECTED_NEW
assert packet["original_sha256"] == EXPECTED_OLD
assert packet["exact_one_actual_candidate_path"] == REL
evidence = checked_json(packet["evidence"]["path"], packet["evidence"]["sha256"])
assert len(evidence) == packet["evidence"]["count"] == 157
for relative, expected in evidence.items():
    path = BASE / relative
    assert path.resolve().is_relative_to(BASE.resolve())
    assert digest(path) == expected, relative
for reference in packet["external_basis"].values():
    assert digest(BASE.parent / reference["path"]) == reference["sha256"]
grant = read_json(BASE.parent / packet["external_basis"]["root_grant"]["path"])
assert grant["exact_one_path"] == REL

old_raw = (BASE / "preimage" / REL).read_bytes()
new_raw = (BASE / "candidate" / REL).read_bytes()
assert hashlib.sha256(old_raw).hexdigest() == EXPECTED_OLD
assert hashlib.sha256(new_raw).hexdigest() == EXPECTED_NEW
assert (ROOT / REL).read_bytes() == old_raw
assert (BASE / "frozen-candidate" / REL).read_bytes() == new_raw
old_tree = ast.parse(old_raw)
new_tree = ast.parse(new_raw)
old_functions = {node.name: node for node in old_tree.body if isinstance(node, ast.FunctionDef)}
new_functions = {node.name: node for node in new_tree.body if isinstance(node, ast.FunctionDef)}
added = set(new_functions) - set(old_functions)
expected_added = {
    "allowed_import_roots_for_source",
    "test_only_the_exact_client_digest_import_gets_the_one_root_grant",
    "test_the_actual_client_uses_the_one_exact_digest_grant_and_no_other_root",
    "test_the_digest_grant_is_not_a_package_or_basename_exception",
    "test_the_digest_grant_rejects_every_wider_import_form",
    "test_the_exact_digest_grant_does_not_hide_an_unrelated_forbidden_import",
}
assert added == expected_added and len(old_functions) == 35
changed = "test_the_package_imports_nothing_outside_its_allow_list"
for name, node in old_functions.items():
    if name != changed:
        assert tree_text(node) == tree_text(new_functions[name]), name
rebuilt = copy.deepcopy(new_tree)
rebuilt.body = [node for node in rebuilt.body if not (isinstance(node, ast.FunctionDef) and node.name in added)]
target = next(node for node in rebuilt.body if isinstance(node, ast.FunctionDef) and node.name == changed)
assert len(target.body) == 2 and isinstance(target.body[-1], ast.Assert)
assert isinstance(target.body[-1].test, ast.Compare)
comparison = target.body[-1].test
assert len(comparison.comparators) == 1
assert tree_text(comparison.comparators[0]) == tree_text(ast.parse("allowed_import_roots_for_source(path, source)", mode="eval").body)
comparison.comparators[0] = ast.Name(id="ALLOWED_IMPORT_ROOTS", ctx=ast.Load())
assert tree_text(rebuilt) == tree_text(old_tree)
old_asserts = [tree_text(node) for node in ast.walk(old_tree) if isinstance(node, ast.Assert)]
assert len(old_asserts) == 44
assert old_asserts == [tree_text(node) for node in ast.walk(rebuilt) if isinstance(node, ast.Assert)]
old_allow = next(node for node in old_tree.body if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "ALLOWED_IMPORT_ROOTS" for t in node.targets))
new_allow = next(node for node in new_tree.body if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "ALLOWED_IMPORT_ROOTS" for t in node.targets))
assert ast.get_source_segment(old_raw.decode(), old_allow) == ast.get_source_segment(new_raw.decode(), new_allow)
assert tree_text(old_functions["imported_roots"]) == tree_text(new_functions["imported_roots"])

forecast = {}
for name in sorted(added):
    if not name.startswith("test_"):
        continue
    function = new_functions[name]
    count = 1
    for decoration in function.decorator_list:
        assert isinstance(decoration, ast.Call) and isinstance(decoration.func, ast.Attribute) and decoration.func.attr == "parametrize"
        assert isinstance(decoration.args[1], (ast.List, ast.Tuple))
        count *= len(decoration.args[1].elts)
    forecast[name] = count
assert forecast == packet["new_test_families_forecast_not_executed"]
assert sum(forecast.values()) == 18
client_path = ROOT / "src/trader/adapters/binance/client.py"
assert digest(client_path) == "02a34d5fb883c427f2a08d61d4a340a6ef52efb79e9c963c1db01b364575c448"
client_tree = ast.parse(client_path.read_bytes())
client_roots = set()
hash_imports = []
for node in ast.walk(client_tree):
    if isinstance(node, ast.Import):
        names = [alias.name for alias in node.names]
    elif isinstance(node, ast.ImportFrom) and node.module is not None and node.level == 0:
        names = [node.module]
    else:
        continue
    client_roots.update(name.split(".")[0] for name in names)
    if any(name.split(".")[0] == "hashlib" for name in names):
        hash_imports.append(node)
assert client_roots - ast.literal_eval(old_allow.value.args[0]) == {"hashlib"}
assert len(hash_imports) == 1 and tree_text(hash_imports[0]) == tree_text(ast.parse("from hashlib import sha256").body[0])

static = checked_json(packet["static_receipt"]["path"], packet["static_receipt"]["sha256"])
assert static["status"] == "SOURCE_STATIC_GREEN"
assert static["candidate_sha256"] == EXPECTED_NEW
assert [row["exit"] for row in static["tools"]] == [0, 0, 0]
closure_path = BASE / "statics-v1/closure-pins.json"
assert digest(closure_path) == static["closure_pins_sha256"]
closure = read_json(closure_path)
assert len(closure) == static["closure_files"] == 119
for relative, pin in closure.items():
    assert digest(BASE / "statics-v1/closure" / relative) == pin["sha256"], relative
    assert digest(ROOT / relative) == pin["actual_preimage_sha256"], relative
    if relative == REL:
        assert pin["candidate"] is True and pin["sha256"] == EXPECTED_NEW and pin["actual_preimage_sha256"] == EXPECTED_OLD
    else:
        assert pin["candidate"] is False and pin["sha256"] == pin["actual_preimage_sha256"]
assert digest(ROOT / "pyproject.toml") == digest(BASE / "statics-v1/closure/pyproject.toml") == static["pyproject_sha256"]
for row in [static["format_preparation"], *static["tools"], *static["versions"]]:
    assert read_json(BASE / "statics-v1" / (row["label"] + ".receipt.json")) == row
    for stream in ("stdout", "stderr"):
        assert digest(BASE / "statics-v1" / (row["label"] + "." + stream + ".txt")) == row[stream + "_sha256"]
    assert row["exit"] == 0
assert (BASE / "statics-v1/ruff-check.stdout.txt").read_text().strip() == "[]"
assert (BASE / "statics-v1/ruff-format-check.stdout.txt").read_bytes() == b""
assert (BASE / "statics-v1/strict-mypy.stdout.txt").read_text().strip() == "Success: no issues found in 1 source file"
assert all(row["stdin_sha256"] == EXPECTED_NEW for row in static["tools"][:2])
assert static["tools"][0]["command"][1:] == ["check", "--stdin-filename", REL, "--output-format", "json", "-"]
assert static["tools"][1]["command"][1:] == ["format", "--check", "--stdin-filename", REL, "-"]
assert "--strict" in static["tools"][2]["command"] and "--no-incremental" in static["tools"][2]["command"]
assert static["tools"][2]["command"][-1] == REL
draft = BASE / "history/draft-v1" / REL
assert digest(draft) == static["format_preparation"]["stdin_sha256"]
assert tree_text(ast.parse(draft.read_bytes())) == tree_text(new_tree)
assert digest(BASE / "run_source_statics_linux_01a16039_v1.py") == static["helper_sha256"]
assert static["product_imports_pytest_collection_functional_runs"] == 0
assert not list((BASE / "statics-v1/closure").rglob("*.pyc"))

report = {
    "status": "CLEAR_CACHE_ONE_TEST_POLICY_SOURCE_STATIC_ONLY",
    "candidate": REL,
    "candidate_sha256": EXPECTED_NEW,
    "preimage_sha256": EXPECTED_OLD,
    "packet_sha256": EXPECTED_PACKET,
    "evidence_pins_recomputed": 157,
    "external_references_recomputed": 3,
    "current_preimage_and_client_exact": True,
    "whole_module_inverse_AST_exact": True,
    "original_functions": 35,
    "other_original_functions_whole_AST_exact": 34,
    "original_assert_nodes_preserved_after_single_RHS_inverse": 44,
    "global_ALLOWED_IMPORT_ROOTS_rawsegment_exact": True,
    "original_imported_roots_scanner_exact": True,
    "reviewed_new_source": "One exact PACKAGE_DIRECTORY/client.py; one hashlib-root ImportFrom with module hashlib, level0, single sha256 and no alias. Wider imports/multiple imports receive no grant; unrelated forbidden roots remain blocked.",
    "new_controls_reviewed": "Exact and sibling positive, actual-client nonvacuity, other-file/nested basename negative, alias/direct/star/submodule/extra algorithm/duplicate import rejection, unrelated forbidden root alongside granted digest.",
    "new_test_families_static_forecast": forecast,
    "new_cases_static_forecast_not_collected": 18,
    "static_tools_raw_exit": [0, 0, 0],
    "strict_closure_files_recomputed": 119,
    "statics_platform": "Existing locked Windows venv; canonical Ruff stdin and private mypy closure. No Linux functional result.",
    "candidate_imports_collection_functional_runs_by_peer": 0,
    "actual_source_docs_memory_git_or_sync_edits_by_peer": False,
    "findings": [],
    "limitations": [
        "Explicit narrow import policy amendment; original RED is retained.",
        "No actual adoption, focused acceptance, whole gate, funding/native chronology or financial authority claim.",
        "All function and case counts above are AST observations/forecasts, not pytest collection or runtime results."
    ],
    "peer_helper_sha256": digest(Path(__file__)),
}
OUT.write_bytes((json.dumps(report, indent=2) + "\n").encode())
print(json.dumps({"receipt": OUT.name, "sha256": digest(OUT), "status": report["status"]}))
