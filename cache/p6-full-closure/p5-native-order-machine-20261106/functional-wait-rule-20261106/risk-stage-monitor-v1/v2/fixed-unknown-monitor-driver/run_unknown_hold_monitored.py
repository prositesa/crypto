"""Closed pinned peer DATA component driver. Final source pins and review required."""

from pathlib import Path
import ast
import builtins
import hashlib
from types import ModuleType
import json
import os
import stat
import subprocess
import sys
import time
import zipfile

ROOT = Path("C:/Users/NSDAA/CRYPTO")
HERE = (
    ROOT
    / ".cache/p6-full-closure/p5-native-order-machine-20261106/functional-wait-rule-20261106/risk-stage-monitor-v1/v2/fixed-unknown-monitor-driver"
)
ARCHIVE = ROOT / ".cache/p6-full-closure/p5-native-order-machine-20261106/functional-wait-rule-20261106/unknown-hold-enum-diagnostic-v1/FROZEN-1F35CDA8A"
HEAD = "1f35cda8a4ecdd81943141e9da17eb79f711cd4f"
ZIP_PIN = "a786f718094be90b4186ce8593ae08327a50dc4d6a65dba2d8fcbb92c60dab31"
MANIFEST_PIN = "c8f1e6738e75829a2ef9562e87dc52b02baebeb32961103959601f82f84e0779"
FILE_COUNT = 2149
IMAGE = "trader-linux-test:c4c2f8cdce5c"
IMAGE_ID = "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
LABEL = "P5-E2-UNKNOWN-HOLD-STAGE-DIAG-V2-1F35"
TEST = "tests/unit/adapters/test_gate_face_send_window.py"
TEST_PIN = "0d3934900ffb063137db2bba1d4ca644654c18b8962adc5ec04b24df6103ddb8"
INNER_PIN = "a2c011a13ce1bcf28e13b0f0ad2f64a4874cd650e0587d0c7f10df8d68b1ce9a"
CASES = ("ack", "terminal_late", "unknown_hold", "foreign", "corrupt")
FALSE_FIELDS = (
    "actual_safebox_guard",
    "actual_core_uid1001",
    "clock_epoch_proof",
    "factory_accepted",
    "live_accepted",
    "phase_accepted",
)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def docker(*args):
    return subprocess.check_output(("docker", *args), encoding="utf-8").strip()


def capture_source():
    assert ARCHIVE is not None and HEAD and ZIP_PIN and MANIFEST_PIN and (FILE_COUNT > 0), (
        "FINAL_ROOT_SOURCE_BINDING_REQUIRED"
    )
    assert ARCHIVE.resolve().is_relative_to(ROOT.resolve())
    assert sha(ARCHIVE / "producer-inventory.json") == MANIFEST_PIN
    value = json.loads((ARCHIVE / "producer-inventory.json").read_text(encoding="utf-8"))
    assert set(value) == {"head", "files", "archive_sha256"}
    assert value["head"] == HEAD and value["archive_sha256"] == ZIP_PIN
    assert len(value["files"]) == FILE_COUNT and value["files"][TEST] == TEST_PIN
    assert sha(ARCHIVE / "frozen.zip") == ZIP_PIN
    entries = subprocess.check_output(("git", "ls-tree", "-rz", HEAD), cwd=ROOT).split(b"\x00")
    blobs = {}
    for entry in entries:
        if not entry:
            continue
        fields, name = entry.split(b"\t", 1)
        mode, kind, oid = fields.decode("ascii").split()
        assert kind == "blob" and mode in {"100644", "100755"}
        decoded = name.decode("utf-8")
        assert decoded not in blobs
        blobs[decoded] = oid
    assert set(blobs) == set(value["files"])
    with zipfile.ZipFile(ARCHIVE / "frozen.zip") as bundle:
        members = bundle.infolist()
        assert len({member.filename for member in members}) == len(members)
        assert bundle.comment.decode("ascii") == HEAD
        assert {member.filename for member in members if not member.is_dir()} == set(blobs)
        for name, oid in blobs.items():
            data = bundle.read(name)
            assert (
                hashlib.sha1(
                    b"blob " + str(len(data)).encode() + b"\x00" + data, usedforsecurity=False
                ).hexdigest()
                == oid
            )
            assert hashlib.sha256(data).hexdigest() == value["files"][name]
    return value


