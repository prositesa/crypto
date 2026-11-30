"""Finite original B2 funding/resource observations; no product call is replaced."""
from __future__ import annotations

import ast
import copy
from collections import Counter, deque
import inspect
import sys
import textwrap
import traceback
from types import CodeType

import pytest

from tests.support import p5_d9_rc20_base as base

ORDERED_CASES = (
    "tests/unit/service/test_default_paper_execution.py::test_two_actual_selected_keys_start_and_publish_without_subset",
    "tests/unit/service/test_default_paper_execution.py::test_original_service_recovers_same_file_created_and_holds_sent_before_s9[SENT]",
)
CASES = frozenset(ORDERED_CASES)
_COLLECTION_ORDER = []
_EXECUTION_ORDER = []
TOKEN = "PAPER_FUNDING_CUT_NO_LONGER_CURRENT"
RESOURCE_CAP = 128
STACK_CAP = 12
PERIOD_CAP = 8
RETIRED_CAP = 8
UNCLOSED_CAP = 32
ERROR_CAP = 65536
_ACTIVE = None
_FINALS = {}


def _data(value, name, default=None):
    try:
        return object.__getattribute__(value, name)
    except AttributeError:
        return default


def _primitive(value):
    if value is None or type(value) in (int, bool):
        return value
    if type(value) is str:
        return value[:512]
    if type(value) is tuple and len(value) <= PERIOD_CAP:
        return tuple(_primitive(part) for part in value)
    return {"unrecorded_type": type(value).__name__}


def _stack(frame):
    rows = []
    while frame is not None and len(rows) < STACK_CAP:
        rows.append((frame.f_code.co_filename, frame.f_code.co_name, frame.f_lineno))
        frame = frame.f_back
    return rows


def _cut(value):
    if value is None:
        return None
    return {name: _primitive(_data(value, name)) for name in ("utc_ns", "mono_ns", "periods")}


def _raise_lines(function):
    lines, first = inspect.getsourcelines(function)
    tree = ast.parse(textwrap.dedent("".join(lines)))
    return frozenset(first + node.lineno - 1 for node in ast.walk(tree)
        if isinstance(node, ast.Raise) and node.exc is not None
        and any(isinstance(value, ast.Constant) and value.value == TOKEN
            for value in ast.walk(node.exc)))


class ResourceSummary:
    """Only primitive metadata survives between the two selected cases."""
    def __init__(self):
        self.active = {}
        self.current_by_id = {}
        self.counts = Counter()
        self.node_counts = {}
        self.retired_tail = deque(maxlen=RETIRED_CAP)
        self.unclosed = []
        self.sequence = 0
        self.highwater = 0
        self.overflow = False
        self.collection_overflow = False
        self.unknown_unclosed = 0

    def observe(self, nodeid, role, edge, identity, view, frame):
        self.sequence += 1
        sequence = self.sequence
        event = role + "." + edge
        self.counts[event] += 1
        counts = self.node_counts.setdefault(nodeid, Counter())
        counts[event] += 1
        allocation = self.current_by_id.get(identity)
        row = self.active.get(allocation)
        if role == "transport.allocated":
            if row is not None:
                self.counts["identity_reused_without_observed_retirement"] += 1
                row["identifier_reused_at_event"] = sequence
            if len(self.active) >= RESOURCE_CAP:
                self.overflow = True
                self.counts["active_cap_refused_allocation"] += 1
                self.current_by_id.pop(identity, None)
                return
            allocation = sequence
            row = {"allocation_event": allocation, "allocation_node": nodeid,
                "transport_object_id": identity, "allocation_state": view,
                "original_allocation_stack": _stack(frame), "lifecycle": {}}
            self.active[allocation] = row
            self.current_by_id[identity] = allocation
            self.highwater = max(self.highwater, len(self.active))
        if row is not None:
            stages = row["lifecycle"]
            stage = stages.setdefault(event, {"count": 0, "first_event": sequence, "last_event": sequence})
            stage["count"] += 1
            stage["last_event"] = sequence
            row["last_node"] = nodeid
            row["last_event"] = sequence
            row["last_state"] = view
        else:
            self.counts["unattributed." + event] += 1
        if role == "transport.finalizer" and view["socket_still_present"] is True:
            self.counts["original_unclosed_finalizer"] += 1
            if row is None:
                self.unknown_unclosed += 1
            if len(self.unclosed) < UNCLOSED_CAP:
                self.unclosed.append({"finalizer_event": sequence, "finalizer_node": nodeid,
                    "transport_object_id": identity, "actual_state": view,
                    "original_finalizer_stack": _stack(frame),
                    "allocation_lifecycle": None if row is None else copy.deepcopy(row),
                    "allocation_status": "UNKNOWN_BEFORE_OBSERVER" if row is None else "OBSERVED_ORIGINAL_ALLOCATION"})
            else:
                self.overflow = True
        # This sole metadata retirement requires the real original close callback
        # to RETURN with the actual cached _sock explicitly None, never a guess.
        if role == "transport.connection_lost" and edge == "return" and view["socket_still_present"] is False:
            if row is not None:
                self.counts["observed_connection_lost_retired"] += 1
                self.retired_tail.append({"allocation_event": allocation,
                    "allocation_node": row["allocation_node"], "retirement_node": nodeid,
                    "retirement_event": sequence, "cached_fd": row["allocation_state"]["cached_fd"],
                    "lifecycle": copy.deepcopy(row["lifecycle"]),
                    "proof": "ORIGINAL_CONNECTION_LOST_RETURN_SOCK_NONE"})
                self.active.pop(allocation)
                if self.current_by_id.get(identity) == allocation:
                    self.current_by_id.pop(identity)
            else:
                self.counts["unattributed_observed_retirement"] += 1

    def snapshot(self):
        return {"active_metadata": list(self.active.values()),
            "active_count": len(self.active), "active_highwater": self.highwater,
            "aggregate_counts": dict(self.counts),
            "counts_by_selected_node": {node: dict(rows) for node, rows in self.node_counts.items()},
            "last_retired_summaries": list(self.retired_tail),
            "reserved_original_unclosed_finalizers": self.unclosed,
            "unknown_unclosed_allocation_count": self.unknown_unclosed,
            "collection_order": list(_COLLECTION_ORDER), "execution_order": list(_EXECUTION_ORDER),
            "expected_native_definition_order": list(ORDERED_CASES),
            "original_order_matches": list(_COLLECTION_ORDER) == list(ORDERED_CASES),
            "ownership_note": "Metadata only, no object/socket/loop/frame refs. Unobserved between-case closes are not invented; active metadata is not an OS census.",
            "overflow": self.overflow or self.collection_overflow}


