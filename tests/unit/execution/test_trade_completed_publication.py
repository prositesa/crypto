"""Original PAPER stop fills publish the machine's completion in its checkpoint FULL."""

from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass, field
from decimal import Decimal
from hashlib import sha256
from typing import TYPE_CHECKING, Any

import pytest

from tests.unit.service import native_paper_market_peer as market_peer
from tests.unit.service import test_native_paper_market_delivery as delivery_cases
from tests.unit.service import test_native_paper_market_refresh as market_cases
from tests.unit.service import test_native_paper_system_journal as system_cases
from trader.execution.protection import ProtectionError
from trader.risk.memory_store import InvalidCommit
from trader.store.audit_db import AuditIntegrityError, AuditLog
from trader.store.repos import paper_protection as protection_store
from trader.sys.service import paper_protection_records as protection_records
from trader.sys.service import paper_protection_source
from trader.sys.service.paper_protection_records import NativePaperProtectionRecords
from trader_domain.exec_machine import TradeEffectKind, TradeState
from trader_domain.paper_ports import encode_transition
from trader_domain.risk_intent import WorkingType

if TYPE_CHECKING:
    from tests.unit.service.test_native_paper_initial_state import InitialInputs
    from tests.unit.service.test_native_paper_system_journal import _ActualSettingChain
    from trader.execution.protection import ProtectionDesk
    from trader.store.connection import Row, WriterConnection
    from trader.store.repos.events import OutboxEvent
    from trader.store.repos.paper import PaperRepository
    from trader.store.repos.paper_protection import (
        PaperProtectionOrigin,
        ProtectionCheckpointCut,
        _CheckpointImage,
    )
    from trader.sys.service.paper_financial_source import NativePaperFinancialSource
    from trader_domain.clock import Clock
    from trader_domain.exec_machine import TradeReconcileEvidence, TradeRecord
    from trader_domain.paper_ports import PaperEngineRecord, PaperFillFacts, PaperSaved

initial_inputs = market_cases.initial_inputs
crossing_peer = market_peer.crossing_peer
__all__ = ["crossing_peer", "initial_inputs"]


def _publications(
    writer: WriterConnection, clock: Clock
) -> tuple[tuple[Row, ...], tuple[Row, ...]]:
    complete = tuple(
        writer.query(
            "SELECT seq,event_id,audit_seq,payload_json FROM event_outbox "
            "WHERE kind=? ORDER BY seq",
            (protection_store.TRADE_COMPLETED_KIND,),
        )
    )
    checkpoints = tuple(
        writer.query(
            "SELECT seq,event_id,audit_seq,payload_json FROM event_outbox "
            "WHERE kind=? AND json_type(payload_json,'$.trade_completion_json')='text' "
            "ORDER BY seq",
            (protection_store.PROTECTION_CHECKPOINT_KIND,),
        )
    )
    audit = AuditLog(writer, clock)
    for _sequence, _event, audit_sequence, raw in (*complete, *checkpoints):
        assert type(audit_sequence) is int
        assert type(raw) is str
        assert audit.payload(audit_sequence) == json.loads(raw)
    return complete, checkpoints


async def _rows(actual: _ActualSettingChain) -> tuple[tuple[Row, ...], tuple[Row, ...]]:
    owner = actual.original.active.case.paper.owner
    return await owner.run(lambda writer: _publications(writer, owner.clock))


