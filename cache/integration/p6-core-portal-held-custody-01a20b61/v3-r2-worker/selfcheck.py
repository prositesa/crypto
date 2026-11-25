"""Linux own-FD/PID hostile mechanics; no native profile or product import."""

from __future__ import annotations

# ruff: noqa: INP001, T201, S101, PT017 -- Stdlib-only actual workflow controls, not product or native assertions.
import errno
import importlib.util
import json
import os
import select
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable
    from typing import IO

WAIT_S = 30  # Original FUNCTIONAL_JOURNAL_WAIT_MS30000, not a production timeout.


def read_ready(channel: IO[bytes]) -> None:
    if not select.select([channel], [], [], WAIT_S)[0]:
        raise TimeoutError("FUNCTIONAL_READY_WAIT_EXPIRED")
    if os.read(channel.fileno(), 6) != b"READY\n":
        raise ValueError("READY_FRAME")


def main() -> int:  # noqa: C901, PLR0912, PLR0915 -- One small real resource fixture; its own PIDs/FDs only.
    if sys.platform != "linux":
        raise RuntimeError("Linux workflow mechanics only")
    module_path = Path(__file__).with_name("native_readonly_probe.py")
    spec = importlib.util.spec_from_file_location("p6_readonly_mechanics", module_path)
    if spec is None or spec.loader is None:
        raise RuntimeError("Workflow module unavailable")
    probe = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(probe)
    passed: list[str] = []

    def refuses(call: Callable[[], object]) -> None:
        try:
            call()
        except (OSError, ValueError):
            return
        raise AssertionError("Hostile real input was accepted")

    with tempfile.TemporaryDirectory(prefix="p6-custody-fd-") as temporary:
        directory = Path(temporary)
        descriptor = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
        try:
            valid = directory / "record.json"
            valid.write_bytes(b'{"n":1}')
            valid.chmod(0o444)
            actual = probe.read_record(descriptor, valid.name, frozenset({"n"}), uid=os.geteuid())
            assert actual["public"] == {"n": 1}
            passed.append("real_own_uid_named_held_record")
            link = directory / "symbolic.json"
            link.symlink_to(valid.name)
            refuses(
                lambda: probe.read_record(descriptor, link.name, frozenset({"n"}), uid=os.geteuid())
            )
            passed.append("real_symlink_refused")
            hard = directory / "hard.json"
            os.link(valid, hard)
            refuses(
                lambda: probe.read_record(
                    descriptor, valid.name, frozenset({"n"}), uid=os.geteuid()
                )
            )
            hard.unlink()
            passed.append("real_second_hardlink_refused")
            oversized = directory / "oversized.json"
            oversized.write_bytes(b"x" * (probe.LIMIT + 1))
            oversized.chmod(0o444)
            refuses(
                lambda: probe.read_record(
                    descriptor, oversized.name, frozenset({"n"}), uid=os.geteuid()
                )
            )
            passed.append("real_record_limit_refused")
            duplicate = directory / "duplicate.json"
            duplicate.write_bytes(b'{"n":1,"n":2}')
            duplicate.chmod(0o444)
            refuses(
                lambda: probe.read_record(
                    descriptor, duplicate.name, frozenset({"n"}), uid=os.geteuid()
                )
            )
            passed.append("duplicate_public_field_refused")
            bootstrap = directory / "bootstrap-owner.json"
            value = {
                "format": "linux-gate.role-bootstrap-owner.v1",
                "run": probe.RUN,
                "dev": probe.DEV,
                "ino": probe.INO,
                "pid": os.getpid(),
                "pgid": os.getpgrp(),
                "session": os.getsid(0),
                "start_ticks": 1,
                "boot_id": "00000000-0000-0000-0000-000000000000",
                "namespaces": {"private_unknown": "must-never-be-printed"},
            }
            bootstrap.write_bytes(probe.canonical(value))
            bootstrap.chmod(0o444)
            refuses(
                lambda: probe.read_record(
                    descriptor, bootstrap.name, frozenset(value), uid=os.geteuid()
                )
            )
            passed.append("unknown_nested_bootstrap_payload_refused")
        finally:
            os.close(descriptor)

    reader, writer = os.pipe()
    dead = os.dup(reader)
    os.close(dead)
    primary = ValueError("initiating workflow failure")
    prior = LookupError("original existing cause")
    primary.__cause__ = prior
    try:
        probe.close_all((dead, reader, writer), primary)
    except ValueError as actual:
        assert actual is primary
        assert isinstance(actual.__cause__, BaseExceptionGroup)
    else:
        raise AssertionError("Real secondary FD failure disappeared")
    for descriptor in (reader, writer):
        try:
            os.fstat(descriptor)
        except OSError as error:
            assert error.errno == errno.EBADF
        else:
            raise AssertionError("A later owned FD was leaked")
    passed.append("first_error_and_independent_real_fd_retirement")

    held_pidfd = -1
    child = subprocess.Popen(
        [
            sys.executable,
            "-I",
            "-B",
            "-c",
            "import sys;sys.stdout.write('READY\\n');sys.stdout.flush();sys.stdin.buffer.read(1)",
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        start_new_session=True,
    )
    try:
        assert child.stdout is not None
        read_ready(child.stdout)
        live = probe.proc_record(child.pid)
        assert live["state"] == "OBSERVED"
        assert live["pid"] == child.pid
        assert live["pidfd_terminal"] is False
        assert live["start_ticks"] > 0
        assert live["credentials"]["Uid"][0] == os.geteuid()
        passed.append("actual_own_live_pid_birth_is_not_dead")
        held_pidfd = os.pidfd_open(child.pid)
        child.communicate(b"x", timeout=WAIT_S)
        assert child.returncode == 0
        assert probe.proc_record(child.pid)["state"] == "ABSENT_AT_READ"
        passed.append("actual_own_reaped_pid_absence")
        self_proc = os.open("/proc/self", os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
        try:
            mismatch = probe.process_from_held(os.getpid(), held_pidfd, self_proc)
            assert mismatch["state"] == "UNOBSERVED_CHANGED"
            assert mismatch["reason"] == "PIDFD_TERMINAL_OR_REASSOCIATED"
        finally:
            os.close(self_proc)
        passed.append("actual_dead_pidfd_cannot_attest_other_live_proc")
    finally:
        if held_pidfd >= 0:
            os.close(held_pidfd)
        if child.poll() is None:
            # Only our exact Popen child; never a PID read by the census.
            child.kill()
            child.wait(timeout=WAIT_S)
        for channel in (child.stdin, child.stdout, child.stderr):
            if channel is not None:
                channel.close()
    timer = os.timerfd_create(time.CLOCK_MONOTONIC, flags=os.TFD_CLOEXEC | os.TFD_NONBLOCK)
    try:
        os.timerfd_settime_ns(timer, initial=1, interval=0)
        assert select.select([timer], [], [], WAIT_S)[0]
        refuses(lambda: probe.active(timer))
        passed.append("actual_expired_timer_refuses_final_boundary")
    finally:
        os.close(timer)
    capture_spec = importlib.util.spec_from_file_location(
        "p6_capture_error_control", Path(__file__).with_name("capture_once.py")
    )
    assert capture_spec is not None
    assert capture_spec.loader is not None
    capture = importlib.util.module_from_spec(capture_spec)
    capture_spec.loader.exec_module(capture)
    first = ValueError("observation initiating error")
    cause = LookupError("prior cause")
    first.__cause__ = cause
    with tempfile.TemporaryDirectory(prefix="p6-cause-control-") as cause_directory:
        try:
            (Path(cause_directory) / "absent.json").read_bytes()
        except FileNotFoundError as actual_secondary:
            try:
                capture.finish_error(first, [actual_secondary])
            except ValueError as actual:
                assert actual is first
                assert isinstance(actual.__cause__, BaseExceptionGroup)
                assert any(item is cause for item in actual.__cause__.exceptions)
                assert any(item is actual_secondary for item in actual.__cause__.exceptions)
            else:
                raise AssertionError("Primary observation error lost")
    passed.append("observation_secondary_preserves_existing_cause")
    worker = (
        "import importlib.util,os\n"
        "from pathlib import Path\n"
        "p=Path(" + repr(str(Path(__file__).resolve())) + ")\n"
        "s=importlib.util.spec_from_file_location('ready_subject',p)\n"
        "m=importlib.util.module_from_spec(s)\n"
        "s.loader.exec_module(m)\n"
        "r,w=os.pipe()\n"
        "f=os.fdopen(r,'rb',buffering=0)\n"
        "try:\n"
        " m.read_ready(f)\n"
        "except TimeoutError:\n"
        " print('BOUNDED_TIMEOUT',flush=True)\n"
        "else:\n"
        " raise AssertionError('missing READY accepted')\n"
    )
    compile(worker, "own-missing-ready-worker", "exec")
    bounded = subprocess.Popen(  # noqa: S603 -- Fixed own stdlib missing-READY worker; no Root/target input.
        [sys.executable, "-I", "-B", "-c", worker],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        start_new_session=True,
    )
    try:
        ready_out, ready_error = bounded.communicate(timeout=2 * WAIT_S)
        if bounded.returncode != 0:
            raise RuntimeError(
                "Own stdlib readiness worker failed: "
                + ready_error.decode("ascii", errors="backslashreplace")[:4096]
            )
        assert ready_out.strip() == b"BOUNDED_TIMEOUT"
        assert not ready_error
        passed.append("actual_missing_ready_is_bounded_by_functional_wait")
    finally:
        if bounded.poll() is None:
            bounded.kill()
            bounded.wait(timeout=WAIT_S)
        for channel in (bounded.stdout, bounded.stderr):
            if channel is not None:
                channel.close()
    print(
        json.dumps(
            {
                "scope": "WORKFLOW_MECHANICS_NOT_NATIVE_AUTHORITY",
                "passed": passed,
                "actual_uid": os.geteuid(),
                "product_imports_or_census_or_Root_profile_called": False,
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
