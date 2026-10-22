"""Independent doc-only cohort source/static review; stdlib and source bytes only."""
import ast
import copy
import hashlib
import json
from pathlib import Path

H = Path(__file__).resolve().parent
OLD = H.parent
ROOT = H.parents[4]
OUT = H / "source-static-independent-peer-r11-v1.json"
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
read = lambda p: json.loads(p.read_bytes())
dump = lambda n: ast.dump(n, include_attributes=False)
inv = lambda p: {q.relative_to(p).as_posix(): sha(q) for q in sorted(p.rglob("*")) if q.is_file()}
assert not OUT.exists()
packet_path = H / "source-static-packet.json"
assert sha(packet_path) == "e124b842adf77eb80f70d66917a91fad6822c1aa2abf175066f7c80444a3fc3e"
p = read(packet_path)
assert p["runtime_credit"]["new_source_functional_executions"] == 0
assert p["external_pins"]["current-adoption-doc-only-root-grant-v1.json"]["sha256"] == "d4c5cb065f5995fac040f86db13d1cabea14c2376caf750e805ccdfe0106fceb"
for record in [p["source"], p["test"], p["proof"], p["architecture_review"], p["evidence_manifest"],
    p["changed_source_statics"]["receipt"], p["changed_source_statics"]["raw_red_preserved"], *p["external_pins"].values()]:
    path = ROOT / record["path"]
    assert path.is_relative_to(ROOT) and sha(path) == record["sha256"] and path.stat().st_size == record["bytes"]
evidence = read(ROOT / p["evidence_manifest"]["path"])
assert len(evidence) == p["evidence_count"] == 52
for path, record in evidence.items():
    assert sha(H / path) == record["sha256"] and (H / path).stat().st_size == record["bytes"], path
relative = "src/trader_domain/brain_calibration_cohort.py"
test = "tests/unit/brain/test_calibration_cohort.py"
original_raw = (OLD / "source" / relative).read_bytes()
new_raw = (H / "source" / relative).read_bytes()
assert sha(OLD / "source" / relative) == "4b68cf9bbb6e94bb8338ead592ab479d2b474337ce5554a6fd44b10d7e529a1c"
assert sha(H / "source" / relative) == "69c9237f7f0c6721b86a4ed19845555f4b03e05ee56241c36df3216e6457f399"
assert (OLD / "source" / test).read_bytes() == (H / "source" / test).read_bytes()
assert sha(H / "source" / test) == "2d5f3186e9a4356de800424530aa2d911d975d3831d3975da6244cf4f866f177"
old_tree, new_tree = ast.parse(original_raw), ast.parse(new_raw)


def method(tree, class_name, name):
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == class_name)
    return next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == name)


def isdoc(node):
    return isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str)


norm_old, norm_new = copy.deepcopy(old_tree), copy.deepcopy(new_tree)
assert isdoc(norm_old.body[0]) and isdoc(norm_new.body[0])
del norm_old.body[0]
del norm_new.body[0]
for cls, name in (("_Group", "ambiguous"), ("CohortAudit", "sha256")):
    assert not isdoc(method(norm_old, cls, name).body[0])
    assert isdoc(method(norm_new, cls, name).body[0])
    del method(norm_new, cls, name).body[0]
assert dump(norm_old) == dump(norm_new)
all_docs_removed = copy.deepcopy(new_tree)
for node in ast.walk(all_docs_removed):
    if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.body and isdoc(node.body[0]):
        del node.body[0]
assert hashlib.sha256(dump(all_docs_removed).encode()).hexdigest() == read(H / "inverse-doc-only-proof.json")["nondoc_AST_sha256"]
text = new_raw.decode("utf-8")
lines = text.splitlines(keepends=True)
offsets = [0]
for line in lines:
    offsets.append(offsets[-1] + len(line))
edits = [(offsets[new_tree.body[0].lineno - 1] + new_tree.body[0].col_offset,
    offsets[new_tree.body[0].end_lineno - 1] + new_tree.body[0].end_col_offset,
    ast.get_source_segment(original_raw.decode("utf-8"), old_tree.body[0]))]
for cls, name in (("_Group", "ambiguous"), ("CohortAudit", "sha256")):
    doc = method(new_tree, cls, name).body[0]
    assert doc.lineno == doc.end_lineno
    edits.append((offsets[doc.lineno - 1], offsets[doc.end_lineno], ""))
restored = text
for start, end, replacement in sorted(edits, reverse=True):
    restored = restored[:start] + replacement + restored[end:]
assert restored.encode("utf-8") == original_raw
assert ast.dump(ast.parse(restored), include_attributes=True) == ast.dump(old_tree, include_attributes=True)
base = read(OLD / "base-pins.json")
assert len(base) == 27
closure = read(H / "preimages-and-closure.json")
assert len(closure["current_closure"]) == closure["base_paths"] == 27
assert {r["path"]: r["sha256"] for r in closure["current_closure"]} == base
source_pins = {**base, relative: sha(H / "source" / relative), test: sha(H / "source" / test)}
assert len(source_pins) == 29 and inv(H / "source") == source_pins
ast_count = 0
for row in closure["current_closure"]:
    path = row["path"]
    assert sha(ROOT / path) == sha(OLD / "source" / path) == sha(H / "source" / path) == row["sha256"]
    if "AST_sha256" in row:
        actual = ast.dump(ast.parse((ROOT / path).read_bytes()), include_attributes=True)
        assert hashlib.sha256(actual.encode()).hexdigest() == row["AST_sha256"]
        ast_count += 1