def _observe_position_join(monkeypatch: pytest.MonkeyPatch) -> None:
    """Annotate the original refusal with its actual immutable inputs; never replace it."""
    original = protection_store._check_cover_position

    def observed(
        writer: WriterConnection,
        image: _CheckpointImage,
        fills: tuple[PaperFillFacts, ...],
        engine: PaperEngineRecord,
    ) -> None:
        try:
            original(writer, image, fills, engine)
        except AuditIntegrityError as error:
            if error.args == ("PAPER_PROTECTION_COMPLETE_POSITION_FILL_JOIN_REQUIRED",):
                trade = image.trade
                detail = {
                    "trade_id": trade.trade_id,
                    "trade_state": trade.state.value,
                    "filled_quantity": str(trade.filled_quantity),
                    "reduced_quantity": str(trade.reduced_quantity),
                    "entry_client_ids": list(trade.entry_client_ids),
                    "fill_ids": list(trade.fill_ids),
                    "intent_id": image.intent_id,
                    "native_quantity": str(engine.quantity),
                    "orders": [
                        {
                            "order_id": row.order_id,
                            "client_id": row.request.client_id,
                            "intent_id": row.request.dispatch_key.intent_id,
                            "purpose": row.request.dispatch_key.purpose.value,
                            "reduce_only": row.request.reduce_only,
                        }
                        for row in engine.orders
                    ],
                    "fills": [
                        {
                            "order_id": row.fill.order_id,
                            "trade_id": row.fill.trade_id,
                            "client_id": row.fill.client_id,
                            "side": row.fill.side.value,
                            "quantity": str(row.fill.quantity),
                        }
                        for row in fills
                    ],
                }
                error.add_note("P14_ACTUAL_POSITION_JOIN " + json.dumps(detail, sort_keys=True))
            raise

    monkeypatch.setattr(protection_store, "_check_cover_position", observed)


@dataclass(frozen=True, slots=True)
class _ReconcileDiagnostic:
    phase: str
    trade_id: str
    publication_id: str
    event_ordinal: int
    state: str | None
    deadline_ns: int
    observed_mono_ns: int
    checkpoint_failed: bool
    generation: int
    terminal: bool | None
    failed_before: bool | None
    generation_before: int | None
    failed_generation: int | None
    predecessor: str | None
    committed: str | None
    error_type: str | None
    error_text: str | None


@dataclass(slots=True)
class _ReconcileObserver:
    rows: list[_ReconcileDiagnostic] = field(default_factory=list)

    def snapshot(
        self,
        paper: PaperRepository,
        stage: paper_protection_source._ProtectionStage,
        phase: str,
        error: BaseException | None = None,
    ) -> None:
        if len(self.rows) >= 8:
            return  # Diagnostic allocation only; the original operation always runs unchanged.
        cover = stage.desk._covers.get(stage.origin.trade_id)
        attempt, committed = stage.checkpoint_attempt, stage.committed_cut
        predecessor = None if attempt is None else attempt.predecessor
        self.rows.append(
            _ReconcileDiagnostic(
                phase,
                stage.origin.trade_id,
                stage.origin.publication_id,
                stage.origin.event_ordinal,
                None if cover is None else cover.trade.state.value,
                stage.deadline_ns,
                paper.owner.clock.monotonic_ns(),
                stage.desk._checkpoint_failed,
                stage.desk._checkpoint_failure_generation,
                None if attempt is None else attempt.terminal,
                None if attempt is None else attempt.failed_before,
                None if attempt is None else attempt.failure_generation_before,
                None if attempt is None else attempt.failed_generation,
                None if predecessor is None else predecessor.event_id,
                None if committed is None else committed.event_id,
                None if error is None else type(error).__name__,
                None if error is None else str(error)[:300],
            )
        )

    def install(self, monkeypatch: pytest.MonkeyPatch) -> None:
        original = paper_protection_source._reconcile_terminal_checkpoint

        async def observe(
            paper: PaperRepository, stage: paper_protection_source._ProtectionStage
        ) -> asyncio.CancelledError | None:
            tracked = stage.desk._checkpoint_failed or stage.completion is not None
            if tracked:
                self.snapshot(paper, stage, "enter")
            try:
                result = await original(paper, stage)
            except BaseException as error:
                if tracked:
                    self.snapshot(paper, stage, "raised", error)
                raise
            if tracked:
                self.snapshot(paper, stage, "returned")
            return result

        monkeypatch.setattr(paper_protection_source, "_reconcile_terminal_checkpoint", observe)


