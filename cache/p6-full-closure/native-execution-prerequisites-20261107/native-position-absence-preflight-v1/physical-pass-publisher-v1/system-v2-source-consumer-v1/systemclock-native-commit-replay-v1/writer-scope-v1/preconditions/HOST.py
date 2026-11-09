from __future__ import annotations
import cProfile,json,sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import get_ident
from types import CodeType
assert sys.version_info[:2] == (3,14)
sentinel = RuntimeError("original fixed-code API smoke")
def leaf() -> int:
    total = 0
    for i in range(3000):
        total += i*i
    return total
def target(fail: bool) -> int:
    value = leaf()
    if fail:
        raise sentinel
    return value
def irrelevant() -> None:
    try:
        raise LookupError("unrelated global unwind")
    except LookupError:
        pass
code = target.__code__
results = []
for fail in (False,True):
    profile = cProfile.Profile(subcalls=False,builtins=False)
    own_thread = get_ident()
    started_count = ended_count = 0
    active = False
    def started(actual: CodeType, offset: int) -> None:
        global started_count,active
        if actual is not code or get_ident() != own_thread:
            return
        assert not active
        started_count += 1
        active = True
        profile.enable(subcalls=False,builtins=False)
    def stop(actual: CodeType) -> None:
        global ended_count,active
        if actual is not code or get_ident() != own_thread:
            return
        assert active
        profile.disable()
        active = False
        ended_count += 1
    def returned(actual: CodeType,offset: int,value: object) -> None:
        stop(actual)
    def unwound(actual: CodeType,offset: int,error: BaseException) -> None:
        # GLOBAL event fence happens before ANY state or thread lookup.
        if actual is not code:
            return
        stop(actual)
    available = [i for i in range(6) if sys.monitoring.get_tool(i) is None]
    assert available
    tool = available[0]
    sys.monitoring.use_tool_id(tool,"fixed-sync-code-profile-api-smoke")
    original_error = False
    try:
        sys.monitoring.register_callback(tool,sys.monitoring.events.PY_START,started)
        sys.monitoring.register_callback(tool,sys.monitoring.events.PY_RETURN,returned)
        sys.monitoring.register_callback(tool,sys.monitoring.events.PY_UNWIND,unwound)
        sys.monitoring.set_events(tool,sys.monitoring.events.PY_UNWIND)
        sys.monitoring.set_local_events(tool,code,sys.monitoring.events.PY_START|sys.monitoring.events.PY_RETURN)
        with ThreadPoolExecutor(max_workers=1) as pool:
            assert pool.submit(target,False).result(timeout=5) > 0
            assert started_count == ended_count == 0
            pool.submit(irrelevant).result(timeout=5)
            assert started_count == ended_count == 0
        try:
            assert target(fail) > 0
        except RuntimeError as caught:
            assert fail
            original_error = caught is sentinel
        assert started_count == ended_count == 1
        assert not active
        assert sys.getprofile() is None
        rows = [entry for entry in profile.getstats() if isinstance(entry.code,CodeType)]
        assert any(entry.code is leaf.__code__ and entry.callcount == 1 for entry in rows)
        assert all(not entry.calls for entry in rows)
        assert fail == original_error
    finally:
        profile.disable()
        sys.monitoring.set_events(tool,0)
        sys.monitoring.set_local_events(tool,code,0)
        sys.monitoring.register_callback(tool,sys.monitoring.events.PY_START,None)
        sys.monitoring.register_callback(tool,sys.monitoring.events.PY_RETURN,None)
        sys.monitoring.register_callback(tool,sys.monitoring.events.PY_UNWIND,None)
        assert sys.monitoring.get_events(tool) == 0
        assert sys.monitoring.get_local_events(tool,code) == 0
        sys.monitoring.free_tool_id(tool)
    assert sys.monitoring.get_tool(tool) is None
    assert sys.getprofile() is None
    results.append({"original_error":original_error,"single_target_window":True,"same_code_foreign_worker_ignored":True,"unrelated_global_unwind_ignored":True,"original_child_profiled":True,"subcalls_false_confirmed":True,"tool_and_profiler_retired":True})
output={"grade":"HOST_STDLIB_FIXED_CODE_API_ONLY_NOT_PRODUCT_NATIVE_OR_TIMING_ACCEPTANCE","python":sys.version,"no_project_or_test_imports":True,"controls":results}
Path(__file__).with_suffix(".json").write_text(json.dumps(output,indent=2)+"\n",encoding="utf-8")
print(json.dumps(output))
