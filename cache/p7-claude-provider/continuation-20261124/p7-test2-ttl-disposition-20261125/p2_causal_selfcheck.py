"""Actual own timerfd/closed-pipe before-after controls; no native profile/effects."""

from __future__ import annotations

# ruff: noqa: INP001, PT009 -- Stdlib causal controls over own FDs and fixed coordinator paths.
import importlib.util
import io
import json
import os
import select
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import TYPE_CHECKING, Any
from unittest.mock import patch

if TYPE_CHECKING:
    from collections.abc import Callable

FUNCTIONAL_WAIT_SECONDS = 30
EXPIRED_CONTROL_NS = 1
REFUSED_EXIT = 3
TRANSITION_CAPTURE = 2


def load(path: Path, name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError("Fixed local causal source unavailable")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


class OwnedBoundaryReachedError(RuntimeError):
    """Only an owned control leaf was removed; stop before any final native path."""


class ClosedReaderStream(io.TextIOBase):
    """Every write uses the actual own pipe with its read end already closed."""

    def __init__(self, descriptor: int) -> None:
        super().__init__()
        self.descriptor = descriptor

    def write(self, text: str) -> int:
        return os.write(self.descriptor, text.encode("utf-8"))

    def flush(self) -> None:
        pass


def transition(module: ModuleType) -> dict[str, Any]:
    """Execute original coordinator transition against only own FDs/callbacks."""
    with tempfile.TemporaryDirectory(prefix="p7-p2-transition-own-") as temporary:
        root = Path(temporary)
        leaf = root / "own-leaf"
        leaf.write_bytes(b"own control bytes")
        directory = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
        timer = os.timerfd_create(time.CLOCK_MONOTONIC, flags=os.TFD_CLOEXEC | os.TFD_NONBLOCK)
        try:
            # This is the original SAME descriptor; no select/timer/clock is mocked.
            os.timerfd_settime_ns(timer, initial=module.RESOURCE_NS, interval=0)
            captures = 0

            def capture(
                _directory: int, *, uid: int, gid: int, active: Callable[[], None]
            ) -> dict[str, tuple[int, ...]]:
                del uid, gid
                active()
                nonlocal captures
                captures += 1
                if captures == TRANSITION_CAPTURE:
                    # Inject real expiry after the capture callback's last possible active().
                    os.timerfd_settime_ns(timer, initial=EXPIRED_CONTROL_NS, interval=0)
                    if not select.select([timer], [], [], FUNCTIONAL_WAIT_SECONDS)[0]:
                        raise TimeoutError("own expiry event not observed")
                return {}

            def remove(
                _directory: int, _plan: object, *, uid: int, gid: int, active: Callable[[], None]
            ) -> int:
                del uid, gid
                active()
                os.unlink("own-leaf", dir_fd=directory)
                raise OwnedBoundaryReachedError

            owner = module.FixedDisposition(
                None,
                SimpleNamespace(capture=capture, remove_entries=remove),
                {
                    "run": module.RUN,
                    "dev": module.DEV,
                    "ino": module.INO,
                    "source_head": module.HEAD,
                    "target": "test2",
                },
            )
            # Explicit UNIT adapters; native open/guards/capture are NEVER invoked.
            owner.open = lambda: None
            owner.guard = lambda: None
            owner.association = lambda: None
            owner.base = directory
            owner.timer = timer
            kind = "NO_REFUSAL"
            reason = None
            with redirect_stdout(io.StringIO()):
                try:
                    owner.execute()
                except OwnedBoundaryReachedError:
                    kind = "OWN_EFFECT_BOUNDARY_REACHED"
                except module.DispositionRefusedError as error:
                    kind = "DispositionRefusedError"
                    reason = error.facts["reason"]
            return {
                "outcome": kind,
                "reason": reason,
                "capture_calls": captures,
                "own_leaf_present": leaf.exists(),
                "same_timer_expiry_still_readable": bool(select.select([timer], [], [], 0)[0]),
                "timer_remaining_ns": os.timerfd_gettime_ns(timer)[0],
                "native_open_or_guard_or_incident_effect": False,
                "fault": (
                    "OWN_REAL_SAME_TIMERFD_EXPIRED_AFTER_SECOND_CAPTURE_NOT_30S_WALL_MEASUREMENT"
                ),
            }
        finally:
            os.close(timer)
            os.close(directory)


def refusal_output(module: ModuleType) -> dict[str, Any]:
    primary = module.DispositionRefusedError("UNIT_INITIATING_REFUSAL")
    prior = ValueError("UNIT_PRIOR_CAUSE")
    primary.__cause__ = prior
    retired: list[BaseException | None] = []

    class RefusingOwner:
        phase = "UNIT_NO_INCIDENT_EFFECT"
        namespace_removed = False

        def execute(self) -> None:
            raise primary

        def retain_marker(self) -> str:
            return "UNIT_NO_NATIVE_MARKER"

        def close(self, error: BaseException | None) -> None:
            retired.append(error)

    reader, writer = os.pipe()
    os.close(reader)
    stream = ClosedReaderStream(writer)
    escaped: BaseException | None = None
    code = None
    try:
        with (
            patch.object(module, "FixedDisposition", return_value=RefusingOwner()),
            redirect_stdout(stream),
        ):
            try:
                code = module.run(None, None, {})
            except BrokenPipeError as error:
                escaped = error
    finally:
        stream.close()
        os.close(writer)
    cause = primary.__cause__
    return {
        "exit": code,
        "escaped_type": type(escaped).__name__ if escaped else None,
        "same_primary_received_by_close": retired == [primary],
        "primary_reason": primary.facts["reason"],
        "primary_type": type(primary).__name__,
        "prior_cause_held": cause is prior
        or (isinstance(cause, BaseExceptionGroup) and cause.exceptions[0] is prior),
        "secondary_types": [type(item).__name__ for item in cause.exceptions[1:]]
        if isinstance(cause, BaseExceptionGroup)
        else [],
        "actual_closed_reader_pipe": True,
        "native_or_incident_effect": False,
    }


class CausalControls(unittest.TestCase):
    before: ModuleType
    after: ModuleType

    def test_real_expired_transition_before_effect_after_refuses(self) -> None:
        before = transition(self.before)
        after = transition(self.after)
        self.assertEqual(before["outcome"], "OWN_EFFECT_BOUNDARY_REACHED")
        self.assertFalse(before["own_leaf_present"])
        self.assertFalse(before["same_timer_expiry_still_readable"])
        self.assertGreater(before["timer_remaining_ns"], 0)
        self.assertEqual(after["outcome"], "DispositionRefusedError")
        self.assertEqual(after["reason"], "DISPOSITION_DEADLINE")
        self.assertTrue(after["own_leaf_present"])
        self.assertTrue(after["same_timer_expiry_still_readable"])
        self.assertEqual(after["timer_remaining_ns"], 0)
        sys.stdout.write(
            json.dumps({"control": "REAL_TIMER_TRANSITION", "before": before, "after": after})
            + "\n"
        )

    def test_real_broken_pipe_before_escapes_after_preserves_primary_cause(self) -> None:
        before = refusal_output(self.before)
        after = refusal_output(self.after)
        self.assertEqual(before["escaped_type"], "BrokenPipeError")
        self.assertIsNone(before["exit"])
        self.assertTrue(before["same_primary_received_by_close"])
        self.assertIsNone(after["escaped_type"])
        self.assertEqual(after["exit"], REFUSED_EXIT)
        self.assertTrue(after["same_primary_received_by_close"])
        self.assertEqual(after["primary_type"], "DispositionRefusedError")
        self.assertEqual(after["primary_reason"], "UNIT_INITIATING_REFUSAL")
        self.assertTrue(after["prior_cause_held"])
        self.assertEqual(after["secondary_types"], ["BrokenPipeError"])
        sys.stdout.write(
            json.dumps({"control": "REAL_BROKEN_PIPE_PRIMARY", "before": before, "after": after})
            + "\n"
        )


def main() -> int:
    if sys.platform != "linux":
        raise RuntimeError("Linux own workflow causal controls only")
    area = Path(__file__).resolve().parent
    CausalControls.before = load(area / "p2_before/native_disposition.py", "p7_p2_causal_before")
    CausalControls.after = load(area / "native_disposition.py", "p7_p2_causal_after")
    sys.stdout.write(
        json.dumps(
            {
                "scope": "P2_ONLY_ACTUAL_OWN_TIMERFD_AND_CLOSED_PIPE_BEFORE_AFTER",
                "actual_uid": os.getuid(),
                "native_or_incident_effect": False,
            }
        )
        + "\n"
    )
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(CausalControls)
    return 0 if unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
