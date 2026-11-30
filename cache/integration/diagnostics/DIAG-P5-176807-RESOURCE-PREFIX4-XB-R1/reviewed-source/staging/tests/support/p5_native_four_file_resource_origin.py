"""Original collected four-file prefix TCP/loop observations; no cleanup intervention."""
from __future__ import annotations

from collections import Counter, deque
import hashlib
from pathlib import Path

import pytest

from tests.support import p5_b2_original_r2 as original
from tests.support import p5_d9_rc20_base as base

CLOSED_MODULES = ('tests/unit/service/test_native_paper_fill_protection.py', 'tests/unit/service/test_native_paper_market_delivery.py', 'tests/unit/service/test_native_paper_market_refresh.py', 'tests/unit/service/test_native_paper_primary_effect_receiver.py')
ORDERED_CASES = ()
CASES = frozenset()
original.ORDERED_CASES = ORDERED_CASES
_COLLECTION_METADATA = {"complete": False, "selected_items": 0, "outside_items": 0, "duplicate_nodeids": False, "modules_seen": [], "outside_execution_count": 0, "outside_execution_first": []}
_ACTIVE = None
LOOP_CAP = 16
LOOP_TAIL = 8


class LoopSummary:
    """Primitive loop generations only, never a loop/transport/frame reference."""
    def __init__(self):
        self.active = {}
        self.closed = deque(maxlen=LOOP_TAIL)
        self.critical = []
        self.counts = Counter()
        self.generation = 0
        self.overflow = False
        self.unknown = False

    def initialized(self, identity, row):
        self.counts["initialized"] += 1
        self.generation += 1
        if identity in self.active:
            self.unknown = True
            self.counts["identity_reused_without_observed_close"] += 1
        if len(self.active) >= LOOP_CAP:
            self.overflow = True
            return
        self.active[identity] = {"generation": self.generation, **row}

    def generation_for(self, identity):
        value = self.active.get(identity)
        if value is None:
            self.unknown = True
            self.counts["unobserved_loop_generation"] += 1
            return None
        return value["generation"]

    def closed_return(self, identity, row, resources):
        self.counts["closed_return"] += 1
        previous = self.active.pop(identity, None)
        if previous is None:
            if row["stored_closed"] is True and any(
                old["loop_object_id"] == identity for old in self.closed
            ):
                self.counts["idempotent_closed_return"] += 1
                return
            self.unknown = True
            self.counts["unobserved_close_generation"] += 1
        generation = None if previous is None else previous["generation"]
        outstanding = [allocation for allocation, data in resources.active.items()
            if data["allocation_state"].get("loop_generation") == generation
            and data["allocation_state"].get("loop_object_id") == identity]
        value = {**row, "loop_generation": generation,
            "original_creation": previous, "unretired_transport_allocations": outstanding}
        if len(self.closed) == LOOP_TAIL:
            self.counts["closed_tail_trimmed"] += 1
        self.closed.append(value)
        if outstanding:
            self.counts["close_with_unretired_metadata"] += 1
            if len(self.critical) < LOOP_TAIL:
                self.critical.append(value)
            else:
                self.overflow = True

    def snapshot(self):
        return {"active": dict(self.active), "closed_tail": list(self.closed),
            "close_with_unretired_metadata": list(self.critical), "counts": dict(self.counts),
            "overflow": self.overflow, "unknown": self.unknown,
            "limits": {"active": LOOP_CAP, "closed_tail": LOOP_TAIL, "critical": LOOP_TAIL},
            "truth": "Loop close is not physical socket retirement. Id generations prevent stale-id attribution; unretired metadata alone does not prove a live kernel fd."}


class Evidence(original.Evidence):
    def __init__(self):
        super().__init__()
        self.loops = LoopSummary()
        self.pytest_source = None
        self.gc_hook = {"entered": 0, "returned": 0, "gc_entered": 0, "gc_returned": 0,
            "last_original_gc_iterations": None}
        self.scope_end = False

    def snapshot(self):
        result = super().snapshot()
        loops = self.loops.snapshot()
        result.update(loop_lifecycle=loops, actual_pytest_source=self.pytest_source,
            original_unconfigure_hook=dict(self.gc_hook), scope_end=self.scope_end,
            transport_allocation_coverage="Actual collected closed four-file prefix, all setup/call/teardown and between-case cleanup through original pytest_unconfigure. Before-first-setup, unexecuted suffix and later Config cleanup are UNKNOWN; no extra GC.")
        execution_prefix = tuple(original._EXECUTION_ORDER) == ORDERED_CASES[:len(original._EXECUTION_ORDER)]
        result.update(original_collection_attribution=dict(_COLLECTION_METADATA),
            closed_module_files=list(CLOSED_MODULES), execution_is_collected_prefix=execution_prefix,
            unexecuted_collected_suffix=max(0, len(ORDERED_CASES) - len(original._EXECUTION_ORDER)),
            scope_termination_note="A first-error run may execute only the true collected prefix. No unexecuted suffix is called passed or resource-observed.")
        if (not _COLLECTION_METADATA["complete"] or _COLLECTION_METADATA["outside_execution_count"]
            or not execution_prefix or loops["overflow"] or loops["unknown"]) or (self.scope_end and (
            not self.gc_hook["returned"] or not self.gc_hook["gc_returned"]
            or result["transport"]["active_count"]
        )):
            result["status"] = "UNKNOWN"
        return result


