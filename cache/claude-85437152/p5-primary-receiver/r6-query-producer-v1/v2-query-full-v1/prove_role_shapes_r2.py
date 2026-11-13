"""Exact closed4 defining signatures/defaults/order. AST only; no product import."""
from pathlib import Path
import ast
import hashlib
import json

e = Path(__file__).parent
p = e / "delivery-e2-r2/src/trader/store/repos/paper.py"
s = p.read_text(encoding="utf-8")
tree = ast.parse(s)
rows = []
specs = (
    ("_build_primary_query_publish_native_primary_query", "_publish_native_primary_query", ("self", "work", "captured"), []),
    ("_build_primary_query_complete_primary_effects_with_query", "_complete_primary_effects_with_query", ("self", "writer", "delivery"), []),
    ("_build_primary_query_native_query_completion_inputs", "_native_query_completion_inputs", ("writer", "journal", "delivery"), ["Constant(value=None)"]),
    ("_make_primary_query_completion_family", "original", (), []),
)
for builder, name, arguments, defaults in specs:
    container = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == builder)
    nodes = [node for node in ast.walk(container) if isinstance(node, ast.FunctionDef) and node.name == name]
    assert len(nodes) == 1
    node = nodes[0]
    assert tuple(arg.arg for arg in node.args.args) == arguments
    assert [ast.dump(value) for value in node.args.defaults] == defaults
    assert not node.args.kwonlyargs and not node.args.kw_defaults
    assert node.args.vararg is None and node.args.kwarg is None
    rows.append({"role": name, "arguments": arguments, "defaults_AST": defaults, "kwdefaults": None, "source_line": node.lineno})
family = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "_make_primary_query_completion_family")
statements = ast.get_source_segment(s, family)
assert statements is not None
declare = statements.index("_DECLARE_NATIVE_PRIMARY_QUERY_COMPLETION()")
assert statements.index('type.__setattr__(\n        paper_kind, "_complete_primary_effects_with_query"') < declare
assert statements.index('source_scope["_native_query_completion_inputs"] =') < declare
assert statements.index('source_scope["_primary_query_completion_originals"] =') < declare
assert s.index(") = _make_primary_query_completion_family()") < s.index("_NATIVE_PAPER_ISSUER = _make_native_paper_issuer()")
data = {"source": hashlib.sha256(p.read_bytes()).hexdigest(), "roles": rows,
        "order": "original4 built+installed; defining Risk zeroarg declaration; operands guard + immutable seven-function surfaces closed; then defining Native issuer captures closed5 metadata for all4 before any runtime QFULL",
        "source_guard": "Same original Work.check/canonical before new callbacks; nonempty actual closures proven in E2_SOURCE_PROOF_R2. Code/closure/cell/defaults/kwdefaults censed at original declaration AND canonical. Reader default None and other roles defaultsNone established by exact defining AST, never caller-supplied.",
        "runtime": "UNRUN_PENDING_LINUX"}
(e / "E2_ROLE_SHAPES_R2.json").write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
print(hashlib.sha256((e / "E2_ROLE_SHAPES_R2.json").read_bytes()).hexdigest())
