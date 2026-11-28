"""Temporary D9 original market/currentness DATA; old two plus three B2 nodes."""
from __future__ import annotations

import json
import sys

import pytest
from collections import deque
from time import perf_counter_ns

ITEMS = 32
ROWS = 8
FAULTS = 8
ACTIVE = 128


def _field(value, name):
    return object.__getattribute__(value, name)


def _literal(value):
    if value is None or type(value) in (bool, int, float):
        return value
    if type(value) is str:
        if len(value) > 512:
            raise OverflowError("diagnostic literal cap")
        return value
    return _literal(_field(value, "_value_"))


def _attributes(value, names):
    return {name: _literal(_field(value, name)) for name in names}


def _sequence(value):
    if type(value) not in (tuple, list) or len(value) > ITEMS:
        raise OverflowError("diagnostic sequence cap/type")
    return [_literal(item) for item in value]


def _inputs(values):
    if type(values) is not tuple or len(values) > ITEMS:
        raise OverflowError("diagnostic input cap/type")
    result = []
    for value in values:
        row = _attributes(value, ("kind", "state", "status", "since_mono_ns", "enter_hold_ms"))
        row["reasons"] = _sequence(_field(value, "reasons"))
        evidence = _field(value, "evidence")
        if type(evidence) is not tuple or len(evidence) > ITEMS:
            raise OverflowError("diagnostic evidence cap/type")
        row["evidence"] = [[_literal(key), _literal(item)] for key, item in evidence]
        result.append(row)
    return result


def _verdict(value):
    if value is None:
        return None
    # status is a property: observe only its ORIGINAL fget return, never call it here.
    row = _attributes(value, (
        "state", "own_state", "provisional", "excluded", "gate_open", "book_judged",
        "as_of_mono_ns",
    ))
    row["reasons"] = _sequence(_field(value, "reasons"))
    row["ntc_codes"] = _sequence(_field(value, "ntc_codes"))
    row["inputs"] = _inputs(_field(value, "inputs"))
    return row


def _global(value):
    if value is None:
        return None
    row = _attributes(value, ("state", "symbol_floor", "as_of_mono_ns", "rest_state", "clock_state"))
    row["reasons"] = _sequence(_field(value, "reasons"))
    row["floor_reasons"] = _sequence(_field(value, "floor_reasons"))
    row["ntc_codes"] = _sequence(_field(value, "ntc_codes"))
    row["inputs"] = _inputs(_field(value, "inputs"))
    return row


