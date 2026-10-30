"""Real child kernel protections; synthetic startup metadata never proves production readiness."""

import json
import os
import re
import subprocess
import sys

import pytest

from tests.conftest import PROJECT_ROOT
from trader_domain.brain_catalog import UID_OF, ProviderId
from trader_harness.supervisor.startup import (
    StartupCode,
    StartupHeldError,
    require_runner_uid,
    start_nonce,
)

_CHILD = r"""
import ctypes
import json
import os
import resource
import sys

sys.path.insert(0, sys.argv[1])
from trader_harness.supervisor.startup import guard_process, StartupHeldError

mode = sys.argv[2]
canary = "foreign-startup-error-canary"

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
except StartupHeldError as error:
    print(json.dumps({"held": error.code.value, "message": str(error),
                      "cause_none": error.__cause__ is None,
                      "context_none": error.__context__ is None}))
else:
    native = ctypes.CDLL(None, use_errno=True).prctl
    native.argtypes = [ctypes.c_int, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong]
    native.restype = ctypes.c_int
    print(json.dumps({"dumpable": native(3, 0, 0, 0, 0),
                      "core": list(resource.getrlimit(resource.RLIMIT_CORE)),
                      "umask": os.umask(0o077)}))
"""


def observe_guard(mode: str) -> dict[str, object]:
    result = subprocess.run(
        [sys.executable, "-I", "-B", "-c", _CHILD, str(PROJECT_ROOT / "src"), mode],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert result.stderr == ""
    data = json.loads(result.stdout)
    assert type(data) is dict
    return data


@pytest.mark.parametrize("mode", ["native", "native-twice"])
def test_process_guard_observes_actual_child_kernel_and_resource_state(mode: str) -> None:
    assert observe_guard(mode) == {"dumpable": 0, "core": [0, 0], "umask": 0o077}


@pytest.mark.parametrize(
    "mode",
    [
        "umask-error", "umask-no-effect", "limit-error", "limit-no-effect", "library-error",
        "prctl-set-error", "prctl-get-error", "prctl-set-refused", "prctl-still-dumpable",
    ],
)
def test_failed_kernel_protection_is_held_with_no_foreign_detail(mode: str) -> None:
    assert observe_guard(mode) == {
        "held": "PROCESS_GUARD_REFUSED",
        "message": "PROCESS_GUARD_REFUSED",
        "cause_none": True,
        "context_none": True,
    }


def test_provider_flag_cannot_replace_the_actual_kernel_runner_uid() -> None:
    provider = ProviderId.CLAUDE_CLI
    assert os.geteuid() != UID_OF[provider] + 30
    with pytest.raises(StartupHeldError) as error:
        require_runner_uid(provider)
    assert error.value.code is StartupCode.RUNNER_UID_REFUSED


def test_hello_nonce_has_128_native_random_bits_and_no_caller_seed_parameter() -> None:
    first, second = start_nonce(), start_nonce()
    assert re.fullmatch(r"[0-9a-f]{32}", first)
    assert re.fullmatch(r"[0-9a-f]{32}", second)
    assert first != second
