"""Four original b670 cases, passive original CAS/Phase3 boundary DATA, r2.

Loaded only in Linux by the existing official DIAG caller. No callable, clock,
producer, fixture, deadline, task, retry, item order or subject value is replaced.
Only local monitoring events are installed; no global exception event is used.
"""

from __future__ import annotations

import ast
from collections import Counter, deque
import inspect
import json
import sys
import textwrap

import pytest

ORDERED_CASES = (
    "tests/unit/service/test_native_paper_economic_currentness.py::test_actual_primary_dispatch_restriction_judges_the_current_root_by_content",
    "tests/unit/service/test_native_paper_primary_effect_receiver.py::test_genuine_volatile_publication_before_full_is_judged_by_content[probe]",
    "tests/unit/service/test_native_paper_primary_effect_receiver.py::test_genuine_single_commit_refuses_only_restricting_content[probe]",
    "tests/unit/service/test_native_paper_system_journal.py::test_genuine_system_post_full_source_error_accounts_and_retires_original_work",
)
CASES = frozenset(ORDERED_CASES)
PREFIX = "P5-B670-CLOCK-MATCHER "
ROOT_PARTS = ("head", "books", "receipts", "contexts", "records", "clock", "market")
ROW_CAP = 64
FAULT_CAP = 8
INFLIGHT_CAP = 64
ITEM_CAP = 32
STACK_CAP = 16
_ACTIVE = None
_FINALS = {}


def _data(value, name, default=None):
    # Every requested name below is an inspected stored field, never a product
    # property/getter. In particular status/estimate/Clock methods are not read.
    try:
        return object.__getattribute__(value, name)
    except AttributeError:
        return default


def _literal(value):
    if value is None or type(value) in (bool, int):
        return value
    if type(value) is str:
        if len(value) > 256:
            raise OverflowError("literal cap")
        return value
    held = _data(value, "_value_")
    if type(held) is str and len(held) <= 256:
        return held
    raise TypeError("unexpected primitive/enum")


def _values(values):
    if type(values) is not tuple or len(values) > ITEM_CAP:
        raise OverflowError("sequence cap/type")
    return [_literal(value) for value in values]


def _fields(value, names):
    return {name: _literal(_data(value, name)) for name in names}


def _quality(value):
    if value is None:
        return None
    row = _fields(value, (
        "state", "own_state", "provisional", "excluded", "gate_open",
        "book_judged", "as_of_mono_ns",
    ))
    row["object_id"] = id(value)
    row["reasons"] = _values(_data(value, "reasons"))
    row["ntc_codes"] = _values(_data(value, "ntc_codes"))
    inputs = _data(value, "inputs")
    if type(inputs) is not tuple or len(inputs) > ITEM_CAP:
        raise OverflowError("input cap/type")
    row["inputs"] = []
    for original in inputs:
        part = _fields(original, (
            "kind", "state", "status", "since_mono_ns", "enter_hold_ms",
        ))
        part["reasons"] = _values(_data(original, "reasons"))
        evidence = _data(original, "evidence")
        if type(evidence) is not tuple or len(evidence) > ITEM_CAP:
            raise OverflowError("evidence cap/type")
        part["evidence"] = [[_literal(key), _literal(number)] for key, number in evidence]
        row["inputs"].append(part)
    return row


def _clock_quality(value):
    if value is None:
        return {"status": "UNKNOWN_NO_ORIGINAL_GLOBAL_QUALITY"}
    row = _fields(value, (
        "state", "clock_state", "rest_state", "symbol_floor", "as_of_mono_ns",
    ))
    row["object_id"] = id(value)
    row["clock_state_status"] = (
        "UNKNOWN_ORIGINAL_CLOCK_STATE_NONE"
        if row["clock_state"] is None else "ORIGINAL_STORED_CLOCK_STATE"
    )
    for name in ("reasons", "ntc_codes", "floor_reasons"):
        row[name] = _values(_data(value, name))
    inputs = _data(value, "inputs")
    if type(inputs) is not tuple or len(inputs) > ITEM_CAP:
        raise OverflowError("global input cap/type")
    row["original_latency_inputs"] = []
    for original in inputs:
        if _literal(_data(original, "kind")) != "LATENCY":
            continue
        part = _fields(original, (
            "kind", "state", "status", "since_mono_ns", "enter_hold_ms",
        ))
        part["reasons"] = _values(_data(original, "reasons"))
        evidence = _data(original, "evidence")
        if type(evidence) is not tuple or len(evidence) > ITEM_CAP:
            raise OverflowError("global latency evidence cap/type")
        part["evidence"] = [[_literal(key), _literal(number)] for key, number in evidence]
        row["original_latency_inputs"].append(part)
    row["status"] = (
        "ORIGINAL_STORED_GLOBAL_QUALITY"
        if len(row["original_latency_inputs"]) == 1
        else "UNKNOWN_MISSING_OR_AMBIGUOUS_ORIGINAL_LATENCY_INPUT"
    )
    row["raw_offset_estimate"] = "UNKNOWN_NOT_PRODUCED_AT_THIS_ORIGINAL_READ"
    return row


