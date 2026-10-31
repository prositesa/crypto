from pathlib import Path
import ast
import hashlib
import json
import shutil
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")
base = Path("C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/account-custody-v1/clock-probe-root-first/ephemeral-observer-production-preflight-v1/source5/root-native-wrapper-v1")
old = base / "observer-diagnostic-v1"
new = base / "identity-field-diagnostic-v1"
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(old / "READY.json") == "417a959d8ab810a7e17a88decc7e55df7f6e79931e14ae4902a897261817e94b"
assert sha(old / "bound/P6-CLOCK-OBSERVER-DIAG-700533e4bd99/result.json") == "7c842402198d5a2990fc869f5584eaae9f9961442c079befa30a33afa2004bbb"
new.mkdir(exist_ok=False)
for name in ("finalize.py", "frozen_inputs.py", "requirements.json", "binding-request.json"):
    shutil.copyfile(old / name, new / name)
source = (old / "container_driver.template.py").read_text(encoding="utf-8")
original = ast.parse(source)
tree = ast.parse(source)
hook_source = '''
def identity_equality_trace():
    """Diagnostic-only closed equality masks, never values or arbitrary locals."""
    owner_pid = os.getpid()
    captures = 0
    expected = str(WORK / "deploy/router/brain_clock_probe.py")
    def trace(frame, event, _arg):
        nonlocal captures
        if os.getpid() != owner_pid:
            sys.settrace(None)
            return None
        code = frame.f_code
        if code.co_filename != expected or code.co_name != "_step" or code.co_firstlineno != 755:
            return None
        if event == "call":
            return trace
        if event != "line" or frame.f_lineno != 764:
            return trace
        captures += 1
        assert 1 <= captures <= 2
        # Exact two known locals at the frozen comparison checksite only.
        operation = frame.f_locals["self"]
        snapshot = frame.f_locals["snapshot"]
        assert type(operation) is frame.f_globals["PeerOperation"]
        assert type(snapshot) is frame.f_globals["_PeerSnapshot"]
        assert operation.stage in {"PRE", "POST"}
        identities, ticks = operation.base
        observed = snapshot.identities
        assert type(identities) is tuple and type(observed) is tuple
        assert len(identities) == len(observed) == 3
        assert all(type(row) is tuple and len(row) == 6 for row in (*identities, *observed))
        assert all(type(value) is int for row in (*identities, *observed) for value in row)
        assert type(ticks) is type(snapshot.start_ticks) is int
        mask = [[expected_value == actual_value for expected_value, actual_value in zip(a, b, strict=True)] for a, b in zip(identities, observed, strict=True)]
        print(json.dumps({
            "status": "CLOCK_IDENTITY_EQUALITY_DIAGNOSTIC",
            "stage": operation.stage,
            "rows": ["proc_root", "original_peer", "original_peer_ns"],
            "fields": ["dev", "ino", "mode", "uid", "gid", "nlink"],
            "identity_equal_mask": mask,
            "start_ticks_equal": ticks == snapshot.start_ticks,
            "guard_or_source_replaced": False,
            "raw_values_messages_or_locals_logged": False,
            "diagnostic_only": True,
        }), flush=True)
        # The original line executes next, with every comparison/guard unchanged.
        if not all(all(row) for row in mask) or ticks != snapshot.start_ticks:
            sys.settrace(None)
            return None
        return trace
    return trace
'''
hook = ast.parse(hook_source).body[0]
worker = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "worker")
calls = [i for i, n in enumerate(worker.body) if isinstance(n, ast.Expr) and isinstance(n.value, ast.Call) and isinstance(n.value.func, ast.Name) and n.value.func.id == "control"]
assert len(calls) == 1
index = calls[0]
replacement = ast.parse('''
assert sys.gettrace() is None
try:
    sys.settrace(identity_equality_trace())
    control()
finally:
    sys.settrace(None)
assert sys.gettrace() is None
''').body
worker.body[index:index + 1] = replacement
tree.body.insert(tree.body.index(worker), hook)
ast.fix_missing_locations(tree)
inner = ast.unparse(tree) + "\n"
compile(inner, "<identity-diagnostic>", "exec", dont_inherit=True)
(new / "container_driver.template.py").write_text(inner, encoding="utf-8", newline="\n")
outer = ast.parse((old / "runner.template.py").read_text(encoding="utf-8"))
main = next(n for n in outer.body if isinstance(n, ast.FunctionDef) and n.name == "main")
updates = [n for n in ast.walk(main) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Name) and n.func.value.id == "receipt" and n.func.attr == "update"]
assert len(updates) == 1
updates[0].keywords.append(ast.keyword(arg="identity_field_diagnostics", value=ast.parse('[value for value in objects if type(value) is dict and value.get("status") == "CLOCK_IDENTITY_EQUALITY_DIAGNOSTIC"]', mode="eval").body))
ast.fix_missing_locations(outer)
(new / "runner.template.py").write_text(ast.unparse(outer) + "\n", encoding="utf-8", newline="\n")
# Restore only instrumentation additions and prove every other inner statement exact.
restored = ast.parse(inner)
restored.body = [n for n in restored.body if not isinstance(n, ast.FunctionDef) or n.name != "identity_equality_trace"]
w = next(n for n in restored.body if isinstance(n, ast.FunctionDef) and n.name == "worker")
w.body[index:index + len(replacement)] = [ast.Expr(value=ast.Call(func=ast.Name(id="control", ctx=ast.Load()), args=[], keywords=[]))]
assert ast.dump(restored) == ast.dump(original)
pins = {name: sha(new / name) for name in ("container_driver.template.py", "runner.template.py", "frozen_inputs.py", "requirements.json")}
(new / "template-pins.json").write_text(json.dumps(pins, indent=2) + "\n", encoding="utf-8")
py = "C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe"
for name in ("container_driver.template.py", "runner.template.py"):
    completed = subprocess.run([py, "-I", "-B", "-m", "ruff", "check", "--no-cache", "--select", "E9,F", str(new / name)], capture_output=True, text=True, encoding="utf-8", check=False)
    (new / (name + ".ruff.json")).write_text(json.dumps({"exit": completed.returncode, "stdout": completed.stdout, "stderr": completed.stderr}, indent=2) + "\n", encoding="utf-8")
    assert completed.returncode == 0
