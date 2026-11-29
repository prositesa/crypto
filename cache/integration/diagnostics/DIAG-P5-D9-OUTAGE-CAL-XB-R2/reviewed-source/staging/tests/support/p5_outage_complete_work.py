"""One original outage case, temporary completed-work DATA; no Source policy."""
from __future__ import annotations

import json
import sys
from time import perf_counter_ns
from types import CodeType
from typing import Any

import pytest

from tests.integration.service import test_p5_recorded_outage_recovery as original
from trader.sys.service.execution_bootstrap import ProductionExecutionBootstrap
from trader.sys.service.paper_runtime import NativePaperRuntime
from trader.sys.service.paper_service import NativePaperService

NODE = "tests/integration/service/test_p5_recorded_outage_recovery.py::test_default_paper_marks_unreplayed_outage_and_excludes_affected_results"
PREFIX = "P5_OUTAGE_COMPLETE_WORK "
MAX_ACTIVE = 128
MAX_SPANS = 96
MAX_ERRORS = 8


class Capture:
    def __init__(self) -> None:
        test_code = original.test_default_paper_marks_unreplayed_outage_and_excludes_affected_results.__code__
        scenarios = [value for value in test_code.co_consts if isinstance(value, CodeType) and value.co_name == "scenario"]
        self.codes = {
            test_code: "whole_original_test",
            ProductionExecutionBootstrap.start_paper.__code__: "public.start_paper",
            NativePaperService._start.__code__: "service.start",
            NativePaperRuntime.start.__code__: "runtime.start",
            NativePaperRuntime.record_restart_results.__code__: "runtime.record_restart_results",
            NativePaperRuntime.restore_startup_risk.__code__: "runtime.restore_startup_risk",
            original._seed_protected_position.__code__: "original.seed_protected_position",
        }
        self.errors: list[str] = []
        if len(scenarios) == 1:
            self.codes[scenarios[0]] = "whole_original_scenario"
        else:
            self.errors.append("ORIGINAL_SCENARIO_CODE_UNKNOWN")
        self.counts: dict[str, int] = {}
        self.open: dict[tuple[CodeType, int], dict[str, Any]] = {}
        self.spans: list[dict[str, Any]] = []
        self.totals: dict[str, dict[str, int]] = {}
        self.overflow = False
        self.reused = 0
        self.tool: int | None = None
        self.global_before: int | None = None
        self.masks: dict[CodeType, int] = {}
        self.callbacks: dict[int, Any] = {}

    def fault(self, error: Exception) -> None:
        if len(self.errors) < MAX_ERRORS:
            self.errors.append(type(error).__name__)
        else:
            self.overflow = True

    def started(self, code: CodeType, _offset: int) -> None:
        try:
            frame = sys._getframe(1)
            if frame.f_code is not code:
                return
            key = code, id(frame)
            if key in self.open:
                self.open.pop(key)
                self.reused += 1
            if len(self.open) >= MAX_ACTIVE:
                self.overflow = True
                return
            role = self.codes[code]
            ordinal = self.counts.get(role, 0) + 1
            self.counts[role] = ordinal
            self.open[key] = {"role": role, "ordinal": ordinal, "start_perf_ns": perf_counter_ns()}
        except Exception as error:
            self.fault(error)

    def returned(self, code: CodeType, _offset: int, value: object) -> None:
        try:
            frame = sys._getframe(1)
            if frame.f_code is not code:
                return
            row = self.open.pop((code, id(frame)), None)
            if row is None:
                self.fault(RuntimeError("ORIGINAL_RETURN_START_UNKNOWN"))
                return
            elapsed = perf_counter_ns() - row["start_perf_ns"]
            role = row["role"]
            total = self.totals.setdefault(role, {"completed_count": 0, "max_ns": 0, "total_ns": 0})
            total["completed_count"] += 1
            total["max_ns"] = max(total["max_ns"], elapsed)
            total["total_ns"] += elapsed
            if len(self.spans) < MAX_SPANS:
                self.spans.append({"role": role, "ordinal": row["ordinal"], "completed_ns": elapsed,
                                   "original_return_type": type(value).__name__, "original_return_is_none": value is None,
                                   "completion": "ORIGINAL_PY_RETURN"})
            else:
                self.overflow = True
        except Exception as error:
            self.fault(error)

    def enable(self) -> None:
        monitor = sys.monitoring
        selected = next(i for i in range(5, -1, -1) if monitor.get_tool(i) is None)
        monitor.use_tool_id(selected, "one-original-outage-complete-work")
        self.tool = selected
        self.global_before = monitor.get_events(selected)
        for event, callback in ((monitor.events.PY_START, self.started), (monitor.events.PY_RETURN, self.returned)):
            self.callbacks[event] = monitor.register_callback(selected, event, callback)
        for code in self.codes:
            self.masks[code] = monitor.get_local_events(selected, code)
            monitor.set_local_events(selected, code, monitor.events.PY_START | monitor.events.PY_RETURN)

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
            if not all(monitor.get_local_events(tool, code) == mask for code, mask in self.masks.items()) or monitor.get_events(tool) != self.global_before:
                failures.append(RuntimeError("OUTAGE_CALIBRATION_MONITOR_RETIREMENT_UNKNOWN"))
        except BaseException as error:
            failures.append(error)
        if failures:
            raise BaseExceptionGroup("original outage calibration observer retirement", failures)
        monitor.free_tool_id(tool)
        self.tool = None

    def report(self, stage: str, original_outcome: str | None = None) -> str:
        stamp = perf_counter_ns()
        complete_roles = {row["role"] for row in self.spans}
        return PREFIX + json.dumps({
            "qualification": "NONE_DIAGNOSTIC_COMPLETE_WORK_CALIBRATION_ONLY",
            "nodeid": NODE, "stage": stage, "original_report_outcome": original_outcome,
            "status": "UNKNOWN" if self.errors or self.overflow else "OBSERVED_ONLY",
            "scenario_outer_ceiling_s_DIAG_ONLY": 2400, "original_scenario_cap_s": 240,
            "completed_spans": list(self.spans), "role_totals": self.totals,
            "original_starts": dict(self.counts),
            "whole_scenario_original_return_seen": "whole_original_scenario" in complete_roles,
            "whole_test_original_return_seen": "whole_original_test" in complete_roles,
            "unreturned_UNKNOWN": [dict(row, partial_elapsed_ns=stamp-row["start_perf_ns"], completion="UNKNOWN") for row in self.open.values()],
            "reused_unreturned_UNKNOWN": self.reused,
            "observer_errors": list(self.errors), "overflow": self.overflow,
            "limits": {"inflight": MAX_ACTIVE, "spans": MAX_SPANS, "errors": MAX_ERRORS},
            "meaning": "Only ORIGINAL terminal returns are completed work; partials UNKNOWN. Repeated/concurrent calls retained by occurrence; inclusive spans overlap, never sum. All product clocks/guards/deadlines untouched. Temporary outer ceiling is not a proposed final budget or acceptance.",
        }, sort_keys=True)


