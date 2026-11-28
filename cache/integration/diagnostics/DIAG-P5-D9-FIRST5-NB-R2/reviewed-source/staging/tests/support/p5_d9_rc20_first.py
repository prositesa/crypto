"""Passive RC-FT20 first SYSTEM/PRIMARY timeout DATA; original two cases only.

Reuse the existing R6 monitoring lifecycle and SYSTEM/RetainedJob observations.
No time ceiling, clock, producer, outcome, source or original test is replaced.
"""
from __future__ import annotations

import faulthandler
import inspect
import sys

import pytest

from tests.support import p5_d9_rc20_base as base
from tests.support import p5_d9_rc20_remaining as remaining

CASES = frozenset((
    "tests/sim/test_campaign_rc.py::test_rc_ft20_concurrent_duplicate_keeps_one_physical_primary",
    "tests/sim/test_campaign_rc.py::test_rc_ft20_twenty_fresh_concurrent_submits_create_one_physical_primary",
))
_ACTIVE = None
_FINALS = {}


def _task_chain(task):
    coroutine = remaining._optional(task, "_coro")
    rows = []
    for _ in range(16):
        if coroutine is None:
            break
        frame = remaining._optional(coroutine, "cr_frame") or remaining._optional(coroutine, "gi_frame")
        row = {"type": type(coroutine).__name__}
        if frame is not None:
            row.update(file=frame.f_code.co_filename[-180:], function=frame.f_code.co_name, line=frame.f_lineno)
        rows.append(row)
        coroutine = remaining._optional(coroutine, "cr_await") or remaining._optional(coroutine, "gi_yieldfrom")
    return {"state": remaining._literal(remaining._optional(task, "_state")), "chain": rows,
            "waiter": remaining._future(remaining._optional(task, "_fut_waiter")),
            "non_atomic": True}


