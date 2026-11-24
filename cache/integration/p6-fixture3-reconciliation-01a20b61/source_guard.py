"""AST/byte proof only; never imports or executes product or test code."""

import ast
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-fixture3-01a20b61")
AREA = Path(__file__).parent
BASE = "59016bd750c82c31467cf7a4bf73207fda908a67"
PATHS = (
    "tests/unit/binance_market/test_market_client.py",
    "tests/unit/binance_read/test_scope_law.py",
    "tests/hardening/h3/test_write_paths.py",
)
EXPECTED = (
    ("6fe756190d8165754b46d006c0344d0e94fcd9d49f122eea9dade014a4a87fa9", "23ead47ded232c12d1137ddadea37cc5f197c21c9f844efc02540181c379e6fe"),
    ("b18de5e440ccda690fd1dc8049bb2d24d31a32e1ff732b0bac720d859d130782", "14195cdb992100125a9f3b93b9f0230afcd083ee2140a6f18aa554f11637d07a"),
    ("fd964361f0809a383b71864b93586eb400050d9490a0b7bb7f23abc33b05b10b", "38851996442bb9b6dae775a55103ecd7b742a78e9e2fd5bda8a4a868ffe749f0"),
)


def git(*args: str) -> bytes:
    return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, check=True).stdout


def dump(node: ast.AST) -> str:
    return ast.dump(node, include_attributes=False)


def functions(tree: ast.Module) -> dict[str, str]:
    return {
        node.name: dump(node)
        for node in tree.body
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)
    }


def assignment(tree: ast.Module, name: str) -> str:
    rows = [node for node in tree.body if isinstance(node, ast.Assign)
            and any(isinstance(target, ast.Name) and target.id == name for target in node.targets)]
    assert len(rows) == 1, name
    return dump(rows[0])


proof: dict[str, object] = {"kind": "STATIC_SOURCE_AST_ONLY_NO_PRODUCT_EXECUTION", "base": BASE, "files": {}}
trees: list[tuple[ast.Module, ast.Module]] = []
for relative, (expected_before, expected_after) in zip(PATHS, EXPECTED, strict=True):
    before = git("show", f"{BASE}:{relative}")
    after = (ROOT / relative).read_bytes()
    hashes = {"before_sha256": hashlib.sha256(before).hexdigest(), "after_sha256": hashlib.sha256(after).hexdigest()}
    assert hashes == {"before_sha256": expected_before, "after_sha256": expected_after}, relative
    proof["files"][relative] = hashes
    trees.append((ast.parse(before), ast.parse(after)))

market_before, market_after = trees[0]
scope_before, scope_after = trees[1]
h3_before, h3_after = trees[2]
h3_assert_before = [dump(node) for node in ast.walk(h3_before) if isinstance(node, ast.Assert)]
h3_assert_after = [dump(node) for node in ast.walk(h3_after) if isinstance(node, ast.Assert)]
assert h3_assert_before == h3_assert_after and len(h3_assert_after) == 112
proof["all_original_h3_assertions_ast_held"] = 112
for tree in (h3_before, h3_after):
    assert any(isinstance(node, ast.For) and isinstance(node.iter, ast.Attribute)
               and isinstance(node.iter.value, ast.Name) and node.iter.value.id == "taw"
               and node.iter.attr == "REQUESTS" for node in ast.walk(tree))
proof["h3_all_verbs_and_zero_egress_oracles"] = "HELD"
for node in h3_after.body:
    if isinstance(node, ast.ImportFrom) and node.module == "trader.admin.api.api":
        assert [alias.name for alias in node.names] == ["AdminApi", "AdminPorts", "ReadResult"]
        node.names = [alias for alias in node.names if alias.name != "ReadResult"]
    if isinstance(node, ast.FunctionDef) and node.name == "test_every_admin_verb_on_the_composed_admin_api_leaves_no_byte":
        for child in ast.walk(node):
            if isinstance(child, ast.For):
                rows = [row for row in child.body if isinstance(row, ast.Assign)
                        and any(isinstance(target, ast.Attribute) and target.attr == "read_result" for target in row.targets)]
                if rows:
                    assert len(rows) == 1
                    assert isinstance(rows[0].value, ast.IfExp)
                    assert dump(rows[0].value) == dump(ast.parse('ReadResult(13, taw._release_rows()) if request.verb == "release.schemas" else ReadResult(7, ((("state", "ACKED"),),))', mode="eval").body)
                    child.body.remove(rows[0])
assert dump(h3_before) == dump(h3_after)
proof["h3_inverse_ast_all_other_code"] = "EXACT"

assert assignment(scope_before, "ALLOWED_IMPORT_ROOTS") == assignment(scope_after, "ALLOWED_IMPORT_ROOTS")
assert assignment(scope_before, "PHASE_2_PATHS") == assignment(scope_after, "PHASE_2_PATHS")
assert assignment(scope_before, "FORBIDDEN_METHOD_TEXTS") == assignment(scope_after, "FORBIDDEN_METHOD_TEXTS")
assert assignment(scope_before, "KNOWN_WRITE_PATHS") == assignment(scope_after, "KNOWN_WRITE_PATHS")
scope_old, scope_new = functions(scope_before), functions(scope_after)
changed_old = {name for name, value in scope_old.items() if scope_new.get(name) != value}
assert changed_old == {"test_the_market_table_is_exactly_the_documented_market_list", "allowed_import_roots_for_file"}
added = set(scope_new) - set(scope_old)
assert added == {"test_the_shared_funding_budget_grant_is_exactly_its_two_native_names", "test_the_shared_funding_budget_grant_refuses_every_other_import_form"}
proof["scope_original_functions_ast_held"] = len(scope_old) - 2
proof["global_roots_phase2_and_forbidden_guards"] = "EXACT"
proof["all_old_scope_negative_controls"] = "UNCHANGED_AST"
case_counts: dict[str, int] = {}
for node in scope_after.body:
    if isinstance(node, ast.FunctionDef) and node.name in added:
        assert len(node.decorator_list) == 1
        decorator = node.decorator_list[0]
        assert isinstance(decorator, ast.Call) and len(decorator.args) == 2
        assert isinstance(decorator.args[1], ast.List)
        case_counts[node.name] = len(decorator.args[1].elts)
positive = case_counts["test_the_shared_funding_budget_grant_is_exactly_its_two_native_names"]
negative = case_counts["test_the_shared_funding_budget_grant_refuses_every_other_import_form"]
assert (positive, negative) == (2, 7)
proof["new_import_cases"] = {"positive": positive, "negative": negative, "exact_path_only": True}
market_old, market_new = functions(market_before), functions(market_after)
assert {name for name, value in market_old.items() if market_new.get(name) != value} == {"test_the_public_surface_of_the_client_is_the_seven_reads_and_the_diagnostics"}
proof["market_original_functions_ast_held"] = len(market_old) - 1
proof["candidate_patches"] = {"remaining5": "7f21c96c1cae6a5351af3c396394c1f0dfb7adc6d3e8868e6903339bcea3ca24", "h3": "958502cb74c4ecd80a0ddc039391ee117d1548b1da964d95d1e0130c1509ab7d"}
proof["status"] = "GREEN_STATIC_ONLY_LINUX_PENDING"
output = AREA / "SOURCE_GUARD.json"
output.write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"output": str(output), "sha256": hashlib.sha256(output.read_bytes()).hexdigest(), "status": proof["status"]}))
