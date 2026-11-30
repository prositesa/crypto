"""Original two positive preparations: market refusal and RAW/shown breadth only."""
from __future__ import annotations

from collections import Counter, deque
import json
import sys

import pytest

CASES = (
    "tests/unit/service/test_native_paper_market_refresh.py::test_actual_committed_settings_recheck_native_predecessor_keeps_financial_guards",
    "tests/unit/service/test_native_paper_market_refresh.py::test_actual_never_primary_flat_market_pair_rollback_has_no_full_then_restores",
)
PREFIX = "P5-INITIAL-MARKET-BREADTH "
EDGE_CAP = 3
ITEM_CAP = 32
PREVIEW_CAP = 8
ERROR_CAP = 8
REFUSAL_CAP = 4
REFUSAL_LINE = 112
SYMBOL = "BTCUSDT"
_ACTIVE = None


def field(value, name):
    return object.__getattribute__(value, name)


def frame_for(code):
    current = sys._getframe(1)
    try:
        while current is not None and current.f_code is not code:
            current = current.f_back
        return current
    finally:
        del current


class Capture:
    def __init__(self, nodeid):
        from tests.unit.service import test_native_paper_primary_effect_receiver as fixture
        from trader.adapters.paper.market import PaperMarket
        from trader.marketdata.publisher import VerdictPublisher
        from trader.marketdata.state import MarketViewImpl
        from trader_domain.market_quality import (
            InputKind, SymbolVerdict, VerdictHysteresis, evaluate_breadth,
        )

        self.nodeid = nodeid
        self.observation = PaperMarket.observation.__code__
        self.apply_code = VerdictHysteresis.apply.__code__
        self.breadth_kind = InputKind.BREADTH
        self.targets = {
            self.observation: "market.observation",
            MarketViewImpl.verdict.__code__: "view.original_verdict",
            SymbolVerdict.status.fget.__code__: "symbol.original_status",
            VerdictPublisher.run_pass.__code__: "publisher.original_pass",
            VerdictPublisher._breadth.__code__: "producer.original_breadth",
            evaluate_breadth.__code__: "producer.original_evaluated_breadth",
            VerdictPublisher._show.__code__: "producer.original_raw_to_shown",
            self.apply_code: "hysteresis.original_apply",
            VerdictHysteresis._clear.__code__: "hysteresis.original_clear",
            fixture._actual_manual_top_gate_failure.__code__: "setup.original_gate_failure",
        }
        self.tool = None
        self.prior_tools = None
        self.counts = Counter()
        self.first = {}
        self.last = {}
        self.current = {}
        self.refusals = []
        self.setup_failures = []
        self.errors = []
        self.sequence = 0
        self.overflow = False
        self.projection_incomplete = False
        self.retired = False

    def error(self, where, error):
        if len(self.errors) < ERROR_CAP:
            self.errors.append({"where": where, "type": type(error).__qualname__})
        else:
            self.overflow = True


    def scalar(self, value, depth=0):
        if value is None or type(value) in (bool, int, float):
            return value
        if type(value) is str:
            if len(value) > 256:
                self.projection_incomplete = True
            return value[:256]
        try:
            original_enum_value = field(value, "_value_")
        except AttributeError:
            original_enum_value = None
        if type(original_enum_value) in (str, int):
            return original_enum_value
        if type(value) in (tuple, list) and depth < 4:
            if len(value) > ITEM_CAP:
                self.projection_incomplete = True
            return [self.scalar(item, depth + 1) for item in value[:ITEM_CAP]]
        self.projection_incomplete = True
        return {"unrecorded_type": type(value).__qualname__}


    def fields(self, value, names):
        return None if value is None else {name: self.scalar(field(value, name)) for name in names}


    def inputs(self, values):
        if len(values) > ITEM_CAP:
            self.projection_incomplete = True
        return [self.fields(value, ("kind", "state", "status", "reasons", "since_mono_ns", "evidence", "enter_hold_ms")) for value in values[:ITEM_CAP]]


    def symbol(self, value):
        if value is None:
            return None
        row = self.fields(value, ("symbol", "family", "session_group", "state", "own_state", "excluded", "provisional", "reasons", "gate_open", "ntc_codes", "as_of_mono_ns", "book_judged"))
        row["object_id"] = id(value)
        row["inputs"] = self.inputs(field(value, "inputs"))
        return row


    def global_verdict(self, value):
        row = self.fields(value, ("state", "reasons", "ntc_codes", "clock_state", "rest_state", "symbol_floor", "floor_reasons", "as_of_mono_ns"))
        row["inputs"] = self.inputs(field(value, "inputs"))
        connections = field(value, "connections")
        if len(connections) > ITEM_CAP:
            self.projection_incomplete = True
        row["connections"] = [{"connection_id": self.scalar(field(item, "connection_id")), "inputs": self.inputs((field(item, "verdict"),))} for item in connections[:ITEM_CAP]]
        return row


    def observation_frame(self, frame):
        for _ in range(12):
            if frame is None:
                return None
            if frame.f_code is self.observation:
                return frame
            frame = frame.f_back
        return None


    def original_market_fields(self, local):
        snapshot, mark, top, contract = (local[name] for name in ("snapshot", "mark", "top", "contract"))
        return {
            "key": self.fields(local["key"], ("segment", "symbol")),
            "now_from_original_market_read": self.scalar(local["now"]),
            "operation_clock": self.fields(local["clock"], ("mono_ns", "utc_ns")),
            "maximum_publication_age_ns": self.scalar(local["max_age_ns"]),
            "snapshot": self.fields(snapshot, ("mark_received_mono_ns", "top_received_mono_ns", "book_last_update_id")),
            "mark": self.fields(mark, ("event_ms",)),
            "top": self.fields(top, ("update_id",)),
            "contract": self.fields(contract, ("event_ms", "received_mono_ns")),
            "book": self.fields(local["book"], ("symbol", "state", "last_update_id")),
            "prior": self.fields(local["prior"], ("mark_event_ms", "contract_event_ms", "book_update_id")),
            "verdict": self.symbol(local["verdict"]),
        }


    def plain(self, value, depth=0):
        # Only already-computed original failure DATA; no model/JSON/getter call.
        if depth > 8:
            self.projection_incomplete = True
            return {"unrecorded_depth": depth}
        if type(value) is dict:
            if len(value) > ITEM_CAP:
                self.projection_incomplete = True
            return {key: self.plain(item, depth + 1)
                for key, item in list(value.items())[:ITEM_CAP]}
        if type(value) in (list, tuple):
            if len(value) > ITEM_CAP:
                self.projection_incomplete = True
            return [self.plain(item, depth + 1) for item in value[:ITEM_CAP]]
        return self.scalar(value)

    def add(self, role, row):
        self.sequence += 1
        self.counts[role] += 1
        row = {"sequence": self.sequence, **row}
        self.current[role] = row
        first = self.first.setdefault(role, [])
        if len(first) < EDGE_CAP:
            first.append(row)
        else:
            self.last.setdefault(role, deque(maxlen=EDGE_CAP)).append(row)

    def preview(self, values):
        # Preview original provisional DATA, not a re-evaluation of breadth.
        return [{"symbol": self.scalar(field(value, "symbol")),
            "own_state": self.scalar(field(value, "own_state")),
            "excluded": self.scalar(field(value, "excluded")),
            "reasons": self.scalar(field(value, "reasons")),
            "inputs": self.inputs(field(value, "inputs"))}
            for value in values[:PREVIEW_CAP]]

    def track(self, value):
        row = self.fields(value, ("last_ns", "pending_since_ns", "clearing_since_ns", "long_clear", "transitions"))
        row["effective"] = self.inputs((field(value, "effective"),)) if field(value, "effective") is not None else None
        row["clearing_worst"] = self.inputs((field(value, "clearing_worst"),)) if field(value, "clearing_worst") is not None else None
        return row

    def line(self, code, line):
        if code is not self.observation or line != REFUSAL_LINE:
            return
        frame = None
        try:
            frame = frame_for(code)
            if frame is None:
                raise RuntimeError("original_refusal_frame_absent")
            self.sequence += 1
            self.counts["market.original_refusal_line"] += 1
            if len(self.refusals) < REFUSAL_CAP:
                self.refusals.append({"sequence": self.sequence, "line": line,
                    **self.original_market_fields(frame.f_locals),
                    "latest_original_returns": dict(self.current),
                    "original_condition_order": ["status not PASS/WARN", "provisional", "excluded", "not gate_open", "not book_judged"],
                    "interpretation": "Original status return and immutable flags identify the first refusing member offline; observer does not call status or re-run the guard."})
            else:
                self.overflow = True
        except Exception as error:
            self.error("refusal_line", error)
        finally:
            del frame

    def returned(self, code, _offset, value):
        frame = parent = None
        try:
            frame = frame_for(code)
            if frame is None:
                raise RuntimeError("original_return_frame_absent")
            local, role = frame.f_locals, self.targets[code]
            if role in ("view.original_verdict", "symbol.original_status"):
                parent = self.observation_frame(frame.f_back)
                if parent is None:
                    return
                if role == "symbol.original_status":
                    self.add(role, {"symbol_object_id": id(local["self"]), "returned": self.scalar(value)})
                else:
                    stored = local.get("stored")
                    self.add(role, {"symbol": self.scalar(local["symbol"]),
                        "now_from_original_view_read": self.scalar(local["now"]),
                        "view_maximum_age_ns": self.scalar(field(local["self"], "_verdict_max_age_ns")),
                        "original_view_store_object_id": id(field(local["self"], "_store")),
                        "stored": self.symbol(stored), "returned": self.symbol(value),
                        "returned_is_stored": value is stored})
            elif role == "market.observation":
                self.add(role, {"result": self.fields(value, ("book_update_id", "mark_event_ms", "contract_event_ms", "new_book"))})
            elif role == "producer.original_breadth":
                provisional = local["provisional"]
                self.add(role, {"producer_type": type(local["self"]).__qualname__,
                    "producer_object_id": id(local["self"]),
                    "evaluation_store_object_id": id(field(local["self"], "_store")), "returned_raw": self.inputs((value,)),
                    "original_provisional_count": len(provisional),
                    "original_provisional_first": self.preview(tuple(provisional)),
                    "provisional_preview_omitted": max(0, len(provisional) - PREVIEW_CAP)})
            elif role == "producer.original_evaluated_breadth":
                scored, counted = local.get("scored"), local.get("counted")
                self.add(role, {"returned_raw": self.inputs((value,)),
                    "original_scored_count": None if scored is None else len(scored),
                    "original_counted_count": None if counted is None else len(counted),
                    "original_bad": self.scalar(local.get("bad")),
                    "original_share": self.scalar(local.get("share")),
                    "policy": self.fields(local["policy"], ("global_warn_frac", "global_stale_frac")),
                    "original_scored_first": [] if scored is None else self.preview(scored),
                    "scored_preview_omitted": 0 if scored is None else max(0, len(scored) - PREVIEW_CAP)})
            elif role == "producer.original_raw_to_shown":
                if local["subject"] != "global" or field(local["raw"], "kind") is not self.breadth_kind:
                    return
                self.add(role, {"producer_type": type(local["self"]).__qualname__,
                    "producer_object_id": id(local["self"]),
                    "evaluation_store_object_id": id(field(local["self"], "_store")), "now_from_original_pass": self.scalar(local["now"]),
                    "raw": self.inputs((local["raw"],)), "shown": self.inputs((value,))})
            elif role in ("hysteresis.original_apply", "hysteresis.original_clear"):
                parent = frame if role.endswith("apply") else frame.f_back
                if parent is None or parent.f_code is not self.apply_code:
                    return
                original_apply = parent.f_locals
                if original_apply["subject"] != "global" or field(local["raw"], "kind") is not self.breadth_kind:
                    return
                self.add(role, {"hysteresis_object_id": id(local["self"]),
                    "now_from_original_branch": self.scalar(local["now"]),
                    "original_supplied_now_ns": self.scalar(original_apply["now_mono_ns"]),
                    "configured_clear_hold_s": self.scalar(field(field(local["self"], "_policy"), "clear_hold_s")),
                    "original_factor": self.scalar(local.get("factor")),
                    "raw": self.inputs((local["raw"],)),
                    "previous_shown": None if local["shown"] is None else self.inputs((local["shown"],)),
                    "returned": self.inputs((value,)), "track_after_original_return": self.track(local["track"])})
            elif role == "publisher.original_pass":
                published = field(value, "verdicts")
                try:
                    selected = published[SYMBOL]
                except KeyError:
                    selected = None
                self.add(role, {"producer_type": type(local["self"]).__qualname__,
                    "producer_object_id": id(local["self"]),
                    "original_publisher_store_object_id": id(field(local["self"], "_store")),
                    "as_of_mono_ns": self.scalar(field(value, "as_of_mono_ns")),
                    "global": self.global_verdict(field(value, "global_verdict")),
                    "symbol": self.symbol(selected)})
            elif role == "setup.original_gate_failure":
                self.sequence += 1
                self.counts[role] += 1
                if len(self.setup_failures) < REFUSAL_CAP:
                    self.setup_failures.append({"sequence": self.sequence,
                        "original_failure_detail": self.plain(local["detail"]),
                        "latest_original_returns": dict(self.current)})
                else:
                    self.overflow = True
        except Exception as error:
            self.error("return:" + self.targets[code], error)
        finally:
            del parent, frame

    def enable(self):
        self.prior_tools = tuple(sys.monitoring.get_tool(i) for i in range(6))
        free = [i for i in range(6) if self.prior_tools[i] is None]
        if not free:
            self.error("no_free_monitor", RuntimeError())
            return
        tool = free[-1]
        sys.monitoring.use_tool_id(tool, "p5-initial-market-original-breadth")
        self.tool = tool
        events = sys.monitoring.events
        sys.monitoring.register_callback(tool, events.PY_RETURN, self.returned)
        sys.monitoring.register_callback(tool, events.LINE, self.line)
        for code in self.targets:
            sys.monitoring.set_local_events(tool, code, events.PY_RETURN)
        sys.monitoring.set_local_events(tool, self.observation, events.PY_RETURN | events.LINE)


    def disable(self):
        if self.tool is None:
            return
        tool, self.tool = self.tool, None
        for code in self.targets:
            try:
                sys.monitoring.set_local_events(tool, code, 0)
            except Exception as error:
                self.error("disable_local", error)
        for flag in (sys.monitoring.events.PY_RETURN, sys.monitoring.events.LINE):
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
        rows = {role: [*first, *self.last.get(role, ())] for role, first in self.first.items()}
        result = {"nodeid": self.nodeid, "original_outcome": outcome,
            "status": "UNKNOWN" if self.errors or self.overflow or self.projection_incomplete else "OBSERVED_ONLY",
            "rows": rows, "current_original_returns": self.current, "counts": dict(self.counts),
            "original_market_refusals": self.refusals, "original_setup_failures": self.setup_failures,
            "omitted_middle_rows": {role: self.counts[role] - len(values) for role, values in rows.items() if self.counts[role] > len(values)},
            "role_coverage": {role: "OBSERVED_ORIGINAL_RETURN" if self.counts[role] else "NOT_REACHED" for role in self.targets.values()},
            "observer_errors": self.errors, "overflow": self.overflow,
            "projection_incomplete": self.projection_incomplete, "owned_monitor_retired": self.retired,
            "limits": {"first_and_last_per_role": EDGE_CAP, "items": ITEM_CAP, "provisional_preview": PREVIEW_CAP, "errors": ERROR_CAP, "fault_snapshots": REFUSAL_CAP, "plain_failure_data_depth": 8},
            "scope": "Original actual two preparations only. Original PaperMarket refusal inputs/status and original RAW breadth producer, raw-to-shown and hysteresis returns. Current and bounded first/last primitive metadata; full61 counters are original computed DATA, only first8 provisional rows retained. No extra Clock/getter/refresh/codec/predicate/guard/sleep/retry or timer change. NativeEvaluation rows are mathematical scratch observations, not publication authority; correlate actual run_pass outputs by original as_of/store fields. Hysteresis NOT_REACHED is not invented; omitted middle history/other53 symbol details remain unknown."}
        encoded = PREFIX + json.dumps(result, sort_keys=True)
        sys.stderr.write(encoded + "\n")
        sys.stderr.flush()
        return encoded


def pytest_runtest_setup(item):
    global _ACTIVE
    if item.nodeid in CASES:
        _ACTIVE = Capture(item.nodeid)
        try:
            _ACTIVE.enable()
        except Exception as error:
            _ACTIVE.error("enable", error)


@pytest.hookimpl(hookwrapper=True, tryfirst=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    report = outcome.get_result()
    if item.nodeid in CASES and _ACTIVE is not None and report.when == "call":
        _ACTIVE.disable()
        report.sections.append(("Original initial market and RAW breadth", _ACTIVE.emit(report.outcome)))


@pytest.hookimpl(hookwrapper=True, tryfirst=True)
def pytest_runtest_teardown(item, nextitem):
    global _ACTIVE
    try:
        yield
    finally:
        if item.nodeid in CASES and _ACTIVE is not None:
            _ACTIVE.disable()
            _ACTIVE = None
