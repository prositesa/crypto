"""Offline review of the saved five-case golden repair; never imports project code."""

import ast
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
import xml.etree.ElementTree as ET

ROOT = Path("C:/Users/NSDAA/CRYPTO")
WT = ROOT / ".claude/worktrees/codex-phase4-integration"
HERE = Path(__file__).resolve().parent
OUT = HERE / "independent-review.json"
OLD = ROOT / ".cache/continuation-20261024/linux-archives/P4-INTEGRATED-COUNT/source"


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def differences(left, right, path=""):
    if type(left) is not type(right):
        return [{"path": path, "old": left, "new": right}]
    if isinstance(left, dict):
        assert set(left) == set(right), (path, "changed JSON keys")
        return [row for key in left for row in differences(left[key], right[key], path + "/" + key)]
    if isinstance(left, list):
        assert len(left) == len(right), (path, "changed JSON length")
        return [row for i, (a, b) in enumerate(zip(left, right, strict=True)) for row in differences(a, b, path + "/" + str(i))]
    return [] if left == right else [{"path": path, "old": left, "new": right}]


def dump(node):
    return ast.dump(node, include_attributes=False)


assert not OUT.exists()
test_path = "tests/unit/risk/test_r10_record_golden.py"
legacy_path = "tests/fixtures/risk/r10-approved-check-v1.json"
new_path = "tests/fixtures/risk/r10-approved-check-v2.json"
expected = {test_path: "bb2b0b706919297226fadf50866c51a54cbac371a603799d313fce522474bae8", legacy_path: "34ed528f803e08d1fd8a6e9f12e24bdcb2d567d35dcfda3dd8c65a80b0aa89cc", new_path: "46e57203392f854ee0a9fecec241f3a376ab040d15500190f4803d39581634ec"}
assert {name: sha(WT / name) for name in expected} == expected
assert (OLD / legacy_path).read_bytes() == (WT / legacy_path).read_bytes()
left, right = [json.loads((WT / name).read_bytes()) for name in (legacy_path, new_path)]
delta = differences(left, right)
assert {row["path"] for row in delta} == {"/record_hash", "/verdict/utilization/12/used", "/verdict/utilization/12/headroom_after"}
assert left["verdict"]["utilization"][12]["used"] == "0.001"
assert right["verdict"]["utilization"][12] == {"binding_scope": "VENUE", "code": "RISK.LIMIT_OPEN_POSITIONS", "headroom_after": "5", "limit": "6", "used": "1"}
for name in (legacy_path, new_path):
    raw = (WT / name).read_bytes()
    value = json.loads(raw)
    record_hash = value.pop("record_hash")
    assert raw.isascii()
    assert hashlib.sha256(json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("ascii")).hexdigest() == record_hash
old_tree, tree = [ast.parse((base / test_path).read_bytes()) for base in (OLD, WT)]
old_funcs = {node.name: node for node in old_tree.body if isinstance(node, ast.FunctionDef)}
funcs = {node.name: node for node in tree.body if isinstance(node, ast.FunctionDef)}
assert set(funcs) == set(old_funcs) and len(funcs) == 3
current_name = "test_current_complete_approved_check_record_matches_every_literal_golden_byte"
old_body, new_body = [[dump(node) for node in item[current_name].body] for item in (old_funcs, funcs)]
position = 0
for statement in old_body:
    position = new_body.index(statement, position) + 1

class Parameterized(ast.NodeTransformer):
    def visit_Name(self, node):
        mapping = {"FIXTURE": "fixture", "FILE_SHA256": "file_hash", "BODY_SHA256": "body_hash"}
        return ast.copy_location(ast.Name(mapping.get(node.id, node.id), node.ctx), node)

    def visit_Constant(self, node):
        return ast.copy_location(ast.Name("file_size", ast.Load()), node) if node.value == 4015 else node


preserved = {}
for name in funcs:
    if name == current_name:
        preserved[name] = "Every original statement/assertion is an ordered AST subsequence; addedliteralcountlimit6/used1/headroom5beforeunchangedpolicy/derived/input/record/fullbyteassertions."
    else:
        translated = [dump(Parameterized().visit(ast.parse(ast.unparse(node)).body[0])) for node in old_funcs[name].body]
        assert translated == [dump(node) for node in funcs[name].body]
        preserved[name] = "Original body/assertions exact after only FIXTURE/hash/size parameter substitutions; bothv1andv2areparameterized."
receipt_paths = [HERE / "final-verification.json", HERE / "windows-five/result.json", HERE / "windows-five/results.xml", HERE / "production-free.patch", HERE / "production-final-pins.json"]
before = {str(path): sha(path) for path in receipt_paths}
windows = json.loads(receipt_paths[1].read_bytes())
xml = ET.parse(receipt_paths[2]).getroot()
cases = list(xml.iter("testcase"))
assert len(cases) == windows["passed"] == 5 and windows["exit_code"] == 0
assert all(not case.findall("failure") and not case.findall("error") and not case.findall("skipped") for case in cases)
assert windows["failures"] == windows["errors"] == windows["skipped"] == 0
assert windows["before_pins"] == windows["after_pins"] == expected
origins = windows["module_origins"]
assert len(origins) == len({row["name"] for row in origins}) == 69
origin_changes = []
for row in origins:
    path = Path(row["file"]).resolve()
    assert row["within_worktree"] and path.is_relative_to(WT.resolve())
    if not path.is_file() or sha(path) != row["sha256"]:
        origin_changes.append(row["name"])
assert not origin_changes
production = json.loads(receipt_paths[4].read_bytes())
manifest = json.loads((ROOT / ".cache/continuation-20261024/linux-archives/P4-H4-ASSEMBLED/manifest.json").read_bytes())
assert len(production["pins"]) == production["file_count"] == 316
assert all(manifest["files"][name] == value for name, value in production["pins"].items())
production_changes_now = [name for name, value in production["pins"].items() if sha(WT / name) != value]
assert not production_changes_now
assert {str(path): sha(path) for path in receipt_paths} == before
payload = {"status": "CLOSED_INDEPENDENT_GOLDEN_V1_PRESERVATION_V2_TWO_COUNT_LEAVES_REVIEW_GREEN_NO_NEW_RUN", "created_utc": datetime.now(timezone.utc).isoformat(), "findings": [], "pins": expected, "legacy_v1_byte_identical": True, "v2_only_changed_JSON_leaves": delta, "independent_stdlib_body_hashes": "Bothliteralbodyhashesrecomputedandmatched; notruntimegeneratedexpectedfixtures.", "all_original_assertions_preserved": preserved, "actual_saved_execution": {"passed": 5, "failures": 0, "errors": 0, "skipped": 0, "source_origins": 69, "origin_changes": origin_changes, "production_files_unchanged": 316, "JUnit": str(receipt_paths[2])}, "evidence_hashes_before": before, "evidence_hashes_after": {str(path): sha(path) for path in receipt_paths}, "scope": "OfflineAST/JSON/JUnit/hashreadsofactualWTandretainedreceipts only; no product/test imports, tests, mutations, native/fullgate reruns, tracked edits or originalreceipt rewrites. NativeLinuxjointselection remainsrootpending."}
OUT.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"receipt": str(OUT), "sha256": sha(OUT), "findings": [], "old_v1_preserved": True, "new_count_leaves": 2, "actual_saved_cases": 5, "origins": 69, "production_unchanged": 316}))
