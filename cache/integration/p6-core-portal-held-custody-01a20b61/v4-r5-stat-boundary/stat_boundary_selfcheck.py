"""One real own-UID stat/JSON boundary control; no native Root/profile capture."""

from __future__ import annotations

# ruff: noqa: INP001, PT009, PT027, T201 -- Standalone unittest of the actual producer boundary.
import hashlib
import importlib.util
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from types import ModuleType

A = Path(__file__).resolve().parent
STAT_WIDTH = 9
READ_ONLY_MODE = 0o444
FIELDS = frozenset({"value"})


def load(path: Path, name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError("Actual stat boundary subject unavailable")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


probe = load(A / "native_readonly_probe.py", "stat_boundary_actual_probe")
subject = load(A / "native_disposition.py", "stat_boundary_actual_subject")


def write_new(path: Path, raw: bytes, mode: int) -> None:
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_CLOEXEC, 0o600)
    try:
        if os.write(descriptor, raw) != len(raw):
            raise OSError("Own public fixture write incomplete")
        os.fchmod(descriptor, mode)
        os.fsync(descriptor)
    finally:
        probe.close_all((descriptor,), sys.exception())


def overwrite(path: Path, raw: bytes) -> None:
    descriptor = os.open(path, os.O_WRONLY | os.O_TRUNC | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        if os.write(descriptor, raw) != len(raw):
            raise OSError("Own public fixture overwrite incomplete")
        os.fsync(descriptor)
    finally:
        probe.close_all((descriptor,), sys.exception())


def descriptor_count() -> int:
    return len(os.listdir("/proc/self/fd"))  # noqa: PTH208 -- Numeric own-FD names only, never link targets or file payload.


def check_mode(test: unittest.TestCase, root: Path, mode: int) -> None:
    directory = root / f"mode-{mode:o}"
    directory.mkdir(mode=0o700)
    path = directory / "own-public.json"
    original = probe.canonical({"value": 1})
    write_new(path, original, mode)
    held = os.open(directory, probe.DIRECTORY)
    try:
        count = descriptor_count()
        record = probe.read_record(held, path.name, FIELDS, uid=os.getuid(), mode=mode)
        leaf = probe.stat_leaf(str(path))
        expected_record = json.loads(probe.canonical(record))
        expected_leaf = json.loads(probe.canonical(leaf))
        test.assertIsInstance(record["stat"], tuple)
        test.assertIsInstance(expected_record["stat"], list)
        test.assertEqual(len(record["stat"]), STAT_WIDTH)
        # Faithful old failure: same nine values compare unequal across tuple/list.
        test.assertNotEqual(record["stat"], expected_record["stat"])
        test.assertNotEqual(leaf["stat"][:5], expected_leaf["stat"][:5])
        test.assertEqual(subject.stat_tuple(record["stat"]), record["stat"])
        test.assertEqual(subject.stat_tuple(expected_record["stat"]), record["stat"])
        test.assertEqual(
            subject.stat_tuple(leaf["stat"])[:5], subject.stat_tuple(expected_leaf["stat"])[:5]
        )
        test.assertEqual(record["sha256"], hashlib.sha256(path.read_bytes()).hexdigest())
        test.assertEqual(descriptor_count(), count)

        path.chmod(0o400 if mode == READ_ONLY_MODE else 0o640)
        with test.assertRaisesRegex(ValueError, "RECORD_CUSTODY"):
            probe.read_record(held, path.name, FIELDS, uid=os.getuid(), mode=mode)
        changed_mode = probe.stat_leaf(str(path))
        test.assertNotEqual(
            subject.stat_tuple(changed_mode["stat"]), subject.stat_tuple(record["stat"])
        )
        test.assertNotEqual(
            subject.stat_tuple(changed_mode["stat"])[:5], subject.stat_tuple(leaf["stat"])[:5]
        )

        # Fresh writable baseline, then a real same-inode content change; no clock massage.
        path.chmod(0o600)
        before_content = probe.read_record(held, path.name, FIELDS, uid=os.getuid(), mode=0o600)
        changed_payload = probe.canonical({"value": 2})
        overwrite(path, changed_payload)
        after_content = probe.read_record(held, path.name, FIELDS, uid=os.getuid(), mode=0o600)
        test.assertEqual(
            subject.stat_tuple(before_content["stat"])[:5],
            subject.stat_tuple(after_content["stat"])[:5],
        )
        test.assertNotEqual(before_content["sha256"], after_content["sha256"])
        test.assertEqual(after_content["sha256"], hashlib.sha256(path.read_bytes()).hexdigest())

        # Keep the old inode linked while replacing the name, preventing inode reuse.
        path.rename(directory / "prior-public.json")
        write_new(path, changed_payload, 0o600)
        replacement = probe.read_record(held, path.name, FIELDS, uid=os.getuid(), mode=0o600)
        replacement_leaf = probe.stat_leaf(str(path))
        test.assertEqual(replacement["sha256"], after_content["sha256"])
        test.assertNotEqual(
            subject.stat_tuple(replacement["stat"]), subject.stat_tuple(after_content["stat"])
        )
        test.assertNotEqual(
            subject.stat_tuple(replacement_leaf["stat"])[:5],
            subject.stat_tuple(after_content["stat"])[:5],
        )
        test.assertEqual(descriptor_count(), count)
    finally:
        probe.close_all((held,), sys.exception())


class StatJSONBoundaryControl(unittest.TestCase):
    def test_actual_tuple_json_list_preserves_all_guards(self) -> None:
        with tempfile.TemporaryDirectory(prefix="p6-stat-boundary-") as directory:
            for mode in (READ_ONLY_MODE, 0o600):
                with self.subTest(mode=oct(mode)):
                    check_mode(self, Path(directory), mode)


if __name__ == "__main__":
    print(
        json.dumps(
            {
                "actual_uid": os.getuid(),
                "actual_gid": os.getgid(),
                "scope": "One actual stat/JSON boundary with real mode/content/inode changes",
                "native_Root_profile_capture_or_process5665_cause_claim": False,
            }
        ),
        flush=True,
    )
    unittest.main(verbosity=2)