class Capture:
    def __init__(self):
        from trader.adapters.paper.market import PaperMarket
        from trader.adapters.paper.venue import PaperVenue
        from trader.marketdata.state import MarketViewImpl
        from trader.sys.service.execution_bootstrap import ProductionExecutionBootstrap
        from trader.sys.service.paper_execution import NativePaperExecution
        from trader.sys.service.paper_financial_source import NativePaperFinancialSource
        from trader.sys.service.paper_service import NativePaperService
        from trader_domain.market_quality import SymbolVerdict

        self.market_code = PaperMarket.observation.__code__
        self.worker_code = NativePaperFinancialSource._run_market.__code__
        self.view_code = MarketViewImpl.verdict.__code__
        self.status_code = SymbolVerdict.status.fget.__code__
        self.codes = {
            self.market_code: "market.observation",
            self.view_code: "market.view_verdict",
            self.status_code: "market.original_status",
            ProductionExecutionBootstrap.start_paper.__code__: "public.start_paper",
            NativePaperService._start.__code__: "service.start",
            NativePaperExecution._start.__code__: "execution.start",
            NativePaperExecution._wait_public_keys.__code__: "execution.public_keys",
            NativePaperExecution._observe_market.__code__: "execution.market",
            NativePaperFinancialSource._observe_market.__code__: "source.observe_market",
            self.worker_code: "source.run_market",
            PaperVenue._prepare.__code__: "venue.prepare",
        }
        self.rows = deque(maxlen=ROWS)
        self.totals = {}
        self.inflight = {}
        self.status_returns = {}
        self.errors = []
        self.overflow = False
        self.trimmed = 0
        self.reused_unreturned = 0
        self.first_fault = None
        self.first_worker_error = None
        self.tool = None
        self.previous = {}
        self.callbacks = {}

    def _fault(self, where, error):
        if len(self.errors) < FAULTS:
            self.errors.append({"where": where, "type": type(error).__name__})
        else:
            self.overflow = True

    def _selected(self, code, frame):
        if code in (self.view_code, self.status_code):
            return frame.f_back is not None and frame.f_back.f_code is self.market_code
        return True

    def _add(self, row):
        if len(self.rows) == ROWS:
            self.trimmed += 1
        self.rows.append(row)

    def started(self, code, _offset):
        try:
            frame = sys._getframe(1)
            if frame.f_code is not code or not self._selected(code, frame):
                return
            key = (code, id(frame))
            if key in self.inflight:
                self.inflight.pop(key)
                self.reused_unreturned += 1
            if len(self.inflight) >= ACTIVE:
                self.overflow = True
                return
            self.inflight[key] = (self.codes[code], perf_counter_ns())
            if code is self.market_code:
                self.status_returns.pop(id(frame), None)
        except Exception as error:
            self._fault("start", error)

    def returned(self, code, _offset, value):
        try:
            frame = sys._getframe(1)
            if frame.f_code is not code or not self._selected(code, frame):
                return
            role = self.codes[code]
            started = self.inflight.pop((code, id(frame)), None)
            if started is not None:
                elapsed = perf_counter_ns() - started[1]
                total = self.totals.setdefault(role, {"completed_count": 0, "max_ns": 0, "total_ns": 0})
                total["completed_count"] += 1
                total["max_ns"] = max(total["max_ns"], elapsed)
                total["total_ns"] += elapsed
            if code is self.status_code:
                self.status_returns[id(frame.f_back)] = _literal(value)
            elif code is self.view_code:
                local = frame.f_locals
                self._add({
                    "role": role,
                    "original_now_ns": local.get("now"),
                    "original_max_age_ns": _field(local["self"], "_verdict_max_age_ns"),
                    "stored_present": local.get("stored") is not None,
                    "returned_is_stored": value is local.get("stored"),
                    "returned": _verdict(value),
                    "stored": _verdict(local.get("stored")),
                })
            elif code is self.market_code:
                self._add({"role": role + ".returned", "facts": self.market_values(frame)})
                self.status_returns.pop(id(frame), None)
            elif code is self.worker_code:
                error = _field(value, "error")
                if error is not None and self.first_worker_error is None:
                    self.first_worker_error = {"role": role + ".returned", "error_type": type(error).__name__}
        except Exception as error:
            self._fault("return", error)

    def market_values(self, frame):
        local = frame.f_locals
        row = {name: local.get(name) for name in ("now", "max_age_ns")}
        row["original_status_return"] = self.status_returns.get(id(frame))
        row["verdict"] = _verdict(local.get("verdict"))
        clock = local.get("clock")
        row["operation_clock"] = None if clock is None else _attributes(clock, ("utc_ns", "mono_ns"))
        snapshot, contract, book = (local.get(name) for name in ("snapshot", "contract", "book"))
        row["snapshot"] = None if snapshot is None else _attributes(snapshot, (
            "mark_received_mono_ns", "top_received_mono_ns", "book_last_update_id",
        ))
        row["contract"] = None if contract is None else _attributes(contract, ("received_mono_ns", "event_ms"))
        row["book"] = None if book is None else _attributes(book, ("state", "last_update_id"))
        for name in ("mark", "top"):
            value = local.get(name)
            names = ("event_ms",) if name == "mark" else ("update_id",)
            row[name] = None if value is None else _attributes(value, names)
        quality = _field(_field(_field(local["self"], "view"), "_store"), "_quality")
        row["held_global"] = _global(_field(quality, "global_verdict"))
        return row

    def line(self, code, line):
        try:
            frame = sys._getframe(1)
            if frame.f_code is not code:
                return
            if code is self.market_code and line in (89, 94, 103, 112, 114, 116, 119, 134):
                if self.first_fault is None:
                    # Freeze only this observer's already-primitive rows, never product DATA.
                    self.first_fault = {
                        "role": "market.original_raise",
                        "line": line,
                        "facts": self.market_values(frame),
                        "history": list(self.rows),
                        "completed_spans": {name: dict(value) for name, value in self.totals.items()},
                    }
            elif code is self.worker_code and line == 2518 and self.first_worker_error is None:
                local = frame.f_locals
                error = local["error"]
                self.first_worker_error = {
                    "role": "source.original_error_handler",
                    "line": line,
                    "error_type": type(error).__name__,
                    "original_remaining_ns": local.get("remaining"),
                    "original_deadline_ns": _field(local["pending"], "deadline_ns"),
                }
        except Exception as error:
            self._fault("line", error)

    def snapshot(self):
        try:
            stamp = perf_counter_ns()
            return {
                "status": "UNKNOWN" if self.errors or self.overflow else "OBSERVED_ONLY",
                "qualification": "NONE_PASSIVE_D9_MARKET_DATA",
                "observer_errors": list(self.errors),
                "overflow": self.overflow,
                "first_original_market_raise": self.first_fault,
                "first_original_worker_error": self.first_worker_error,
                "recent_original_rows": list(self.rows),
                "completed_spans": {name: dict(value) for name, value in self.totals.items()},
                "unreturned_spans_unknown": [
                    {"role": role, "partial_elapsed_ns": stamp - started, "completion": "UNKNOWN"}
                    for role, started in self.inflight.values()
                ],
                "reused_unreturned_count": self.reused_unreturned,
                "trimmed_normal_rows": self.trimmed,
                "timing_note": "Diagnostic perf_counter only; inclusive overlapping spans NEVER SUM. Unreturned is not completion; original errors and deadlines unchanged.",
            }
        except Exception as error:
            self._fault("snapshot", error)
            return {"status": "UNKNOWN", "observer_errors": list(self.errors), "overflow": self.overflow}

    def enable(self):
        monitor = sys.monitoring
        before = tuple(monitor.get_tool(index) for index in range(6))
        self.tool = next(index for index, name in enumerate(before) if name is None)
        monitor.use_tool_id(self.tool, "cp4-original-market-facts")
        for kind, callback in ((monitor.events.PY_START, self.started), (monitor.events.PY_RETURN, self.returned), (monitor.events.LINE, self.line)):
            self.callbacks[kind] = monitor.register_callback(self.tool, kind, callback)
        for code in self.codes:
            self.previous[code] = monitor.get_local_events(self.tool, code)
            mask = monitor.events.PY_START | monitor.events.PY_RETURN
            if code in (self.market_code, self.worker_code):
                mask |= monitor.events.LINE
            monitor.set_local_events(self.tool, code, mask)

    def disable(self):
        if self.tool is None:
            return
        monitor = sys.monitoring
        for code, mask in self.previous.items():
            monitor.set_local_events(self.tool, code, mask)
        for kind, callback in self.callbacks.items():
            monitor.register_callback(self.tool, kind, callback)
        monitor.free_tool_id(self.tool)
        self.tool = None


