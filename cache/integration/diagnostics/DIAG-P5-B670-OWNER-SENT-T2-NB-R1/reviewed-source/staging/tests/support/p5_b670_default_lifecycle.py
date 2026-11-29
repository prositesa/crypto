"""Exact-three passive lifecycle DATA; original bodies, Tasks and waits unchanged.

Reuse the proven R4 active-resource summary and sole monitoring-slot lifecycle.
No product/clock/fact getter, predicate, Future method, GC or retry is invoked.
"""
from __future__ import annotations

import ast
import inspect
import sys
import textwrap
from types import CodeType

from tests.support import p5_b2_original_r2 as original
from tests.support import p5_d9_rc20_base as base

ORDERED_CASES = (
    "tests/unit/service/test_default_paper_execution.py::test_owner_start_uses_actual_native_hub_and_all_selected_keys",
    "tests/unit/service/test_default_paper_execution.py::test_original_service_recovers_same_file_created_and_holds_sent_before_s9[SENT]",
    "tests/unit/service/test_default_paper_execution.py::test_cancelled_close_observer_retains_original_drain_task",
)
original.ORDERED_CASES = ORDERED_CASES
original.CASES = frozenset(ORDERED_CASES)
ROW_CAP_PER_ROLE = 8


def _task(value):
    if value is None:
        return None
    error = original._data(value, "_exception")
    return {"object_id": id(value), "stored_state": original._primitive(original._data(value, "_state")),
        "stored_exception_type": None if error is None else type(error).__name__}


def _owner(value):
    requests = original._data(value, "_requests")
    if type(requests) is not set or len(requests) > 32:
        raise OverflowError("original owner request set cap")
    return {"owner_id": id(value), "stored_closed": original._data(value, "_closed"),
        "stored_started": original._data(value, "_started"),
        "requests": [_task(task) for task in requests],
        "closing": _task(original._data(value, "_closing")),
        "startup": _task(original._data(value, "_startup")),
        "events": _task(original._data(value, "_events")),
        "market": _task(original._data(value, "_market")),
        "last_error_type": None if original._data(value, "_last_error") is None else type(original._data(value, "_last_error")).__name__}


def _answer(value):
    if value is None:
        return None
    verdict = original._data(value, "verdict")
    return {"answer_type": type(value).__name__,
        "approval_present": original._data(value, "approval") is not None,
        "decision": base._literal(original._data(verdict, "decision")),
        "reason_codes": base._literal(original._data(verdict, "reason_codes"))}


def _result(value):
    report = original._data(value, "report", value)
    answer = original._data(value, "answer")
    return {"type": type(value).__name__,
        "report": {name: base._literal(original._data(report, name)) for name in
            ("status", "code", "paper_order_id", "order_state", "intent_id")},
        "intake_answer": _answer(answer),
        "tool_verdict_type": type(original._data(value, "verdict")).__name__}


def _lines(function):
    text, first = inspect.getsourcelines(function)
    return ast.parse(textwrap.dedent("".join(text))), first


class Evidence(original.Evidence):
    def snapshot(self):
        value = super().snapshot()
        value["transport_allocation_coverage"] = "Only actual allocations during these three selected monitoring windows; pre-existing/between-window ownership UNKNOWN. No full-suite allocator attribution inferred from the GC emission site."
        return value