assert ast_count == 25
assert not (ROOT / relative).exists() and not (ROOT / test).exists()
imports = [n for n in ast.walk(new_tree) if isinstance(n, (ast.Import, ast.ImportFrom))]
project = sorted({n.module for n in imports if isinstance(n, ast.ImportFrom) and n.module.startswith("trader")})
assert project == ["trader_domain.brain_outputs", "trader_domain.brain_pack", "trader_domain.brain_records", "trader_domain.brain_scoring", "trader_domain.brain_targets", "trader_domain.brain_wire", "trader_domain.canonical_json"]
assert all(isinstance(n, ast.ImportFrom) for n in imports)
assert {n.module for n in imports} == {"collections", "dataclasses", "typing", "pydantic", *project}
base_assignment = next(n for n in new_tree.body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "_BASE" for t in n.targets))
assert ast.unparse(base_assignment.value) == "frozenset({'TIMING_UNQUALIFIED', 'CLI_MAJOR_UNQUALIFIED'})"
assert 'warnings="error"' in text and "def reduce_original_calibration_records(" in text
assert "verify_chain(lines)" in text and "cutoff compares recorded UTC only" in ast.get_docstring(new_tree).lower()
for forbidden in ("time.time", "monotonic_ns(", "fit_power(", "walk_forward(", "calibrate_cell(", "ScoreBook("):
    assert forbidden not in text
receipt = read(ROOT / p["changed_source_statics"]["receipt"]["path"])
assert receipt["source_before"] == receipt["source_after"] == source_pins
assert receipt["target"] == relative and receipt["source_files_in_closure"] == 29
assert receipt["image"] == "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
assert [r["label"] for r in receipt["results"]] == ["ruff-check", "ruff-format-check", "mypy-strict"]
assert all(row["exit"] == 0 for row in receipt["results"])
for row in receipt["results"]:
    for stream in ("stdout", "stderr"):
        path = H / "statics-run0002" / (row["label"] + "." + stream + ".txt")
        assert sha(path) == row[stream + "_sha256"] and path.stat().st_size == row[stream + "_bytes"]
    assert row["tool_command"][-1] == relative
    assert "none" == row["command"][row["command"].index("--network") + 1]
assert b"Success: no issues found in 1 source file" in (H / "statics-run0002/mypy-strict.stdout.txt").read_bytes()
runner = (H / "statics-run0002/run_inner.py").read_text()
assert 'shutil.copytree("/prototype", source)' in runner and "path.chmod(0o755 if path.is_dir() else 0o644)" in runner
assert 'assert sys.argv[1] in ("/opt/venv/bin/ruff", "/opt/venv/bin/mypy")' in runner
assert "import trader" not in runner and "import pytest" not in runner
assert inv(H / "source") == source_pins
result = {
    "status": "CLEAR_DOC_ONLY_SOURCE_STATIC_PREPARATION_PURE_L0_RECORDED_FACTS_NO_ACTUAL_GRANT",
    "packet_sha256": sha(packet_path), "source_sha256": sha(H / "source" / relative), "test_sha256": sha(H / "source" / test),
    "evidence_pins52_and_external7_recomputed": True, "base27_current_closed_copies_raw_exact": True,
    "base25_AST_including_locations_exact": True, "source29_inventory_exact": True,
    "independent_nondoc_whole_AST_exact": True, "inverse_raw_original4b68_and_location_AST_exact": True,
    "only_three_named_docstrings_change": True, "original_test_raw_exact": True,
    "source_review": "Read entire source; module remains a pure L0 deterministic recorded-journal/pack audit. Original verify_chain/head and stored UTC comparisons do not establish source truth or historical availability. Both unqualified flags remain unconditional on every observation. Imports remain only original L0 and stdlib/Pydantic. No package/phase opening or LE consumer is introduced.",
    "documentation_accuracy": "warnings=error precedes strict pack revalidation; native graphs remain owner-trusted, without arbitrary-object or allocation guarantees. sha256 is report hashing, without truth attestation.",
    "changed_source_static_raw_exits": {r["label"]: r["exit"] for r in receipt["results"]},
    "prior_static_RED_mode_evidence_preserved": True,
    "old74_or_causal_runtime_transfer_to_new_raw_hash": False, "new_functional_runs_or_imports_collection_scanners": 0,
    "actual_namespace_import_conftest_architecture_gate_not_exercised": True,
    "qualified_rows_effective_n_fit_scoring_calibration_LE_UTC_authority": False,
    "actual_adoption_grant_or_source_HF_SAME2_git_sync_edits": False,
    "findings": [], "helper_sha256": sha(Path(__file__)),
}
OUT.write_bytes((json.dumps(result, indent=2) + "\n").encode())
print(json.dumps({"path": str(OUT), "sha256": sha(OUT), "status": result["status"]}))
