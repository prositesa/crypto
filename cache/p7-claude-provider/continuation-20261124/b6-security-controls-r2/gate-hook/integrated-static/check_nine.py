"""Read-only static union/interoperability audit; no candidate import/test or source write."""

from __future__ import annotations

import ast
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent
R2 = ROOT.parent.parent
SHADOW = R2 / "shadow"
REPO = Path("C:/Users/NSDAA/CRYPTO")
FROZEN = R2.parent / "b6-composed-acceptance/MANIFEST.json"
FROZEN_SHA = "d833af9424d2fcff733771436a54714d7bbe8019546030241daa7491006793e6"
NAMES = (
    "scripts/linux_si9_root_control.py",
    "tests/unit/deploy/test_brain_spawn_helper.py",
    "tests/unit/deploy/brain_security_controls.py",
    "tests/unit/deploy/test_brain_security_controls.py",
    "tests/unit/brain/fakecli/__init__.py",
    "tests/unit/brain/fakecli/fake_cli.py",
    "tests/unit/brain/test_fakecli.py",
    "scripts/linux_gate.py",
    "tests/unit/scaffold/test_linux_gate_brain_composed.py",
)


def sha(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def function(tree: ast.Module, name: str) -> ast.FunctionDef:
    found = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == name]
    assert len(found) == 1
    return found[0]


def returned_keys(node: ast.FunctionDef) -> set[str]:
    returned = [item.value for item in ast.walk(node) if isinstance(item, ast.Return) and isinstance(item.value, ast.Dict)]
    assert len(returned) == 1
    return {ast.literal_eval(key) for key in returned[0].keys}


def expected_key_set(node: ast.FunctionDef, subject: str) -> set[str]:
    candidates = []
    for item in ast.walk(node):
        if not isinstance(item, ast.Compare) or ast.unparse(item.left) != f"set({subject})":
            continue
        if len(item.comparators) == 1 and isinstance(item.comparators[0], ast.Set):
            candidates.append(ast.literal_eval(item.comparators[0]))
    assert len(candidates) == 1, (node.name, subject)
    return candidates[0]


assert sha(FROZEN.read_bytes()) == FROZEN_SHA
before = {name: (SHADOW / name).read_bytes() for name in NAMES}
assert sha(before["scripts/linux_gate.py"]) == "38ae81c145a9d0d7026670d31ff3c381546e6efad75f8d60bb6fccc3657ae35e"
assert sha(before["tests/unit/scaffold/test_linux_gate_brain_composed.py"]) == "3fef0283f56df823e1e9b39752bdb21eebff8ee36a0baf42b67dcdcf5ed90f57"
trees = {name: ast.parse(raw) for name, raw in before.items()}
gate = trees["scripts/linux_gate.py"]
native = trees["scripts/linux_si9_root_control.py"]
fixture = trees["tests/unit/deploy/test_brain_spawn_helper.py"]
controls = trees["tests/unit/deploy/brain_security_controls.py"]
driver = trees["tests/unit/brain/fakecli/fake_cli.py"]
generator = trees["tests/unit/brain/fakecli/__init__.py"]

pin = next(ast.literal_eval(node.value) for node in native.body if isinstance(node, ast.Assign) and any(
    isinstance(target, ast.Name) and target.id == "B6_FIXTURE_SHA256" for target in node.targets
))
assert pin == sha(before["tests/unit/deploy/test_brain_spawn_helper.py"])
assert returned_keys(function(driver, "surface_read")) == expected_key_set(function(gate, "_brain_composed_surface_read_refused"), "value")
assert returned_keys(function(controls, "summarize_reads")) == expected_key_set(function(gate, "_brain_composed_poison_refused"), "value")
assert returned_keys(function(fixture, "_b6_target_check")) == expected_key_set(function(gate, "_brain_composed_target_checks_refused"), "row")
assert returned_keys(function(controls, "proc_open_attempts")) == {"started_mono_ns", "finished_mono_ns", "attempts"}
assert returned_keys(function(driver, "_public_surface_reads")) == {"argv", "env", "stdin", "cwd"}
assert returned_keys(function(fixture, "_native_composed_security_case")) == {"scenario", "runner", "observation", "workers", "security"}
opens = function(controls, "proc_open_attempts")
called = [ast.unparse(node.func) for node in ast.walk(opens) if isinstance(node, ast.Call)]
assert "os.open" in called and "os.close" in called
assert not {"os.read", "os.pread", "open", "Path.read_bytes", "Path.read_text"} & set(called)
assert 'init_globals={\'public_observation_clock\': SystemClock()}' in before["tests/unit/brain/fakecli/__init__.py"].decode()
assert "clock=globals().get(\"public_observation_clock\")" in before["tests/unit/brain/fakecli/fake_cli.py"].decode()
constructor_guards = []
for name in ("_native_composed_security_case", "_b6_start_worker"):
    node = function(fixture, name)
    first_try = next(index for index, child in enumerate(node.body) if isinstance(child, ast.Try))
    premature = [ast.unparse(call.func) for statement in node.body[:first_try]
                 for call in ast.walk(statement) if isinstance(call, ast.Call)
                 and ast.unparse(call.func) in {"os.pipe2", "socket.socket"}]
    assert not premature, (name, "owned resource acquired before its cleanup try", premature)
    constructor_guards.append({"function": name, "raw_pipe_socket_acquisitions_before_owned_try": 0})
