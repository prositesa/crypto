"""Read saved residual artifacts and Python AST only; never import/run project code."""

import ast
from collections import Counter, defaultdict
import hashlib
import json
import os
from pathlib import Path
import re
import traceback
import zipfile

ROOT = Path("C:/Users/NSDAA/CRYPTO")
CACHE = ROOT / ".cache/continuation-20261024"
HERE = CACHE / "gate-closure-180"
ARCHIVE = CACHE / "linux-archives/P4-RESIDUAL-CLOSURE"
SOURCE = ARCHIVE / "source"
RUN = ARCHIVE / "P4-RESIDUAL-CLOSURE-FOCUSED"
HEAD = "0431127aa1b6b7889d03898bb63f9b39ac77c50a"
VENUE = "tests/architecture/test_venue_static.py"
SCOPE = "tests/unit/ctl/test_market_scope.py"
GOLDEN = "tests/unit/risk/test_r10_record_golden.py"


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def digest(value):
    return sha(json.dumps(value, sort_keys=True, separators=(",", ":")).encode("ascii"))


def assignments(tree):
    result = {}
    for node in tree.body:
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            result[node.target.id] = node.value
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    result[target.id] = node.value
    return result


def literal(node, env):
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.Name):
        return literal(env[node.id], env)
    if isinstance(node, (ast.Set, ast.Tuple, ast.List)):
        values = []
        for item in node.elts:
            if isinstance(item, ast.Starred):
                values.extend(literal(item.value, env))
            else:
                values.append(literal(item, env))
        return values
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in {"frozenset", "set", "tuple", "list"} and len(node.args) == 1:
        return literal(node.args[0], env)
    raise ValueError("Unsupported static literal: " + ast.dump(node))


def sequence_count(node, env):
    if isinstance(node, ast.Name):
        return sequence_count(env[node.id], env)
    if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
        return sum(sequence_count(item.value, env) if isinstance(item, ast.Starred) else 1 for item in node.elts)
    if isinstance(node, ast.ListComp) and len(node.generators) == 1 and not node.generators[0].ifs:
        return sequence_count(node.generators[0].iter, env)
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in {"sorted", "list", "tuple"}:
        return sequence_count(node.args[0], env)
    raise ValueError("Parametrization is not a supported static sequence: " + ast.dump(node))


def function_cases(function, env):
    count = 1
    dimensions = []
    for decorator in function.decorator_list:
        if isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute) and decorator.func.attr == "parametrize":
            size = sequence_count(decorator.args[1], env)
            dimensions.append(size)
            count *= size
    return count, dimensions


def inventory(pruned):
    result = {}
    def fail(error):
        raise error
    for directory, folders, files in os.walk(SOURCE, topdown=True, onerror=fail):
        folders[:] = sorted(set(folders) - set(pruned))
        for name in sorted(files):
            path = Path(directory) / name
            if path.is_symlink() or not path.is_file():
                raise ValueError("Nonregular source input")
            result[path.relative_to(SOURCE).as_posix()] = sha(path.read_bytes())
    return result


def assert_dumps(function):
    return [ast.dump(node, include_attributes=False) for node in ast.walk(function) if isinstance(node, ast.Assert)]


class OldScopeGrantName(ast.NodeTransformer):
    def visit_Call(self, node):
        self.generic_visit(node)
        if isinstance(node.func, ast.Name) and node.func.id == "apply_grants" and len(node.args) >= 2 and isinstance(node.args[1], ast.Name) and node.args[1].id == "BYBIT_STREAM_GRANTS":
            node.args[1].id = "PUBLIC_ADAPTER_STREAM_GRANTS"
        return node


