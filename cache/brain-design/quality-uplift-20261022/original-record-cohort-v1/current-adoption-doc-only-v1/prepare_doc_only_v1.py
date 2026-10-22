"""Prepare a separate, fail-closed doc-only evidence epoch without product imports."""

import ast
import copy
import difflib
import hashlib
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
OLD = HERE.parent
ROOT = next(p for p in HERE.parents if (p / "docs/HANDOFF.md").is_file())
SOURCE = "src/trader_domain/brain_calibration_cohort.py"
TEST = "tests/unit/brain/test_calibration_cohort.py"
EXPECTED = {
    "source/" + SOURCE: "4b68cf9bbb6e94bb8338ead592ab479d2b474337ce5554a6fd44b10d7e529a1c",
    "source/" + TEST: "2d5f3186e9a4356de800424530aa2d911d975d3831d3975da6244cf4f866f177",
    "packet.json": "5841a01d9b6d2cf2796161b3e3d03d0eaa20993c629fb82efd362f442cf93ded",
    "root-review-01a16039.json": "274b3c7fc8fc7ef4b901d8361a3699f95b8bd0658b3ebc05b607514dc468a41b",
    "base-pins.json": "b17b857ceb4dbc3ee29be7800a3d782fb332c798ca0a95d939c09a2a93b022f3",
    "current-adoption-doc-only-root-grant-v1.json": "d4c5cb065f5995fac040f86db13d1cabea14c2376caf750e805ccdfe0106fceb",
}


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def pin(path: Path) -> dict[str, object]:
    raw = path.read_bytes()
    return {"path": path.relative_to(ROOT).as_posix(), "sha256": digest(raw), "bytes": len(raw)}


def write(name: str, value: object) -> None:
    path = HERE / name
    assert not path.exists(), name
    path.write_bytes((json.dumps(value, indent=2, ensure_ascii=True) + "\n").encode("ascii"))


def dump(node: ast.AST) -> str:
    return ast.dump(node, include_attributes=False)


def strip_docs(tree: ast.AST) -> ast.AST:
    tree = copy.deepcopy(tree)
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.body and isinstance(node.body[0], ast.Expr):
                value = node.body[0].value
                if isinstance(value, ast.Constant) and isinstance(value.value, str):
                    node.body.pop(0)
    return tree


assert not (HERE / "source").exists(), "Do not overwrite a prepared epoch"
for relative, expected in EXPECTED.items():
    assert digest((OLD / relative).read_bytes()) == expected, relative
before = {relative: pin(OLD / relative) for relative in EXPECTED}
base = json.loads((OLD / "base-pins.json").read_bytes())
assert len(base) == 27
closure = []
for relative, expected in base.items():
    current = (ROOT / relative).read_bytes()
    original = (OLD / "source" / relative).read_bytes()
    assert digest(current) == digest(original) == expected, relative
    row = {"path": relative, "sha256": expected, "bytes": len(current), "raw_current_and_closed_exact": True}
    if relative.endswith(".py"):
        now_ast = ast.dump(ast.parse(current), include_attributes=True)
        old_ast = ast.dump(ast.parse(original), include_attributes=True)
        assert now_ast == old_ast, relative
        row["whole_AST_including_locations_exact"] = True
        row["AST_sha256"] = digest(now_ast.encode())
    closure.append(row)
    target = HERE / "source" / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(current)

original = (OLD / "source" / SOURCE).read_bytes()
nl = b"\r\n" if b"\r\n" in original else b"\n"
old_module = b'''"""Cache-only original journal lineage audit; no scoring or qualified rows.

Every observation remains TIMING_UNQUALIFIED and CLI_MAJOR_UNQUALIFIED. A verified
GENESIS chain binds submitted content/order, not source truth, time availability,
anchor continuity or exact role-visible input. Cutoff compares recorded UTC only.
All native typed pack graphs remain caller-owned trust inputs; serialization
warnings are suppressed, without an arbitrary-object isolation/allocation claim.
"""'''.replace(b"\n", nl)
new_module = b'''"""Pure L0 original-journal recorded-facts audit; no scoring or qualified rows.

Every observation remains TIMING_UNQUALIFIED and CLI_MAJOR_UNQUALIFIED. A verified
GENESIS chain binds submitted content/order, not source truth, time availability,
anchor continuity or exact role-visible input. Cutoff compares recorded UTC only.
Native typed pack graphs remain owner-trusted inputs. Serialization uses
warnings="error" before strict revalidation and refuses serialization warnings;
this is not arbitrary-object isolation or an unbounded-allocation guarantee.
"""'''.replace(b"\n", nl)
changes = [
    ("module", old_module, new_module),
    ("_Group.ambiguous", b"    def ambiguous(self) -> bool:" + nl,
     b"    def ambiguous(self) -> bool:" + nl
     + b'        """Whether the group has other than one distinct body hash."""' + nl),
    ("CohortAudit.sha256", b"    def sha256(self) -> str:" + nl,
     b"    def sha256(self) -> str:" + nl
     + b'        """Hash a fresh canonical report view, without source-truth attestation."""' + nl),
]
candidate = original
for name, old, new in changes:
    assert candidate.count(old) == 1, name
    candidate = candidate.replace(old, new, 1)
