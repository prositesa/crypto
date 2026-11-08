"""Pure stdlib fixed-code frame semantics, no target imports."""

import hashlib
import json
import sys
from pathlib import Path


def actual():
    stored_bool = True
    assert stored_bool
    raise ValueError("known")


seen = []
monitor = sys.monitoring
tool = next(i for i in range(6) if monitor.get_tool(i) is None)
monitor.use_tool_id(tool, "s9-unwind-frame-metadata")


def unwind(code, _offset, error):
    frame = sys._getframe(1)
    seen.append(
        {
            "exact_code": frame.f_code is code,
            "line": frame.f_lineno,
            "stored_bool": frame.f_locals["stored_bool"] is True,
            "same_error_type": type(error) is ValueError,
        }
    )


local_unwind_supported = True
try:
    monitor.set_local_events(tool, actual.__code__, monitor.events.PY_UNWIND)
except ValueError:
    local_unwind_supported = False
try:
    actual()
except ValueError as error:
    assert str(error) == "known"
    tb = error.__traceback__
    while tb is not None:
        frame = tb.tb_frame
        if frame.f_code is actual.__code__:
            seen.append({"exact_code": True, "line": tb.tb_lineno, "stored_bool": frame.f_locals["stored_bool"] is True, "same_error_type": type(error) is ValueError})
        tb = tb.tb_next
finally:
    monitor.set_local_events(tool, actual.__code__, 0)
    monitor.free_tool_id(tool)

data = {
    "grade": "HOST_STDLIB_METADATA_ONLY",
    "preparation_failure": "Initial shell-escaped inline script SyntaxError before execution; fixed-file probe then ValueError invalid local event0x2000 before target call; both preparation-only/no product import/run. Currentprobe uses caught exact traceback without global monitor.",
    "local_unwind_supported": local_unwind_supported,
    "python": sys.version,
    "observations": seen,
    "qualified": len(seen) == 1 and all(seen[0][name] for name in ("exact_code", "stored_bool", "same_error_type")),
    "limits": "Not a native target guard observation. Exact native code/frame identity and missing/overflow UNKNOWN still required.",
}
out = Path(__file__).with_name("STDLIB_UNWIND_FRAME_PROBE.json")
out.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"sha256": hashlib.sha256(out.read_bytes()).hexdigest(), **data}))
