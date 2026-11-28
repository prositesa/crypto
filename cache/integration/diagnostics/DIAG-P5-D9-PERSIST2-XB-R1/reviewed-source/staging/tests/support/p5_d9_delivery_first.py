"""Original canary delivery and retained-result ordering for two D9 cases only."""

from __future__ import annotations

import inspect
import hashlib
import json
import re
import sys
import threading
import weakref
from collections import deque
from time import perf_counter_ns
from types import CodeType

import pytest

STORE = "tests/unit/store/test_paper_primary_effect_completion_v2_full.py::test_actual_query_v2_same_full_visibility_rollback_and_retirement[commit]"
RACE = "tests/sim/test_campaign_rc.py::test_rc_ft20_twenty_fresh_concurrent_submits_create_one_physical_primary"
CASES = {STORE: "store", RACE: "race"}
GROUPS = 64
ROWS = 128
HISTORY = 8
ERRORS = 8
ACTIVE = 256
_TOPIC = re.compile(r'\s*\{\s*"stream"\s*:\s*"([^"\\]{1,96})"')


def _field(value, name):
    return object.__getattribute__(value, name)


def _maybe(value, name):
    try:
        return _field(value, name)
    except AttributeError:
        return None


def _literal(value):
    if value is None or type(value) in (bool, int, float):
        return value
    if type(value) is str:
        if len(value) > 256:
            raise OverflowError("literal cap")
        return value
    return _literal(_field(value, "_value_"))


def _sequence(values):
    if type(values) not in (tuple, list) or len(values) > GROUPS:
        raise OverflowError("sequence cap/type")
    return [_literal(value) for value in values]


def _input(value):
    evidence = _field(value, "evidence")
    if len(evidence) > 32:
        raise OverflowError("evidence cap")
    return {
        "kind": _literal(_field(value, "kind")),
        "state": _literal(_field(value, "state")),
        "status": _literal(_field(value, "status")),
        "reasons": _sequence(_field(value, "reasons")),
        "evidence": [[_literal(k), _literal(v)] for k, v in evidence],
    }


def _future(value):
    if value is None:
        return None
    result = _maybe(value, "_result")
    error = _maybe(value, "_exception")
    nested = _maybe(result, "value")
    return {
        "id": id(value), "state": _literal(_maybe(value, "_state")),
        "exception_type": None if error is None else type(error).__name__,
        "result_type": None if result is None else type(result).__name__,
        "outcome_error_type": None if _maybe(result, "error") is None else type(_field(result, "error")).__name__,
        "outcome_value_type": None if nested is None else type(nested).__name__,
        "original_applied": _literal(_maybe(nested, "applied")),
    }


def _topic(text):
    if type(text) is not str:
        return None
    matched = _TOPIC.match(text[:160])
    return None if matched is None else matched[1]


def _nested(code, name):
    found = [value for value in code.co_consts if type(value) is CodeType and value.co_name == name]
    if len(found) != 1:
        raise RuntimeError("original nested callback missing/ambiguous: " + name)
    return found[0]


