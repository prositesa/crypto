"""Bounded passive native diagnostic: original Runtime fault before teardown."""

from __future__ import annotations

import ast
import faulthandler
import inspect
import json
import sys
import textwrap
from contextlib import contextmanager
from typing import TYPE_CHECKING, cast
from weakref import WeakKeyDictionary, WeakSet

from trader.adapters.paper.market import PaperMarket
from trader.marketdata.state import MarketStateStore, MarketViewImpl
from trader.sys.service.paper_runtime import NativePaperRuntime

if TYPE_CHECKING:
    from collections.abc import Iterator
    from types import CodeType, FrameType

    from trader_domain.market_quality import GlobalVerdict, InputVerdict, SymbolVerdict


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


def _input_facts(inputs: tuple[InputVerdict, ...]) -> list[dict[str, object]]:
    return [
        {
            "kind": item.kind.value,
            "state": item.state.value,
            "status": item.status.value,
            "reasons": [reason.value for reason in item.reasons],
            "since_mono_ns": item.since_mono_ns,
            "enter_hold_ms": item.enter_hold_ms,
            "evidence": list(item.evidence),
        }
        for item in inputs
    ]


def _symbol_facts(verdict: SymbolVerdict | None) -> dict[str, object] | None:
    if verdict is None:
        return None
    return {
        "symbol": verdict.symbol,
        "status": verdict.status.value,
        "state": verdict.state.value,
        "own_state": verdict.own_state.value,
        "provisional": verdict.provisional,
        "excluded": verdict.excluded,
        "gate_open": verdict.gate_open,
        "book_judged": verdict.book_judged,
        "as_of_mono_ns": verdict.as_of_mono_ns,
        "reasons": [reason.value for reason in verdict.reasons],
        "ntc_codes": [code.value for code in verdict.ntc_codes],
        "inputs": _input_facts(verdict.inputs),
    }


def _global_facts(verdict: GlobalVerdict | None) -> dict[str, object] | None:
    if verdict is None:
        return None
    return {
        "state": verdict.state.value,
        "as_of_mono_ns": verdict.as_of_mono_ns,
        "clock_state": None if verdict.clock_state is None else verdict.clock_state.value,
        "rest_state": verdict.rest_state.value,
        "symbol_floor": verdict.symbol_floor.value,
        "floor_reasons": [reason.value for reason in verdict.floor_reasons],
        "reasons": [reason.value for reason in verdict.reasons],
        "ntc_codes": [code.value for code in verdict.ntc_codes],
        "inputs": _input_facts(verdict.inputs),
    }


def _market_refusal_line() -> int:
    """Locate the original named guard statement; this issues no runtime verdict."""
    lines, start = inspect.getsourcelines(PaperMarket.observation.__code__)
    matches = [
        start + node.lineno - 1
        for node in ast.walk(ast.parse(textwrap.dedent("".join(lines))))
        if isinstance(node, ast.Raise)
        and isinstance(node.exc, ast.Call)
        and isinstance(node.exc.func, ast.Name)
        and node.exc.func.id == "ValueError"
        and any(
            isinstance(arg, ast.Constant)
            and arg.value == "Phase3 market verdict does not permit current Paper matching"
            for arg in node.exc.args
        )
    ]
    (line,) = matches
    return line


@contextmanager
def original_runtime_first_fault() -> Iterator[None]:  # noqa: C901, PLR0915 -- Bounded original facts share one unconditional monitor retirement.
    """Observe two finite original boundaries; never alter returns or exceptions."""
    monitor = sys.monitoring
    before = tuple(monitor.get_tool(index) for index in range(6))
    tool = next(index for index, name in enumerate(before) if name is None)
    codes = (
        NativePaperRuntime._revoke_exposure.__code__,
        NativePaperRuntime.require_current_metadata.__code__,
    )
    return_codes = (MarketStateStore.stored_verdict.__code__, MarketViewImpl.verdict.__code__)
    line_code = PaperMarket.observation.__code__
    refusal_line = _market_refusal_line()
    all_codes = (*codes, *return_codes, line_code)
    qualities: dict[int, dict[str, object]] = {}
    views: dict[int, dict[str, object]] = {}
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

    def returned(code: CodeType, _offset: int, result: object) -> None:
        local = sys._getframe(1).f_locals
        owner = local["self"]
        if code is return_codes[0]:
            current = local["current"]
            qualities[id(owner)] = {
                "symbol": local["symbol"],
                "symbol_as_of": None
                if result is None
                else cast("SymbolVerdict", result).as_of_mono_ns,
                "global": _global_facts(current.global_verdict),
            }
            if len(qualities) > 8:
                qualities.pop(next(iter(qualities)))
        else:
            stored = local.get("stored")
            views[id(owner)] = {
                "symbol": local["symbol"],
                "original_read_now_ns": local["now"],
                "max_age_ns": owner._verdict_max_age_ns,
                "returned_stored": result is stored,
                "stored": _symbol_facts(stored),
                "returned": _symbol_facts(cast("SymbolVerdict", result)),
                "published_quality": qualities.get(id(owner._store)),
            }
            if len(views) > 8:
                views.pop(next(iter(views)))

    def market_guard(code: CodeType, line: int) -> None:
        nonlocal emitted
        if code is not line_code or line != refusal_line or emitted >= 4:
            return
        local = sys._getframe(1).f_locals
        market = local["self"]
        snapshot, book, contract = local.get("snapshot"), local.get("book"), local.get("contract")
        facts = {
            "error_type": "ValueError",
            "error": "Phase3 market verdict does not permit current Paper matching",
            "original_guard_line": line,
            "market_operation_mono_ns": local.get("now"),
            "market_max_age_ns": local.get("max_age_ns"),
            "verdict": _symbol_facts(local.get("verdict")),
            "original_verdict_read": views.get(id(market.view)),
            "top_received_mono_ns": None if snapshot is None else snapshot.top_received_mono_ns,
            "mark_received_mono_ns": None if snapshot is None else snapshot.mark_received_mono_ns,
            "contract_received_mono_ns": None if contract is None else contract.received_mono_ns,
            "book_state": None if book is None else book.state.value,
            "book_update_id": None if book is None else book.last_update_id,
        }
        emitted += 1
        print(  # noqa: T201 -- Original guard locals, no re-read or new clock.
            "P5-PAPER-MARKET-FIRST-FAULT " + json.dumps(facts, sort_keys=True),
            file=sys.stderr,
            flush=True,
        )

    monitor.use_tool_id(tool, "p5-native-runtime-first-fault")
    previous = {code: monitor.get_local_events(tool, code) for code in all_codes}
    old_start = monitor.register_callback(tool, monitor.events.PY_START, started)
    old_return = monitor.register_callback(tool, monitor.events.PY_RETURN, returned)
    old_line = monitor.register_callback(tool, monitor.events.LINE, market_guard)
    try:
        for code in codes:
            monitor.set_local_events(tool, code, monitor.events.PY_START)
        for code in return_codes:
            monitor.set_local_events(tool, code, monitor.events.PY_RETURN)
        monitor.set_local_events(tool, line_code, monitor.events.LINE)
        yield
    finally:
        for code in all_codes:
            monitor.set_local_events(tool, code, previous[code])
        monitor.register_callback(tool, monitor.events.PY_START, old_start)
        monitor.register_callback(tool, monitor.events.PY_RETURN, old_return)
        monitor.register_callback(tool, monitor.events.LINE, old_line)
        qualities.clear()
        views.clear()
        monitor.free_tool_id(tool)
        assert tuple(monitor.get_tool(index) for index in range(6)) == before