class Capture(original.Capture):
    def __init__(self, nodeid):
        self.phase = "setup"
        self.event_sequence = 0
        super().__init__(nodeid)

    def _load_targets(self):
        from asyncio import base_events, selector_events
        from _pytest import unraisableexception
        from types import CodeType

        self.extra = Evidence()
        self.targets = {}
        owners = (
            (selector_events._SelectorSocketTransport, "__init__", "transport.allocated"),
            (selector_events._SelectorTransport, "close", "transport.close"),
            (selector_events._SelectorTransport, "_call_connection_lost", "transport.connection_lost"),
            (selector_events._SelectorTransport, "__del__", "transport.finalizer"),
            (base_events.BaseEventLoop, "__init__", "loop.initialized"),
            (selector_events.BaseSelectorEventLoop, "close", "loop.closed"),
            (unraisableexception, "pytest_unconfigure", "pytest.original_unconfigure"),
            (unraisableexception, "gc_collect_harder", "pytest.original_gc"),
        )
        for owner, name, role in owners:
            code = getattr(getattr(owner, name, None), "__code__", None)
            supported = type(code) is CodeType
            self.extra.registration.append({"role": role, "supported": supported})
            if supported:
                self.targets[code] = role
        # Observation only: no comparison, admission or authenticity fence on this source.
        path = Path(unraisableexception.__file__)
        raw = path.read_bytes()
        self.extra.pytest_source = {"path": str(path), "sha256": hashlib.sha256(raw).hexdigest(),
            "bytes": len(raw), "observation": "actual installed pytest module source; no expected hash imposed"}

    def _transport(self, role, frame, edge):
        owner = frame.f_locals.get("self")
        missing = object()
        sock = original._data(owner, "_sock", missing)
        extra = original._data(owner, "_extra")
        loop = original._data(owner, "_loop")
        protocol = original._data(owner, "_protocol")
        allocation = self.extra.resources.current_by_id.get(id(owner))
        born = self.extra.resources.active.get(allocation)
        generation = (born["allocation_state"].get("loop_generation") if born is not None
            else None if loop is None else self.extra.loops.generation_for(id(loop)))
        view = {"cached_fd": original._primitive(original._data(owner, "_sock_fd")),
            "closing": original._primitive(original._data(owner, "_closing")),
            "socket_still_present": None if sock is missing else sock is not None,
            "loop_object_id": id(loop) if loop is not None else None,
            "loop_generation": generation,
            "protocol_type": None if protocol is None else type(protocol).__module__ + "." + type(protocol).__qualname__,
            "server_accepted": original._data(owner, "_server") is not None,
            "original_case_phase": self.phase, "observer_event_sequence": self.event_sequence,
            "cached_addresses": {name: original._primitive(extra.get(name)) for name in ("sockname", "peername")} if type(extra) is dict else None}
        self.extra.resources.observe(self.nodeid, role, edge, id(owner), view, frame)

    def start(self, code, offset):
        self.event_sequence += 1
        role = self.targets.get(code)
        try:
            frame = base._frame(code)
            if frame is None:
                return
            if role and role.startswith("transport.") and role != "transport.allocated":
                self._transport(role, frame, "start")
            elif role == "pytest.original_unconfigure":
                self.extra.gc_hook["entered"] += 1
            elif role == "pytest.original_gc":
                self.extra.gc_hook["gc_entered"] += 1
                self.extra.gc_hook["last_original_gc_iterations"] = frame.f_locals.get("iterations")
        except Exception as error:
            self.error("origin_start", error)

    def returned(self, code, offset, value):
        self.event_sequence += 1
        role = self.targets.get(code)
        try:
            frame = base._frame(code)
            if frame is None:
                return
            if role and role.startswith("transport.") and role != "transport.finalizer":
                self._transport(role, frame, "return")
            elif role in ("loop.initialized", "loop.closed"):
                loop = frame.f_locals["self"]
                row = {"loop_object_id": id(loop), "case": self.nodeid,
                    "phase": self.phase, "event_sequence": self.event_sequence,
                    "stored_closed": original._data(loop, "_closed")}
                if role == "loop.initialized":
                    self.extra.loops.initialized(id(loop), row)
                else:
                    self.extra.loops.closed_return(id(loop), row, self.extra.resources)
            elif role == "pytest.original_unconfigure":
                self.extra.gc_hook["returned"] += 1
            elif role == "pytest.original_gc":
                self.extra.gc_hook["gc_returned"] += 1
        except Exception as error:
            self.error("origin_return", error)

    def original_error(self, error):
        super().original_error(error)
        if self.extra.error_tree is not None:
            self.extra.error_tree.update(original_report_node=self.nodeid,
                original_report_phase=self.phase, observer_event_sequence=self.event_sequence)

    def line(self, code, line):
        return


