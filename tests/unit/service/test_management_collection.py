"""Shared-reader cancellation collection through the actual entry/Core FULL owner.

Known-entry and port inputs are the existing declared unit DATA. These controls
exercise real Writer transactions/rollback; no native/financial acceptance claim.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

import pytest

from tests.unit.position.test_manager_runtime import _runtime as model_runtime
from tests.unit.position.test_manager_runtime import _trade
from tests.unit.service import test_management_fill_progress as fill_cases
from tests.unit.service import test_management_runtime as owner_cases
from trader.positions.native_journal import management_record_bytes
from trader.sys.service.management_entry import _collect_original_management_call
from trader_domain.clock import ManualClock

if TYPE_CHECKING:
    from pathlib import Path

    from trader.positions.manager import ManagedTrade, ManagementOpeningFillCut, ManagementRecord
    from trader.sys.service.management_runtime import NativeManagementRuntime
    from trader_domain.manage_vocab import TpSlice


def _financial_starts(
    monkeypatch: pytest.MonkeyPatch,
    runtime: NativeManagementRuntime,
) -> list[asyncio.Task[ManagementRecord] | None]:
    original = runtime._manager.open
    starts: list[asyncio.Task[ManagementRecord] | None] = []

    async def observe(
        trade: ManagedTrade,
        *,
        journal_deadline_ns: int | None = None,
        opening_fills: ManagementOpeningFillCut | None = None,
        take_profit: TpSlice | None = None,
    ) -> ManagementRecord:
        starts.append(asyncio.current_task())
        return await original(
            trade,
            journal_deadline_ns=journal_deadline_ns,
            opening_fills=opening_fills,
            take_profit=take_profit,
        )

    monkeypatch.setattr(runtime._manager, "open", observe)
    return starts


def _financial_retirements(
    monkeypatch: pytest.MonkeyPatch,
    runtime: NativeManagementRuntime,
    captured: asyncio.Task[ManagementRecord],
) -> list[asyncio.Task[ManagementRecord] | None]:
    original = runtime._retire
    observers: list[asyncio.Task[ManagementRecord] | None] = []

    def retire(job: asyncio.Task[ManagementRecord], key: tuple[object, ...] | None) -> None:
        if job is captured:
            observers.append(asyncio.current_task())
        original(job, key)

    monkeypatch.setattr(runtime, "_retire", retire)
    return observers


@pytest.mark.parametrize("physical_fails", [False, True])
def test_entry_shared_observer_retains_original_result_after_cancel_and_old_bound(  # noqa: PLR0915 -- Both actual observers, repeated cancel and FULL/rollback use one physical lifetime.
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    physical_fails: bool,
) -> None:
    async def scenario() -> None:  # noqa: PLR0915 -- Keep original callback, both observers and cleanup causally together.
        trade = _trade()
        clock = ManualClock(trade.fill_ns)
        async with owner_cases._runtime(tmp_path, clock) as (owner, _store, writer):
            runtime, _port = owner_cases._logical(owner)
            failure = fill_cases._optional_full_failure(monkeypatch, physical_fails)
            starts = _financial_starts(monkeypatch, runtime)
            pause = owner_cases._Pause(monkeypatch, writer, "before", skip=1)
            original_key = ("open", trade, owner_cases.WAIT_NS)
            delivery = asyncio.create_task(
                _collect_original_management_call(
                    runtime,
                    original_key,
                    lambda: runtime.open(trade, journal_deadline_ns=owner_cases.WAIT_NS),
                )
            )
            shared: asyncio.Task[ManagementRecord] | None = None
            try:
                await pause.started()
                original = runtime._job
                assert original is not None
                retirements = _financial_retirements(monkeypatch, runtime, original)
                shared = asyncio.create_task(
                    runtime.open(trade, journal_deadline_ns=owner_cases.WAIT_NS)
                )
                first_join, repeated_join, shared_join = fill_cases._observe_original_joins(
                    monkeypatch,
                    original,
                    delivery,
                    shared,
                )
                await asyncio.wait_for(shared_join.wait(), owner_cases.WAIT_S)
                delivery.cancel("first entry cancellation")
                await asyncio.wait_for(first_join.wait(), owner_cases.WAIT_S)
                delivery.cancel("second entry cancellation")
                await asyncio.wait_for(repeated_join.wait(), owner_cases.WAIT_S)
                assert not delivery.done()
                assert not original.cancelled()
                assert owner.pending
                clock.advance_ns(owner_cases.WAIT_NS)
                assert clock.monotonic_ns() == owner_cases.WAIT_NS
                pause.release.set()
                if physical_fails:
                    with pytest.raises(type(failure)) as shared_failure:
                        await shared
                    assert shared_failure.value is failure
                    with pytest.raises(BaseExceptionGroup) as observed:
                        await delivery
                    assert len(observed.value.exceptions) == 2
                    cancellation, physical = observed.value.exceptions
                    assert isinstance(cancellation, asyncio.CancelledError)
                    assert str(cancellation) == "first entry cancellation"
                    assert physical is failure
                    assert (
                        await owner.read_state(trade.trade_ref, deadline_ns=2 * owner_cases.WAIT_NS)
                        is None
                    )
                else:
                    opened = await shared
                    assert opened.trade == trade
                    with pytest.raises(asyncio.CancelledError, match="first entry"):
                        await delivery
                assert starts == [original]
                assert retirements == [shared, delivery]
                assert not runtime.uncollected
                assert not owner.uncollected
                actual = await runtime.open(trade, journal_deadline_ns=2 * owner_cases.WAIT_NS)
                assert actual.trade == trade
                assert actual.revision == 0
            finally:
                pause.release.set()
                jobs = (delivery,) if shared is None else (delivery, shared)
                await asyncio.gather(*jobs, return_exceptions=True)
                await runtime.close()

    asyncio.run(scenario())


@pytest.mark.parametrize("physical_fails", [False, True])
def test_core_original_drain_never_clears_paused_writer_after_repeated_cancel(  # noqa: PLR0915 -- Same initiating caller, real FULL/rollback and cancellation remain one lifetime.
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    physical_fails: bool,
) -> None:
    async def scenario() -> None:
        manager, *_ports = model_runtime()
        record = await manager.open(_trade())
        document = management_record_bytes(record)
        clock = ManualClock(record.trade.fill_ns)
        async with owner_cases._runtime(tmp_path, clock) as (owner, _store, writer):
            failure = fill_cases._optional_full_failure(monkeypatch, physical_fails)
            pause = owner_cases._Pause(monkeypatch, writer, "before")
            owner_cases._expire_first_write_observation(monkeypatch, owner, clock)

            async def original_caller() -> None:
                # The real Core observation check expires after admission. The
                # SAME initiating Task then uses its actual public drain port.
                with pytest.raises(TimeoutError, match="OBSERVATION_EXPIRED"):
                    await owner.write_state(None, document, deadline_ns=owner_cases.WAIT_NS)
                await owner.drain_original()

            caller = asyncio.create_task(original_caller())
            try:
                await pause.started()
                original, key = owner._job, owner._key
                assert original is not None
                assert key is not None
                first_join, repeated_join, _shared = fill_cases._observe_original_joins(
                    monkeypatch,
                    original,
                    caller,
                )
                caller.cancel("first drain cancellation")
                await asyncio.wait_for(first_join.wait(), owner_cases.WAIT_S)
                caller.cancel("second drain cancellation")
                await asyncio.wait_for(repeated_join.wait(), owner_cases.WAIT_S)
                assert not caller.done()
                assert not original.cancelled()
                assert owner._job is original
                assert owner._key == key
                assert owner.pending
                assert clock.monotonic_ns() == owner_cases.WAIT_NS
                with pytest.raises(RuntimeError, match="OWNED_ELSEWHERE"):
                    await owner.drain_original()
                pause.release.set()
                if physical_fails:
                    with pytest.raises(BaseExceptionGroup) as observed:
                        await caller
                    assert len(observed.value.exceptions) == 2
                    cancellation, physical = observed.value.exceptions
                    assert isinstance(cancellation, asyncio.CancelledError)
                    assert str(cancellation) == "first drain cancellation"
                    assert physical is failure
                else:
                    with pytest.raises(asyncio.CancelledError, match="first drain"):
                        await caller
                assert not owner.uncollected
                saved = await owner.read_state(
                    record.trade.trade_ref, deadline_ns=2 * owner_cases.WAIT_NS
                )
                assert saved == (None if physical_fails else document)
            finally:
                pause.release.set()
                await asyncio.gather(caller, return_exceptions=True)

    asyncio.run(scenario())
