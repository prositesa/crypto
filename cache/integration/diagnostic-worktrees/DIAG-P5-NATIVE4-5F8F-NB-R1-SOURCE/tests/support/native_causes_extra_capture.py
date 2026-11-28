"""Temporary original-frame DATA consumer; Root owns registration and case isolation.

Use one mode per original node: funding, commit, or socket. No clock, producer,
snapshot getter, repr, allocation tracing, task, monkeypatch, or result changes.
"""

from __future__ import annotations

import weakref

ROW_CAP = 128
FAULT_CAP = 8
OBJECT_CAP = 256
SOCKET_ROW_CAP = 8192
SOCKET_OBJECT_CAP = 1024


def _field(value, name):
    return object.__getattribute__(value, name)


def _data(value):
    if value is None or type(value) in (bool, int):
        return value
    if type(value) is str and len(value) <= 256:
        return value
    if type(value) is tuple and len(value) <= 4:
        return [_data(item) for item in value]
    raise TypeError("bounded literal DATA required")


def _enum(value):
    return _data(_field(value, "_value_"))


def _enums(values):
    if type(values) is not tuple or len(values) > 32:
        raise OverflowError("enum tuple cap/type")
    return [_enum(value) for value in values]


def _optional(value, name):
    try:
        return _field(value, name)
    except AttributeError:
        return None


def _context(frame):
    rows = []
    current = frame.f_back
    for _ in range(10):
        if current is None:
            break
        code = current.f_code
        rows.append([code.co_filename[-180:], code.co_name, current.f_lineno])
        current = current.f_back
    return rows


