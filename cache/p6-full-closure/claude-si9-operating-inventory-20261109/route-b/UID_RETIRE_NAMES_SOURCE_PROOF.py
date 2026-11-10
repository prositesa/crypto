"""Exact two-node inverse for actual Source637 diagnostic failure repair."""
import ast
import copy
import hashlib
import json
import subprocess
from pathlib import Path

w = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_b4e3c3ee-52a-1")
b = Path(__file__).parent
base = "6377513f9cfb01ed9f6e9f0861bfb78b6c4af045"
name = "tests/unit/deploy/test_si9_route_b_controls.py"
old_raw = subprocess.check_output(["git", "-C", str(w), "show", base + ":" + name])
new_raw = (w / name).read_bytes()
old, new = ast.parse(old_raw.decode()), ast.parse(new_raw.decode())
before = next(n for n in old.body if isinstance(n, ast.FunctionDef) and n.name == "_si9b_retire")
after = next(n for n in new.body if isinstance(n, ast.FunctionDef) and n.name == "_si9b_retire")
foreign = lambda n: isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name) and n.targets[0].id == "foreign"
first = next(n for n in before.body if foreign(n))
position = next(i for i, n in enumerate(after.body) if foreign(n))
second = after.body[position]
assert isinstance(second.value.orelse, ast.Call) and isinstance(second.value.orelse.func, ast.Name) and second.value.orelse.func.id == "sorted"
wrapped = second.value.orelse.args[0]
assert isinstance(wrapped, ast.Call) and isinstance(wrapped.func, ast.Name) and wrapped.func.id == "set"
assert ast.dump(wrapped.args[0], include_attributes=False) == ast.dump(first.value.orelse, include_attributes=False)
old_segment = ast.get_source_segment(old_raw.decode(), first)
new_segment = ast.get_source_segment(new_raw.decode(), second)
assert new_raw.decode().replace(new_segment, old_segment, 1).encode() == old_raw
after.body[position] = copy.deepcopy(first)
assert ast.dump(new, include_attributes=False) == ast.dump(old, include_attributes=False)
control_name = "scripts/linux_si9_root_control.py"
old_control = subprocess.check_output(["git", "-C", str(w), "show", base + ":" + control_name])
current_control = (w / control_name).read_bytes()
old_pin = b"0f9fc39432a81f50f912658b98dc269ed3975732c50b6bd395d2ceb7c3ad8af2"
new_pin = b"da70b272791527374912b3661323a2d2b118e1e801da5c1c1b6d73d0451660f5"
assert current_control.replace(new_pin, old_pin, 1) == old_control
untouched = []
for label in ("scripts/linux_gate.py", "tests/unit/scaffold/test_linux_gate_router.py"):
    assert (w / label).read_bytes() == subprocess.check_output(["git", "-C", str(w), "show", base + ":" + label])
    untouched.append(label)
result = {"format": "uid.si9b.retire-names-exact-inverse.v1", "base": base,
          "test_module_whole_bytes_inverse": True, "test_module_whole_AST_inverse": True,
          "guard_aggregate_arguments_original_exact_and_order_held": True,
          "all_test_payloads_and_assertions_exact": True, "control_whole_bytes_inverse_only_AST_pin": True,
          "source_hashes": {name: hashlib.sha256(new_raw).hexdigest(), control_name: hashlib.sha256(current_control).hexdigest()},
          "native_AST": new_pin.decode(), "native_assertions": 135, "untouched_source": untouched,
          "meaningful_HOST": "ONLY original failed FakeOs subject unchanged assertions returned; no native/60 replay",
          "statics": "Ruff/format/mypy2GREEN", "native_next": "Root only failed1", "ready": False}
target = b / "UID_RETIRE_NAMES_EXACT_SOURCE_PROOF.json"
with target.open("x", encoding="utf-8") as output:
    output.write(json.dumps(result, indent=2, sort_keys=True) + "\n")
print(target)
print(hashlib.sha256(target.read_bytes()).hexdigest())
