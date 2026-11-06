"""Bounded stdlib-only monitoring DATA. Never a commit or permission receipt.

Only two supplied code objects receive local events. PY_UNWIND is global for
this owned tool, filtered before any frame inspection. No return argument is read.
"""

from __future__ import annotations

import sys
import threading
import time
import uuid
import weakref
from concurrent.futures import Future, ThreadPoolExecutor
from types import CodeType, FrameType, FunctionType, MethodType
from typing import TYPE_CHECKING, cast

if TYPE_CHECKING:
    from collections.abc import Callable

TOOL = 4
MAX_EVENTS = 1024
MAX_ADMISSIONS = 128
_NATIVE_STATES = {"PENDING", "RUNNING", "FINISHED", "CANCELLED", "CANCELLED_AND_NOTIFIED"}


class MonitoringUnavailableError(RuntimeError):
    """No original execution or other tool is changed to obtain an observation."""


def _name(operation: object) -> str:
    function = operation.__func__ if type(operation) is MethodType else operation
    if type(function) is not FunctionType:
        return "OTHER_CALLABLE"
    name = function.__code__.co_name
    return name[:80] if name.isidentifier() else "OTHER_FUNCTION"


def _exception_class(error: BaseException | None) -> str | None:
    if error is None:
        return None
    cls = type(error)
    module: str = type.__getattribute__(cls, "__module__")
    name: str = type.__getattribute__(cls, "__name__")
    if module in {"builtins", "sqlite3"} or module.startswith(("trader.", "trader_domain.")):
        return (module + "." + name)[:120]
    return "OTHER_EXCEPTION"


def _refuse(code: str) -> None:
    raise MonitoringUnavailableError(code)