_ACTIVE: Capture | None = None
_FINAL: str | None = None


def pytest_runtest_setup(item: pytest.Item) -> None:
    global _ACTIVE
    if item.nodeid != NODE:
        return
    _ACTIVE = Capture()
    try:
        _ACTIVE.enable()
    except Exception as error:
        _ACTIVE.fault(error)


@pytest.hookimpl(hookwrapper=True, tryfirst=True)
def pytest_runtest_makereport(item: pytest.Item, call: pytest.CallInfo[Any]):
    outcome = yield
    report = outcome.get_result()
    if item.nodeid == NODE and _ACTIVE is not None and report.when == "call":
        report.sections.append(("Original outage completed work", _ACTIVE.report("ORIGINAL_CALL_REPORT", report.outcome)))
    if item.nodeid == NODE and report.when == "teardown" and _FINAL is not None:
        report.sections.append(("Original outage observer retirement", _FINAL))


@pytest.hookimpl(hookwrapper=True, tryfirst=True)
def pytest_runtest_teardown(item: pytest.Item, nextitem: pytest.Item | None):
    global _ACTIVE, _FINAL
    primary: BaseException | None = None
    try:
        outcome = yield
        outcome.get_result()
    except BaseException as error:
        primary = error
        raise
    finally:
        if item.nodeid == NODE and _ACTIVE is not None:
            try:
                _ACTIVE.disable()
                _FINAL = _ACTIVE.report("FINAL_AFTER_ORIGINAL_RETIREMENT")
                _ACTIVE = None
            except BaseException as cleanup:
                if primary is not None and cleanup is not primary:
                    raise BaseExceptionGroup("outage original and observer retirement", [primary, cleanup]) from None
                raise
