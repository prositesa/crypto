"""CACHE-only passive CPython3.14 return observation; never a product verdict.

The caller supplies exactly three code/label/local-whitelist tuples, updates the
passive ``repository`` from its already captured Work, and always calls ``stop``
in a finally block. ``report`` belongs after the product horizon. No source
operation, predicate, Clock, query or original function is called here.
"""

from __future__ import annotations

import dis
import math
import sys
from decimal import Decimal
from time import perf_counter_ns
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from types import CodeType, FrameType

type _PlanProbeTarget = tuple[CodeType, str, tuple[str, ...]]
type _PlanProbeScalar = None | bool | int | float | str | Decimal
type _PlanProbePosition = tuple[str, int | None, int | None, int | None, int | None]
type _PlanProbeRow = tuple[int, int, int, dict[str, _PlanProbeScalar], tuple[str, ...]]

_PLAN_PROBE_SCALARS = (type(None), bool, int, float, str, Decimal)
_PLAN_PROBE_ERRORS = (
    AttributeError,
    LookupError,
    TypeError,
    ValueError,
    RuntimeError,
    OSError,
    MemoryError,
    ArithmeticError,
)
_PLAN_PROBE_ABSENT = object()


class _PlanReturnProbe:
    """Three local PY_RETURN subscriptions with bounded passive scalar capture."""

    def __init__(self, targets: tuple[_PlanProbeTarget, ...]) -> None:
        self.repository: object | None = None
        self._targets = targets
        self._monitor: Any = None
        self._tool_id: int | None = None
        self._reserved_id: int | None = None
        self._index: dict[CodeType, int] = {}
        self._positions: list[dict[int, _PlanProbePosition]] = [{}, {}, {}]
        self._rows: list[_PlanProbeRow] = []
        self._success_returns = [0, 0, 0]
        self._none_returns = [0, 0, 0]
        self._scope_skips = [0, 0, 0]
        self._callbacks = 0
        self._post_disable_callbacks = 0
        self._observed_drops = 0
        self._callback_faults = 0
        self._registration_faults = 0
        self._disable_faults = 0
        self._cleanup_faults = 0
        self._timer_faults = 0
        self._callback_body_ns = 0
        self._callback_body_max_ns = 0
        self._disabled = False
        self._disable_reason: str | None = None
        self._availability = "NOT_STARTED"
        self._cleanup = "NOT_REQUIRED"
        self._configuration_known = False
        self._attempted = False
        try:
            if len(targets) != 3:
                self._availability = "UNKNOWN_TARGET_CONFIGURATION"
                return
            for index, (code, _label, _names) in enumerate(targets):
                self._index[code] = index
                for instruction in dis.get_instructions(code, show_caches=True):
                    position = instruction.positions
                    self._positions[index][instruction.offset] = (
                        instruction.opname,
                        position.lineno,
                        position.end_lineno,
                        position.col_offset,
                        position.end_col_offset,
                    )
            self._configuration_known = len(self._index) == 3
            if not self._configuration_known:
                self._availability = "UNKNOWN_DUPLICATE_TARGET"
        except _PLAN_PROBE_ERRORS:
            self._registration_faults += 1
            self._availability = "UNKNOWN_DISASSEMBLY"

    def start(self) -> bool:
        """Reserve one free monitoring ID; failure leaves diagnostics UNKNOWN."""
        if self._attempted:
            return False
        self._attempted = True
        if not self._configuration_known:
            return False
        try:
            self._monitor = getattr(sys, "monitoring", None)
            if self._monitor is None:
                self._availability = "UNKNOWN_MONITORING_UNAVAILABLE"
                return False
            for candidate in range(6):
                if self._monitor.get_tool(candidate) is not None:
                    continue
                try:
                    self._monitor.use_tool_id(candidate, "p5-plan-return-probe")
                except ValueError:
                    # Another actual tool can reserve the previously free ID first.
                    continue
                self._tool_id = self._reserved_id = candidate
                break
            if self._tool_id is None:
                self._availability = "UNKNOWN_NO_FREE_TOOL_ID"
                return False
            self._cleanup = "PENDING"
            self._monitor.register_callback(
                self._tool_id, self._monitor.events.PY_RETURN, self._callback
            )
            for code, _label, _names in self._targets:
                if self._disabled:
                    break
                self._monitor.set_local_events(
                    self._tool_id, code, self._monitor.events.PY_RETURN
                )
            if self._disabled:
                # A concurrent return can exhaust the budget while registration finishes.
                self._disable_local("REGISTRATION_BUDGET", retry=True)
            self._availability = "ACTIVE"
            return True
        except Exception:  # Only this method's monitoring API registration, never a source call.
            self._registration_faults += 1
            self._availability = "UNKNOWN_REGISTRATION"
            self.stop()
            return False

    def _disable_local(self, reason: str, *, retry: bool = False) -> None:
        if self._disabled and not retry:
            return
        self._disabled = True
        if self._disable_reason is None:
            self._disable_reason = reason
        tool_id = self._tool_id
        if tool_id is None:
            return
        for code, _label, _names in self._targets:
            try:
                self._monitor.set_local_events(tool_id, code, 0)
            except _PLAN_PROBE_ERRORS:
                self._disable_faults += 1

    def _callback(self, code: CodeType, offset: int, retval: object) -> None:
        # PY_RETURN frame-stack behavior is documented by CPython's frame_stack test.
        frame: FrameType | None = None
        local_values: Any = None
        owner: Any = None
        started: int | None = None
        try:
            if self._disabled:
                self._post_disable_callbacks += 1
                self._observed_drops += 1
                return
            self._callbacks += 1
            try:
                started = perf_counter_ns()
            except _PLAN_PROBE_ERRORS:
                self._timer_faults += 1
            index = self._index.get(code)
            if index is None:
                self._observed_drops += 1
                return
            frame = sys._getframe(1)
            local_values = frame.f_locals
            owner = local_values.get("owner", _PLAN_PROBE_ABSENT)
            if self.repository is None or owner is _PLAN_PROBE_ABSENT:
                self._scope_skips[index] += 1
                return
            try:
                # The three actual owners retain repository as a plain slots field.
                same_repository = owner.repository is self.repository
            except AttributeError:
                self._scope_skips[index] += 1
                return
            if not same_repository:
                self._scope_skips[index] += 1
                return
            if retval is not None:
                self._success_returns[index] += 1
                return
            self._none_returns[index] += 1
            if len(self._rows) >= 12:
                self._observed_drops += 1
                return
            scalars: dict[str, _PlanProbeScalar] = {}
            unknown: list[str] = []
            for name in self._targets[index][2]:
                value = local_values.get(name, _PLAN_PROBE_ABSENT)
                if type(value) in _PLAN_PROBE_SCALARS:
                    scalars[name] = value
                else:
                    unknown.append(name)
            self._rows.append((index, offset, frame.f_lineno, scalars, tuple(unknown)))
        except _PLAN_PROBE_ERRORS:
            # Only this instrumentation's reads/cache/counters can raise here.
            self._callback_faults += 1
        finally:
            frame = local_values = owner = None
            if self._callbacks >= 24 or len(self._rows) >= 12:
                reason = "CALLBACK_BUDGET" if self._callbacks >= 24 else "NONE_ROW_BUDGET"
                self._disable_local(reason)
            if started is not None:
                try:
                    elapsed = perf_counter_ns() - started
                    self._callback_body_ns += elapsed
                    self._callback_body_max_ns = max(self._callback_body_max_ns, elapsed)
                except _PLAN_PROBE_ERRORS:
                    self._timer_faults += 1

    def stop(self) -> None:
        """Clear only this reserved ID, preserving any original source exception."""
        tool_id = self._tool_id
        if tool_id is None:
            return
        self._disable_local("STOP", retry=True)
        try:
            self._monitor.register_callback(tool_id, self._monitor.events.PY_RETURN, None)
        except Exception:  # Only unregistering our callback; never suppress a source exception.
            self._cleanup_faults += 1
        try:
            # CPython3.14 free_tool_id first clears this ID's callbacks/local events.
            self._monitor.free_tool_id(tool_id)
        except Exception:  # Only freeing our reserved monitoring resource.
            self._cleanup_faults += 1
            self._cleanup = "UNKNOWN_FREE_TOOL_ID"
        else:
            self._tool_id = None
            self._cleanup = "OWNED_ID_FREED_AND_CLEARED"
            if self._availability == "ACTIVE":
                self._availability = "STOPPED"

    @staticmethod
    def _json_scalar(value: _PlanProbeScalar) -> object:
        if type(value) is Decimal:
            text = str(value)
            if len(text) > 512:
                return {"state": "TRUNCATED_DECIMAL", "prefix": text[:512], "characters": len(text)}
            return text
        if type(value) is float and not math.isfinite(value):
            return {"state": "UNKNOWN_NONFINITE_FLOAT", "observed_text": str(value)}
        if type(value) is str and len(value) > 512:
            return {"state": "TRUNCATED_SCALAR", "prefix": value[:512], "characters": len(value)}
        return value

    def report(self) -> dict[str, object]:
        """Decompose only after the horizon; no source object appears in output."""
        try:
            rows: list[dict[str, object]] = []
            for index, offset, line, scalars, unknown in self._rows:
                position = self._positions[index].get(offset)
                values = {name: self._json_scalar(value) for name, value in scalars.items()}
                values.update({name: {"state": "UNKNOWN_ABSENT_OR_COMPOUND"} for name in unknown})
                rows.append(
                    {
                        "target": self._targets[index][1],
                        "instruction_offset": offset,
                        "actual_frame_line": line,
                        "cached_instruction_position": position,
                        "locals": values,
                        "compound_guard_terms": "UNKNOWN_NOT_EVALUATED",
                    }
                )
            return {
                "scope": "DIAGNOSTIC_NOT_QUALIFYING",
                "availability": self._availability,
                "repository_bound": self.repository is not None,
                "reserved_tool_id": self._reserved_id,
                "target_labels": [
                    self._targets[index][1] if index < len(self._targets) else "UNKNOWN"
                    for index in range(3)
                ],
                "cleanup": self._cleanup,
                "events": "THREE_LOCAL_PY_RETURN_ONLY",
                "callbacks_observed_before_disable": self._callbacks,
                "none_rows": rows,
                "success_returns": list(self._success_returns),
                "none_returns": list(self._none_returns),
                "scope_skips": list(self._scope_skips),
                "observed_drops": self._observed_drops,
                "post_disable_callbacks_observed": self._post_disable_callbacks,
                "future_returns_after_disable": "UNKNOWN_NOT_OBSERVED",
                "disable_reason": self._disable_reason,
                "callback_faults": self._callback_faults,
                "registration_faults": self._registration_faults,
                "disable_faults": self._disable_faults,
                "cleanup_faults": self._cleanup_faults,
                "timer_faults": self._timer_faults,
                "callback_body_perf_counter_ns": self._callback_body_ns,
                "callback_body_max_perf_counter_ns": self._callback_body_max_ns,
                "caveats": [
                    "Non-None success counters do not imply business approval or authority.",
                    "Offsets locate actual returns; absent/compound predicate terms remain UNKNOWN.",
                    "Disabled/dropped/unavailable/faulted observations cannot prove absence of returns.",
                    "perf_counter_ns covers callback body only, not VM dispatch or isolated business cost.",
                    "Only whitelisted exact scalars are retained; no frame/owner/DTO is retained.",
                    "report is for after the horizon; all functional/product clocks remain untouched.",
                ],
            }
        except _PLAN_PROBE_ERRORS:
            return {
                "scope": "DIAGNOSTIC_NOT_QUALIFYING",
                "availability": "UNKNOWN_REPORT_FAULT",
                "callback_faults": self._callback_faults,
                "cleanup": self._cleanup,
                "future_returns_after_disable": "UNKNOWN_NOT_OBSERVED",
            }