class Capture:
    def __init__(self, mode):
        if mode not in ("funding", "commit", "socket"):
            raise ValueError("diagnostic mode")
        self.mode = mode
        self._targets = {}
        self._rows = []
        self._faults = []
        self._counts = {}
        self._objects = {}
        self._overflow = False

    def targets(self):
        if self.mode == "funding":
            from trader.sys.service import paper_funding

            self._targets = {paper_funding._forecast.__code__: "funding_forecast"}
        elif self.mode == "commit":
            from trader.risk import commit_admission as admission
            from trader.risk.native_paper import NativePaperWork, prepare_native_paper_decision
            from trader.risk.paper_config import NativePaperConfigurationOwner
            from trader.store.repos import paper

            self._targets = {
                NativePaperWork.coordinate_moved.__code__: "coordinate_moved",
                NativePaperConfigurationOwner.observed_coordinate.__code__: "observed_coordinate",
                prepare_native_paper_decision.__code__: "decision_calculation",
                paper._require_admitted.__code__: "require_admitted",
                admission.commit_admission.__code__: "commit_admission",
                admission.current_restriction.__code__: "current_restriction",
                admission._validity_refusal.__code__: "validity_refusal",
                admission._quality_refusal.__code__: "quality_refusal",
                admission._global_refusal.__code__: "global_refusal",
                admission._symbol_refusal.__code__: "symbol_refusal",
                admission._kill_refusal.__code__: "kill_refusal",
                admission._guard_refusal.__code__: "guard_refusal",
                admission._slippage_refusal.__code__: "slippage_refusal",
                admission._fresh.__code__: "admission_fresh",
            }
        else:
            from asyncio import selector_events
            from tests.contract.stream.scripted_server import ScriptedWsServer
            from tests.unit.binance_read.fake_exchange import FakeExchange

            base = selector_events._SelectorTransport
            socket = selector_events._SelectorSocketTransport
            self._targets = {
                base.__init__.__code__: "transport_base_init",
                socket.__init__.__code__: "transport_socket_init",
                base.close.__code__: "transport_close",
                base.abort.__code__: "transport_abort",
                base._force_close.__code__: "transport_force_close",
                base._call_connection_lost.__code__: "transport_connection_lost",
                socket._call_connection_lost.__code__: "transport_socket_connection_lost",
                socket.close.__code__: "transport_socket_close",
                base.__del__.__code__: "transport_del",
                FakeExchange.start.__code__: "fake_http_start",
                ScriptedWsServer.start.__code__: "fake_ws_start",
            }
        return tuple(self._targets)

    def line_targets(self):
        """Only funding needs LINE: the exact original composite refusal."""
        return tuple(self._targets) if self.mode == "funding" else ()

    def _append(self, stage, row):
        self._counts[stage] = self._counts.get(stage, 0) + 1
        if len(self._rows) < (SOCKET_ROW_CAP if self.mode == "socket" else ROW_CAP):
            self._rows.append({"stage": stage, **row})
        else:
            self._overflow = True

    def _fault(self, stage, error):
        if len(self._faults) < FAULT_CAP:
            self._faults.append({"stage": stage, "error_type": type(error).__name__})
        else:
            self._overflow = True

    def _ordinal(self, value, *, born):
        key = id(value)
        previous = self._objects.get(key)
        if previous is not None and previous[0]() is value:
            return previous[1], previous[2]
        if len(self._objects) >= (SOCKET_OBJECT_CAP if self.mode == "socket" else OBJECT_CAP):
            raise OverflowError("weak object cap")
        ordinal = len(self._objects) + 1
        self._objects[key] = (weakref.ref(value), ordinal, born)
        return ordinal, born

    def _socket(self, frame, stage):
        value = frame.f_locals["self"]
        ordinal, born = self._ordinal(value, born=stage.endswith("init.start"))
        extra = _optional(value, "_extra")
        endpoints = {}
        if type(extra) is dict:
            for name in ("sockname", "peername"):
                endpoint = extra.get(name)
                if endpoint is None or type(endpoint) is tuple:
                    endpoints[name] = _data(endpoint)
        return {
            "transport_ordinal": ordinal,
            "creation_observed": born,
            "fd": _data(_optional(value, "_sock_fd")),
            "closing": _data(_optional(value, "_closing")),
            "connection_lost": _data(_optional(value, "_conn_lost")),
            "socket_present": _optional(value, "_sock") is not None,
            "stored_endpoints": endpoints,
            "original_context": _context(frame),
        }

    def on_start(self, code, frame):
        stage = self._targets.get(code)
        if stage is None or frame is None:
            return
        try:
            if self.mode == "socket" and stage.startswith("transport_"):
                self._append(stage + ".start", self._socket(frame, stage + ".start"))
            elif stage == "require_admitted":
                self._append(stage + ".start", {"original_reason": _data(frame.f_locals["reason"])})
        except Exception as error:
            self._fault(stage, error)

    def on_line(self, code, frame, line):
        stage = self._targets.get(code)
        if self.mode != "funding" or stage is None or frame is None or line != 231:
            return
        try:
            local = frame.f_locals
            mark, history, observation, point = (
                local["mark"], local["history"], local["observation"], local["point"]
            )
            rows = local["rows"]
            if type(rows) is not tuple or len(rows) > 4:
                raise OverflowError("funding rows cap/type")
            request = _field(_field(observation, "page"), "request")
            key = local["key"]
            self._append(stage + ".original_refusal", {
                "original_line": line,
                "point_utc_ns": _data(_field(point, "utc_ns")),
                "point_mono_ns": _data(_field(point, "mono_ns")),
                "received_mono_ns": _data(local["received"]),
                "max_age_ns": _data(local["max_age_ns"]),
                "history_next_funding_ms": _data(_field(history, "next_funding_ms")),
                "mark_next_funding_ms": _data(_field(mark, "next_funding_ms")),
                "mark_event_ms": _data(_field(mark, "event_ms")),
                "history_rows": [{
                    "funding_time_ms": _data(_field(item, "funding_time_ms")),
                    "rate_type": _data(_field(item, "rate_type")),
                } for item in rows],
                "body_available_mono_ns": _data(_field(observation, "body_available_mono_ns")),
                "page_accepted_mono_ns": _data(_field(observation, "page_accepted_mono_ns")),
                "request_symbol": _data(_field(request, "symbol")),
                "request_venue": _enum(_field(request, "venue")),
                "key_symbol": _data(_field(key, "symbol")),
                "key_segment": _enum(_field(key, "segment")),
                "original_context": _context(frame),
            })
        except Exception as error:
            self._fault(stage, error)

    def on_return(self, code, frame, value):
        stage = self._targets.get(code)
        if stage is None or frame is None:
            return
        try:
            local = frame.f_locals
            if stage == "fake_http_start":
                server = _field(local["self"], "_server")
                row = {"stored_server_address": _data(_field(server, "server_address")), "original_context": _context(frame)}
            elif stage == "fake_ws_start":
                row = {"stored_port": _data(_field(local["self"], "port")), "original_context": _context(frame)}
            elif self.mode == "socket":
                row = self._socket(frame, stage + ".return")
            elif self.mode == "funding":
                row = {"original_return": True}
            elif stage == "decision_calculation":
                row = {
                    "result_type": type(_field(value, "result")).__name__,
                    "after_present": _field(value, "after") is not None,
                    "step_present": _field(value, "step") is not None,
                }
            elif stage in ("coordinate_moved", "observed_coordinate"):
                work = local["self"] if stage == "coordinate_moved" else local["work"]
                ordinal, _ = self._ordinal(work, born=False)
                row = {
                    "work_ordinal": ordinal,
                    "original_return": _data(value),
                    "work_coordinate": _data(_field(work, "_coordinate")),
                    "work_accounted_root_present": _field(work, "_accounted_root") is not None,
                    "work_accounted_coordinate": _data(_field(work, "_accounted_coordinate")),
                }
            else:
                row = {"original_return": _data(value)}
                for name in ("now_utc", "now", "at", "maximum", "invalidated_at"):
                    if name in local:
                        row[name] = _data(local[name])
                moment = local.get("moment")
                if moment is not None:
                    row["original_moment"] = {
                        name: _data(_field(moment, name))
                        for name in ("mono_ns", "utc_ns", "usable")
                    }
                    row["original_moment"]["state"] = _enum(_field(moment, "state"))
                answer = local.get("answer")
                if answer is not None:
                    row["valid_until_utc_ns"] = _data(_field(_field(answer, "verdict"), "valid_until_utc_ns"))
                if stage == "guard_refusal":
                    guard, bound = local["guard"], local["bound"]
                    row["guard_present"] = guard is not None
                    row["guard_bound_present"] = bound is not None
                    row["guard_as_of_ns"] = None if guard is None else _data(_field(guard, "as_of_ns"))
                    row["bound_as_of_utc_ns"] = None if bound is None else _data(_field(bound, "as_of_utc_ns"))
                    row["max_guard_age_ns"] = _data(_field(local["policy"], "max_guard_age_ns"))
                if stage in ("global_refusal", "symbol_refusal"):
                    for name in ("global_now", "symbol_now"):
                        verdict = local.get(name)
                        if verdict is not None:
                            row[name] = {
                                "as_of_mono_ns": _data(_field(verdict, "as_of_mono_ns")),
                                "state": _enum(_field(verdict, "state")),
                                "ntc_codes": _enums(_field(verdict, "ntc_codes")),
                            }
                            if name == "symbol_now":
                                row[name]["excluded"] = _data(_field(verdict, "excluded"))
                                row[name]["provisional"] = _data(_field(verdict, "provisional"))
                row["original_context"] = _context(frame)
            self._append(stage + ".return", row)
        except Exception as error:
            self._fault(stage, error)

    def snapshot(self):
        return {
            "mode": self.mode,
            "status": "UNKNOWN" if self._faults or self._overflow or not self._rows else "OBSERVED_ONLY",
            "rows": list(self._rows),
            "counts": dict(self._counts),
            "observer_faults": list(self._faults),
            "overflow": self._overflow,
            "qualification": "NONE; original subject errors and warnings preserved",
            "limits": {"rows": SOCKET_ROW_CAP if self.mode == "socket" else ROW_CAP, "faults": FAULT_CAP, "weak_objects": SOCKET_OBJECT_CAP if self.mode == "socket" else OBJECT_CAP},
            "missing_return_rule": "No local unwind event is installed; absent returns remain UNKNOWN, never completed spans.",
        }
