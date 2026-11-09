"""HOST_STDLIB_MECHANISM_ONLY: no project imports, owner, runtime or native authority."""
from __future__ import annotations
import ast
import asyncio
import hashlib
import json
import sys
import threading
import time
import types
import weakref
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

assert sys.version_info[:2] == (3, 14)
source = Path(sys.argv[1])
expected = "003735a2ea41ec248326165589e739288088a985b82259e58b758a35b9dba5c5"
raw = source.read_bytes()
assert hashlib.sha256(raw).hexdigest() == expected
parsed = ast.parse(raw.decode("utf-8"))
names = ("_TypedMarketCostFrame", "_TypedMarketCopyObservation", "_OriginalHttpObservation")
nodes = [node for node in parsed.body if isinstance(node, ast.ClassDef) and node.name in names]
assert tuple(node.name for node in nodes) == names
module_name = "_recon_host_typed_cost_mechanism_data"
assert module_name not in sys.modules
module = types.ModuleType(module_name)
module.__dict__.update({"dataclass": dataclass, "field": field, "asyncio": asyncio,
                        "perf_counter_ns": time.perf_counter_ns,
                        "Callable": Callable, "CodeType": types.CodeType})
sys.modules[module_name] = module
program = ast.Module(body=[ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0), *nodes], type_ignores=[])
ast.fix_missing_locations(program)
exec(compile(program, str(source), "exec"), module.__dict__)
Collector = module.__dict__["_TypedMarketCopyObservation"]
Observation = module.__dict__["_OriginalHttpObservation"]

class DataClock:
    def __init__(self):
        self.reads = 0
    def monotonic_ns(self):
        self.reads += 1
        return time.monotonic_ns()

class DataThreadReader:
    def __init__(self):
        self.reads = 0
        self.original = threading.get_ident
    def __call__(self):
        self.reads += 1
        return self.original()

class DataA:
    def __getattribute__(self, _name):
        raise AssertionError("DATA value getter must not run")
class DataB:
    pass
class DataOther:
    pass

sentinel = RuntimeError("HOST_DATA_SENTINEL")
active_context = None

def copied(kind):
    if kind == "RAISE":
        raise sentinel
    if kind == "PARTIAL":
        assert active_context is not None
        active_context.__exit__(None, None, None)
        return DataA()
    if isinstance(kind, int) and kind >= 10:
        return copied(kind - 1) if kind > 10 else DataA()
    return DataA() if kind == 0 else DataB() if kind == 1 else DataOther()

def published(kind):
    return copied(kind)

def quality(kind):
    return published(kind)

def outside():
    raise sentinel

cost_codes = ((copied.__code__, "COST_TYPED_COPY"),
              (published.__code__, "COST_RISK_PUBLISH"),
              (quality.__code__, "COST_QUALITY_PASS"))
kinds = ((DataA, "DATA_A"), (DataB, "DATA_B"))
results = []

def fresh():
    clock = DataClock()
    thread = DataThreadReader()
    collector = Collector(cost_codes, kinds, clock, thread, threading.get_ident())
    observer = Observation(dict(cost_codes), time.perf_counter_ns(), 0, 1, typed_kind_cost=collector)
    return collector, observer, clock, thread

@contextmanager
def observe(collector, observer):
    before = tuple(sys.monitoring.get_tool(i) for i in range(6))
    available = tuple(i for i, item in enumerate(before) if item is None)
    assert available
    tool = available[0]
    assert sys.monitoring.get_events(tool) == 0
    assert all(sys.monitoring.get_local_events(tool, code) == 0 for code, _ in cost_codes)
    sys.monitoring.use_tool_id(tool, "host-typed-kind-DATA-mechanism")
    callbacks = ((sys.monitoring.events.PY_START, observer.begin),
                 (sys.monitoring.events.PY_RETURN, observer.returned),
                 (sys.monitoring.events.PY_UNWIND, observer.unwound))
    try:
        for event, callback in callbacks:
            assert sys.monitoring.register_callback(tool, event, callback) is None
        sys.monitoring.set_events(tool, sys.monitoring.events.PY_UNWIND)
        flags = sys.monitoring.events.PY_START | sys.monitoring.events.PY_RETURN
        for code, _ in cost_codes:
            sys.monitoring.set_local_events(tool, code, flags)
        yield
    finally:
        sys.monitoring.set_events(tool, 0)
        for code, _ in cost_codes:
            sys.monitoring.set_local_events(tool, code, 0)
        for event, callback in callbacks:
            assert sys.monitoring.register_callback(tool, event, None) is callback
        assert sys.monitoring.get_events(tool) == 0
        assert all(sys.monitoring.get_local_events(tool, code) == 0 for code, _ in cost_codes)
        sys.monitoring.free_tool_id(tool)
        collector.retire()
        assert sys.monitoring.get_tool(tool) is None
        assert tuple(sys.monitoring.get_tool(i) for i in range(6)) == before

