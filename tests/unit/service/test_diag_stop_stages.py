"""DIAGNOSTIC ONLY, never for merge: per-stage timing of the UNCHANGED STOP note path.

It calls the original real-clock 16 MiB prefix + STOP observation test unchanged and only
records how long each real fsync/read takes inside ControlFallback.note, and which deadline
check refused. No delay, no substituted bytes, no relaxed deadline; it never fails itself.
"""

from __future__ import annotations

import json
import os
import time

import pytest

from tests.unit.service import test_control_runtime as original
from trader.sys.service import control_fallback_files as cff
from trader.sys.service.control_fallback import ControlFallback

ITERATIONS = 12


@pytest.mark.parametrize("iteration", range(ITERATIONS))
def test_diag_stop_note_stages(
    iteration: int,
    tmp_path: object,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    events: list[list[object]] = []
    state = {"in_note": False, "note_started": 0}
    real_fsync, real_read, real_sync = os.fsync, cff.ControlFiles.read, cff.ControlFiles._sync
    real_note = ControlFallback.note

    def fsync(fd: int) -> None:
        try:
            target = os.path.basename(os.readlink(f"/proc/self/fd/{fd}"))
        except OSError:
            target = "?"
        begin = time.monotonic_ns()
        try:
            real_fsync(fd)
        finally:
            if state["in_note"]:
                events.append(["fsync", target, (time.monotonic_ns() - begin) // 1000])

    def read(self: cff.ControlFiles, previous_head: dict[str, object] | None = None) -> object:
        begin = time.monotonic_ns()
        try:
            return real_read(self, previous_head)
        finally:
            if state["in_note"]:
                events.append(["read+decode", "", (time.monotonic_ns() - begin) // 1000])

    def sync(self: cff.ControlFiles, fd: int, started: int) -> None:
        try:
            real_sync(self, fd, started)
        except Exception as error:
            events.append(["deadline_refused", f"{type(error).__name__}:{error}", (time.monotonic_ns() - started) // 1000])
            raise

    def note(self: ControlFallback, action: str, payload: object, actor: str) -> None:
        state["in_note"], state["note_started"] = True, time.monotonic_ns()
        try:
            real_note(self, action, payload, actor)  # type: ignore[arg-type]
        finally:
            events.append(["note_total", action, (time.monotonic_ns() - state["note_started"]) // 1000])
            state["in_note"] = False

    monkeypatch.setattr(os, "fsync", fsync)
    monkeypatch.setattr(cff.ControlFiles, "read", read)
    monkeypatch.setattr(cff.ControlFiles, "_sync", sync)
    monkeypatch.setattr(ControlFallback, "note", note)
    outcome = "PASS"
    try:
        original.test_real_system_clock_default_16mib_prefix_and_stop_observation(
            tmp_path, monkeypatch, capsys  # type: ignore[arg-type]
        )
    except Exception as error:  # noqa: BLE001 -- diagnostic records the original outcome only
        outcome = f"{type(error).__name__}:{error}"
    with capsys.disabled():
        print(
            "DIAG-STOP-STAGES "
            + json.dumps({"iteration": iteration, "outcome": outcome, "events_us": events}),
            flush=True,
        )
