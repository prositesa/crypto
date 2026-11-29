"""One original economic-currentness case; original reads/returns only."""
from __future__ import annotations

from collections import Counter
import json
import sys
from time import perf_counter_ns
from types import CodeType

import pytest

CASE = "tests/unit/service/test_native_paper_economic_currentness.py::test_actual_primary_dispatch_restriction_judges_the_current_root_by_content"
PREFIX = "P5-ECONOMIC-CURRENT "
ROW_CAP = 8
ITEM_CAP = 32
ERROR_CAP = 16
SPAN_CAP = 8
_ACTIVE = None


def data(value, name, default=None):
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


def nested(code, name):
    for value in code.co_consts:
        if type(value) is CodeType:
            if value.co_name == name:
                return value
            result = nested(value, name)
            if result is not None:
                return result
    return None


class Capture:
    def __init__(self):
        from tests.unit.service import test_native_paper_economic_currentness as fixture
        from trader.admin.ctl.clock_service import _BinanceClockService
        from trader.marketdata.publisher import GLOBAL_SUBJECT, VerdictPublisher
        from trader.marketdata.session import MarketHub
        from trader.risk import commit_admission
        from trader.risk.memory_store import OwnedClockController
        from trader.sys.service.paper_financial_source import _primary_dispatch_restriction

        self.fixture_code = nested(fixture.test_actual_primary_dispatch_restriction_judges_the_current_root_by_content.__code__, "restriction")
        self.primary_code = _primary_dispatch_restriction.__code__
        self.global_subject = GLOBAL_SUBJECT
        self.targets = {
            self.primary_code: "primary.restriction",
            commit_admission.current_restriction.__code__: "commit.current_restriction",
            commit_admission._quality_now.__code__: "commit.original_quality_now",
            commit_admission._global_refusal.__code__: "commit.original_global_refusal",
            commit_admission.commit_moment.__code__: "commit.original_moment",
            _BinanceClockService.invalidate.__code__: "clock.invalidate",
            _BinanceClockService.calibrate_adapter.__code__: "clock.calibrate",
            _BinanceClockService._round.__code__: "clock.round",
            OwnedClockController.invalidate.__code__: "clock.original_owner_invalidate",
            VerdictPublisher._show.__code__: "publisher.original_show",
            MarketHub._publish.__code__: "publisher.actual_pass",
        }
        self.tool = None
        self.prior_tools = None
        self.rows = {}
        self.counts = Counter()
        self.errors = []
        self.overflow = False
        self.projection_incomplete = False
        self.sequence = 0
        self.ordinal = 0
        self.inside_primary = False
        self.phase = "before_original_control"
        self.spans = {}
        self.retired = False

    def error(self, role, error):
        if len(self.errors) < ERROR_CAP:
            self.errors.append({"where": role, "type": type(error).__qualname__})
        else:
            self.overflow = True

    def scalar(self, value, depth=0):
        if value is None or type(value) in (bool, int, float):
            return value
        if type(value) is str:
            if len(value) > 256:
                self.projection_incomplete = True
            return value[:256]
        primitive = data(value, "_value_")
        if type(primitive) in (str, int):
            return primitive
        if type(value) in (tuple, list) and depth < 3:
            if len(value) > ITEM_CAP:
                self.projection_incomplete = True
            return [self.scalar(item, depth + 1) for item in value[:ITEM_CAP]]
        self.projection_incomplete = True
        return {"unrecorded_type": type(value).__qualname__}

    def fields(self, value, names):
        return None if value is None else {name: self.scalar(data(value, name)) for name in names}

    def input(self, value):
        return self.fields(value, ("kind", "state", "status", "reasons", "since_mono_ns", "evidence", "enter_hold_ms"))

    def global_quality(self, value):
        if value is None:
            return None
        result = self.fields(value, ("state", "reasons", "ntc_codes", "clock_state", "rest_state", "symbol_floor", "floor_reasons", "as_of_mono_ns"))
        inputs, connections = data(value, "inputs"), data(value, "connections")
        if len(inputs) > ITEM_CAP or len(connections) > ITEM_CAP:
            self.projection_incomplete = True
        result["inputs"] = [self.input(item) for item in inputs[:ITEM_CAP]]
        result["connections"] = [{"connection_id": self.scalar(data(item, "connection_id")),
            "verdict": self.input(data(item, "verdict"))} for item in connections[:ITEM_CAP]]
        return result

    def symbol_quality(self, value):
        return self.fields(value, ("symbol", "state", "own_state", "reasons", "ntc_codes", "excluded", "provisional", "gate_open", "book_judged", "as_of_mono_ns"))

    def estimate(self, value):
        return self.fields(value, ("state", "reasons", "offset_ns", "uncertainty_ns", "rtt_ns", "sample_age_ns", "samples_usable", "samples_held"))

    def add(self, role, row):
        self.sequence += 1
        self.counts[role] += 1
        rows = self.rows.setdefault(role, [])
        if len(rows) < ROW_CAP:
            rows.append({"sequence": self.sequence, "restriction_ordinal": self.ordinal,
                "phase": self.phase, **row})

    def within_primary(self, frame):
        for _ in range(12):
            if frame is None:
                return False
            if frame.f_code is self.primary_code:
                return frame.f_back is not None and frame.f_back.f_code is self.fixture_code
            frame = frame.f_back
        return False

    def selected(self, role, frame):
        if role.startswith("commit."):
            return self.within_primary(frame)
        if role == "primary.restriction":
            return frame.f_back is not None and frame.f_back.f_code is self.fixture_code
        return self.ordinal > 0

    def start(self, code, _offset):
        try:
            frame = frame_for(code)
            role = self.targets[code]
            if frame is None or not self.selected(role, frame):
                return
            if role == "primary.restriction":
                self.ordinal += 1
                self.inside_primary = True
                self.add(role + ".start", {})
            elif role in ("clock.invalidate", "clock.calibrate"):
                self.phase = role + ".started"
                if len(self.spans) < SPAN_CAP:
                    self.spans[(code, id(frame))] = perf_counter_ns()
                else:
                    self.overflow = True
                self.add(role + ".start", {})
        except Exception as error:
            self.error("start", error)

    def returned(self, code, _offset, value):
        try:
            frame = frame_for(code)
            role = self.targets[code]
            if frame is None or not self.selected(role, frame):
                return
            local = frame.f_locals
            if role == "primary.restriction":
                self.add(role + ".return", {"returned": self.scalar(value)})
                self.inside_primary = False
            elif role == "commit.current_restriction":
                self.add(role, {"returned": self.scalar(value), "root_object_id": id(local["current"]),
                    "moment": self.fields(local["moment"], ("mono_ns", "utc_ns", "state", "usable")),
                    "valid_until_utc_ns": self.scalar(data(data(local["answer"], "verdict"), "valid_until_utc_ns"))})
            elif role == "commit.original_moment":
                self.add(role, {"moment": self.fields(value, ("mono_ns", "utc_ns", "state", "usable")),
                    "clock_invalidated": self.scalar(data(data(data(local["root"], "clock"), "snapshot"), "invalidated"))})
            elif role == "commit.original_global_refusal":
                self.add(role, {"returned": self.scalar(value), "global": self.global_quality(local["global_now"]),
                    "invalidated_at": self.scalar(local["invalidated_at"]), "maximum_ns": self.scalar(local["maximum"]),
                    "moment": self.fields(local["moment"], ("mono_ns", "utc_ns", "state", "usable"))})
            elif role == "commit.original_quality_now":
                if value is None:
                    self.add(role, {"returned": None})
                else:
                    native = local.get("publication")
                    observations = local.get("observations")
                    self.add(role, {"symbol": self.scalar(local["symbol"]), "venue": self.scalar(local["venue"]),
                        "global": self.global_quality(value[0]), "symbol_quality": self.symbol_quality(value[1]),
                        "selected_is_native": value[0] is data(native, "global_verdict"),
                        "selected_is_legacy": value[0] is data(observations, "legacy_global"),
                        "native_as_of_mono_ns": self.scalar(data(data(native, "global_verdict"), "as_of_mono_ns")),
                        "legacy_as_of_mono_ns": self.scalar(data(data(observations, "legacy_global"), "as_of_mono_ns"))})
            elif role == "clock.calibrate":
                started = self.spans.pop((code, id(frame)), None)
                self.phase = role + ".returned"
                self.add(role, {"estimate": self.estimate(value),
                    "diagnostic_elapsed_ns": None if started is None else perf_counter_ns() - started})
            elif role == "clock.round":
                self.add(role, {"counts": self.fields(value, ("attempted", "installed", "stale_candidates", "failed", "rejected", "stop")),
                    "estimate": self.estimate(data(value, "estimate"))})
            elif role == "clock.invalidate":
                started = self.spans.pop((code, id(frame)), None)
                self.phase = role + ".returned"
                self.add(role, {"diagnostic_elapsed_ns": None if started is None else perf_counter_ns() - started})
            elif role == "clock.original_owner_invalidate":
                snapshot = data(value, "snapshot")
                self.add(role, {"invalidated": self.scalar(data(snapshot, "invalidated")),
                    "sample_count": len(data(snapshot, "samples"))})
            elif role == "publisher.original_show" and local["subject"] == self.global_subject:
                raw = local["raw"]
                self.add(role + ":" + self.scalar(data(raw, "kind")), {"now_mono_ns": self.scalar(local["now"]),
                    "raw": self.input(raw), "shown": self.input(value),
                    "clear_hold_s": self.scalar(data(data(local["self"], "_policy"), "clear_hold_s"))})
            elif role == "publisher.actual_pass":
                self.add(role, {"as_of_mono_ns": self.scalar(data(local["result"], "as_of_mono_ns")),
                    "global": self.global_quality(data(local["result"], "global_verdict"))})
        except Exception as error:
            self.error("return:" + self.targets[code], error)

    def enable(self):
        self.prior_tools = tuple(sys.monitoring.get_tool(i) for i in range(6))
        free = [i for i in range(6) if self.prior_tools[i] is None]
        if not free:
            self.error("no_free_monitor", RuntimeError())
            return
        tool = free[-1]
        sys.monitoring.use_tool_id(tool, "p5-economic-currentness-original-returns")
        self.tool = tool
        events = sys.monitoring.events
        sys.monitoring.register_callback(tool, events.PY_START, self.start)
        sys.monitoring.register_callback(tool, events.PY_RETURN, self.returned)
        for code in self.targets:
            sys.monitoring.set_local_events(tool, code, events.PY_START | events.PY_RETURN)

    def disable(self):
        if self.tool is None:
            return
        tool, self.tool = self.tool, None
        for code in self.targets:
            try:
                sys.monitoring.set_local_events(tool, code, 0)
            except Exception as error:
                self.error("disable_local", error)
        for flag in (sys.monitoring.events.PY_START, sys.monitoring.events.PY_RETURN):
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
            "status": "UNKNOWN" if self.errors or self.overflow or self.projection_incomplete or self.inside_primary or self.spans else "OBSERVED_ONLY",
            "rows": self.rows, "counts": dict(self.counts),
            "omitted_normal_rows": {role: count - len(self.rows[role]) for role, count in self.counts.items() if count > len(self.rows[role])},
            "observer_errors": self.errors, "overflow": self.overflow,
            "projection_incomplete": self.projection_incomplete, "primary_return_unobserved": self.inside_primary,
            "unreturned_clock_spans": len(self.spans),
            "owned_monitor_retired": self.retired, "limits": {"first_rows_per_role": ROW_CAP, "items_per_sequence": ITEM_CAP, "errors": ERROR_CAP, "clock_spans": SPAN_CAP},
            "scope": "Original selected synchronous restriction calls, original calibration returns and global publisher raw/shown/pass facts after first control. No extra Clock/getter/predicate/source/capture/codec call. Primitive projection only; omitted normal rows remain unknown. Return values are not reclassified."}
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
        report.sections.append(("Economic original currentness", _ACTIVE.emit(report.outcome)))


@pytest.hookimpl(hookwrapper=True, tryfirst=True)
def pytest_runtest_teardown(item, nextitem):
    global _ACTIVE
    try:
        yield
    finally:
        if item.nodeid == CASE and _ACTIVE is not None:
            _ACTIVE.disable()
            _ACTIVE = None