@pytest.hookimpl(hookwrapper=True, tryfirst=True)
def pytest_collection_modifyitems(items):
    # Observe the FINAL original items; never select, sort, insert or mutate them.
    global ORDERED_CASES, CASES
    yield
    values = tuple(item.nodeid for item in items
        if item.nodeid.partition("::")[0] in CLOSED_MODULES)
    ORDERED_CASES = values
    CASES = frozenset(values)
    original.ORDERED_CASES = values
    original._COLLECTION_ORDER[:] = values
    seen = [name for name in CLOSED_MODULES
        if any(node.partition("::")[0] == name for node in values)]
    _COLLECTION_METADATA.update(selected_items=len(values),
        outside_items=len(items) - len(values), duplicate_nodeids=len(values) != len(CASES),
        modules_seen=seen,
        complete=bool(values) and len(seen) == len(CLOSED_MODULES)
            and len(items) == len(values) and len(values) == len(CASES))


@pytest.hookimpl(tryfirst=True)
def pytest_runtest_setup(item):
    global _ACTIVE
    if item.nodeid not in CASES:
        _COLLECTION_METADATA["outside_execution_count"] += 1
        if len(_COLLECTION_METADATA["outside_execution_first"]) < LOOP_TAIL:
            _COLLECTION_METADATA["outside_execution_first"].append(item.nodeid)
        if _ACTIVE is not None:
            # Never label an unexpected executed case as the preceding owner.
            _ACTIVE.nodeid, _ACTIVE.phase = item.nodeid, "outside_closed_collection"
            _ACTIVE.error("executed_outside_closed_collection", RuntimeError())
        return
    if _ACTIVE is None:
        _ACTIVE = Capture(item.nodeid)
        try:
            _ACTIVE.enable()
        except Exception as error:
            _ACTIVE.error("enable", error)
    _ACTIVE.nodeid, _ACTIVE.phase = item.nodeid, "setup"
    if len(original._EXECUTION_ORDER) < len(ORDERED_CASES):
        original._EXECUTION_ORDER.append(item.nodeid)
    else:
        original._SHARED_RESOURCES.collection_overflow = True


@pytest.hookimpl(hookwrapper=True, tryfirst=True)
def pytest_runtest_call(item):
    if _ACTIVE is not None and item.nodeid in CASES:
        _ACTIVE.phase = "call"
    try:
        yield
    finally:
        if _ACTIVE is not None:
            _ACTIVE.phase = "after_call"


@pytest.hookimpl(hookwrapper=True, tryfirst=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    report = outcome.get_result()
    if _ACTIVE is None or item.nodeid not in CASES:
        return
    if call.excinfo is not None:
        _ACTIVE.original_error(call.excinfo.value)
    if report.when == "call" or report.failed:
        text = _ACTIVE.emit("ORIGINAL_" + report.when.upper() + "_REPORT", report.outcome)
        if text is not None:
            report.sections.append(("Original predecessor transport facts", text))


@pytest.hookimpl(hookwrapper=True, tryfirst=True)
def pytest_runtest_teardown(item, nextitem):
    if _ACTIVE is not None:
        _ACTIVE.phase = "teardown"
    try:
        yield
    finally:
        if _ACTIVE is not None and item.nodeid in CASES:
            _ACTIVE.emit("AFTER_ORIGINAL_FIXTURE_TEARDOWN")
            _ACTIVE.phase = "between_cases"


@pytest.hookimpl(hookwrapper=True, tryfirst=True)
def pytest_unconfigure(config):
    # Outer wrapper observes original unconfigure GC; no GC/filters/hook replacement.
    if _ACTIVE is not None:
        _ACTIVE.phase = "original_unconfigure"
    try:
        yield
    finally:
        if _ACTIVE is not None:
            _ACTIVE.extra.scope_end = True
            try:
                _ACTIVE.disable()
            except Exception as error:
                _ACTIVE.error("disable", error)
            _ACTIVE.emit("AFTER_ORIGINAL_PYTEST_UNCONFIGURE")
