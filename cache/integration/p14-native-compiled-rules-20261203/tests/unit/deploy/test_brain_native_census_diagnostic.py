"""Native owner-census diagnosis; no Root, account or phase acceptance.

Only the test's own credential/GET facts and fixed census stages are printed.
The optional primitive child has this test as its sole waiter, no Supervisor.
"""

# ruff: noqa: INP001 -- Existing standalone deploy test namespace.
from __future__ import annotations

import ctypes
import json
import os
import select
import signal
from contextlib import suppress
from pathlib import Path

from deploy.router import supervisor as kernel

_TEST_UID = 1000
_WAIT_SECONDS = 5
_PR_GET_DUMPABLE = 3
_TRACE_FRAMES = 16


def _note(stage: str, error: BaseException | None = None) -> None:
    library = ctypes.CDLL(None, use_errno=True)
    library.prctl.argtypes = [
        ctypes.c_int,
        ctypes.c_ulong,
        ctypes.c_ulong,
        ctypes.c_ulong,
        ctypes.c_ulong,
    ]
    library.prctl.restype = ctypes.c_int
    own_match: bool | None = None
    own_errno: int | None = None
    try:
        info = Path(f"/proc/{os.getpid()}").stat()
        own_match = (info.st_uid, info.st_gid) == (os.geteuid(), os.getegid())
    except OSError as unavailable:
        own_errno = unavailable.errno
    frames: list[dict[str, str | int]] = []
    trace = None if error is None else error.__traceback__
    while trace is not None and len(frames) < _TRACE_FRAMES:
        code = trace.tb_frame.f_code
        if Path(code.co_filename).name in {Path(__file__).name, "supervisor.py"}:
            frames.append({"function": code.co_name, "line": trace.tb_lineno})
        trace = trace.tb_next
    print(  # noqa: T201 -- Native diagnostic emits only the closed facts below, never raw proc data.
        json.dumps(
            {
                "status": "NATIVE_OWN_CENSUS_DIAGNOSTIC",
                "stage": stage,
                "resuid": os.getresuid(),
                "resgid": os.getresgid(),
                "dumpable_GET": library.prctl(_PR_GET_DUMPABLE, 0, 0, 0, 0),
                "own_proc_owner_matches": own_match,
                "own_proc_stat_errno": own_errno,
                "error_class": None if error is None else type(error).__name__,
                "errno": error.errno if isinstance(error, OSError) else None,
                "checksites": frames,
                "messages_locals_or_raw_proc_logged": False,
                "diagnostic_only": True,
            }
        ),
        flush=True,
    )


def _capture_native_owned_group() -> None:
    read_fd, write_fd = os.pipe2(os.O_CLOEXEC)
    child = os.fork()
    if child == 0:
        try:
            os.close(read_fd)
            os.setsid()
            os.write(write_fd, b"R")
            os.close(write_fd)
            while True:
                signal.pause()
        except BaseException:  # noqa: BLE001 -- The fork child must never return into pytest.
            os._exit(78)
    os.close(write_fd)
    group = kernel._HelperGroup()
    stage = "birth"
    try:
        group.birth(child)
        assert select.select([read_fd], [], [], _WAIT_SECONDS)[0]
        assert os.read(read_fd, 1) == b"R"
        stage = "bind"
        group.bind()
        assert group.pidfd is not None
        signal.pidfd_send_signal(group.pidfd, signal.SIGKILL)
        assert select.select([group.pidfd], [], [], _WAIT_SECONDS)[0]
        stage = "observe_terminal"
        assert group.observe_terminal()
        stage = "capture"
        children = group.capture()
        assert child in children
        assert group.members == {}  # This real helper primitive never forks a descendant.
        _note("capture_complete")
    except (OSError, kernel.SupervisorError, AssertionError) as error:
        _note(stage, error)
        raise
    finally:
        # Sole wait owner of this diagnostic's actual fork; no admission is asserted.
        with suppress(ProcessLookupError):
            os.kill(child, signal.SIGKILL)
        os.waitpid(child, 0)
        os.close(read_fd)
        if group.pidfd is not None:
            os.close(group.pidfd)


def test_native_owned_child_census_reports_the_actual_interface() -> None:
    assert os.getresuid() == (_TEST_UID,) * 3
    stage = "self_record"
    try:
        record = kernel._proc_group_record(os.getpid())
        assert record[:3] == (os.getppid(), os.getpgrp(), os.getsid(0))
        stage = "self_children"
        _note(stage)
        kernel._native_children()
    except (OSError, kernel.SupervisorError, AssertionError) as error:
        _note(stage, error)
        raise
    _capture_native_owned_group()