class Capture:
    def __init__(self, mode):
        self.mode = mode
        self.codes = {}
        self.line_codes = {}
        self.tool = None
        self.previous = {}
        self.callbacks = {}
        self.errors = []
        self.overflow = False
        self.serial = 0
        self.rows = deque(maxlen=ROWS)
        self.trimmed = 0
        self.cadence = {}
        self.watch_names = {}
        self.watch_facts = {}
        self.dependencies = None
        self.jobs = {}
        self.native_jobs = {}
        self.bridge_jobs = {}
        self.timeouts = {}
        self.first_fault = None
        self.canaries = {"!bookTicker", "!markPrice@arr@1s", "!markPrice@arr", "btcusdt@bookTicker"}
        try:
            self._load()
        except Exception as error:
            self.fault("load_original_targets", error)

    def _load(self):
        from trader.sys.service.paper_runtime import NativePaperRuntime
        from trader.sys.service.retained_job import RetainedJob

        self.observe_code = NativePaperRuntime._observe.__code__
        self.public_collect_code = RetainedJob.collect.__code__
        if self.mode == "store":
            from tests.contract.stream.scripted_server import ScriptedPeer
            from tests.unit.service.test_native_paper_order_records import _DeclaredNativePeer
            from trader.adapters.paper.market import PaperMarket
            from trader.marketdata.ingest import FrameIngest
            from trader.marketdata.link import ConnectionWatch
            from trader.marketdata.publisher import VerdictPublisher
            from trader.marketdata.supervisor import _LinkRunner

            functions = {
                "peer.frames": _DeclaredNativePeer.frames,
                "peer.send": ScriptedPeer.send_text,
                "ingest.return": FrameIngest.handle,
                "watch.canary": ConnectionWatch.canary_seen,
                "watch.facts": ConnectionWatch.facts,
                "connection.publish": _LinkRunner._complete_source_connection,
                "publisher.inputs": VerdictPublisher._inputs,
                "market": PaperMarket.observation,
            }
            self.codes = {fn.__code__: role for role, fn in functions.items()}
            self.line_codes[PaperMarket.observation.__code__] = {112}
        else:
            import asyncio.futures as futures
            from asyncio.timeouts import Timeout
            from concurrent.futures import Future

            functions = {
                "runtime.observe": NativePaperRuntime._observe,
                "retained.start": RetainedJob.start,
                "retained.seconds": RetainedJob._seconds,
                "retained.collect": RetainedJob._collect,
                "native.set_result": Future.set_result,
                "native.set_exception": Future.set_exception,
                "timeout.enter": Timeout.__aenter__,
                "timeout.fire": Timeout._on_timeout,
                "timeout.exit": Timeout.__aexit__,
            }
            self.codes = {fn.__code__: role for role, fn in functions.items()}
            chain = futures._chain_future.__code__
            self.codes[_nested(chain, "_call_set_state")] = "native.bridge_callback"
            self.codes[_nested(chain, "_set_state")] = "bridge.set_state"
            for fn, wanted in (
                (NativePaperRuntime._observe, "self._revoke_exposure()"),
                (Timeout.__aexit__, "raise TimeoutError from exc_val"),
            ):
                lines, start = inspect.getsourcelines(fn)
                self.line_codes[fn.__code__] = {
                    start + i for i, line in enumerate(lines) if line.strip() == wanted
                }

    def fault(self, where, error):
        if len(self.errors) < ERRORS:
            self.errors.append({"where": where, "type": type(error).__name__})
        else:
            self.overflow = True

    def add(self, role, data):
        self.serial += 1
        row = {"serial": self.serial, "role": role, "diag_ns": perf_counter_ns(),
               "thread_id": threading.get_ident(), **data}
        if len(self.rows) == ROWS:
            self.trimmed += 1
        self.rows.append(row)
        return row

    def tick(self, role, key, data, stamp=None):
        if key not in self.cadence and len(self.cadence) >= GROUPS:
            self.overflow = True
            return
        now = perf_counter_ns() if stamp is None else stamp
        group = self.cadence.setdefault(key, {
            "role": role, "count": 0, "last_diag_ns": None, "max_gap_ns": 0,
            "recent": deque(maxlen=HISTORY), "largest_gaps": [],
        })
        previous = group["last_diag_ns"]
        gap = None if previous is None else now - previous
        group["count"] += 1
        group["last_diag_ns"] = now
        row = {"diag_ns": now, "gap_ns": gap, **data}
        group["recent"].append(row)
        if gap is not None:
            group["max_gap_ns"] = max(group["max_gap_ns"], gap)
            group["largest_gaps"].append(row)
            group["largest_gaps"].sort(key=lambda value: value["gap_ns"], reverse=True)
            del group["largest_gaps"][HISTORY:]

    def _job(self, job):
        return {"job_id": id(job), "native": _future(_maybe(job, "_native")),
                "bridge": _future(_maybe(job, "_bridge")), "non_atomic": True}

    def _race_selected(self, role, local, frame, returned):
        obj = local.get("self")
        if role == "runtime.observe":
            job = _field(obj, "_job")
            if not returned:
                work = local.get("work")
                capture = _maybe(work, "_capture")
                system = _maybe(capture, "system")
                self.jobs[id(job)] = {
                    "work_id": None if work is None else id(work),
                    "kind": _literal(_maybe(work, "_kind")),
                    "phase": _literal(_maybe(system, "phase")),
                }
            return job, self.jobs[id(job)]
        if role.startswith("retained."):
            return (obj, self.jobs[id(obj)]) if id(obj) in self.jobs else None
        if role.startswith("native."):
            source = obj if role != "native.bridge_callback" else local.get("source")
            held = self.native_jobs.get(id(source))
            if held is not None and held[0]() is source and held[1]() is not None:
                return held[1](), held[2]
            return None
        if role == "bridge.set_state":
            bridge = local.get("future")
            held = self.bridge_jobs.get(id(bridge))
            if held is not None and held[0]() is bridge and held[1]() is not None:
                return held[1](), held[2]
            return None
        if role == "timeout.enter" and returned:
            parent = frame.f_back
            while parent is not None:
                if parent.f_code is self.public_collect_code:
                    job = parent.f_locals.get("self")
                    if id(job) in self.jobs:
                        if len(self.timeouts) >= ACTIVE:
                            raise OverflowError("timeout identity cap")
                        metadata = dict(self.jobs[id(job)])
                        self.timeouts[id(obj)] = weakref.ref(obj), weakref.ref(job), metadata
                        return job, metadata
                    return None
                parent = parent.f_back
        if role.startswith("timeout."):
            held = self.timeouts.get(id(obj))
            if held is not None and held[0]() is obj and held[1]() is not None:
                return held[1](), held[2]
        return None

    def _race_event(self, role, frame, returned, value):
        local = frame.f_locals
        selected = self._race_selected(role, local, frame, returned)
        if selected is None:
            return
        job, metadata = selected
        if role == "retained.start" and returned:
            native, bridge = _maybe(job, "_native"), _maybe(job, "_bridge")
            if len(self.native_jobs) >= ACTIVE or len(self.bridge_jobs) >= ACTIVE:
                raise OverflowError("future identity cap")
            self.native_jobs[id(native)] = weakref.ref(native), weakref.ref(job), dict(metadata)
            self.bridge_jobs[id(bridge)] = weakref.ref(bridge), weakref.ref(job), dict(metadata)
        data = {"job": self._job(job), "associated": metadata}
        if role == "retained.seconds" and returned:
            data.update({name: local.get(name) for name in ("now", "deadline_ns", "remaining")})
            data["original_return_s"] = value
        if role.startswith("timeout."):
            timeout = local["self"]
            task = _maybe(timeout, "_task")
            data.update(timeout_id=id(timeout), original_when=_maybe(timeout, "_when"),
                        original_state=_literal(_maybe(timeout, "_state")),
                        task_state=_literal(_maybe(task, "_state")),
                        original_exc_type=None if local.get("exc_type") is None else local["exc_type"].__name__)
        if role == "retained.collect" and returned:
            data["original_result_type"] = type(value).__name__
        self.add(role + (".return" if returned else ".start"), data)

    def _store_event(self, role, frame, returned, value):
        local = frame.f_locals
        if role == "peer.frames" and returned:
            peer_frame = frame.f_back
            peer = None if peer_frame is None else peer_frame.f_locals.get("peer")
            counters = local["counters"]
            counts = {}
            for wire in value:
                topic = _topic(wire)
                if topic in self.canaries:
                    counts[topic] = counts.get(topic, 0) + 1
            self.tick(role, (role, id(counters)), {
                "peer_id": None if peer is None else id(peer), "socket_counters_id": id(counters),
                "original_quiet": local.get("quiet"), "original_now_mono_ns": local.get("now_mono_ns"),
                "original_topics": _sequence(local["names"]), "canary_frame_counts": counts,
            })
        elif role == "peer.send":
            topic = _topic(local["text"])
            if topic not in self.canaries:
                return
            peer = local["self"]
            self.tick(role + (".return" if returned else ".start"), (role, returned, id(peer), topic),
                      {"peer_id": id(peer), "topic": topic})
        elif role == "ingest.return" and returned:
            source, original = local["source"], local["frame"]
            canary = _field(source, "canary")
            if len(self.canaries) >= GROUPS and canary not in self.canaries:
                raise OverflowError("canary topic cap")
            self.canaries.add(canary)
            if not _field(value, "canary"):
                return
            self.tick(role, (role, _field(source, "name"), _field(source, "generation")), {
                "connection_id": _field(source, "name"), "generation": _field(source, "generation"),
                "canary": canary, "original_received_mono_ns": _field(original, "received_mono_ns"),
                "original_sequence": _field(original, "sequence"), "original_handled_kind": _literal(_field(value, "kind")),
            })
        elif role == "connection.publish" and not returned:
            watch = _field(local["connection"], "watch")
            name = _field(local["self"], "name")
            if len(self.watch_names) >= GROUPS and id(watch) not in self.watch_names:
                raise OverflowError("watch identity cap")
            self.watch_names[id(watch)] = name
        elif role == "watch.canary" and returned:
            watch = local["self"]
            if len(self.watch_facts) >= GROUPS and id(watch) not in self.watch_facts:
                raise OverflowError("watch facts cap")
            self.tick(role, (role, id(watch)), {"watch_id": id(watch),
                      "connection_id": self.watch_names.get(id(watch)), "original_now_mono_ns": local["now_mono_ns"]})
        elif role == "watch.facts" and returned:
            watch = local["self"]
            self.watch_facts[id(watch)] = {"watch_id": id(watch), "connection_id": self.watch_names.get(id(watch)),
                **{name: _literal(_field(value, name)) for name in ("phase", "ever_live", "last_frame_mono_ns", "acked_mono_ns")}}
        elif role == "publisher.inputs" and returned and local.get("symbol") == "BTCUSDT":
            context = local["context"]
            links = _field(context, "links")
            names = list(dict.fromkeys(local["dependencies"]))
            self.dependencies = {"original_pass_now": _field(context, "now"),
                "top_link": local["top_link"], "mark_link": local["mark_link"], "book_link": local["book_link"],
                "original_connections": [{"connection_id": name, "original_input": _input(links[name]) if name in links else None} for name in names]}

    def event(self, code, returned, value=None):
        try:
            role = self.codes.get(code)
            if role is None:
                return
            frame = sys._getframe(2)
            if frame.f_code is not code:
                raise RuntimeError("original frame mismatch")
            if self.mode == "store":
                self._store_event(role, frame, returned, value)
            else:
                self._race_event(role, frame, returned, value)
        except Exception as error:
            self.fault("event", error)

    def started(self, code, _offset):
        self.event(code, False)

    def returned(self, code, _offset, value):
        self.event(code, True, value)

    def line(self, code, line):
        if line not in self.line_codes.get(code, ()):
            return
        try:
            frame = sys._getframe(1)
            if frame.f_code is not code:
                raise RuntimeError("original line frame mismatch")
            if self.mode == "race":
                error = sys.exception() or frame.f_locals.get("exc_val")
                if error is None:
                    return
                self.add("original.error_boundary", {"line": line, "exception_type": type(error).__name__})
                if self.first_fault is None:
                    self.first_fault = self.snapshot(include_fault=False)
            elif self.first_fault is None:
                market = frame.f_locals["self"]
                quality = _field(_field(_field(market, "view"), "_store"), "_quality")
                overall = _field(quality, "global_verdict")
                connections = () if overall is None else _field(overall, "connections")
                if len(connections) > GROUPS:
                    raise OverflowError("global connections cap")
                self.first_fault = {"original_market_raise_line": line,
                    "original_global_connections": [{"connection_id": _field(row, "connection_id"),
                        "original_input": _input(_field(row, "verdict"))} for row in connections],
                    "delivery": self.snapshot(include_fault=False)}
        except Exception as error:
            self.fault("line", error)

    def snapshot(self, *, include_fault=True):
        groups = []
        for data in self.cadence.values():
            groups.append({**data, "recent": list(data["recent"]), "largest_gaps": list(data["largest_gaps"])})
        row = {"status": "UNKNOWN" if self.errors or self.overflow else "OBSERVED_ONLY",
            "mode": self.mode, "qualification": "NONE_PASSIVE_DIAGNOSTIC", "observer_errors": list(self.errors),
            "overflow": self.overflow, "rows": list(self.rows), "trimmed_normal_rows": self.trimmed,
            "cadence": groups, "original_watch_facts": list(self.watch_facts.values()),
            "original_btc_dependencies": self.dependencies,
            "original_code_metadata": [{"role": role, "file": code.co_filename,
                "name": code.co_qualname, "first_line": code.co_firstlineno,
                "bytecode_sha256": hashlib.sha256(code.co_code).hexdigest()} for code, role in self.codes.items()],
            "note": "Diagnostic perf_counter_ns ordering only; original receipt/seconds operands copied separately. No product Clock/getter/retry/wait/guard/outcome mutation. Missing original return is not completed work."}
        if include_fault:
            row["first_original_fault"] = self.first_fault
        # Detach only primitive diagnostic data; no product object retained in a report.
        return json.loads(json.dumps(row))

    def enable(self):
        monitor = sys.monitoring
        self.prior_tools = tuple(monitor.get_tool(i) for i in range(6))
        self.tool = next(i for i, name in enumerate(self.prior_tools) if name is None)
        monitor.use_tool_id(self.tool, "p5-d9-original-delivery-order")
        flags = monitor.events
        for kind, callback in ((flags.PY_START, self.started), (flags.PY_RETURN, self.returned), (flags.LINE, self.line)):
            self.callbacks[kind] = monitor.register_callback(self.tool, kind, callback)
        for code in self.codes:
            self.previous[code] = monitor.get_local_events(self.tool, code)
            mask = flags.PY_START | flags.PY_RETURN
            if code in self.line_codes:
                mask |= flags.LINE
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