debug = function(controls, "root_debug")
owned_stack = next(node for node in debug.body if isinstance(node, ast.With) and any(
    isinstance(item.context_expr, ast.Call) and ast.unparse(item.context_expr.func) == "ExitStack"
    for item in node.items
))
callbacks = [ast.unparse(node.value) for node in owned_stack.body if isinstance(node, ast.Expr)
             and isinstance(node.value, ast.Call) and ast.unparse(node.value.func) == "owned.callback"]
assert callbacks == ["owned.callback(os.close, saved_out)", "owned.callback(os.dup2, saved_out, 1)",
                     "owned.callback(os.close, saved_err)", "owned.callback(os.dup2, saved_err, 2)"]

checks = []
for name, raw in before.items():
    for command, flags in (("check", ["--output-format", "json"]), ("format", ["--check"])):
        args = [str(REPO / ".venv/Scripts/ruff.exe"), command, "--stdin-filename", name, *flags, "-"]
        result = subprocess.run(args, input=raw, capture_output=True, cwd=SHADOW)
        checks.append({"tool": "ruff-" + command, "path": name, "command": args,
                       "returncode": result.returncode, "stdout": result.stdout.decode(), "stderr": result.stderr.decode()})
mypy = [str(REPO / ".venv/Scripts/mypy.exe"), "--config-file", "pyproject.toml", "--cache-dir", str(ROOT / "mypy-cache"), *NAMES]
result = subprocess.run(mypy, capture_output=True, cwd=SHADOW)
checks.append({"tool": "strict-mypy", "source_files": 9, "command": mypy, "returncode": result.returncode,
               "stdout": result.stdout.decode(), "stderr": result.stderr.decode()})
after = {name: (SHADOW / name).read_bytes() for name in NAMES}
assert before == after, "CACHE producer source moved during its read-only static audit"
assert sha(FROZEN.read_bytes()) == FROZEN_SHA
report = {
    "format": "p7.b6.security-r2.integrated-nine-static.v1",
    "source_frozen_parent_manifest_sha256": FROZEN_SHA,
    "development_static_only": True, "product_imports_or_tests_executed": False,
    "tracked_or_peer_source_writes": False, "frozen_packet_modified": False,
    "source_before_after_held": True,
    "source": {name: {"sha256": sha(raw), "bytes": len(raw), "ast": "PARSED"} for name, raw in before.items()},
    "interoperability": {
        "native_fixture_pin_matches": True,
        "driver_read_keys_equal_Gate_read_keys": True,
        "surface_summary_keys_equal_Gate_poison_keys": True,
        "native_target_check_keys_equal_Gate_target_keys": True,
        "proc_open_only_no_content_read_call": True,
        "driver_surface_set_matches_four_original_readers": True,
        "original_SystemClock_injected_only_in_public_launcher_branch": True,
        "partial_constructor_ownership_guards": constructor_guards,
        "root_debug_restore_close_callbacks_registered_per_dup": True,
        "cleanup_error_contract_checked_from_source": {
            "listener_failures_collected_independently": True,
            "FD_close_attempted_after_listener_failures": True,
            "original_role_close_attempts_each_nonnegative_FD_on_OSError": True,
            "primary_exception_preserved_with_constant_note": True,
            "cleanup_failure_propagates_when_primary_is_absent": True,
            "no_cleanup_success_receipt_is_synthesized": True,
        },
        "manual_source_relations_checked": [
            "guard precedes the ready packet; runner pauses after original client/BrainRunner construction",
            "Root target-check pair brackets attacker opens while the original runner pidfd remains held",
            "driver raw stdin SHA is the same actual one-read SHA exported by the original observation",
            "four Root-owned log descriptors are read after the three worker writers are reaped",
            "aggregate metadata serialization uses identical canonical JSON settings",
            "actual reader UID/PID and known source PID agree with the Gate's per-surface relations",
        ],
        "source_findings": [],
        "resolved_static_findings": [
            {"id": "R2-FD-CONSTRUCTOR-OWNERSHIP", "function": "_native_composed_security_case",
             "resolution": "sentinel-owned pipe/socket declarations; all acquisition inside the existing try; finally closes only acquired resources"},
            {"id": "R2-START-PIPE-CONSTRUCTOR-OWNERSHIP", "function": "_b6_start_worker",
             "resolution": "both pipe pairs acquired inside the existing try; all four FDs use unowned sentinels until assigned"},
            {"id": "R2-ROOT-DEBUG-DUP-OWNERSHIP", "function": "root_debug",
             "resolution": "ExitStack registers close and restore callbacks after each successful dup; logger cleanup remains in finally"},
        ],
        "independent_source_review_granted": False,
    },
    "checks": checks,
    "verdict": "GREEN" if all(row["returncode"] == 0 for row in checks) else "RED",
    "qualification": None, "runtime": "UNRUN", "phase_accepted": False,
}
out = ROOT / "INTEGRATED_STATIC_NINE.json"
out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"verdict": report["verdict"], "source_files": 9, "checks": len(checks),
                  "mypy": result.stdout.decode().strip(), "report_sha256": sha(out.read_bytes())}))
assert report["verdict"] == "GREEN"
