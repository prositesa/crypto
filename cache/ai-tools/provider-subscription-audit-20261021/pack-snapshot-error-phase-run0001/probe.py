"""Separate serialization vs exception-rendering phases; synthetic models only."""
import contextlib
import io
import json
import os
import platform
import sys
import warnings
from pydantic import BaseModel, ConfigDict

assert platform.python_version() == "3.14.8" and platform.machine() == "x86_64"
assert os.getuid() == os.getgid() == 1000 and os.path.expanduser("~") == "/home/tester"
CANARY = "PUBLIC_SYNTHETIC_SNAPSHOT_CANARY_01a16039"
events = []
class Foreign:
    def __repr__(self):
        events.append("foreign-repr")
        return CANARY
class Child(BaseModel):
    model_config = ConfigDict(frozen=True, strict=True, extra="forbid")
    score: int
class Parent(BaseModel):
    model_config = ConfigDict(frozen=True, strict=True, extra="forbid")
    child: Child

offered = Parent(child=Child(score=1))
object.__setattr__(offered.child, "score", Foreign())
output, stderr = io.StringIO(), io.StringIO()
held = None
with contextlib.redirect_stdout(output), contextlib.redirect_stderr(stderr), warnings.catch_warnings(record=True) as caught:
    try:
        offered.model_dump(mode="python", warnings="error")
    except Exception as error:
        held = error
    before_render = list(events)
    assert held is not None
    rendered_has_canary = CANARY in str(held)
    after_render = list(events)
assert not caught and output.getvalue() == stderr.getvalue() == ""
assert before_render == after_render == ["foreign-repr"]
assert rendered_has_canary
assert not any(n == "trader" or n.startswith(("trader.", "trader_")) for n in sys.modules)
print("PACK_SNAPSHOT_PHASE_PROOF " + json.dumps({
    "scope": "INSTALLED_PYDANTIC_SYNTHETIC_MODELS_ONLY_NO_PRODUCT_IMPORT",
    "events_before_error_render": before_render, "events_after_error_render": after_render,
    "serialization_error_contains_canary": rendered_has_canary,
    "emitted_stdout_chars": len(output.getvalue()), "emitted_stderr_chars": len(stderr.getvalue()),
    "emitted_or_recorded_warnings": len(caught), "error_type": type(held).__name__,
    "python": sys.version, "uid": os.getuid(), "home": os.path.expanduser("~"),
    "conclusion": "foreign repr occurred during model_dump itself; fixed error handling avoids echo but is not a callback-free native graph proof"}, sort_keys=True))
