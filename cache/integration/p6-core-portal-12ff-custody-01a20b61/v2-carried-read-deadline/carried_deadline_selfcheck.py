"""One real Linux timer/pipe causal control; no native profile or Root claim."""

from __future__ import annotations

# ruff: noqa: INP001, T201, PT009, PT027 -- Direct stdlib own-FD Linux mechanism control.
import importlib.util
import json
import os
import select
import sys
import time
import unittest
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from types import ModuleType

A = Path(__file__).resolve().parent


def load_probe() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "p6_carried_timer_probe", A / "native_readonly_probe.py"
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("Exact timer subject unavailable")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


class CarriedDeadlineControl(unittest.TestCase):
    def test_expired_parent_prevents_child_read_without_rearm(self) -> None:
        wait_spec = importlib.util.spec_from_file_location(
            "p6_actual_functional_wait", "/src/tests/support/journal_wait.py"
        )
        if wait_spec is None or wait_spec.loader is None:
            raise RuntimeError("Original functional wait unavailable")
        wait_module = importlib.util.module_from_spec(wait_spec)
        wait_spec.loader.exec_module(wait_module)
        wait_ms = wait_module.FUNCTIONAL_JOURNAL_WAIT_MS

        probe = load_probe()
        opened: list[int] = []
        try:
            parent = os.timerfd_create(time.CLOCK_MONOTONIC, flags=os.TFD_CLOEXEC | os.TFD_NONBLOCK)
            opened.append(parent)
            os.timerfd_settime_ns(parent, initial=2_000_000_000, interval=0)
            # Genuine same FD while live; the inner borrower must not close or reset it.
            before = os.timerfd_gettime_ns(parent)
            borrowed = probe.begin_capture_timer(parent)
            after = os.timerfd_gettime_ns(parent)
            self.assertEqual(borrowed, parent)
            self.assertLessEqual(after[0], before[0])
            parent_identity = os.fstat(parent)
            readable, writable = os.pipe2(os.O_CLOEXEC | os.O_NONBLOCK)
            opened.extend((readable, writable))
            os.write(writable, b"R")
            self.assertEqual(
                select.select([parent], [], [], wait_ms / 1000)[0],
                [parent],
            )
            # Old composition: fresh child2s after the parent naturally expired.
            child = probe.begin_capture_timer()
            try:
                probe.active(child)
                old_read = os.read(readable, 1)
            finally:
                probe.close_all((child,), sys.exception())
            self.assertEqual(old_read, b"R")
            self.assertEqual(select.select([parent], [], [], 0)[0], [parent])
            # Corrected composition: the actual carried FD refuses before continued read.
            os.write(writable, b"N")
            continued_read = False
            with self.assertRaises(probe.ObservationRefusedError):
                borrowed = probe.begin_capture_timer(parent)
                probe.active(borrowed)
                os.read(readable, 1)
                continued_read = True
            self.assertFalse(continued_read)
            self.assertEqual(select.select([readable], [], [], 0)[0], [readable])
            self.assertEqual(os.timerfd_gettime_ns(parent), (0, 0))
            self.assertEqual(os.fstat(parent), parent_identity)
            print(
                json.dumps(
                    {
                        "old_fresh_child_read_after_parent_expiry": True,
                        "carried_parent_refused_before_child_read": True,
                        "parent_FD_still_open_expired_not_rearmed": True,
                        "standalone_default_original2s": True,
                        "scope": "OWN_UID_TIMER_PIPE_MECHANICS_NOT_CAPTURE_OR_ROOT_PROFILE",
                    }
                ),
                flush=True,
            )
        finally:
            probe.close_all(tuple(reversed(opened)), sys.exception())


if __name__ == "__main__":
    unittest.main()
