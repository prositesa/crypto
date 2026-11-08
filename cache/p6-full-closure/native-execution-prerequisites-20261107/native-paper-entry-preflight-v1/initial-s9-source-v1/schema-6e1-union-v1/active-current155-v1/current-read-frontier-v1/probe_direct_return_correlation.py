"""Pure stdlib metadata probe; no product or test imports/execution."""
import json
import hashlib
import sys
from pathlib import Path


class Owner:
    def __init__(self, root):
        self.root = root

    def capture(self):
        return self.root


class Work:
    def __init__(self, owner, expected):
        self.owner, self.expected = owner, expected

    def check(self):
        if self.owner.capture() is not self.expected:
            raise ValueError("original")


before = tuple(sys.monitoring.get_tool(i) for i in range(6))
tool = next(i for i in range(6) if before[i] is None)
sys.monitoring.use_tool_id(tool, "direct-root-return-metadata")
seen = []


def returned(code, offset, value):
    frame = sys._getframe(1)
    assert frame.f_code is code is Owner.capture.__code__
    caller = frame.f_back
    assert caller.f_code is Work.check.__code__
    work = caller.f_locals["self"]
    seen.append({"same_original_return": value is work.expected, "same_direct_caller": True})


try:
    sys.monitoring.register_callback(tool, sys.monitoring.events.PY_RETURN, returned)
    sys.monitoring.set_local_events(tool, Owner.capture.__code__, sys.monitoring.events.PY_RETURN)
    first, second = object(), object()
    owner = Owner(first)
    work = Work(owner, first)
    work.check()
    owner.root = second
    try:
        work.check()
    except ValueError as error:
        assert error.args == ("original",)
    else:
        raise AssertionError("original guard must refuse")
finally:
    sys.monitoring.set_local_events(tool, Owner.capture.__code__, 0)
    sys.monitoring.register_callback(tool, sys.monitoring.events.PY_RETURN, None)
    sys.monitoring.free_tool_id(tool)
    assert tuple(sys.monitoring.get_tool(i) for i in range(6)) == before
assert seen == [{"same_original_return": True, "same_direct_caller": True}, {"same_original_return": False, "same_direct_caller": True}]
result={"grade":"HOST_STDLIB_METADATA_ONLY","python":sys.version,"original_return_direct_caller_and_expected_identity":seen,"no_source_or_frame_retention":"result bools only; callbacks transient frames not stored/printed","limits":"Not native3.14.8/productguard proof; actualevents/exactexception stillrequired; missing/overflow UNKNOWN"}
p=Path(__file__).with_name('STDLIB_DIRECT_RETURN_CORRELATION.json')
p.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps({"sha256":hashlib.sha256(p.read_bytes()).hexdigest(),**result}))
