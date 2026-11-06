"""Fixed unknown_hold diagnostic only; no case or Guard approval."""

import hashlib
import json
import os
import platform
import stat
import sys
from pathlib import Path

TEST = "tests/unit/adapters/test_gate_face_send_window.py"
TEST_PIN = "0d3934900ffb063137db2bba1d4ca644654c18b8962adc5ec04b24df6103ddb8"
CASES = ("unknown_hold",)
FALSE_FIELDS = (
    "actual_safebox_guard",
    "actual_core_uid1001",
    "clock_epoch_proof",
    "factory_accepted",
    "live_accepted",
    "phase_accepted",
)
assert sys.argv[1:] == []
assert os.getresuid() == (0, 0, 0) and os.getpid() > 0
assert platform.machine() == "x86_64" and sys.version_info[:3] == (3, 14, 8)
assert hashlib.sha256((Path("/work") / TEST).read_bytes()).hexdigest() == TEST_PIN
assert not os.path.lexists("/run/trader-sbox")
scratch = Path("/scratch/native-order-machine-peer-data")
assert not os.path.lexists(scratch)
os.umask(63)
scratch.mkdir(mode=448)
info = scratch.lstat()
assert stat.S_ISDIR(info.st_mode) and info.st_uid == info.st_gid == 0
assert stat.S_IMODE(info.st_mode) == 448
identity = (info.st_dev, info.st_ino)
sys.path.insert(0, "/work")
import asyncio
from tempfile import TemporaryDirectory
from tests.unit.adapters.test_gate_face_send_window import _root_native_gate_data_case
from tests.unit.store.test_order_machine import native_machine_risk

import sys


class RiskStageMonitor:
    TOOL = 4
    NAME = "closed-unknown-hold-risk-stage-v1"
    STAGES = frozenset(("request", "book", "snapshot", "collection", "binding", "classification", "reduction", "increasing-view", "evaluation", "record", "publication", "publication-attempts"))

    def __init__(self, owner, methods, helpers):
        self.owner = owner
        self.codes = tuple((getattr(type(owner), name).__code__, name) for name in methods)
        self.codes += tuple((function.__code__, name) for name, function in helpers.items())
        self.stage_code = getattr(type(owner), "_evaluate_fault").__code__
        self.method_codes = tuple(getattr(type(owner), name).__code__ for name in methods)
        self.rows = []
        self.overflow = False
        self.unavailable = False
        self.owned = False
        self.started = False
        self.cleanup_errors = []

    def append(self, row):
        if len(self.rows) < 32:
            self.rows.append(row)
        else:
            self.overflow = True

    def start_event(self, code, offset):
        if code is not self.stage_code:
            return
        try:
            frame = sys._getframe(1)
            if frame.f_code is not code or frame.f_locals.get("self") is not self.owner:
                return
            stage = frame.f_locals.get("stage")
            if type(stage) is str and stage in self.STAGES:
                self.append({"event": "FAULT_STAGE", "function": "_evaluate_fault", "stage": stage})
            else:
                self.unavailable = True
        except Exception:
            self.unavailable = True

    def exception_event(self, event, code, error):
        label = next((name for retained, name in self.codes if retained is code), None)
        if label is None:
            return
        try:
            # This frame is the actual monitored producer, never a caller-supplied receipt.
            frame = sys._getframe(2)
            if frame.f_code is not code:
                self.unavailable = True
                return
            if any(retained is code for retained in self.method_codes) and frame.f_locals.get("self") is not self.owner:
                return
            name = type(error).__name__
            if not name.isascii() or not name.isidentifier() or len(name) > 64:
                name = "UNKNOWN_CLASS"
            self.append({"event": event, "function": label, "exception_class": name})
        except Exception:
            self.unavailable = True

    def raise_event(self, code, offset, error):
        self.exception_event("RAISE", code, error)

    def unwind_event(self, code, offset, error):
        self.exception_event("UNWIND", code, error)

    def start(self):
        monitor = sys.monitoring
        if monitor.get_tool(self.TOOL) is not None:
            self.unavailable = True
            return
        try:
            monitor.use_tool_id(self.TOOL, self.NAME)
            self.owned = True
            monitor.register_callback(self.TOOL, monitor.events.PY_START, self.start_event)
            monitor.register_callback(self.TOOL, monitor.events.RAISE, self.raise_event)
            monitor.register_callback(self.TOOL, monitor.events.PY_UNWIND, self.unwind_event)
            monitor.set_local_events(self.TOOL, self.stage_code, monitor.events.PY_START)
            # RAISE/PY_UNWIND are global-only; callbacks filter exact captured producer Code identities.
            monitor.set_events(self.TOOL, monitor.events.RAISE | monitor.events.PY_UNWIND)
            self.started = True
        except Exception:
            self.unavailable = True
            self.stop()

    def stop(self):
        if not self.owned:
            return
        monitor = sys.monitoring
        if monitor.get_tool(self.TOOL) != self.NAME:
            self.unavailable = True
            self.cleanup_errors.append("TOOL_IDENTITY_CHANGED")
            return
        operations = [lambda: monitor.set_events(self.TOOL, 0),
                      lambda: monitor.set_local_events(self.TOOL, self.stage_code, 0)]
        operations.extend(lambda event=event: monitor.register_callback(self.TOOL, event, None)
                          for event in (monitor.events.PY_START, monitor.events.RAISE, monitor.events.PY_UNWIND))
        operations.append(lambda: monitor.free_tool_id(self.TOOL))
        pending = None
        for operation in operations:
            try:
                operation()
            except BaseException as error:
                self.unavailable = True
                self.cleanup_errors.append(type(error).__name__)
                if not isinstance(error, Exception) and pending is None:
                    pending = error
        self.owned = monitor.get_tool(self.TOOL) == self.NAME
        if pending is not None:
            raise pending

    def report(self):
        return {"status": "UNKNOWN_HOLD_RISK_STAGE_DIAGNOSTIC_ONLY", "events": list(self.rows),
                "started": self.started, "unavailable": self.unavailable, "overflow": self.overflow,
                "cleanup_confirmed": not self.owned and not self.cleanup_errors,
                "accepted": False, "phase_accepted": False}