def _frame(code):
    frame = sys._getframe(1)
    while frame is not None:
        if frame.f_code is code:
            return frame
        frame = frame.f_back
    return None


def _stack(frame):
    rows = []
    while frame is not None and len(rows) < STACK_CAP:
        rows.append((frame.f_code.co_filename, frame.f_code.co_qualname, frame.f_lineno))
        frame = frame.f_back
    return rows


def _source_lines(function, select):
    lines, first = inspect.getsourcelines(function)
    tree = ast.parse(textwrap.dedent("".join(lines)))
    found = [first + node.lineno - 1 for node in ast.walk(tree) if select(node)]
    if len(found) != 1:
        raise RuntimeError("original boundary is absent or ambiguous")
    return found[0]


def _cas_if(node):
    return (
        isinstance(node, ast.If)
        and isinstance(node.test, ast.Compare)
        and ast.dump(node.test, include_attributes=False)
        == ast.dump(ast.parse("repository._root is base", mode="eval").body,
                    include_attributes=False)
    )


def _phase3_raise(node):
    return (
        isinstance(node, ast.Raise)
        and node.exc is not None
        and any(isinstance(part, ast.Constant) and part.value
                == "Phase3 market verdict does not permit current Paper matching"
                for part in ast.walk(node.exc))
    )


