"""Linux own-FD/PID hostile mechanics; no native profile or product import."""

from __future__ import annotations

# ruff: noqa: INP001, T201, S101, PT017 -- Stdlib-only actual workflow controls, not product or native assertions.
import errno
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable

WAIT_S = 30  # Original FUNCTIONAL_JOURNAL_WAIT_MS30000, not a production timeout.


def main() -> int:  # noqa: C901, PLR0915 -- One small real resource fixture; its own PIDs/FDs only.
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
        assert child.stdout.readline() == b"READY\n"
        live = probe.proc_record(child.pid)
        assert live["state"] == "OBSERVED"
        assert live["pid"] == child.pid
        assert live["pidfd_terminal"] is False
        assert live["start_ticks"] > 0
        assert live["credentials"]["Uid"][0] == os.geteuid()
        passed.append("actual_own_live_pid_birth_is_not_dead")
        child.communicate(b"x", timeout=WAIT_S)
        assert child.returncode == 0
        assert probe.proc_record(child.pid)["state"] == "ABSENT_AT_READ"
        passed.append("actual_own_reaped_pid_absence")
    finally:
        if child.poll() is None:
            # Only our exact Popen child; never a PID read by the census.
            child.kill()
            child.wait(timeout=WAIT_S)
        for channel in (child.stdin, child.stdout, child.stderr):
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
