"""Standalone stdlib DATA proof, never the actual lock/CLI/SSH/deployer."""
import ast
import contextlib
from dataclasses import dataclass, fields
import copy
import hashlib
import json
from pathlib import Path
import shlex
import sys
from types import ModuleType, SimpleNamespace

BASE = Path(__file__).parent
SOURCE = BASE / "same_hold_original_api_DRAFT.py"
raw = SOURCE.read_bytes()
tree = ast.parse(raw.decode("utf-8"))
selected = [node for node in tree.body if isinstance(node, (ast.Import, ast.ImportFrom, ast.Assign, ast.FunctionDef))]
ns = {"__name__": "stdlib_data_only", "__file__": str(SOURCE)}
exec(compile(ast.Module(body=selected, type_ignores=[]), "<adapter-ast-only>", "exec"), ns)
checks = []

def check(name, condition):
    if not condition:
        raise AssertionError(name)
    checks.append(name)


def held_bytes():
    result = {}
    for path, expected in ns["PINS"].items():
        value = ns["_io"](path).read_bytes()
        actual = hashlib.sha256(value).hexdigest()
        check("named_public_pin:" + path.name, actual == expected)
        result[str(path)] = actual
    return result

# Execute ONLY the byte/AST-exact original Done declaration with stdlib
# dataclass. No original project module or Runner subprocess is imported/run.
done_raw = (BASE / "ORIGINAL_DONE_DECLARATION.py").read_bytes()
check("original_done_declaration_pin", hashlib.sha256(done_raw).hexdigest() == "6ebf1f1451a4af974e5abdc72df80b5a95f80c2e632a69ff036912698776e382")
done_name = "_stdlib_original_done_declaration_6e9e"
check("original_done_namespace_not_preexisting", done_name not in sys.modules)
done_module = ModuleType(done_name)
done_module.__dict__["dataclass"] = dataclass
sys.modules[done_name] = done_module
try:
    exec(compile(done_raw, "<original-Done-AST-only>", "exec"), done_module.__dict__)
    OriginalDone = done_module.Done
finally:
    if sys.modules.get(done_name) is done_module:
        del sys.modules[done_name]
check("original_done_exact_declared_fields", tuple(field.name for field in fields(OriginalDone)) == ("code", "out", "err"))
healthy_done = OriginalDone(0)
check("original_done_exact_defaults", healthy_done.out == b"" and healthy_done.err == b"" and healthy_done.ok is True)
check("original_done_no_completedprocess_aliases", not hasattr(healthy_done, "stdout") and not hasattr(healthy_done, "stderr"))
check("original_done_namespace_retired", done_name not in sys.modules)

before = held_bytes()
original_pins = ns["_pinned_inputs"]
original_noop = ns["_fresh_noop"]
original_io = ns["_io"]
original_validate_noop = ns["_validate_noop"]
core = ns["_within_original_hold"]


def core_case(mode, result_code=0):
    events = []
    active = False
    failure = RuntimeError("STDLIB_DATA_SENTINEL")
    result = (result_code, ["STDLIB_DATA_ORIGINAL_LINE"])

    @contextlib.contextmanager
    def held(ctx, wait_s, *, break_lock):
        nonlocal active
        check(mode + ":explicit_original_wait", wait_s == 137.5 and break_lock is False)
        events.append("acquire")
        if mode == "lock_busy":
            raise failure
        active = True
        try:
            yield
        finally:
            active = False
            events.append("release")

    def pins():
        check(mode + ":pins_inside_hold", active)
        events.append("pins")
        if mode == "pins_fail":
            raise failure
        return {}

    def fresh(cli, ctx):
        check(mode + ":noop_inside_hold", active)
        events.append("noop")
        if mode == "noop_fail":
            raise failure
        return "STDLIB_DATA_OBSERVATION"

    def command(ctx, args, host):
        check(mode + ":original_command_inside_hold", active)
        events.append("original_locked_command")
        if mode == "command_fail":
            raise failure
        return result

    ns["_pinned_inputs"], ns["_fresh_noop"] = pins, fresh
    fake_cli = SimpleNamespace(held_lock=held, locked_command=command)
    try:
        value = core(fake_cli, object(), object(), object(), 137.5)
    except BaseException as error:
        check(mode + ":same_exception_identity", error is failure)
    else:
        check(mode + ":unchanged_result_identity", value[0] is result)
        check(mode + ":returned_original_observation", value[1] == "STDLIB_DATA_OBSERVATION")
    expected = {
        "healthy": ["acquire", "pins", "noop", "original_locked_command", "release"],
        "nonzero": ["acquire", "pins", "noop", "original_locked_command", "release"],
        "pins_fail": ["acquire", "pins", "release"],
        "noop_fail": ["acquire", "pins", "noop", "release"],
        "command_fail": ["acquire", "pins", "noop", "original_locked_command", "release"],
        "lock_busy": ["acquire"],
    }[mode]
    check(mode + ":exact_once_sequence", events == expected and not active)
    return events