class Capture:
    def __init__(self, nodeid):
        self.nodeid = nodeid
        self.rows = deque(maxlen=ROW_CAP)
        self.faults = []
        self.counts = Counter()
        self.errors = []
        self.overflow = False
        self.trimmed = 0
        self.cas = {}
        self.market = {}
        self.tool = None
        self.prior = None
        self.targets = {}

    def error(self, role, error):
        if len(self.errors) < FAULT_CAP:
            self.errors.append({"where": role, "exception_type": type(error).__name__})
        else:
            self.overflow = True

    def add(self, role, row, *, fault=False):
        self.counts[role] += 1
        payload = {"role": role, "ordinal": self.counts[role], **row}
        if len(self.rows) == ROW_CAP:
            self.trimmed += 1
        self.rows.append(payload)
        if fault:
            if len(self.faults) < FAULT_CAP:
                self.faults.append(payload)
            else:
                self.overflow = True

    def enable(self):
        if sys.platform != "linux":
            raise RuntimeError("UNRUN-PENDING-LINUX")
        from trader.adapters.paper.market import PaperMarket
        from trader.admin.ctl.clock_service import _refresh_result
        from trader.marketdata.state import MarketStateStore, MarketViewImpl
        from trader.risk.memory_store import OwnedClockController
        from trader_domain.market_quality import SymbolVerdict

        self.probe = OwnedClockController.probe_once.__code__
        self.refresh = _refresh_result.__code__
        self.view = MarketViewImpl.verdict.__code__
        self.stored = MarketStateStore.stored_verdict.__code__
        self.observation = PaperMarket.observation.__code__
        self.status = SymbolVerdict.status.fget.__code__
        self.cas_line = _source_lines(OwnedClockController.probe_once, _cas_if)
        self.raise_line = _source_lines(PaperMarket.observation, _phase3_raise)
        self.targets = {
            self.probe: "clock.probe", self.refresh: "clock.refresh_result",
            self.view: "market.verdict", self.observation: "market.observation",
            self.status: "market.original_status", self.stored: "market.stored_verdict",
        }
        self.prior = tuple(sys.monitoring.get_tool(i) for i in range(6))
        free = [i for i, owner in enumerate(self.prior) if owner is None]
        if not free:
            raise RuntimeError("no unowned local monitoring tool")
        self.tool = free[-1]
        sys.monitoring.use_tool_id(self.tool, "p5-b670-clock-matcher")
        events = sys.monitoring.events
        sys.monitoring.register_callback(self.tool, events.LINE, self.line)
        sys.monitoring.register_callback(self.tool, events.PY_RETURN, self.returned)
        for code in self.targets:
            flags = events.PY_RETURN
            if code in (self.probe, self.observation):
                flags |= events.LINE
            sys.monitoring.set_local_events(self.tool, code, flags)

    def line(self, code, line):
        if not ((code is self.probe and line == self.cas_line)
                or (code is self.observation and line == self.raise_line)):
            return
        try:
            frame = _frame(code)
            if frame is None:
                raise RuntimeError("original frame missing")
            local = frame.f_locals
            if code is self.probe:
                if len(self.cas) >= INFLIGHT_CAP:
                    self.overflow = True
                    return
                base, candidate = local["base"], local["candidate"]
                current = _data(local["repository"], "_root")
                # This is the ORIGINAL lock-held CAS branch, before its condition.
                # Only ids/bools are retained; no root/frame/task refs escape.
                row = {
                    "boundary": "ORIGINAL_LOCK_HELD_CAS_BEFORE_CONDITION",
                    "line": line, "base_id": id(base), "candidate_id": id(candidate),
                    "current_id": id(current), "current_is_base": current is base,
                    "changed_parts": [name for name in ROOT_PARTS
                                      if _data(current, name) is not _data(base, name)],
                    "base_part_ids": {name: id(_data(base, name)) for name in ROOT_PARTS},
                    "current_part_ids": {name: id(_data(current, name)) for name in ROOT_PARTS},
                    "stack": _stack(frame),
                }
                row["explicit_test_probe_in_original_stack"] = any(
                    name == "_advance_original_decision_clock"
                    for _file, name, _line in row["stack"]
                )
                self.cas[id(frame)] = row
            else:
                verdict = local["verdict"]
                row = {
                    "boundary": "ORIGINAL_PHASE3_RAISE_BEFORE_EXECUTION",
                    "line": line, "stack": _stack(frame),
                    "original_arguments": {
                        "max_age_ns": local["max_age_ns"],
                        "profile_type": type(local["profile"]).__name__,
                        "prior": _fields(local["prior"], (
                            "book_update_id", "mark_event_ms", "contract_event_ms")),
                        "captured_operation_clock": _fields(local["clock"], ("utc_ns", "mono_ns")),
                    },
                    "original_now": local["now"],
                    "publication_stamps": {
                        "mark": _data(local["snapshot"], "mark_received_mono_ns"),
                        "top": _data(local["snapshot"], "top_received_mono_ns"),
                        "contract": _data(local["contract"], "received_mono_ns"),
                    },
                    "original_verdict": _quality(verdict),
                    "original_verdict_read_and_status": self.market.pop(id(frame), None),
                }
                row["publication_ages_ns"] = {
                    name: local["now"] - stamp
                    for name, stamp in row["publication_stamps"].items()
                }
                self.add("market.phase3_refusal", row, fault=True)
        except Exception as error:
            self.error("line", error)

    def returned(self, code, _offset, value):
        try:
            frame = _frame(code)
            if frame is None:
                raise RuntimeError("original return frame missing")
            local = frame.f_locals
            if code is self.probe:
                row = self.cas.pop(id(frame), None)
                if row is None:
                    raise RuntimeError("original probe CAS boundary unobserved")
                row.update(
                    original_published=local["published"],
                    original_result_type=type(value).__name__,
                    original_sample=_fields(local["sample"], (
                        "offset_ns", "rtt_ns", "uncertainty_ns", "anchor_utc_ns",
                        "anchor_mono_ns", "server_time_ms")),
                    original_cas_and_published_agree=(row["current_is_base"] is local["published"]),
                )
                self.add("clock.probe_return", row, fault=(local["published"] is False
                    and row["explicit_test_probe_in_original_stack"]))
            elif code is self.refresh:
                original_stack = _stack(frame)
                explicit = any(name == "_advance_original_decision_clock"
                               for _file, name, _line in original_stack)
                self.add("clock.refresh_result", {
                    "original_argument_type": type(local["result"]).__name__,
                    "original_return": _literal(value), "stack": original_stack,
                    "explicit_test_probe_in_original_stack": explicit,
                }, fault=_literal(value) == "STALE" and explicit)
            elif code is self.view:
                parent = frame.f_back
                if parent is None or parent.f_code is not self.observation:
                    return
                if len(self.market) >= INFLIGHT_CAP:
                    self.overflow = True
                    return
                stored = local.get("stored")
                now = local["now"]
                original = {
                    "original_view_frame_id": id(frame),
                    "original_observation_frame_id": id(parent),
                    "original_verdict_return": _quality(value),
                    "original_now": now,
                    "original_stored_present": stored is not None,
                    "original_stored": _quality(stored),
                    "returned_is_stored": stored is not None and value is stored,
                    "original_max_age_ns": _data(local["self"], "_verdict_max_age_ns"),
                    "stored_age_ns_from_original_now": None if stored is None
                        else now - _data(stored, "as_of_mono_ns"),
                }
                self.market[id(parent)] = original
                self.add("market.original_verdict_return", original)
            elif code is self.stored:
                parent = frame.f_back
                observation = None if parent is None else parent.f_back
                if (parent is None or parent.f_code is not self.view
                        or observation is None or observation.f_code is not self.observation):
                    return
                current = local["current"]
                global_quality = _clock_quality(_data(current, "global_verdict"))
                now = parent.f_locals["now"]
                stamp = global_quality.get("as_of_mono_ns")
                age = None if stamp is None else now - stamp
                self.add("market.original_stored_clock_quality", {
                    "original_published_quality_id": id(current),
                    "original_stored_symbol_verdict_id": None if value is None else id(value),
                    "original_view_frame_id": id(parent),
                    "original_observation_frame_id": id(observation),
                    "original_view_now": now,
                    "original_global_age_ns": age,
                    "age_status": "UNKNOWN_NOT_ORIGINALLY_PUBLISHED" if age is None else (
                        "UNKNOWN_NEGATIVE_ORIGINAL_AGE" if age < 0 else "OBSERVED_ORIGINAL_AGE"),
                    "original_global_clock_quality": global_quality,
                })
            elif code is self.status:
                parent = frame.f_back
                if parent is not None and parent.f_code is self.observation:
                    self.add("market.original_status_return", {
                        "original_self_verdict_id": id(local["self"]),
                        "original_observation_frame_id": id(parent),
                        "original_return": _literal(value),
                    })
            elif code is self.observation:
                self.market.pop(id(frame), None)
                self.add("market.observation_return", {"original_result_type": type(value).__name__})
        except Exception as error:
            self.error("return", error)

    def disable(self):
        if self.tool is None:
            return
        tool, self.tool = self.tool, None
        for code in self.targets:
            try:
                sys.monitoring.set_local_events(tool, code, 0)
            except Exception as error:
                self.error("disable_local", error)
        events = sys.monitoring.events
        for event in (events.LINE, events.PY_RETURN):
            try:
                sys.monitoring.register_callback(tool, event, None)
            except Exception as error:
                self.error("unregister", error)
        try:
            sys.monitoring.free_tool_id(tool)
        except Exception as error:
            self.error("free_tool", error)
        if tuple(sys.monitoring.get_tool(i) for i in range(6)) != self.prior:
            self.error("monitor_inventory_changed", RuntimeError())

    def emit(self, stage, outcome):
        payload = {
            "schema": "p5-b670-clock-matcher-v2", "nodeid": self.nodeid,
            "qualification": "NONE_PASSIVE_DIAGNOSTIC", "stage": stage,
            "original_pytest_outcome": outcome,
            "status": "UNKNOWN" if self.errors or self.overflow else "OBSERVED_ONLY",
            "rows": list(self.rows), "reserved_first_refusals": self.faults,
            "counts": dict(self.counts), "trimmed_normal_rows": self.trimmed,
            "observer_errors": self.errors, "overflow": self.overflow,
            "unreturned_probe_boundaries": len(self.cas),
            "unreturned_market_reads": len(self.market),
            "monitoring_retired": self.tool is None,
            "limits": {"normal": ROW_CAP, "reserved_first": FAULT_CAP,
                       "inflight": INFLIGHT_CAP, "items": ITEM_CAP, "stack": STACK_CAP},
            "interpretation": "Original values only. No new Clock/getter reads. No causality/acceptance from a pass or absent refusal. Monitoring adds overhead; this is not performance evidence.",
        }
        if self.cas or self.market:
            payload["status"] = "UNKNOWN"
        encoded = PREFIX + json.dumps(payload, sort_keys=True)
        sys.stderr.write(encoded + "\n")
        sys.stderr.flush()
        return encoded


def pytest_runtest_setup(item):
    global _ACTIVE
    if item.nodeid not in CASES:
        return
    _ACTIVE = Capture(item.nodeid)
    try:
        _ACTIVE.enable()
    except Exception as error:
        _ACTIVE.error("enable", error)


@pytest.hookimpl(hookwrapper=True, tryfirst=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    report = outcome.get_result()
    if _ACTIVE is not None and _ACTIVE.nodeid == item.nodeid and (report.when == "call" or report.failed):
        try:
            report.sections.append(("Original CLOCK/MATCHER facts", _ACTIVE.emit(
                "ORIGINAL_" + report.when.upper() + "_REPORT", report.outcome)))
        except Exception as error:
            _ACTIVE.error("emit_report", error)
    if report.when == "teardown" and item.nodeid in _FINALS:
        report.sections.append(("Original CLOCK/MATCHER monitoring retired", _FINALS.pop(item.nodeid)))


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
            try:
                _FINALS[item.nodeid] = _ACTIVE.emit("FINAL_AFTER_ORIGINAL_TEARDOWN", None)
            except Exception as error:
                _ACTIVE.error("emit_final", error)
            _ACTIVE = None
