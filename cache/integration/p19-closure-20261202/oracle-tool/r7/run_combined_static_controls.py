"""AST-only qualification-tool controls; imports no product module and runs no product test.

The public guard snapshots parse source strings only. Their existing selfchecks and these
literal control cases exercise the static tool itself, including the real P19 source input.
This is Windows tooling validation, not Linux, product, native or phase qualification.
"""

import ast
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = Path("C:/Users/NSDAA/.codex/worktrees/phase19-closure/CRYPTO")
LIVE = Path("C:/Users/NSDAA/CRYPTO/_wf/claude-85437152/self_oracle_guard.py")
P12 = Path("C:/Users/NSDAA/.codex/worktrees/e4de/CRYPTO/.cache/p12-guard-candidate/self_oracle_guard.py")
P11_CONTROLS = Path("C:/Users/NSDAA/CRYPTO/.cache/integration/p11-resume-20261201/oracle-tool/test_p11_oracle_tool.py")
MODULE_CACHE = json.loads((Path(__file__).resolve().parent / "actual-sources.json").read_text(encoding="utf-8"))


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def load_guard(name):
    path = HERE / name
    raw = path.read_bytes()
    tree = ast.parse(raw.decode("utf-8"), filename=str(path))
    # Public orchestration tool only. Its product examples remain unevaluated source strings.
    namespace = {"__name__": "isolated_ast_oracle_tool", "__file__": str(path)}
    exec(compile(tree, str(path), "exec"), namespace)
    return raw, tree, namespace


def source_reader(module):
    if module in MODULE_CACHE:
        return MODULE_CACHE[module]
    parts = module.split(".")
    if not all(part.isidentifier() for part in parts):
        return None
    paths = [REPO / "src" / Path(*parts), REPO / Path(*parts)]
    for path in paths:
        for candidate in (path.with_suffix(".py"), path / "__init__.py"):
            if candidate.is_file():
                MODULE_CACHE[module] = candidate.read_text(encoding="utf-8")
                return MODULE_CACHE[module]
    return None