class CurrentnessCapture:
    """Only the original fixture's restriction() chain; no second Root or clock read."""
    def __init__(self):
        from trader.risk import commit_admission
        from trader.sys.service import paper_financial_source

        self.primary = paper_financial_source._primary_dispatch_restriction.__code__
        self.codes = {
            self.primary: "primary.original_callable",
            commit_admission.commit_moment.__code__: "primary.original_moment",
            commit_admission.current_restriction.__code__: "primary.current_restriction",
            commit_admission._quality_now.__code__: "primary.selected_quality",
            commit_admission._global_refusal.__code__: "primary.global_refusal",
            commit_admission._symbol_refusal.__code__: "primary.symbol_refusal",
        }
        self.rows = deque(maxlen=64)
        self.totals = {}
        self.inflight = {}
        self.outcomes = []
        self.errors = []
        self.overflow = False
        self.trimmed = 0
        self.reused_unreturned = 0
        self.first_global_no_trade = None
        self.tool = None
        self.previous = {}
        self.callbacks = {}

    def _fault(self, where, error):
        if len(self.errors) < FAULTS:
            self.errors.append({"where": where, "type": type(error).__name__})
        else:
            self.overflow = True

    def _associated(self, frame):
        # The original test's nested restriction callable, not other background callers.
        for _ in range(8):
            if frame is None:
                return False
            if frame.f_code is self.primary:
                parent = frame.f_back
                return parent is not None and parent.f_code.co_name == "restriction" and parent.f_code.co_filename.replace("\\", "/").endswith("/tests/unit/service/test_native_paper_economic_currentness.py")
            frame = frame.f_back
        return False

    def started(self, code, _offset):
        try:
            frame = sys._getframe(1)
            if frame.f_code is not code or not self._associated(frame):
                return
            key = (code, id(frame))
            if key in self.inflight:
                self.inflight.pop(key)
                self.reused_unreturned += 1
            if len(self.inflight) >= ACTIVE:
                self.overflow = True
                return
            self.inflight[key] = (self.codes[code], perf_counter_ns())
        except Exception as error:
            self._fault("currentness.start", error)

    def returned(self, code, _offset, value):
        try:
            frame = sys._getframe(1)
            if frame.f_code is not code or not self._associated(frame):
                return
            role, local = self.codes[code], frame.f_locals
            started = self.inflight.pop((code, id(frame)), None)
            row = {"role": role, "original_line": frame.f_lineno}
            if started is not None:
                elapsed = perf_counter_ns() - started[1]
                row["completed_ns"] = elapsed
                total = self.totals.setdefault(role, {"completed_count": 0, "max_ns": 0, "total_ns": 0})
                total["completed_count"] += 1
                total["max_ns"] = max(total["max_ns"], elapsed)
                total["total_ns"] += elapsed
            if role == "primary.original_moment":
                row["original_return"] = None if value is None else _attributes(value, ("mono_ns", "utc_ns", "state", "usable"))
            elif role == "primary.selected_quality":
                row["original_return"] = None if value is None else {"global": _global(value[0]), "symbol": _verdict(value[1])}
            else:
                row["original_return"] = _literal(value)
                moment = local.get("moment")
                row["original_moment"] = None if moment is None else _attributes(moment, ("mono_ns", "utc_ns", "state", "usable"))
                if role in ("primary.global_refusal", "primary.symbol_refusal"):
                    row["global"] = _global(local.get("global_now"))
                    row["original_maximum_ns"] = local.get("maximum")
                    row["original_invalidated_at"] = local.get("invalidated_at")
                if role == "primary.symbol_refusal":
                    row["symbol"] = _verdict(local.get("symbol_now"))
            if len(self.rows) == self.rows.maxlen:
                self.trimmed += 1
            self.rows.append(row)
            if code is self.primary:
                if len(self.outcomes) < 16:
                    self.outcomes.append({"ordinal": len(self.outcomes) + 1, "original_return": _literal(value)})
                else:
                    self.overflow = True
                if value == "GLOBAL_NO_TRADE" and self.first_global_no_trade is None:
                    self.first_global_no_trade = {"original_callable_outcome": row, "original_chain": list(self.rows)}
        except Exception as error:
            self._fault("currentness.return", error)

    def snapshot(self):
        stamp = perf_counter_ns()
        return {
            "status": "UNKNOWN" if self.errors or self.overflow or not self.outcomes else "OBSERVED_ONLY",
            "qualification": "NONE_PASSIVE_ORIGINAL_CURRENTNESS_DATA",
            "observer_errors": list(self.errors), "overflow": self.overflow,
            "original_callable_outcomes": list(self.outcomes),
            "original_callable_seen": bool(self.outcomes),
            "first_recorded_GLOBAL_NO_TRADE": self.first_global_no_trade,
            "recent_original_rows": list(self.rows),
            "completed_spans": {name: dict(value) for name, value in self.totals.items()},
            "unreturned_spans_unknown": [{"role": role, "partial_elapsed_ns": stamp - started, "completion": "UNKNOWN"} for role, started in self.inflight.values()],
            "reused_unreturned_count": self.reused_unreturned, "trimmed_normal_rows": self.trimmed,
            "limits": {"rows": 64, "original_callable_outcomes": 16, "inflight": ACTIVE, "errors": FAULTS},
            "interpretation": "Original callable and same-call pure helpers only. CLOCK_UNUSABLE and final quality invalidation are existing negative controls, not assigned faults. First GLOBAL_NO_TRADE is recorded without naming its OR member until actual DATA. No product getter, Root or clock call; perf_counter spans are diagnostic, inclusive, never sum.",
        }

    def enable(self):
        monitor = sys.monitoring
        before = tuple(monitor.get_tool(index) for index in range(6))
        self.tool = next(index for index, name in enumerate(before) if name is None)
        monitor.use_tool_id(self.tool, "d9-original-currentness-facts")
        for kind, callback in ((monitor.events.PY_START, self.started), (monitor.events.PY_RETURN, self.returned)):
            self.callbacks[kind] = monitor.register_callback(self.tool, kind, callback)
        for code in self.codes:
            self.previous[code] = monitor.get_local_events(self.tool, code)
            monitor.set_local_events(self.tool, code, monitor.events.PY_START | monitor.events.PY_RETURN)

    def disable(self):
        if self.tool is None:
            return
        monitor = sys.monitoring
        for code, mask in self.previous.items():
            monitor.set_local_events(self.tool, code, mask)
        for kind, callback in self.callbacks.items():
            monitor.register_callback(self.tool, kind, callback)
        monitor.free_tool_id(self.tool)
        self.tool = None



