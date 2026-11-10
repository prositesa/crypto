"""Only the original failed DATA actuator subject; not tests import, native or a repeated cohort."""
import ast
import errno
import io
import json
import sys
from pathlib import Path

b = Path(__file__).parent
loader = (b / "UID_ROUTE_B_DATA_PREFLIGHT.py").read_text(encoding="utf-8").split('e=h["_route_evidence"]()')[0]
scope = {"__file__": str(b / "UID_ROUTE_B_DATA_PREFLIGHT.py")}
exec(compile(loader, "<original-DATA-fixture-declarations-only>", "exec"), scope)
h, tree, w, module = scope["h"], scope["tr"], scope["w"], scope["m"]
h.update(errno=errno, sys=sys, ast=ast, io=io, Path=Path, __file__=str(w / module.SOURCE))
names = {"_tree", "_Stat", "_Vfs", "_Node", "_FakeOs", "_FakeProc", "_FakeTime", "_fake_native", "_fake_route", "test_retire_refuses_a_same_shape_replacement_before_any_effect_and_keeps_it"}
nodes = []
for node in tree.body:
    if isinstance(node, (ast.FunctionDef, ast.ClassDef)) and node.name in names:
        nodes.append(node)
    elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.target.id in {"_NATIVE", "_NAMESPACE"}:
        nodes.append(node)
exec(compile(ast.Module(body=nodes, type_ignores=[]), "<original-failed-DATA-actuator-only>", "exec"), h)
h["test_retire_refuses_a_same_shape_replacement_before_any_effect_and_keeps_it"]()
assert not any(name == "tests" or name.startswith("tests.") for name in sys.modules)
print("Original failed same-shape subject returned unchanged assertions; HOST FakeOs DATA only, no native")
