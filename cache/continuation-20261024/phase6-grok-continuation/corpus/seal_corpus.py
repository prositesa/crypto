"""Seal corpus source/data only: no project import, test, provider call or credential read."""

import ast
import difflib
import hashlib
import json
import re
from collections import Counter
from pathlib import Path


OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[3]
WT = ROOT / ".claude/worktrees/kimi-p6-chatgpt"
LOADER = "tests/unit/brain/cli_fixtures.py"
CONFORMANCE = "tests/unit/brain/test_fixture_conformance.py"
README = "tests/fixtures/brain/README.md"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def parsed(relative, before=False):
    path = OUT / "before" / relative if before else WT / relative
    return ast.parse(path.read_text(encoding="utf-8"))


def assignment(tree, name):
    return next(
        node.value
        for node in tree.body
        if isinstance(node, ast.AnnAssign)
        and isinstance(node.target, ast.Name)
        and node.target.id == name
    )


def functions(tree):
    return {
        node.name: ast.dump(node, include_attributes=False)
        for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
    }


before_matrix = assignment(parsed(LOADER, True), "MATRIX")
after_matrix = assignment(parsed(LOADER), "MATRIX")
assert isinstance(before_matrix, ast.Dict)
assert isinstance(after_matrix, ast.Dict)
assert [ast.dump(key) for key in before_matrix.keys] == [ast.dump(key) for key in after_matrix.keys]
matrix = []
for old_key, old, new in zip(before_matrix.keys, before_matrix.values, after_matrix.values, strict=True):
    assert isinstance(old, ast.Tuple) and len(old.elts) == 4
    assert isinstance(new, ast.Tuple) and len(new.elts) == 5
    assert [ast.dump(node) for node in old.elts] == [ast.dump(node) for node in new.elts[:4]]
    matrix.append({"scenario": ast.literal_eval(old_key), "grok": ast.unparse(new.elts[4])})

old_json_pins = read_json(OUT / "old-fixture-pins.json")
assert len(old_json_pins) == 83
assert all(sha(WT / relative) == digest for relative, digest in old_json_pins.items())
new_json_pins = read_json(OUT / "generated27-pins.json")
assert len(new_json_pins) == 27
assert all(sha(WT / relative) == digest for relative, digest in new_json_pins.items())
new_paths = sorted((WT / "tests/fixtures/brain/grok_cli").glob("*.json"))
assert len(new_paths) == 27
cells = [read_json(path) for path in new_paths]
assert {cell["scenario"] for cell in cells} == (
    {f"S{number:02d}" for number in range(1, 27)} - {"S09"}
) | {"K01", "K02"}
assert all(cell["provider"] == "grok_cli" for cell in cells)
assert len({cell["scenario"] for cell in cells}) == len(cells)

# Read patterns as inert AST constants. Do not import the conformance module or execute its tests.
patterns_ast = assignment(parsed(CONFORMANCE), "FORBIDDEN_SHAPES")
assert isinstance(patterns_ast, ast.Dict)
patterns = {}
for key, value in zip(patterns_ast.keys, patterns_ast.values, strict=True):
    assert isinstance(value, ast.Call)
    assert isinstance(value.func, ast.Attribute) and value.func.attr == "compile"
    assert len(value.args) == 1 and not value.keywords
    patterns[ast.literal_eval(key)] = re.compile(ast.literal_eval(value.args[0]))
scanned = [*new_paths, WT / README]
hits = [
    {"path": str(path.relative_to(WT)).replace("\\", "/"), "shape": name}
    for path in scanned
    for name, pattern in patterns.items()
    if pattern.search(path.read_text(encoding="utf-8"))
]
assert not hits, hits

top_keys = {
    "scenario", "provider", "title", "provenance", "source", "derivation", "redactions",
    "input", "expect",
}
input_keys = {"kind", "now_utc", "exit_code", "signal", "stop", "model", "stdout_lines", "stderr_lines"}
expect_keys = {"reason", "detail_code", "quota_until_utc", "output_json"}
for cell in cells:
    assert set(cell) - {"not_applicable"} == top_keys
    assert set(cell["input"]) == input_keys
    assert set(cell["expect"]) == expect_keys
    assert cell["provenance"] in {"CAPTURED", "SYNTHETIC", "DOC"}
    assert len(cell["source"]) >= 10 and len(cell["derivation"]) >= 10
    assert all(isinstance(line, str) for stream in ("stdout_lines", "stderr_lines") for line in cell["input"][stream])
    if cell["provenance"] == "CAPTURED":
        match = re.fullmatch(
            r"\.cache/brain-design/captures/grok/([^/]+) \(sha256 ([0-9a-f]{16})\.\.\., captured 2026-10-(15|24)\)",
            cell["source"],
        )
        assert match, cell["scenario"]
        assert sha(ROOT / ".cache/brain-design/captures/grok" / match[1]).startswith(match[2])

