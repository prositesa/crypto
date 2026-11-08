from __future__ import annotations
import hashlib, json, sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from threading import Event, Lock, get_ident
from time import perf_counter_ns
from types import CodeType

def factory(root_code, leaf_aliases, library_aliases):
    states = {}
    aggregates = {}
    leaf_overflow = False
    trace_lock = Lock()
    loop_thread, writer_thread = get_ident(), None
    @dataclass(slots=True)
    class LeafState:
        stack: list[tuple[CodeType, int]]
        root_depth: int
        invalid: bool

    def leaf_start(code: CodeType) -> None:
        nonlocal leaf_overflow
        if code not in leaf_aliases and code not in library_aliases:
            return
        identity = get_ident()
        with trace_lock:
            state = states.get(identity)
            if code in library_aliases and (state is None or state.root_depth == 0):
                return
            if state is None:
                if len(states) >= 8:
                    leaf_overflow = True
                    return
                state = LeafState([], 0, invalid=False)
                states[identity] = state
            if state.invalid:
                return
            if len(state.stack) >= 128:
                state.invalid = leaf_overflow = True
                return
            state.stack.append((code, perf_counter_ns()))
            if code is root_code:
                state.root_depth += 1

    def leaf_finish(code: CodeType, failure: BaseException | None=None) -> None:
        nonlocal leaf_overflow
        if code not in leaf_aliases and code not in library_aliases:
            return
        identity = get_ident()
        with trace_lock:
            state = states.get(identity)
            if code in library_aliases and (state is None or state.root_depth == 0):
                return
            if state is None or state.invalid:
                return
            if not state.stack or state.stack[-1][0] is not code:
                state.invalid = leaf_overflow = True
                return
            _original, begin = state.stack.pop()
            elapsed = perf_counter_ns() - begin
            error_type = None if failure is None else type(failure).__name__
            if code is root_code:
                state.root_depth -= 1
            key = (leaf_aliases.get(code, library_aliases.get(code, '')), identity)
            if key not in aggregates and len(aggregates) >= 30:
                state.invalid = leaf_overflow = True
                return
            calls, total, maximum, unwinds, last_error = aggregates.get(key, (0, 0, 0, 0, None))
            aggregates[key] = (calls + 1, total + elapsed, max(maximum, elapsed), unwinds + int(error_type is not None), error_type if error_type is not None else last_error)
    def status():
        return leaf_overflow, any(s.invalid or s.stack or s.root_depth for s in states.values())
    return leaf_start, leaf_finish, states, aggregates, status

entered, other_done = Event(), Event()
def library(fail=False):
    if fail:
        raise ValueError("declared stdlib exception")
    return 1
def root():
    entered.set()
    assert other_done.wait(2)
    assert library() == 1
    try:
        library(True)
    except ValueError:
        pass
    return library()
def other():
    assert entered.wait(2)
    assert library() == 1
    other_done.set()

root_code = root.__code__
start, finish, states, metrics, status = factory(root_code, {root_code: "ROOT"}, {library.__code__: "LIB"})
def on_start(code, offset):
    start(code)
def on_return(code, offset, value):
    finish(code)
def on_unwind(code, offset, failure):
    finish(code, failure)
tool = next(i for i in range(6) if sys.monitoring.get_tool(i) is None)
sys.monitoring.use_tool_id(tool, "stdlib-aggregate-scope-proof")
try:
    sys.monitoring.register_callback(tool, sys.monitoring.events.PY_START, on_start)
    sys.monitoring.register_callback(tool, sys.monitoring.events.PY_RETURN, on_return)
    sys.monitoring.register_callback(tool, sys.monitoring.events.PY_UNWIND, on_unwind)
    for code in (root_code, library.__code__):
        sys.monitoring.set_local_events(tool, code, sys.monitoring.events.PY_START | sys.monitoring.events.PY_RETURN)
    sys.monitoring.set_events(tool, sys.monitoring.events.PY_UNWIND)
    with ThreadPoolExecutor(max_workers=1) as pool:
        worker = pool.submit(other)
        assert root() == 1
        worker.result(timeout=2)
finally:
    sys.monitoring.set_events(tool, 0)
    for code in (root_code, library.__code__):
        sys.monitoring.set_local_events(tool, code, 0)
    for event in (sys.monitoring.events.PY_START, sys.monitoring.events.PY_RETURN, sys.monitoring.events.PY_UNWIND):
        sys.monitoring.register_callback(tool, event, None)
    sys.monitoring.free_tool_id(tool)
assert status() == (False, False), status()
assert len(states) == 1, len(states)
assert set(metrics) == {("ROOT", get_ident()), ("LIB", get_ident())}
assert metrics["ROOT", get_ident()][0] == 1
assert metrics["LIB", get_ident()][0] == 3
assert metrics["LIB", get_ident()][3] == 1
assert metrics["LIB", get_ident()][4] == "ValueError"
assert all(value[1] >= value[2] > 0 for value in metrics.values())
# Bound and incomplete-orphan controls use only this stdlib diagnostic state.
begin, end, bounded, totals, bound_status = factory(root_code, {root_code: "ROOT"}, {})
begin(root_code)
state = next(iter(bounded.values()))
state.stack *= 128
begin(root_code)
assert bound_status() == (True, True)
begin, end, bounded, totals, bound_status = factory(root_code, {root_code: "ROOT"}, {})
begin(root_code)
assert bound_status() == (False, True)
result = {
    "grade": "HOST_STDLIB_EXACT_CALLBACK_AST_SCOPE_ONLY_NOT_NATIVE_PRODUCT",
    "python": sys.version,
    "source_callback_AST": ["LeafState", "leaf_start", "leaf_finish"],
    "actual_other_thread_library_call_while_root_active": "IGNORED/no state/no metric",
    "same_thread_root_scoped_library": "3 completions, 1 unwind, callback stays alive",
    "metadata": [{"label": k[0], "role": "LOOP" if k[1] == get_ident() else "OTHER", "calls": v[0], "inclusive_ns": v[1], "max_ns": v[2], "unwinds": v[3]} for k, v in metrics.items()],
    "bounded_depth128_overflow_and_incomplete": "UNKNOWN correctly detected",
    "tool_retired": sys.monitoring.get_tool(tool) is None,
    "limits": "Only extracted diagnostic callback AST and stdlib operations executed; no product imports, owners, annotation or payload values. Inclusive nested timings NOT additive."
}
q = Path(__file__).parent
(q / "API.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
print("API_PASS", hashlib.sha256((q / "API.json").read_bytes()).hexdigest())
