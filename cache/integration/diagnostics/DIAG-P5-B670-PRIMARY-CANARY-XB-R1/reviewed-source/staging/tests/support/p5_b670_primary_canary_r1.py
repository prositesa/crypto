"""One passive original PRIMARY window: aggregate canary preparation/send/accept.

No product call, getter, clock read, codec, recheck, retry or timing change.
Only six finite stage boundaries use the existing base's diagnostic perf clock.
The actual wire and correctness timestamps are original held DATA throughout.
"""
from __future__ import annotations

import pytest

from tests.support import p5_b670_initial_p4_r2 as original
from tests.support import p5_d9_rc20_base as base
from tests.support import p5_d9_rc20_remaining as held

CASES = original.CASES
EVENT_CAP = 4096
INFLIGHT_SEND_CAP = 64
KEY_CAP = 512
WIRE_CAP = 1024
WIRE_PREFIX = '{"stream": "!bookTicker", "data": '
_ACTIVE = None
_FINALS = {}


def _wire(value):
    if type(value) is not str or not value.startswith(WIRE_PREFIX):
        return None
    if len(value) > WIRE_CAP:
        raise OverflowError("selected original canary wire cap")
    return value


class Capture(original.Capture):
    def __init__(self, nodeid, kind):
        self.window_started = False
        self.window_active = False
        self.window_stopped = False
        self.canary_rows = []
        self.canary_counts = {}
        self.canary_errors = []
        self.canary_overflow = False
        self.canary_serial = 0
        self.send_inflight = {}
        self.send_reused = 0
        self.connection_signatures = set()
        self.connection_duplicate_count = 0
        self.boundary_starts = {}
        self.boundary_elapsed = {}
        self.canary_codes = {}
        super().__init__(nodeid, kind)
        # Reuse the base schema/emitter and its ONE monitoring slot.
        self.extra = self

    def _load_targets(self):
        super()._load_targets()
        from tests.contract.stream.scripted_server import ScriptedPeer
        from tests.unit.ctl import test_market_loopback_hub as peer
        from tests.unit.service import test_native_paper_order_records as actors
        from trader.marketdata.link import ConnectionWatch
        from trader.marketdata.supervisor import _LinkRunner
        from trader_domain.market_quality import evaluate_connection

        self.peer_serve_code = peer.serve_peer.__code__
        self.read_code = _LinkRunner._read.__code__
        self.canary_codes = {
            actors._resume_declared_peer.__code__: "resume",
            actors._observe_market_as_production.__code__: "market",
            actors._DeclaredNativePeer.aggregate_tops.__code__: "prepared",
            ScriptedPeer.send_text.__code__: "send",
            ConnectionWatch.canary_seen.__code__: "accepted",
            evaluate_connection.__code__: "connection",
        }
        self.targets.update({code: "canary" for code in self.canary_codes})

    def _event(self, role, data):
        self.canary_counts[role] = self.canary_counts.get(role, 0) + 1
        self.canary_serial += 1
        if len(self.canary_rows) >= EVENT_CAP:
            self.canary_overflow = True
            return
        self.canary_rows.append({"serial": self.canary_serial, "role": role, **data})

    def _error(self, role, error):
        if len(self.canary_errors) < 8:
            self.canary_errors.append({"role": role, "type": type(error).__name__})
        else:
            self.canary_overflow = True

    def _boundary(self, name, event):
        # A diagnostic elapsed clock, never an input to any product decision.
        measured = base.perf_counter_ns()
        row = {"stage": name, "event": event, "diagnostic_perf_counter_ns": measured}
        if event == "start":
            if name in self.boundary_starts:
                raise RuntimeError("a supposedly single original stage started twice")
            self.boundary_starts[name] = measured
        else:
            started = self.boundary_starts.pop(name, None)
            row["elapsed_ns"] = None if started is None else measured - started
            if started is None:
                raise RuntimeError("original stage returned without a captured start")
            self.boundary_elapsed[name] = row["elapsed_ns"]
        self._event("stage", row)

    def _serve_frame(self, frame):
        # Bounded inspection of an already-existing call chain; no object retained.
        for _ in range(12):
            if frame is None:
                return None
            if frame.f_code is self.peer_serve_code:
                return frame
            frame = frame.f_back
        raise OverflowError("existing peer caller chain cap")

    def _sender(self, frame):
        serving = self._serve_frame(frame)
        if serving is None:
            return None
        local = serving.f_locals
        return {
            "peer_object_id": id(local["peer"]),
            "counter_object_id": id(local["counters"]),
            "original_batch_now_ms": local.get("now_ms"),
        }

    def start(self, code, offset):
        role = self.canary_codes.get(code)
        try:
            if role == "resume" and not self.window_started:
                self.window_started = self.window_active = True
                self._boundary("resume", "start")
            elif role == "market" and self.window_active:
                self._boundary("market", "start")
            elif role == "send" and self.window_active:
                frame = base._frame(code)
                if frame is None:
                    raise RuntimeError("original send frame absent")
                text = _wire(frame.f_locals["text"])
                sender = self._sender(frame)
                if text is not None and sender is not None:
                    key = id(frame)
                    if key in self.send_inflight:
                        self.send_inflight.pop(key)
                        self.send_reused += 1
                    if len(self.send_inflight) >= INFLIGHT_SEND_CAP:
                        self.canary_overflow = True
                    else:
                        row = {**sender, "wire": text, "frame_identity": key}
                        self.send_inflight[key] = row
                        self._event("send_started", row)
            elif code is self.intake_code and self.window_active:
                self._boundary("intake", "start")
        except Exception as error:
            self._error("start:" + str(role), error)
        if role is None:
            super().start(code, offset)

    def returned(self, code, offset, value):
        role = self.canary_codes.get(code)
        if role is None:
            super().returned(code, offset, value)
            return
        if not self.window_active and role != "send":
            return
        try:
            frame = base._frame(code)
            if frame is None:
                raise RuntimeError("original canary return frame absent")
            local = frame.f_locals
            if role == "send":
                row = self.send_inflight.pop(id(frame), None)
                if row is not None:
                    self._event("send_completed", {**row, "original_return_type": type(value).__name__})
                return
            if not self.window_active:
                return
            if role == "resume":
                self._boundary("resume", "return")
                self._event("resume_original_readings", {name: local.get(name) for name in (
                    "mark_before", "top_before", "mark", "top", "cutoff"
                )})
            elif role == "market":
                self._boundary("market", "return")
                self._event("market_original_deadline", {"deadline_ns": local["deadline"]})
            elif role == "prepared":
                sender = self._sender(frame)
                if sender is None:
                    return
                if type(value) is not list or len(value) > 61:
                    raise OverflowError("original prepared aggregate row cap/type")
                stamp = local["now_mono_ns"]
                self._event("prepared_batch", {**sender, "original_now_mono_ns": stamp, "original_row_count": len(value)})
                for text in value:
                    wire = _wire(text)
                    if wire is None:
                        raise RuntimeError("original aggregate produced a different topic")
                    self._event("wire_prepared", {**sender, "original_now_mono_ns": stamp, "wire": wire})
            elif role == "accepted":
                parent = frame.f_back
                if parent is None or parent.f_code is not self.read_code:
                    return
                caller = parent.f_locals
                source = held._field(caller["conn"], "source")
                if held._field(source, "canary") != "!bookTicker":
                    return
                packet = caller["frame"]
                handled = caller["handled"]
                wire = _wire(held._field(packet, "text"))
                if wire is None or held._field(handled, "canary") is not True:
                    raise RuntimeError("accepted original aggregate canary lost its wire")
                watch = local["self"]
                self._event("canary_accepted", {
                    "name": held._field(source, "name"),
                    "generation": held._field(source, "generation"),
                    "source_object_id": id(source), "watch_object_id": id(watch),
                    "original_now_mono_ns": local["now_mono_ns"],
                    "frame_received_mono_ns": held._field(packet, "received_mono_ns"),
                    "frame_received_utc_ns": held._field(packet, "received_utc_ns"),
                    "frame_sequence": held._field(packet, "sequence"),
                    "watch_last_canary_after_return_ns": held._field(watch, "_last_canary"),
                    "wire": wire,
                })
            elif role == "connection":
                facts, policy = local["facts"], local["policy"]
                now = local["now_mono_ns"]
                last = held._field(facts, "last_frame_mono_ns")
                phase = held._literal(held._field(facts, "phase"))
                acknowledged = held._field(facts, "acked_mono_ns")
                connection_limit = held._field(policy, "conn_silence_ms")
                first_frame_limit = held._field(policy, "first_msg_deadline_ms")
                signature = (now, last, phase, held._field(facts, "ever_live"),
                             acknowledged, connection_limit, first_frame_limit)
                self.canary_counts["connection_returns_total"] = self.canary_counts.get("connection_returns_total", 0) + 1
                if signature in self.connection_signatures:
                    self.connection_duplicate_count += 1
                    return
                if len(self.connection_signatures) >= KEY_CAP:
                    self.canary_overflow = True
                    return
                self.connection_signatures.add(signature)
                self._event("connection_original_return", {
                    "original_now_mono_ns": now, "original_last_canary_ns": last,
                    "signed_silence_ns": None if last is None else now - last,
                    "original_conn_silence_ms": connection_limit,
                    "original_acked_mono_ns": acknowledged,
                    "original_first_msg_deadline_ms": first_frame_limit,
                    "phase": phase, "ever_live": held._field(facts, "ever_live"),
                    "state": held._literal(held._field(value, "state")),
                    "status": held._literal(held._field(value, "status")),
                    "reasons": held._literal(held._field(value, "reasons")),
                    "evidence": held._literal(held._field(value, "evidence")),
                })
        except Exception as error:
            self._error("return:" + str(role), error)

    def _freeze(self, role):
        # The independent base guard already carries all actual first-intake rows.
        # Do not copy its89-row table through remaining's64-cell sequence cap.
        self._boundary("intake", "return")
        self.window_active = False
        self.window_stopped = True
        self._record("initial.guard_snapshot_ref", {
            "path": "guard", "same_capture_guard": True,
            "scope": "original first-intake return; no duplicate guard table copied",
        })
        self.remaining._freeze_report("first_initial_p4", role)
        self.initial_done = True

    def snapshot(self):
        uncertain = bool(self.canary_errors or self.canary_overflow or self.send_inflight
                         or self.send_reused or self.boundary_starts
                         or not self.window_started or not self.window_stopped)
        return {
            "schema": "p5-primary-canary-window-v1", "qualification": "NONE_PASSIVE_DIAGNOSTIC",
            "status": "UNKNOWN" if uncertain else "OBSERVED_ONLY",
            "window_started": self.window_started, "window_active": self.window_active,
            "window_stopped_at_first_original_intake": self.window_stopped,
            "rows": list(self.canary_rows), "counts": dict(self.canary_counts),
            "observer_errors": list(self.canary_errors), "overflow": self.canary_overflow,
            "history_trimmed": 0, "unreturned_sends": list(self.send_inflight.values()),
            "reused_unreturned_send_frame_identities": self.send_reused,
            "unreturned_stage_spans": list(self.boundary_starts),
            "stage_elapsed_ns": dict(self.boundary_elapsed),
            "monitoring_tool_after_snapshot": self.tool,
            "retirement_contract": "FINAL only: base.disable clears every owned local mask, callbacks and tool, compares the original inventory. Require its independent top-level observer_errors empty and tool None; a test pass alone is no retirement proof.",
            "deduplicated_same_connection_fact_signatures": self.connection_duplicate_count,
            "limits": {"events": EVENT_CAP, "inflight_sends": INFLIGHT_SEND_CAP,
                       "connection_fact_signatures": KEY_CAP, "selected_wire_chars": WIRE_CAP},
            "clock_contract": "Stage perf_counter_ns is diagnostic elapsed only at finite boundaries. All connection, emission and received times are original held monotonic/UTC DATA. No product clock/getter is called.",
            "join_contract": "Exact selected !bookTicker wire strings join prepared/send/accepted events; duplicated wire matches or missing rows remain ambiguous/UNKNOWN. Preparation-to-reception includes server queue/send/receive/ingest; it is not a socket-only latency.",
            "snapshot_contract": "Per-original-return facts; cross-thread rows are observational, not a new atomic product publication. No acceptance inferred from a start, send or test pass.",
        }


def pytest_runtest_setup(item):
    global _ACTIVE
    if item.nodeid not in CASES:
        return
    _ACTIVE = Capture(item.nodeid, "guard")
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
            report.sections.append(("Original PRIMARY canary window", emitted))
    if report.when == "teardown" and item.nodeid in _FINALS:
        report.sections.append(("Original PRIMARY canary retirement", _FINALS.pop(item.nodeid)))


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