CASES = frozenset((
    "tests/unit/store/test_paper_primary_effect_completion_v2_full.py::test_actual_query_v2_same_full_visibility_rollback_and_retirement[commit]",
    "tests/sim/test_campaign_rc.py::test_rc_ft28_external_depth_gap_refuses_entry_without_any_dispatch",
    'tests/unit/service/test_native_paper_economic_currentness.py::test_actual_primary_dispatch_restriction_judges_the_current_root_by_content',
    'tests/unit/service/test_native_paper_operating_recovery.py::test_restored_startup_selector_read_runs_in_one_replay_job',
    'tests/unit/service/test_native_paper_query_lifecycle.py::test_genuine_query_failure_uses_actual_rollback_or_committed_receipt[post_commit]',
))
CURRENTNESS_CASE = 'tests/unit/service/test_native_paper_economic_currentness.py::test_actual_primary_dispatch_restriction_judges_the_current_root_by_content'
_ACTIVE = None
_FINALS = {}


def _report(capture, nodeid, stage, original_outcome=None):
    try:
        row = capture.snapshot()
        row.update(nodeid=nodeid, stage=stage, original_report_outcome=original_outcome)
        return "P5_D9_MARKET_FIRST_FAULT " + json.dumps(row, sort_keys=True)
    except Exception as error:
        capture._fault("report", error)
        return "P5_D9_MARKET_FIRST_FAULT " + json.dumps({
            "nodeid": nodeid,
            "stage": stage,
            "status": "UNKNOWN",
            "observer_errors": list(capture.errors),
            "qualification": "NONE_PASSIVE_DIAGNOSTIC",
        }, sort_keys=True)