def _failure_diagnostics(failures: list[BaseException]) -> tuple[str, ...]:
    return tuple(type(error).__name__ + ": " + str(error)[:300] for error in failures[:8])


@dataclass(slots=True)
class _Fulls:
    """Observe the original Writer's computation; never supply publication input."""

    rows: list[tuple[WriterConnection, dict[str, Any], PaperSaved, str]] = field(
        default_factory=list
    )

    def observe(self, monkeypatch: pytest.MonkeyPatch) -> None:
        original = protection_store._trade_completed_payload

        def actual_payload(
            paper: PaperRepository,
            writer: WriterConnection,
            checkpoint: OutboxEvent,
            image: protection_store._CheckpointImage,
            origin: PaperProtectionOrigin,
            saved: PaperSaved,
        ) -> dict[str, Any] | None:
            result = original(paper, writer, checkpoint, image, origin, saved)
            if result is not None:
                assert writer is paper.owner._writer
                assert writer.transaction_active
                assert writer.query("PRAGMA synchronous") == [(2,)]
                assert checkpoint.event_id == result["checkpoint_event_id"]
                self.rows.append((writer, result, saved, origin.plan_json))
            return result

        monkeypatch.setattr(protection_store, "_trade_completed_payload", actual_payload)


async def _open_protected(actual: _ActualSettingChain, peer: market_peer._CrossingPeer) -> str:
    case = actual.original.active.case
    await market_peer._cross_for_next_market(actual, peer)
    delivery_cases._mount(actual)
    saved = await case.financial.refresh_market(
        case.runtime, deadline_ns=market_cases._deadline(actual)
    )
    assert saved.transition.fills
    # Consume the genuine placement AlgoEvent before changing the peer's prices.
    await case.financial.refresh_market(case.runtime, deadline_ns=market_cases._deadline(actual))
    protection = case.runtime.require_native_protection()
    (cover,) = protection._owner.desk.covers()
    assert cover.trade.state is TradeState.OPEN_PROTECTED
    assert cover.trade.open_quantity > 0
    assert cover.algo is not None
    assert not protection._owner.pending
    complete, checkpoints = await _rows(actual)
    assert not complete
    assert not checkpoints
    return cover.trade.trade_id


async def _cross_stop(
    actual: _ActualSettingChain,
    peer: market_peer._CrossingPeer,
    monkeypatch: pytest.MonkeyPatch,
    trade_id: str,
) -> None:
    """Move the real peer's price DATA; retain socket stamps and depth continuity."""
    case = actual.original.active.case
    cover = case.runtime.require_native_protection()._owner.desk.cover(trade_id)
    assert cover.long
    assert cover.trade.stop.working_type is WorkingType.MARK_PRICE
    primary = actual.original.plans._owned().venue._saved
    assert primary is not None
    (engine,) = primary.transition.state.engines
    mark = cover.trade.stop.trigger_price - engine.profile.price_tick
    assert peer.crossed is not None
    previous = peer.crossed
    shift = mark - Decimal(previous["asks"][0][0])
    peer.original = previous
    peer.crossed = {
        side: tuple((format(Decimal(price) + shift, "f"), quantity) for price, quantity in rows)
        for side, rows in previous.items()
    }
    original_frame = market_peer._CrossingPeer.frame

    def stop_frame(stream: market_peer._CrossingPeer, name: str, wire: str | None) -> str | None:
        received = original_frame(stream, name, wire)
        if received is None or "markPrice" not in name:
            return received
        document = json.loads(received)
        data = document["data"]
        for row in data if isinstance(data, list) else [data]:
            if row["s"] == "BTCUSDT" and row.get("st", 1) == 1:
                row["p"] = format(mark, "f")
        return json.dumps(document)

    monkeypatch.setattr(market_peer._CrossingPeer, "frame", stop_frame)
    hub = actual.original.reads.hub
    symbol = actual.original.intent.instrument_key.symbol
    deadline = market_cases._deadline(actual)
    while True:
        snapshot, book = hub.view.symbol(symbol), hub.view.book(symbol, 1)
        if (
            snapshot is not None
            and snapshot.mark is not None
            and snapshot.mark.mark == mark
            and book is not None
            and book.asks[0][0] == mark
        ):
            break
        assert case.paper.owner.clock.monotonic_ns() < deadline, "actual stop crossing was not read"
        await asyncio.sleep(0.01)


