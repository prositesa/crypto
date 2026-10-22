"""Whole AST/alias/base/graph proof for the root's four-file namespace delta."""

from pathlib import Path
import ast
import copy
import hashlib
import json

here = Path(__file__).resolve().parent
repo = here.parents[3]
source = here / "source"
origins = json.loads((here / "origins.json").read_bytes())

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def normalized(tree, reverse=False):
    tree = copy.deepcopy(tree)
    for node in ast.walk(tree):
        if not reverse or not isinstance(node, ast.ImportFrom):
            continue
        if node.module == "trader_domain.brain_grounding":
            node.module = "trader_harness.providers.grounding"
        elif node.module == "trader_domain.brain_context":
            node.module = "trader_harness.providers.context"
        elif node.module == "trader_domain" and all(a.name in {"brain_grounding", "brain_context"} for a in node.names):
            node.module = "trader_harness.providers"
            for alias in node.names:
                assert alias.asname in {"context", "grounding"}
                alias.name = alias.asname
                alias.asname = None
    statements = [n for n in tree.body if not isinstance(n, (ast.Import, ast.ImportFrom))]
    import_nodes = [n for n in tree.body if isinstance(n, (ast.Import, ast.ImportFrom))]
    # Ruff may split or combine module imports. Preserve exact (module, level,
    # imported name, binding alias) edges, independent only of import-node order.
    edges = []
    for node in import_nodes:
        if isinstance(node, ast.ImportFrom):
            edges.extend(("from", node.module, node.level, alias.name, alias.asname)
                         for alias in node.names)
        else:
            edges.extend(("import", alias.name, 0, "", alias.asname) for alias in node.names)
    return {"nonimport_AST": ast.dump(ast.Module(body=statements, type_ignores=tree.type_ignores), include_attributes=False),
            "import_edges_with_bindings": sorted(edges, key=repr)}

rows = []
for item in origins["new4"]:
    before = repo / item["origin"]
    after = source / item["path"]
    assert digest(before) == item["original_sha256"]
    old, new = ast.parse(before.read_bytes()), ast.parse(after.read_bytes())
    a, b = normalized(old), normalized(new, reverse=True)
    assert a == b, item["path"]
    assert sum(isinstance(n, ast.Assert) for n in ast.walk(old)) == sum(isinstance(n, ast.Assert) for n in ast.walk(new))
    rows.append({"path": item["path"], "original_sha256": digest(before), "final_sha256": digest(after),
                 "reverse_whole_AST_and_import_bindings_exact": True,
                 "normalization": "only approved namespace rewrites plus import-node order/grouping; no nonimport AST change",
                 "assertions": sum(isinstance(n, ast.Assert) for n in ast.walk(new)),
                 "test_functions": sum(isinstance(n, ast.FunctionDef) and n.name.startswith("test_") for n in ast.walk(new))})
assert digest(source / "src/trader_domain/brain_grounding.py") == origins["new4"][0]["original_sha256"]
for relative, entry in origins["base29"].items():
    assert digest(source / relative) == entry["sha256"] == digest(repo / entry["path"])
assert len(list(p for p in source.rglob("*") if p.is_file())) == 33
assert not (source / "src/trader_harness/providers/grounding.py").exists()
assert not (source / "src/trader_harness/providers/context.py").exists()
seen, todo, foreign = {}, ["trader_domain.brain_context", "trader_domain.brain_grounding"], []
while todo:
    name = todo.pop()
    if name in seen:
        continue
    path = source / ("src/" + name.replace(".", "/") + ".py")
    edges = []
    for node in ast.walk(ast.parse(path.read_bytes())):
        if isinstance(node, ast.ImportFrom):
            assert node.level == 0
            edges.append(node.module)
        elif isinstance(node, ast.Import):
            edges.extend(alias.name for alias in node.names)
    seen[name] = sorted(edges)
    for edge in edges:
        if edge.startswith("trader_domain."):
            target = source / ("src/" + edge.replace(".", "/") + ".py")
            assert target.is_file(), edge
            todo.append(edge)
        elif edge == "trader" or edge.startswith("trader.") or edge.startswith("trader_"):
            foreign.append({"source": name, "edge": edge})
assert not foreign
grant = json.loads((here.parent / "canonical-grounding-context-root-cache-scope.json").read_bytes())
selected = []
for path, key in [("tests/unit/brain/test_brain_grounding.py", "grounding_selected_families"),
                  ("tests/unit/brain/test_brain_context.py", "context_selected_families")]:
    names = {n.name for n in ast.walk(ast.parse((source / path).read_bytes())) if isinstance(n, ast.FunctionDef)}
    assert set(grant["verification"][key]) <= names
    selected.extend(path + "::" + name for name in grant["verification"][key])
assert len(selected) == 12
pins = {p.relative_to(source).as_posix(): digest(p) for p in sorted(source.rglob("*")) if p.is_file()}
(here / "pins.json").write_bytes((json.dumps(pins, indent=2) + "\n").encode("utf-8"))
(here / "selected-node-families.json").write_bytes((json.dumps(selected, indent=2) + "\n").encode("utf-8"))
proof = {"status": "WHOLE_AST_NAMESPACE_ONLY_BASE29_RAW_EXACT_L0_GRAPH",
         "source33_pins": pins, "new4": rows, "base29_raw_exact": True,
         "grounding_source_raw_exact": True, "production_graph": seen,
         "foreign_project_edges": foreign, "old_harness_context_grounding_absent": True,
         "dispatch_fixture_only": "present raw-exact for test imports; absent from canonical production graph",
         "selected_families": selected, "runtime_executed_by_this_proof": False}
(here / "namespace-proof.json").write_bytes((json.dumps(proof, indent=2) + "\n").encode("utf-8"))
print(json.dumps({"source33": len(pins), "base29": True, "new4": rows,
                  "graph_modules": len(seen), "namespace_proof_sha256": digest(here / "namespace-proof.json")}, sort_keys=True))
