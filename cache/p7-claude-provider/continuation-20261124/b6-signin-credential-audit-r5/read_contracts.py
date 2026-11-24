"""Static extraction of original controller source strings; no eval or product import."""

import ast
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
HERE = ROOT / ".cache/p7-claude-provider/continuation-20261124/b6-signin-credential-audit-r5/contracts"
BASE = "e191dd12a31089c465ce56c54016e378a58c9b56"
HERE.mkdir(exist_ok=True)
source = subprocess.run(["git", "show", BASE + ":scripts/linux_gate.py"], cwd=ROOT, stdout=subprocess.PIPE, check=True).stdout
tree = ast.parse(source)
values = {node.target.id: node.value for node in tree.body if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name)}
values.update({node.targets[0].id: node.value for node in tree.body if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name)})


def constant(node: ast.AST) -> str:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.Name):
        return constant(values[node.id])
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return constant(node.left) + constant(node.right)
    raise ValueError(ast.dump(node))


start = constant(values["_ROOT_ROLE_START"])
(HERE / "ROOT_ROLE_START.py").write_text(start, encoding="utf-8", newline="\n")
names = ("root_role_start_command", "_root_role_run", "_role_courier_inputs", "_root_role_case", "_root_role_control_census", "remote_precondition_census", "_root_role_inner_retire")
rows = []
for node in tree.body:
    if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) and node.name in names:
        text = ast.get_source_segment(source.decode("utf-8"), node)
        assert text is not None
        (HERE / (node.name + ".py")).write_text(text + "\n", encoding="utf-8", newline="\n")
        rows.append({"name": node.name, "line": node.lineno, "end_line": node.end_lineno})
(HERE / "SOURCE.json").write_text(json.dumps({"base": BASE, "gate_sha256": hashlib.sha256(source).hexdigest(), "start_program_sha256": hashlib.sha256(start.encode('utf-8')).hexdigest(), "consumers": rows}, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps({"start_lines": len(start.splitlines()), "consumers": rows}))
