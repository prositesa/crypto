"""Actual PAPER ENTRY expiry before/after controls.

External AI/market frames are the existing scripted DATA. All authority, Risk,
PRIMARY, native PAPER, cancel journal and economic FULL are the original actors.
No order result, approval, cover or durable receipt is substituted. These tests
remain UNRUN and do not prove provider/native isolation or phase acceptance.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import TYPE_CHECKING

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.service import test_management_submit_completion as original_owner
from tests.unit.service import test_paper_management_origin as original_origin
from trader.config.keys import EXEC_ENTRY_GTX_TTL_S, EXEC_INTENT_TTL_S
from trader.marketdata.events import EventSubscription
from trader.risk.inputs import RepositoryClock
from trader.risk.native_paper import NativePaperRiskRepository
from trader.sys.power.boot import read_boot_id
from trader.sys.service import paper_entry_cancel
from trader.sys.service.brain_account_context import ContextIdentity
from trader.sys.service.management_entry_capture import AcceptedManagementEntries
from trader_domain.brain_entry_terms import CapturedEntryTerms
from trader_domain.brain_outputs import DecisionV1
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import NS_PER_MS, NS_PER_S
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.exec_machine import OrderState
from trader_domain.risk_intent import RiskBook, TimeInForce

if TYPE_CHECKING:
    import pytest

    from tests.unit.service.native_paper_market_peer import _CrossingPeer
    from trader.marketdata.events import MarketEvent
    from trader.risk.memory_store import AdmissionStamp
    from trader.sys.service.paper_execution import NativePaperExecution
    from trader_domain.risk_inputs import NativePaperSourceV2
    from trader_domain.risk_intent import TradeIntent

crossing_peer = original_origin.crossing_peer
__all__ = ["crossing_peer"]


class _NativeIdentity:
    def measure(self) -> ContextIdentity:
        # The real test process's native identity, outside all Paper/Core locks.
        return ContextIdentity(
            boot_id=read_boot_id(), time_namespace=str(Path("/proc/self/ns/time").readlink())
        )


def _maker_script(monkeypatch: pytest.MonkeyPatch) -> None:
    original = original_origin._ScriptedAgent.original()
    raw = original.decision.model_dump(mode="json")
    raw["entry"]["time_in_force"] = "GTX"
    changed = replace(
        original, decision=DecisionV1.model_validate_json(canonical_bytes(raw), strict=True)
    )

    def build(_cls: type[original_origin._ScriptedAgent]) -> original_origin._ScriptedAgent:
        return changed

    monkeypatch.setattr(original_origin._ScriptedAgent, "original", classmethod(build))


def _original_terms(owner: NativePaperExecution, entry: TradeIntent) -> CapturedEntryTerms:
    book: object = owner._plans._owned().authorities
    assert isinstance(book, AcceptedManagementEntries)
    assert entry.decision_id is not None
    accepted = book.accepted_entry(entry.decision_id)
    assert accepted is not None
    answer = accepted[0]
    settings = owner._plans._owned().settings
    identity = _NativeIdentity().measure()
    before = owner._clock.monotonic_ns()
    exchange_utc = RepositoryClock(owner._repository).now_utc_ns()
    assert exchange_utc is not None
    after = owner._clock.monotonic_ns()
    assert before <= after
    # One original pre-I/O capture. None of these bounds comes from FJ or max_hold.
    ttl = min(
        answer.entry.ttl_min * 60 * NS_PER_S,
        answer.valid_for_min * 60 * NS_PER_S,
        settings.get(EXEC_ENTRY_GTX_TTL_S) * NS_PER_S,
        settings.get(EXEC_INTENT_TTL_S) * NS_PER_S,
    )
    assert ttl > 0
    return CapturedEntryTerms(
        decision_id=entry.decision_id,
        entry_ttl_min=answer.entry.ttl_min,
        valid_for_min=answer.valid_for_min,
        max_hold_min=answer.horizon.max_hold_min,
        entry_expires_utc_ns=exchange_utc + ttl,
        dispatch_deadline_mono_ns=before + ttl,
        entry_expires_mono_ns=before + ttl,
        boot_id=identity.boot_id,
        time_namespace=identity.time_namespace,
    )


@dataclass(slots=True)
class _ExpiryTrace:
    observed: list[tuple[bool, bool]] = field(default_factory=list)
    stages: list[paper_entry_cancel.EntryCancelStage] = field(default_factory=list)
    paused: asyncio.Event = field(default_factory=asyncio.Event)
    release: asyncio.Event = field(default_factory=asyncio.Event)
    finished: asyncio.Event = field(default_factory=asyncio.Event)


def _install_observers(
    owner: NativePaperExecution,
    monkeypatch: pytest.MonkeyPatch,
    *,
    require_unlocked: bool,
    dormant: bool,
) -> _ExpiryTrace:
    subscription = owner._subscription
    assert subscription is not None
    trace = _ExpiryTrace()
    actual_get = EventSubscription.get

    async def hold_callbacks(actual: EventSubscription) -> MarketEvent:
        if dormant and actual is subscription:
            trace.paused.set()
            await trace.release.wait()
        return await actual_get(actual)

    monkeypatch.setattr(EventSubscription, "get", hold_callbacks)
    original_capture = NativePaperRiskRepository.capture_source_async

    async def capture(
        repository: NativePaperRiskRepository,
        stamp: AdmissionStamp,
        *,
        deadline_ns: int | None = None,
    ) -> NativePaperSourceV2:
        stages = owner._records._owner.state.entry_cancels.values()
        if repository is owner._repository and any(stage.expiry is not None for stage in stages):
            book_locked = owner._repository._admissions[RiskBook.PAPER].locked()
            venue_locked = owner._plans._owned().venue._lock.locked()
            trace.observed.append((book_locked, venue_locked))
            if require_unlocked:
                assert not book_locked, "actual expiry READ held the original book admission"
                assert not venue_locked, "actual expiry READ held the original venue lock"
        return await original_capture(repository, stamp, deadline_ns=deadline_ns)

    monkeypatch.setattr(NativePaperRiskRepository, "capture_source_async", capture)
    original_cancel = paper_entry_cancel._cancel_one

    async def cancel(stage: paper_entry_cancel.EntryCancelStage) -> None:
        if stage.expiry is not None:
            trace.stages.append(stage)
        try:
            await original_cancel(stage)
        finally:
            if stage.expiry is not None:
                trace.finished.set()  # Wait signal only; actual FULL is asserted below.

    monkeypatch.setattr(paper_entry_cancel, "_cancel_one", cancel)
    return trace


async def _actual_expiry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, require_unlocked: bool, dormant: bool
) -> None:
    _maker_script(monkeypatch)
    async with original_owner._original_ai_owner(tmp_path, monkeypatch) as (service, owner, entry):
        assert entry.time_in_force is TimeInForce.GTX
        service.bind_entry_identity(_NativeIdentity())
        terms = _original_terms(owner, entry)
        deadline = owner._clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
        await service.submit_tool(entry, deadline_ns=deadline, original_entry_terms=terms)
        primary = DispatchKey(entry.intent_id, DispatchPurpose.PRIMARY, 0, 0)
        before = owner._records.order(primary)
        assert before is not None
        assert before.state is OrderState.ACKED
        assert before.cumulative_quantity == 0
        covers_before = owner._runtime.require_native_protection()._owner.desk.covers()
        trace = _install_observers(
            owner, monkeypatch, require_unlocked=require_unlocked, dormant=dormant
        )
        dirty = owner._dirty
        try:
            assert terms.entry_expires_mono_ns is not None
            wait_ns = max(0, terms.entry_expires_mono_ns - owner._clock.monotonic_ns())
            # Observer budget only. It never changes the original entry/window or cancel cap.
            async with asyncio.timeout(wait_ns / NS_PER_S + FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                await trace.finished.wait()
            if owner._market is not None and owner._market.done():
                owner._market.result()
            assert trace.observed
            assert trace.stages
            operation = trace.stages[0].operation
            assert operation is not None
            assert operation.phase.physical is not None
            assert operation.phase.reaped
            assert operation.phase.installed
            current = owner._records.order(primary)
            assert current is not None
            assert current.state is OrderState.CANCELED
            assert (
                current.client_id,
                current.order_id,
                current.quantity,
                current.cumulative_quantity,
            ) == (before.client_id, before.order_id, before.quantity, before.cumulative_quantity)
            cancel_key = DispatchKey(entry.intent_id, DispatchPurpose.CANCEL_ENTRY, 0, 0)
            assert owner._records.dispatch_state(cancel_key) == "OUTCOME"
            assert owner._runtime.require_native_protection()._owner.desk.covers() == covers_before
            if dormant:
                assert trace.paused.is_set()
                assert owner._dirty == dirty
        finally:
            trace.release.set()


def test_actual_expiry_source_read_is_outside_book_and_venue_locks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, crossing_peer: _CrossingPeer
) -> None:
    # Genuine BEFORE target: current submit_economic holds admission at READ570.
    assert crossing_peer.crossed is None
    asyncio.run(_actual_expiry(tmp_path, monkeypatch, require_unlocked=True, dormant=False))


def test_dormant_original_expiry_cancels_without_another_market_callback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, crossing_peer: _CrossingPeer
) -> None:
    assert crossing_peer.crossed is None
    asyncio.run(_actual_expiry(tmp_path, monkeypatch, require_unlocked=False, dormant=True))
