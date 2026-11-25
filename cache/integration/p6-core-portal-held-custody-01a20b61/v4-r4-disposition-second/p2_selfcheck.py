"""Two real own-UID timer/FD/error custody controls, never a native Root profile."""

from __future__ import annotations

# ruff: noqa: INP001, PT009, PT027, T201 -- Standalone unittest with explicit diagnostic scope.
import argparse
import contextlib
import errno
import importlib.util
import io
import json
import os
import select
import stat
import sys
import tempfile
import time
import unittest
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from types import ModuleType

FUNCTIONAL_WAIT_SECONDS = 30  # Original FUNCTIONAL_JOURNAL_WAIT_MS / 1000.
SUBJECT: ModuleType | None = None


def load_subject(path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location("p6_p2_actual_subject", path)
    if spec is None or spec.loader is None:
        raise RuntimeError("Explicit P2 subject unavailable")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def subject_module() -> ModuleType:
    if SUBJECT is None:
        raise RuntimeError("Explicit P2 subject not bound")
    return SUBJECT


def close_owned_fds(descriptors: tuple[int, ...], primary: BaseException | None) -> None:
    errors: list[BaseException] = []
    for descriptor in descriptors:
        if descriptor >= 0:
            try:
                os.close(descriptor)
            except BaseException as error:  # noqa: BLE001 -- Attempt each independent owned close and preserve the primary.
                errors.append(error)
    if errors:
        if primary is not None:
            prior = primary.__cause__
            raise primary from BaseExceptionGroup(
                "ordinary P2 control FD retirement", ([prior] if prior else []) + errors
            )
        raise BaseExceptionGroup("ordinary P2 control FD retirement", errors)


def real_closed_fd_error(held: int) -> OSError:
    duplicate = os.dup(held)
    os.close(duplicate)
    try:
        os.fstat(duplicate)
    except OSError as error:
        return error
    raise AssertionError("Freshly closed own duplicate unexpectedly remained valid")


class OrdinaryFDOwner:
    """Duck interface for orchestration only: no Root paths, profiles or privileges."""

    phase = "ORDINARY_OWN_FD_ERROR"
    namespace_removed = False

    def __init__(self, marker: Path, descriptor: int) -> None:
        self.marker, self.fd = marker, descriptor
        self.original_fd = descriptor
        self.primary: OSError | None = None
        self.prior: OSError | None = None
        self.closed = False

    def execute(self) -> None:
        self.prior = real_closed_fd_error(self.fd)
        self.primary = real_closed_fd_error(self.fd)
        raise self.primary from self.prior

    def retain_marker(self) -> str:
        named, held = self.marker.stat(follow_symlinks=False), os.fstat(self.fd)
        if (named.st_dev, named.st_ino) != (held.st_dev, held.st_ino):
            raise RuntimeError("Ordinary own marker changed")
        if not stat.S_ISREG(held.st_mode):
            raise RuntimeError("Ordinary marker is not a regular file")
        return "ORDINARY_OWN_FILE_PRESENT"

    def close(self, primary: BaseException | None) -> None:
        closing, self.fd = self.fd, -1
        close_owned_fds((closing,), primary)
        self.closed = True


class RealBrokenPipeWriter(io.TextIOBase):
    def __init__(self, descriptor: int) -> None:
        super().__init__()
        self.fd = descriptor
        self.failure: BrokenPipeError | None = None

    def write(self, text: str) -> int:
        try:
            os.write(self.fd, text.encode("utf-8"))
        except BrokenPipeError as error:
            self.failure = error
            raise
        return len(text)


def exception_leaves(error: BaseException) -> list[BaseException]:
    if isinstance(error, BaseExceptionGroup):
        return [leaf for item in error.exceptions for leaf in exception_leaves(item)]
    return [error]


class P2OrdinaryFDControls(unittest.TestCase):
    def test_expired_timer_refuses_namespace_rearm(self) -> None:
        subject = subject_module()
        timer = os.timerfd_create(time.CLOCK_MONOTONIC, flags=os.TFD_NONBLOCK | os.TFD_CLOEXEC)
        try:
            os.timerfd_settime_ns(timer, initial=1, interval=0)
            self.assertTrue(select.select([timer], [], [], FUNCTIONAL_WAIT_SECONDS)[0])

            def fresh() -> None:
                if select.select([timer], [], [], 0)[0]:
                    raise ValueError("ACTUAL_OWN_TIMER_ALREADY_EXPIRED")

            with self.assertRaisesRegex(ValueError, "ACTUAL_OWN_TIMER_ALREADY_EXPIRED"):
                subject.arm_namespace_timer(timer, fresh)
            # The readiness event was never consumed; a mutant rearm removes it.
            self.assertTrue(select.select([timer], [], [], 0)[0])
        finally:
            close_owned_fds((timer,), sys.exception())

    def test_real_broken_pipe_preserves_primary_after_owned_fd_close(self) -> None:
        subject = subject_module()
        with tempfile.TemporaryDirectory(prefix="p6-p2-own-fd-") as directory:
            marker = Path(directory) / "ordinary-marker"
            descriptor = os.open(marker, os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_CLOEXEC, 0o600)
            owner = OrdinaryFDOwner(marker, descriptor)
            read_end = write_end = -1
            try:
                read_end, write_end = os.pipe2(os.O_CLOEXEC)
                os.close(read_end)
                read_end = -1
                writer = RealBrokenPipeWriter(write_end)
                with contextlib.redirect_stdout(writer), self.assertRaises(OSError) as raised:
                    subject._run_owned(owner)  # noqa: SLF001 -- Exercise the actual P6 orchestration with ordinary owned FDs.
                self.assertIs(raised.exception, owner.primary)
                self.assertEqual(raised.exception.errno, errno.EBADF)
                self.assertTrue(owner.closed)
                with self.assertRaises(OSError) as closed:
                    os.fstat(owner.original_fd)
                self.assertEqual(closed.exception.errno, errno.EBADF)
                self.assertIsNotNone(owner.prior)
                self.assertIsNotNone(writer.failure)
                self.assertEqual(
                    writer.failure.errno if writer.failure is not None else None, errno.EPIPE
                )
                self.assertIsInstance(raised.exception.__cause__, BaseExceptionGroup)
                if raised.exception.__cause__ is not None:
                    leaves = exception_leaves(raised.exception.__cause__)
                    self.assertTrue(any(error is owner.prior for error in leaves))
                    self.assertTrue(any(error is writer.failure for error in leaves))
            finally:
                try:
                    if owner.fd >= 0:
                        owner.close(sys.exception())
                finally:
                    close_owned_fds((read_end, write_end), sys.exception())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--subject", type=Path, required=True)
    args = parser.parse_args()
    SUBJECT = load_subject(args.subject)
    print(
        json.dumps(
            {
                "actual_uid": os.getuid(),
                "scope": "Two real timerfd/own-file/BrokenPipe controls; no native Root profile",
                "subject": str(args.subject),
            }
        ),
        flush=True,
    )
    unittest.main(argv=[sys.argv[0]], verbosity=2)