sequences = {mode: core_case(mode, 1 if mode == "nonzero" else 0) for mode in ("healthy", "nonzero", "pins_fail", "noop_fail", "command_fail", "lock_busy")}
ns["_pinned_inputs"], ns["_fresh_noop"] = original_pins, original_noop

expected_observation = {
    "format": "si9b.trader-pre-transfer-observation.v1",
    "status": "FRESH_ABSENCE_OBSERVED_DATA_ONLY",
    "data_before": ns["ORIGINAL_IDS"]["data"],
    "data_after": ns["ORIGINAL_IDS"]["data"],
    "observed": ns["ORIGINAL_IDS"],
}

def done(document=expected_observation, *, ok=True, err=b"", out=None):
    return OriginalDone(0 if ok else 1, json.dumps(document).encode("utf-8") if out is None else out, err)

check("noop_exact_original_id_projection", original_validate_noop(done()) == expected_observation)
bad = []
for name, value in [("nonzero", done(ok=False)), ("stderr", done(err=b"STDLIB_DATA")), ("oversize", done(out=b"x"*4097)), ("invalid_json", done(out=b"{"))]:
    bad.append((name, value))
for name in ("HOLD", "wrong_id", "extra"):
    value = copy.deepcopy(expected_observation)
    if name == "HOLD": value["status"] = "HOLD"
    if name == "wrong_id": value["observed"]["xfer"][1] += 1
    if name == "extra": value["unexpected"] = True
    bad.append((name, done(value)))
bad.extend([
    ("invalid_utf8", OriginalDone(0, b"\xff")),
    ("out_str_not_bytes", OriginalDone(0, "{}")),
    ("err_str_not_bytes", OriginalDone(0, b"{}", "")),
    ("out_bytearray_not_bytes", OriginalDone(0, bytearray(b"{}"))),
    ("code_bool_not_int", OriginalDone(False, b"{}")),
    ("code_float_not_int", OriginalDone(0.0, b"{}")),
    ("missing_out_native_field_type", OriginalDone(0, None)),
    ("missing_err_native_field_type", OriginalDone(0, b"{}", None)),
])

for name, value in bad:
    try:
        original_validate_noop(value)
    except RuntimeError:
        check("noop_refusal:" + name, True)
    else:
        check("noop_refusal:" + name, False)

# Exercise the actual new NoOp-envelope helper using only stub calls and the
# pinned public script bytes already read above; no subprocess or network.
noop_raw = original_io(ns["U"] / "pre_transfer_readonly_DRAFT.py").read_bytes()
envelope = {}
manifest = SimpleNamespace(host="trader@172.31.0.3", port=22)
ctx = SimpleNamespace(home=Path("STDLIB_DATA_HOME"), env={"DATA": "not-a-real-environment"})
def runner(argv, **kwargs):
    envelope.update(argv=argv, **kwargs)
    return done()
ctx.runner = runner
fake_cli = SimpleNamespace(
    load_manifest=lambda context, selected: manifest,
    quote_argv=shlex.join,
    openssh_tool=lambda context, name: "STDLIB_DATA_OPENSSH",
    ssh_argv=lambda selected, home, command, tool: [tool, selected.host, str(selected.port), command],
)
ns["_io"] = lambda path: SimpleNamespace(read_bytes=lambda: noop_raw)
try:
    result = original_noop(fake_cli, ctx)
finally:
    ns["_io"] = original_io
check("noop_envelope_one_original_runner", set(envelope) == {"argv", "env", "stdin", "timeout"})
check("noop_envelope_actual_source_bytes", envelope["stdin"] is noop_raw)
check("noop_envelope_original_120s", envelope["timeout"] == 120.0)
check("noop_envelope_same_environment_reference", envelope["env"] is ctx.env)
check("noop_envelope_target_only", envelope["argv"][1:3] == ["trader@172.31.0.3", "22"])
remote = shlex.split(envelope["argv"][-1])
check("noop_envelope_isolated_stdin_python", remote[:3] == ["python3", "-I", "-"])
check("noop_envelope_original_ids_not_adoption", json.loads(remote[3]) == ns["ORIGINAL_IDS"])
check("noop_envelope_projection", result[1] == expected_observation)
check("noop_envelope_original_done_type", type(result[0]) is OriginalDone)
check("noop_envelope_original_raw_out", type(result[0].out) is bytes and json.loads(result[0].out) == expected_observation)