async def _close(actual: _ActualSettingChain, trade_id: str) -> None:
    case = actual.original.active.case
    deadline = market_cases._deadline(actual)
    while True:
        assert case.paper.owner.clock.monotonic_ns() < deadline, "actual PAPER stop did not close"
        await case.financial.refresh_market(case.runtime, deadline_ns=deadline)
        complete, _checkpoints = await _rows(actual)
        if complete:
            assert len(complete) == 1
            cover = case.runtime.require_native_protection()._owner.desk.cover(trade_id)
            assert cover.trade.state is TradeState.CLOSED
            assert cover.trade.open_quantity == 0
            return
        await asyncio.sleep(0.01)


async def _assert_original_completion(actual: _ActualSettingChain, fulls: _Fulls) -> None:
    complete, checkpoints = await _rows(actual)
    assert len(complete) == 1
    assert checkpoints
    sequence, _event_id, audit_sequence, raw = complete[0]
    assert type(raw) is str
    payload = json.loads(raw)
    (publication_checkpoint,) = [
        row for row in checkpoints if row[1] == payload["checkpoint_event_id"]
    ]
    checkpoint_sequence, checkpoint_id, checkpoint_audit, checkpoint_raw = publication_checkpoint
    assert type(checkpoint_raw) is str
    checkpoint = json.loads(checkpoint_raw)
    assert payload["checkpoint_event_id"] == checkpoint_id
    assert payload["checkpoint_sequence"] == checkpoint_sequence
    assert payload["checkpoint_audit_sequence"] == checkpoint_audit
    assert type(sequence) is int
    assert type(checkpoint_sequence) is int
    assert type(audit_sequence) is int
    assert type(checkpoint_audit) is int
    assert sequence > checkpoint_sequence
    assert audit_sequence > checkpoint_audit
    assert payload["trade_completion_json"] == checkpoint["trade_completion_json"]
    assert (
        payload["transition_sha256"]
        == sha256(payload["trade_completion_json"].encode("utf-8")).hexdigest()
    )
    before, evidence, after, effects = paper_protection_source._TRADE_COMPLETION.validate_json(
        payload["trade_completion_json"], strict=True
    )
    assert before.trade_id == after.trade_id == payload["trade_id"]
    assert before.open_quantity == after.open_quantity == evidence.protection.ledger_quantity == 0
    assert after.state is TradeState.CLOSED
    assert TradeEffectKind.TRADE_COMPLETED in effects
    matching = [row for row in fulls.rows if row[1] == payload]
    assert matching
    _writer, _payload, saved, opening_plan = matching[-1]
    assert payload["paper_result_event_id"] == saved.event_id
    assert payload["paper_result_sequence"] == saved.sequence
    assert payload["paper_result_audit_sequence"] == saved.audit_sequence
    assert payload["paper_result_revision"] == saved.revision
    assert payload["closed_utc_ns"] == saved.transition.utc_ns
    assert (
        payload["paper_transition_sha256"]
        == sha256(encode_transition(saved.transition)).hexdigest()
    )
    assert payload["opening_plan_json"] == opening_plan
    assert payload["opening_plan"] == json.loads(opening_plan)
    assert payload["take_profit_ordinal"] is None


