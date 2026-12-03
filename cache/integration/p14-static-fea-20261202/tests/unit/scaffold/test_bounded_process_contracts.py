"""Actual Linux subprocess contracts; no role, UID or syscall is substituted.

These controls qualify the explicit test-harness options, not product authority.
Timeout controls subject their real sessions to the five-second limit.
"""

from __future__ import annotations

import errno
import json
import os
import stat
import subprocess
import sys
from pathlib import Path

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.scaffold.test_hypothesis import REAP_TIMEOUT_S, run_bounded
from trader_domain.clock import SystemClock

FUNCTIONAL_TIMEOUT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
TIMEOUT_SUBJECT_S = 5.0
FAILURE_EXIT = 7
PIPE_READ_LIMIT = 4096
CAP_SETGID_MASK = 1 << 6
EXPECTED_UMASK = 0o077
EXPECTED_FILE_MODE = 0o600
RAW_STDOUT = b"raw-stdout:\xff\x00\n"
RAW_STDERR = b"raw-stderr:\xfe\n"


def test_default_text_decodes_utf8_and_preserves_explicit_cwd_and_environment(
    tmp_path: Path,
) -> None:
    expected = "مرحبا \u2603\n"
    code = (
        "import os\n"
        f"os.write(1,{expected.encode('utf-8')!r})\n"
        "os.write(2,b'error-text\\n')\n"
        "assert os.getcwd()==os.environ['BOUNDED_EXPECTED_CWD']\n"
        "assert os.environ['BOUNDED_MARKER']=='declared-child-data'\n"
    )
    environment = {
        **os.environ,
        "LC_ALL": "C",
        "PYTHONUTF8": "0",
        "BOUNDED_EXPECTED_CWD": str(tmp_path),
        "BOUNDED_MARKER": "declared-child-data",
    }
    completed = run_bounded(
        [sys.executable, "-I", "-c", code],
        cwd=tmp_path,
        env=environment,
        timeout_s=FUNCTIONAL_TIMEOUT_S,
        check=True,
    )
    assert completed.returncode == 0
    assert type(completed.stdout) is str
    assert type(completed.stderr) is str
    assert completed.stdout == expected
    assert completed.stderr == "error-text\n"


@pytest.mark.parametrize("exit_code", [0, FAILURE_EXIT])
def test_binary_output_and_checked_failure_preserve_invalid_utf8_bytes(exit_code: int) -> None:
    code = (
        "import os\n"
        f"os.write(1,{RAW_STDOUT!r})\n"
        f"os.write(2,{RAW_STDERR!r})\n"
        f"raise SystemExit({exit_code})\n"
    )
    command = [sys.executable, "-I", "-c", code]
    if exit_code:
        with pytest.raises(subprocess.CalledProcessError) as caught:
            run_bounded(
                command,
                cwd=None,
                env=None,
                timeout_s=FUNCTIONAL_TIMEOUT_S,
                text=False,
                check=True,
            )
        failure = caught.value
        assert failure.returncode == FAILURE_EXIT
        assert failure.cmd == command
        assert type(failure.stdout) is bytes
        assert type(failure.stderr) is bytes
        assert failure.stdout == RAW_STDOUT
        assert failure.stderr == RAW_STDERR
    else:
        completed = run_bounded(
            command,
            cwd=None,
            env=None,
            timeout_s=FUNCTIONAL_TIMEOUT_S,
            text=False,
            check=True,
        )
        assert completed.returncode == 0
        assert type(completed.stdout) is bytes
        assert type(completed.stderr) is bytes
        assert completed.stdout == RAW_STDOUT
        assert completed.stderr == RAW_STDERR


def _process_state(pid: int) -> tuple[str, int, int] | None:
    """Inspect only an actual Popen/child PID owned by this test, without signalling it."""
    try:
        raw = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    fields = raw.rsplit(") ", 1)[1].split()
    return fields[0], int(fields[2]), int(fields[3])


