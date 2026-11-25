# ruff: noqa: INP001, PT009, PT027, T201 -- Standalone stdlib unittest workflow controls emit one public JSON result.
"""Real ordinary-UID tempfile/FD controls; never call FixedResources/native profile."""

from __future__ import annotations

import errno
import hashlib
import json
import os
import select
import socket
import stat
import sys
import tempfile
import time
import unittest
from pathlib import Path
from typing import TYPE_CHECKING, cast
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import native_prefix_retirement as core

if TYPE_CHECKING:
    from collections.abc import Mapping

FUNCTIONAL_WAIT_S = 30.0  # Same frozen FUNCTIONAL_JOURNAL_WAIT_MS / 1000 observer.
EXPIRY_OBSERVATION = 4


class CoreMechanics(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory(prefix="p6-prefix-mechanics-")
        self.root = Path(self.temporary.name)
        self.addCleanup(self.temporary.cleanup)
        self.parent = os.open(self.root, core.DIR_FLAGS)
        self.addCleanup(os.close, self.parent)

    def prefix(self, name: str = "case") -> tuple[Path, core.Prefix]:
        path = self.root / name
        path.mkdir(mode=0o700)
        info = path.stat()
        value = core.Prefix(
            self.parent, name, core.identity(info), frozenset({os.geteuid()}), active=lambda: None
        )
        self.addCleanup(value.close)
        return path, value

    def legacy(self) -> tuple[Path, int, core.DataBefore]:
        path = self.root / "data"
        path.mkdir(mode=0o750)
        path.chmod(0o750)
        (path / "untouched-private-DATA").write_bytes(
            b"declared private DATA; never opened by core"
        )
        (path / "untouched-private-DATA").chmod(0o600)
        (path / "existing-directory").mkdir(mode=0o700)
        fd = os.open(path, core.DIR_FLAGS)
        self.addCleanup(os.close, fd)
        info = os.fstat(fd)
        snapshot = core.legacy_inventory(fd, {})
        basis = core.DataBefore(
            info.st_dev,
            info.st_ino,
            info.st_uid,
            info.st_gid,
            info.st_mode,
            len(cast("list[object]", snapshot["entries"])),
            hashlib.sha256(core.canonical(snapshot["entries"])).hexdigest(),
            (),
        )
        return path, fd, basis

    def assert_closed(self, fd: int) -> None:
        with self.assertRaises(OSError) as failure:
            os.fstat(fd)
        self.assertEqual(failure.exception.errno, errno.EBADF)

    def test_nested_regular_socket_retirement_preserves_unowned_sibling(self) -> None:
        path, prefix = self.prefix()
        outside = self.root / "existing-unowned-DATA"
        outside.write_bytes(b"preserved external DATA")
        (path / "nested").mkdir()
        (path / "nested/private.pem").write_bytes(b"synthetic secret bytes must not be read")
        endpoint = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        endpoint.bind(str(path / "local.sock"))
        endpoint.close()
        real_open = os.open

        def directories_only(
            name: str | os.PathLike[str],
            flags: int,
            mode: int = 0o777,
            *,
            dir_fd: int | None = None,
        ) -> int:
            self.assertTrue(flags & os.O_DIRECTORY)
            self.assertTrue(flags & os.O_NOFOLLOW)
            return real_open(name, flags, mode, dir_fd=dir_fd)

        with (
            patch.object(os, "open", directories_only),
            patch.object(os, "read", side_effect=AssertionError("payload read")),
            patch.object(os, "readlink", side_effect=AssertionError("symlink target read")),
            patch.object(os, "fchown", side_effect=AssertionError("descendant chown")),
            patch.object(os, "fchmod", side_effect=AssertionError("descendant chmod")),
        ):
            report = prefix.preflight()
            self.assertEqual(report["entries"], 3)
            self.assertTrue(prefix.retire()["removed"])
        self.assertFalse(path.exists())
        self.assertEqual(outside.read_bytes(), b"preserved external DATA")
        self.assertTrue(stat.S_ISDIR(os.fstat(self.parent).st_mode))

    def test_symlink_refuses_without_following_or_deleting_any_entry(self) -> None:
        path, prefix = self.prefix()
        outside = self.root / "unowned"
        outside.write_bytes(b"unchanged")
        (path / "a-file").write_bytes(b"keep")
        (path / "z-link").symlink_to(outside)
        with self.assertRaisesRegex(core.RetirementRefusedError, "PREFIX_KIND_OR_LINKS"):
            prefix.preflight()
        self.assertEqual((path / "a-file").read_bytes(), b"keep")
        self.assertTrue((path / "z-link").is_symlink())
        self.assertEqual(outside.read_bytes(), b"unchanged")

    def test_second_hardlink_refuses_before_removal(self) -> None:
        path, prefix = self.prefix()
        first = path / "file"
        first.write_bytes(b"retain both links")
        os.link(first, self.root / "second-link")
        with self.assertRaisesRegex(core.RetirementRefusedError, "PREFIX_KIND_OR_LINKS"):
            prefix.preflight()
        self.assertEqual(first.stat().st_nlink, 2)

    def test_fifo_refuses_without_opening_or_blocking(self) -> None:
        path, prefix = self.prefix()
        os.mkfifo(path / "fifo", 0o600)
        with self.assertRaisesRegex(core.RetirementRefusedError, "PREFIX_KIND_OR_LINKS"):
            prefix.preflight()
        self.assertTrue(stat.S_ISFIFO((path / "fifo").lstat().st_mode))

    def test_real_uid_not_in_allowed_set_refuses(self) -> None:
        path = self.root / "case"
        path.mkdir()
        (path / "file").write_bytes(b"keep")
        prefix = core.Prefix(
            self.parent,
            path.name,
            core.identity(path.stat()),
            frozenset({os.geteuid() + 1}),
            active=lambda: None,
        )
        self.addCleanup(prefix.close)
        with self.assertRaisesRegex(core.RetirementRefusedError, "PREFIX_DEVICE_OR_UID"):
            prefix.preflight()
        self.assertTrue((path / "file").exists())

    def test_wrong_recorded_device_refuses_before_opening_tree(self) -> None:
        path = self.root / "case"
        path.mkdir()
        original = core.identity(path.stat())
        wrong = (original[0] + 1, *original[1:])
        with self.assertRaisesRegex(core.RetirementRefusedError, "PREFIX_BIRTH_CHANGED"):
            core.Prefix(
                self.parent, path.name, wrong, frozenset({os.geteuid()}), active=lambda: None
            )
        self.assertTrue(path.exists())

    def test_named_root_replacement_refuses_both_trees(self) -> None:
        path, prefix = self.prefix()
        (path / "held-file").write_bytes(b"held")
        parked = self.root / "parked-original"
        path.rename(parked)
        path.mkdir()
        (path / "foreign-file").write_bytes(b"foreign")
        with self.assertRaisesRegex(core.RetirementRefusedError, "PREFIX_ROOT_CHANGED"):
            prefix.preflight()
        self.assertEqual((parked / "held-file").read_bytes(), b"held")
        self.assertEqual((path / "foreign-file").read_bytes(), b"foreign")

    def test_added_entry_does_not_get_adopted_after_failed_recheck(self) -> None:
        path, prefix = self.prefix()
        (path / "initial").write_bytes(b"initial")
        prefix.preflight()
        previous = prefix.entries
        (path / "unexpected").write_bytes(b"new")
        for _ in range(2):
            with self.assertRaisesRegex(core.RetirementRefusedError, "PREFIX_PLAN_CHANGED"):
                prefix.retire()
            self.assertEqual(prefix.entries, previous)
            self.assertEqual(
                sorted(item.name for item in path.iterdir()), ["initial", "unexpected"]
            )

    def test_changed_file_metadata_refuses_without_payload_read(self) -> None:
        path, prefix = self.prefix()
        item = path / "file"
        item.write_bytes(b"old")
        prefix.preflight()
        item.write_bytes(b"changed-size")
        with self.assertRaisesRegex(core.RetirementRefusedError, "PREFIX_PLAN_CHANGED"):
            prefix.retire()
        self.assertEqual(item.read_bytes(), b"changed-size")

    def test_legacy_inventory_never_traverses_unowned_entries(self) -> None:
        path, fd, basis = self.legacy()
        hidden = path / "existing-directory/never-opened"
        hidden.write_bytes(b"synthetic private existing data")
        with (
            patch.object(os, "open", side_effect=AssertionError("legacy open")),
            patch.object(os, "read", side_effect=AssertionError("legacy read")),
        ):
            report = core.recheck_legacy(fd, basis, {})
        self.assertEqual(report["entry_count"], 2)
        self.assertEqual(hidden.read_bytes(), b"synthetic private existing data")

    def test_same_fd_data_restore_preserves_legacy_payloads_and_inode(self) -> None:
        path, fd, basis = self.legacy()
        os.fchmod(fd, 0o755)

        def check_named() -> None:
            self.assertEqual(core.short_identity(os.fstat(fd)), core.short_identity(path.stat()))
            self.assertEqual((os.fstat(fd).st_dev, os.fstat(fd).st_ino), (basis.dev, basis.ino))

        with patch.object(os, "utime", side_effect=AssertionError("ctime massage")):
            report = core.restore_data_fd(fd, basis, check_named=check_named)
        self.assertEqual((report["dev"], report["ino"]), (basis.dev, basis.ino))
        self.assertEqual(
            (report["uid"], report["gid"], report["mode"]),
            (os.geteuid(), os.getegid(), stat.S_IFDIR | 0o750),
        )
        self.assertEqual(
            (path / "untouched-private-DATA").read_bytes(),
            b"declared private DATA; never opened by core",
        )

    def test_legacy_metadata_change_refuses_before_restore_effect(self) -> None:
        path, fd, basis = self.legacy()
        os.fchmod(fd, 0o755)
        (path / "untouched-private-DATA").chmod(0o644)
        with self.assertRaisesRegex(core.RetirementRefusedError, "DATA_LEGACY_ENTRIES_CHANGED"):
            core.restore_data_fd(fd, basis, check_named=lambda: None)
        self.assertEqual(stat.S_IMODE(os.fstat(fd).st_mode), 0o755)

    def test_named_data_replacement_prevents_held_inode_mutation(self) -> None:
        path, fd, basis = self.legacy()
        os.fchmod(fd, 0o755)
        path.rename(self.root / "parked-data")
        path.mkdir()

        def check_named() -> None:
            core.require(
                core.short_identity(os.fstat(fd)) == core.short_identity(path.stat()),
                "TEST_NAMED_DATA_CHANGED",
            )

        with self.assertRaisesRegex(core.RetirementRefusedError, "TEST_NAMED_DATA_CHANGED"):
            core.restore_data_fd(fd, basis, check_named=check_named)
        self.assertEqual(stat.S_IMODE(os.fstat(fd).st_mode), 0o755)

    def test_partial_restore_error_stays_visible_without_reset(self) -> None:
        _path, fd, basis = self.legacy()
        os.fchmod(fd, 0o755)
        failure = OSError(errno.EIO, "declared chown failure before syscall")
        with (
            patch.object(os, "fchown", side_effect=failure),
            self.assertRaises(OSError) as observed,
        ):
            core.restore_data_fd(fd, basis, check_named=lambda: None)
        self.assertIs(observed.exception, failure)
        self.assertEqual(stat.S_IMODE(os.fstat(fd).st_mode), 0o750)
        self.assertEqual((os.fstat(fd).st_uid, os.fstat(fd).st_gid), (os.geteuid(), os.getegid()))

    def test_excluded_owned_name_cannot_hide_replaced_inode(self) -> None:
        path, fd, basis = self.legacy()
        own = path / "portal"
        own.mkdir()
        expected = own.stat().st_dev, own.stat().st_ino
        core.recheck_legacy(fd, basis, {"portal": expected})
        own.rename(path / "parked-owned")
        own.mkdir()
        with self.assertRaisesRegex(core.RetirementRefusedError, "DATA_OWN_PREFIX_REPLACED"):
            core.recheck_legacy(fd, basis, {"portal": expected})

    def test_independent_real_fd_closes_keep_primary_and_existing_cause(self) -> None:
        reader, writer = os.pipe2(os.O_CLOEXEC)
        real_close = os.close
        attempted: list[int] = []
        primary = ValueError("initiating control failure")
        previous = OSError(errno.EBUSY, "existing cause")
        primary.__cause__ = previous

        def observed_close(fd: int) -> None:
            attempted.append(fd)
            real_close(fd)
            if fd == writer:
                raise OSError(errno.EIO, "declared error after real close")

        descriptors = [reader, writer]
        with (
            patch.object(os, "close", observed_close),
            self.assertRaises(ValueError) as failure,
        ):
            core.close_owned(descriptors, primary)
        self.assertIs(failure.exception, primary)
        self.assertIs(primary.__cause__, previous)
        self.assertEqual(attempted, [writer, reader])
        self.assertEqual(descriptors, [])
        self.assert_closed(reader)
        self.assert_closed(writer)
        self.assertEqual(len(vars(primary)["prefix_descriptor_errors"]), 1)

    def _parent_move_control(self, *, directory: bool) -> None:
        path, prefix = self.prefix()
        branch = path / "branch"
        branch.mkdir()
        leaf = branch / "leaf"
        if directory:
            leaf.mkdir()
        else:
            leaf.write_bytes(b"held file outside path after declared rename")
        prefix.preflight()
        original_parent = prefix._parent  # noqa: SLF001 -- Actual owned-FD boundary for the declared real rename fault.
        parked = self.root / "parked-original-parent"
        moved = False

        def open_then_move(
            parts: tuple[str, ...], index: Mapping[tuple[str, ...], core.Identity]
        ) -> core.ParentLease:
            nonlocal moved
            lease = original_parent(parts, index)
            if parts and not moved:
                moved = True
                branch.rename(parked)
                branch.mkdir()
                (branch / "foreign").write_bytes(b"foreign replacement must survive")
            return lease

        with (
            patch.object(prefix, "_parent", open_then_move),
            self.assertRaisesRegex(core.RetirementRefusedError, "PREFIX_ANCESTOR_EDGE_CHANGED"),
        ):
            prefix.retire()
        self.assertTrue(moved)
        self.assertTrue((parked / "leaf").exists())
        self.assertEqual((branch / "foreign").read_bytes(), b"foreign replacement must survive")
        if not directory:
            self.assertEqual(
                (parked / "leaf").read_bytes(), b"held file outside path after declared rename"
            )

    def test_parent_renamed_after_fd_open_refuses_file_unlink(self) -> None:
        self._parent_move_control(directory=False)

    def test_parent_renamed_after_fd_open_refuses_directory_rmdir(self) -> None:
        self._parent_move_control(directory=True)

    def test_actual_timer_expiring_in_per_entry_preflight_prevents_mutation(self) -> None:
        path = self.root / "case"
        path.mkdir()
        (path / "file").write_bytes(b"unchanged under expired actual timer")
        timer = os.timerfd_create(time.CLOCK_MONOTONIC, flags=os.TFD_CLOEXEC | os.TFD_NONBLOCK)
        self.addCleanup(os.close, timer)
        observations = 0

        def active() -> None:
            nonlocal observations
            observations += 1
            # Constructor/check/walk are admitted; expiry occurs at the first
            # entry boundary. This is a real timerfd, not a replaced clock.
            if observations == EXPIRY_OBSERVATION:
                os.timerfd_settime_ns(timer, initial=1, interval=0)
                self.assertTrue(select.select([timer], [], [], FUNCTIONAL_WAIT_S)[0])
            core.require(not select.select([timer], [], [], 0)[0], "ACTUAL_TIMER_EXPIRED")

        prefix = core.Prefix(
            self.parent,
            path.name,
            core.identity(path.stat()),
            frozenset({os.geteuid()}),
            active=active,
        )
        self.addCleanup(prefix.close)
        with self.assertRaisesRegex(core.RetirementRefusedError, "ACTUAL_TIMER_EXPIRED"):
            prefix.preflight()
        self.assertEqual(observations, EXPIRY_OBSERVATION)
        self.assertIsNone(prefix.entries)
        self.assertEqual((path / "file").read_bytes(), b"unchanged under expired actual timer")


if __name__ == "__main__":
    if sys.platform != "linux":
        raise SystemExit("LINUX_MECHANICS_ONLY")
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(CoreMechanics)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    print(
        json.dumps(
            {
                "scope": "ACTUAL_OWN_UID_FILESYSTEM_MECHANICS_NOT_NATIVE_AUTHORITY",
                "actual_uid": os.geteuid(),
                "tests": result.testsRun,
                "failed": len(result.failures),
                "errors": len(result.errors),
                "product_imports_or_fixed_resource_profile_or_SSH": False,
            }
        )
    )
    raise SystemExit(0 if result.wasSuccessful() else 1)
