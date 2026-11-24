"""Prepare a CACHE-only H3 scanner candidate; do not execute it or change tracked source."""

import ast
import difflib
import hashlib
import json
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-fixture3-01a20b61")
AREA = Path(__file__).parent
RELATIVE = "tests/hardening/h3/test_write_paths.py"
before = (ROOT / RELATIVE).read_bytes()
assert hashlib.sha256(before).hexdigest() == "38851996442bb9b6dae775a55103ecd7b742a78e9e2fd5bda8a4a868ffe749f0"
text = before.decode("utf-8")
anchor = "def _references(names: frozenset[str], mutants: Mapping[str, str] | None = None) -> set[str]:\n"
helper = '''def _borrowed_httpx_type_reference_only(tree: ast.Module) -> bool:
    """Admit the retained borrowed-resource type comparison, never a callable binding."""
    references = [node for node in ast.walk(tree) if _named(node, TRANSPORT_NAMES)]
    match references:
        case [
            ast.ImportFrom(
                module="trader.adapters.base.transport.httpx2_transport",
                level=0,
                names=[ast.alias(name="Httpx2Transport", asname=None)],
            ),
            ast.Name(id="Httpx2Transport") as reference,
        ]:
            pass
        case _:
            return False
    expected = ast.parse("type(transport) is not Httpx2Transport", mode="eval").body
    return any(
        isinstance(function, ast.FunctionDef)
        and function.name == "_transport_current"
        and any(
            isinstance(node, ast.Compare)
            and len(node.comparators) == 1
            and node.comparators[0] is reference
            and ast.dump(node) == ast.dump(expected)
            for node in ast.walk(function)
        )
        for function in tree.body
    )


'''
assert text.count(anchor) == 1
candidate = text.replace(anchor, helper + anchor)
old = '''        if any(_named(node, names) for node in ast.walk(tree)):
            sites.add(label)
'''
new = '''        if (
            names == TRANSPORT_NAMES
            and label == "src/trader/sys/service/paper_service.py"
            and _borrowed_httpx_type_reference_only(tree)
        ):
            continue
        if any(_named(node, names) for node in ast.walk(tree)):
            sites.add(label)
'''
assert candidate.count(old) == 1
candidate = candidate.replace(old, new)
tests = '''

@pytest.mark.parametrize(
    "rogue",
    [
        "Httpx2Transport()",
        "captured = Httpx2Transport",
        "from trader.adapters.base.transport.httpx2_transport import Httpx2Transport as borrowed",
        "other.Httpx2Transport()",
    ],
    ids=("constructor", "bound-constructor", "aliased-import", "qualified-constructor"),
)
def test_mutation_borrowed_type_reference_never_hides_a_constructor_or_alias(rogue: str) -> None:
    label = "src/trader/sys/service/paper_service.py"
    source = (ROOT / label).read_text(encoding="utf-8")
    mutant = source + f"\\n\\ndef _h3_rogue(other):\\n    {rogue}\\n"
    with pytest.raises(AssertionError):
        assert_factory_pinned({label: mutant})
'''
candidate += tests
old_ast, new_ast = ast.parse(text), ast.parse(candidate)
dump = lambda node: ast.dump(node, include_attributes=False)
old_asserts = [dump(node) for node in ast.walk(old_ast) if isinstance(node, ast.Assert)]
new_asserts = [dump(node) for node in ast.walk(new_ast) if isinstance(node, ast.Assert)]
assert old_asserts == new_asserts and len(new_asserts) == 112
old_defs = {node.name: dump(node) for node in old_ast.body if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef)}
new_defs = {node.name: dump(node) for node in new_ast.body if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef)}
assert {name for name in old_defs if old_defs[name] != new_defs[name]} == {"_references"}
assert set(new_defs) - set(old_defs) == {"_borrowed_httpx_type_reference_only", "test_mutation_borrowed_type_reference_never_hides_a_constructor_or_alias"}
path = AREA / "test_write_paths.py"
path.write_text(candidate, encoding="utf-8", newline="\n")
patch = AREA / "H3-NONCONSTRUCTOR.patch"
patch.write_text("".join(difflib.unified_diff(text.splitlines(keepends=True), candidate.splitlines(keepends=True), fromfile="a/" + RELATIVE, tofile="b/" + RELATIVE)), encoding="utf-8", newline="\n")
proof = {"status": "CACHE_PROPOSAL_ONLY_NO_TRACKED_GUARD_PERMISSION", "path": RELATIVE, "before_sha256": hashlib.sha256(before).hexdigest(), "candidate_sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "patch_sha256": hashlib.sha256(patch.read_bytes()).hexdigest(), "all_original_assertions_AST_held": len(new_asserts), "old_functions_changed": ["_references"], "factory_constructor_and_alias_controls": "all old ASTs exact; four additional constructor/bound/alias/qualified negatives", "scope": "one exact paper_service path, only one unaliased original class import and one _transport_current non-call type comparison; any extra named reference remains refused", "product_or_tracked_test_writes": False, "runtime": "UNRUN", "requires": "P5 source-owner review/release, integrated review and actual Linux delta before adoption; producer simplification may supersede this proposal"}
(AREA / "PROPOSAL.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
print(json.dumps(proof))