monitor = None

def failure_metadata(error, owned_code, owned_line):
    last = error.__traceback__
    while last is not None and last.tb_next is not None:
        last = last.tb_next
    return {
        "status": "UNKNOWN_HOLD_DIAGNOSTIC_FINAL_FAILURE",
        "class": type(error).__name__,
        "owned_assertion": last is not None and last.tb_frame.f_code is owned_code and last.tb_lineno == owned_line,
        "has_cause": error.__cause__ is not None,
        "has_context": error.__context__ is not None,
        "is_group": isinstance(error, BaseExceptionGroup),
    }


def run_owned():
    global monitor
    try:
        with TemporaryDirectory(prefix="native-gate-data-", dir=scratch) as temporary:
            directory = Path(temporary)
            data = directory / "native"
            data.mkdir(mode=0o700)
            with native_machine_risk(data, requested_leverage=1) as risk:
                import trader.risk.engine as risk_module
                monitor = RiskStageMonitor(risk.engine,
                    ("_evaluate_fault", "_decide", "_judge", "_unit", "_settle", "_record", "_increase"),
                    {name: getattr(risk_module,name) for name in ("_increase_view", "_derived", "_verified", "_bind")})
                try:
                    monitor.start()
                    asyncio.run(_root_native_gate_data_case(scratch, "unknown_hold", directory, risk))
                finally:
                    monitor.stop()
        raise RuntimeError("DIAGNOSTIC_REFUSAL_NOT_REPRODUCED")
    finally:
        assert not os.path.lexists("/run/trader-sbox")
        assert not list(scratch.iterdir())
        after = scratch.lstat()
        assert (after.st_dev, after.st_ino) == identity
        assert stat.S_IMODE(after.st_mode) == 448 and after.st_uid == after.st_gid == 0
        scratch.rmdir()
        assert not os.path.lexists(scratch)
        assert hashlib.sha256((Path("/work") / TEST).read_bytes()).hexdigest() == TEST_PIN
        print(json.dumps({"status":"UNKNOWN_HOLD_DIAGNOSTIC_RETIREMENT_ONLY","test_sha256":TEST_PIN,
            "scratch_removed":True,"accepted":False,"arm_accepted":False,
            "image_accepted":False,"phase_accepted":False}),flush=True)

try:
    run_owned()
except BaseException as error:
    if monitor is not None:
        print(json.dumps(monitor.report()),flush=True)
    print(json.dumps(failure_metadata(error, _root_native_gate_data_case.__code__, 361)),flush=True)
    raise