def test_actual_paper_stop_publishes_one_completion_in_checkpoint_full(
    initial_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
    crossing_peer: market_peer._CrossingPeer,
) -> None:
    async def scenario() -> None:
        _observe_position_join(monkeypatch)
        fulls = _Fulls()
        fulls.observe(monkeypatch)
        async with market_cases._actual_primary(
            initial_inputs, monkeypatch, observe_cost=False
        ) as actual:
            trade_id = await _open_protected(actual, crossing_peer)
            await _cross_stop(actual, crossing_peer, monkeypatch, trade_id)
            await _close(actual, trade_id)
            await _assert_original_completion(actual, fulls)
            before = await _rows(actual)
            case = actual.original.active.case
            await case.financial.refresh_market(
                case.runtime, deadline_ns=market_cases._deadline(actual)
            )
            assert await _rows(actual) == before

    asyncio.run(scenario())


def test_cancel_after_native_completion_retention_retries_in_same_process(
    initial_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
    crossing_peer: market_peer._CrossingPeer,
) -> None:
    async def scenario() -> None:
        fulls = _Fulls()
        fulls.observe(monkeypatch)
        retained: list[
            tuple[TradeRecord, TradeReconcileEvidence, TradeRecord, tuple[TradeEffectKind, ...]]
        ] = []
        original = NativePaperProtectionRecords.retain_trade_completion

        def retain_then_cancel(
            records: NativePaperProtectionRecords,
            desk: ProtectionDesk,
            transition: tuple[
                TradeRecord, TradeReconcileEvidence, TradeRecord, tuple[TradeEffectKind, ...]
            ],
        ) -> None:
            original(records, desk, transition)
            retained.append(transition)
            if len(retained) == 1:
                task = asyncio.current_task()
                assert task is not None
                task.cancel()

        monkeypatch.setattr(
            NativePaperProtectionRecords, "retain_trade_completion", retain_then_cancel
        )
        async with market_cases._actual_primary(
            initial_inputs, monkeypatch, observe_cost=False
        ) as actual:
            trade_id = await _open_protected(actual, crossing_peer)
            await _cross_stop(actual, crossing_peer, monkeypatch, trade_id)
            case = actual.original.active.case
            owner = case.runtime.require_native_protection()._owner
            with pytest.raises(asyncio.CancelledError):
                await _close(actual, trade_id)
            assert len(retained) == 1
            assert TradeEffectKind.TRADE_COMPLETED in retained[0][3]
            assert await _rows(actual) == ((), ())
            assert not owner.pending
            assert not paper_protection_source.has_pending(case.financial)
            assert not owner.desk._checkpoint_failed
            await _close(actual, trade_id)
            assert case.runtime.require_native_protection()._owner is owner
            await _assert_original_completion(actual, fulls)

    asyncio.run(scenario())


def test_completion_append_sqlite_rollback_leaves_no_half_checkpoint_or_event(
    initial_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
    crossing_peer: market_peer._CrossingPeer,
) -> None:
    async def scenario() -> None:
        fulls = _Fulls()
        fulls.observe(monkeypatch)
        async with market_cases._actual_primary(
            initial_inputs, monkeypatch, observe_cost=False
        ) as actual:
            trade_id = await _open_protected(actual, crossing_peer)
            await _cross_stop(actual, crossing_peer, monkeypatch, trade_id)
            case = actual.original.active.case
            await case.paper.owner.run(
                lambda writer: writer.execute(
                    "CREATE TEMP TRIGGER completion_full_rollback BEFORE INSERT ON event_outbox "
                    "WHEN NEW.kind='TRADE_COMPLETED' BEGIN "
                    "SELECT RAISE(ABORT,'trade completion FULL rollback'); END"
                )
            )
            try:
                with pytest.raises(Exception, match="trade completion FULL rollback"):
                    await _close(actual, trade_id)
                assert fulls.rows
                assert await _rows(actual) == ((), ())
                assert (
                    await case.paper.owner.run(
                        lambda writer: writer.query(
                            "SELECT seq FROM audit_log WHERE action='TRADE_COMPLETED' OR "
                            "(action=? AND "
                            "json_type(payload_json,'$.trade_completion_json')='text')",
                            (protection_store.PROTECTION_CHECKPOINT_KIND,),
                        )
                    )
                    == []
                )
            finally:
                await case.paper.owner.run(
                    lambda writer: writer.execute("DROP TRIGGER completion_full_rollback")
                )
            desk = case.runtime.require_native_protection()._owner.desk
            assert not desk._checkpoint_failed
            await _close(actual, trade_id)
            await _assert_original_completion(actual, fulls)

    asyncio.run(scenario())


