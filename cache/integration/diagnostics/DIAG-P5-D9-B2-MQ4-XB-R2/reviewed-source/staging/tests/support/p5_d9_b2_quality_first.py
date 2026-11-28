"""Passive original statistics/top gate facts for one D9 B2 quality fixture."""

from __future__ import annotations

import json
import sys
from collections import deque

import pytest

ITEMS = 32
ROWS = 8
FAULTS = 8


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
        from tests.unit.service import test_native_paper_primary_effect_receiver as original
        from trader.marketdata.state import MarketViewImpl

        self.gate_code = original._actual_manual_top_gate_ready.__code__
        self.stats_code = original._refresh_actual_manual_statistics.__code__
        self.view_code = MarketViewImpl.verdict.__code__
        self.codes = (self.gate_code, self.view_code)
        self.rows = deque(maxlen=ROWS)
        self.first_failed_gate = None
        self.errors = []
        self.overflow = False
        self.trimmed = 0
        self.tool = None
        self.previous = {}
        self.callback = None

    def _fault(self, where, error):
        if len(self.errors) < FAULTS:
            self.errors.append({"where": where, "type": type(error).__name__})
        else:
            self.overflow = True

    def _selected(self, code, frame):
        parent = frame.f_back
        if code is self.view_code:
            return (
                parent is not None
                and parent.f_code is self.gate_code
                and parent.f_back is not None
                and parent.f_back.f_code is self.stats_code
            )
        return parent is not None and parent.f_code is self.stats_code

    def returned(self, code, _offset, value):
        try:
            frame = sys._getframe(1)
            if frame.f_code is not code or not self._selected(code, frame):
                return
            local = frame.f_locals
            if code is self.view_code:
                quality = _field(_field(local["self"], "_store"), "_quality")
                row = {
                    "role": "original_statistics_top_gate.view_return",
                    "original_now_ns": _literal(local.get("now")),
                    "original_max_age_ns": _literal(_field(local["self"], "_verdict_max_age_ns")),
                    "returned_is_stored": value is local.get("stored"),
                    "returned": _verdict(value),
                    "stored": _verdict(local.get("stored")),
                    "held_global": _global(_field(quality, "global_verdict")),
                }
            else:
                snapshot = local.get("snapshot")
                row = {
                    "role": "original_statistics_top_gate.return",
                    "original_return": _literal(value),
                    "original_before_top_ns": _literal(local["before"]),
                    "snapshot_present": snapshot is not None,
                    "snapshot": None if snapshot is None else {
                        "top_present": _field(snapshot, "top") is not None,
                        "top_received_mono_ns": _literal(_field(snapshot, "top_received_mono_ns")),
                        "mark_received_mono_ns": _literal(_field(snapshot, "mark_received_mono_ns")),
                    },
                }
                if value is False and self.first_failed_gate is None:
                    self.first_failed_gate = {"return": row, "prior_original_returns": list(self.rows)}
            if len(self.rows) == ROWS:
                self.trimmed += 1
            self.rows.append(row)
        except Exception as error:
            self._fault("original_return_copy", error)

    def snapshot(self):
        return {
            "status": "UNKNOWN" if self.errors or self.overflow else "OBSERVED_ONLY",
            "qualification": "NONE_ORIGINAL_RETURN_DATA_ONLY",
            "first_failed_statistics_top_gate": self.first_failed_gate,
            "recent_original_returns": list(self.rows),
            "observer_errors": list(self.errors),
            "overflow": self.overflow,
            "trimmed_normal_rows": self.trimmed,
            "note": "No Clock/getter/producer/recheck/retry or original value replacement. A missing original view return means it was short-circuited or unobserved, not a guessed gate reason.",
        }

    def enable(self):
        monitor = sys.monitoring
        before = tuple(monitor.get_tool(index) for index in range(6))
        self.tool = next(index for index, name in enumerate(before) if name is None)
        monitor.use_tool_id(self.tool, "p5-b2-quality-original-returns")
        self.callback = monitor.register_callback(self.tool, monitor.events.PY_RETURN, self.returned)
        for code in self.codes:
            self.previous[code] = monitor.get_local_events(self.tool, code)
            monitor.set_local_events(self.tool, code, monitor.events.PY_RETURN)

    def disable(self):
        if self.tool is None:
            return
        monitor = sys.monitoring
        for code, mask in self.previous.items():
            monitor.set_local_events(self.tool, code, mask)
        monitor.register_callback(self.tool, monitor.events.PY_RETURN, self.callback)
        monitor.free_tool_id(self.tool)
        self.tool = None


CASES = frozenset((
    "tests/unit/service/test_native_paper_primary_effect_receiver.py::test_genuine_single_commit_refuses_only_restricting_content[quality]",
))
_ACTIVE = None
_FINALS = {}


def _report(capture, nodeid, stage, original_outcome=None):
    try:
        row = capture.snapshot()
        row.update(nodeid=nodeid, stage=stage, original_report_outcome=original_outcome)
        return "P5_D9_B2_QUALITY_FIRST " + json.dumps(row, sort_keys=True)
    except Exception as error:
        capture._fault("report", error)
        return "P5_D9_B2_QUALITY_FIRST " + json.dumps({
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
    capture = Capture()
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
                "D9 B2 passive original quality facts",
                _report(_ACTIVE[1], item.nodeid, "ORIGINAL_CALL_REPORT", report.outcome),
            ))
    if report.when == "teardown" and item.nodeid in _FINALS:
        report.sections.append(("D9 B2 passive quality retirement", _FINALS.pop(item.nodeid)))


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
            _FINALS[item.nodeid] = _report(capture, item.nodeid, "FINAL_AFTER_ORIGINAL_RETIREMENT")
            _ACTIVE = None
