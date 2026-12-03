"""Actual default AI PRIMARY must bind its first protected fill to management.

This witness constructs no ManagedTrade, ExitProfile, manager, execution port or
journal owner. It observes the production composition and reads its original
Core audit rows. A missing binding must fail after actual verified protection.
"""

from __future__ import annotations

import asyncio
import sys
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.service import test_default_paper_execution as execution_cases
from tests.unit.service import test_management_entry_capture as capture_cases
from tests.unit.service import test_paper_management_origin as origin_cases
from trader.execution.engine import ExecStatus
from trader.execution.protection import ProtectionStatus
from trader.execution.settings_writes import SettingsVerdict
from trader.positions.manager import ManagementRecord
from trader.positions.native_journal import management_record_from_bytes
from trader.store.repos.position_management import rows_with_heads
from trader.sys.service.management_entry import decode_management_entry
from trader.sys.service.management_runtime import NativeManagementRuntime
from trader.sys.service.paper_financial_source import NativePaperFinancialSource
from trader.sys.service.paper_service import NativePaperService
from trader_domain.canonical_json import loads_strict
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.manage_entry import NS_PER_MIN
from trader_domain.manage_params import (
    KEY_BE_R,
    KEY_FUNDING_TAU_S,
    KEY_TRAIL_ACTIVATE_R,
    KEY_TRAIL_M,
    checked_values,
)
from trader_domain.risk_intent import IntentOrigin, RiskBook
from trader_domain.user_events import OrderEvent

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

    from tests.unit.service.test_native_paper_market_delivery import _CrossingPeer
    from trader.config.settings import Settings
    from trader.execution.protection import Cover
    from trader.store.connection import WriterConnection
    from trader.store.runtime import ExecutionStoreRuntime
    from trader.sys.service.paper_brain_authority import BookBrainAuthorities
    from trader.sys.service.paper_execution import NativePaperExecution
    from trader_domain.risk_intent import TradeIntent

crossing_peer = origin_cases.crossing_peer


@dataclass(frozen=True)
class _Opened:
    runtime: NativeManagementRuntime
    record: ManagementRecord


@dataclass(frozen=True)
class _Binding:
    received: asyncio.Event
    opened: asyncio.Event
    verified: list[str]
    attempts: list[NativeManagementRuntime]
    records: list[_Opened]


def _record_lock_owner(
    owner: NativePaperExecution,
    owners: dict[asyncio.Lock, asyncio.Task[object]],
    actual: object,
    current: object,
    result: object,
) -> None:
    lock = next(
        (lock for lock in (owner._lock, *owner._engine._locks.values()) if lock is current), None
    )
    task = asyncio.current_task()
    if lock is None or task is None:
        return
    if actual is asyncio.Lock.acquire.__code__ and result is True:
        owners[lock] = task
    elif actual is asyncio.Lock.release.__code__ and owners.get(lock) is task:
        owners.pop(lock)


def _record_open_start(
    owner: NativePaperExecution,
    observed: _Binding,
    owners: dict[asyncio.Lock, asyncio.Task[object]],
    current: object,
) -> None:
    if (
        not isinstance(current, NativeManagementRuntime)
        or current._owner._store is not owner._origin.store
    ):
        return
    task = asyncio.current_task()
    assert task is not None
    assert task is owner._market or task in owner._requests
    assert owners.get(owner._lock) is not task
    assert all(owners.get(lock) is not task for lock in owner._engine._locks.values())
    assert observed.verified
    observed.attempts.append(current)


@contextmanager
def _observe_original_binding(
    owner: NativePaperExecution,
) -> Iterator[_Binding]:
    monitor = sys.monitoring
    tools = tuple(monitor.get_tool(index) for index in range(6))
    tool = next(index for index, name in enumerate(tools) if name is None)
    verify = NativePaperFinancialSource._verify_protected_primary_delivery.__code__
    reception = NativePaperFinancialSource._observe_reception.__code__
    opening = NativeManagementRuntime.open.__code__
    acquired = asyncio.Lock.acquire.__code__
    released = asyncio.Lock.release.__code__
    codes = (verify, reception, opening, acquired, released)
    local = tuple((code, monitor.get_local_events(tool, code)) for code in codes)
    observed = _Binding(asyncio.Event(), asyncio.Event(), [], [], [])
    lock_owners: dict[asyncio.Lock, asyncio.Task[object]] = {}

    def starting(actual: object, _offset: int) -> None:
        if actual is not opening:
            return
        current = sys._getframe(1).f_locals.get("self")
        _record_open_start(owner, observed, lock_owners, current)

    def returned(actual: object, _offset: int, result: object) -> None:
        frame = sys._getframe(1)
        current = frame.f_locals.get("self")
        if actual is acquired or actual is released:
            _record_lock_owner(owner, lock_owners, actual, current, result)
            return
        if actual is verify and current is owner._financial:
            publication = frame.f_locals.get("publication_id")
            assert isinstance(publication, str)
            observed.verified.append(publication)
        elif (
            actual is reception
            and current is owner._financial
            and observed.verified
            and isinstance(event := frame.f_locals.get("event"), OrderEvent)
            and event.execution_type == "TRADE"
        ):
            # Only normal return advances this actual reception beyond the
            # verified first fill; a failure/timeout never signals completion.
            observed.received.set()
        elif actual is opening and isinstance(current, NativeManagementRuntime):
            if current._owner._store is owner._origin.store:
                assert isinstance(result, ManagementRecord)
                observed.records.append(_Opened(current, result))
                observed.opened.set()

    monitor.use_tool_id(tool, "actual-first-fill-management-binding")
    previous = monitor.register_callback(tool, monitor.events.PY_RETURN, returned)
    previous_start = monitor.register_callback(tool, monitor.events.PY_START, starting)
    try:
        for code in codes:
            monitor.set_local_events(tool, code, monitor.events.PY_RETURN)
        monitor.set_local_events(tool, opening, monitor.events.PY_START | monitor.events.PY_RETURN)
        yield observed
    finally:
        for code, events in local:
            monitor.set_local_events(tool, code, events)
        monitor.register_callback(tool, monitor.events.PY_RETURN, previous)
        monitor.register_callback(tool, monitor.events.PY_START, previous_start)
        monitor.free_tool_id(tool)
        assert tuple(monitor.get_tool(index) for index in range(6)) == tools