def test_reopened_original_paper_database_preserves_completion_once(
    initial_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
    crossing_peer: market_peer._CrossingPeer,
) -> None:
    async def scenario() -> None:
        fulls = _Fulls()
        fulls.observe(monkeypatch)
        async with market_cases._actual_primary(
            initial_inputs, monkeypatch, observe_cost=False
        ) as actual:
            trade_id = await _open_protected(actual, crossing_peer)
            await _cross_stop(actual, crossing_peer, monkeypatch, trade_id)
            await _close(actual, trade_id)
            await _assert_original_completion(actual, fulls)
            expected = await _rows(actual)
            case = actual.original.active.case
        await case.financial.quiesce_economic()
        await case.clock.quiesce()
        await case.runtime.close()
        assert case.runtime._job.physical_reaped
        with system_cases._same_actual_sqlite_store(initial_inputs) as reopened:
            store = reopened[3]
            owner = store._paper
            assert owner is not None
            assert owner is not case.paper.owner
            assert await owner.run(lambda writer: _publications(writer, owner.clock)) == expected

    asyncio.run(scenario())


def test_post_commit_error_retains_actual_completion_and_closed_cover(
    initial_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
    crossing_peer: market_peer._CrossingPeer,
) -> None:
    async def scenario() -> None:
        fulls = _Fulls()
        fulls.observe(monkeypatch)
        reconciliation = _ReconcileObserver()
        reconciliation.install(monkeypatch)
        committed: list[object] = []
        original = paper_protection_source.checkpoint_committed

        def fail_after_original_commit(
            source: NativePaperFinancialSource,
            captured: object,
            writer: WriterConnection,
            event_id: str,
        ) -> None:
            original(source, captured, writer, event_id)
            assert isinstance(captured, paper_protection_source._Checkpoint)
            if "trade_completion_json" in captured.payload and not committed:
                assert not writer.transaction_active
                committed.append(captured)
                raise OSError("original completion post-COMMIT observer failed")

        monkeypatch.setattr(
            paper_protection_source, "checkpoint_committed", fail_after_original_commit
        )
        async with market_cases._actual_primary(
            initial_inputs, monkeypatch, observe_cost=False
        ) as actual:
            trade_id = await _open_protected(actual, crossing_peer)
            await _cross_stop(actual, crossing_peer, monkeypatch, trade_id)
            case = actual.original.active.case
            with pytest.raises(OSError, match="original completion post-COMMIT observer failed"):
                await _close(actual, trade_id)
            committed_count = len(committed)
            assert committed_count == 1
            await _assert_original_completion(actual, fulls)
            protection = case.runtime.require_native_protection()
            desk = protection._owner.desk
            state = desk.cover(trade_id).trade.state
            open_quantity = desk.cover(trade_id).trade.open_quantity
            checkpoint_failed = desk._checkpoint_failed
            pending_count = len(protection._owner.pending)
            source_pending = paper_protection_source.has_pending(case.financial)
            diagnostics = (
                tuple(reconciliation.rows),
                _failure_diagnostics(protection._owner.failures),
            )
            assert state is TradeState.CLOSED
            assert open_quantity == 0
            assert not checkpoint_failed, diagnostics
            assert pending_count == 0, diagnostics
            assert not source_pending, diagnostics
            expected = await _rows(actual)
        await case.financial.quiesce_economic()
        await case.clock.quiesce()
        await case.runtime.close()
        assert case.runtime._job.physical_reaped
        with system_cases._same_actual_sqlite_store(initial_inputs) as reopened:
            owner = reopened[3]._paper
            assert owner is not None
            assert await owner.run(lambda writer: _publications(writer, owner.clock)) == expected

    asyncio.run(scenario())


