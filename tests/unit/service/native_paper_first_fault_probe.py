"""Bounded passive native diagnostic: original Runtime fault before teardown."""

from __future__ import annotations

import faulthandler
import json
import sys
from contextlib import contextmanager
from typing import TYPE_CHECKING
from weakref import WeakKeyDictionary, WeakSet

from trader.sys.service.paper_runtime import NativePaperRuntime

if TYPE_CHECKING:
    from collections.abc import Iterator
    from types import CodeType, FrameType


def _flags(runtime: NativePaperRuntime) -> dict[str, object]:
    return {
        "runtime_closed": runtime._closed,
        "writer_closed": None if runtime._writer is None else runtime._writer.closed,
        "repository_closed": None if runtime.repository is None else runtime.repository._closed,
        "store_absent": runtime._store is None,
        "paper_absent": runtime._paper is None,
    }


def _observe_frames(frame: FrameType | None) -> list[dict[str, object]]:
    result: list[dict[str, object]] = []
    for _ in range(16):
        if frame is None:
            break
        if frame.f_code is NativePaperRuntime._observe.__code__:
            local = frame.f_locals
            work = local.get("work")
            result.append(
                {
                    "function": frame.f_code.co_name,
                    "line": frame.f_lineno,
                    "wait_ms": local.get("wait_ms"),
                    "deadline_ns": local.get("deadline"),
                    "work_kind": None if work is None else str(getattr(work, "_kind", None)),
                }
            )
        frame = frame.f_back
    return result


def _fault(
    runtime: NativePaperRuntime,
    frame: FrameType,
    error: BaseException | None,
    event: str,
    number: int,
) -> dict[str, object]:
    caller = frame.f_back
    traceback_rows: list[str] = []
    trace = None if error is None else error.__traceback__
    for _ in range(16):
        if trace is None:
            break
        traceback_rows.append(f"{trace.tb_frame.f_code.co_name}:{trace.tb_lineno}")
        trace = trace.tb_next
    return {
        "event": event,
        "runtime_number": number,
        "mono_ns": runtime._clock.monotonic_ns(),
        "flags": _flags(runtime),
        "error_type": None if error is None else type(error).__name__,
        "error": None if error is None else str(error)[:2048],
        "traceback": traceback_rows,
        "caller": None if caller is None else f"{caller.f_code.co_name}:{caller.f_lineno}",
        "observation": _observe_frames(caller),
        "job_pending": runtime._job.pending,
        "job_uncollected": runtime._job.uncollected,
        "job_physical_reaped": runtime._job.physical_reaped,
        "stored_failure": None if runtime._failure is None else type(runtime._failure).__name__,
    }


@contextmanager
def original_runtime_first_fault() -> Iterator[None]:
    """Observe two finite original boundaries; never alter returns or exceptions."""
    monitor = sys.monitoring
    before = tuple(monitor.get_tool(index) for index in range(6))
    tool = next(index for index, name in enumerate(before) if name is None)
    codes = (
        NativePaperRuntime._revoke_exposure.__code__,
        NativePaperRuntime.require_current_metadata.__code__,
    )
    numbers: WeakKeyDictionary[NativePaperRuntime, int] = WeakKeyDictionary()
    revoked: WeakSet[NativePaperRuntime] = WeakSet()
    refused: WeakSet[NativePaperRuntime] = WeakSet()
    emitted = 0

    def started(code: CodeType, _offset: int) -> None:
        nonlocal emitted
        if emitted >= 4:
            return
        frame = sys._getframe(1)
        runtime = frame.f_locals["self"]
        error = sys.exception() or runtime._failure
        if code is codes[0]:
            caller = frame.f_back
            if (
                runtime in revoked
                or error is None
                or (caller is not None and caller.f_code is NativePaperRuntime.close.__code__)
            ):
                return
            revoked.add(runtime)
            event = "FIRST_REVOKE_FAULT"
        else:
            flags = _flags(runtime)
            if runtime in refused or not (
                flags["runtime_closed"]
                or flags["writer_closed"]
                or flags["repository_closed"]
                or (flags["store_absent"] and flags["paper_absent"])
            ):
                return
            refused.add(runtime)
            event = "FIRST_LIFETIME_PREDICATE"
        number = numbers.setdefault(runtime, len(numbers) + 1)
        facts = _fault(runtime, frame, error, event, number)
        emitted += 1
        print(  # noqa: T201 -- Bounded original fault DATA must survive teardown on stderr.
            "P5-RUNTIME-FIRST-FAULT " + json.dumps(facts, sort_keys=True),
            file=sys.stderr,
            flush=True,
        )
        if event == "FIRST_REVOKE_FAULT":
            faulthandler.dump_traceback(file=sys.stderr, all_threads=True)

    monitor.use_tool_id(tool, "p5-native-runtime-first-fault")
    previous = {code: monitor.get_local_events(tool, code) for code in codes}
    old_start = monitor.register_callback(tool, monitor.events.PY_START, started)
    try:
        for code in codes:
            monitor.set_local_events(tool, code, monitor.events.PY_START)
        yield
    finally:
        for code in codes:
            monitor.set_local_events(tool, code, previous[code])
        monitor.register_callback(tool, monitor.events.PY_START, old_start)
        monitor.free_tool_id(tool)
        assert tuple(monitor.get_tool(index) for index in range(6)) == before
