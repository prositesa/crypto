"""Fresh funding at real FULL boundaries keeps the original issued cut and settlement period."""

from __future__ import annotations

import asyncio
import sys
import threading
from contextlib import contextmanager, suppress
from types import CodeType
from typing import TYPE_CHECKING, Any, TypedDict

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.marketdata.support import run_async
from tests.unit.service.test_default_paper_execution import _unstarted_recovery_service
from tests.unit.service.test_native_paper_fresh_bootstrap import _published_mark_reception
from tests.unit.service.test_paper_funding_cut_currentness import (
    MAX_AGE_NS,
    _actual_wire,
    _cut,
)
from trader.store.repos.paper import PaperRepository
from trader.sys.service.paper_financial_source import NativePaperFinancialSource
from trader.sys.service.paper_funding import PaperFundingUnavailableError, same_restore_period
from trader_domain.clock import NS_PER_MS, NS_PER_S
from trader_domain.paper_ports import PaperSaved

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path


@contextmanager
def _hold_actual_writer(  # noqa: PLR0915 -- One fixed real Writer observer lifetime.
    mode: str,
) -> Iterator[tuple[asyncio.Event, threading.Event, dict[str, Any]]]:
    """Observe one original Writer job; only its own off-loop worker is held."""
    before_full = NativePaperFinancialSource.before_full.__code__
    apply_job = next(
        item
        for item in PaperRepository.commit.__code__.co_consts
        if type(item) is CodeType and item.co_name == "apply_job"
    )
    monitor = sys.monitoring
    existing = tuple(monitor.get_tool(index) for index in range(6))
    tool = next(index for index, name in enumerate(existing) if name is None)
    loop = asyncio.get_running_loop()
    loop_thread = threading.get_ident()
    entered, release = asyncio.Event(), threading.Event()
    observed: dict[str, Any] = {}

    def pause() -> None:
        assert threading.get_ident() != loop_thread
        loop.call_soon_threadsafe(entered.set)
        assert release.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000), "original writer hold expired"

    def started(code: CodeType, _offset: int) -> None:
        assert code is before_full
        frame = sys._getframe(1)
        source = frame.f_locals["self"]
        proposed = frame.f_locals["proposed"]
        if observed or proposed.operation != "GENESIS":
            return
        paper = frame.f_locals["paper"]
        writer = frame.f_locals["writer"]
        assert type(source) is NativePaperFinancialSource
        assert paper.owner.audit_connection_is_owned(writer)
        assert not writer.transaction_active
        origin = source._origin
        assert len(origin.bound) == 1
        prepared = origin.bound[0].prepared[id(proposed)]
        assert prepared.proposed is proposed
        observed.update(origin=origin, cut=prepared.cut, writer=writer, proposed=proposed)
        if mode == "before_full":
            pause()

    def returned(code: CodeType, _offset: int, value: object) -> None:
        assert code is apply_job
        if mode != "after_full" or not observed or entered.is_set():
            return
        assert type(value) is PaperSaved
        assert value.transition.operation == "GENESIS"
        assert value.transition.scope == observed["proposed"].scope
        assert not observed["writer"].transaction_active
        observed["full_returned"] = True
        pause()

    monitor.use_tool_id(tool, "p6-original-pfs-funding-writer")
    try:
        assert monitor.register_callback(tool, monitor.events.PY_START, started) is None
        assert monitor.register_callback(tool, monitor.events.PY_RETURN, returned) is None
        monitor.set_local_events(tool, before_full, monitor.events.PY_START)
        monitor.set_local_events(tool, apply_job, monitor.events.PY_RETURN)
        yield entered, release, observed
    finally:
        release.set()
        monitor.set_local_events(tool, before_full, 0)
        monitor.set_local_events(tool, apply_job, 0)
        monitor.register_callback(tool, monitor.events.PY_START, None)
        monitor.register_callback(tool, monitor.events.PY_RETURN, None)
        monitor.free_tool_id(tool)
        assert tuple(monitor.get_tool(index) for index in range(6)) == existing
        assert NativePaperFinancialSource.before_full.__code__ is before_full


class FundingFreshness(TypedDict):
    cut_mono_ns: int
    fresh_mono_ns: int
    mark_received_mono_ns: int
    max_age_ns: int
    original_read_wait_ns: int
    old_periods: tuple[tuple[int, int], ...]
    fresh_periods: tuple[tuple[int, int], ...]