adapter_sha = hashlib.sha256(raw).hexdigest()
ack = {
    "format": ns["ACK_FORMAT"], "scope": ns["SCOPE"], "adapter_sha256": adapter_sha,
    "cli_head": ns["CLI_HEAD"], "cli_sha256": ns["PINS"][ns["CLI"]],
    "candidate_sha256": ns["PINS"][ns["R"] / ns["SELECTED"]],
    "default_manifest_sha256": ns["PINS"][ns["R"] / ".cache/sync-router/manifest.json"],
    "noop_sha256": ns["PINS"][ns["U"] / "pre_transfer_readonly_DRAFT.py"],
    "bootstrap_receipt_sha256": ns["PINS"][ns["U"] / "ROOT_ACTUAL_DIRECTORY_BOOTSTRAP.json"],
    "original_directory_ids": ns["ORIGINAL_IDS"], "target": "trader@172.31.0.3:22",
    "single_attempt": True, "lock_wait_s": 137.5,
}
ns["_validate_ack"](ack, adapter_sha, 137.5)
check("ack_exact_future_schema_data_only", True)
for field, replacement in [("format", "OLD_REARM_ACK"), ("target", "trader@172.31.0.2:22"), ("single_attempt", False), ("adapter_sha256", "0"*64), ("lock_wait_s", 60.0)]:
    altered = copy.deepcopy(ack); altered[field] = replacement
    try: ns["_validate_ack"](altered, adapter_sha, 137.5)
    except ValueError: check("ack_refusal:"+field, True)
    else: check("ack_refusal:"+field, False)
try: ns["_validate_ack"](ack, adapter_sha, True)
except ValueError: check("ack_refusal:bool_wait", True)
else: check("ack_refusal:bool_wait", False)

# Only a new stdlib DATA module is executed, never the original project CLI.
name = "_root_frozen_sync_state_6e9e_single_adapter"
check("stdlib_module_name_initially_free", name not in sys.modules)
with ns["_original_cli"](b"VALUE = 'STDLIB_DATA_ONLY'\n") as module:
    check("stdlib_data_module_installed", sys.modules.get(name) is module and module.VALUE == "STDLIB_DATA_ONLY")
check("stdlib_data_module_cleanup", name not in sys.modules)
failure = KeyboardInterrupt("STDLIB_DATA_ONLY")
try:
    with ns["_original_cli"](b"VALUE = None\n"):
        raise failure
except BaseException as error:
    check("stdlib_module_original_error_preserved", error is failure)
check("stdlib_module_error_cleanup", name not in sys.modules)

core_ast = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "_within_original_hold")
calls = [node.func.attr for node in ast.walk(core_ast) if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)]
check("source_single_original_lock_and_command", calls.count("held_lock") == 1 and calls.count("locked_command") == 1)
forbidden = {"main", "dispatch", "deploy", "remote_hashes", "scp", "unlink", "kill", "terminate"}
all_calls = {node.func.attr for node in ast.walk(tree) if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)}
check("source_no_nested_or_manual_producer", not (all_calls & forbidden))
check("source_direct_cli_is_hold_only", isinstance(tree.body[-1], ast.If) and isinstance(tree.body[-1].body[0], ast.Raise))
after = held_bytes()
check("all_named_public_inputs_held", before == after)
check("adapter_held", SOURCE.read_bytes() == raw)
report = {
    "status": "STDLIB_ORIGINAL_DONE_AST_MECHANISM_PROOF_ONLY",
    "source_sha256": adapter_sha,
    "checks": checks,
    "check_count": len(checks),
    "sequences": sequences,
    "named_public_inputs_before_after": before,
    "original_project_cli_imported": False,
    "original_done_declaration_sha256": hashlib.sha256(done_raw).hexdigest(),
    "all_runner_result_stubs_use_exact_original_done_class": True,
    "historical_83": "Preserved stub-only; NOT qualified for original Done ABI",
    "actual_lock_or_network_or_deploy": False,
    "no_existing_ACK_consumed": True,
    "limits": ["Stub DATA is not actual ownership/currentness/operator authority", "Original elapsed-wait defect and lack of FIFO remain OPEN", "No actual ACK, lock acquisition, NoOp, Entry test or transfer has occurred"],
}
(BASE / "STDLIB_ORIGINAL_DONE_PROOF.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
print(json.dumps({"status":report["status"],"checks":len(checks),"source_sha256":adapter_sha,"actual_operation":False},ensure_ascii=False))