_ACTIVE = None
_FINALS = {}


def _report(capture, nodeid, stage):
    try:
        row = capture.snapshot()
        row.update(nodeid=nodeid, stage=stage)
        return "P5_D9_DELIVERY_FIRST " + json.dumps(row, sort_keys=True)
    except Exception as error:
        capture.fault("report", error)
        return "P5_D9_DELIVERY_FIRST " + json.dumps({"status": "UNKNOWN", "nodeid": nodeid,
            "stage": stage, "observer_errors": list(capture.errors)}, sort_keys=True)


def pytest_runtest_setup(item):
    global _ACTIVE
    mode = CASES.get(item.nodeid)
    if mode is None:
        return
    capture = Capture(mode)
    _ACTIVE = (item.nodeid, capture)
    try:
        capture.enable()
    except Exception as error:
        capture.fault("enable", error)


@pytest.hookimpl(hookwrapper=True, tryfirst=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    report = outcome.get_result()
    if _ACTIVE is not None and _ACTIVE[0] == item.nodeid:
        if report.when == "call" or (report.when == "setup" and report.failed):
            report.sections.append(("D9 original delivery ordering", _report(_ACTIVE[1], item.nodeid, "ORIGINAL_CALL_REPORT")))
    if report.when == "teardown" and item.nodeid in _FINALS:
        report.sections.append(("D9 delivery observer retirement", _FINALS.pop(item.nodeid)))


@pytest.hookimpl(hookwrapper=True, tryfirst=True)
def pytest_runtest_teardown(item, nextitem):
    global _ACTIVE
    try:
        yield
    finally:
        if _ACTIVE is not None and _ACTIVE[0] == item.nodeid:
            nodeid, capture = _ACTIVE
            try:
                capture.disable()
            except Exception as error:
                capture.fault("disable", error)
            _FINALS[item.nodeid] = _report(capture, nodeid, "FINAL_AFTER_ORIGINAL_RETIREMENT")
            _ACTIVE = None
