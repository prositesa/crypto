# ruff: noqa: INP001 -- Existing deployment test namespace.
"""FN18 native enosys/setpriv component controls; no installed IMAGE/phase witness.

Real kernel enforcement and retained Core/GateWrite useful-work nodes are tested.
The Core node keeps its original unit peer seam; this supplies no native UID,
root/HUMAN authority, provider canary or full Core-under-filter acceptance.
"""

from __future__ import annotations

import errno
import fcntl
import json
import os
import selectors
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any
from unittest.mock import patch

import pytest
from deploy.router import seccomp_profiles as subject
from tests.conftest import PROJECT_ROOT
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.support.owned_subprocess import run_owned

from trader_domain.clock import NS_PER_MS, NS_PER_S, SystemClock

if TYPE_CHECKING:
    from collections.abc import Iterator

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="actual native Linux filters")
_WAIT_NS = FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
_WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
_NODES = (
    (
        "tests/safebox/gate/test_gate_write.py::"
        "test_a_reducing_close_is_journaled_then_signed_with_the_corrected_clock"
    ),
    (
        "tests/unit/service/test_server.py::"
        "test_authorized_unit_seam_reads_only_actual_public_native_values[market.snapshot]"
    ),
)
_CONTROL = """import ctypes,json,sys,threading
from pathlib import Path
result={}
if sys.argv[1]=='mount':
    libc=ctypes.CDLL(None,use_errno=True)
    call=libc.mount
    call.argtypes=(ctypes.c_char_p,ctypes.c_char_p,ctypes.c_char_p,ctypes.c_ulong,ctypes.c_void_p)
    call.restype=ctypes.c_int
    ctypes.set_errno(0)
    result['returncode']=call(None,None,None,0,None)
    result['errno']=ctypes.get_errno()
elif sys.argv[1]=='thread':
    values=[]
    worker=threading.Thread(target=lambda:values.append(sum(range(1000))))
    worker.start()
    worker.join(float(sys.argv[2]))
    assert not worker.is_alive()
    assert values==[499500]
    result['thread_result']=values[0]
else:
    raise AssertionError('unknown component control')
for line in Path('/proc/self/status').read_text(encoding='ascii').splitlines():
    name,separator,value=line.partition(':')
    if separator and name in {'Seccomp','NoNewPrivs'}:
        result[name]=int(value.strip())
assert {'Seccomp','NoNewPrivs'} <= result.keys()
print(json.dumps(result,sort_keys=True))
"""
_PIPE_PRESSURE = """import fcntl,os
remaining=fcntl.fcntl(1,fcntl.F_GETPIPE_SZ)
while remaining:
    count=os.write(1,b'x'*remaining)
    if count <= 0:
        raise RuntimeError('owned pipe write failed')
    remaining-=count
os.write(2,b'full\\n')
os.write(1,b'x')
"""


class _Clock:
    def __init__(self) -> None:
        self.actual = SystemClock()

    def mono_ns(self) -> int:
        return self.actual.monotonic_ns()


class _DataClock(_Clock):
    """A forward deadline offset; native child/terminal state stays actual."""

    def __init__(self) -> None:
        super().__init__()
        self.offset = 0

    def mono_ns(self) -> int:
        return super().mono_ns() + self.offset

    def expire(self, deadline: int) -> None:
        self.offset += max(0, deadline + 1 - self.mono_ns())


def _deadlines(clock: _Clock) -> tuple[int, int]:
    operation = clock.mono_ns() + _WAIT_NS
    return operation, operation + _WAIT_NS


def _tool(name: str) -> Path:
    path = shutil.which(name)
    assert path is not None, f"required native tool unavailable: {name}"
    return Path(path)


@dataclass(frozen=True)
class _Native:
    enosys: Path
    setpriv: Path
    profiles: subject.NativeProfiles
    profile: Path


@pytest.fixture(scope="module")
def native(tmp_path_factory: pytest.TempPathFactory) -> Iterator[_Native]:
    enosys, setpriv = _tool("enosys"), _tool("setpriv")
    clock = _Clock()
    builder = subject.NativeProfileBuilder(enosys, setpriv, clock, lambda: False)
    try:
        operation, retirement = _deadlines(clock)
        profiles = builder.build(operation_deadline_ns=operation, retirement_deadline_ns=retirement)
        assert profiles.architecture in {"aarch64", "x86_64"}
        files = dict(profiles.files)
        svc, ai = (f"{role}-{profiles.architecture}.bpf" for role in ("svc", "ai"))
        assert set(files) == {svc, ai}
        assert files[svc]
        assert files[svc] == files[ai]
        manifest = json.loads(profiles.manifest_bytes())
        assert manifest["architecture"] == profiles.architecture
        assert "clone" not in dict(profiles.syscalls)
        assert "clone3" not in dict(profiles.syscalls)
        profile = tmp_path_factory.mktemp("fn18-native-filter") / svc
        profile.write_bytes(files[svc])
        yield _Native(enosys, setpriv, profiles, profile)
    finally:
        builder.close()


