from __future__ import annotations
import json,sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import get_ident
assert sys.version_info[:2] == (3,14)
expected = RuntimeError("original standalone API control")
def full(fail: bool) -> int:
    if fail:
        raise expected
    return 7
def scoped(fail: bool) -> int:
    return full(fail)
def prepare(fail: bool) -> int:
    return scoped(fail)
def unrelated() -> None:
    try:
        raise LookupError("unrelated global unwind")
    except LookupError:
        pass
codes = (scoped.__code__, full.__code__, prepare.__code__)
available = [i for i in range(6) if sys.monitoring.get_tool(i) is None]
assert available
tool = available[0]
counts = {"start":0,"return":0,"unwind":0}
threads: set[int] = set()
wrong_local_refused = False
original_error_identity = False
completed = False
sys.monitoring.use_tool_id(tool,"bounded-original-monitoring-api-preflight")
def observed(code: object, event: str) -> None:
    assert code in codes
    threads.add(get_ident())
    counts[event] += 1
def start(code: object, offset: int) -> None:
    observed(code,"start")
def returned(code: object, offset: int, value: object) -> None:
    observed(code,"return")
def unwound(code: object, offset: int, error: BaseException) -> None:
    # Same required source fence: GLOBAL unwind ignores ALL other Code first.
    if code is not codes[0] and code is not codes[1] and code is not codes[2]:
        return
    observed(code,"unwind")
try:
    try:
        sys.monitoring.set_local_events(tool, scoped.__code__, sys.monitoring.events.PY_UNWIND)
    except ValueError:
        wrong_local_refused = True
    assert wrong_local_refused
    sys.monitoring.register_callback(tool,sys.monitoring.events.PY_START,start)
    sys.monitoring.register_callback(tool,sys.monitoring.events.PY_RETURN,returned)
    sys.monitoring.register_callback(tool,sys.monitoring.events.PY_UNWIND,unwound)
    sys.monitoring.set_events(tool,sys.monitoring.events.PY_UNWIND)
    for code in codes:
        sys.monitoring.set_local_events(tool,code,sys.monitoring.events.PY_START | sys.monitoring.events.PY_RETURN)
    assert prepare(False) == 7
    caller_counts = dict(counts)
    with ThreadPoolExecutor(max_workers=1) as pool:
        assert pool.submit(prepare,False).result(timeout=5) == 7
        failure = pool.submit(prepare,True)
        try:
            failure.result(timeout=5)
        except RuntimeError as caught:
            original_error_identity = caught is expected
        else:
            raise AssertionError("original error did not propagate")
        before = dict(counts)
        pool.submit(unrelated).result(timeout=5)
        assert counts == before
    assert original_error_identity
    assert caller_counts == {"start":3,"return":3,"unwind":0}
    assert counts == {"start":9,"return":6,"unwind":3}
    assert len(threads) == 2
    completed = True
finally:
    sys.monitoring.set_events(tool,0)
    for code in codes:
        sys.monitoring.set_local_events(tool,code,0)
        assert sys.monitoring.get_local_events(tool,code) == 0
    assert sys.monitoring.get_events(tool) == 0
    sys.monitoring.register_callback(tool,sys.monitoring.events.PY_START,None)
    sys.monitoring.register_callback(tool,sys.monitoring.events.PY_RETURN,None)
    sys.monitoring.register_callback(tool,sys.monitoring.events.PY_UNWIND,None)
    sys.monitoring.free_tool_id(tool)
assert sys.monitoring.get_tool(tool) is None
result = {"grade":"HOST_STDLIB_API_ONLY_NO_PRODUCT_OR_OWNER_AUTHORITY","python":sys.version,"original_local_unwind_refused":wrong_local_refused,"global_unwind_and_local_start_return_smoke_passed":completed,"real_worker_and_caller_threads":len(threads),"original_error_identity_preserved":original_error_identity,"unrelated_global_unwinds_ignored_before_state":True,"counts":counts,"global_local_callbacks_tool_restored":True,"no_project_or_test_imports":True}
Path(__file__).with_suffix(".json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")
print(json.dumps(result))
