"""Real own-UID directory/FD controls; no native Root/profile or target operation."""

from __future__ import annotations

# ruff: noqa: INP001, ANN401 -- Standalone Linux mechanical controls over CACHE subject.
# ruff: noqa: PT009, PT027 -- Standard-library unittest runner, not pytest collection.
# ruff: noqa: PTH208 -- Observe actual numeric proc FDs and use the held directory FD.
import errno
import hashlib
import importlib.util
import os
import select
import sys
import tempfile
import time
import unittest
from pathlib import Path
from typing import TYPE_CHECKING, Any
from unittest.mock import patch

if TYPE_CHECKING:
    from types import FrameType, ModuleType

A = Path(__file__).resolve().parent
SUBJECT_SHA = "ac2c0111364ccbf6c8bd1e2a52ab8635caf89ff9edb56198a256aee0c9ae85ca"
NAMESPACE_NS = 2_000_000_000


def load() -> ModuleType:
    path = A / "namespace_mechanics.py"
    if hashlib.sha256(path.read_bytes()).hexdigest() != SUBJECT_SHA:
        raise RuntimeError("Actual candidate subject changed")
    spec = importlib.util.spec_from_file_location("sync_boundary_subject", path)
    if spec is None or spec.loader is None:
        raise RuntimeError("Candidate subject unavailable")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


SUBJECT = load()


def actual_fds() -> set[int]:
    result = set()
    for name in os.listdir("/proc/self/fd"):
        descriptor = int(name)
        try:
            os.fstat(descriptor)
        except OSError as error:
            if error.errno != errno.EBADF:
                raise
        else:
            result.add(descriptor)
    return result


class SuccessfulEvents:
    """Observe returned real fsync/rmdir calls without replacing their results."""

    def __init__(self) -> None:
        self.events: list[tuple[str, str]] = []

    def __call__(self, frame: FrameType, event: str, argument: Any) -> None:
        if frame.f_code.co_filename != str(SUBJECT.__file__) or event != "c_return":
            return
        if argument is os.fsync:
            self.events.append(("fsync", frame.f_locals["parent_name"]))
        elif argument is os.rmdir:
            self.events.append(("rmdir", frame.f_locals["relative"]))


class SyncBoundaryControls(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="namespace-sync-control-", dir="/scratch")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "namespace"
        self.root.mkdir(mode=0o700)
        (self.root / "uncertainty.json").write_bytes(b"owned-control-marker")
        self.directory = os.open(self.root, SUBJECT.DIRECTORY)
        self.addCleanup(os.close, self.directory)
        self.timer = os.timerfd_create(time.CLOCK_MONOTONIC, flags=os.TFD_CLOEXEC | os.TFD_NONBLOCK)
        self.addCleanup(os.close, self.timer)
        os.timerfd_settime_ns(self.timer, initial=NAMESPACE_NS, interval=0)

    def active(self) -> None:
        if select.select([self.timer], [], [], 0)[0]:
            raise TimeoutError("OWN_NAMESPACE_TIMER_EXPIRED")
        os.fstat(self.directory)

    def snapshot(self) -> dict[str, tuple[int, ...]]:
        result: dict[str, tuple[int, ...]] = SUBJECT.capture(
            self.directory, uid=os.getuid(), gid=os.getgid(), active=self.active
        )
        return result

    def test_partial_empty_and_nonempty_directories_sync_before_rmdir_and_root_return(self) -> None:
        (self.root / "empty-after-partial").mkdir()
        (self.root / "nonempty").mkdir()
        (self.root / "nonempty/leaf").write_bytes(b"own-data")
        before = self.snapshot()
        fds_before = actual_fds()
        progress = SUBJECT.NamespaceProgress()
        events = SuccessfulEvents()
        previous = sys.getprofile()
        sys.setprofile(events)
        try:
            removed = SUBJECT.remove_entries(
                self.directory,
                before,
                uid=os.getuid(),
                gid=os.getgid(),
                active=self.active,
                progress=progress,
            )
        finally:
            sys.setprofile(previous)
        self.assertEqual(removed, len(before) - 1)
        self.assertEqual(os.listdir(self.directory), ["uncertainty.json"])
        self.assertEqual(
            events.events,
            [
                ("fsync", "empty-after-partial"),
                ("rmdir", "empty-after-partial"),
                ("fsync", "nonempty"),
                ("rmdir", "nonempty"),
                ("fsync", ""),
            ],
        )
        self.assertTrue(progress.complete)
        self.assertFalse(progress.public()["pending_durability"])
        self.assertEqual(progress.confirmed_directory_syncs, 3)
        self.assertEqual(actual_fds(), fds_before)

    def test_real_fsync_failure_keeps_dir_marker_primary_and_retires_fds(self) -> None:
        child = self.root / "empty-after-partial"
        child.mkdir()
        before = self.snapshot()
        # Real fsync on O_PATH fails EBADF. Fault routing is test-only; subject
        # receives its original genuine directory FD, with no fake Root/profile.
        wrong_sync_fd = os.open(child, os.O_PATH | os.O_NOFOLLOW | os.O_CLOEXEC)
        self.addCleanup(os.close, wrong_sync_fd)
        fds_before = actual_fds()
        real_sync, real_close = os.fsync, os.close
        fsync_errors: list[OSError] = []
        closed_fds: list[int] = []
        prior = RuntimeError("owned-prior-cause")

        def fail_sync(_descriptor: int) -> None:
            try:
                real_sync(wrong_sync_fd)
            except OSError as error:
                error.__cause__ = prior
                fsync_errors.append(error)
                raise

        def close_then_real_secondary_failure(descriptor: int) -> None:
            real_close(descriptor)
            if fsync_errors:
                closed_fds.append(descriptor)
                # Cause a genuine secondary EBADF after the owned FD is retired.
                real_close(descriptor)

        progress = SUBJECT.NamespaceProgress()
        with (
            patch.object(os, "fsync", fail_sync),
            patch.object(os, "close", close_then_real_secondary_failure),
            self.assertRaises(OSError) as caught,
        ):
            SUBJECT.remove_entries(
                self.directory,
                before,
                uid=os.getuid(),
                gid=os.getgid(),
                active=self.active,
                progress=progress,
            )
        self.assertIs(caught.exception, fsync_errors[0])
        self.assertEqual(caught.exception.errno, errno.EBADF)
        self.assertIsInstance(caught.exception.__cause__, BaseExceptionGroup)
        group = caught.exception.__cause__
        if not isinstance(group, BaseExceptionGroup):
            self.fail("Actual primary cause group unavailable")
        self.assertIs(group.exceptions[0], prior)
        self.assertTrue(any(isinstance(error, OSError) for error in group.exceptions[1:]))
        self.assertEqual(len(closed_fds), 1)
        self.assertEqual(actual_fds(), fds_before)
        self.assertEqual(self.snapshot(), before)
        self.assertTrue(child.is_dir())
        self.assertTrue((self.root / "uncertainty.json").is_file())
        self.assertEqual(progress.confirmed_mutations, 0)
        self.assertFalse(progress.complete)
        self.assertTrue(progress.public()["pending_durability"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
