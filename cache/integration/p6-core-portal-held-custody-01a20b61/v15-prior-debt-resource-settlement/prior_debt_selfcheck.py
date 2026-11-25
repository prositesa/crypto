"""Three real own-UID filesystem/timer/FD causal groups; no native Root profile."""

from __future__ import annotations

# ruff: noqa: INP001, ANN401 -- Standalone CACHE mechanics and genuine fault inputs.
# ruff: noqa: PT009, PT027 -- Standard-library unittest runner.
# ruff: noqa: PTH208 -- Held directory FD operations and actual proc FD numbers.
import errno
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
    from types import ModuleType

A = Path(__file__).resolve().parent
RESOURCE_NS = 30_000_000_000


def load(filename: str, name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, A / filename)
    if spec is None or spec.loader is None:
        raise RuntimeError("Actual CACHE mechanics unavailable")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


SUBJECT = load("namespace_mechanics.py", "prior_debt_subject")
RESUME = load("native_resume_coordinator.py", "prior_debt_context")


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


class PriorDebtControls(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="prior-debt-", dir="/scratch")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "namespace"
        self.root.mkdir(mode=0o700)
        (self.root / "uncertainty.json").write_bytes(b"owned-marker")
        self.empty = self.root / "a-empty-after-partial"
        self.empty.mkdir()
        self.directory = os.open(self.root, SUBJECT.DIRECTORY)
        self.addCleanup(os.close, self.directory)
        self.timer = os.timerfd_create(time.CLOCK_MONOTONIC, flags=os.TFD_CLOEXEC | os.TFD_NONBLOCK)
        self.addCleanup(os.close, self.timer)
        os.timerfd_settime_ns(self.timer, initial=RESOURCE_NS, interval=0)
        self.progress = SUBJECT.NamespaceProgress()

    def active(self) -> None:
        if select.select([self.timer], [], [], 0)[0]:
            raise TimeoutError("OWN_RESOURCE_EXPIRED")
        os.fstat(self.directory)

    def snapshot(self) -> dict[str, tuple[int, ...]]:
        result: dict[str, tuple[int, ...]] = SUBJECT.capture(
            self.directory, uid=os.getuid(), gid=os.getgid(), active=self.active
        )
        return result

    def prepare(self, expected: dict[str, tuple[int, ...]], active: Any = None) -> Any:
        return SUBJECT.settle_prior_debt(
            self.directory,
            expected,
            uid=os.getuid(),
            gid=os.getgid(),
            active=self.active if active is None else active,
            progress=self.progress,
        )

    def test_historical_empty_skip_and_actual_current_parent_mutation_requires_sync(self) -> None:
        nonempty = self.root / "b-nonempty"
        nonempty.mkdir()
        (nonempty / "leaf").write_bytes(b"own-data")
        expected = self.snapshot()
        fds_before = actual_fds()
        real_sync, real_rmdir = os.fsync, os.rmdir
        phase = "preparation"
        events: list[tuple[str, str, int]] = []
        empty_inode, nonempty_inode = self.empty.stat().st_ino, nonempty.stat().st_ino
        root_inode = os.fstat(self.directory).st_ino
        invalidation_observed = []

        def sync(descriptor: int) -> None:
            inode = os.fstat(descriptor).st_ino
            real_sync(descriptor)
            events.append((phase, "fsync", inode))

        def rmdir(name: str, *, dir_fd: int | None = None) -> None:
            inode = os.stat(name, dir_fd=dir_fd, follow_symlinks=False).st_ino
            real_rmdir(name, dir_fd=dir_fd)
            events.append((phase, "rmdir", inode))

        with patch.object(os, "fsync", sync), patch.object(os, "rmdir", rmdir):
            prepared = self.prepare(expected)
            self.assertEqual(set(prepared.seals), {"", self.empty.name, nonempty.name})
            self.assertEqual(prepared.seals[self.empty.name], expected[self.empty.name])
            self.assertEqual(self.snapshot(), expected)
            self.assertFalse(self.progress.public()["pending_durability"])
            phase = "namespace2"

            def active() -> None:
                self.active()
                if nonempty.name in self.progress.dirty_parents:
                    invalidation_observed.append(nonempty.name not in prepared.seals)

            RESUME.arm_namespace_timer(self.timer, active)
            removed = SUBJECT.remove_entries(
                self.directory,
                expected,
                uid=os.getuid(),
                gid=os.getgid(),
                active=active,
                progress=self.progress,
                prepared=prepared,
            )
        self.assertEqual(removed, len(expected) - 1)
        self.assertTrue(invalidation_observed and all(invalidation_observed))
        self.assertEqual(
            [e for e in events if e[0] == "namespace2"],
            [
                ("namespace2", "rmdir", empty_inode),
                ("namespace2", "fsync", nonempty_inode),
                ("namespace2", "rmdir", nonempty_inode),
                ("namespace2", "fsync", root_inode),
            ],
        )
        self.assertEqual(len([e for e in events if e[0] == "preparation"]), 3)
        self.assertEqual(os.listdir(self.directory), ["uncertainty.json"])
        self.assertTrue(self.progress.complete)
        self.assertFalse(self.progress.public()["pending_durability"])
        self.assertEqual(actual_fds(), fds_before)

    def test_physical_full9_change_at_final_active_and_real_expiry_refuse(self) -> None:
        expected = self.snapshot()
        prepared = self.prepare(expected)
        changed: list[bool] = []

        def change_at_final_active() -> None:
            self.active()
            # A real boundary fault: same held/named directory, real create/delete
            # changes its full9 metadata after the successful empty seal check.
            caller = sys._getframe(1)  # noqa: SLF001 -- Test-only physical race at the actual active boundary.
            if (
                caller.f_code.co_name == "remove_entries"
                and caller.f_locals.get("parent_name") == self.empty.name
                and not changed
            ):
                before = SUBJECT.identity(self.empty.stat())
                entry = self.empty / "own-race"
                entry.write_bytes(b"own-race")
                entry.unlink()
                after = SUBJECT.identity(self.empty.stat())
                self.assertNotEqual(before, after)
                changed.append(True)

        RESUME.arm_namespace_timer(self.timer, self.active)
        with self.assertRaisesRegex(ValueError, "NAMESPACE_FINAL_DIRECTORY_SEAL_CHANGED"):
            SUBJECT.remove_entries(
                self.directory,
                expected,
                uid=os.getuid(),
                gid=os.getgid(),
                active=change_at_final_active,
                progress=self.progress,
                prepared=prepared,
            )
        self.assertTrue(changed)
        self.assertEqual(self.progress.confirmed_mutations, 0)
        self.assertTrue(self.empty.is_dir())
        self.assertTrue((self.root / "uncertainty.json").is_file())
        # Separately, a genuinely readable expired resource timer must not be
        # renewed into2. No subject deletion or fake clock/profile is used.
        os.timerfd_settime_ns(self.timer, initial=1, interval=0)
        self.assertTrue(select.select([self.timer], [], [], RESOURCE_NS / 1_000_000_000)[0])
        with self.assertRaisesRegex(TimeoutError, "OWN_RESOURCE_EXPIRED"):
            RESUME.arm_namespace_timer(self.timer, self.active)
        self.assertTrue(select.select([self.timer], [], [], 0)[0])
        self.assertTrue((self.root / "uncertainty.json").is_file())

    def test_genuine_preflush_failure_keeps_marker_debt_primary_and_retires_fds(self) -> None:
        expected = self.snapshot()
        wrong = os.open(self.empty, os.O_PATH | os.O_NOFOLLOW | os.O_CLOEXEC)
        self.addCleanup(os.close, wrong)
        fds_before = actual_fds()
        real_sync, real_close = os.fsync, os.close
        errors: list[OSError] = []
        closed = []
        prior = RuntimeError("owned-prior-cause")

        def fail_sync(_descriptor: int) -> None:
            try:
                real_sync(wrong)  # Genuine Linux fsync(O_PATH) -> EBADF.
            except OSError as error:
                errors.append(error)
                error.__cause__ = prior
                raise

        def secondary_close(descriptor: int) -> None:
            real_close(descriptor)
            if errors:
                closed.append(descriptor)
                real_close(descriptor)  # Genuine secondary EBADF after retirement.

        with (
            patch.object(os, "fsync", fail_sync),
            patch.object(os, "close", secondary_close),
            self.assertRaises(OSError) as caught,
        ):
            self.prepare(expected)
        self.assertIs(caught.exception, errors[0])
        self.assertEqual(caught.exception.errno, errno.EBADF)
        group = caught.exception.__cause__
        if not isinstance(group, BaseExceptionGroup):
            self.fail("Primary lost its real retirement cause group")
        self.assertIs(group.exceptions[0], prior)
        self.assertTrue(any(isinstance(e, OSError) for e in group.exceptions[1:]))
        self.assertEqual(len(closed), 1)
        self.assertEqual(actual_fds(), fds_before)
        self.assertEqual(self.snapshot(), expected)
        self.assertEqual(self.progress.confirmed_mutations, 0)
        self.assertTrue(self.progress.public()["pending_durability"])
        self.assertFalse(self.progress.complete)


if __name__ == "__main__":
    unittest.main(verbosity=2)
