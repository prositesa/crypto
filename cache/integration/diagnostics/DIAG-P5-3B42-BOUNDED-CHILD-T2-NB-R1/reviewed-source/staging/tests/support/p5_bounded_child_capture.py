"""One unchanged real process test: original timeout buffers and retirement returns."""
from __future__ import annotations

from collections import Counter, deque
import hashlib
import inspect
import json
from pathlib import Path
import subprocess
import sys

import pytest

CASE = "tests/unit/scaffold/test_bounded_process_contracts.py::test_timeout_retires_actual_stdout_holding_grandchild_and_preserves_bytes_payload"
PREFIX = "P5-BOUNDED-CHILD "
PAYLOAD_CAP = 4096
ITEM_CAP = 16
ROW_CAP = 32
ERROR_CAP = 8
_ACTIVE = None


def field(value, name, default=None):
    try:
        return object.__getattribute__(value, name)
    except AttributeError:
        return default


def frame_for(code):
    frame = sys._getframe(1)
    try:
        while frame is not None and frame.f_code is not code:
            frame = frame.f_back
        return frame
    finally:
        del frame


def source_line(function, literal):
    lines, first = inspect.getsourcelines(function)
    found = [first + i for i, line in enumerate(lines) if literal in line]
    if len(found) != 1:
        raise ValueError("original observation line unavailable")
    return found[0]