def pytest_runtest_setup(item):
    global _ACTIVE
    if item.nodeid not in CASES:
        return
    capture = CurrentnessCapture() if item.nodeid == CURRENTNESS_CASE else Capture()
    _ACTIVE = (item.nodeid, capture)
    try:
        capture.enable()
    except Exception as error:
        capture._fault("enable", error)


@pytest.hookimpl(hookwrapper=True, tryfirst=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    report = outcome.get_result()
    if _ACTIVE is not None and _ACTIVE[0] == item.nodeid:
        if report.when == "call" or (report.when == "setup" and report.failed):
            report.sections.append((
                "D9 passive original market facts",
                _report(_ACTIVE[1], item.nodeid, "ORIGINAL_CALL_REPORT", report.outcome),
            ))
    if report.when == "teardown" and item.nodeid in _FINALS:
        report.sections.append(("D9 passive original market retirement", _FINALS.pop(item.nodeid)))


@pytest.hookimpl(hookwrapper=True, tryfirst=True)
def pytest_runtest_teardown(item, nextitem):
    global _ACTIVE
    try:
        yield
    finally:
        if _ACTIVE is not None and _ACTIVE[0] == item.nodeid:
            _nodeid, capture = _ACTIVE
            try:
                capture.disable()
            except Exception as error:
                capture._fault("disable", error)
            _FINALS[item.nodeid] = _report(
                capture, item.nodeid, "FINAL_AFTER_ORIGINAL_RETIREMENT"
            )
            _ACTIVE = None