by_scenario = {cell["scenario"]: cell for cell in cells}
assert by_scenario["S01"]["provenance"] == by_scenario["S02"]["provenance"] == "CAPTURED"
assert by_scenario["S11"]["provenance"] == "CAPTURED"
assert by_scenario["S02"]["expect"] == {
    "reason": None, "detail_code": None, "quota_until_utc": None,
    "output_json": '{"ok":false,"n":0}',
}
for scenario in ("S10", "S13", "S14", "S15", "S17", "S26"):
    assert by_scenario[scenario]["provenance"] == "SYNTHETIC"
    assert by_scenario[scenario]["expect"]["reason"] == "PROV.CLI_ERROR"
    assert by_scenario[scenario]["expect"]["quota_until_utc"] is None
assert by_scenario["S25"]["input"]["kind"] == "not_applicable"
assert "does not assert" in by_scenario["S25"]["not_applicable"]

changed_defs = {}
for relative in (LOADER, CONFORMANCE):
    before_defs = functions(parsed(relative, True))
    after_defs = functions(parsed(relative))
    assert set(before_defs) == set(after_defs)
    changed_defs[relative] = [name for name in before_defs if before_defs[name] != after_defs[name]]
assert changed_defs[LOADER] == ["expected_reason"]
assert set(changed_defs[CONFORMANCE]) == {
    "test_the_corpus_has_one_file_per_cell_and_nothing_else",
    "test_the_readme_names_the_cache_source_and_the_rules",
}

parser_pins = read_json(OUT.parent / "parser/after-pins.json")
assert all(sha(WT / relative) == digest for relative, digest in parser_pins.items())
owned = [LOADER, CONFORMANCE, README, *(str(path.relative_to(WT)).replace("\\", "/") for path in new_paths)]
after_pins = {relative: sha(WT / relative) for relative in owned}
(OUT / "after-pins.json").write_text(json.dumps(after_pins, indent=2) + "\n", encoding="utf-8")
patch = []
for relative in (LOADER, CONFORMANCE, README):
    patch.extend(difflib.unified_diff(
        (OUT / "before" / relative).read_text(encoding="utf-8").splitlines(keepends=True),
        (WT / relative).read_text(encoding="utf-8").splitlines(keepends=True),
        fromfile="before/" + relative, tofile="after/" + relative,
    ))
for path in new_paths:
    relative = str(path.relative_to(WT)).replace("\\", "/")
    patch.extend(difflib.unified_diff([], path.read_text(encoding="utf-8").splitlines(keepends=True),
                                      fromfile="/dev/null", tofile="after/" + relative))
(OUT / "owned-corpus.patch").write_text("".join(patch), encoding="utf-8")

receipt = {
    "status": "CORPUS_27_SOURCE_READY_S09_ACTUAL_B6_BRIDGE_OPEN",
    "scope": owned,
    "before_pins": read_json(OUT / "before-pins.json"),
    "after_pins_path": str(OUT / "after-pins.json"),
    "old_fixture_files": 83,
    "old_fixture_bytes_exact": True,
    "old_matrix_titles_and_three_provider_columns_ast_exact": True,
    "new_grok_matrix_column": matrix,
    "new_fixture_files": 27,
    "provenance_counts": dict(Counter(cell["provenance"] for cell in cells)),
    "captured_scenarios": sorted(cell["scenario"] for cell in cells if cell["provenance"] == "CAPTURED"),
    "all_capture_digest_references_resolve": True,
    "inert_json_key_and_redaction_shape_audit": "PASS",
    "changed_existing_top_level_definitions": changed_defs,
    "parser_three_frozen_pins_unchanged": True,
    "static": {"format": "PASS", "ruff": "PASS", "mypy_strict": "PASS_2_FILES"},
    "expected_total_corpus_files": 111,
    "actual_total_corpus_files": len(list((WT / "tests/fixtures/brain").glob("*/*.json"))),
    "missing_cell": {
        "provider": "grok_cli", "scenario": "S09", "matrix_reason": "PROV.LOCKDOWN_VIOLATION",
        "reason": "No captured tool event and no actual B6 watcher-to-classifier bridge implemented yet.",
        "not_applicable_or_success": False,
        "completeness_assertion_preserved_as_required": True,
        "owner_of_product_bridge_proposal": "/root/handoff_audit",
    },
    "full_corpus_acceptance": False,
    "native_or_pytest_runs": 0,
    "provider_or_auth_calls": 0,
    "git_or_staging_operations": 0,
    "new_test_or_native_credit": 0,
}
assert receipt["actual_total_corpus_files"] == 110
(OUT / "source-ready.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"status": receipt["status"], "old83_exact": True, "new27": 27,
                  "missing": "S09", "receipt_sha256": sha(OUT / "source-ready.json")}, indent=2))
