"""One original loopback case: passive original frames/returns, no replacements."""
from __future__ import annotations

from collections import Counter
import faulthandler
import json
import sys
from time import perf_counter_ns

import pytest

CASE = "tests/integration/service/test_market_loopback.py::test_recorded_loopback_obeys_the_actual_kernel_uid"
PREFIX = "P5-LOOPBACK-UID "
ROW_CAP = 8
CRITICAL_CAP = 32
ERROR_CAP = 16
FIRST_WAIT_LINE = 192
_ACTIVE = None


def data(value, name, default=None):
    try:
        return object.__getattribute__(value, name)
    except AttributeError:
        return default


def scalar(value):
    if value is None or type(value) in (int, bool, float):
        return value
    if type(value) is str:
        return value[:1024]
    enum = data(value, "_value_")
    if type(enum) in (str, int):
        return enum
    return {"unrecorded_type": type(value).__qualname__}


def fields(value, names):
    return None if value is None else {name: scalar(data(value, name)) for name in names}


def top(value):
    return fields(value, ("symbol", "update_id", "event_ms", "tx_ms", "source", "venue_tag"))


def event(value):
    snapshot = data(value, "snapshot")
    return {"kind": scalar(data(value, "kind")), "symbol": scalar(data(value, "symbol")),
            "as_of_mono_ns": scalar(data(value, "as_of_mono_ns")),
            "top": top(data(snapshot, "top"))}


def frame_for(code):
    frame = sys._getframe(1)
    try:
        while frame is not None and frame.f_code is not code:
            frame = frame.f_back
        return frame
    finally:
        del frame


