"""Original frozen-scope host codec DATA only; no tests/conftest or native execution."""
import ast
import hashlib
import importlib.util
import json
import stat
import sys
from pathlib import Path
from typing import Any

w = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_b4e3c3ee-52a-1")
sys.path.insert(0, str(w))
from scripts import linux_gate as gate
from scripts import linux_si9_root_control as control

tree = ast.parse((w / "tests/unit/scaffold/test_linux_gate_router.py").read_text(encoding="utf-8"))
names = {"_route_b_ack", "_route_b_observation", "_route_b_result"}
nodes = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]
assert len(nodes) == len(names)
home = {"gate": gate, "control": control, "Any": Any, "json": json, "hashlib": hashlib, "stat": stat}
exec(compile(ast.Module(body=nodes, type_ignores=[]), "<original-scaffold-DATA-only>", "exec"), home)
for case in ("si9b-prepare", "si9b-observe", "si9b-retire"):
    result = home["_route_b_result"](case)
    assert gate.root_control_findings(result) == [], case
    original = json.dumps(result, sort_keys=True)
    result["root_control"]["acceptance_sha256"] = "f" * 64
    assert gate.root_control_findings(result)
    assert original != json.dumps(result, sort_keys=True)
raw = home["_route_b_ack"]("si9b-retire")
assert gate.RouterJob("pytest", "A", root_control="si9b-retire", si9b_acceptance_json=raw).si9b_acceptance_json == raw
try:
    gate.RouterJob("pytest", "A", root_control="si9b-retire")
except gate.UsageError:
    pass
else:
    raise AssertionError("missing Root acceptance escaped job guard")
assert not any(name == "tests" or name.startswith("tests.") for name in sys.modules)
print("Original closed native-report grammar DATA3 + hash mutants3 + required ACK refusal returned; not native")
route = ast.parse((w / control.ROUTE_B_SOURCE).read_text(encoding="utf-8"))
native = [node for node in route.body if isinstance(node, ast.FunctionDef) and node.name in control.ROUTE_B_ORACLE_NAMES]
digest = hashlib.sha256(ast.dump(ast.Module(body=native, type_ignores=[]), include_attributes=False).encode()).hexdigest()
assert digest == control.ROUTE_B_ORACLE_AST_SHA256, (digest, control.ROUTE_B_ORACLE_AST_SHA256)
assert sum(isinstance(item, ast.Assert) for node in native for item in ast.walk(node)) == control.ROUTE_B_NATIVE_ASSERTIONS
print("Actual complete native AST pin and assertion count held", digest, control.ROUTE_B_NATIVE_ASSERTIONS)
import pytest
home.update(pytest=pytest, RouterJob=gate.RouterJob, UsageError=gate.UsageError)
subject = next(node for node in tree.body if isinstance(node, ast.FunctionDef)
               and node.name == "test_route_b_job_acceptance_is_closed_and_missing_retirement_never_dispatches")
subject.decorator_list = []
exec(compile(ast.Module(body=[subject], type_ignores=[]), "<original-new-job-DATA-only>", "exec"), home)
for damage in ("missing", "phase", "unknown", "duplicate", "oversize", "prepare"):
    home[subject.name](damage)
print("Actual new closed job guard controls6 returned; no tests/conftest import/native")