def identities(manifest):
    assert ARCHIVE is not None
    source = ARCHIVE / "source"
    assert source.is_dir() and (not source.is_symlink())
    files = set()
    for current, directories, leaves in os.walk(source, followlinks=False):
        parent = Path(current)
        assert all((not (parent / name).is_symlink() for name in directories))
        for name in leaves:
            path = parent / name
            info = path.lstat()
            relative = path.relative_to(source).as_posix()
            assert stat.S_ISREG(info.st_mode) and (not path.is_symlink()) and (info.st_nlink == 1)
            assert relative in manifest["files"] and sha(path) == manifest["files"][relative]
            files.add(relative)
    assert files == set(manifest["files"])
    assert sha(ARCHIVE / "frozen.zip") == ZIP_PIN
    assert sha(ARCHIVE / "producer-inventory.json") == MANIFEST_PIN
    assert sha(HERE / "peer_inner.py") == INNER_PIN
    return True


RISK_CODES = frozenset(('NTC.STALE_MARKET_DATA', 'NTC.INVALID_PRICE', 'NTC.MISSING_ORDER_BOOK', 'NTC.ABNORMAL_LATENCY', 'NTC.EXCHANGE_INCONSISTENT', 'NTC.EXCHANGE_DEGRADED', 'NTC.NETWORK_DOWN', 'NTC.RECONCILIATION_PENDING', 'NTC.RECONCILIATION_FAILED', 'NTC.UNKNOWN_POSITION_STATE', 'NTC.SYMBOL_REDUCE_ONLY', 'NTC.CLOCK_SKEW', 'NTC.DB_CORRUPTION', 'NTC.AUDIT_UNWRITABLE', 'NTC.WITHDRAWAL_PERMISSION_DETECTED', 'NTC.AI_UNAVAILABLE', 'NTC.MALFORMED_AI_RESPONSE', 'NTC.LIVE_NOT_AUTHORIZED', 'RISK.LIMIT_LEVERAGE', 'RISK.LIMIT_POSITION_NOTIONAL', 'RISK.LIMIT_ACCOUNT_EXPOSURE', 'RISK.LIMIT_RISK_PER_TRADE', 'RISK.LIMIT_DAILY_LOSS', 'RISK.LIMIT_DRAWDOWN', 'RISK.LIMIT_OPEN_POSITIONS', 'RISK.LIMIT_CORRELATION', 'RISK.LIMIT_LIQUIDATION_BUFFER', 'RISK.LIMIT_OPEN_RISK', 'RISK.LIMIT_STAGE_ALLOCATION', 'RISK.INSUFFICIENT_MARGIN', 'RISK.POSITION_CONFLICT', 'RISK.STOP_ALREADY_CROSSED', 'RISK.NO_STOP', 'RISK.STOP_WRONG_SIDE', 'RISK.STOP_BEYOND_LIQUIDATION', 'RISK.REDUCE_ONLY_REQUIRED', 'RISK.SYMBOL_NOT_ACTIVE', 'RISK.SIZE_BELOW_MINIMUM', 'RISK.SIZE_CLIPPED', 'RISK.INV_NO_MARTINGALE', 'RISK.INV_LOSS_CHASING', 'RISK.DUPLICATE_INTENT', 'RISK.STALE_INTENT', 'RISK.CALC_FAILURE', 'RISK.LIMIT_CVAR', 'RISK.LIMIT_STRESS_LOSS', 'RISK.LIMIT_FAMILY', 'RISK.LIMIT_SECTOR', 'RISK.LIMIT_UNDERLYING', 'RISK.LIMIT_MARGIN_BUDGET', 'RISK.LIMIT_LOSS_VELOCITY', 'RISK.LIMIT_CONSECUTIVE_LOSSES', 'RISK.STOP_TOO_TIGHT', 'RISK.STATS_UNAVAILABLE', 'RISK.KELLY_NO_EDGE', 'RISK.KILL_SWITCH_ACTIVE', 'RISK.DELIVERY_TOO_CLOSE', 'RISK.SESSION_CLOSED', 'RISK.FAMILY_NOT_ALLOWED', 'RISK.ACCOUNT_MODE_UNSUPPORTED', 'RISK.STATE_NOT_RESTORED', 'RISK.PRICE_OUT_OF_BAND', 'RISK.TAKE_PROFIT_WRONG_SIDE', 'RISK.LIQUIDITY_UNKNOWN', 'RISK.VOLUME_TOO_LOW', 'RISK.SPREAD_TOO_WIDE', 'RISK.DEPTH_TOO_THIN', 'RISK.LISTING_COOLDOWN', 'RISK.NO_BRAIN_AUTHORITY', 'MODE.STAGE_NOT_ELIGIBLE', 'MODE.BOOK_DISABLED', 'SYS.INTERNAL_FAULT', 'SYS.CONFIG_INVALID', 'SYS.CLASS_VIOLATION', 'SYS.AUDIT_WRITE_FAILED', 'RISK.UNDERLYING_HELD_ON_OTHER_VENUE', 'RISK.VENUE_NOT_ACTIVE', 'RISK.VENUE_HALTED', 'RISK.VENUE_MISMATCH', 'RISK.INSTRUMENT_UNMAPPED', 'RISK.ROUTE_NO_ELIGIBLE_VENUE', 'RISK.ROUTE_DISLOCATED', 'NTC.VENUE_STATE_UNKNOWN', 'NTC.GUARD_UNAVAILABLE', 'NTC.GUARD_BLOCKED', 'RISK.CEILING_HEADROOM', 'RISK.LIMIT_COIN_COLLATERAL', 'RISK.SETTLEMENT_BASIS_EXTREME', 'NTC.SETTLEMENT_FX_UNKNOWN', 'NTC.SETTLEMENT_BASIS_TWO_LEG', 'RISK.INSTRUMENT_DISLOCATED', 'RISK.VENUE_POSITION_CAP', 'RISK.SYMBOL_LOCKED_MANUAL', 'RISK.STOP_LOOSENING_REFUSED', 'NTC.MISSING_PROTECTION', 'NTC.SYMBOL_FROZEN', 'NTC.STOP_LIVE_ACTIVE', 'NTC.EMERGENCY_ACTIVE', 'NTC.EXCESSIVE_SLIPPAGE', 'EXCH.REJECTED_FILTER', 'EXCH.REJECTED_MARGIN', 'EXCH.REJECTED_REDUCE_ONLY', 'EXCH.REJECTED_OTHER', 'EXCH.RETRYABLE_FAILURE', 'EXCH.RATE_LIMITED', 'EXCH.AUTH_OR_CLOCK', 'EXCH.STATE_CONFLICT', 'EXCH.INDETERMINATE', 'EXCH.SYMBOL_RESTRICTED', 'EXCH.ACCOUNT_RESTRICTED', 'MODE.WIND_DOWN_REDUCE_ONLY', 'EXCH.GATE_REFUSED', 'NTC.GATE_DOWN', 'NTC.SAFEBOX_KEY_MISSING', 'NTC.GUARD_BACKSTOP', 'NTC.RELAY_PATH'))


