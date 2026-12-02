"""A real mark published during the Writer's funding recheck must not refuse FULL."""

from __future__ import annotations

import asyncio
import sys
import threading
from contextlib import contextmanager, suppress
from typing import TYPE_CHECKING, Any

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.marketdata.support import run_async
from tests.unit.service.test_default_paper_execution import _unstarted_recovery_service
from tests.unit.service.test_native_paper_fresh_bootstrap import _published_mark_reception
from trader.sys.service import paper_funding
from trader.sys.service.paper_financial_source import NativePaperFinancialSource
from trader.sys.service.paper_funding import same_restore_period

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path
    from types import CodeType

    import pytest


@contextmanager
def _hold_original_writer_point() -> Iterator[  # noqa: PLR0915 -- One monitoring and Writer lifetime.
    tuple[asyncio.Event, threading.Event, dict[str, Any]]
]:
    """Observe the actual GENESIS before_full worker and pause its own returned point."""
    monitor = sys.monitoring
    existing = tuple(monitor.get_tool(index) for index in range(6))
    tool = next(index for index, name in enumerate(existing) if name is None)
    before_full = NativePaperFinancialSource.before_full.__code__
    point_code = paper_funding._point.__code__
    loop = asyncio.get_running_loop()
    loop_thread = threading.get_ident()
    entered, release = asyncio.Event(), threading.Event()
    observed: dict[str, Any] = {}

    def started(code: CodeType, _offset: int) -> None:
        assert code is before_full
        frame = sys._getframe(1)
        proposed = frame.f_locals["proposed"]
        if observed or proposed.operation != "GENESIS":
            return
        source = frame.f_locals["self"]
        paper = frame.f_locals["paper"]
        writer = frame.f_locals["writer"]
        assert type(source) is NativePaperFinancialSource
        assert threading.get_ident() != loop_thread
        assert paper.owner.audit_connection_is_owned(writer)
        assert not writer.transaction_active
        origin = source._origin
        assert len(origin.bound) == 1
        prepared = origin.bound[0].prepared[id(proposed)]
        assert prepared.proposed is proposed
        observed.update(origin=origin, original=prepared.cut, worker=threading.get_ident())

    def returned(code: CodeType, _offset: int, point: object) -> None:
        assert code is point_code
        if not observed or threading.get_ident() != observed["worker"] or "point" in observed:
            return
        assert type(point) is paper_funding._Point
        observed["point"] = point
        loop.call_soon_threadsafe(entered.set)
        assert release.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000), "original Writer hold expired"

    monitor.use_tool_id(tool, "p6-funding-full-point-interleave")
    try:
        assert monitor.register_callback(tool, monitor.events.PY_START, started) is None
        assert monitor.register_callback(tool, monitor.events.PY_RETURN, returned) is None
        monitor.set_local_events(tool, before_full, monitor.events.PY_START)
        monitor.set_local_events(tool, point_code, monitor.events.PY_RETURN)
        yield entered, release, observed
    finally:
        release.set()
        monitor.set_local_events(tool, before_full, 0)
        monitor.set_local_events(tool, point_code, 0)
        monitor.register_callback(tool, monitor.events.PY_START, None)
        monitor.register_callback(tool, monitor.events.PY_RETURN, None)
        monitor.free_tool_id(tool)
        assert tuple(monitor.get_tool(index) for index in range(6)) == existing
        assert NativePaperFinancialSource.before_full.__code__ is before_full
        assert paper_funding._point.__code__ is point_code


def test_genesis_full_accepts_new_valid_mark_during_point_recheck(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Publication advances within the original age and period, not by clock substitution."""

    async def scenario() -> None:
        async with _unstarted_recovery_service(tmp_path, monkeypatch) as service:
            with _hold_original_writer_point() as (entered, release, observed):

                async def start() -> object:
                    runtime = await service.start()
                    if runtime is None:
                        startup = service._startup
                        assert startup is not None
                        runtime = await asyncio.shield(startup)
                    return runtime

                task = asyncio.create_task(start())
                reached = asyncio.create_task(entered.wait())
                try:
                    done, _ = await asyncio.wait(
                        (task, reached),
                        timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
                        return_when=asyncio.FIRST_COMPLETED,
                    )
                    if reached not in done:
                        if task in done:
                            await task
                        raise AssertionError("original Writer funding point not reached")  # noqa: TRY301
                    origin, point = observed["origin"], observed["point"]
                    while True:
                        now = origin.clock.monotonic_ns()
                        received = _published_mark_reception(origin.market)
                        assert 0 <= now - point.mono_ns <= origin.max_age_ns, (
                            "original point expired before a newer mark"
                        )
                        if received is not None and point.mono_ns < received <= now:
                            break
                        await asyncio.sleep(0.01)
                    fresh = origin.funding.capture(max_age_ns=origin.max_age_ns)
                    same_restore_period(observed["original"], fresh)
                    origin.funding.validate(fresh, max_age_ns=origin.max_age_ns)
                    assert 0 <= fresh.mono_ns - received <= origin.max_age_ns
                    print(  # noqa: T201 -- Preserve public timing and period facts.
                        {
                            "point_mono_ns": point.mono_ns,
                            "mark_received_mono_ns": received,
                            "fresh_mono_ns": fresh.mono_ns,
                            "max_age_ns": origin.max_age_ns,
                            "original_periods": observed["original"].periods,
                            "fresh_periods": fresh.periods,
                        }
                    )
                except BaseException as primary:
                    release.set()
                    try:
                        await task
                    except BaseException as cleanup:  # noqa: BLE001 -- Keep both failures visible.
                        if cleanup is not primary:
                            raise BaseExceptionGroup(
                                "witness and startup cleanup", [primary, cleanup]
                            ) from None
                    raise
                finally:
                    release.set()
                    if not reached.done():
                        reached.cancel()
                        with suppress(asyncio.CancelledError):
                            await reached
                runtime = await task
                assert runtime is not None

    run_async(scenario())