def main():
    source_raw, _source_tree, source = load_guard("../source.py")
    parent_raw, parent_tree, parent = load_guard("combined-parent.py")
    child_raw, child_tree, child = load_guard("combined-candidate.py")
    assert digest(source_raw) == "cb734ec1169c731463cdf291c58d0fce4ca9cee0738e442a89beaabbe290f41b"
    assert digest(parent_raw) == "d6ddfc613b71c128fd36a7df1ddecab65c77757d075466683721ccf3f26f13b2"
    _old_raw, _old_tree, vulnerable = load_guard("vulnerable-child.py")
    _r2_raw, _r2_tree, prior_r2 = load_guard("prior-r2.py")
    _r3_raw, _r3_tree, prior_r3 = load_guard("prior-r3.py")
    _r4_raw, _r4_tree, prior_r4 = load_guard("prior-r4.py")
    _r6_raw, _r6_tree, prior_r6 = load_guard("prior-r6.py")
    results = []
    for case in json.loads((HERE / "controls.json").read_text(encoding="utf-8")):
        kwargs = {"read_module": case["modules"].get}
        before = parent["findings"](case["test_source"], case["name"], **kwargs)
        after = child["findings"](case["test_source"], case["name"], **kwargs)
        passed = bool(before) == case["expected_parent_red"] and bool(after) == case["expected_candidate_red"]
        old = vulnerable["findings"](case["test_source"], case["name"], **kwargs) if "expected_vulnerable_red" in case else None
        passed = passed and (old is None or bool(old) == case["expected_vulnerable_red"])
        r2_old = prior_r2["findings"](case["test_source"], case["name"], **kwargs) if "expected_r2_red" in case else None
        passed = passed and (r2_old is None or bool(r2_old) == case["expected_r2_red"])
        r3_old = prior_r3["findings"](case["test_source"], case["name"], **kwargs) if "expected_r3_red" in case else None
        passed = passed and (r3_old is None or bool(r3_old) == case["expected_r3_red"])
        r4_old = prior_r4["findings"](case["test_source"], case["name"], **kwargs) if "expected_r4_red" in case else None
        passed = passed and (r4_old is None or bool(r4_old) == case["expected_r4_red"])
        r6_old = prior_r6["findings"](case["test_source"], case["name"], **kwargs) if "expected_r6_red" in case else None
        passed = passed and (r6_old is None or bool(r6_old) == case["expected_r6_red"])
        results.append({"prior_r6": r6_old, "prior_r4": r4_old, "prior_r3": r3_old, "name": case["name"], "parent": before, "vulnerable_child": old, "prior_r2": r2_old, "candidate": after, "passed": passed})
    before_nodes = {node.name: ast.dump(node, include_attributes=False) for node in ast.walk(parent_tree) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}
    after_nodes = {node.name: ast.dump(node, include_attributes=False) for node in ast.walk(child_tree) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}
    unchanged = {name: before_nodes[name] == after_nodes.get(name) for name in before_nodes if name not in {"findings", "key"}}
    assert all(unchanged.values()), [name for name, equal in unchanged.items() if not equal]
    def selfcheck_outcome(namespace):
        try:
            return {"state": "PASS", "count": namespace["selfcheck"]()}
        except AssertionError as error:
            return {"state": "RED", "error": repr(error.args)}

    old_count = selfcheck_outcome(source)
    parent_count = selfcheck_outcome(parent)
    child_count = selfcheck_outcome(child)
    assert parent_count == child_count
    # Reuse the exact already reviewed literal P11 controls without importing pytest or tests.
    p11_values = {}
    for node in ast.parse(P11_CONTROLS.read_text(encoding="utf-8")).body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name) and node.targets[0].id in {"MODULES", "PREFIX", "CASES"}:
            p11_values[node.targets[0].id] = ast.literal_eval(node.value)
    p11_results = []
    for name, text, _old_historical_scope, expected in p11_values["CASES"]:
        kwargs = {"read_module": p11_values["MODULES"].get}
        before = parent["findings"](p11_values["PREFIX"] + text, name, **kwargs)
        after = child["findings"](p11_values["PREFIX"] + text, name, **kwargs)
        p11_results.append({"name": name, "expected_red": expected, "parent": before, "candidate": after, "passed": bool(before) == bool(after) == expected})
    test_path = REPO / "tests/unit/sys/power/test_power_start.py"
    test_raw = (HERE / "actual-test.py.txt").read_bytes()
    actual_source = test_raw.decode("utf-8")
    actual_before = source["findings"](actual_source, "tests/unit/sys/power/test_power_start.py", read_module=source_reader)
    actual_parent = parent["findings"](actual_source, "tests/unit/sys/power/test_power_start.py", read_module=source_reader)
    actual_child = child["findings"](actual_source, "tests/unit/sys/power/test_power_start.py", read_module=source_reader)
    power_path = REPO / "src/trader/sys/power/power_start.py"
    actual = {
        "test_path": str(test_path), "test_sha256": digest(test_raw),
        "producer_path": str(power_path), "producer_sha256": digest(MODULE_CACHE["trader.sys.power.power_start"].encode("utf-8")),
        "original": actual_before, "parent": actual_parent, "candidate": actual_child,
        "passed": len(actual_before) == len(actual_parent) == 1 and "STOP_REASONS" in actual_parent[0] and actual_child == [],
    }
    (HERE / "actual-sources.json").write_text(json.dumps(MODULE_CACHE, indent=2) + "\n", encoding="utf-8", newline="\n")
    (HERE / "actual-test.py.txt").write_bytes(test_raw)
    output = {
        "scope": "STATIC_TOOL_AST_ONLY_NOT_PRODUCT_OR_PHASE_QUALIFICATION",
        "original_sha256": digest(source_raw), "parent_sha256": digest(parent_raw), "candidate_sha256": digest(child_raw),
        "original_internal_controls": old_count, "parent_internal_controls": parent_count, "candidate_internal_controls": child_count,
        "unchanged_existing_functions": unchanged, "literal_controls": results,
        "unchanged_p11_literal_controls": p11_results, "actual_source_reproduction": actual,
        "live_original_unchanged": digest(LIVE.read_bytes()) == digest(source_raw),
        "p12_parent_snapshot_frozen": digest(parent_raw) == "d6ddfc613b71c128fd36a7df1ddecab65c77757d075466683721ccf3f26f13b2",
        "delta_static_passed": all(row["passed"] for row in results + p11_results) and actual["passed"],
        "inherited_parent_selfcheck_red": parent_count["state"] == "RED",
        "linux_controls": "UNRUN", "product_tests": "UNRUN", "official_adoption": "UNAPPLIED",
    }
    (HERE / "combined-static-results.json").write_text(json.dumps(output, indent=2) + "\n", encoding="utf-8", newline="\n")
    print("STATIC_TOOL_CONTROLS", sum(row["passed"] for row in results), "/", len(results))
    print("EXISTING_SELFCHECKS", old_count, parent_count, child_count)
    print("UNCHANGED_P11_LITERAL_CONTROLS", sum(row["passed"] for row in p11_results), "/", len(p11_results))
    print("ACTUAL_SOURCE_REPRODUCTION", actual)
    print("CANDIDATE_SHA256", digest(child_raw))
    if not output["delta_static_passed"]:
        print("FAILED", [row for row in results if not row["passed"]])
        raise SystemExit(1)


if __name__ == "__main__":
    main()