subprocess.run([sys.executable, "-I", "-B", str(new / "finalize.py"), "--expected-binding-sha256", sha(new / "binding-request.json")], check=True)
prepared = json.loads((new / "bound/PREPARED.json").read_text(encoding="utf-8"))
command = prepared["execute_argv"]
command[-1] = "P6-CLOCK-OBSERVER-DIAG-FIELDS-7005"
ready = {
    "format": "p6.clock.identity-field-diagnostic.READY.v1",
    "state": "STATIC_PREPARED_NATIVE_UNRUN",
    "owner": "ROOT01a187fc/win-naji",
    "diagnostic_only": True, "qualified": False,
    "original_diagnostic_result": "7c842402198d5a2990fc869f5584eaae9f9961442c079befa30a33afa2004bbb",
    "scope": "One repeat of failed observer to capture exact equality mask at unchanged _step764 only. No production/test function replacement, no PRE consumption or substitution, no authority/stamp/guard relaxation. sys.settrace diagnostic overhead means never acceptance. Unknown field cause stays unknown until actual capture.",
    "privacy": "Only closed stage/row/field bool masks and start_ticks equality. Reads exact self/snapshot locals but never logs raw values, messages, arguments, arbitrary locals or proc text. Child disables inherited trace immediately.",
    "source": prepared["source"],
    "prepared_sha256": sha(new / "bound/PREPARED.json"),
    "execute_argv": command,
    "all_other_inner_AST_exact_after_instrumentation_restoration": True,
    "all_resources_source_stage_cleanup_caps_deadlines_V5_unchanged": True,
    "trace_restored_on_normal_and_error_paths": True,
    "native_calls": 1, "group_or_old_passes_replayed": False,
    "next": "ROOT records exact claim before once execution; wrapper remains exit1/qualifiedfalse.",
    "artifact_pins": {str(p.relative_to(new)).replace('\\', '/'): sha(p) for p in (new / "bound").iterdir() if p.is_file()},
}
(new / "READY.json").write_text(json.dumps(ready, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps({"READY_sha256": sha(new / "READY.json"), "prepared_sha256": ready["prepared_sha256"], "native_executed": False}))