def test_a_foreign_failed_call_keeps_its_debt_after_original_commit_reconciliation(
    initial_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
    crossing_peer: market_peer._CrossingPeer,
) -> None:
    """One original call settles; another Task's rejected native call stays unknown."""

    async def scenario() -> None:
        fulls = _Fulls()
        fulls.observe(monkeypatch)
        reconciliation = _ReconcileObserver()
        reconciliation.install(monkeypatch)
        injected: list[asyncio.Task[None]] = []
        original = paper_protection_source.checkpoint_protection

        async def checkpoint_with_other_failed_call(
            records: NativePaperProtectionRecords, desk: ProtectionDesk, trade_id: str
        ) -> None:
            stage = paper_protection_source.protection_stage(records)
            if stage.completion is not None and not injected:
                # The other Task has no original stage; the real native owner rejects it.
                foreign = asyncio.create_task(desk._checkpoint(desk.cover(trade_id)))
                injected.append(foreign)
                with pytest.raises(InvalidCommit, match="ORIGINAL_DEBT_STAGE_REQUIRED"):
                    await foreign
                checkpoint_failed = desk._checkpoint_failed
                failure_generation = desk._checkpoint_failure_generation
                assert checkpoint_failed
                assert failure_generation == 1
                # This call was already admitted before the concurrent failure. Its
                # own physical COMMIT does not discharge the other Task's debt.
                await original(records, desk, trade_id)
                raise OSError("original checkpoint observer failed beside foreign debt")
            await original(records, desk, trade_id)

        monkeypatch.setattr(
            paper_protection_source, "checkpoint_protection", checkpoint_with_other_failed_call
        )
        async with market_cases._actual_primary(
            initial_inputs, monkeypatch, observe_cost=False
        ) as actual:
            trade_id = await _open_protected(actual, crossing_peer)
            await _cross_stop(actual, crossing_peer, monkeypatch, trade_id)
            case = actual.original.active.case
            with pytest.raises(OSError, match="original checkpoint observer failed beside"):
                await _close(actual, trade_id)
            injected_count = len(injected)
            assert injected_count == 1
            injected_done = injected[0].done()
            assert injected_done
            await _assert_original_completion(actual, fulls)
            desk = case.runtime.require_native_protection()._owner.desk
            state, generation, checkpoint_failed = (
                desk.cover(trade_id).trade.state,
                desk._checkpoint_failure_generation,
                desk._checkpoint_failed,
            )
            assert state is TradeState.CLOSED
            assert generation == 2
            assert checkpoint_failed
            with pytest.raises(ProtectionError, match="CHECKPOINT_UNCONFIRMED"):
                await desk._checkpoint(desk.cover(trade_id))
            generation_after_refusal = desk._checkpoint_failure_generation
            owner = case.runtime.require_native_protection()._owner
            pending_count = len(owner.pending)
            source_pending = paper_protection_source.has_pending(case.financial)
            diagnostics = (tuple(reconciliation.rows), _failure_diagnostics(owner.failures))
            assert generation_after_refusal == 2
            assert pending_count == 0, diagnostics
            assert not source_pending, diagnostics

    asyncio.run(scenario())


@dataclass(slots=True)
class _ActualCommittedCuts:
    rows: list[tuple[PaperProtectionOrigin, ProtectionCheckpointCut, bool]] = field(
        default_factory=list
    )

    def install(self, monkeypatch: pytest.MonkeyPatch) -> None:
        original = paper_protection_source.checkpoint_committed

        def committed(
            source: NativePaperFinancialSource,
            captured: object,
            writer: WriterConnection,
            event_id: str,
        ) -> None:
            original(source, captured, writer, event_id)
            if isinstance(captured, paper_protection_source._Checkpoint):
                cut = captured.stage.committed_cut
                if cut is not None:
                    self.rows.append(
                        (captured.stage.origin, cut, "trade_completion_json" in captured.payload)
                    )

        monkeypatch.setattr(paper_protection_source, "checkpoint_committed", committed)