_SHARED_RESOURCES = ResourceSummary()


class Evidence:
    def __init__(self):
        self.resources = _SHARED_RESOURCES
        self.registration = []
        self.error_tree = None
        self.overflow = False

    def snapshot(self):
        unknown = (self.overflow or self.resources.overflow or self.resources.collection_overflow
            or self.resources.unknown_unclosed > 0
            or any(not row["supported"] for row in self.registration))
        return {"status": "UNKNOWN" if unknown else "OBSERVED_ONLY",
            "resource_code_registration": self.registration,
            "transport": self.resources.snapshot(),
            "transport_allocation_coverage": "Only actual allocations during the two monitoring windows; earlier/between-window ownership UNKNOWN",
            "original_error_tree": self.error_tree, "overflow": self.overflow or self.resources.overflow,
            "limits": {"active_resources": RESOURCE_CAP, "retired_tail": RETIRED_CAP,
                "reserved_unclosed": UNCLOSED_CAP, "stack": STACK_CAP,
                "periods": PERIOD_CAP, "original_error_characters": ERROR_CAP}}


class Capture(base.Capture):
    def __init__(self, nodeid):
        self.periods = {}
        self.funding_raise_lines = {}
        super().__init__(nodeid, "b2_original")

    def _load_targets(self):
        from asyncio import selector_events
        from trader.sys.service import paper_funding as funding
        from tests.unit.service import test_default_paper_execution as cases
        self.extra = Evidence()
        self.validate_code = funding.NativePaperFunding.validate.__code__
        self.period_code = funding._period.__code__
        self.restore_code = funding.same_restore_period.__code__
        self.targets = {self.validate_code: "funding.validate", self.period_code: "funding.period",
            self.restore_code: "funding.same_restore_period"}
        self.funding_raise_lines = {
            self.validate_code: _raise_lines(funding.NativePaperFunding.validate),
            self.restore_code: _raise_lines(funding.same_restore_period)}
        if any(len(lines) != 1 for lines in self.funding_raise_lines.values()):
            raise RuntimeError("Original funding emitters ambiguous")
        for name in ("_leave_original_restart_row", "_resume_original_service_files"):
            self.targets[getattr(cases, name).__code__] = "phase." + name
        owners = ((selector_events._SelectorSocketTransport, "__init__", "transport.allocated"),
            (selector_events._SelectorTransport, "close", "transport.close"),
            (selector_events._SelectorTransport, "_call_connection_lost", "transport.connection_lost"),
            (selector_events._SelectorTransport, "__del__", "transport.finalizer"))
        for owner, name, role in owners:
            code = getattr(getattr(owner, name, None), "__code__", None)
            supported = type(code) is CodeType
            self.extra.registration.append({"role": role, "supported": supported})
            if supported:
                self.targets[code] = role

    def _load_remaining(self):
        # Base only supplies its already-used atomic slot / output lifecycle.
        pass

    def enable(self):
        super().enable()
        if self.tool is not None:
            for code in self.funding_raise_lines:
                sys.monitoring.set_local_events(self.tool, code,
                    sys.monitoring.events.PY_START | sys.monitoring.events.PY_RETURN | sys.monitoring.events.LINE)

    def _transport(self, role, frame, edge):
        owner = frame.f_locals.get("self")
        missing = object()
        sock = _data(owner, "_sock", missing)
        extra = _data(owner, "_extra")
        loop = _data(owner, "_loop")
        view = {"cached_fd": _primitive(_data(owner, "_sock_fd")),
            "closing": _primitive(_data(owner, "_closing")),
            "socket_still_present": None if sock is missing else sock is not None,
            "loop_object_id": id(loop) if loop is not None else None,
            "cached_addresses": {name: _primitive(extra.get(name)) for name in ("sockname", "peername")} if type(extra) is dict else None}
        self.extra.resources.observe(self.nodeid, role, edge, id(owner), view, frame)

    def start(self, code, _offset):
        try:
            frame = base._frame(code)
            role = self.targets.get(code)
            if frame is None:
                return
            if code is self.validate_code:
                if len(self.periods) >= 16:
                    self.overflow = True
                    return
                self.periods[id(frame)] = []
            elif role and role.startswith("phase."):
                self.add(role, {"edge": "start", "state": _primitive(frame.f_locals.get("state"))})
            elif role and role.startswith("transport.") and role != "transport.allocated":
                self._transport(role, frame, "start")
        except Exception as error:
            self.error("b2_start", error)

    def returned(self, code, _offset, value):
        try:
            frame = base._frame(code)
            role = self.targets.get(code)
            if frame is None:
                return
            if code is self.period_code:
                parent = frame.f_back
                if parent is not None and parent.f_code is self.validate_code:
                    rows = self.periods.get(id(parent))
                    if rows is not None:
                        if len(rows) < PERIOD_CAP:
                            rows.append(_primitive(value))
                        else:
                            self.overflow = True
            elif code is self.validate_code:
                self.periods.pop(id(frame), None)
            elif role and role.startswith("phase."):
                self.add(role, {"edge": "return"})
            elif role and role.startswith("transport.") and role != "transport.finalizer":
                self._transport(role, frame, "return")
        except Exception as error:
            self.error("b2_return", error)

    def line(self, code, line):
        if line not in self.funding_raise_lines.get(code, ()):
            return
        try:
            frame = base._frame(code)
            if frame is None:
                return
            local = frame.f_locals
            row = {"status": "ORIGINAL_RAISE_LINE_BEFORE_EXECUTION", "line": line,
                "token": TOKEN, "original_stack": _stack(frame)}
            if code is self.validate_code:
                cut, current, age = local.get("cut"), local.get("current"), local.get("age")
                before, after = _data(cut, "mono_ns"), _data(current, "mono_ns")
                delta = after - before if type(after) is int and type(before) is int else None
                row.update({"cut": _cut(cut), "current_point": {name: _primitive(_data(current, name)) for name in ("utc_ns", "mono_ns")},
                    "original_age_bound_ns": age, "signed_age_ns": delta,
                    "original_period_returns": self.periods.pop(id(frame), []),
                    "period_operand_note": "Age short-circuit may leave original period operand NOT_EVALUATED; no period getter is repeated."})
            else:
                row.update({"restored": _cut(local.get("restored")), "fresh": _cut(local.get("fresh"))})
            self.add(self.targets[code] + ".original_raise_line", row, fault=True)
        except Exception as error:
            self.error("b2_raise_line", error)

    def original_error(self, error):
        original = "".join(traceback.format_exception(error))
        if len(original) > ERROR_CAP:
            self.extra.overflow = True
            original = original[:ERROR_CAP]
        self.extra.error_tree = {"exception_type": type(error).__name__, "full_original_no_locals": original,
            "complete": len(original) < ERROR_CAP}


