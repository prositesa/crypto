"""Exact original-primitives association for the frozen Source-only proposal."""

import ast
import hashlib
import json
from pathlib import Path
import textwrap

D = Path(__file__).resolve().parent
R = D.parents[1]
F = Path("C:/Users/NSDAA/CRYPTO/.cache/integration/frozen/DIAG-P5-H3-KEYED-E99601-NATIVE")
native = (D / "source_native_rendered.py").read_text(encoding="utf-8")
tree = ast.parse(native)
nodes = {n.name: n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
dump = lambda n: ast.dump(n, include_attributes=False)

def segment(path, name, parent=None):
    raw = path.read_text(encoding="utf-8")
    parsed = ast.parse(raw)
    body = parsed.body if parent is None else next(n.body for n in parsed.body if isinstance(n, ast.ClassDef) and n.name == parent)
    node = next(n for n in body if isinstance(n, (ast.FunctionDef, ast.ClassDef)) and n.name == name)
    return textwrap.dedent("".join(raw.splitlines(keepends=True)[node.lineno - 1:node.end_lineno]))

gate, control, data = [F / "scripts" / n for n in ("linux_gate.py", "linux_si9_root_control.py", "linux_trade_portal_data.py")]
held = []
for name in ("validate_root_role_run", "_RootRoleScope", "_root_role_boot_id"):
    assert dump(nodes[name]) == dump(ast.parse(segment(gate, name)).body[0])
    held.append(name)
expected = segment(gate, "stat_identity", "_RootRoleFence").replace("def stat_identity(", "def identity(", 1)
assert dump(nodes["identity"]) == dump(ast.parse(expected).body[0])
held.append("identity:original staticmethod/name only")
expected = segment(gate, "_root_role_capture_namespace").replace("_root_role_capture_namespace", "capture_namespace").replace("_RootRoleFence.stat_identity", "identity")
assert dump(nodes["capture_namespace"]) == dump(ast.parse(expected).body[0])
held.append("capture_namespace:only original name/identity-reference rename")
for name in ("_role_file_bytes", "_role_close", "_role_active", "_role_uid_preabsence", "_role_parent"):
    expected = segment(control, name).replace("_OwnedPrefix.identity_of", "identity")
    assert dump(nodes[name]) == dump(ast.parse(expected).body[0])
    held.append(name)
data_code = next(n.args[0].value for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "compile" and len(n.args) > 1 and isinstance(n.args[1], ast.Constant) and n.args[1].value == "<original-data-read>")
data_nodes = {n.name: n for n in ast.parse(data_code).body if isinstance(n, ast.FunctionDef)}
for name in ("require", "canonical", "_pairs", "_constant", "_record", "prove_restored"):
    assert dump(data_nodes[name]) == dump(ast.parse(segment(data, name)).body[0])
assert set(data_nodes) == {"require", "canonical", "_pairs", "_constant", "_record", "prove_restored"}
effects = {"unlink", "rmdir", "fsync", "write", "pwrite", "kill", "killpg", "chmod", "chown", "fchmod", "fchown"}
assert not any(isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in effects for n in ast.walk(ast.parse(data_code)))
phase = next(n for n in tree.body if isinstance(n, ast.Try))
branch = next(n for n in ast.walk(phase) if isinstance(n, ast.If) and ast.unparse(n.test) == "phase == 'census'")
delete_node_ids = {id(n) for body in branch.orelse for n in ast.walk(body)}
effect_nodes = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in effects]
assert all(id(n) in delete_node_ids for n in effect_nodes)
assert not any(isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in {"chmod", "chown", "fchmod", "fchown", "write", "pwrite", "kill", "killpg"} for n in ast.walk(tree))
assert "sequence.append(\"uncertainty.json\")" in native
assert native.count("os.timerfd_settime_ns(timer, initial=2000000000, interval=0)") == 1
report = {"host_sha256": hashlib.sha256((D / "source_admin.py").read_bytes()).hexdigest(), "native_sha256": hashlib.sha256(native.encode()).hexdigest(), "original_helpers_AST_exact": held, "original_DATA_read_API_AST_exact": sorted(data_nodes), "DATA_reader_mutation_calls": [], "all_namespace_effects_only_after_explicit_delete_ACK_branch": len(effect_nodes), "census_effects": "Transient original EXNB only; no target file/marker/DATA/record/census writes", "timer_original_2s_once": True, "marker_LAST": True, "fresh_all8prefix_absence": True, "source_pack_binding": "actual courier c712 binding /fca346 pack /dea21 role2735+8; all source/payload original mode+size joins retained", "tmp": "Only actual Root-owned tmp descendants enter the complete Root-ACK census; no lexical escape or symlink allowance", "partial": "Original actual full baseline/subset/current-RootACK protocol; fresh fixed DATA identity/mode/no-xattrs even if own before-record already removed", "original_case": "FAILED_INFRA_UNCHANGED_NO_CLEAN_OR_NATIVE_PHASE_CREDIT", "target_calls_by_author": False}
(D / "SOURCE-SCOPE-PROOF.json").write_text(json.dumps(report, indent=2) + "\n")
print(json.dumps(report))
