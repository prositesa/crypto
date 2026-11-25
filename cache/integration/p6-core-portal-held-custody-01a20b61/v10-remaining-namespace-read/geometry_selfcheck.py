"""One own-UID read-only metadata geometry/DATA control; no native Root claim."""

from __future__ import annotations

# ruff: noqa: INP001, PT009, PT027 -- Standalone stdlib mechanics, one declared control.
import hashlib
import importlib.util
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from types import ModuleType

A = Path(__file__).resolve().parent


def load(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location("geometry_control_" + name, A / (name + ".py"))
    if spec is None or spec.loader is None:
        raise RuntimeError("Pinned metadata control dependency unavailable")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


helper = load("native_namespace_geometry")
namespace = load("namespace_mechanics")
core = load("native_prefix_retirement")


class ReadOnlyGeometryControl(unittest.TestCase):
    def test_actual_own_fs_geometry_data_legacy_and_no_mutation(self) -> None:
        self.assertEqual(sys.platform, "linux")
        with tempfile.TemporaryDirectory() as raw:
            parent = Path(raw)
            case = parent / "namespace"
            (case / "private-dir/private-nested").mkdir(parents=True)
            (case / "private-dir/private-leaf").write_bytes(b"opaque fixture")
            (case / "private-dir/private-nested/private-deep").write_bytes(b"opaque deep")
            (case / "private-top").write_bytes(b"opaque top")
            (case / "uncertainty.json").write_bytes(b"opaque marker")
            sentinel = parent / "private-external-target"
            sentinel.write_bytes(b"untouched outside payload")
            (case / "private-symbolic-name").symlink_to(sentinel)
            data_path = parent / "data"
            data_path.mkdir(mode=0o750)
            for name in ("a", "b", "c", "d"):
                (data_path / name).write_bytes(b"opaque legacy")
            descriptors: list[int] = []
            try:
                root = os.open(parent, namespace.DIRECTORY)
                descriptors.append(root)
                held = os.open(case, namespace.DIRECTORY)
                descriptors.append(held)
                data = os.open(data_path, namespace.DIRECTORY)
                descriptors.append(data)

                def active() -> None:
                    os.fstat(held)

                before = namespace.capture(held, uid=os.getuid(), gid=os.getgid(), active=active)
                fd_before = len(list(Path("/proc/self/fd").iterdir()))
                actual = helper.observe_namespace(
                    namespace, held, uid=os.getuid(), gid=os.getgid(), active=active
                )
                self._geometry(actual, before)
                self.assertEqual(
                    namespace.capture(held, uid=os.getuid(), gid=os.getgid(), active=active), before
                )
                self.assertEqual(sentinel.read_bytes(), b"untouched outside payload")
                inventory = core.legacy_inventory(data, {}, active=active)
                basis = {
                    "stat": inventory["stat"],
                    "disposition": "LEGACY",
                    "reader_witness": None,
                    "xattr_names": inventory["xattr_names"],
                    "entry_count": len(inventory["entries"]),
                    "entry_metadata_sha256": hashlib.sha256(
                        core.canonical(inventory["entries"])
                    ).hexdigest(),
                }
                restored = helper.observe_restored_data(core, root, data, basis, active=active)
                self.assertEqual(restored["legacy"]["entry_count"], 4)
                self.assertEqual(
                    restored["legacy"]["entry_metadata_sha256"], basis["entry_metadata_sha256"]
                )
                self.assertEqual(core.legacy_inventory(data, {}, active=active), inventory)
                (data_path / "new-unowned-entry").write_bytes(b"declared external mutation")
                with self.assertRaisesRegex(RuntimeError, "DATA_LEGACY_ENTRIES_CHANGED"):
                    helper.observe_restored_data(core, root, data, basis, active=active)
                self.assertTrue((data_path / "new-unowned-entry").exists())
                limits = helper.observe_limits(active=active)
                self.assertIn("RLIMIT_NOFILE", limits)
                self.assertGreater(limits["fd_counts"]["open_fd_observed_count"], 0)
                self.assertEqual(len(list(Path("/proc/self/fd").iterdir())), fd_before)
            finally:
                namespace.close_all(tuple(reversed(descriptors)), sys.exception())

    def _geometry(self, actual: dict[str, Any], before: dict[str, tuple[int, ...]]) -> None:
        names = sorted(before)
        ids = {name: index for index, name in enumerate(names, start=1)}
        self.assertEqual(actual["entry_count"], len(before))
        self.assertEqual(actual["entry_count"], 7)
        self.assertEqual(
            actual["snapshot_metadata_sha256"],
            hashlib.sha256(
                helper.canonical([[name, list(before[name])] for name in names])
            ).hexdigest(),
        )
        self.assertEqual(
            actual["original_sorted_removal_sequence_excluding_marker"],
            [
                ids[name]
                for name in sorted(before, key=lambda name: (-name.count("/"), name))
                if name != "uncertainty.json"
            ],
        )
        self.assertEqual(sorted(width for _, width in actual["directory_direct_widths"]), [1, 2, 4])
        self.assertEqual(actual["depth_histogram"], [[1, 4], [2, 2], [3, 1]])
        self.assertEqual(actual["kind_counts"], [[0, 2], [1, 4], [2, 1]])
        self.assertTrue(actual["marker_present"])
        self.assertNotIn("private-", json.dumps(actual))


if __name__ == "__main__":
    unittest.main(verbosity=2)