def _control(native: _Native, mode: str, *, filtered: bool) -> dict[str, int]:
    compile(_CONTROL, "<fn18-native-filter-control>", "exec", dont_inherit=True)
    argv = [sys.executable, "-I", "-B", "-c", _CONTROL, mode, str(_WAIT_S)]
    if filtered:
        argv = [str(native.setpriv), "--no-new-privs", f"--seccomp-filter={native.profile}", *argv]
    result = run_owned(argv, timeout_s=_WAIT_S)
    assert result.returncode == 0
    value = json.loads(result.stdout)
    assert isinstance(value, dict)
    assert all(type(key) is str and type(item) is int for key, item in value.items())
    return value


def test_filter_causes_safe_mount_enosys_and_keeps_ordinary_threads(native: _Native) -> None:
    baseline = _control(native, "mount", filtered=False)
    assert baseline["returncode"] == -1
    assert baseline["errno"] != errno.ENOSYS
    filtered = _control(native, "mount", filtered=True)
    assert filtered["returncode"] == -1
    assert filtered["errno"] == errno.ENOSYS
    assert filtered["Seccomp"] == 2
    assert filtered["NoNewPrivs"] == 1
    thread = _control(native, "thread", filtered=True)
    assert thread["thread_result"] == 499500
    assert thread["Seccomp"] == 2
    assert thread["NoNewPrivs"] == 1


def test_filter_retains_original_gate_and_core_components(native: _Native) -> None:
    temporary = Path(tempfile.mkdtemp(prefix="sc-", dir="/tmp"))
    try:
        result = run_owned(
            [
                str(native.setpriv),
                "--no-new-privs",
                f"--seccomp-filter={native.profile}",
                sys.executable,
                "-B",
                "-m",
                "pytest",
                "-q",
                "-p",
                "no:cacheprovider",
                "-o",
                "addopts=",
                f"--basetemp={temporary}",
                *_NODES,
            ],
            cwd=PROJECT_ROOT,
            timeout_s=_WAIT_S,
        )
    except BaseException as error:
        # run_owned can retain an uncertain descendant on cleanup refusal.
        error.add_note(f"owned component pytest temp retained: {temporary}")
        raise
    # A normal result follows original kernel-session cleanup and leader retirement.
    shutil.rmtree(temporary)
    assert result.returncode == 0
    assert "2 passed" in result.stdout


def test_actual_kernel_rejects_truncated_original_dump(native: _Native, tmp_path: Path) -> None:
    damaged = tmp_path / "truncated-native.bpf"
    raw = native.profile.read_bytes()
    damaged.write_bytes(raw[:-1])
    result = run_owned(
        [str(native.setpriv), "--no-new-privs", f"--seccomp-filter={damaged}", "/bin/true"],
        timeout_s=_WAIT_S,
    )
    assert result.returncode != 0


@pytest.mark.parametrize("raw", [b"", b"not a native table", b"1 same\n2 same\n", b"1 \xff\n"])
def test_malformed_native_table_is_refused(raw: bytes) -> None:
    with pytest.raises(subject.BuildError, match="SECCOMP_NATIVE_TABLE"):
        subject._native_table(raw)


def test_missing_required_native_group_is_not_silently_dropped(native: _Native) -> None:
    table = dict(native.profiles.syscalls)
    del table["unshare"]
    with pytest.raises(subject.BuildError) as caught:
        subject._selection(table)
    assert caught.value.code == "SYSCALL_UNAVAILABLE"
    assert caught.value.family == "namespace_unshare"


def test_missing_tool_stops_build(native: _Native, tmp_path: Path) -> None:
    clock = _Clock()
    builder = subject.NativeProfileBuilder(
        tmp_path / "absent-enosys", native.setpriv, clock, lambda: False
    )
    try:
        operation, retirement = _deadlines(clock)
        with pytest.raises(subject.BuildError, match="SECCOMP_TOOL_UNAVAILABLE"):
            builder.build(operation_deadline_ns=operation, retirement_deadline_ns=retirement)
    finally:
        builder.close()