async def _fresh_same_period(observed: dict[str, Any]) -> FundingFreshness:
    origin, old = observed["origin"], observed["cut"]
    deadline = origin.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
    while True:
        now = origin.clock.monotonic_ns()
        received = _published_mark_reception(origin.market)
        if (
            now - old.mono_ns > origin.max_age_ns
            and received is not None
            and received > old.mono_ns + origin.max_age_ns
        ):
            break
        assert now < deadline, "live original STREAM did not publish after cut expiry"
        await asyncio.sleep(0.02)
    fresh = origin.funding.capture(max_age_ns=origin.max_age_ns)
    same_restore_period(old, fresh)
    origin.funding.validate(fresh, max_age_ns=origin.max_age_ns)
    assert fresh.mono_ns - old.mono_ns > origin.max_age_ns
    assert 0 <= fresh.mono_ns - received <= origin.max_age_ns
    return {
        "cut_mono_ns": old.mono_ns,
        "fresh_mono_ns": fresh.mono_ns,
        "mark_received_mono_ns": received,
        "max_age_ns": origin.max_age_ns,
        "original_read_wait_ns": origin.read_wait_ns,
        "old_periods": old.periods,
        "fresh_periods": fresh.periods,
    }


@pytest.mark.parametrize("mode", ["before_full", "after_full"])
def test_actual_genesis_full_uses_current_funding_without_renewing_original_cut(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    """Real Source, live market and physical Writer; no production clock or cut is patched."""

    async def scenario() -> None:
        async with _unstarted_recovery_service(tmp_path, monkeypatch) as service:
            with _hold_actual_writer(mode) as (entered, release, observed):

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
                        raise AssertionError("original Writer boundary not reached")  # noqa: TRY301 -- Keep original startup failure when the boundary was never reached.
                    facts = await _fresh_same_period(observed)
                except BaseException as primary:
                    release.set()
                    try:
                        await task
                    except BaseException as cleanup:  # noqa: BLE001 -- Preserve both original failure and owned startup cleanup.
                        if cleanup is not primary:
                            raise BaseExceptionGroup(
                                "writer witness and startup cleanup", [primary, cleanup]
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
                assert observed["cut"].mono_ns == facts["cut_mono_ns"]
                assert observed["cut"].periods == tuple(tuple(p) for p in facts["old_periods"])
                assert observed.get("full_returned", False) is (mode == "after_full")
                origin = observed["origin"]
                # The old cut still expires; only the consuming Source now rechecks fresh facts.
                with pytest.raises(
                    PaperFundingUnavailableError, match="PAPER_FUNDING_CUT_NO_LONGER_CURRENT"
                ):
                    origin.funding.validate(observed["cut"], max_age_ns=origin.max_age_ns)

    run_async(scenario())


def test_current_period_still_requires_fresh_actual_mark(monkeypatch: pytest.MonkeyPatch) -> None:

    async def scenario() -> None:
        async with _actual_wire(monkeypatch) as case:
            original = _cut(case)
            case.owner.validate_current_period(original, max_age_ns=MAX_AGE_NS)
            case.peer_inputs.emitting_mark = False
            # Actual age is the subject; the peer stops emitting marks while all
            # production clocks, transport and Source publications remain real.
            await asyncio.sleep((MAX_AGE_NS + NS_PER_MS) / NS_PER_S)
            with pytest.raises(
                PaperFundingUnavailableError, match="PAPER_FUNDING_CURRENT_PAIR_UNAVAILABLE"
            ):
                case.owner.validate_current_period(original, max_age_ns=MAX_AGE_NS)

    run_async(scenario())


def test_current_period_refuses_after_original_owner_close(monkeypatch: pytest.MonkeyPatch) -> None:

    async def scenario() -> None:
        async with _actual_wire(monkeypatch) as case:
            original = _cut(case)
            case.owner.validate_current_period(original, max_age_ns=MAX_AGE_NS)
            case.owner.close()
            with pytest.raises(PaperFundingUnavailableError):
                case.owner.validate_current_period(original, max_age_ns=MAX_AGE_NS)

    run_async(scenario())