def report_valid(report):
    return (type(report) is dict
        and set(report)=={"status","test_sha256","scratch_removed","accepted","arm_accepted","image_accepted","phase_accepted"}
        and report["status"]=="UNKNOWN_HOLD_DIAGNOSTIC_RETIREMENT_ONLY"
        and report["test_sha256"]==TEST_PIN and report["scratch_removed"] is True
        and all(report[k] is False for k in ("accepted","arm_accepted","image_accepted","phase_accepted")))


def observation_valid(value):
    return (type(value) is dict and set(value)=={"case","decision","reason_codes"}
        and value["case"]=="unknown_hold" and value["decision"]=="REJECTED"
        and type(value["reason_codes"]) is list and 0<len(value["reason_codes"])<=len(RISK_CODES)
        and all(type(c) is str and c in RISK_CODES for c in value["reason_codes"]))


def failure_valid(value):
    return (type(value) is dict
        and set(value)=={"status","class","owned_assertion","has_cause","has_context","is_group"}
        and value["status"]=="UNKNOWN_HOLD_DIAGNOSTIC_FINAL_FAILURE"
        and value["class"]=="AssertionError" and value["owned_assertion"] is True
        and value["has_cause"] is False and value["has_context"] is False and value["is_group"] is False)


MONITOR_FUNCTIONS = frozenset(("_evaluate_fault", "_decide", "_judge", "_unit", "_settle", "_record", "_increase", "_increase_view", "_derived", "_verified", "_bind"))
MONITOR_STAGES = frozenset(("request", "book", "snapshot", "collection", "binding", "classification", "reduction", "increasing-view", "evaluation", "record", "publication", "publication-attempts"))
def monitor_valid(report):
    if type(report) is not dict or set(report)!={"status","events","started","unavailable","overflow","cleanup_confirmed","accepted","phase_accepted"}:
        return False
    if (report["status"]!="UNKNOWN_HOLD_RISK_STAGE_DIAGNOSTIC_ONLY" or report["started"] is not True
        or report["unavailable"] is not False or report["overflow"] is not False or report["cleanup_confirmed"] is not True
        or report["accepted"] is not False or report["phase_accepted"] is not False):
        return False
    if type(report["events"]) is not list or len(report["events"])>32:
        return False
    for row in report["events"]:
        if type(row) is not dict or row.get("function") not in MONITOR_FUNCTIONS:
            return False
        if row.get("event")=="FAULT_STAGE":
            if set(row)!={"event","function","stage"} or row["function"]!="_evaluate_fault" or row["stage"] not in MONITOR_STAGES:
                return False
        elif row.get("event") in ("RAISE","UNWIND"):
            if set(row)!={"event","function","exception_class"}:
                return False
            name=row["exception_class"]
            if type(name) is not str or len(name)>64 or not name.isascii() or not name.isidentifier():
                return False
        else:
            return False
    return True


