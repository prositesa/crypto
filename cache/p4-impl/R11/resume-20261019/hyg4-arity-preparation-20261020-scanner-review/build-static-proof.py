"""Parse cache copies only; compare ASTs after the declared constant inlining. No product imports."""
import ast
import difflib
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parents[4]
pins = json.loads((ROOT / "candidate-pins.json").read_text(encoding="utf-8"))
rows = []
patch = []
for item in pins["files"]:
    path = item["path"]
    before_bytes = (ROOT / "before" / path).read_bytes()
    after_bytes = (ROOT / "after" / path).read_bytes()
    for label, value in (("before", before_bytes), ("after", after_bytes)):
        assert hashlib.sha256(value).hexdigest() == item[label]["sha256"]
        assert len(value) == item[label]["bytes"]
    before, after = before_bytes.decode("utf-8"), after_bytes.decode("utf-8")
    old_tree, new_tree = ast.parse(before), ast.parse(after)
    constant = item["constant"]
    assert not any(isinstance(node, ast.Name) and node.id == constant for node in ast.walk(old_tree))
    declarations = [node for node in new_tree.body if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.target.id == constant]
    assert len(declarations) == 1
    declaration = declarations[0]
    assert isinstance(declaration.annotation, ast.Name) and declaration.annotation.id == "Final"
    assert isinstance(declaration.value, ast.Constant) and type(declaration.value.value) is int and declaration.value.value == 2
    uses = [node for node in ast.walk(new_tree) if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load) and node.id == constant]
    assert len(uses) == 1
    new_tree.body.remove(declaration)
    if item["addFinalImport"]:
        imports = [node for node in new_tree.body if isinstance(node, ast.ImportFrom) and node.module == "typing"]
        assert len(imports) == 1
        assert sum(alias.name == "Final" for alias in imports[0].names) == 1
        imports[0].names = [alias for alias in imports[0].names if alias.name != "Final"]
    class InlineDeclaredConstant(ast.NodeTransformer):
        def visit_Name(self, node):
            return ast.copy_location(ast.Constant(value=2), node) if isinstance(node.ctx, ast.Load) and node.id == constant else node
    normalized = InlineDeclaredConstant().visit(new_tree)
    assert ast.dump(old_tree, include_attributes=False) == ast.dump(normalized, include_attributes=False)
    old_slf = [line for line in before.splitlines() if "noqa:" in line and "SLF" in line]
    new_slf = [line for line in after.splitlines() if "noqa:" in line and "SLF" in line]
    assert old_slf == new_slf
    assert sum("noqa:" in line and "PLR2004" in line for line in before.splitlines()) == 1
    assert not any("noqa:" in line and "PLR2004" in line for line in after.splitlines())
    current_bytes = (REPO / path).read_bytes()
    assert current_bytes == before_bytes
    patch.extend(difflib.unified_diff(before.splitlines(keepends=True), after.splitlines(keepends=True), fromfile="a/" + path, tofile="b/" + path))
    rows.append({"path": path, "constant": constant, "constantValue": 2, "uses": len(uses), "syntaxParsed": True, "wholeModuleAstExactAfterDeclaredInliningAndImportRemoval": True, "slfNoqaLinesExact": len(old_slf), "removedPlr2004Suppressions": 1, "actualSourceStillExactBefore": True})
patch_bytes = "".join(patch).encode("utf-8")
(ROOT / "candidate.patch").write_bytes(patch_bytes)
proof = {"schema": "hyg4-structural-arity-static-proof-v1", "scope": "Cache-only preparation; no product imports, no tests, and no actual source mutation.", "patch": {"bytes": len(patch_bytes), "sha256": hashlib.sha256(patch_bytes).hexdigest()}, "files": rows, "allStaticAssertionsPass": True, "behaviorLimit": "AST preservation with declared new Final constants inlined; executable behavior and authoritative gate remain unrun.", "structuralMeaning": {"_RISK_TERMINAL_ARITY": "Exactly the private (producer invocation, parsed InstrumentRiskListing) pair.", "_VARIADIC_TUPLE_ANNOTATION_ARITY": "Exactly the two typing arguments in tuple[T, ...]: the item type and Ellipsis. This does not limit tuple value length."}, "economicLimitsChanged": False, "requiresBeforeApply": "Root widens the existing claim, commits, runs normalSYNC, and records root adoption before applying."}
(ROOT / "static-proof.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"allStaticAssertionsPass": True, "files": len(rows), "patch": proof["patch"]}))
