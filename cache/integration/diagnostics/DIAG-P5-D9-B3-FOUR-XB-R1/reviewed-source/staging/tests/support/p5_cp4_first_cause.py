"""Private CP4 first-error DATA; no producer/clock call and no acceptance."""
from __future__ import annotations

import re
import sys
from contextlib import contextmanager
from typing import TYPE_CHECKING

from trader.sys.service import paper_order_records
from trader_domain.clock import SystemClock

if TYPE_CHECKING:
    from collections.abc import Iterator
    from types import CodeType
    from typing import Any

def error_data(error: BaseException | None) -> list[dict[str, Any]]:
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

MEMBER_LINES = {1148: 'LEASE_CHANGED', 1149: 'FINANCIAL_CONTENT_CHANGED', 1150: 'MACHINE_CHANGED', 1151: 'CAPTURE_DEADLINE_EXPIRED'}
RAISE_LINE = 1153


class FirstCause:
    def __init__(self) -> None:
        self.guard = paper_order_records._system_capture_current.__code__
        self.clock = SystemClock.monotonic_ns.__code__
        self.frames: dict[int, dict[str, Any]] = {}
        self.first: dict[str, Any] | None = None
        self.errors: list[str] = []
        self.overflow = False
        self.started = self.returned = self.reused = 0
        self.tool: int | None = None
        self.global_before: int | None = None
        self.masks: dict[CodeType, int] = {}
        self.callbacks: dict[int, Any] = {}

    def fault(self, error: Exception) -> None:
        if len(self.errors) < 8:
            self.errors.append(type(error).__name__)
        else:
            self.overflow = True

    def entered(self, code: CodeType, _offset: int) -> None:
        try:
            if code is not self.guard:
                return
            frame = sys._getframe(1)
            if id(frame) in self.frames:
                self.reused += 1
            if len(self.frames) >= 64:
                self.overflow = True
                return
            self.started += 1
            self.frames[id(frame)] = {"members_reached": [], "original_now_ns": None}
        except Exception as error:
            self.fault(error)

    def completed(self, code: CodeType, _offset: int, value: object) -> None:
        try:
            frame = sys._getframe(1)
            if code is self.guard:
                self.frames.pop(id(frame), None)
                self.returned += 1
            elif code is self.clock and frame.f_back is not None and frame.f_back.f_code is self.guard:
                row = self.frames.get(id(frame.f_back))
                if row is not None:
                    row["original_clock_return_line"] = frame.f_back.f_lineno
                    row["original_now_ns"] = value if type(value) is int else None
        except Exception as error:
            self.fault(error)

    def line(self, code: CodeType, number: int) -> None:
        try:
            if code is not self.guard:
                return
            frame = sys._getframe(1)
            row = self.frames.get(id(frame))
            if row is None:
                return
            if number in MEMBER_LINES and number not in row["members_reached"]:
                row["members_reached"].append(number)
            if number != RAISE_LINE:
                return
            if self.first is None:
                local = frame.f_locals
                captured = local["captured"]
                deadline = object.__getattribute__(captured, "deadline_ns")
                phase = object.__getattribute__(captured, "phase")
                reached = list(row["members_reached"])
                now = row["original_now_ns"]
                self.first = {
                    "original_raise_line": number,
                    "original_clause_lines_reached": reached,
                    "refused_member_by_original_short_circuit": (
                        MEMBER_LINES[reached[-1]] if reached else "UNKNOWN_NO_CONDITION_LINE"
                    ),
                    "original_deadline_ns": deadline,
                    "original_now_ns": now,
                    "original_clock_return_line": row.get("original_clock_return_line"),
                    "original_remaining_ns": (
                        deadline - now if type(deadline) is int and type(now) is int else None
                    ),
                    "original_phase": object.__getattribute__(phase, "_value_"),
                    "original_caller": local.get("caller"),
                    "original_current": local.get("current"),
                }
            # This is an observed original raise, not a fabricated PY_RETURN completion.
            self.frames.pop(id(frame), None)
        except Exception as error:
            self.fault(error)

    def snapshot(self) -> dict[str, object]:
        return {
            "qualification": "NONE_DIAGNOSTIC_ONLY",
            "status": "UNKNOWN" if self.errors or self.overflow else "OBSERVED_ONLY",
            "first_original_system_refusal": self.first,
            "original_guards_started": self.started,
            "original_guards_returned": self.returned,
            "unreturned_guards_UNKNOWN": len(self.frames),
            "reused_unreturned_guards_UNKNOWN": self.reused,
            "observer_errors": list(self.errors), "overflow": self.overflow,
            "limits": {"inflight": 64, "errors": 8, "reserved_first_refusal": 1},
            "note": "Original short-circuit branch progress only; no lease/financial/snapshot re-call. Clock values are the ORIGINAL SystemClock return only when direct caller is this guard. Missing/other original failures remain UNKNOWN. No timing or acceptance claim.",
        }

    def enable(self) -> None:
        monitor = sys.monitoring
        tool = next(i for i in range(5, -1, -1) if monitor.get_tool(i) is None)
        monitor.use_tool_id(tool, "cp4-original-system-first-refusal")
        self.tool = tool
        self.global_before = monitor.get_events(tool)
        for event, callback in ((monitor.events.PY_START, self.entered), (monitor.events.PY_RETURN, self.completed), (monitor.events.LINE, self.line)):
            self.callbacks[event] = monitor.register_callback(self.tool, event, callback)
        for code, mask in ((self.guard, monitor.events.PY_START | monitor.events.PY_RETURN | monitor.events.LINE), (self.clock, monitor.events.PY_RETURN)):
            self.masks[code] = monitor.get_local_events(self.tool, code)
            monitor.set_local_events(self.tool, code, mask)

    def disable(self) -> None:
        if self.tool is None:
            return
        monitor, tool = sys.monitoring, self.tool
        failures: list[BaseException] = []
        for code, mask in self.masks.items():
            try:
                monitor.set_local_events(tool, code, mask)
            except BaseException as error:
                failures.append(error)
        for event, callback in self.callbacks.items():
            try:
                monitor.register_callback(tool, event, callback)
            except BaseException as error:
                failures.append(error)
        try:
            restored = all(monitor.get_local_events(tool, code) == mask for code, mask in self.masks.items())
            if not restored or monitor.get_events(tool) != self.global_before:
                failures.append(RuntimeError("CP4_DIAGNOSTIC_MONITOR_RETIREMENT_UNCONFIRMED"))
        except BaseException as error:
            failures.append(error)
        if failures:
            raise BaseExceptionGroup("CP4 diagnostic retirement unconfirmed", failures)
        monitor.free_tool_id(tool)
        self.tool = None


@contextmanager
def capture() -> Iterator[FirstCause]:
    observer = FirstCause()
    primary: BaseException | None = None
    try:
        observer.enable()
        yield observer
    except BaseException as error:
        primary = error
        raise
    finally:
        try:
            observer.disable()
        except BaseException as cleanup:
            if primary is not None:
                raise BaseExceptionGroup("CP4 original failure and observer retirement", [primary, cleanup]) from None
            raise
