"""Native process protections are observed in children, never in the pytest host."""

import json
import subprocess
import sys

import pytest

from tests.conftest import PROJECT_ROOT

_CHILD = r"""
import ctypes
import json
import os
import resource
import sys

sys.path.insert(0, sys.argv[1])
from trader.admin.vault.process_guard import ProcessGuardError, guard_process

mode = sys.argv[2]
canary = "guard-foreign-error-canary"

def fail(*args, **kwargs):
    raise RuntimeError(canary)

if mode == "umask-error":
    os.umask = fail
elif mode == "umask-no-effect":
    os.umask = lambda value: 0
elif mode == "limit-error":
    resource.setrlimit = fail
elif mode == "limit-no-effect":
    resource.getrlimit = lambda target: (1, 1)
elif mode == "library-error":
    ctypes.CDLL = fail
elif mode.startswith("prctl-"):
    class NativeCall:
        def __call__(self, option, *args):
            if mode == "prctl-set-error" and option == 4:
                raise RuntimeError(canary)
            if mode == "prctl-get-error" and option == 3:
                raise RuntimeError(canary)
            if mode == "prctl-set-refused" and option == 4:
                return -1
            if mode == "prctl-still-dumpable" and option == 3:
                return 1
            return 0
    class NativeLibrary:
        prctl = NativeCall()
    ctypes.CDLL = lambda *args, **kwargs: NativeLibrary()

try:
    guard_process()
    if mode == "native-twice":
        guard_process()
except ProcessGuardError as error:
    own_frames = []
    frame = error.__traceback__
    while frame is not None:
        if frame.tb_frame.f_globals.get("__name__") == guard_process.__module__:
            own_frames.append(repr(frame.tb_frame.f_locals))
        frame = frame.tb_next
    print(json.dumps({
        "protected": False,
        "error_type": type(error).__name__,
        "message": str(error),
        "cause_none": error.__cause__ is None,
        "context_none": error.__context__ is None,
        "owned_frames_seen": bool(own_frames),
        "owned_canary_absent": all(canary not in value for value in own_frames),
    }))
else:
    native = ctypes.CDLL(None, use_errno=True).prctl
    native.argtypes = [ctypes.c_int, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong]
    native.restype = ctypes.c_int
    print(json.dumps({
        "protected": True,
        "dumpable": native(3, 0, 0, 0, 0),
        "core": list(resource.getrlimit(resource.RLIMIT_CORE)),
        "umask": os.umask(0o077),
    }))
"""


def _observe(mode: str) -> dict[str, object]:
    result = subprocess.run(
        [sys.executable, "-I", "-B", "-c", _CHILD, str(PROJECT_ROOT / "src"), mode],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
        stdin=subprocess.DEVNULL,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert result.stderr == ""
    data = json.loads(result.stdout)
    assert type(data) is dict
    return data


@pytest.mark.parametrize("mode", ["native", "native-twice"])
def test_native_kernel_state_is_protected_and_repeated_setup_is_safe(mode: str) -> None:
    assert _observe(mode) == {
        "protected": True,
        "dumpable": 0,
        "core": [0, 0],
        "umask": 0o077,
    }


@pytest.mark.parametrize(
    "mode",
    [
        "umask-error",
        "umask-no-effect",
        "limit-error",
        "limit-no-effect",
        "library-error",
        "prctl-set-error",
        "prctl-get-error",
        "prctl-set-refused",
        "prctl-still-dumpable",
    ],
)
def test_each_native_failure_refuses_without_foreign_error_or_retained_detail(mode: str) -> None:
    assert _observe(mode) == {
        "protected": False,
        "error_type": "ProcessGuardError",
        "message": "Linux process secret protections could not be established",
        "cause_none": True,
        "context_none": True,
        "owned_frames_seen": True,
        "owned_canary_absent": True,
    }
