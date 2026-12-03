"""Real CANCEL FULL expiry/restart controls; peers provide external DATA only.

No GateAnswer, physical receipt, order state, protection cover or Store row is
substituted. The injected interruption is before original metadata FULL, after
the real cancel and its actual terminal observation have completed.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.binance_read.rig import loopback_rig
from tests.unit.ctl import test_market_loopback_hub as peer
from tests.unit.service import test_default_paper_execution as execution_cases
from tests.unit.service import test_entry_ttl_lifetime as expiry_cases
from trader.risk.native_paper import (
    NativePaperRiskRepository,
    NativePaperSystemPhase,
    native_entry_cancel_data,
)
from trader.store import core_database_settings
from trader.store.migrate import paper_database_settings
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service import paper_financial_source
from trader.sys.service.paper_order_records import NativePaperOrderRecords
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import NS_PER_S
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.exec_machine import OrderState

if TYPE_CHECKING:
    from pathlib import Path

    from tests.unit.binance_read.rig import LoopbackRig
    from tests.unit.ctl.test_market_loopback_hub import LoopbackStreams
    from tests.unit.service.native_paper_market_peer import _CrossingPeer
    from trader.config.settings import Settings
    from trader.risk.native_paper import _NativePaperSystemInput
    from trader.sys.service.paper_financial_source import _EconomicOperation, _MarketOperation
    from trader_domain.exec_journal import DispatchRecord
    from trader_domain.exec_machine import OrderRecord

crossing_peer = expiry_cases.crossing_peer
__all__ = ["crossing_peer"]


def _leaves(error: BaseException) -> tuple[BaseException, ...]:
    if isinstance(error, BaseExceptionGroup):
        return tuple(item for child in error.exceptions for item in _leaves(child))
    return (error,)


def test_actual_cancel_full_is_collected_after_original_send_cap(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, crossing_peer: _CrossingPeer
) -> None:
    original = paper_financial_source.NativePaperFinancialSource._complete_primary_observed
    observed: list[tuple[int, int]] = []

    async def after_cap(
        source: paper_financial_source.NativePaperFinancialSource,
        operation: _EconomicOperation | _MarketOperation,
        result: object,
    ) -> None:
        if (
            isinstance(operation, paper_financial_source._EconomicOperation)
            and operation.entry_cancel is not None
        ):
            assert operation.phase.physical is not None
            assert operation.phase.reaped
            assert operation.phase.installed
            clock = operation.entry_cancel.actor._owner.clock
            # This controls only when the real receipt is collected. It never
            # changes the saved execution cap or sends another request.
            await asyncio.sleep(max(0, operation.deadline_ns - clock.monotonic_ns() + 1) / NS_PER_S)
            observed.append((operation.deadline_ns, clock.monotonic_ns()))
        await original(source, operation, result)

    monkeypatch.setattr(
        paper_financial_source.NativePaperFinancialSource,
        "_complete_primary_observed",
        after_cap,
    )
    assert crossing_peer.crossed is None
    asyncio.run(
        expiry_cases._actual_expiry(tmp_path, monkeypatch, require_unlocked=True, dormant=True)
    )
    assert len(observed) == 1
    assert observed[0][1] >= observed[0][0]


@dataclass(frozen=True)
class _OriginalCancelFiles:
    settings: Settings
    primary_key: DispatchKey
    cancel_key: DispatchKey
    primary_order: OrderRecord
    cancel_record: DispatchRecord
    cap: int
    boot_id: str
    namespace: str
    outcome_json: str
    database_ids: tuple[tuple[str, int, int], ...]


def _database_ids(settings: Settings) -> tuple[tuple[str, int, int], ...]:
    directory = settings.bootstrap.data_path()
    paths = (
        core_database_settings(directory).path,
        paper_database_settings(directory, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS).path,
    )
    return tuple((str(path), path.stat().st_dev, path.stat().st_ino) for path in paths)


def _save_actual_cancel_cut(captured: _NativePaperSystemInput) -> _OriginalCancelFiles:
    actor = captured.actor()
    assert type(actor) is NativePaperOrderRecords
    owner = actor._owner
    assert owner is not None
    stages = tuple(
        stage
        for stage in owner.state.entry_cancels.values()
        if stage.request.dispatch_key == captured.record.key
    )
    assert len(stages) == 1
    stage = stages[0]
    assert stage.operation is captured.outcome
    assert stage.operation is not None
    assert stage.operation.phase.reaped
    assert stage.operation.phase.installed
    assert stage.operation.phase.physical is not None
    primary = actor.order(stage.primary.key)
    assert primary is not None
    assert primary.state is OrderState.CANCELED
    assert actor.dispatch_state(captured.record.key) == "SENT"
    assert stage.expiry is not None
    identity = stage.expiry[2]
    data = loads_strict(captured.origin_json.encode("ascii"))
    assert isinstance(data, dict)
    assert type(data["outcome_json"]) is str
    settings = owner.runtime._settings
    return _OriginalCancelFiles(
        settings,
        stage.primary.key,
        captured.record.key,
        primary,
        captured.record,
        stage.deadline_ns,
        identity.boot_id,
        identity.time_namespace,
        data["outcome_json"],
        _database_ids(settings),
    )


async def _leave_actual_cancel_without_metadata(
    directory: Path, monkeypatch: pytest.MonkeyPatch
) -> _OriginalCancelFiles:
    saved: list[_OriginalCancelFiles] = []
    original = NativePaperRiskRepository.commit_system_async
    interrupted = RuntimeError("original cancel metadata interrupted before FULL")

    async def stop_only_outcome(
        repository: NativePaperRiskRepository, captured: _NativePaperSystemInput
    ) -> bool:
        if (
            captured.record.key.purpose is DispatchPurpose.CANCEL_ENTRY
            and captured.phase is NativePaperSystemPhase.PROTECTION_OUTCOME
        ):
            saved.append(_save_actual_cancel_cut(captured))
            raise interrupted
        return await original(repository, captured)

    with monkeypatch.context() as cut:
        cut.setattr(NativePaperRiskRepository, "commit_system_async", stop_only_outcome)
        with pytest.raises((RuntimeError, BaseExceptionGroup)) as actual:
            await expiry_cases._actual_expiry(directory, cut, require_unlocked=True, dormant=True)
        assert saved
        assert all(error is interrupted for error in _leaves(actual.value))
    assert len(saved) == 1
    return saved[0]


async def _resume_actual_cancel_files(
    saved: _OriginalCancelFiles,
    store: ExecutionStoreRuntime,
    rig: LoopbackRig,
    streams: LoopbackStreams,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    initial = rig, streams, saved.settings, store
    async with execution_cases._reopened_recovery_service(initial, monkeypatch) as service:
        assert await service.start() is service.runtime
        owner = service._execution
        assert owner is not None
        assert owner._records.record(saved.cancel_key) == saved.cancel_record
        assert owner._records.dispatch_state(saved.cancel_key) == "OUTCOME"
        current = owner._records.order(saved.primary_key)
        assert current is not None
        assert current.state is OrderState.CANCELED
        assert (
            current.scope,
            current.key,
            current.client_id,
            current.order_id,
            current.quantity,
            current.cumulative_quantity,
        ) == (
            saved.primary_order.scope,
            saved.primary_order.key,
            saved.primary_order.client_id,
            saved.primary_order.order_id,
            saved.primary_order.quantity,
            saved.primary_order.cumulative_quantity,
        )
        events = await execution_cases._actual_system_events(owner)
        origins = tuple(
            data
            for _sequence, event in events
            if event.dispatch_json == canonical_bytes(saved.cancel_record.body()).decode("ascii")
            and event.plan_origin_json is not None
            for data, *_models in (native_entry_cancel_data(event.plan_origin_json),)
        )
        first = next(data for data in origins if data["phase"] == NativePaperSystemPhase.TX1.value)
        assert first["cancel_handoff_mono_ns"] == saved.cap
        assert (first["expiry_boot_id"], first["expiry_time_namespace"]) == (
            saved.boot_id,
            saved.namespace,
        )
        outcomes = tuple(
            data
            for _sequence, event in events
            if event.dispatch_json == canonical_bytes(saved.cancel_record.body()).decode("ascii")
            and event.plan_origin_json is not None
            for data, *_models in (native_entry_cancel_data(event.plan_origin_json),)
            if data["phase"] == NativePaperSystemPhase.PROTECTION_OUTCOME.value
        )
        assert len(outcomes) == 1
        original = loads_strict(saved.outcome_json.encode("ascii"))
        recovered = loads_strict(outcomes[0]["outcome_json"].encode("ascii"))
        assert isinstance(original, dict)
        assert isinstance(recovered, dict)
        assert {key: value for key, value in recovered.items() if key != "primary_order_json"} == {
            key: value for key, value in original.items() if key != "primary_order_json"
        }


def test_original_cancel_full_recovers_sent_metadata_from_same_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, crossing_peer: _CrossingPeer
) -> None:
    assert crossing_peer.crossed is None
    saved = asyncio.run(_leave_actual_cancel_without_metadata(tmp_path, monkeypatch))
    directory = saved.settings.bootstrap.data_path()
    with loopback_rig() as rig, peer.LoopbackStreams() as streams:
        store = ExecutionStoreRuntime(rig.clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        try:
            store.open_writer(
                core_database_settings(directory, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS),
                wait_for_dead_holder=True,
            )
            assert _database_ids(saved.settings) == saved.database_ids
            asyncio.run(_resume_actual_cancel_files(saved, store, rig, streams, monkeypatch))
        finally:
            store.close()


def test_original_cancel_receipt_settles_after_observer_withdrawal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, crossing_peer: _CrossingPeer
) -> None:
    complete = paper_financial_source.NativePaperFinancialSource._complete_primary_observed
    commit = NativePaperRiskRepository.commit_system_async
    settled: list[DispatchKey] = []
    withdrawn: list[asyncio.Task[object]] = []
    message = "original cancel observer withdraw"

    async def withdraw_after_full(
        source: paper_financial_source.NativePaperFinancialSource,
        operation: _EconomicOperation | _MarketOperation,
        result: object,
    ) -> None:
        if (
            isinstance(operation, paper_financial_source._EconomicOperation)
            and operation.entry_cancel is not None
        ):
            stage = operation.entry_cancel
            assert operation.phase.physical is not None
            assert operation.phase.reaped
            assert operation.phase.installed
            assert stage.task is not asyncio.current_task()
            withdrawn.append(stage.task)
            stage.task.cancel(message)
            clock = stage.actor._owner.clock
            await asyncio.sleep(max(0, operation.deadline_ns - clock.monotonic_ns() + 1) / NS_PER_S)
            assert clock.monotonic_ns() >= operation.deadline_ns
        await complete(source, operation, result)

    async def observe_only_actual_outcome(
        repository: NativePaperRiskRepository, captured: _NativePaperSystemInput
    ) -> bool:
        applied = await commit(repository, captured)
        if (
            captured.record.key.purpose is DispatchPurpose.CANCEL_ENTRY
            and captured.phase is NativePaperSystemPhase.PROTECTION_OUTCOME
        ):
            actor = captured.actor()
            assert type(actor) is NativePaperOrderRecords
            assert actor.dispatch_state(captured.record.key) == "OUTCOME"
            task = asyncio.current_task()
            assert task is not None
            assert task in withdrawn
            assert task.cancelling()
            settled.append(captured.record.key)
        return applied

    monkeypatch.setattr(
        paper_financial_source.NativePaperFinancialSource,
        "_complete_primary_observed",
        withdraw_after_full,
    )
    monkeypatch.setattr(
        NativePaperRiskRepository, "commit_system_async", observe_only_actual_outcome
    )
    assert crossing_peer.crossed is None
    with pytest.raises((asyncio.CancelledError, BaseExceptionGroup)) as actual:
        asyncio.run(
            expiry_cases._actual_expiry(tmp_path, monkeypatch, require_unlocked=True, dormant=True)
        )
    assert len(withdrawn) == 1
    assert len(settled) == 1
    errors = _leaves(actual.value)
    assert all(isinstance(error, asyncio.CancelledError) for error in errors)
    assert any(error.args == (message,) for error in errors)