class Capture:
    def __init__(self):
        from tests.contract.stream.scripted_server import ScriptedPeer
        from tests.integration.service import test_market_loopback as fixture
        from trader.marketdata.events import EventBroker, EventSubscription, SnapshotWatcher
        from trader.marketdata.ingest import FrameIngest
        from trader.marketdata.link import ConnectionWatch
        from trader.marketdata.loopmon import LagMonitor
        from trader.marketdata.session import MarketHub
        from trader.marketdata.state import MarketStateStore
        from trader.marketdata.supervisor import _LinkRunner
        from trader_domain.market_quality import is_overage_message

        self.first_code = fixture._first_top.__code__
        self.apply_code = MarketStateStore.apply_book_top.__code__
        self.age_code = MarketStateStore._is_overage.__code__
        self.targets = {
            self.first_code: "fixture.first_top",
            fixture._until.__code__: "fixture.subscription_ready",
            fixture._kernel_branch.__code__: "fixture.kernel_branch",
            ScriptedPeer.send_text.__code__: "wire.send_text",
            FrameIngest.handle.__code__: "ingest.handle",
            self.apply_code: "store.apply_book_top",
            self.age_code: "store.original_age",
            is_overage_message.__code__: "store.original_age_predicate",
            LagMonitor.set_estimate.__code__: "lag.original_set_estimate",
            _LinkRunner._on_listed.__code__: "link.listed",
            _LinkRunner._after_failure.__code__: "link.failure",
            ConnectionWatch.check.__code__: "link.original_watchdog",
            MarketHub._publish.__code__: "hub.publish",
            SnapshotWatcher.look.__code__: "hub.original_top_diff",
            EventBroker.publish.__code__: "event.original_publish",
            EventSubscription.wants.__code__: "event.original_filter",
            EventSubscription.get.__code__: "event.original_get",
        }
        self.rows = {}
        self.counts = Counter()
        self.critical = []
        self.errors = []
        self.overflow = False
        self.sequence = 0
        self.tool = None
        self.prior_tools = None
        self.first_started = None
        self.first_active = False
        self.dumped = False
        self.retired = False

    def error(self, where, error):
        if len(self.errors) < ERROR_CAP:
            self.errors.append({"where": where, "type": type(error).__qualname__})
        else:
            self.overflow = True

    def add(self, role, row, *, critical=False):
        self.sequence += 1
        self.counts[role] += 1
        recorded = {"sequence": self.sequence, "role": role, **row}
        rows = self.rows.setdefault(role, [])
        if len(rows) < ROW_CAP:
            rows.append(recorded)
        if critical:
            if len(self.critical) < CRITICAL_CAP:
                self.critical.append(recorded)
            else:
                self.overflow = True

    def selected(self, role, frame):
        if role == "store.original_age":
            return frame.f_back is not None and frame.f_back.f_code is self.apply_code
        if role == "store.original_age_predicate":
            parent = frame.f_back
            return parent is not None and parent.f_code is self.age_code and self.selected("store.original_age", parent)
        if role.startswith("event."):
            value = frame.f_locals.get("event")
            return role == "event.original_get" or (
                scalar(data(value, "kind")) == "TOP" and data(value, "symbol") == "BTCUSDT"
            )
        if role == "store.apply_book_top":
            return data(data(frame.f_locals["event"], "top"), "symbol") == "BTCUSDT"
        return True

    def start(self, code, _offset):
        try:
            role = self.targets[code]
            frame = frame_for(code)
            if frame is None:
                self.error("start_frame", RuntimeError())
                return
            if role == "fixture.first_top":
                self.first_started = perf_counter_ns()
                self.first_active = True
                peer = frame.f_locals["peer"]
                self.add(role + ".start", {"peer_id": id(peer), "peer_path": scalar(data(data(peer, "request"), "path")),
                    "peer_finished_stored": scalar(data(data(peer, "finished"), "_value"))})
            elif role == "wire.send_text":
                local = frame.f_locals
                text = local["text"]
                self.add(role + ".start", {"peer_id": id(local["self"]), "inside_first_top": self.first_active,
                    "text": scalar(text), "text_chars": len(text), "text_truncated": len(text) > 1024})
            elif role == "fixture.kernel_branch":
                self.add(role + ".start", {})
            elif role == "link.failure":
                self.add(role, {"link": scalar(data(frame.f_locals["self"], "name")),
                    "failure": fields(frame.f_locals["failure"], ("kind", "detail"))}, critical=True)
        except Exception as error:
            self.error("start", error)

    def returned(self, code, _offset, value):
        try:
            role = self.targets[code]
            frame = frame_for(code)
            if frame is None or not self.selected(role, frame):
                return
            local = frame.f_locals
            if role == "store.original_age_predicate":
                self.add(role, {"lag_ms": scalar(local["lag_ms"]),
                    "max_msg_age_ms": scalar(data(local["policy"], "max_msg_age_ms")),
                    "returned": scalar(value)}, critical=value is True)
            elif role == "store.original_age":
                self.add(role, {"receipt": fields(local["receipt"], ("mono_ns", "utc_ns")),
                    "event_ms": scalar(local["event_ms"]), "lag_ms": scalar(local.get("lag")),
                    "sample": scalar(local["sample"]), "returned": scalar(value)}, critical=value is True)
            elif role == "store.apply_book_top":
                self.add(role, {"top": top(data(local["event"], "top")),
                    "receipt": fields(local["receipt"], ("mono_ns", "utc_ns")),
                    "connection": scalar(local["connection"]), "source_class": scalar(local["source_class"]),
                    "returned": scalar(value)}, critical=scalar(value) != "APPLIED" or scalar(data(data(local["event"], "top"), "source")) == "STREAM")
            elif role == "lag.original_set_estimate":
                self.add(role, {"estimate": fields(local["estimate"], ("offset_ns", "uncertainty_ns", "sample_age_ns", "rtt_ns", "samples_usable")),
                    "stored_offset_ns": scalar(data(local["self"], "_offset_ns")),
                    "stored_uncertainty_ms": scalar(data(local["self"], "_uncertainty_ms"))})
            elif role == "ingest.handle":
                source, incoming = local["source"], local["frame"]
                decoded = local.get("decoded")
                self.add(role, {"source": fields(source, ("name", "generation", "canary")),
                    "frame": fields(incoming, ("sequence", "received_mono_ns", "received_utc_ns", "size_bytes")),
                    "decoded_type": type(decoded).__qualname__, "decoded_top": top(data(decoded, "top")),
                    "handled": fields(value, ("kind", "canary"))}, critical=scalar(data(value, "kind")) == "BOOK_TOP")
            elif role in ("event.original_publish", "event.original_filter"):
                row = {"event": event(local["event"]), "returned": scalar(value)}
                if role == "event.original_filter":
                    owner = local["self"]
                    row.update(kinds=[scalar(x) for x in data(owner, "_kinds")],
                        symbols=None if data(owner, "_symbols") is None else sorted(data(owner, "_symbols")))
                self.add(role, row, critical=role.endswith("filter") and value is False)
            elif role == "event.original_get":
                self.add(role, {"event": event(value)})
            elif role == "hub.original_top_diff":
                found = [event(item) for item in value[:8]]
                self.add(role, {"now_mono_ns": scalar(local["now_mono_ns"]), "tops": scalar(local["tops"]),
                    "marks": scalar(local["marks"]), "found": found, "found_count": len(value), "truncated": len(value) > 8})
            elif role == "hub.publish":
                self.add(role, {"as_of_mono_ns": scalar(data(local["result"], "as_of_mono_ns")),
                    "stored_subscription_count": len(data(data(local["self"], "_broker"), "_subscriptions"))})
            elif role == "link.listed":
                self.add(role, {"link": scalar(data(local["self"], "name")),
                    "generation": scalar(data(local["conn"], "generation")), "now_mono_ns": scalar(local["now_mono_ns"])})
            elif role == "link.original_watchdog":
                self.add(role, {"now_mono_ns": scalar(local["now_mono_ns"]),
                    "failure": fields(value, ("kind", "detail")),
                    "last_canary": scalar(data(local["self"], "_last_canary")),
                    "settings": fields(data(local["self"], "_settings"), ("first_msg_deadline_ns", "silence_abort_ns"))}, critical=value is not None)
            elif role == "wire.send_text":
                self.add(role + ".return", {"peer_id": id(local["self"]), "inside_first_top": self.first_active})
            elif role == "fixture.first_top":
                self.first_active = False
                self.add(role + ".return", {"diagnostic_elapsed_ns": perf_counter_ns() - self.first_started})
            elif role in ("fixture.subscription_ready", "fixture.kernel_branch"):
                self.add(role + ".return", {"returned": scalar(value)})
        except Exception as error:
            self.error("returned:" + self.targets[code], error)

    def line(self, code, line):
        if code is not self.first_code or line != FIRST_WAIT_LINE:
            return
        try:
            frame = frame_for(code)
            local = frame.f_locals
            value = local.get("value")
            feed = data(local.get("events"), "_feed")
            self.add("fixture.original_wait_view", {"snapshot_present": value is not None,
                "top": top(data(value, "top")), "feed_closed_stored": scalar(data(feed, "_closed")),
                "fifo_count": len(data(feed, "_fifo")), "getters_count": len(data(feed, "_getters"))})
        except Exception as error:
            self.error("line", error)

    def unwind(self, code, _offset, error):
        if code not in self.targets:
            return
        try:
            self.add(self.targets[code] + ".unwind", {"exception_type": type(error).__qualname__}, critical=type(error).__name__ != "CancelledError")
            if code is self.first_code:
                self.first_active = False
                self.add("fixture.first_top.original_exit", {"exception_type": type(error).__qualname__,
                    "diagnostic_elapsed_ns": perf_counter_ns() - self.first_started}, critical=True)
                if isinstance(error, TimeoutError) and not self.dumped:
                    self.dumped = True
                    faulthandler.dump_traceback(file=sys.stderr, all_threads=True)
        except Exception as failure:
            self.error("unwind", failure)

    def enable(self):
        self.prior_tools = tuple(sys.monitoring.get_tool(i) for i in range(6))
        free = [i for i in range(6) if self.prior_tools[i] is None]
        if not free:
            self.error("no_monitor_slot", RuntimeError())
            return
        tool = free[-1]
        sys.monitoring.use_tool_id(tool, "p5-loopback-uid-original-path")
        self.tool = tool
        events = sys.monitoring.events
        for flag, callback in ((events.PY_START, self.start), (events.PY_RETURN, self.returned),
                               (events.LINE, self.line), (events.PY_UNWIND, self.unwind)):
            sys.monitoring.register_callback(tool, flag, callback)
        for code in self.targets:
            flags = events.PY_START | events.PY_RETURN
            if code is self.first_code:
                flags |= events.LINE
            sys.monitoring.set_local_events(tool, code, flags)
        sys.monitoring.set_events(tool, events.PY_UNWIND)

    def disable(self):
        if self.tool is None:
            return
        tool, self.tool = self.tool, None
        try:
            sys.monitoring.set_events(tool, 0)
        except Exception as error:
            self.error("disable_global", error)
        for code in self.targets:
            try:
                sys.monitoring.set_local_events(tool, code, 0)
            except Exception as error:
                self.error("disable_local", error)
        for flag in (sys.monitoring.events.PY_START, sys.monitoring.events.PY_RETURN,
                     sys.monitoring.events.LINE, sys.monitoring.events.PY_UNWIND):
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

    def emit(self, stage, outcome=None):
        result = {"nodeid": CASE, "stage": stage, "original_report_outcome": outcome,
            "status": "UNKNOWN" if self.errors or self.overflow else "OBSERVED_ONLY",
            "rows": self.rows, "counts": dict(self.counts), "critical": self.critical,
            "omitted_normal_rows": {role: count - len(self.rows[role]) for role, count in self.counts.items() if count > len(self.rows[role])},
            "overflow": self.overflow, "observer_errors": self.errors,
            "owned_monitor_retired": self.retired, "limits": {"first_rows_per_role": ROW_CAP, "critical": CRITICAL_CAP, "errors": ERROR_CAP},
            "scope": "Original selected case only; frame locals/immutable fields and original returns. No product calls, clocks, getters, parsing, retry, timer changes or replacements. Unrecorded/omitted normal rows remain unknown; no cause from absence alone."}
        encoded = PREFIX + json.dumps(result, sort_keys=True)
        sys.stderr.write(encoded + "\n")
        sys.stderr.flush()
        return encoded


def pytest_runtest_setup(item):
    global _ACTIVE
    if item.nodeid != CASE:
        return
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
        report.sections.append(("Loopback original path", _ACTIVE.emit("ORIGINAL_CALL_REPORT_AFTER_MONITOR_RETIREMENT", report.outcome)))


@pytest.hookimpl(hookwrapper=True, tryfirst=True)
def pytest_runtest_teardown(item, nextitem):
    global _ACTIVE
    try:
        yield
    finally:
        if item.nodeid == CASE and _ACTIVE is not None:
            _ACTIVE.disable()
            _ACTIVE = None
