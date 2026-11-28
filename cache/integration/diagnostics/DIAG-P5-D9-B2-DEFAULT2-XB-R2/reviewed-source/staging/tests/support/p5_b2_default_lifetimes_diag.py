"""Temporary B2 actual retirement/callback DATA; never installed or qualification."""

from __future__ import annotations

import json
import re
import sys
from contextlib import contextmanager
from time import perf_counter_ns
from types import MemberDescriptorType
from typing import TYPE_CHECKING

from trader.sys.service.paper_runtime import NativePaperRuntime

if TYPE_CHECKING:
    from collections.abc import Iterator
    from types import CodeType, FrameType
    from typing import Any


def _stored(value: object, name: str, default: object = None) -> Any:
    if value is None:
        return default
    try:
        data = object.__getattribute__(value, "__dict__")
    except AttributeError:
        data = None
    if type(data) is dict and name in data:
        return data[name]
    for base in type(value).__mro__:
        item = type.__getattribute__(base, "__dict__").get(name)
        if type(item) is MemberDescriptorType:
            return item.__get__(value, type(value))
    return default


def _error_data(error: BaseException | None) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for _ in range(4):
        if error is None:
            break
        row: dict[str, Any] = {"type": type(error).__name__}
        args = object.__getattribute__(error, "args")
        if type(args) is tuple and args and type(args[0]) is str:
            matched = re.fullmatch(r"(?:PAPER|NATIVE|EXEC|DB)_[A-Z0-9_.]{1,160}", args[0])
            if matched:
                row["internal_refusal"] = args[0]
        trace = object.__getattribute__(error, "__traceback__")
        frames: list[dict[str, Any]] = []
        count = 0
        while trace is not None and count < 64:
            code = trace.tb_frame.f_code
            frames.append(
                {
                    "file": code.co_filename[-180:],
                    "function": code.co_qualname,
                    "line": trace.tb_lineno,
                }
            )
            frames = frames[-12:]
            trace = trace.tb_next
            count += 1
        row["traceback_tail"] = frames
        row["traceback_truncated"] = trace is not None
        rows.append(row)
        cause = object.__getattribute__(error, "__cause__")
        error = cause if cause is not None else object.__getattribute__(error, "__context__")
    return rows


