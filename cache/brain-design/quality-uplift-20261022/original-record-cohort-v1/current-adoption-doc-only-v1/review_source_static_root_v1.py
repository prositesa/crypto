"""Review a prospective pure L0 doc-only transfer; no source adoption or tests."""
import ast
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
assert ROOT.name == "CRYPTO"
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
load = lambda p: json.loads(p.read_bytes())
packet_path = HERE / "source-static-packet.json"
assert sha(packet_path) == "e124b842adf77eb80f70d66917a91fad6822c1aa2abf175066f7c80444a3fc3e"
packet = load(packet_path)
for record in list(packet["external_pins"].values()) + [packet["source"], packet["test"], packet["proof"],
        packet["architecture_review"], packet["evidence_manifest"], packet["changed_source_statics"]["receipt"],
        packet["changed_source_statics"]["raw_red_preserved"]]:
    path = ROOT / record["path"]
    assert sha(path) == record["sha256"] and path.stat().st_size == record["bytes"]
evidence = load(ROOT / packet["evidence_manifest"]["path"])
assert len(evidence) == packet["evidence_count"] == 52
for name, record in evidence.items():
    path = HERE / name
    assert sha(path) == record["sha256"] and path.stat().st_size == record["bytes"]
base = load(HERE.parent / "base-pins.json")
assert len(base) == 27
for name, digest in base.items():
    assert sha(ROOT / name) == sha(HERE.parent / "source" / name) == sha(HERE / "source" / name) == digest
source_rel, test_rel = packet["prospective_actual_paths_only"]
assert source_rel == "src/trader_domain/brain_calibration_cohort.py" and test_rel == "tests/unit/brain/test_calibration_cohort.py"
assert not (ROOT / source_rel).exists() and not (ROOT / test_rel).exists()
expected = base | {source_rel: packet["source"]["sha256"], test_rel: packet["test"]["sha256"]}
assert len(expected) == 29
assert {p.relative_to(HERE / "source").as_posix(): sha(p) for p in (HERE / "source").rglob("*") if p.is_file()} == expected
old_source = HERE.parent / "source" / source_rel
new_source = HERE / "source" / source_rel
old_raw, new_raw = old_source.read_bytes(), new_source.read_bytes()
assert sha(old_source) == "4b68cf9bbb6e94bb8338ead592ab479d2b474337ce5554a6fd44b10d7e529a1c"
assert sha(new_source) == "69c9237f7f0c6721b86a4ed19845555f4b03e05ee56241c36df3216e6457f399"
assert sha(HERE / "source" / test_rel) == sha(HERE.parent / "source" / test_rel) == "2d5f3186e9a4356de800424530aa2d911d975d3831d3975da6244cf4f866f177"
old_tree, new_tree = ast.parse(old_raw), ast.parse(new_raw)


def method(tree, owner, name):
    cls = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == owner)
    return next(node for node in cls.body if isinstance(node, ast.FunctionDef) and node.name == name)


def doc_node(owner):
    node = owner.body[0]
    return node if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant) and type(node.value.value) is str else None


lines = new_raw.splitlines(keepends=True)
old_lines = old_raw.splitlines(keepends=True)
edits = []
old_doc, new_doc = doc_node(old_tree), doc_node(new_tree)
assert old_doc and new_doc
edits.append((sum(map(len, lines[:new_doc.lineno-1])), sum(map(len, lines[:new_doc.end_lineno])),
              b"".join(old_lines[old_doc.lineno-1:old_doc.end_lineno])))
for owner, name in (("_Group", "ambiguous"), ("CohortAudit", "sha256")):
    assert doc_node(method(old_tree, owner, name)) is None
    doc = doc_node(method(new_tree, owner, name))
    assert doc is not None
    edits.append((sum(map(len, lines[:doc.lineno-1])), sum(map(len, lines[:doc.end_lineno])), b""))
inverse = new_raw
for start, end, replacement in sorted(edits, reverse=True):
    inverse = inverse[:start] + replacement + inverse[end:]
assert inverse == old_raw
assert ast.dump(ast.parse(inverse), include_attributes=True) == ast.dump(old_tree, include_attributes=True)
header = ast.get_docstring(new_tree)
assert header and 'warnings="error"' in header and "TIMING_UNQUALIFIED" in header and "CLI_MAJOR_UNQUALIFIED" in header
statics = load(ROOT / packet["changed_source_statics"]["receipt"]["path"])
assert statics["image"] == "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
assert [(row["label"], row["exit"]) for row in statics["results"]] == [
    ("ruff-check", 0), ("ruff-format-check", 0), ("mypy-strict", 0)]
assert "--strict" in statics["results"][-1]["tool_command"]
assert statics["target"] == source_rel
out = HERE / "source-static-completed-root-review-v1.json"
assert not out.exists()
report = {"status": "ROOT_DOC_ONLY_COHORT_SOURCE_STATIC_REVIEW_CLOSED_ACTUAL_SCOPE_NOT_YET_CLAIMED",
    "packet_sha256": sha(packet_path), "all52_evidence_external_basis_raw_exact": True,
    "current27_closed27_new27_raw_exact": True,
    "whole_original_raw_and_location_AST_reconstructed_by_exact3_named_docs": True,
    "old_test_raw_exact": True, "new_source_sha256": sha(new_source),
    "changed_source_Linux_Ruff_format_strict_three_zero": True,
    "old_Windows_executable_bind_RED_preserved_source_unchanged": True,
    "prospective_actual_paths": [source_rel, test_rel],
    "scope_judgment": "Pure L0 submitted-record chain/head/join/conflict/coverage audit is bounded SAME R11 evidence groundwork. Domain package is active; this adds no trader.learn/agent package opening or operational LE/ScoreBook/Autopsy/lesson/promotion owner. Existing recorded UTC parameters remain unqualified supplied facts.",
    "limits": packet["limitations"], "new_hash_functional_credit": 0,
    "old74_raw_credit_transferred_to_new_hash": False, "actual_adoption_or_runtime_grant": False,
    "next": "Different source/static peer; root may then publish an exact2 actual claim in existing HANDOFF before adoption. Fresh normal actual module plus relevant architecture validation and original whole gate remain mandatory before bounded acceptance."}
out.write_bytes((json.dumps(report, indent=2) + "\n").encode())
print(json.dumps({"path": str(out), "sha256": sha(out), "actual_granted": False, "functional_credit_new_hash": 0}))
