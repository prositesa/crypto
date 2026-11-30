"""Original recorded-outage case: actual Phase3 refusal and already-read DATA only."""

from __future__ import annotations

from collections import Counter, deque
import json
import sys

import pytest

CASE = 'tests/integration/service/test_p5_recorded_outage_recovery.py::test_default_paper_marks_unreplayed_outage_and_excludes_affected_results'
PREFIX = 'P5-OUTAGE-INITIAL-MARKET '
EDGE_CAP = 6
ITEM_CAP = 32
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
    def __init__(self):
        from tests.unit.service import test_native_paper_order_records as actor
        from trader.adapters.paper.market import PaperMarket
        from trader.marketdata.publisher import VerdictPublisher
        from trader.marketdata.state import MarketViewImpl
        from trader_domain.market_quality import SymbolVerdict

        self.observation = PaperMarket.observation.__code__
        self.targets = {
            self.observation: "market.observation",
            MarketViewImpl.verdict.__code__: "view.original_verdict",
            SymbolVerdict.status.fget.__code__: "symbol.original_status",
            actor._declared_peer_quiet.__code__: "peer.original_quiet",
            VerdictPublisher.run_pass.__code__: "publisher.original_pass",
            VerdictPublisher._show.__code__: "publisher.original_show",
        }
        self.tool = None
        self.prior_tools = None
        self.counts = Counter()
        self.first = {}
        self.last = {}
        self.refusals = []
        self.errors = []
        self.sequence = 0
        self.current = {}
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
        if value is None:
            return None
        row = self.fields(value, ("state", "reasons", "ntc_codes", "clock_state", "rest_state", "symbol_floor", "floor_reasons", "as_of_mono_ns"))
        row["inputs"] = self.inputs(field(value, "inputs"))
        connections = field(value, "connections")
        if len(connections) > ITEM_CAP:
            self.projection_incomplete = True
        row["connections"] = [{"connection_id": self.scalar(field(item, "connection_id")), "inputs": self.inputs((field(item, "verdict"),))} for item in connections[:ITEM_CAP]]
        return row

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

    def observation_frame(self, frame):
        for _ in range(12):
            if frame is None:
                return None
            if frame.f_code is self.observation:
                return frame
            frame = frame.f_back
        return None

    def original_root(self, view):
        # Direct immutable DATA pointer only; no market getter or clock is called.
        return self.original_root_from_store(field(view, "_store"))

    def original_root_from_store(self, store):
        root = field(store, "_quality")
        verdicts = field(root, "verdicts")
        selected = verdicts.get(SYMBOL)
        publication = field(root, "publication")
        return {"store_object_id": id(store), "root_object_id": id(root),
            "global": self.global_verdict(field(root, "global_verdict")),
            "symbol": self.symbol(selected),
            "publication_present": publication is not None,
            "publication_type": None if publication is None else type(publication).__qualname__}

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
            "original_root_at_refusal": self.original_root(field(local["self"], "view")),
        }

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
                    "interpretation": "Use the ORIGINAL status return with copied flags offline; no getter or predicate rerun. First start/restart is read from original pytest trace, not inferred healthy."})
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
                    original_stored = local.get("stored")
                    self.add(role, {"symbol": self.scalar(local["symbol"]), "now_from_original_view_read": self.scalar(local["now"]),
                        "view_maximum_age_ns": self.scalar(field(local["self"], "_verdict_max_age_ns")),
                        "stored": self.symbol(original_stored), "returned": self.symbol(value),
                        "returned_is_stored": value is original_stored,
                        "original_root_at_view_return": self.original_root(local["self"])})
            elif role == "market.observation":
                self.add(role, {"result": self.fields(value, ("book_update_id", "mark_event_ms", "contract_event_ms", "new_book"))})
            elif role == "peer.original_quiet":
                case = field(local["active"], "case")
                self.add(role, {"returned_quiet": self.scalar(value),
                    "peer_quiet_flag": self.scalar(field(case, "peer_quiet")[0]),
                    "peer_emitting_flag": self.scalar(field(case, "peer_emitting")[0])})
            elif role == "publisher.original_pass":
                published = field(value, "verdicts")
                try:
                    selected = published[SYMBOL]
                except KeyError:
                    selected = None
                context = local["context"]
                estimate = field(context, "estimate")
                clock_facts = self.fields(estimate, ("state", "reasons", "offset_ns", "uncertainty_ns", "rtt_ns", "sample_age_ns", "samples_usable", "samples_held"))
                self.add(role, {"original_context": self.fields(context, ("now", "host_utc_ns", "exchange_now_ms", "present_ms")),
                    "original_estimate": clock_facts,
                    "configured_clear_hold_s": self.scalar(field(field(local["self"], "_policy"), "clear_hold_s")),
                    "original_root_at_pass_return": self.original_root_from_store(field(local["self"], "_store")),
                    "as_of_mono_ns": self.scalar(field(value, "as_of_mono_ns")), "global": self.global_verdict(field(value, "global_verdict")), "symbol": self.symbol(selected)})
            elif role == "publisher.original_show" and local["subject"] in ("global", SYMBOL, "link:fstream/public", "link:fstream/market"):
                self.add(role, {"subject": self.scalar(local["subject"]), "now_from_original_pass": self.scalar(local["now"]),
                    "raw": self.inputs((local["raw"],)), "shown": self.inputs((value,))})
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
        sys.monitoring.use_tool_id(tool, "p5-outage-original-market")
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
        result = {"nodeid": CASE, "original_outcome": outcome,
            "status": "UNKNOWN" if self.errors or self.overflow or self.projection_incomplete else "OBSERVED_ONLY",
            "rows": rows, "counts": dict(self.counts), "original_refusals": self.refusals,
            "omitted_middle_rows": {role: self.counts[role] - len(values) for role, values in rows.items() if self.counts[role] > len(values)},
            "observer_errors": self.errors, "overflow": self.overflow, "projection_incomplete": self.projection_incomplete,
            "owned_monitor_retired": self.retired,
            "limits": {"first_and_last_per_role": EDGE_CAP, "items": ITEM_CAP, "errors": ERROR_CAP, "refusals": REFUSAL_CAP, "ancestor_frames": 12},
            "scope": "Original recorded-outage case only. Synchronous PaperMarket refusal line, original view/status and peer-quiet returns, original publisher return/raw-shown DATA and current immutable publication root. No extra clock/getter/estimate/codec/quality evaluation, wait, refresh, call retry, source/test overlay or deadline/data mutation. Original status and immutable flags identify refusal offline. First/last rows are bounded with omitted-middle counts; last original rows are attached at each refusal. Original exceptions stay in pytest."}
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
        report.sections.append(("Original outage initial market verdict", _ACTIVE.emit(report.outcome)))


@pytest.hookimpl(hookwrapper=True, tryfirst=True)
def pytest_runtest_teardown(item, nextitem):
    global _ACTIVE
    try:
        yield
    finally:
        if item.nodeid == CASE and _ACTIVE is not None:
            _ACTIVE.disable()
            _ACTIVE = None