class Monitor:
    def __init__(self, owner_type: type[object], *, limit: int = MAX_EVENTS) -> None:
        version: tuple[int, int] = (sys.version_info.major, sys.version_info.minor)
        if sys.implementation.name != "cpython" or version[:2] != (3, 14):
            raise MonitoringUnavailableError("CPYTHON_314_REQUIRED")
        call, work = owner_type.__dict__["call"], owner_type.__dict__["_work"]
        if type(call) is not FunctionType or type(work) is not FunctionType:
            raise MonitoringUnavailableError("FIXED_CODES_UNAVAILABLE")
        self.owner_type = owner_type
        self.call_code, self.work_code = call.__code__, work.__code__
        self.name = "crypto-fixture-diag-" + uuid.uuid4().hex
        self.limit = min(max(limit, 1), MAX_EVENTS)
        self.lock = threading.Lock()
        self.events: list[dict[str, object]] = []
        self.admissions: list[dict[str, object]] = []
        self.frames: dict[int, int] = {}
        self.dropped = False
        self.capture_failed = False
        self.ambiguous = False
        self.cleanup_failed = False
        self.claimed = False
        self.active = False
        self.started = False
        self.saved_callbacks: dict[int, Callable[..., object] | None] = {}
        self.saved_local: dict[CodeType, int] = {}
        self.saved_global = 0

    def _owned(self) -> bool:
        return self.claimed and sys.monitoring.get_tool(TOOL) == self.name

    def start(self) -> None:
        if self.claimed or sys.monitoring.get_tool(TOOL) is not None:
            raise MonitoringUnavailableError("UNUSED_TOOL_REQUIRED")
        sys.monitoring.use_tool_id(TOOL, self.name)
        self.claimed = True
        try:
            self.saved_global = sys.monitoring.get_events(TOOL)
            if self.saved_global:
                _refuse("UNEXPECTED_OWN_INITIAL_MASK")
            ev = sys.monitoring.events
            callbacks: dict[int, Callable[..., object]] = {
                ev.PY_START: self._start,
                ev.PY_RETURN: self._returned,
                ev.PY_UNWIND: self._unwind,
                ev.LINE: self._line,
                ev.CALL: self._call,
            }
            for event, callback in callbacks.items():
                old = sys.monitoring.register_callback(TOOL, event, callback)
                self.saved_callbacks[event] = old
                if old is not None:
                    _refuse("UNEXPECTED_OWN_INITIAL_CALLBACK")
            local = ev.PY_START | ev.PY_RETURN | ev.LINE | ev.CALL
            for code in (self.call_code, self.work_code):
                self.saved_local[code] = sys.monitoring.get_local_events(TOOL, code)
                if self.saved_local[code]:
                    _refuse("UNEXPECTED_OWN_LOCAL_MASK")
                sys.monitoring.set_local_events(TOOL, code, local)
            # PY_UNWIND is NOT a local event. Do not pass it to set_local_events.
            self.active = True
            sys.monitoring.set_events(TOOL, ev.PY_UNWIND)
            self.started = True
        except BaseException:
            self.close()
            raise

    def close(self) -> None:
        self.active = False
        if not self.claimed:
            return
        if not self._owned():
            self.cleanup_failed = True
            return  # Never clear/free an ID another tool now owns.
        try:
            sys.monitoring.set_events(TOOL, self.saved_global)
        except Exception:  # noqa: BLE001 - Observer failure must never replace producer execution.
            self.cleanup_failed = True
        for code, mask in self.saved_local.items():
            try:
                if self._owned():
                    sys.monitoring.set_local_events(TOOL, code, mask)
            except Exception:  # noqa: BLE001 - Observer failure must never replace producer execution.
                self.cleanup_failed = True
        for event, callback in self.saved_callbacks.items():
            try:
                if self._owned():
                    sys.monitoring.register_callback(TOOL, event, callback)
            except Exception:  # noqa: BLE001 - Observer failure must never replace producer execution.
                self.cleanup_failed = True
        try:
            if self._owned():
                sys.monitoring.free_tool_id(TOOL)
                self.claimed = False
            else:
                self.cleanup_failed = True
        except Exception:  # noqa: BLE001 - Observer failure must never replace producer execution.
            self.cleanup_failed = True

    def _start(self, code: CodeType, _offset: int) -> None:
        if self.active and (code is self.call_code or code is self.work_code):
            self._observe(code, "START", sys._getframe(1))  # noqa: SLF001 - Fixed-code monitoring frame only.

    def _returned(self, code: CodeType, _offset: int, _ignored_return: object) -> None:
        if self.active and (code is self.call_code or code is self.work_code):
            self._observe(code, "RETURN", sys._getframe(1))  # noqa: SLF001 - Fixed-code monitoring frame only.

    def _unwind(self, code: CodeType, _offset: int, error: BaseException) -> None:
        if self.active and (code is self.call_code or code is self.work_code):
            self._observe(code, "UNWIND", sys._getframe(1), error)  # noqa: SLF001 - Fixed-code monitoring frame only.

    def _line(self, code: CodeType, _line_number: int) -> None:
        if self.active and code is self.call_code:
            self._observe(code, "BIND_FUTURE", sys._getframe(1))  # noqa: SLF001 - Fixed-code monitoring frame only.

    def _call(self, code: CodeType, _offset: int, target: object, _ignored_arg0: object) -> None:
        if not self.active or code is not self.call_code:
            return
        function = target.__func__ if type(target) is MethodType else target
        if function is ThreadPoolExecutor.submit:
            self._observe(code, "SUBMIT_CALL", sys._getframe(1))  # noqa: SLF001 - Fixed-code monitoring frame only.
        elif function is Future.result:
            self._observe(code, "WAIT_CALL", sys._getframe(1))  # noqa: SLF001 - Fixed-code monitoring frame only.

    def _new(self, owner: object, operation: object) -> int:
        if len(self.admissions) >= MAX_ADMISSIONS:
            self.dropped = True
            return -1
        self.admissions.append(
            {
                "owner": weakref.ref(owner),
                "operation": weakref.ref(operation),
                "name": _name(operation),
                "submitted": False,
                "work_started": False,
                "bound": False,
                "future": None,
                "call_ended": False,
                "work_ended": False,
            }
        )
        return len(self.admissions) - 1

    def _worker(self, owner: object, operation: object) -> int:
        matches = []
        for index, row in enumerate(self.admissions):
            owner_ref = cast("weakref.ReferenceType[object]", row["owner"])
            operation_ref = cast("weakref.ReferenceType[object]", row["operation"])
            if (
                owner_ref() is owner
                and operation_ref() is operation
                and row["submitted"]
                and not row["work_started"]
            ):
                matches.append(index)
        if len(matches) != 1:
            if len(matches) > 1:
                self.ambiguous = True
            return -1  # Never guess FIFO matching for a reused concurrent operation.
        return matches[0]

    def _observe(  # noqa: C901, PLR0911, PLR0912 - One bounded locked identity/whitelist transaction.
        self,
        code: CodeType,
        event: str,
        frame: FrameType,
        error: BaseException | None = None,
    ) -> None:
        if frame.f_code is not code:
            self.capture_failed = True
            return
        if not self.lock.acquire(blocking=False):
            self.dropped = True
            return
        try:
            owner: object = frame.f_locals.get("self")
            operation: object = frame.f_locals.get("operation")
            if type(owner) is not self.owner_type or operation is None:
                return
            token = self.frames.get(id(frame), -1)
            if event == "START":
                token = (
                    self._new(owner, operation)
                    if code is self.call_code
                    else self._worker(owner, operation)
                )
                if token < 0:
                    return
                self.frames[id(frame)] = token
                if code is self.work_code:
                    self.admissions[token]["work_started"] = True
            if token < 0:
                return
            row = self.admissions[token]
            if event in {"RETURN", "UNWIND"}:
                row["call_ended" if code is self.call_code else "work_ended"] = True
            if event == "SUBMIT_CALL":
                row["submitted"] = True
            future: object = frame.f_locals.get("future") if code is self.call_code else None
            if type(future) is Future:
                row["future"] = weakref.ref(future)
                if event == "BIND_FUTURE":
                    if row["bound"]:
                        return
                    row["bound"] = True
            elif event == "BIND_FUTURE":
                return
            native_ref = row["future"]
            native = native_ref() if isinstance(native_ref, weakref.ReferenceType) else None
            state: object = (
                object.__getattribute__(native, "_state") if type(native) is Future else None
            )
            if len(self.events) >= self.limit:
                self.dropped = True
                return
            self.events.append(
                {
                    "token": token + 1,
                    "lane": "CALLER" if code is self.call_code else "WORKER",
                    "event": event,
                    "function": row["name"],
                    "monotonic_ns": time.monotonic_ns(),  # noqa: TID251 - Diagnostic timestamp only.
                    "thread_cpu_ns": time.thread_time_ns(),
                    "future_state": state
                    if isinstance(state, str) and state in _NATIVE_STATES
                    else None,
                    "exception_class": _exception_class(error),
                }
            )
        except Exception:  # noqa: BLE001 - Observer failure must never replace producer execution.
            self.capture_failed = True  # Never propagate observer failure into original execution.
        finally:
            if event in {"RETURN", "UNWIND"}:
                self.frames.pop(id(frame), None)
            self.lock.release()

    def report(self) -> dict[str, object]:
        open_spans = sum(
            bool(row["submitted"]) and not (row["call_ended"] and row["work_ended"])
            for row in self.admissions
        )
        return {
            "open_spans": open_spans,
            "status": "DIAGNOSTIC_UNQUALIFIED",
            "events": list(self.events),
            "dropped_or_overflow": self.dropped,
            "capture_failed": self.capture_failed,
            "ambiguous_identity": self.ambiguous,
            "cleanup_failed": self.cleanup_failed,
            "tool_released": not self.claimed,
            "successful_start": self.started,
            "completeness": "UNKNOWN"
            if not self.started
            or any(
                (self.dropped, self.capture_failed, self.ambiguous, self.cleanup_failed, open_spans)
            )
            else "BOUNDED_EVENTS",
            "interpretation": "CALLBACK_RETURN_IS_NOT_COMMIT; OBSERVER_PERTURBS_TIMING",
        }