def test_timeout_retires_actual_stdout_holding_grandchild_and_preserves_bytes_payload(  # noqa: PLR0915 -- Keep one real session/pipe/timeout/retirement proof together.
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    grandchild = (
        "import os,signal\n"
        "print('GRAND',os.getpid(),os.getsid(0),os.getpgrp(),flush=True)\n"
        "signal.pause()\n"
    )
    code = (
        "import os,subprocess,sys\n"
        f"child=subprocess.Popen([sys.executable,'-I','-c',{grandchild!r}])\n"
        "print('PARENT',os.getpid(),os.getsid(0),os.getpgrp(),flush=True)\n"
        "os.write(2,b'bounded-stderr\\n')\n"
        "os.waitpid(child.pid,0)\n"
    )
    command = [sys.executable, "-I", "-c", code]
    clock = SystemClock()
    original_communicate = subprocess.Popen.communicate
    drained: list[tuple[bytes, bytes]] = []
    owned_calls: list[subprocess.Popen[bytes]] = []
    timed_out: list[tuple[subprocess.TimeoutExpired, bytes | str | None, bytes | str | None]] = []

    def communicate(
        process: subprocess.Popen[bytes],
        input: bytes | None = None,  # noqa: A002 -- Match the real subprocess keyword.
        timeout: float | None = None,
    ) -> tuple[bytes, bytes]:
        if process.args != command:
            return original_communicate(process, input=input, timeout=timeout)
        owned_calls.append(process)
        try:
            result = original_communicate(process, input=input, timeout=timeout)
        except subprocess.TimeoutExpired as error:
            timed_out.append((error, error.output, error.stderr))
            raise
        drained.append(result)
        return result

    with monkeypatch.context() as patch:
        patch.setattr(subprocess.Popen, "communicate", communicate)
        started = clock.monotonic_ns()
        with pytest.raises(subprocess.TimeoutExpired) as caught:
            run_bounded(command, cwd=None, env=None, timeout_s=TIMEOUT_SUBJECT_S, text=False)
        elapsed_ns = clock.monotonic_ns() - started
    failure = caught.value
    assert failure.cmd == command
    assert failure.timeout == TIMEOUT_SUBJECT_S
    assert len(owned_calls) == 2
    assert owned_calls[0] is owned_calls[1]
    assert len(timed_out) == 1
    first_error, first_stdout, first_stderr = timed_out[0]
    assert failure is first_error
    assert failure.stdout == first_stdout
    assert failure.stderr == first_stderr
    assert len(drained) == 1
    stdout, stderr = drained[0]
    assert type(stdout) is bytes
    assert type(stderr) is bytes
    assert stderr == b"bounded-stderr\n"
    # TimeoutExpired records only output observed at its own deadline; None is valid.
    if first_stdout is not None:
        assert type(first_stdout) is bytes
        assert stdout.startswith(first_stdout)
    if first_stderr is not None:
        assert type(first_stderr) is bytes
        assert stderr.startswith(first_stderr)
    assert elapsed_ns >= int(TIMEOUT_SUBJECT_S * 1_000_000_000)
    assert elapsed_ns < REAP_TIMEOUT_S * 1_000_000_000
    observed: dict[bytes, tuple[int, int, int]] = {}
    for line in stdout.splitlines():
        label, raw_pid, raw_session, raw_group = line.split()
        assert label in {b"PARENT", b"GRAND"}
        assert label not in observed
        observed[label] = int(raw_pid), int(raw_session), int(raw_group)
    assert set(observed) == {b"PARENT", b"GRAND"}
    parent_pid, session, group = observed[b"PARENT"]
    assert owned_calls[0].pid == parent_pid
    grand_pid, grand_session, grand_group = observed[b"GRAND"]
    assert parent_pid > 0
    assert grand_pid > 0
    assert grand_pid != parent_pid
    assert session == group == parent_pid
    assert grand_session == grand_group == session
    assert _process_state(parent_pid) is None  # Original Popen context reaped its own process.
    grand_state = _process_state(grand_pid)
    # A container PID1 may retain an orphan zombie. It has exited and owns no FDs;
    # its absence/reaping is not fabricated by signalling an unrelated process.
    assert grand_state is None or grand_state == ("Z", group, session)


def test_a_silent_timeout_preserves_none_and_reaps_its_actual_session(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original_communicate = subprocess.Popen.communicate
    identity: list[tuple[int, int, int]] = []
    drained: list[tuple[str, str]] = []
    owned_calls: list[subprocess.Popen[str]] = []

    def communicate(
        process: subprocess.Popen[str],
        input: str | None = None,  # noqa: A002 -- Match the real subprocess keyword.
        timeout: float | None = None,
    ) -> tuple[str, str]:
        if process.args != command:
            return original_communicate(process, input=input, timeout=timeout)
        owned_calls.append(process)
        if not identity:
            identity.append((process.pid, os.getsid(process.pid), os.getpgid(process.pid)))
        result = original_communicate(process, input=input, timeout=timeout)
        drained.append(result)
        return result

    command = [sys.executable, "-I", "-c", "import signal; signal.pause()"]
    clock = SystemClock()
    with monkeypatch.context() as patch:
        patch.setattr(subprocess.Popen, "communicate", communicate)
        started = clock.monotonic_ns()
        with pytest.raises(subprocess.TimeoutExpired) as caught:
            run_bounded(command, cwd=None, env=None, timeout_s=TIMEOUT_SUBJECT_S)
        elapsed_ns = clock.monotonic_ns() - started
    failure = caught.value
    assert failure.cmd == command
    assert failure.timeout == TIMEOUT_SUBJECT_S
    assert len(owned_calls) == 2
    assert owned_calls[0] is owned_calls[1]
    assert failure.stdout is None
    assert failure.stderr is None
    assert drained == [("", "")]  # Actual completed text-mode communicate result.
    assert len(identity) == 1
    pid, session, group = identity[0]
    assert owned_calls[0].pid == pid
    assert pid > 0
    assert session == group == pid
    assert _process_state(pid) is None
    assert elapsed_ns >= int(TIMEOUT_SUBJECT_S * 1_000_000_000)
    assert elapsed_ns < REAP_TIMEOUT_S * 1_000_000_000


def test_stdin_and_pass_fds_reach_the_actual_inherited_pipe() -> None:
    read_input = write_input = read_output = write_output = -1
    payload = b"actual-inherited-pipe\x00\xff"
    try:
        read_input, write_input = os.pipe()
        read_output, write_output = os.pipe()
        assert os.write(write_input, payload) == len(payload)
        os.close(write_input)
        write_input = -1
        code = (
            "import os,sys\n"
            f"data=os.read(0,{PIPE_READ_LIMIT})\n"
            "assert data and os.read(0,1)==b''\n"
            "assert os.write(int(sys.argv[1]),data)==len(data)\n"
            "os.write(1,b'inherited-fd-written\\n')\n"
        )
        completed = run_bounded(
            [sys.executable, "-I", "-c", code, str(write_output)],
            cwd=None,
            env=None,
            timeout_s=FUNCTIONAL_TIMEOUT_S,
            stdin=read_input,
            pass_fds=(write_output,),
            check=True,
        )
        os.close(write_output)
        write_output = -1
        assert completed.stdout == "inherited-fd-written\n"
        assert completed.stderr == ""
        assert os.read(read_output, PIPE_READ_LIMIT) == payload
        assert os.read(read_output, 1) == b""
    finally:
        for descriptor in (read_input, write_input, read_output, write_output):
            if descriptor >= 0:
                os.close(descriptor)


def test_actual_same_uid_gid_and_explicit_umask_are_observed_by_the_child(tmp_path: Path) -> None:
    code = (
        "import json,os,stat\n"
        "previous=os.umask(0)\n"
        "os.umask(previous)\n"
        "fd=os.open('mask-probe',os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o666)\n"
        "try:\n"
        "    mode=stat.S_IMODE(os.fstat(fd).st_mode)\n"
        "finally:\n"
        "    os.close(fd)\n"
        "print(json.dumps([os.geteuid(),os.getegid(),previous,mode]))\n"
    )
    completed = run_bounded(
        [sys.executable, "-I", "-c", code],
        cwd=tmp_path,
        env=None,
        timeout_s=FUNCTIONAL_TIMEOUT_S,
        user=os.geteuid(),
        group=os.getegid(),
        umask=EXPECTED_UMASK,
        check=True,
    )
    assert json.loads(completed.stdout) == [
        os.geteuid(),
        os.getegid(),
        EXPECTED_UMASK,
        EXPECTED_FILE_MODE,
    ]
    assert completed.stderr == ""
    assert stat.S_IMODE((tmp_path / "mask-probe").stat().st_mode) == EXPECTED_FILE_MODE


@pytest.mark.parametrize("empty", [False, True])
def test_extra_groups_uses_actual_kernel_permission_and_actual_child_groups(*, empty: bool) -> None:
    groups = [] if empty else sorted(set(os.getgroups()))
    effective = next(
        line.split()[1]
        for line in Path("/proc/self/status").read_text(encoding="utf-8").splitlines()
        if line.startswith("CapEff:")
    )
    has_setgid_capability = bool(int(effective, 16) & CAP_SETGID_MASK)
    command = [
        sys.executable,
        "-I",
        "-c",
        "import json,os; print(json.dumps(sorted(os.getgroups())))",
    ]
    if not has_setgid_capability:
        with pytest.raises(PermissionError) as caught:
            run_bounded(
                command,
                cwd=None,
                env=None,
                timeout_s=FUNCTIONAL_TIMEOUT_S,
                extra_groups=groups,
                check=True,
            )
        assert caught.value.errno == errno.EPERM
    else:
        completed = run_bounded(
            command,
            cwd=None,
            env=None,
            timeout_s=FUNCTIONAL_TIMEOUT_S,
            extra_groups=groups,
            check=True,
        )
        assert json.loads(completed.stdout) == groups
        assert completed.stderr == ""
