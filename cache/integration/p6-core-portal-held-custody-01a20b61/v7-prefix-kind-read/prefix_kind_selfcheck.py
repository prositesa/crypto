"""One own-UID Linux metadata/refusal control; never native Root authority."""

from __future__ import annotations

# ruff: noqa: INP001, PT009, PT027 -- Standalone stdlib mechanics control metadata.
import contextlib
import importlib.util
import io
import json
import os
import select
import sys
import tempfile
import time
import unittest
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Iterator

A = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location(
    "prefix_metadata_control_core", A / "native_prefix_retirement.py"
)
if spec is None or spec.loader is None:
    raise RuntimeError("Actual diagnostic core unavailable")
core = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = core
spec.loader.exec_module(core)
FUNCTIONAL_NS = 30_000_000_000


def active(timer: int) -> None:
    if select.select([timer], [], [], 0)[0]:
        raise TimeoutError("Owned control functional wait expired")


@contextlib.contextmanager
def held_prefix(root: Path, expected: tuple[int, ...]) -> Iterator[Any]:
    parent = timer = -1
    subject = None
    primary: BaseException | None = None
    try:
        parent = os.open(root, core.DIR_FLAGS)
        timer = os.timerfd_create(time.CLOCK_MONOTONIC, flags=os.TFD_NONBLOCK | os.TFD_CLOEXEC)
        os.timerfd_settime_ns(timer, initial=FUNCTIONAL_NS, interval=0)
        subject = core.Prefix(
            parent, "sb", expected, frozenset({os.getuid()}), active=partial(active, timer)
        )
        yield subject
    except BaseException as error:  # noqa: BLE001 -- Preserve mechanics failure through independent FD retirement.
        primary = error
    finally:
        errors: list[BaseException] = []
        if subject is not None:
            try:
                subject.close(primary)
            except BaseException as error:  # noqa: BLE001 -- Complete independent held FD retirement.
                if error is not primary:
                    errors.append(error)
        try:
            core.close_owned([timer, parent], None)
        except BaseException as error:  # noqa: BLE001 -- Keep independent close debt under the original failure.
            errors.append(error)
        if primary is not None:
            if errors:
                prior = primary.__cause__
                raise primary from BaseExceptionGroup(
                    "prefix metadata control retirement", ([prior] if prior else []) + errors
                )
            raise primary
        if errors:
            raise BaseExceptionGroup("prefix metadata control retirement", errors)


class PrefixMetadataControl(unittest.TestCase):
    def test_real_bad_entry_metadata_unchanged_refusal_and_no_effect(self) -> None:
        self.assertEqual(sys.platform, "linux")
        for kind in ("hardlink", "symlink"):
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as name:
                root = Path(name)
                prefix = root / "sb"
                prefix.mkdir()
                sentinel = root / "sentinel"
                sentinel.write_bytes(b"owned-control-sentinel\n")
                entry = prefix / "entry"
                if kind == "hardlink":
                    os.link(sentinel, entry)
                else:
                    entry.symlink_to(sentinel)
                named_before = entry.lstat()
                sentinel_before = core.identity(sentinel.stat())
                prefix_before = core.identity(prefix.stat())
                expected_metadata = {
                    "dev": named_before.st_dev,
                    "ino": named_before.st_ino,
                    "mode": named_before.st_mode,
                    "uid": named_before.st_uid,
                    "gid": named_before.st_gid,
                    "nlink": named_before.st_nlink,
                }
                with held_prefix(root, prefix_before) as subject:
                    output = io.StringIO()
                    with (
                        contextlib.redirect_stdout(output),
                        self.assertRaisesRegex(
                            core.RetirementRefusedError, "^PREFIX_KIND_OR_LINKS$"
                        ),
                    ):
                        subject.preflight()
                    rows = [json.loads(line) for line in output.getvalue().splitlines()]
                    self.assertEqual(len(rows), 1)
                    row = rows[0]
                    self.assertEqual(row["phase"], "PREFIX_KIND_OR_LINKS_AT_READ")
                    self.assertTrue(row["observation_only"] is True)
                    self.assertEqual(row["prefix_root"], "/data/sb")
                    self.assertEqual(row["relative_parts"], ["entry"])
                    self.assertEqual(row["stat_at_predicate"], expected_metadata)
                    self.assertTrue(row["recheck_equal"] is True)
                    self.assertIsNone(row["rechecked_stat_if_changed"])
                    self.assertEqual(core.identity(entry.lstat()), core.identity(named_before))
                    self.assertEqual(core.identity(prefix.stat()), prefix_before)
                    self.assertEqual(core.identity(sentinel.stat()), sentinel_before)
                    self.assertEqual(sentinel.read_bytes(), b"owned-control-sentinel\n")
                    self.assertEqual(sorted(child.name for child in prefix.iterdir()), ["entry"])
                    self.assertIsNone(subject.entries)
                    self.assertFalse(subject.removed)


if __name__ == "__main__":
    unittest.main(verbosity=2)