class Capture(original.Capture):
    def __init__(self, nodeid):
        self.lifecycle_counts = {}
        self.pause_ids = {}
        self.line_targets = {}
        super().__init__(nodeid)

    def _load_targets(self):
        from asyncio import selector_events
        from threading import Event
        from trader.execution import dispatch
        from trader.execution.engine import ExecEngine
        from trader.sys.service.paper_execution import NativePaperExecution
        from trader.sys.service.paper_service import NativePaperService
        from tests.unit.service import test_default_paper_execution as cases

        self.extra = Evidence()
        self.targets = {}
        for owner, name, role in (
            (selector_events._SelectorSocketTransport, "__init__", "transport.allocated"),
            (selector_events._SelectorTransport, "close", "transport.close"),
            (selector_events._SelectorTransport, "_call_connection_lost", "transport.connection_lost"),
            (selector_events._SelectorTransport, "__del__", "transport.finalizer"),
        ):
            code = getattr(getattr(owner, name, None), "__code__", None)
            supported = type(code) is CodeType
            self.extra.registration.append({"role": role, "supported": supported})
            if supported:
                self.targets[code] = role
        for owner, name in (
            (NativePaperService, "start_execution"), (NativePaperService, "submit"),
            (NativePaperService, "evaluate"), (NativePaperService, "close"),
            (NativePaperExecution, "_submit_result"), (NativePaperExecution, "_evaluate"),
            (NativePaperExecution, "_observe_market"), (NativePaperExecution, "_retain"),
            (NativePaperExecution, "drain"), (NativePaperExecution, "_close"),
            (ExecEngine, "submit"),
        ):
            self.targets[getattr(owner, name).__code__] = "life." + owner.__name__ + "." + name
        self.targets[dispatch._write.__code__] = "life.original_dispatch_write"
        self.targets[Event.wait.__code__] = "life.original_pause_wait"
        self.pause_code = cases._pause_request_market.__wrapped__.__code__
        self.targets[self.pause_code] = "life.original_pause_fixture"
        pause_tree, pause_first = _lines(cases._pause_request_market.__wrapped__)
        yields = [pause_first + node.lineno - 1 for node in ast.walk(pause_tree)
            if isinstance(node, ast.Yield)]
        if len(yields) != 1:
            raise RuntimeError("original pause yield point ambiguous")
        self.line_targets[self.pause_code] = {yields[0]: "pause_fixture_yield"}
        observe_tree, observe_first = _lines(NativePaperExecution._observe_market)
        original_gate = [node for node in ast.walk(observe_tree) if isinstance(node, ast.If)
            and isinstance(node.test, ast.Call) and isinstance(node.test.func, ast.Name)
            and node.test.func.id == "any"]
        if len(original_gate) != 1 or len(original_gate[0].body) != 1 or not isinstance(original_gate[0].body[0], ast.Return):
            raise RuntimeError("original closed-gate return point ambiguous")
        self.line_targets[NativePaperExecution._observe_market.__code__] = {
            observe_first + original_gate[0].body[0].lineno - 1: "original_closed_gate_return"}

    def enable(self):
        # Original R4 has no funding targets here; keep the same sole slot and teardown.
        super().enable()
        if self.tool is not None:
            for code in self.line_targets:
                mask = sys.monitoring.get_local_events(self.tool, code)
                sys.monitoring.set_local_events(self.tool, code, mask | sys.monitoring.events.LINE)

    def _record(self, role, row):
        count = self.lifecycle_counts.get(role, 0) + 1
        self.lifecycle_counts[role] = count
        if count <= ROW_CAP_PER_ROLE:
            self.add(role, row)
        # Extra healthy repeats are aggregate counts, never unexplained event-list overflow.

    def start(self, code, offset):
        role = self.targets.get(code)
        if role is None:
            return
        try:
            frame = base._frame(code)
            if frame is None:
                return
            if role.startswith("transport."):
                if role != "transport.allocated":
                    self._transport(role, frame, "start")
                return
            local = frame.f_locals
            if role == "life.original_pause_wait":
                event = self.pause_ids.get(id(local["self"]))
                if event is not None:
                    self._record(role + ".start", {"event": event, "original_timeout": local.get("timeout")})
                return
            row = {"edge": "start", "original_line": frame.f_lineno,
                "original_deadline_ns": local.get("deadline_ns")}
            if role.startswith("life.NativePaperExecution."):
                row["owner"] = _owner(local["self"])
            self._record(role + ".start", row)
        except Exception as error:
            self.error("lifecycle_start", error)

    def returned(self, code, offset, value):
        role = self.targets.get(code)
        if role is None:
            return
        try:
            frame = base._frame(code)
            if frame is None:
                return
            if role.startswith("transport."):
                if role != "transport.finalizer":
                    self._transport(role, frame, "return")
                return
            local = frame.f_locals
            if role == "life.original_pause_wait":
                event = self.pause_ids.get(id(local["self"]))
                if event is not None:
                    self._record(role + ".return", {"event": event, "original_timeout": local.get("timeout"),
                        "original_return": original._primitive(value)})
                return
            row = {"edge": "return", "original_line": frame.f_lineno,
                "actual_return": _result(value), "original_deadline_ns": local.get("deadline_ns")}
            if role.startswith("life.NativePaperExecution."):
                row["owner"] = _owner(local["self"])
            if role.endswith("._retain"):
                row["original_retained_task"] = _task(local.get("task"))
            self._record(role + ".return", row)
        except Exception as error:
            self.error("lifecycle_return", error)

    def line(self, code, line):
        point = self.line_targets.get(code, {}).get(line)
        if point is None:
            return
        try:
            frame = base._frame(code)
            if frame is None:
                return
            local = frame.f_locals
            if point == "pause_fixture_yield":
                if len(self.pause_ids) + 2 > 8:
                    raise OverflowError("original pause-event metadata cap")
                owner_id = id(local["owner"])
                for name in ("entered", "release"):
                    self.pause_ids[id(local[name])] = {"name": name, "owner_id": owner_id}
                self._record("life.pause_fixture_ready", {"owner": _owner(local["owner"]),
                    "entered_id": id(local["entered"]), "release_id": id(local["release"])})
            else:
                self._record("life.original_closed_gate_return", {"line": line,
                    "original_deadline_ns": local.get("deadline_ns"), "owner": _owner(local["self"]),
                    "fact": "original any(closed gate) branch reached its existing return; observer never calls Hub/view/verdict or evaluates it again"})
        except Exception as error:
            self.error("lifecycle_original_line", error)

    def emit(self, stage, outcome=None):
        # Aggregate counts are bounded by the fixed roles; copied into own diagnostic rows.
        self.add("life.summary", {"callback_counts": dict(self.lifecycle_counts),
            "kept_rows_per_role": ROW_CAP_PER_ROLE, "pause_events": dict(self.pause_ids),
            "limits": "no objects/frames retained; 8 rows per role, original transport active128/unclosed32/stack12",
            "coverage": "PY_RETURN absence means no observed return, not inferred exception/cancellation. Original report/error tree remains authoritative."})
        return super().emit(stage, outcome)


# Reuse only the existing diagnostic plugin's hook/metadata plumbing, not product ports.
original.Capture = Capture
pytest_collection_modifyitems = original.pytest_collection_modifyitems
pytest_runtest_setup = original.pytest_runtest_setup
pytest_runtest_makereport = original.pytest_runtest_makereport
pytest_runtest_teardown = original.pytest_runtest_teardown