class Capture(base.Capture):
    def _load_targets(self):
        super()._load_targets()
        from tests.sim import campaign_support
        from trader.risk.native_paper import NativePaperRiskRepository
        from trader.store.repos.paper import PaperRepository
        from trader.sys.service.execution_bootstrap import ProductionExecutionBootstrap
        from trader.sys.service.paper_execution import NativePaperExecution
        from trader.sys.service.paper_financial_source import NativePaperFinancialSource
        functions = {
            "rc20.public.submit": ProductionExecutionBootstrap.submit_paper,
            "rc20.fixture.ioc": campaign_support.submit_ioc,
            "rc20.fixture.race20": campaign_support.fresh_ioc_race,
            "rc20.execution.submit": NativePaperExecution._submit_result,
            "rc20.execution.market": NativePaperExecution._observe_market,
            "rc20.source.market": NativePaperFinancialSource._observe_market,
            "rc20.source.market_worker": NativePaperFinancialSource._run_market,
            "rc20.source.market_constructor": NativePaperFinancialSource._new_market_operation,
            "rc20.source.initial_read": NativePaperRiskRepository.capture_source_async,
            "rc20.source.whole_history": PaperRepository.native_flat_history,
        }
        self.rc_codes = {function.__code__: role for role, function in functions.items()}
        self.targets.update(self.rc_codes)
        self.rc_lines = {}
        wanted = {
            "if now >= deadline:", "async with asyncio.timeout(remaining):",
            "phase.revoked = True", "outcome.error = error",
            "setting = await case.bootstrap.prepare_paper_settings(intent, deadline_ns=deadline)",
            "settings = await case.bootstrap.prepare_paper_settings(intent, deadline_ns=deadline)",
            "reports = await asyncio.gather(",
        }
        for function in functions.values():
            lines, start = inspect.getsourcelines(function)
            points = {start + index for index, line in enumerate(lines) if line.strip() in wanted}
            if points:
                self.rc_lines[function.__code__] = points

    def _load_remaining(self):
        self.remaining = remaining.Capture("system")
        self.remaining.targets()
        self.remaining.codes = {code: role for code, role in self.remaining.codes.items()
                                if role.startswith(("settings.", "runtime.", "retained.", "system."))}
        self.remaining.lines.intersection_update(self.remaining.codes)
        self.remaining_codes = frozenset(self.remaining.codes)
        self.remaining_line_codes = frozenset(self.remaining.line_targets())
        self.remaining_start_codes = frozenset(self.remaining.start_targets())
        for code in self.remaining_codes:
            self.targets.setdefault(code, "remaining")

    def enable(self):
        super().enable()
        if self.tool is not None:
            flags = sys.monitoring.events
            for code in self.rc_lines:
                sys.monitoring.set_local_events(self.tool, code, flags.PY_START | flags.PY_RETURN | flags.LINE)

    def _values(self, frame):
        local = frame.f_locals
        row = {name: remaining._literal(local[name]) for name in
               ("deadline_ns", "deadline", "now", "remaining", "route") if name in local}
        pending = local.get("pending")
        phase = local.get("phase")
        if phase is None and pending is not None:
            phase = remaining._optional(pending, "phase")
        if pending is not None:
            row["pending_deadline_ns"] = remaining._optional(pending, "deadline_ns")
            row["pending_route"] = remaining._literal(remaining._optional(pending, "route"))
        if phase is not None:
            row["phase"] = {name: remaining._optional(phase, name) for name in ("revoked", "installed", "reaped")}
            row["phase"]["physical_result_present"] = remaining._optional(phase, "physical_result") is not None
            row["phase"]["task"] = _task_chain(remaining._optional(phase, "task"))
        origin = local.get("origin")
        if origin is not None:
            row["original_source_read_wait_ns"] = remaining._optional(origin, "read_wait_ns")
        outcome = local.get("outcome")
        if outcome is not None:
            row["original_outcome_error"] = remaining._original_error_data(remaining._optional(outcome, "error"))
        return row

    def line(self, code, line):
        super().line(code, line)
        if line not in self.rc_lines.get(code, ()):
            return
        try:
            frame = base._frame(code)
            if frame is None:
                self.error("rc20_missing_original_frame", RuntimeError())
                return
            row = self._values(frame)
            row["line"] = line
            original = frame.f_locals.get("error") or sys.exception()
            if original is not None:
                row["original_error"] = remaining._original_error_data(original)
            self.add(self.rc_codes[code] + ".original_boundary", row, fault=original is not None)
            if isinstance(original, TimeoutError) and not self.dumped_timeout:
                self.dumped_timeout = True
                self.timeout_stacks = base._task_stacks()
                faulthandler.dump_traceback(file=sys.stderr, all_threads=True)
        except Exception as error:
            self.error("rc20_line", error)

    def returned(self, code, offset, value):
        super().returned(code, offset, value)
        if code not in self.rc_codes:
            return
        try:
            frame = base._frame(code)
            if frame is None:
                self.error("rc20_missing_return_frame", RuntimeError())
                return
            row = self._values(frame)
            row["original_return_type"] = type(value).__name__
            if self.rc_codes[code] == "rc20.public.submit":
                row["original_report_status"] = remaining._literal(remaining._optional(value, "status"))
                row["original_report_code"] = remaining._literal(remaining._optional(value, "code"))
            self.add(self.rc_codes[code] + ".returned", row)
        except Exception as error:
            self.error("rc20_return", error)


def pytest_runtest_setup(item):
    global _ACTIVE
    if item.nodeid not in CASES:
        return
    _ACTIVE = Capture(item.nodeid, "system")
    try:
        _ACTIVE.enable()
    except Exception as error:
        _ACTIVE.error("enable", error)


@pytest.hookimpl(hookwrapper=True, tryfirst=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    report = outcome.get_result()
    if _ACTIVE is not None and _ACTIVE.nodeid == item.nodeid and (report.when == "call" or (report.when == "setup" and report.failed)):
        emitted = _ACTIVE.emit("ORIGINAL_CALL_REPORT", report.outcome)
        if emitted is not None:
            report.sections.append(("RC20 original first cause", emitted))
    if report.when == "teardown" and item.nodeid in _FINALS:
        report.sections.append(("RC20 original retirement", _FINALS.pop(item.nodeid)))


@pytest.hookimpl(hookwrapper=True, tryfirst=True)
def pytest_runtest_teardown(item, nextitem):
    global _ACTIVE
    try:
        yield
    finally:
        if _ACTIVE is not None and _ACTIVE.nodeid == item.nodeid:
            try:
                _ACTIVE.disable()
            except Exception as error:
                _ACTIVE.error("disable", error)
            final = _ACTIVE.emit("FINAL_AFTER_ORIGINAL_RETIREMENT")
            if final is not None:
                _FINALS[item.nodeid] = final
            _ACTIVE = None