def audit(report):
    evidence = [ARCHIVE / "manifest.json", ARCHIVE / "source.zip", RUN / "result.json", RUN / "selection.json", RUN / "process.json", RUN / "run.log", HERE / "causal-matrix.json", HERE / "selection-nodes.json", HERE / "glossary-selection-nodes.json", HERE / "glossary/independent-union-review.json", HERE / "record-golden/independent-review.json"]
    pins_before = {str(path): sha(path.read_bytes()) for path in evidence}
    matrix = read(HERE / "causal-matrix.json")
    old_raw = {path: sha(Path(path).read_bytes()) for path in matrix["raw_paths_sha256_before"]}
    assert old_raw == matrix["raw_paths_sha256_before"]
    manifest = read(ARCHIVE / "manifest.json")
    wrapper, selection, process = [read(RUN / (name + ".json")) for name in ("result", "selection", "process")]
    old, glossary = [read(HERE / name) for name in ("selection-nodes.json", "glossary-selection-nodes.json")]
    assert manifest["head"] == wrapper["head"] == selection["head"] == process["head"] == HEAD
    assert len(manifest["files"]) == wrapper["files"] == 1257
    assert len(old) == len(set(old)) == 126 and len(glossary) == len(set(glossary)) == 122
    selected = selection["selected"]
    assert len(selected) == len(set(selected)) == 146
    assert set(selection["old_unique_failures_covered"]) == set(old)
    assert len(selection["old_unique_failures_covered"]) == 126
    assert set(glossary) <= set(selected)
    assert process["command"][9:] == selected
    assert process["command"][2] == str(SOURCE / "scripts/linux_gate.py")
    assert process["command"][3:9] == ["pytest", "--leg", "B", "--label", "P4-RESIDUAL-CLOSURE-FOCUSED", "--"]
    trees = {}
    for node in selected:
        file = node.split("::", 1)[0]
        trees.setdefault(file, ast.parse((SOURCE / file).read_bytes()))
    grouped = defaultdict(list)
    expanded = Counter()
    expansion_rows = []
    for selector in selected:
        file, name = selector.split("::", 1)
        base = name.split("[", 1)[0]
        grouped[file + "::" + base].append(selector)
        function = next(node for node in trees[file].body if isinstance(node, ast.FunctionDef) and node.name == base)
        if "[" in name:
            # Exact parameterized old IDs select one case; resolving the imported
            # registry would require unnecessary project imports. Native exit0
            # independently proves this exact requested ID existed.
            assert any(isinstance(item, ast.Call) and isinstance(item.func, ast.Attribute) and item.func.attr == "parametrize" for item in function.decorator_list), selector
            count, dimensions = 1, ["explicit-one-case-selector"]
        else:
            count, dimensions = function_cases(function, assignments(trees[file]))
        expanded[file] += count
        if file in {VENUE, SCOPE, GOLDEN}:
            expansion_rows.append({"selector": selector, "static_cases": count, "full_function_dimensions": dimensions})
    overlaps = [base for base, nodes in grouped.items() if len(nodes) > 1 and base in nodes]
    assert not overlaps
    missing = [node for node in old if node not in selected and node.split("[", 1)[0] not in selected]
    assert not missing
    assert sum(expanded.values()) == selection["expected_distinct_cases"] == 234
    assert expanded[VENUE] == 84 and expanded[SCOPE] == 23 and expanded[GOLDEN] == 5
    assert sum(value for name, value in expanded.items() if name not in {VENUE, SCOPE, GOLDEN}) == 122
    log = (RUN / "run.log").read_text(encoding="utf-8")
    native_lines = [line.removeprefix("LINUX-GATE-RESULT ") for line in log.splitlines() if line.startswith("LINUX-GATE-RESULT ")]
    assert len(native_lines) == 1
    native = json.loads(native_lines[0])
    assert native["machine"] == "x86_64" and native["python"] == "3.14.8"
    assert native["steps"]["snapshot"]["files"] == 1257 and native["steps"]["snapshot"]["skipped"] == 0
    assert all(step["exit"] == 0 for step in native["steps"].values())
    gate = native["steps"]["pytest-B"]["report"]
    assert gate == wrapper["native_report"] == {"exit_status": 0, "outcomes": {"passed": 234}, "deselected": 0, "failures": [], "skips": {}}
    assert wrapper["exit"] == 0 and wrapper["source_unchanged"] is True and wrapper["exact_counts"] is True
    assert sha((RUN / "run.log").read_bytes()) == wrapper["log_sha256"]
    assert re.search(r"^234 passed in 29\.94s$", log, re.M)
    native_commands = [line for line in log.splitlines() if line.startswith("===== pytest-B:")]
    assert len(native_commands) == 1 and native_commands[0].endswith(" ".join(selected))
    gate_ast = ast.parse((SOURCE / "scripts/linux_gate.py").read_bytes())
    gate_env = assignments(gate_ast)
    pruned = set(literal(gate_env["PRUNED_DIRECTORIES"], gate_env))
    before = inventory(pruned)
    assert before == manifest["files"]
    assert sha((ARCHIVE / "source.zip").read_bytes()) == manifest["archive_sha256"]
    with zipfile.ZipFile(ARCHIVE / "source.zip") as archive:
        archived = {item.filename: sha(archive.read(item)) for item in archive.infolist() if not item.is_dir()}
        assert len(archived) == 1257 and archived == manifest["files"]
        archive_comment = archive.comment.decode("ascii")
        assert archive_comment == HEAD
    prior = read(CACHE / "linux-archives/P4-H4-ASSEMBLED/manifest.json")
    production = {name: value for name, value in manifest["files"].items() if name.startswith("src/")}
    assert production == {name: value for name, value in prior["files"].items() if name.startswith("src/")}
    assert manifest["files"]["docs/GLOSSARY.md"] == "1a7e75acebd49be1786a0d7e0e694e41bdf5fa4ed749772fc62f62725dba40e8"
    assert manifest["files"][GOLDEN] == "bb2b0b706919297226fadf50866c51a54cbac371a603799d313fce522474bae8"
    assert manifest["files"]["tests/fixtures/risk/r10-approved-check-v1.json"] == "34ed528f803e08d1fd8a6e9f12e24bdcb2d567d35dcfda3dd8c65a80b0aa89cc"
    assert manifest["files"]["tests/fixtures/risk/r10-approved-check-v2.json"] == "46e57203392f854ee0a9fecec241f3a376ab040d15500190f4803d39581634ec"
    for name in ("tests/architecture/rules/scope.py", "tests/architecture/rules/scope_mv.py"):
        assert manifest["files"][name] == prior["files"][name]
    old_source = CACHE / "linux-archives/P4-INTEGRATED-COUNT/source"
    preserved = {}
    for file, names in ((VENUE, ["test_every_binary_branch_over_the_segments_is_listed_and_guarded", "test_every_listed_branch_still_exists_so_that_no_row_can_hide_a_new_one"]), (SCOPE, ["test_the_two_stream_hosts_are_written_once_each_and_in_one_file", "test_no_other_module_of_src_holds_a_stream_host_or_a_rest_host_of_the_market_group"])):
        old_tree = ast.parse((old_source / file).read_bytes())
        for name in names:
            original = next(node for node in old_tree.body if isinstance(node, ast.FunctionDef) and node.name == name)
            current = next(node for node in trees[file].body if isinstance(node, ast.FunctionDef) and node.name == name)
            expected_assertions = assert_dumps(OldScopeGrantName().visit(original) if file == SCOPE else original)
            actual_assertions = assert_dumps(current)
            assert all(item in actual_assertions for item in expected_assertions), name
            preserved[name] = {"old_assertions_preserved": len(expected_assertions), "new_assertions": len(actual_assertions)}
    clusters = {}
    for key, values in matrix["clusters"].items():
        nodes = [item["id"] for item in values]
        assert all(node in old for node in nodes)
        clusters[key] = {"old_failed_unique_nodes": len(nodes), "missing": [node for node in nodes if node not in selected and node.split("[", 1)[0] not in selected], "native_focus_passed": True}
    assert sum(row["old_failed_unique_nodes"] for row in clusters.values()) == 126
    after = inventory(pruned)
    assert after == before
    assert {str(path): sha(path.read_bytes()) for path in evidence} == pins_before
    assert {path: sha(Path(path).read_bytes()) for path in old_raw} == old_raw
    report.update(
        status="CLOSED_INDEPENDENT_FOCUSED_NATIVE234_GREEN_NO_PHASE_ACCEPTANCE",
        source={"head": HEAD, "files": 1257, "full_manifest_hashes_match_before_after_audit": True, "full_zip_inputs_match_manifest": True, "zip_commit_comment": archive_comment, "inventory_digest": digest(before), "production_files_unchanged_from_preclosure_b909": len(production)},
        selection={"actual_targets": 146, "previous_147_estimate_corrected": True, "old_unique_nodes_covered": 126, "glossary_exact_targets": 122, "expanded_native_cases": 234, "static_expansion_by_file": dict(expanded), "new_arch_scope_golden_expansion": expansion_rows, "missing_old_nodes": missing, "duplicate_selectors": [], "overlapping_generic_and_parameter_selectors": overlaps, "process_and_native_command_match_selection": True},
        native={"python": native["python"], "machine": native["machine"], "report": gate, "pytest_summary_seconds": 29.94, "gate_step_seconds": native["steps"]["pytest-B"]["seconds"], "raw_log_sha256": wrapper["log_sha256"]},
        four_causes=clusters,
        oracle_preservation={"old_real_tree_assertions": preserved, "scope_grants_bytes_unchanged": True, "glossary_exact_independently_reviewed_union": True, "golden_exact_independently_reviewed_v1_v2_and_test_pins": True, "golden5_cases_in_current_native_selection": True},
        evidence_pins=pins_before,
        historical_red_artifacts_preserved=old_raw,
        source_and_raw_unchanged_during_audit=True,
        limitations=["Focused leg B closure is not a new full gate or phase acceptance.", "Ordinary native gate records aggregate outcomes and exact selection/command, not per-case JUnit or module __file__ origins. No stronger runtime identity claim is invented.", "No duplicate execution is established by exact unique nonoverlapping selector arguments, independent static expansion234 and native234 total; no per-case outcome inventory was emitted.", "Full immutable input/ZIP pins are independently verified now against the prelaunch external manifest; the original wrapper additionally records its before/after run invariance."],
    )


def main():
    report = {"schema": "residual-native-independent-review-v1", "tests_started": 0, "project_imports": 0, "Docker_calls": 0, "mutant_executions": 0, "phase_acceptance": False}
    output = HERE / "native-independent-review.json"
    previous = output.read_bytes() if output.exists() else None
    if previous is not None:
        prior = json.loads(previous)
        if prior["status"] != "INDEPENDENT_REVIEW_NOT_CLOSED":
            raise ValueError("Never overwrite a completed independent review")
        report["prior_parser_attempt_preserved"] = {"sha256": sha(previous), "raw_utf8": previous.decode("utf-8")}
    try:
        audit(report)
    except BaseException as error:
        report.update(status="INDEPENDENT_REVIEW_NOT_CLOSED", error=repr(error), traceback=traceback.format_exc())
    with output.open("wb" if previous is not None else "xb") as handle:
        handle.write((json.dumps(report, indent=2, sort_keys=True) + "\n").encode("utf-8"))
    print(json.dumps({"status": report["status"], "receipt": str(output), "sha256": sha(output.read_bytes())}))
    return 0 if report["status"].startswith("CLOSED_") else 1


if __name__ == "__main__":
    raise SystemExit(main())