async def _assert_original_core_row(owner: NativePaperExecution, opened: _Opened) -> None:
    def read(writer: WriterConnection) -> tuple[ManagementRecord, ...]:
        return tuple(
            management_record_from_bytes(payload)
            for _head, _action, payload in rows_with_heads(
                writer, owner._clock, prefix="execution.position-management."
            )
        )

    rows: object = await owner._origin.core.run(read)
    assert isinstance(rows, tuple)
    assert opened.record in rows
    assert opened.runtime._manager._risk is owner.risk
    health = owner._origin.store.health_snapshot()
    assert health is not None
    assert opened.runtime._owner._writer is health[1]


async def _assert_frozen_entry(
    owner: NativePaperExecution, entry: TradeIntent, cover: Cover, opened: _Opened
) -> None:
    trade = opened.record.trade
    assert trade.trade_ref == cover.trade.trade_id
    saved = owner._plans._owned().venue._saved
    assert saved is not None
    first = next(
        row for row in saved.transition.fills if row.fill.client_id == cover.trade.entry_client_id
    )
    assert first.fill in cover.fills
    assert trade.entry == entry
    assert trade.profile.entry_price == first.fill.price
    assert trade.profile.quantity == first.fill.quantity
    assert trade.fill_ns == first.utc_ns
    key = DispatchKey(entry.intent_id, DispatchPurpose.PRIMARY, 0, 0)
    outer = loads_strict(await capture_cases._stored_primary_origin(owner, key))
    assert isinstance(outer, dict)
    image = outer["management_entry_json"]
    assert isinstance(image, str)
    original = decode_management_entry(image.encode("ascii"))
    values = checked_values(original.parameter_values)
    assert trade.profile.break_even.trigger_r == values[KEY_BE_R]
    assert trade.profile.trail.start_r == values[KEY_TRAIL_ACTIVATE_R]
    assert trade.profile.trail.atr_multiple == values[KEY_TRAIL_M]
    assert trade.profile.funding.lead_s == int(values[KEY_FUNDING_TAU_S])
    assert trade.profile.btc_shock_be is original.btc_shock_be
    assert (
        trade.profile.time_stop.hard_hold_ns == original.decision.horizon.max_hold_min * NS_PER_MIN
    )
    if trade.profile.session is not None:
        assert trade.profile.session.weekend_hold is original.tradfi_weekend_hold


def test_default_ai_first_protected_fill_opens_same_native_manager_and_core_writer(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    crossing_peer: _CrossingPeer,
) -> None:
    async def scenario() -> None:
        script = origin_cases._ScriptedAgent.original()
        retained: list[tuple[origin_cases._ScriptedAgent, BookBrainAuthorities, str]] = []
        with ExitStack() as journals, monkeypatch.context() as patch:

            def service_with_original_authority(
                settings: Settings, store: ExecutionStoreRuntime, **kwargs: Any
            ) -> NativePaperService:
                authorities, decision_id, published, _pack = journals.enter_context(
                    origin_cases._published_scripted_authorities(
                        tmp_path / "scripted-orders", store.clock, script
                    )
                )
                book = authorities.for_book(RiskBook.PAPER)
                retained.append((published, book, decision_id))
                return NativePaperService(settings, store, authorities=book, **kwargs)

            patch.setattr(execution_cases, "NativePaperService", service_with_original_authority)
            async with execution_cases._owner_case(
                tmp_path / "native", monkeypatch, declared=True, healthy_brain=True
            ) as (service, owner):
                await service.start_execution()
                published, book, decision_id = retained[0]
                entry = published.intent(
                    book._owner, decision_id, created_ns=owner._clock.now_utc_ns()
                )
                assert entry.origin is IntentOrigin.AI
                deadline = owner._clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
                prepared = await service.prepare_settings(entry, deadline_ns=deadline)
                assert prepared.verdict is SettingsVerdict.READY
                with _observe_original_binding(owner) as observed:
                    submitted = await service.submit_tool(entry, deadline_ns=deadline)
                    assert submitted.report.status is ExecStatus.RECORDED
                    await origin_cases._cross_actual_entry(owner, crossing_peer)
                    await asyncio.wait_for(
                        observed.received.wait(), timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1_000
                    )
                    assert observed.verified
                    protection = owner._runtime.require_native_protection()
                    (cover,) = protection._owner.desk.covers()
                    assert cover.status is ProtectionStatus.VERIFIED
                    assert cover.trade.open_quantity > 0
                    assert cover.fills
                    try:
                        await asyncio.wait_for(
                            observed.opened.wait(), timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1_000
                        )
                    except TimeoutError:
                        assert not observed.attempts, "ACTUAL_MANAGEMENT_OPEN_DID_NOT_COMPLETE"
                        pytest.fail("VERIFIED_FIRST_FILL_MANAGEMENT_BINDING_MISSING")
                assert len(observed.records) == 1
                actual = observed.records[0]
                await _assert_frozen_entry(owner, entry, cover, actual)
                await _assert_original_core_row(owner, actual)

    asyncio.run(scenario())