class _Capture:
    def __init__(self, label: str) -> None:
        self.label = label
        self.start_code = NativePaperRuntime._begin_retirement.__code__
        self.run_code = NativePaperRuntime._run.__code__
        self.before = tuple(sys.monitoring.get_tool(i) for i in range(6))
        self.tool: int | None = None
        self.claimed = False
        self.global_before: int | None = None
        self.masks: dict[CodeType, int] = {}
        self.callbacks: dict[int, Any] = {}
        self.open: dict[int, tuple[int, int]] = {}
        self.completed: list[dict[str, Any]] = []
        self.first: dict[str, Any] | None = None
        self.errors: list[str] = []
        self.started = self.returned = 0
        self.overflow = self.active = False
        self.origin = perf_counter_ns()

    def fault(self, error: BaseException) -> None:
        if len(self.errors) < 8:
            self.errors.append(type(error).__name__)
        else:
            self.overflow = True

    def entered(self, code: CodeType, _offset: int) -> None:
        if not self.active or code not in (self.start_code, self.run_code):
            return
        try:
            frame = sys._getframe(1)
            if code is self.run_code:
                self.started += 1
                if len(self.open) >= 32:
                    self.overflow = True
                    return
                self.open[id(frame)] = (perf_counter_ns(), id(frame.f_locals["operation"]))
                return
            error = sys.exception()
            if error is not None and self.first is None:
                self._first_retirement(frame.f_back, frame.f_locals["self"], error)
        except Exception as error:
            self.fault(error)

    def _first_retirement(
        self, frame: FrameType | None, runtime: object, error: BaseException
    ) -> None:
        local = {} if frame is None else frame.f_locals
        kind = _stored(local.get("work"), "_kind")
        job = _stored(runtime, "_job")
        native = _stored(job, "_native")
        self.first = {
            "original_exception": _error_data(error),
            "runtime_failure": _error_data(_stored(runtime, "_failure")),
            "runtime_closed": _stored(runtime, "_closed"),
            "elapsed_from_test_ns": perf_counter_ns() - self.origin,
            "caller": None if frame is None else frame.f_code.co_qualname,
            "caller_line": None if frame is None else frame.f_lineno,
            "original_deadline_ns": local.get("deadline"),
            "original_wait_ms": local.get("wait_ms"),
            "original_operation_id": None if "operation" not in local else id(local["operation"]),
            "work_kind": _stored(kind, "_value_"),
            "native_present": native is not None,
            "native_done": None if native is None else native.done(),
            "native_running": None if native is None else native.running(),
        }

    def finished(self, code: CodeType, _offset: int, value: object) -> None:
        if not self.active or code is not self.run_code:
            return
        try:
            original = self.open.pop(id(sys._getframe(1)), None)
            self.returned += 1
            self.completed.append(
                {
                    "completed_original_return": True,
                    "operation_id": None if original is None else original[1],
                    "elapsed_ns": None if original is None else perf_counter_ns() - original[0],
                    "original_error": _error_data(_stored(value, "error")),
                }
            )
            self.completed = self.completed[-8:]
        except Exception as error:
            self.fault(error)

    def enable(self) -> None:
        tool = next((i for i in range(5, -1, -1) if self.before[i] is None), None)
        if tool is None:
            raise RuntimeError("B2_DIAGNOSTIC_NO_FREE_TOOL")
        monitor = sys.monitoring
        monitor.use_tool_id(tool, "b2-default-retirement-temporary")
        self.tool, self.claimed = tool, True
        self.global_before = monitor.get_events(tool)
        for event, callback in (
            (monitor.events.PY_START, self.entered),
            (monitor.events.PY_RETURN, self.finished),
        ):
            self.callbacks[event] = monitor.register_callback(tool, event, callback)
        for code, mask in (
            (self.start_code, monitor.events.PY_START),
            (self.run_code, monitor.events.PY_START | monitor.events.PY_RETURN),
        ):
            self.masks[code] = monitor.get_local_events(tool, code)
            monitor.set_local_events(tool, code, self.masks[code] | mask)
        self.active = True

    def _restore(self) -> list[BaseException]:
        failures: list[BaseException] = []
        if not self.claimed or self.tool is None:
            return failures
        monitor, tool = sys.monitoring, self.tool
        for code, mask in self.masks.items():
            try:
                monitor.set_local_events(tool, code, mask)
            except BaseException as error:
                failures.append(error)
        try:
            local_ok = all(monitor.get_local_events(tool, c) == m for c, m in self.masks.items())
            global_ok = monitor.get_events(tool) == self.global_before
            if not local_ok or not global_ok:
                failures.append(RuntimeError("B2_DIAGNOSTIC_MASK_RETIREMENT_UNCONFIRMED"))
        except BaseException as error:
            failures.append(error)
        for event, callback in self.callbacks.items():
            try:
                monitor.register_callback(tool, event, callback)
            except BaseException as error:
                failures.append(error)
        try:
            monitor.free_tool_id(tool)
        except BaseException as error:
            failures.append(error)
        return failures

    def finish(self) -> list[BaseException]:
        self.active = False
        failures = self._restore()
        try:
            tools_ok = tuple(sys.monitoring.get_tool(i) for i in range(6)) == self.before
            if not tools_ok:
                failures.append(RuntimeError("B2_DIAGNOSTIC_TOOL_RETIREMENT_UNCONFIRMED"))
        except BaseException as error:
            failures.append(error)
        observed = self.started > 0 and not (self.errors or self.overflow or failures)
        row = {
            "schema": "p5-b2-default-retirement-r2", "label": self.label,
            "status": "OBSERVED_ONLY" if observed else "UNKNOWN",
            "qualification": "NONE_DIAGNOSTIC_ONLY",
            "first_retirement_with_active_exception": self.first,
            "started": self.started, "returned": self.returned,
            "completed_last8": self.completed, "unreturned": len(self.open),
            "observer_errors": self.errors, "overflow": self.overflow,
            "cleanup_error_types": [type(error).__name__ for error in failures],
            "timing": "DIAG overhead; only actual PY_RETURN is completed work; missing is UNKNOWN",
            "socket_creation_owner": "UNKNOWN_NO_ORIGINAL_ALLOCATION_TRACE",
        }
        try:
            sys.stderr.write("P5_B2_FIRST_RETIREMENT " + json.dumps(row, sort_keys=True) + "\n")
            sys.stderr.flush()
        except BaseException as error:
            failures.append(error)
        return failures


@contextmanager
def capture(label: str) -> Iterator[None]:
    observer = _Capture(label)
    primary: BaseException | None = None
    try:
        observer.enable()
        yield
    except BaseException as error:
        primary = error
        raise
    finally:
        failures = observer.finish()
        if failures:
            if primary is not None:
                failures.insert(0, primary)
            raise BaseExceptionGroup("original lifetime and DIAG cleanup", failures) from None
