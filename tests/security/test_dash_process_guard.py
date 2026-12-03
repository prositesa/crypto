"""Dashboard process flags in owned Linux children, never the pytest process.

The exec wrapper actually sets dumpable0 before exec; the target measures the
reset state and then its own guard. This proves the leaf's post-exec behavior,
not native UID1002 startup, installed IMAGE, key custody or listener readiness.
"""

import json
import sys

import pytest

from tests.conftest import PROJECT_ROOT
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.scaffold.test_hypothesis import run_bounded
from trader_dash import __main__ as entry
from trader_dash import server
from trader_dash.process_guard import ProcessGuardError

_WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
_SRC = str(PROJECT_ROOT / "src")

_EXEC_PARENT = r"""
import ctypes, os, sys
call = ctypes.CDLL(None, use_errno=True).prctl
call.argtypes = [ctypes.c_int, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong]
call.restype = ctypes.c_int
if call(4, 0, 0, 0, 0) != 0 or call(3, 0, 0, 0, 0) != 0:
    raise SystemExit("PARENT_DUMPABLE_REFUSED")
os.execv(sys.executable, [sys.executable, "-I", "-B", "-c", sys.argv[1], *sys.argv[2:]])
"""

_TARGET = r"""
import ctypes, json, os, resource, sys
sys.path.insert(0, sys.argv[1])
from trader_dash import process_guard as owner

native = ctypes.CDLL(None, use_errno=True).prctl
native.argtypes = [ctypes.c_int, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong]
native.restype = ctypes.c_int
before_dumpable = native(3, 0, 0, 0, 0)
identity = os.getresuid(), os.getresgid(), os.getgroups()
reader, writer = os.pipe()
before_fd = os.fstat(reader), os.fstat(writer)
mode = sys.argv[2]
canary = "synthetic-foreign-guard-failure"

def fail(*args, **kwargs):
    raise RuntimeError(canary)

if mode == "umask-error":
    owner.os.umask = fail
elif mode == "umask-no-effect":
    owner.os.umask = lambda value: 0
elif mode == "limit-error":
    owner.resource.setrlimit = fail
elif mode == "limit-no-effect":
    owner.resource.getrlimit = lambda target: (1, 1)
elif mode == "library-error":
    ctypes.CDLL = fail
elif mode.startswith("prctl-"):
    fault = {
        "prctl-nnp-set-error": (38, "error"),
        "prctl-nnp-set-refused": (38, -1),
        "prctl-nnp-get-error": (39, "error"),
        "prctl-nnp-not-set": (39, 0),
        "prctl-dump-set-error": (4, "error"),
        "prctl-dump-set-refused": (4, -1),
        "prctl-dump-get-error": (3, "error"),
        "prctl-still-dumpable": (3, 1),
    }[mode]
    class NativeCall:
        def __call__(self, option, *args):
            if option == fault[0]:
                if fault[1] == "error":
                    raise RuntimeError(canary)
                return fault[1]
            return 1 if option == 39 else 0
    class NativeLibrary:
        prctl = NativeCall()
    ctypes.CDLL = lambda *args, **kwargs: NativeLibrary()

try:
    try:
        if mode != "omitted":
            owner.guard_process()
        if mode == "native-twice":
            owner.guard_process()
    except owner.ProcessGuardError as error:
        result = {
            "protected": False,
            "error_type": type(error).__name__,
            "message": str(error),
            "cause_none": error.__cause__ is None,
            "context_none": error.__context__ is None,
        }
    else:
        result = {
            "protected": True,
            "before_dumpable": before_dumpable,
            "dumpable": native(3, 0, 0, 0, 0),
            "core": list(resource.getrlimit(resource.RLIMIT_CORE)),
            "umask": os.umask(0o077),
            "nnp": native(39, 0, 0, 0, 0),
            "identity_unchanged": identity == (os.getresuid(), os.getresgid(), os.getgroups()),
            "fds_unchanged": before_fd == (os.fstat(reader), os.fstat(writer)),
        }
    print(json.dumps(result))
finally:
    os.close(reader)
    os.close(writer)
"""


def observe(mode: str) -> dict[str, object]:
    compile(_EXEC_PARENT, "<dash-post-exec-parent>", "exec")
    compile(_TARGET, "<dash-post-exec-target>", "exec")
    result = run_bounded(
        [sys.executable, "-I", "-B", "-c", _EXEC_PARENT, _TARGET, _SRC, mode],
        cwd=PROJECT_ROOT,
        env=None,
        timeout_s=_WAIT_S,
    )
    assert result.returncode == 0, result.stderr
    assert result.stderr == ""
    value = json.loads(result.stdout)
    assert type(value) is dict
    return value


def assert_protected(value: dict[str, object]) -> None:
    assert value["protected"] is True
    assert value["before_dumpable"] == 1
    assert value["dumpable"] == 0
    assert value["core"] == [0, 0]
    assert value["umask"] == 0o077
    assert value["nnp"] == 1
    assert value["identity_unchanged"] is True
    assert value["fds_unchanged"] is True


@pytest.mark.parametrize("mode", ["native", "native-twice"])
def test_actual_exec_target_sets_its_own_protections_without_changing_identity_or_fds(
    mode: str,
) -> None:
    assert_protected(observe(mode))


def test_a_protected_parent_does_not_substitute_for_the_targets_post_exec_guard() -> None:
    value = observe("omitted")
    assert value["before_dumpable"] == value["dumpable"] == 1
    with pytest.raises(AssertionError):
        assert_protected(value)


@pytest.mark.parametrize(
    "mode",
    [
        "umask-error",
        "umask-no-effect",
        "limit-error",
        "limit-no-effect",
        "library-error",
        "prctl-nnp-set-error",
        "prctl-nnp-set-refused",
        "prctl-nnp-get-error",
        "prctl-nnp-not-set",
        "prctl-dump-set-error",
        "prctl-dump-set-refused",
        "prctl-dump-get-error",
        "prctl-still-dumpable",
    ],
)
def test_every_refused_native_protection_remains_a_fixed_failure(mode: str) -> None:
    assert observe(mode) == {
        "protected": False,
        "error_type": "ProcessGuardError",
        "message": "DASH_PROCESS_GUARD_REFUSED",
        "cause_none": True,
        "context_none": True,
    }


def test_entry_refusal_never_calls_the_private_server(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def refused() -> None:
        raise ProcessGuardError("DASH_PROCESS_GUARD_REFUSED")

    def never_server(arguments: object) -> int:
        del arguments
        raise AssertionError("refused guard reached private server")

    monkeypatch.setattr(entry, "guard_process", refused)
    monkeypatch.setattr(server, "main", never_server)
    assert entry.main([]) == 78