try:
    collector, observer, clock, thread = fresh()
    with observe(collector, observer):
        value = quality(0)
        reference = weakref.ref(value)
        del value
        assert reference() is None
        published(1)
        copied(2)
    rows = {(row["family"], row["kind"]): row for row in collector.data()["rows"]}
    assert rows[("COPY", "DATA_A")]["calls"] == 1
    assert rows[("COPY", "DATA_B")]["calls"] == 1
    assert rows[("COPY", "OTHER_DIRECT")]["linked_copy_calls"] == 0
    assert rows[("PUBLISH", "DATA_A")]["linked_copy_calls"] == 1
    assert rows[("PUBLISH", "DATA_B")]["linked_copy_calls"] == 1
    assert rows[("QUALITY", "QUALITY")]["linked_copy_calls"] == 1
    assert all(0 <= row["exclusive_of_nested_tracked_cost_total_ns"] <= row["inclusive_total_ns"] for row in rows.values())
    assert all(row["calls"] == row["returned"] and row["unwound"] == 0 for row in rows.values())
    assert collector.data()["grade"] == "BOUNDED_SYNC_WINDOWS" and not collector.stack
    results.append({"case": "NORMAL_NESTED_LINK_RESIDUAL_WEAK_VALUE", "pass": True, "rows": len(rows)})

    collector, observer, clock, thread = fresh()
    with observe(collector, observer):
        try:
            quality("RAISE")
        except RuntimeError as error:
            assert error is sentinel
        else:
            raise AssertionError("original exception missing")
    data = collector.data()
    assert data["grade"] == "UNKNOWN" and not collector.stack and not observer.cost_open
    assert sum(row["unwound"] for row in data["rows"]) == 3
    assert sum(row["returned"] for row in data["rows"]) == 0
    results.append({"case": "TRACKED_UNWIND_SAME_EXCEPTION_BALANCED", "pass": True})

    collector, observer, clock, thread = fresh()
    with observe(collector, observer):
        before = (clock.reads, thread.reads, dict(collector.rows), list(collector.stack), dict(observer.cost_open), observer.cost_overlap)
        try:
            outside()
        except RuntimeError as error:
            assert error is sentinel
        after = (clock.reads, thread.reads, dict(collector.rows), list(collector.stack), dict(observer.cost_open), observer.cost_overlap)
        assert before == after
    results.append({"case": "UNRELATED_GLOBAL_UNWIND_ZERO_CLOCK_THREAD_STATE_WORK", "pass": True})

    collector, observer, clock, thread = fresh()
    with observe(collector, observer):
        clone_code = copied.__code__.replace()
        assert clone_code is not copied.__code__ and clone_code == copied.__code__
        clone = types.FunctionType(clone_code, globals())
        before = (clock.reads, thread.reads, dict(collector.rows), dict(observer.cost_open))
        try:
            clone("RAISE")
        except RuntimeError as error:
            assert error is sentinel
        assert before == (clock.reads, thread.reads, dict(collector.rows), dict(observer.cost_open))
    results.append({"case": "EQUAL_BUT_FOREIGN_CODE_IDENTITY_REFUSED", "pass": True})

    collector, observer, clock, thread = fresh()
    errors = []
    def foreign():
        try:
            quality(0)
        except BaseException as error:
            errors.append(error)
    with observe(collector, observer):
        worker = threading.Thread(target=foreign)
        worker.start()
        worker.join(timeout=30)
        assert not worker.is_alive() and not errors
    assert collector.thread_mismatch and collector.data()["grade"] == "UNKNOWN"
    assert not collector.stack and not collector.rows
    results.append({"case": "ACTUAL_FOREIGN_THREAD_UNKNOWN_NO_DONATION", "pass": True})

    collector, observer, clock, thread = fresh()
    with observe(collector, observer):
        copied(20)
    assert collector.overflow and collector.data()["grade"] == "UNKNOWN"
    assert not collector.stack and collector.skipped_depth == 0 and len(collector.rows) <= 40
    results.append({"case": "ACTUAL_RECURSION_DEPTH8_OVERFLOW_UNKNOWN", "pass": True})

    collector, observer, clock, thread = fresh()
    collector.rows.update({("COPY", f"HOST_DATA_PAD_{i:02}"): (0, 0, 0, 0, 0, 0, 0, 0) for i in range(40)})
    with observe(collector, observer):
        copied(0)
    assert len(collector.rows) == 40 and collector.overflow and collector.data()["grade"] == "UNKNOWN"
    results.append({"case": "ROW40_LIMIT_DATA_INJECTION_UNKNOWN", "pass": True, "rows": len(collector.rows)})

    collector, observer, clock, thread = fresh()
    maximum = (1 << 63) - 1
    collector.rows[("COPY", "DATA_A")] = (maximum, maximum, 0, 0, 0, 0, 0, 0)
    with observe(collector, observer):
        copied(0)
    assert collector.overflow and collector.data()["grade"] == "UNKNOWN"
    assert collector.rows[("COPY", "DATA_A")][0] == maximum
    results.append({"case": "COUNTER63BIT_DATA_INJECTION_UNKNOWN", "pass": True})

    collector, observer, clock, thread = fresh()
    active_context = observe(collector, observer)
    active_context.__enter__()
    try:
        copied("PARTIAL")
    finally:
        if not collector.retired:
            active_context.__exit__(None, None, None)
        active_context = None
    assert collector.retired and collector.incomplete and not collector.stack
    assert collector.data()["grade"] == "UNKNOWN"
    results.append({"case": "SCOPE_EXIT_IN_ACTUAL_TRACKED_CODE_RIGHT_CENSORED_UNKNOWN", "pass": True})

    assert source.read_bytes() == raw
    print(json.dumps({"grade": "HOST_STDLIB_MECHANISM_ONLY_NO_PRODUCT_OR_NATIVE_ACCEPTANCE", "python": sys.version.split()[0], "source_sha256": expected, "extracted_classes": names, "cases": results, "case_count": len(results), "actual_sys_monitoring": True, "project_imports": 0, "network_or_native": 0, "source_unchanged": True, "all_tools_restored_each_case": True}, sort_keys=True))
finally:
    assert sys.modules[module_name] is module
    del sys.modules[module_name]
