"""Own-UID real-FS namespace mechanics; no native Root/profile/effect execution."""

from __future__ import annotations

# ruff: noqa: INP001, S101, PT009, PT027 -- Stdlib unittest mechanics on actual own files/FDs.
import errno
import importlib.util
import os
import select
import tempfile
import time
import unittest
from typing import TYPE_CHECKING, cast

if TYPE_CHECKING:
    from collections.abc import Callable
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "p6_namespace_mechanics", Path(__file__).with_name("namespace_mechanics.py")
)
if spec is None or spec.loader is None:
    raise RuntimeError("Metadata namespace mechanism unavailable")
ns = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ns)


EFFECT_BOUNDARY = 6


class NamespaceMechanics(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory(prefix="p6-namespace-own-")
        self.root = Path(self.temporary.name)
        self.base = self.root / "namespace"
        self.base.mkdir()
        (self.base / "uncertainty.json").write_bytes(b"own mechanical marker; not a native record")
        self.fd = os.open(self.base, ns.DIRECTORY)

    def tearDown(self) -> None:
        os.close(self.fd)
        self.temporary.cleanup()

    def plan(self, active: Callable[[], None] = lambda: None) -> dict[str, tuple[int, ...]]:
        return cast(
            "dict[str, tuple[int, ...]]",
            ns.capture(self.fd, uid=os.geteuid(), gid=os.getegid(), active=active),
        )

    def remove(
        self, plan: dict[str, tuple[int, ...]], active: Callable[[], None] = lambda: None
    ) -> int:
        return cast(
            "int",
            ns.remove_entries(self.fd, plan, uid=os.geteuid(), gid=os.getegid(), active=active),
        )

    def test_owned_tree_removed_marker_retained(self) -> None:
        (self.base / "nested").mkdir()
        (self.base / "nested/file").write_bytes(b"own payload never read by mechanism")
        self.assertEqual(self.remove(self.plan()), 2)
        self.assertEqual(
            os.listdir(self.fd),  # noqa: PTH208 -- Held directory FD, no path traversal.
            ["uncertainty.json"],
        )

    def test_unknown_new_entry_blocks_before_any_delete(self) -> None:
        target = self.base / "keep"
        target.write_bytes(b"keep")
        plan = self.plan()
        (self.base / "foreign-new").write_bytes(b"new")
        with self.assertRaises(ns.NamespaceRefusedError):
            self.remove(plan)
        self.assertTrue(target.exists())
        self.assertTrue((self.base / "uncertainty.json").exists())

    def test_real_hardlink_refused_without_deletion(self) -> None:
        target = self.base / "linked"
        target.write_bytes(b"own")
        os.link(target, self.root / "outside-link")
        with self.assertRaises(ns.NamespaceRefusedError):
            self.plan()
        self.assertTrue(target.exists())

    def test_symlink_is_unlinked_never_followed(self) -> None:
        outside = self.root / "outside"
        outside.write_bytes(b"must remain")
        (self.base / "link").symlink_to(outside)
        self.remove(self.plan())
        self.assertEqual(outside.read_bytes(), b"must remain")
        self.assertFalse((self.base / "link").exists())

    def test_fifo_kind_refused(self) -> None:
        os.mkfifo(self.base / "fifo")
        with self.assertRaises(ns.NamespaceRefusedError):
            self.plan()

    def test_replaced_leaf_refuses_preflight(self) -> None:
        leaf = self.base / "leaf"
        leaf.write_bytes(b"old")
        plan = self.plan()
        leaf.rename(self.root / "moved")
        leaf.write_bytes(b"replacement")
        with self.assertRaises(ns.NamespaceRefusedError):
            self.remove(plan)
        self.assertEqual(leaf.read_bytes(), b"replacement")

    def test_parent_replacement_at_actual_effect_boundary(self) -> None:
        parent = self.base / "folder"
        parent.mkdir()
        (parent / "leaf").write_bytes(b"old")
        plan = self.plan()
        calls = 0

        def active() -> None:
            nonlocal calls
            calls += 1
            if (
                calls == EFFECT_BOUNDARY
            ):  # Whole preflight, then real held parent before first unlink.
                parent.rename(self.root / "moved-parent")
                parent.mkdir()
                (parent / "leaf").write_bytes(b"replacement")

        with self.assertRaises(ns.NamespaceRefusedError):
            self.remove(plan, active)
        self.assertEqual((parent / "leaf").read_bytes(), b"replacement")
        self.assertEqual((self.root / "moved-parent/leaf").read_bytes(), b"old")
        self.assertTrue((self.base / "uncertainty.json").exists())

    def test_expired_actual_timer_blocks_without_mutation(self) -> None:
        (self.base / "keep").write_bytes(b"own")
        plan = self.plan()
        timer = os.timerfd_create(time.CLOCK_MONOTONIC, flags=os.TFD_CLOEXEC | os.TFD_NONBLOCK)
        try:
            os.timerfd_settime_ns(timer, initial=1, interval=0)
            self.assertTrue(select.select([timer], [], [], 30)[0])

            def active() -> None:
                if select.select([timer], [], [], 0)[0]:
                    raise TimeoutError("actual own timer expired")

            with self.assertRaises(TimeoutError):
                self.remove(plan, active)
            self.assertTrue((self.base / "keep").exists())
        finally:
            os.close(timer)

    def test_fd_retirement_preserves_first_and_prior_cause(self) -> None:
        reader, writer = os.pipe()
        bad = os.dup(reader)
        os.close(bad)
        primary, prior = ValueError("initiating"), LookupError("prior")
        primary.__cause__ = prior
        with self.assertRaises(ValueError) as caught:
            ns.close_all((bad, reader, writer), primary)
        self.assertIs(caught.exception, primary)
        self.assertIsInstance(primary.__cause__, BaseExceptionGroup)
        assert isinstance(primary.__cause__, BaseExceptionGroup)
        self.assertTrue(any(error is prior for error in primary.__cause__.exceptions))
        for descriptor in (reader, writer):
            with self.assertRaises(OSError) as closed:
                os.fstat(descriptor)
            self.assertEqual(closed.exception.errno, errno.EBADF)


if __name__ == "__main__":
    unittest.main()