@pytest.hookimpl(hookwrapper=True, tryfirst=True)
def pytest_collection_modifyitems(items):
    # Observe the final original list; never sort, select, insert or mutate items.
    yield
    selected = [item.nodeid for item in items if item.nodeid in CASES]
    if len(selected) > len(ORDERED_CASES):
        _SHARED_RESOURCES.collection_overflow = True
    _COLLECTION_ORDER[:] = selected[:len(ORDERED_CASES)]


def pytest_runtest_setup(item):
    global _ACTIVE
    if item.nodeid not in CASES:
        return
    if len(_EXECUTION_ORDER) < len(ORDERED_CASES):
        _EXECUTION_ORDER.append(item.nodeid)
    else:
        _SHARED_RESOURCES.collection_overflow = True
    _ACTIVE = Capture(item.nodeid)
    try:
        _ACTIVE.enable()
    except Exception as error:
        _ACTIVE.error("enable", error)


@pytest.hookimpl(hookwrapper=True, tryfirst=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    report = outcome.get_result()
    if _ACTIVE is not None and _ACTIVE.nodeid == item.nodeid and report.when in ("setup", "call", "teardown"):
        if call.excinfo is not None:
            try:
                _ACTIVE.original_error(call.excinfo.value)
            except Exception as error:
                _ACTIVE.error("original_error", error)
        if report.when == "call" or report.failed:
            emitted = _ACTIVE.emit("ORIGINAL_" + report.when.upper() + "_REPORT", report.outcome)
            if emitted is not None:
                report.sections.append(("Original B2 passive facts", emitted))
    if report.when == "teardown" and item.nodeid in _FINALS:
        report.sections.append(("Original B2 retired observer", _FINALS.pop(item.nodeid)))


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
