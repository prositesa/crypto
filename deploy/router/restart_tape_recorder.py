# ruff: noqa: INP001, T201 -- Standalone, stdlib-only deployment command.
"""Retire the proven tape owner named in /data/tape/.lock, then use the original idempotent startup.

The owner PID is read from the lock file (the recorder writes it after its flock succeeded), so a
deploy passes no PID; verify_owner still proves that PID is the live standalone tape owner holding
that lock's actual FLOCK before anything is signalled.
"""

from __future__ import annotations

import argparse
import contextlib
import fcntl
import math
import os
import select
import signal
import stat
import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Never

if TYPE_CHECKING:
    from collections.abc import Iterator, Sequence

TRADER_UID = 1000
PID_LIMIT = 2**31
PID_DIGITS = 10
FLOCK_FIELDS = 6
WAIT_S = 60.0
PID_BYTES = 32


class RestartRefusedError(RuntimeError):
    """No unproved owner may be signalled or reported as restarted."""


def refuse(message: str) -> Never:
    raise RestartRefusedError(message)


@dataclass(frozen=True)
class Paths:
    recorder: Path = Path("/data/recorder")
    tape: Path = Path("/data/tape")

    @property
    def lock(self) -> Path:
        return self.tape / ".lock"


@dataclass(frozen=True)
class Reloaded:
    old_pid: int
    new_pid: int
    startup_stdout: str


DEFAULT_PATHS = Paths()


def parse_pid(value: str) -> int:
    if not value.isascii() or not value.isdecimal() or len(value) > PID_DIGITS:
        refuse("a numeric tape PID is required")
    result = int(value)
    if not 1 < result < PID_LIMIT:
        refuse("tape PID is outside the kernel pid_t range")
    return result


def lock_pid(paths: Paths) -> int:
    """The PID line the tape owner wrote into its lock file."""
    with paths.lock.open("rb") as lock:
        raw_pid = lock.read(PID_BYTES + 1)
    if len(raw_pid) > PID_BYTES:
        refuse("tape PID line is too long")
    return parse_pid(raw_pid.decode("ascii").strip())


def alive(descriptor: int) -> bool:
    return not select.select([descriptor], [], [], 0)[0]


def holds(pid: int, path: Path) -> bool:
    target = path.stat()
    if not stat.S_ISREG(target.st_mode):
        refuse("tape ownership lock is not a regular file")
    process = Path("/proc") / str(pid)
    for descriptor in (process / "fd").iterdir():
        try:
            opened = descriptor.stat()
            if (opened.st_dev, opened.st_ino) != (target.st_dev, target.st_ino):
                continue
            info = (process / "fdinfo" / descriptor.name).read_text(encoding="utf-8")
            for line in info.splitlines():
                fields = line.split()
                if (
                    len(fields) >= FLOCK_FIELDS
                    and fields[0] == "lock:"
                    and fields[2:5] == ["FLOCK", "ADVISORY", "WRITE"]
                ):
                    return True
        except (FileNotFoundError, ProcessLookupError):
            continue
    return False


def verify_owner(pid: int, descriptor: int, paths: Paths) -> None:
    process = Path("/proc") / str(pid)
    argv = (process / "cmdline").read_bytes().split(b"\0")[:-1]
    if (
        process.stat().st_uid != os.getuid()
        or argv
        != [
            os.fsencode(paths.recorder / "venv/bin/python"),
            b"-I",
            os.fsencode(paths.recorder / "tape_recorder.py"),
        ]
        or os.getsid(pid) != pid
        or os.getpgid(pid) != pid
        or not holds(pid, paths.lock)
        or not alive(descriptor)
    ):
        refuse("target is not a live standalone tape owner with its actual FLOCK")


@contextlib.contextmanager
def session_members(sid: int) -> Iterator[list[int]]:
    # This is membership of our unreaped command's reserved SID, not discovery of
    # production services. Unrelated descriptor directories are never opened.
    with contextlib.ExitStack() as owned:
        members = []
        for process in Path("/proc").iterdir():
            if not process.name.isdecimal() or int(process.name) == sid:
                continue
            pid = int(process.name)
            try:
                if os.getsid(pid) != sid:
                    continue
                descriptor = os.pidfd_open(pid)
                owned.callback(os.close, descriptor)
                if os.getsid(pid) == sid and alive(descriptor):
                    members.append(descriptor)
            except (FileNotFoundError, ProcessLookupError):
                continue
        yield members