@pytest.mark.parametrize(
    "case", ["missing_op", "missing_ret", "equal", "reversed", "expired", "cancelled"]
)
def test_invalid_entry_budget_or_cancellation_births_no_child(native: _Native, case: str) -> None:
    clock = _Clock()
    builder = subject.NativeProfileBuilder(
        native.enosys, native.setpriv, clock, lambda: case == "cancelled"
    )
    operation, retirement = _deadlines(clock)
    op: int | None = operation
    ret: int | None = retirement
    if case == "missing_op":
        op = None
    elif case == "missing_ret":
        ret = None
    elif case == "equal":
        ret = operation
    elif case == "reversed":
        ret = operation - 1
    elif case == "expired":
        op, ret = clock.mono_ns() - _WAIT_NS, clock.mono_ns() - 1
    actual = subprocess.Popen
    try:
        with patch("subprocess.Popen", wraps=actual) as births:
            with pytest.raises(subject.BuildError) as caught:
                builder.build(operation_deadline_ns=op, retirement_deadline_ns=ret)
            assert caught.value.code == ("CANCELLED" if case == "cancelled" else "BUDGET")
            births.assert_not_called()
    finally:
        builder.close()


def _pending(
    builder: subject.NativeProfileBuilder,
    process: subprocess.Popen[bytes],
) -> subject._Command:
    command = builder._command
    assert command is not None
    assert command.process is process
    assert process.stdout is not None
    assert process.stderr is not None
    assert not process.stdout.closed
    assert not process.stderr.closed
    assert fcntl.fcntl(process.stdout.fileno(), fcntl.F_GETPIPE_SZ) > 0
    assert process.poll() is None
    return command


def test_actual_full_pipe_keeps_pending_child_and_original_deadlines(native: _Native) -> None:
    compile(_PIPE_PRESSURE, "<fn18-owned-pipe-pressure>", "exec", dont_inherit=True)
    real_clock = SystemClock()
    owner_deadline = real_clock.monotonic_ns() + _WAIT_NS

    def remaining_s() -> float:
        return max(0.0, (owner_deadline - real_clock.monotonic_ns()) / NS_PER_S)

    clock = _DataClock()
    operation, retirement = _deadlines(clock)
    builder = subject.NativeProfileBuilder(native.enosys, native.setpriv, clock, lambda: False)
    actual = subprocess.Popen
    launched: list[subprocess.Popen[bytes]] = []

    def launch(*args: Any, **kwargs: Any) -> subprocess.Popen[bytes]:
        process = actual(*args, **kwargs)
        launched.append(process)
        assert process.stderr is not None
        with selectors.DefaultSelector() as ready:
            ready.register(process.stderr, selectors.EVENT_READ)
            assert ready.select(remaining_s())
            assert os.read(process.stderr.fileno(), len(b"full\n")) == b"full\n"
        clock.expire(retirement)
        return process

    try:
        # Public build establishes the actual original budget and native profile.
        # Only the subsequent process-lifetime control uses a synthetic child;
        # no fake utility output, native profile or ownership is substituted.
        builder.build(operation_deadline_ns=operation, retirement_deadline_ns=retirement)
        with patch("subprocess.Popen", side_effect=launch) as births:
            with pytest.raises(subject.BuildError) as first:
                builder._run((sys.executable, "-I", "-B", "-c", _PIPE_PRESSURE))
            assert first.value.code == "BUDGET"
            assert isinstance(first.value.__cause__, subject.BuildError)
            assert first.value.__cause__.code == "RETIREMENT_PENDING"
            assert births.call_count == 1
            assert len(launched) == 1
            process = launched[0]
            command = _pending(builder, process)
            with pytest.raises(subject.BuildError, match="SECCOMP_RETIREMENT_PENDING"):
                builder.build(
                    operation_deadline_ns=clock.mono_ns() + _WAIT_NS,
                    retirement_deadline_ns=clock.mono_ns() + _WAIT_NS + _WAIT_NS,
                )
            assert births.call_count == 1
            assert _pending(builder, process) is command
    finally:
        for process in launched:
            if process.poll() is None:
                process.kill()
        for process in launched:
            process.wait(timeout=remaining_s())
        try:
            builder.retire()
            assert builder._command is None
        finally:
            try:
                builder.close()
            finally:
                for process in launched:
                    for pipe in (process.stdout, process.stderr):
                        if pipe is not None:
                            pipe.close()