class Capture:
    def __init__(self):
        self.tool = None
        self.prior_tools = None
        self.targets = {}
        self.lines = {}
        self.rows = deque(maxlen=ROW_CAP)
        self.counts = Counter()
        self.errors = []
        self.overflow = False
        self.sequence = 0
        self.retired = False
        self.source = None
        self.helper = None
        try:
            from tests.unit.scaffold import test_bounded_process_contracts as case
            from tests.unit.scaffold import test_hypothesis as helper

            test = case.test_timeout_retires_actual_stdout_holding_grandchild_and_preserves_bytes_payload
            self.helper = helper.run_bounded.__code__
            self.targets = {
                self.helper: "helper",
                test.__code__: "original_test",
                subprocess.Popen.__init__.__code__: "popen.init",
                subprocess.Popen.communicate.__code__: "communicate",
                subprocess.Popen._check_timeout.__code__: "original_check_timeout",
                subprocess.TimeoutExpired.__init__.__code__: "original_timeout_constructed",
                subprocess.Popen.__exit__.__code__: "popen.exit",
            }
            self.lines = {
                (self.helper, source_line(helper.run_bounded, "os.killpg(")): "helper.before_original_killpg",
                (self.helper, source_line(helper.run_bounded, "process.communicate(timeout=REAP_TIMEOUT_S)")): "helper.before_original_reap_communicate",
                (subprocess.Popen._check_timeout.__code__, source_line(subprocess.Popen._check_timeout, "raise TimeoutExpired(")): "stdlib.original_timeout_raise",
                (test.__code__, source_line(test, "assert type(failure.stdout) is bytes")): "test.before_original_stdout_type_assert",
            }
            path = Path(subprocess.__file__)
            raw = path.read_bytes()
            self.source = {"path": str(path), "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest(),
                "python": sys.version, "observation": "actual installed stdlib source; no source/hash admission fence"}
        except Exception as error:
            self.error("load", error)

    def error(self, where, error):
        if len(self.errors) < ERROR_CAP:
            self.errors.append({"where": where, "type": type(error).__qualname__})
        else:
            self.overflow = True

    def within(self, frame):
        for _ in range(12):
            if frame is None:
                return False
            if frame.f_code is self.helper:
                return True
            frame = frame.f_back
        return False

    def payload(self, value):
        if value is None:
            return {"type": "NoneType", "value": None}
        if type(value) not in (bytes, str):
            self.error("payload_type", TypeError())
            return {"type": type(value).__qualname__}
        if len(value) > PAYLOAD_CAP:
            self.overflow = True
        result = {"type": type(value).__name__, "length": len(value)}
        result["hex" if type(value) is bytes else "text"] = (
            value[:PAYLOAD_CAP].hex() if type(value) is bytes else value[:PAYLOAD_CAP]
        )
        return result

    def exception(self, value):
        if value is None:
            return None
        return {"type": type(value).__qualname__, "object_id": id(value),
            "timeout": field(value, "timeout"), "output": self.payload(field(value, "output")),
            "stderr": self.payload(field(value, "stderr"))}

    def process(self, value):
        return None if value is None else {"object_id": id(value),
            "pid": field(value, "pid"), "returncode": field(value, "returncode")}

    def chunks(self, values):
        if values is None:
            return None
        if len(values) > ITEM_CAP:
            self.overflow = True
        return {"chunk_count": len(values), "chunks": [self.payload(value) for value in values[:ITEM_CAP]]}

    def add(self, role, value):
        self.sequence += 1
        self.counts[role] += 1
        if len(self.rows) == ROW_CAP:
            self.overflow = True
        self.rows.append({"sequence": self.sequence, "role": role, **value})

    def started(self, code, _offset):
        frame = None
        try:
            frame = frame_for(code)
            role = self.targets[code]
            if frame is None or not self.within(frame):
                return
            local = frame.f_locals
            if role == "communicate":
                self.add("communicate.original_start", {"timeout": local.get("timeout"), "process": self.process(local["self"])})
            elif role == "helper":
                self.add("helper.original_start", {"timeout_s": local["timeout_s"], "text": local["text"]})
        except Exception as error:
            self.error("start", error)
        finally:
            del frame

    def returned(self, code, _offset, value):
        frame = None
        try:
            frame = frame_for(code)
            role = self.targets[code]
            if frame is None or not self.within(frame):
                return
            local = frame.f_locals
            if role == "popen.init":
                self.add("popen.original_init_return", {"start_new_session": local.get("start_new_session"), "process": self.process(local["self"])})
            elif role == "communicate":
                self.add("communicate.original_return", {"timeout": local.get("timeout"), "process": self.process(local["self"]),
                    "stdout": self.payload(value[0]), "stderr": self.payload(value[1])})
            elif role == "original_timeout_constructed":
                self.add("stdlib.original_timeout_constructed", {"exception": self.exception(local["self"])})
            elif role == "popen.exit":
                self.add("popen.original_exit_return", {"process": self.process(local["self"])})
        except Exception as error:
            self.error("return", error)
        finally:
            del frame

    def line(self, code, line):
        role = self.lines.get((code, line))
        if role is None:
            return
        frame = parent = None
        try:
            frame = frame_for(code)
            if frame is None:
                raise RuntimeError("original frame unavailable")
            local = frame.f_locals
            if role == "stdlib.original_timeout_raise":
                if not self.within(frame):
                    return
                parent = frame.f_back
                caller = {} if parent is None else parent.f_locals
                ready = caller.get("ready")
                if ready is not None and len(ready) > ITEM_CAP:
                    self.overflow = True
                process = local["self"]
                self.add(role, {"process": self.process(process), "endtime": local["endtime"],
                    "orig_timeout": local["orig_timeout"], "skip_check_and_raise": local["skip_check_and_raise"],
                    "stdout_chunks": self.chunks(local["stdout_seq"]), "stderr_chunks": self.chunks(local["stderr_seq"]),
                    "original_caller": None if parent is None else parent.f_code.co_name,
                    "original_remaining_timeout": caller.get("timeout"),
                    "selector_ready_from_original_caller": None if ready is None else [
                        {"fd": key.fd, "events": events,
                            "stream": "stdout" if key.fileobj is field(process, "stdout") else "stderr" if key.fileobj is field(process, "stderr") else "other"}
                        for key, events in ready[:ITEM_CAP]]})
            elif role.startswith("helper."):
                self.add(role, {"process": self.process(local["process"]), "original_exception": self.exception(sys.exception())})
            elif role == "test.before_original_stdout_type_assert":
                self.add(role, {"started_mono_ns": local["started"], "original_elapsed_ns": local["elapsed_ns"],
                    "failure": self.exception(local["failure"])})
        except Exception as error:
            self.error("line", error)
        finally:
            del parent, frame

    def enable(self):
        self.prior_tools = tuple(sys.monitoring.get_tool(i) for i in range(6))
        free = [i for i in range(6) if self.prior_tools[i] is None]
        if not free:
            self.error("monitor_unavailable", RuntimeError())
            return
        tool = free[-1]
        sys.monitoring.use_tool_id(tool, "p5-bounded-child-original")
        self.tool = tool
        events = sys.monitoring.events
        for flag, callback in ((events.PY_START, self.started), (events.PY_RETURN, self.returned), (events.LINE, self.line)):
            sys.monitoring.register_callback(tool, flag, callback)
        for code, role in self.targets.items():
            if role == "helper":
                flags = events.PY_START | events.LINE
            elif role in ("original_test", "original_check_timeout"):
                flags = events.LINE
            elif role == "communicate":
                flags = events.PY_START | events.PY_RETURN
            else:
                flags = events.PY_RETURN
            sys.monitoring.set_local_events(tool, code, flags)

    def disable(self):
        if self.tool is None:
            return
        tool, self.tool = self.tool, None
        for code in self.targets:
            try:
                sys.monitoring.set_local_events(tool, code, 0)
            except Exception as error:
                self.error("disable_local", error)
        for flag in (sys.monitoring.events.PY_START, sys.monitoring.events.PY_RETURN, sys.monitoring.events.LINE):
            try:
                sys.monitoring.register_callback(tool, flag, None)
            except Exception as error:
                self.error("unregister", error)
        try:
            sys.monitoring.free_tool_id(tool)
            self.retired = True
        except Exception as error:
            self.error("free_tool", error)
        if tuple(sys.monitoring.get_tool(i) for i in range(6)) != self.prior_tools:
            self.error("monitor_inventory_changed", RuntimeError())

    def emit(self, outcome):
        result = {"nodeid": CASE, "original_outcome": outcome,
            "status": "UNKNOWN" if self.errors or self.overflow else "OBSERVED_ONLY",
            "rows": list(self.rows), "counts": dict(self.counts), "observer_errors": self.errors,
            "overflow": self.overflow, "owned_monitor_retired": self.retired, "actual_subprocess_source": self.source,
            "limits": {"rows": ROW_CAP, "payload": PAYLOAD_CAP, "items": ITEM_CAP, "errors": ERROR_CAP},
            "scope": "Original one test and run_bounded only. No output normalization, process/IO/clock/timeout/GC/fixture modification. Original first timeout buffer/ready metadata and exception, original second communicate result/exit, and existing test elapsed_ns. No extra clock or OS/process reads. Focused nonreproduction cannot explain historical full-load B2."}
        encoded = PREFIX + json.dumps(result, sort_keys=True)
        sys.stderr.write(encoded + "\n")
        sys.stderr.flush()
        return encoded


def pytest_runtest_setup(item):
    global _ACTIVE
    if item.nodeid == CASE:
        _ACTIVE = Capture()
        try:
            _ACTIVE.enable()
        except Exception as error:
            _ACTIVE.error("enable", error)


@pytest.hookimpl(hookwrapper=True, tryfirst=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    report = outcome.get_result()
    if item.nodeid == CASE and _ACTIVE is not None and report.when == "call":
        _ACTIVE.disable()
        report.sections.append(("Original bounded-child timeout", _ACTIVE.emit(report.outcome)))


@pytest.hookimpl(hookwrapper=True, tryfirst=True)
def pytest_runtest_teardown(item, nextitem):
    global _ACTIVE
    try:
        yield
    finally:
        if item.nodeid == CASE and _ACTIVE is not None:
            _ACTIVE.disable()
            _ACTIVE = None
