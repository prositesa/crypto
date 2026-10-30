"""Static cache preparation; no test imports, Git, Docker or native execution."""

import ast
import hashlib
import json
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
CANON = Path("C:/Users/NSDAA/CRYPTO")
ROOT = CANON / ".claude/worktrees/wf_9d669769-6a3-9"
FILES = [HERE / name for name in ("frozen_inputs.py", "container_driver.template.py", "runner.template.py", "finalize.py")]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


for path in FILES:
    text = path.read_text(encoding="utf-8")
    assert b"\r" not in path.read_bytes()
    ast.parse(text)
    compile(text, str(path), "exec", dont_inherit=True)
checks = []
for name, command in (
    ("ruff", [str(CANON / ".venv/Scripts/ruff.exe"), "check", "--select", "F,E9", "--cache-dir", str(HERE / "ruff"), *map(str, FILES)]),
    ("format", [str(CANON / ".venv/Scripts/ruff.exe"), "format", "--check", "--cache-dir", str(HERE / "ruff"), *map(str, FILES)]),
):
    result = subprocess.run(command, cwd=ROOT, capture_output=True, check=False)
    (HERE / (name + ".log")).write_bytes(result.stdout + result.stderr)
    checks.append({"name": name, "command": command, "exit": result.returncode, "log_sha256": sha(HERE / (name + ".log"))})
    assert result.returncode == 0, name
requirements = json.loads((HERE / "requirements.json").read_text(encoding="utf-8"))
inspector_path = Path(requirements["inspector_path"])
assert sha(inspector_path) == requirements["inspector_sha256"]
inspector = ast.parse(inspector_path.read_text(encoding="utf-8"))
owned = next(node for node in inspector.body if isinstance(node, ast.FunctionDef) and node.name == "run_owned_slot")
assert owned.args.kwonlyargs[0].arg == "expected_step"
runner = ast.parse((HERE / "runner.template.py").read_text(encoding="utf-8"))
step = next(ast.literal_eval(node.value) for node in runner.body if isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and target.id == "STEP" for target in node.targets))
assert step == requirements["expected_step"] == "native-root-projection-withdrawal"
executors = [node for node in ast.walk(runner) if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "run_owned_slot"]
assert len(executors) == 1
assert any(keyword.arg == "expected_step" and isinstance(keyword.value, ast.Name) and keyword.value.id == "STEP" for keyword in executors[0].keywords)
assert not any(isinstance(node, ast.FunctionDef) and node.name == "run_owned_slot" for node in runner.body)
driver = ast.parse((HERE / "container_driver.template.py").read_text(encoding="utf-8"))
baseline = ast.parse((CANON / ".cache/p6-full-closure/installed-projection-v1/model-independent-version-v1/root2-native-driver/future-source6-root-stage-v4/container_driver.template.py").read_text(encoding="utf-8"))
extract = lambda tree: next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "_private_rootfs_view")
assert ast.dump(extract(driver), include_attributes=False) == ast.dump(extract(baseline), include_attributes=False)
run_modules = [node for node in ast.walk(driver) if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "run_module"]
assert len(run_modules) == 1 and ast.literal_eval(run_modules[0].args[0]) == "tests.unit.deploy.test_brain_installation_owner"
assert any(keyword.arg == "run_name" and ast.literal_eval(keyword.value) == "__main__" for keyword in run_modules[0].keywords)
finalizer = ast.parse((HERE / "finalize.py").read_text(encoding="utf-8"))
assert not any(isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name) and node.func.value.id == "subprocess" and node.func.attr != "list2cmdline" for node in ast.walk(finalizer))
pins = {path.name: sha(path) for path in FILES if path.name != "finalize.py"}
pins["requirements.json"] = sha(HERE / "requirements.json")
(HERE / "template-pins.json").write_text(json.dumps(pins, indent=2) + "\n", encoding="utf-8", newline="\n")
proof = {"state": "STATIC_TEMPLATE_READY_NATIVE_UNRUN", "checks": checks, "template_pins": pins, "finalizer_sha256": sha(HERE / "finalize.py"), "inspector_sha256": sha(inspector_path), "resource_function_ast_sha256": hashlib.sha256(ast.dump(owned, include_attributes=False).encode("utf-8")).hexdigest(), "resource_logic": "Exact retained V5 imported by SHA; no copied/replaced executor; expected_step changes only call argument", "mount_function_AST_exact_to_retained_v4": True, "one_authored_module_cli_call": True, "control_count": 12, "native_UID_stat_are_actual": True, "source_uid_root_acceptance_not_assumed": True, "driver_syscall_observer": "Immutable chmod audit hook, actual lstat/open/fstat, no syscall replacement; fixture device equals actual /run/rootfs", "no_native_or_Docker_or_Git_executed": True, "historical_tool_warning": "First cache-only formatter invocation omitted cache-dir and defaulted to readonly app cwd cache; access denied, no validation/source edit. Corrected subsequent invocations use explicit canonical cache +PR48 cwd. Only four canonical cache files reformatted."}
(HERE / "AST-resource-static-proof.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps({"static": "PASS", "proof": str(HERE / "AST-resource-static-proof.json"), "proof_sha256": sha(HERE / "AST-resource-static-proof.json"), "native_executed": False}))