async def _actual_checked_cut(
    actual: _ActualSettingChain, origin: PaperProtectionOrigin
) -> ProtectionCheckpointCut:
    paper = actual.original.active.case.paper
    deadline = market_cases._deadline(actual)
    result = await paper.owner.run(
        lambda writer: protection_store.checkpoint_recovery_cut(
            paper, writer, origin, deadline_ns=deadline
        )
    )
    if result is None:
        raise AssertionError("original committed checkpoint required")
    return result


def test_original_closed_cover_recovery_requires_its_complete_checked_fill_cut(
    initial_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
    crossing_peer: market_peer._CrossingPeer,
) -> None:
    """Genuine complete-cut replay, different-cut rejection and actual missing projection."""

    async def scenario() -> None:
        observed, fulls = _ActualCommittedCuts(), _Fulls()
        observed.install(monkeypatch)
        fulls.observe(monkeypatch)
        async with market_cases._actual_primary(
            initial_inputs, monkeypatch, observe_cost=False
        ) as actual:
            trade_id = await _open_protected(actual, crossing_peer)
            opening_origin = observed.rows[-1][0]
            opening_cut = await _actual_checked_cut(actual, opening_origin)
            await _cross_stop(actual, crossing_peer, monkeypatch, trade_id)
            await _close(actual, trade_id)
            (origin, callback_cut, _completed) = next(row for row in observed.rows if row[2])
            closed_cut = await _actual_checked_cut(actual, origin)
            owner = actual.original.active.case.runtime.require_native_protection()._owner
            verify_ms = protection_records.original_verify_deadline_ms(origin)
            restored = protection_records.decode_cover(
                closed_cut.image,
                origin,
                current_boot_id=owner.engine._boot_id,
                verify_deadline_ms=verify_ms,
                checkpoint_cut=closed_cut,
            )
            state, reduced_quantity, fill_ids = (
                restored.trade.state,
                restored.trade.reduced_quantity,
                restored.trade.fill_ids,
            )
            projection = closed_cut.fill_projection
            if projection is None:
                raise AssertionError("actual checked native fill projection required")
            original_binding = protection_records.initial_binding(
                origin, current_boot_id=owner.engine._boot_id, verify_deadline_ms=verify_ms
            )[0]
            same_binding = restored.binding == original_binding
            wanted_ids = set(projection.fill_ids)
            saved = fulls.rows[-1][2]
            actual_native_ids = tuple(
                (row.fill.order_id, row.fill.trade_id)
                for row in saved.transition.fills
                if (row.fill.order_id, row.fill.trade_id) in wanted_ids
            )
            assert projection.native_fill_ids == actual_native_ids
            assert state is TradeState.CLOSED
            assert reduced_quantity > 0
            assert reduced_quantity == projection.reduced_quantity
            assert fill_ids == projection.fill_ids
            assert same_binding
            with pytest.raises(InvalidCommit, match="ORIGINAL_CHECKPOINT_IMAGE_CHANGED"):
                protection_records.decode_cover(
                    closed_cut.image,
                    origin,
                    current_boot_id=owner.engine._boot_id,
                    verify_deadline_ms=verify_ms,
                    checkpoint_cut=opening_cut,
                )
            with pytest.raises(InvalidCommit, match="ORIGINAL_CHECKPOINT_LEDGER_REQUIRED"):
                protection_records.decode_cover(
                    callback_cut.image,
                    origin,
                    current_boot_id=owner.engine._boot_id,
                    verify_deadline_ms=verify_ms,
                    checkpoint_cut=callback_cut,
                )

    asyncio.run(scenario())
