"""Fixed stdlib local-event frame correlation, not product/native execution."""
import hashlib
import json
import sys
import threading
from pathlib import Path


def original():
    original_bool = True
    if (
        False
        or original_bool
    ):
        raise ValueError("same original")


rows = {}
monitor = sys.monitoring
before = tuple(monitor.get_tool(i) for i in range(6))
tool = next(i for i in range(6) if before[i] is None)
monitor.use_tool_id(tool, "s9-local-frame-metadata")


def entered(code, offset):
    frame = sys._getframe(1)
    assert frame.f_code is code is original.__code__
    rows[id(frame)] = {"thread": threading.get_ident(), "lines": [], "returned": False}


def line_seen(code, line):
    frame = sys._getframe(1)
    assert frame.f_code is code is original.__code__
    rows[id(frame)]["lines"].append(line)


def returned(code, offset, value):
    frame = sys._getframe(1)
    assert frame.f_code is code is original.__code__
    rows[id(frame)]["returned"] = True


result = {"grade": "UNKNOWN"}
try:
    for event, callback in ((monitor.events.PY_START, entered), (monitor.events.LINE, line_seen), (monitor.events.PY_RETURN, returned)):
        monitor.register_callback(tool, event, callback)
    monitor.set_local_events(tool, original.__code__, monitor.events.PY_START | monitor.events.LINE | monitor.events.PY_RETURN)
    try:
        original()
    except ValueError as error:
        tb = error.__traceback__
        while tb is not None:
            frame = tb.tb_frame
            if frame.f_code is original.__code__:
                row = rows[id(frame)]
                result = {"grade": "HOST_STDLIB_METADATA_ONLY", "exact_same_frame": True, "exact_same_thread": row["thread"] == threading.get_ident(), "line_events": row["lines"], "returned": row["returned"], "stored_bool": frame.f_locals["original_bool"] is True, "same_error": error.args == ("same original",)}
            tb = tb.tb_next
finally:
    monitor.set_local_events(tool, original.__code__, 0)
    for event in (monitor.events.PY_START, monitor.events.LINE, monitor.events.PY_RETURN):
        monitor.register_callback(tool, event, None)
    monitor.free_tool_id(tool)
    assert tuple(monitor.get_tool(i) for i in range(6)) == before

result["python"] = sys.version
result["native_product_proof"] = False
result["limits"] = "native3.14.8 events still required; missing/ambiguous/overflow UNKNOWN"
p = Path(__file__).with_name("STDLIB_LOCAL_FRAME_CORRELATION.json")
p.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"sha256": hashlib.sha256(p.read_bytes()).hexdigest(), **result}))
