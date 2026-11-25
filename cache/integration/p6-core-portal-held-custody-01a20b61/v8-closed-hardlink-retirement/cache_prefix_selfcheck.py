"""One real own-UID CACHE Prefix lifecycle control, never native Root custody."""

from __future__ import annotations

# ruff: noqa: INP001, PT009, PT027 -- Standalone stdlib mechanics at the actual CACHE adapter.
import contextlib
import importlib.util
import os
import sys
import tempfile
import unittest
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Iterator

A = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location(
    "closed_prefix_actual_cache_core", A / "native_prefix_retirement.py"
)
if spec is None or spec.loader is None:
    raise RuntimeError("Pinned CACHE core unavailable")
core = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = core
spec.loader.exec_module(core)


@contextlib.contextmanager
def held_prefix(parent_path: Path, prefix_path: Path) -> Iterator[Any]:
    parent = os.open(parent_path, core.DIR_FLAGS)
    subject = None
    try:

        def active() -> None:
            os.fstat(parent)

        subject = core.Prefix(
            parent,
            prefix_path.name,
            core.identity(prefix_path.stat()),
            frozenset({os.getuid()}),
            active=active,
        )
        try:
            yield subject
        except BaseException as primary:
            subject.close(primary)
            raise
        else:
            subject.close()
    finally:
        core.close_owned([parent], sys.exception())


class CachePrefixAdapterControl(unittest.TestCase):
    def test_preflight_repreflight_retire_close_internal_and_external_aliases(self) -> None:
        self.assertEqual(sys.platform, "linux")
        for external in (False, True):
            with self.subTest(external=external), tempfile.TemporaryDirectory() as raw:
                parent = Path(raw)
                prefix = parent / "born"
                (prefix / "nested").mkdir(parents=True)
                first, second = prefix / "a", prefix / "nested/b"
                first.write_bytes(b"opaque own fixture")
                first.chmod(0o600)
                os.link(first, second)
                ordinary = prefix / "000-ordinary"
                ordinary.write_bytes(b"must survive refused full preflight")
                if external:
                    os.link(first, parent / "outside")
                before = {item: core.identity(item.lstat()) for item in (first, second, ordinary)}
                fd_before = len(list(Path("/proc/self/fd").iterdir()))
                with held_prefix(parent, prefix) as subject:
                    if external:
                        with self.assertRaisesRegex(RuntimeError, "LINKS_NOT_CLOSED_INSIDE_PREFIX"):
                            subject.preflight()
                        self.assertEqual(
                            {item: core.identity(item.lstat()) for item in before}, before
                        )
                        self.assertEqual(
                            ordinary.read_bytes(), b"must survive refused full preflight"
                        )
                        self.assertFalse(subject.removed)
                    else:
                        report = subject.preflight()
                        self.assertEqual(report["entries"], 4)
                        retired = subject.retire()
                        self.assertTrue(retired["removed"])
                        self.assertFalse(prefix.exists())
                        self.assertTrue(subject.removed)
                self.assertEqual(len(list(Path("/proc/self/fd").iterdir())), fd_before)
                if external:
                    self.assertEqual((parent / "outside").stat().st_nlink, 3)


if __name__ == "__main__":
    unittest.main(verbosity=2)
