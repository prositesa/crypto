"""Read actual source once per file; retain exact inverse and literal-selector DATA."""
import ast
import hashlib
import json
import subprocess
import sys
from pathlib import Path

w = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_b4e3c3ee-52a-1")
b = Path(__file__).parent
base = "fb91585cf8644076610c1002ae37b4adc5198f01"
files = ("scripts/linux_gate.py", "scripts/linux_si9_root_control.py", "tests/unit/deploy/test_si9_route_b_controls.py", "tests/unit/scaffold/test_linux_gate_router.py")
rows = {}
selectors = []
for name in files:
    raw = subprocess.check_output(["git", "-C", str(w), "show", sys.argv[1] + ":" + name]) if len(sys.argv) > 1 else (w / name).read_bytes()
    old_raw = subprocess.check_output(["git", "-C", str(w), "show", base + ":" + name])
    old = ast.parse(old_raw.decode("utf-8"))
    new = ast.parse(raw.decode("utf-8"))
    kinds = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
    before = {n.name: n for n in old.body if isinstance(n, kinds)}
    after = {n.name: n for n in new.body if isinstance(n, kinds)}
    digest = lambda n: hashlib.sha256(ast.dump(n, include_attributes=False).encode("utf-8")).hexdigest()
    changed = [key for key in before if key in after and digest(before[key]) != digest(after[key])]
    removed = sorted(set(before) - set(after))
    assert not removed, (name, removed)
    for node in ast.walk(new):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "parametrize" and node.args:
            try:
                value = ast.literal_eval(node.args[0])
            except (ValueError, TypeError):
                continue
            names = value.split(",") if isinstance(value, str) else value
            assert "request" not in [part.strip() for part in names], name
    for node in new.body:
        if isinstance(node, ast.FunctionDef) and node.name.startswith("test_") and (node.name not in before or node.name in changed):
            selectors.append(name + "::" + node.name)
    rows[name] = {"sha256": hashlib.sha256(raw).hexdigest(), "base_blob": subprocess.check_output(["git", "-C", str(w), "rev-parse", base + ":" + name], text=True).strip(), "old_nodes": len(before), "old_exact": len(before) - len(changed), "changed": changed, "added": sorted(set(after) - set(before)), "removed": removed}
proof = {"format": "uid.route-b.source-preflight.v1", "base": base, "files": rows, "changed_or_new_literal_functions": selectors, "reserved_request": False, "native_run": False, "ready": False}
target = b / ("UID_SOURCE_" + sys.argv[1][:9] + "_PREFLIGHT.json" if len(sys.argv) > 1 else "UID_SOURCE_CURRENT_PREFLIGHT.json")
target.write_text(json.dumps(proof, indent=2, sort_keys=True) + "\n", encoding="utf-8")
print(target)
print(hashlib.sha256(target.read_bytes()).hexdigest())
for name, row in rows.items():
    print(name, row["old_nodes"], row["old_exact"], "changed", len(row["changed"]), "added", len(row["added"]))