def wait_all(descriptors: Sequence[int], wait_s: float) -> bool:
    timer = os.timerfd_create(time.CLOCK_MONOTONIC, flags=os.TFD_CLOEXEC)
    try:
        os.timerfd_settime(timer, initial=wait_s)
        pending = set(descriptors)
        while pending:
            ready, _, _ = select.select([timer, *pending], [], [])
            if timer in ready:
                return False
            pending.difference_update(ready)
        return True
    finally:
        os.close(timer)


def retire_command(process: subprocess.Popen[bytes], descriptor: int | None, wait_s: float) -> None:
    # Never reap the leader before joining its same-SID children. Persistent
    # services launched by the original script create different sessions.
    if process.returncode is not None:
        return
    with session_members(process.pid) as children:
        if descriptor is None:
            # Our admitted, unreaped Popen PID cannot be reused. Preserve its SID
            # until all real children, including different process groups, join.
            with contextlib.suppress(ProcessLookupError):
                os.kill(process.pid, signal.SIGKILL)
        targets = children if descriptor is None else [descriptor, *children]
        for target in targets:
            with contextlib.suppress(ProcessLookupError):
                signal.pidfd_send_signal(target, signal.SIGTERM)
        if not wait_all(targets, wait_s):
            for target in targets:
                with contextlib.suppress(ProcessLookupError):
                    signal.pidfd_send_signal(target, signal.SIGKILL)
            if not wait_all(targets, wait_s):
                refuse("owned startup command did not physically retire")
        with session_members(process.pid) as remaining:
            if remaining:
                for target in remaining:
                    with contextlib.suppress(ProcessLookupError):
                        signal.pidfd_send_signal(target, signal.SIGKILL)
                if not wait_all(remaining, wait_s):
                    refuse("late owned startup children did not physically retire")
        process.wait(timeout=wait_s)


def start_original(paths: Paths, wait_s: float) -> str:
    with tempfile.TemporaryFile() as output, tempfile.TemporaryFile() as errors:
        process = subprocess.Popen(  # noqa: S603 -- Original fixed startup, no shell interpolation.
            ["/bin/sh", str(paths.recorder / "start-recorder.sh")],
            stdin=subprocess.DEVNULL,
            stdout=output,
            stderr=errors,
            start_new_session=True,
        )
        descriptor: int | None = None
        try:
            descriptor = os.pidfd_open(process.pid)
            if not select.select([descriptor], [], [], wait_s)[0]:
                refuse("original startup exceeded its bounded command wait")
            retire_command(process, descriptor, wait_s)
            code = process.returncode
            output.seek(0)
            stdout = output.read().decode("utf-8", "replace")
            if code != 0 or "recorder started" not in stdout.splitlines():
                refuse("original startup did not report a successful tape start")
        except BaseException as original:
            try:
                retire_command(process, descriptor, wait_s)
            except BaseException as cleanup:  # noqa: BLE001 -- Preserve primary and cleanup custody.
                raise BaseExceptionGroup(
                    "startup and owned cleanup failed", [original, cleanup]
                ) from None
            raise
        else:
            return stdout
        finally:
            if descriptor is not None:
                os.close(descriptor)


def restart(paths: Paths = DEFAULT_PATHS, *, wait_s: float = WAIT_S) -> Reloaded:
    if os.getuid() != TRADER_UID:
        refuse("tape reload must run as trader uid1000")
    if not math.isfinite(wait_s) or wait_s <= 0:
        refuse("restart wait must be finite and positive")
    with (paths.recorder / "tape.restart.lock").open("a", encoding="utf-8") as request:
        try:
            fcntl.flock(request, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            refuse("another tape-only restart owns the request lock")
        pid = lock_pid(paths)
        old = os.pidfd_open(pid)
        try:
            verify_owner(pid, old, paths)
            signal.pidfd_send_signal(old, signal.SIGTERM)
            if not select.select([old], [], [], wait_s)[0]:
                refuse("old tape did not physically exit; no forced kill or new start")
            stdout = start_original(paths, wait_s)
            new_pid = lock_pid(paths)
            new = os.pidfd_open(new_pid)
            try:
                verify_owner(new_pid, new, paths)
                return Reloaded(pid, new_pid, stdout)
            finally:
                os.close(new)
        finally:
            os.close(old)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    try:
        result = restart()
    except (OSError, ValueError, RestartRefusedError) as error:
        print(f"tape-only reload refused: {error}")
        return 1
    print(result.startup_stdout, end="")
    print(f"tape-only reload physically joined {result.old_pid}; ready owner {result.new_pid}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