target = HERE / "source" / SOURCE
target.parent.mkdir(parents=True, exist_ok=True)
target.write_bytes(candidate)
test = (OLD / "source" / TEST).read_bytes()
target_test = HERE / "source" / TEST
target_test.parent.mkdir(parents=True, exist_ok=True)
target_test.write_bytes(test)

old_tree, new_tree = ast.parse(original), ast.parse(candidate)
assert dump(strip_docs(old_tree)) == dump(strip_docs(new_tree))
inverse = candidate
for name, old, new in reversed(changes):
    assert inverse.count(new) == 1, name
    inverse = inverse.replace(new, old, 1)
assert inverse == original
assert ast.dump(ast.parse(inverse), include_attributes=True) == ast.dump(old_tree, include_attributes=True)
assert digest(test) == EXPECTED["source/" + TEST]
assert (HERE / "source" / TEST).read_bytes() == test
imports = lambda tree: [dump(n) for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom))]
assert imports(old_tree) == imports(new_tree)
for relative, expected in EXPECTED.items():
    assert digest((OLD / relative).read_bytes()) == expected
for relative, expected in base.items():
    assert digest((ROOT / relative).read_bytes()) == expected

write("preimages-and-closure.json", {
    "immutable_originals": before,
    "current_closure": closure,
    "base_paths": 27,
    "current_raw_exact": 27,
    "whole_AST_including_locations_exact": sum(p.endswith(".py") for p in base),
    "old_pinned_paths_written": [],
    "new_actual_paths_currently_absent": {p: not (ROOT / p).exists() for p in (SOURCE, TEST)},
})
write("inverse-doc-only-proof.json", {
    "status": "EXACT_NONDOC_WHOLE_MODULE_AST_AND_EXACT_INVERSE_RAW_ORIGINAL",
    "original": pin(OLD / "source" / SOURCE),
    "new": pin(HERE / "source" / SOURCE),
    "test_original": pin(OLD / "source" / TEST),
    "test_new": pin(HERE / "source" / TEST),
    "named_docstrings_only": [name for name, _, _ in changes],
    "nondoc_AST_sha256": digest(dump(strip_docs(new_tree)).encode()),
    "whole_nondoc_AST_equal": True,
    "inverse_named_doc_byte_replacements_raw_exact": True,
    "inverse_whole_AST_including_locations_equal": True,
    "new_vs_original_AST_locations_not_claimed_equal": True,
    "test_raw_exact": True,
    "all_imports_exact": True,
    "parameters_assertions_algorithm_and_runtime_expressions_unchanged": True,
    "no_functional_execution": True,
})
(HERE / "doc-only.diff").write_bytes("".join(difflib.unified_diff(
    original.decode().splitlines(keepends=True), candidate.decode().splitlines(keepends=True),
    fromfile="original4b68/" + SOURCE, tofile="doc-only-v1/" + SOURCE,
)).encode())
pins = {p.relative_to(HERE / "source").as_posix(): digest(p.read_bytes())
        for p in sorted((HERE / "source").rglob("*")) if p.is_file()}
assert len(pins) == 29
write("source-pins.json", pins)
write("preparation.json", {
    "status": "DOC_ONLY_CANDIDATE_PREPARED_STATIC_CHECKS_PENDING",
    "source": pin(HERE / "source" / SOURCE),
    "test": pin(HERE / "source" / TEST),
    "current27_raw_AST_exact": True,
    "originals_unchanged": True,
    "source_count": 29,
    "prospective_actual_paths": [SOURCE, TEST],
    "not_actual_adoption_or_scope_claim": True,
    "old_74_runtime_and_causal_evidence_apply_only_to_original_4b68_raw_hash": True,
    "no_tests_imports_collection_scanner_or_product_runtime_run": True,
})
print(json.dumps({"source": digest(candidate), "test": digest(test), "closure": len(pins)}))