def main():
    assert sys.argv[1:] == [], "NO_COMMAND_PATH_FD_OR_TARGET_ARGUMENTS"
    manifest = capture_source()
    assert identities(manifest)
    assert ARCHIVE is not None
    source = ARCHIVE / "source"
    tree = ast.parse((source / TEST).read_text(encoding="utf-8"))
    assert any(
        (
            isinstance(node, ast.FunctionDef) and node.name == "_root_native_gate_data_cases"
            for node in tree.body
        )
    )
    declaration = next(
        (
            node
            for node in tree.body
            if isinstance(node, ast.Assign)
            and any(
                (
                    isinstance(target, ast.Name) and target.id == "_ROOT_NATIVE_GATE_CASES"
                    for target in node.targets
                )
            )
        )
    )
    assert ast.literal_eval(declaration.value) == CASES
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and (node.func.attr == "parametrize")
        ):
            names = ast.literal_eval(node.args[0])
            names = names.split(",") if isinstance(names, str) else names
            assert "request" not in [name.strip() for name in names]
    assert docker("image", "inspect", IMAGE, "--format", "{{.Id}}") == IMAGE_ID
    own_filter = "label=trader.linux-gate.label=" + LABEL
    assert not docker("ps", "-aq", "--filter", own_filter)
    output = HERE / LABEL
    output.mkdir(exist_ok=False)
    sys.dont_write_bytecode = True
    # Compile the exact captured and hashed bytes; never reopen a loader path or read pyc.
    gate_name = "peer_original_frozen_gate"
    assert gate_name not in sys.modules
    gate_path = source / "scripts/linux_gate.py"
    gate_bytes = gate_path.read_bytes()
    assert hashlib.sha256(gate_bytes).hexdigest() == manifest["files"]["scripts/linux_gate.py"]
    gate_tree = ast.parse(gate_bytes)
    for node in gate_tree.body:
        if isinstance(node, ast.Import):
            assert all(alias.name.split(".")[0] in sys.stdlib_module_names for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0 and node.module is not None
            assert node.module.split(".")[0] in sys.stdlib_module_names
    def host_import(name, globals=None, locals=None, fromlist=(), level=0):
        # Only the trusted host stdlib may be imported by executed gate code.
        if level != 0 or name.split(".")[0] not in sys.stdlib_module_names:
            raise ImportError("CAPTURED_HOST_GATE_NONSTDLIB_IMPORT_REFUSED")
        return builtins.__import__(name, globals, locals, fromlist, level)

    gate = ModuleType(gate_name)
    gate.__file__ = str(gate_path)
    gate.__dict__["__builtins__"] = dict(vars(builtins), __import__=host_import)
    sys.modules[gate_name] = gate
    try:
        exec(compile(gate_bytes, str(gate_path), "exec"), gate.__dict__)
    except BaseException:
        del sys.modules[gate_name]
        raise
    code = (HERE / "peer_inner.py").read_text(encoding="utf-8")
    command = (gate.VENV_PYTHON, "-I", "-B", "-c", code)
    container = gate.ContainerSpec(
        image=IMAGE,
        command=gate.inner_command("run", rest=command),
        user="0:0",
        mounts=(gate.source_mount(source), gate.Mount(target=gate.SCRATCH)),
        labels=(
            (gate.LABEL_KEY, "1"),
            (gate.LABEL_KEY + ".label", LABEL),
            (gate.LABEL_KEY + ".step", "unknown-hold-diagnostic"),
        ),
    )
    result = {
        "state": "RUNNING_DIAGNOSTIC_ONLY",
        "head": HEAD,
        "source_files": FILE_COUNT,
        "source_zip_sha256": ZIP_PIN,
        "manifest_sha256": MANIFEST_PIN,
        "image_before": IMAGE_ID,
        "driver_sha256": sha(Path(__file__)),
        "inner_sha256": INNER_PIN,
        "all_git_blobs_match": True,
        "accepted": False,
        "arm_accepted": False,
        "phase_accepted": False,
    }
    result_path = output / "result.json"
    result_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    completed = None
    failures = []
    checks = {}
    started = time.perf_counter()
    try:
        completed = gate.run_container(container, output / "raw.log", 180)
    except BaseException as error:
        failures.append({"stage": "original_gate_run", "class": type(error).__name__})
    finally:
        for name, operation in (
            ("source_after", lambda: identities(manifest)),
            ("image_after", lambda: docker("image", "inspect", IMAGE, "--format", "{{.Id}}")),
            ("owned_containers_after", lambda: docker("ps", "-aq", "--filter", own_filter)),
        ):
            try:
                checks[name] = operation()
            except BaseException as error:
                failures.append({"stage": name, "class": type(error).__name__})
    native = completed.result if completed is not None else None
    reports = []
    observations = []
    final_failures = []
    monitor_reports = []
    raw = output / "raw.log"
    for line in (
        raw.read_text(encoding="utf-8", errors="replace").splitlines() if raw.exists() else []
    ):
        if line.startswith("NATIVE_PEER_RISK_ENUM "):
            try:
                observations.append(json.loads(line[len("NATIVE_PEER_RISK_ENUM "):]))
            except ValueError:
                observations.append(None)
        if line.startswith("{"):
            try:
                value = json.loads(line)
            except ValueError:
                continue
            if (
                type(value) is dict
                and value.get("status") == "UNKNOWN_HOLD_DIAGNOSTIC_RETIREMENT_ONLY"
            ):
                reports.append(value)
            if type(value) is dict and value.get("status")=="UNKNOWN_HOLD_DIAGNOSTIC_FINAL_FAILURE":
                final_failures.append(value)
            if type(value) is dict and value.get("status")=="UNKNOWN_HOLD_RISK_STAGE_DIAGNOSTIC_ONLY":
                monitor_reports.append(value)
    qualified = (
        completed is not None
        and type(completed.exit_code) is int
        and (completed.exit_code == 1)
        and (not completed.timed_out)
        and (not failures)
        and (
            checks == {"source_after": True, "image_after": IMAGE_ID, "owned_containers_after": ""}
        )
        and (type(native) is dict)
        and (set(native) == {"started_utc", "machine", "python", "max_rss_kib", "steps"})
        and (native["machine"] == "x86_64")
        and (native["python"] == "3.14.8")
        and (set(native["steps"]) == {"snapshot", "install", "run"})
        and all(type(native["steps"][name].get("exit")) is int and native["steps"][name]["exit"] == expected
                for name,expected in (("snapshot",0),("install",0),("run",1)))
        and (native["steps"]["snapshot"].get("files") == FILE_COUNT)
        and (native["steps"]["snapshot"].get("skipped") == 0)
        and (len(reports) == 1)
        and report_valid(reports[0])
        and len(observations)==1 and observation_valid(observations[0])
        and len(final_failures)==1 and failure_valid(final_failures[0])
        and len(monitor_reports)==1 and monitor_valid(monitor_reports[0])
    )
    result.update(
        state="DIAGNOSTIC_ONLY_MONITORED_CONTEXT" if qualified else "DIAGNOSTIC_UNQUALIFIED",
        qualified=False,
        diagnostic_observation_qualified=qualified,
        observations=observations,
        final_failures=final_failures,
        monitor_reports=monitor_reports,
        cause_proven=False,
        seconds=time.perf_counter() - started,
        native=native,
        reports=reports,
        failures=failures,
        checks=checks,
        exit=completed.exit_code if completed is not None else None,
        timed_out=completed.timed_out if completed is not None else None,
        raw_sha256=sha(raw) if raw.exists() else None,
    )
    result_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result), flush=True)
    return 0 if qualified else 1


if __name__ == "__main__":
    raise SystemExit(main())
