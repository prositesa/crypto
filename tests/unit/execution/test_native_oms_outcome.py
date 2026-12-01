"""Actual native TX1 -> OMS financial outcomes, with declared synthetic stream facts.

No exchange, Guard/Recon effect consumer, sender, read authority or LIVE admission
is composed. The complete native decision/cash/context survives every fill.
"""

import asyncio
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.execution.test_native_tx1 import dispatch_data, publication
from tests.unit.execution.test_oms import audit_head, evidence_count, outbox, stored_order
from tests.unit.execution.test_oms_fills import FillRig, event_copy, fill_count, fill_evidence
from tests.unit.execution.test_order_table import native, order
from tests.unit.execution.test_reservations_handoff import HandoffRig, clock_config, handoff_rig
from trader.execution.oms import OMS, OmsConflictError, OmsEffectError
from trader.risk.durable_state import decode_state
from trader.risk.inputs import RepositoryClock
from trader.risk.memory_store import InvalidCommit, Stale
from trader.risk.prepared import EntryCommitted
from trader.store import core_database_settings
from trader.store.journal_db import key_text
from trader.store.repos.base import load_row
from trader.store.repos.models import DispatchRow
from trader.store.repos.risk_publication import RiskPublicationRepository
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service.oms_publication import NativeOmsPublication
from trader.sys.service.risk_wiring import DurableRiskPublication
from trader_domain.clock import ManualClock
from trader_domain.exchange_models import OrderStatus
from trader_domain.exec_journal import note_payload
from trader_domain.exec_machine import (
    EffectKind,
    EvidenceSource,
    LocalAction,
    LocalEvidence,
    OrderEvidence,
    OrderState,
)
from trader_domain.outcomes import ClassifiedWriteOutcome, OutcomeClass
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_ports import AuditWriteError
from trader_domain.risk_reservations import ReservationPhase, empty_ledger
from trader_domain.venue_models import VenueResult


@dataclass(frozen=True, slots=True)
class NativeFillRig:
    risk: HandoffRig
    fill: FillRig
    publisher: NativeOmsPublication


@contextmanager
def native_fill_rig(tmp_path: Path) -> Iterator[NativeFillRig]:
    with handoff_rig(tmp_path, requested_leverage=1) as risk:
        entry = publication(risk)

        async def commit() -> EntryCommitted:
            async with risk.engine.prepare_entry(risk.world.intents[0]) as prepared:
                result = entry.commit(prepared, dispatch_data(prepared))
                assert isinstance(result, EntryCommitted)
                return result

        accepted = asyncio.run(commit())
        record = accepted.dispatch
        assert record is not None
        assert record.quantity is not None
        assert record.client_id is not None
        journal = risk.runtime.journal
        journal.mark_sent(record.key)
        oms = OMS(journal)
        sent = order(
            quantity=record.quantity,
            client_id=record.client_id,
            scope=record.scope,
            key=record.instrument,
            family=record.family,
        )
        ack = oms.acknowledge(
            record.key,
            sent,
            native(sent, OrderStatus.NEW, source=EvidenceSource.QUERY, exchange_ms=1000),
        )
        snapshot = risk.durable.repository.read(RiskBook.LIVE)
        assert snapshot is not None
        fill = FillRig(risk.runtime, journal, oms, record, ack.order, snapshot.ledger)
        yield NativeFillRig(risk, fill, NativeOmsPublication(oms, risk.durable))


def financial_count(current: NativeFillRig) -> int:
    rows = current.fill.journal.owner.call(
        lambda writer: writer.query("SELECT seq FROM risk_publication")
    )
    return len(rows)


def assert_current(current: NativeFillRig) -> None:
    stored = RiskPublicationRepository(current.fill.journal.owner).load()
    assert stored is not None
    assert stored.snapshot == current.risk.durable.repository.financial_snapshot()
    assert current.risk.durable.is_durable() is True


def partial(current: NativeFillRig) -> OrderEvidence:
    return fill_evidence(current.fill, delta=current.fill.order.quantity / 4)


@pytest.mark.parametrize("complete", [False, True])
def test_native_fill_commits_original_effects_and_complete_financial_successors(
    tmp_path: Path, *, complete: bool
) -> None:
    with native_fill_rig(tmp_path) as current:
        before = decode_state(current.risk.durable.repository.financial_snapshot())
        count = financial_count(current)
        out = outbox(current.fill)
        evidence = (
            fill_evidence(current.fill, OrderStatus.FILLED, current.fill.order.quantity)
            if complete
            else partial(current)
        )
        result = current.publisher.fill(current.fill.dispatch.key, current.fill.order, evidence)
        steps = 2 if complete else 1
        assert not result.duplicate
        assert result.order.state is (
            OrderState.FILLED if complete else OrderState.PARTIALLY_FILLED
        )
        assert tuple(effect.kind for effect in result.effects) == (
            EffectKind.PROTECT_FILL,
            EffectKind.VERIFY_ORDER,
        )
        assert evidence.event is not None
        assert result.effects[0].quantity == evidence.event.last_quantity
        assert financial_count(current) == count + steps
        after = decode_state(current.risk.durable.repository.financial_snapshot())
        assert after == replace(
            before,
            books=(
                replace(
                    before.books[0], revision=before.books[0].revision + steps, ledger=result.ledger
                ),
            ),
        )
        assert after.receipts
        assert after.books[0].cash_holds
        assert after.receipts == before.receipts
        assert after.contexts == before.contexts
        assert after.records == before.records
        assert result.ledger.items[0].phase is (
            ReservationPhase.TERMINAL_PENDING_RECONCILIATION
            if complete
            else ReservationPhase.DISPATCHED
        )
        assert fill_count(current.fill) == 1
        assert evidence_count(current.fill) == 2  # Original ACK plus exactly one fill.
        events = outbox(current.fill)
        assert len(events) == len(out) + 1
        assert events[-1].payload["effects"] == [
            {"kind": "PROTECT_FILL", "quantity": str(evidence.event.last_quantity)},
            {"kind": "VERIFY_ORDER", "quantity": None},
        ]
        assert_current(current)


@pytest.mark.parametrize("later_receive", [False, True])
def test_native_duplicate_uses_committed_effects_without_financial_or_sql_replay(
    tmp_path: Path, *, later_receive: bool
) -> None:
    with native_fill_rig(tmp_path) as current:
        evidence = partial(current)
        first = current.publisher.fill(current.fill.dispatch.key, current.fill.order, evidence)
        if later_receive:
            assert evidence.event is not None
            assert evidence.event.last_quantity is not None
            evidence = fill_evidence(
                replace(current.fill, order=first.order),
                delta=evidence.event.last_quantity,
                observed=13_000_000_000,
            )
        before = current.risk.durable.repository.financial_snapshot()
        previous = stored_order(current.fill), audit_head(current.fill), outbox(current.fill)
        count = financial_count(current)
        again = current.publisher.fill(current.fill.dispatch.key, first.order, evidence)
        assert again.duplicate
        assert again.effects == first.effects
        assert again.ledger == first.ledger
        assert current.risk.durable.repository.financial_snapshot() == before
        assert financial_count(current) == count
        assert (
            stored_order(current.fill),
            audit_head(current.fill),
            outbox(current.fill),
        ) == previous
        assert fill_count(current.fill) == 1
        assert evidence_count(current.fill) == 2
        assert_current(current)


@pytest.mark.parametrize("stage", ["fill", "order", "outbox", "last_financial_checkpoint"])
def test_actual_sql_failure_rolls_back_order_h1_effects_and_all_financial_steps(
    tmp_path: Path, stage: str
) -> None:
    with native_fill_rig(tmp_path) as current:
        before = current.risk.durable.repository.financial_snapshot()
        previous = stored_order(current.fill), audit_head(current.fill), outbox(current.fill)
        count = financial_count(current)
        owner = current.fill.journal.owner
        tables = {
            "fill": "fill",
            "order": "'order'",
            "outbox": "event_outbox",
            "last_financial_checkpoint": "risk_publication",
        }
        action = "UPDATE" if stage == "order" else "INSERT"
        condition = (
            " WHEN NEW.seq > " + str(count + 1) if stage == "last_financial_checkpoint" else ""
        )
        owner.call(
            lambda writer: writer.execute(
                "CREATE TRIGGER synthetic_native_fill_failure BEFORE "
                + action
                + " ON "
                + tables[stage]
                + condition
                + " BEGIN SELECT RAISE(ABORT,'synthetic native OMS failure'); END"
            )
        )
        try:
            with pytest.raises(
                AuditWriteError, match="native FULL OMS outcome Store did not commit"
            ):
                current.publisher.fill(
                    current.fill.dispatch.key,
                    current.fill.order,
                    fill_evidence(current.fill, OrderStatus.FILLED, current.fill.order.quantity),
                )
            assert current.risk.durable.repository.financial_snapshot() == before
            assert financial_count(current) == count
            assert (
                stored_order(current.fill),
                audit_head(current.fill),
                outbox(current.fill),
            ) == previous
            assert fill_count(current.fill) == 0
            assert evidence_count(current.fill) == 1
            assert_current(current)
        finally:
            owner.call(lambda writer: writer.execute("DROP TRIGGER synthetic_native_fill_failure"))


def test_legacy_fill_cannot_split_an_existing_native_financial_publication(tmp_path: Path) -> None:
    with native_fill_rig(tmp_path) as current:
        before = current.risk.durable.repository.financial_snapshot()
        head = audit_head(current.fill)
        with pytest.raises(OmsConflictError, match="OMS_NATIVE_FINANCIAL_PUBLISHER_REQUIRED"):
            current.fill.oms.fill(current.fill.dispatch.key, current.fill.order, partial(current))
        assert fill_count(current.fill) == 0
        assert audit_head(current.fill) == head
        assert current.risk.durable.repository.financial_snapshot() == before
        assert_current(current)


def test_foreign_real_store_with_matching_native_state_cannot_publish_outcome(
    tmp_path: Path,
) -> None:
    (tmp_path / "one").mkdir()
    (tmp_path / "two").mkdir()
    with native_fill_rig(tmp_path / "one") as one, native_fill_rig(tmp_path / "two") as two:
        before_one = one.risk.durable.repository.financial_snapshot()
        before_two = two.risk.durable.repository.financial_snapshot()
        assert before_one == before_two
        with pytest.raises(OmsConflictError, match="OMS_NATIVE_SAME_FINANCIAL_WRITER_REQUIRED"):
            NativeOmsPublication(one.fill.oms, two.risk.durable)
        prepared = one.fill.oms.prepare_fill(one.fill.dispatch.key, one.fill.order, partial(one))
        with pytest.raises(
            InvalidCommit, match=r"^native durable outcome writer or Clock binding changed$"
        ):
            one.risk.durable.repository.commit_fill(prepared, two.publisher._outcome)
        assert one.risk.durable.repository.financial_snapshot() == before_one
        assert two.risk.durable.repository.financial_snapshot() == before_two
        assert fill_count(one.fill) == fill_count(two.fill) == 0


def test_postprepare_replacement_of_actual_oms_writer_is_refused(tmp_path: Path) -> None:
    (tmp_path / "one").mkdir()
    (tmp_path / "two").mkdir()
    with native_fill_rig(tmp_path / "one") as one, native_fill_rig(tmp_path / "two") as two:
        prepared = one.fill.oms.prepare_fill(one.fill.dispatch.key, one.fill.order, partial(one))
        owner = one.fill.oms._owner
        before = one.risk.durable.repository.financial_snapshot()
        try:
            one.fill.oms._owner = two.fill.journal.owner
            with pytest.raises(
                InvalidCommit, match=r"^native durable outcome writer or Clock binding changed$"
            ):
                one.risk.durable.repository.commit_fill(prepared, one.publisher._outcome)
        finally:
            one.fill.oms._owner = owner
        assert one.risk.durable.repository.financial_snapshot() == before
        assert fill_count(one.fill) == fill_count(two.fill) == 0
        assert_current(one)


def test_changed_native_trade_fact_refuses_before_any_financial_write(tmp_path: Path) -> None:
    with native_fill_rig(tmp_path) as current:
        evidence = partial(current)
        first = current.publisher.fill(current.fill.dispatch.key, current.fill.order, evidence)
        before = current.risk.durable.repository.financial_snapshot()
        head = audit_head(current.fill)
        assert evidence.event is not None
        conflicting = replace(evidence, event=event_copy(evidence.event, commission_asset="BUSD"))
        with pytest.raises(OmsConflictError, match="OMS_FILL_ID_CONFLICT"):
            current.publisher.fill(current.fill.dispatch.key, first.order, conflicting)
        assert current.risk.durable.repository.financial_snapshot() == before
        assert audit_head(current.fill) == head
        assert fill_count(current.fill) == 1
        assert_current(current)


def test_restart_recovers_financial_fill_and_original_effects_without_fresh_authority(
    tmp_path: Path,
) -> None:
    with native_fill_rig(tmp_path) as current:
        evidence = fill_evidence(current.fill, OrderStatus.FILLED, current.fill.order.quantity)
        first = current.publisher.fill(current.fill.dispatch.key, current.fill.order, evidence)
        before = current.risk.durable.repository.financial_snapshot()
        previous_order, previous_outbox = stored_order(current.fill), outbox(current.fill)
        count = financial_count(current)
        current.risk.runtime.close()
        later = ExecutionStoreRuntime(
            ManualClock(current.risk.world.inputs.now_utc_ns),
            journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )
        try:
            later.open_writer(
                core_database_settings(tmp_path, busy_timeout_ms=500), wait_for_dead_holder=True
            )
            financial = DurableRiskPublication(
                later.journal.owner,
                states=(current.risk.world.state,),
                ledgers=(empty_ledger(RiskBook.LIVE),),
                clock_config=clock_config(current.risk.world),
            )
            oms = OMS(later.journal)
            successor = NativeOmsPublication(oms, financial)
            assert RepositoryClock(financial.repository).now_utc_ns() is None
            latest = replace(
                current.fill,
                runtime=later,
                journal=later.journal,
                oms=oms,
                order=first.order,
                reservation=first.ledger,
            )
            startup_head = audit_head(latest)
            again = successor.fill(latest.dispatch.key, latest.order, evidence)
            assert again.duplicate
            assert again.effects == first.effects
            assert again.ledger == first.ledger
            assert financial.repository.financial_snapshot() == before
            assert stored_order(latest) == previous_order
            assert outbox(latest) == previous_outbox
            assert audit_head(latest) == startup_head
            assert fill_count(latest) == 1
            assert evidence_count(latest) == 2
            assert (
                len(
                    later.journal.owner.call(
                        lambda writer: writer.query("SELECT seq FROM risk_publication")
                    )
                )
                == count
            )
            assert financial.is_durable() is True
        finally:
            later.close()


def test_prepared_fill_loses_actual_native_ledger_cas_without_replaying_effects(
    tmp_path: Path,
) -> None:
    with native_fill_rig(tmp_path) as current:
        evidence = partial(current)
        prepared = current.fill.oms.prepare_fill(
            current.fill.dispatch.key, current.fill.order, evidence
        )
        first = current.publisher.fill(current.fill.dispatch.key, current.fill.order, evidence)
        before = current.risk.durable.repository.financial_snapshot()
        previous = audit_head(current.fill), outbox(current.fill)
        result = current.risk.durable.repository.commit_fill(prepared, current.publisher._outcome)
        assert isinstance(result, Stale)
        assert current.risk.durable.repository.financial_snapshot() == before
        assert (audit_head(current.fill), outbox(current.fill)) == previous
        assert fill_count(current.fill) == 1
        snapshot = current.risk.durable.repository.read(RiskBook.LIVE)
        assert snapshot is not None
        assert first.ledger == snapshot.ledger
        assert_current(current)


def test_partial_then_final_unique_fill_publishes_original_delta_and_terminal_atomically(
    tmp_path: Path,
) -> None:
    with native_fill_rig(tmp_path) as current:
        initial = financial_count(current)
        first_evidence = partial(current)
        first = current.publisher.fill(
            current.fill.dispatch.key, current.fill.order, first_evidence
        )
        latest = replace(current.fill, order=first.order, reservation=first.ledger)
        final_evidence = fill_evidence(
            latest, OrderStatus.FILLED, latest.order.quantity, "trade-final", 13_000_000_000
        )
        assert final_evidence.event is not None
        remaining = latest.order.quantity - latest.order.cumulative_quantity
        final_evidence = replace(
            final_evidence,
            event=event_copy(
                final_evidence.event, last_quantity=remaining, order_trade_time_ms=1200
            ),
        )
        final = current.publisher.fill(latest.dispatch.key, latest.order, final_evidence)
        assert final.order.state is OrderState.FILLED
        assert not final.duplicate
        assert final.effects[0].kind is EffectKind.PROTECT_FILL
        assert final.effects[0].quantity == remaining
        assert final.effects[1].kind is EffectKind.VERIFY_ORDER
        assert final.ledger.revision == first.ledger.revision + 2
        assert financial_count(current) == initial + 3
        assert fill_count(current.fill) == 2
        assert evidence_count(current.fill) == 3
        assert outbox(current.fill)[-1].kind == "ORDER_FILLED"
        assert_current(current)


@contextmanager
def native_sent_rig(tmp_path: Path) -> Iterator[NativeFillRig]:
    """Real native TX1/SENT with no fabricated ACK or exchange observation."""
    with handoff_rig(tmp_path, requested_leverage=1) as risk:
        entry = publication(risk)

        async def commit() -> EntryCommitted:
            async with risk.engine.prepare_entry(risk.world.intents[0]) as prepared:
                result = entry.commit(prepared, dispatch_data(prepared))
                assert isinstance(result, EntryCommitted)
                return result

        accepted = asyncio.run(commit())
        record = accepted.dispatch
        assert record is not None
        assert record.quantity is not None
        assert record.client_id is not None
        journal = risk.runtime.journal
        journal.mark_sent(record.key)
        oms = OMS(journal)
        sent = order(
            quantity=record.quantity,
            client_id=record.client_id,
            scope=record.scope,
            key=record.instrument,
            family=record.family,
        )
        snapshot = risk.durable.repository.read(RiskBook.LIVE)
        assert snapshot is not None
        current = FillRig(risk.runtime, journal, oms, record, sent, snapshot.ledger)
        yield NativeFillRig(risk, current, NativeOmsPublication(oms, risk.durable))


@contextmanager
def native_created_rig(tmp_path: Path) -> Iterator[NativeFillRig]:
    """Real native TX1 only: the order is CREATED and no tx2 was ever committed."""
    with handoff_rig(tmp_path, requested_leverage=1) as risk:
        entry = publication(risk)

        async def commit() -> EntryCommitted:
            async with risk.engine.prepare_entry(risk.world.intents[0]) as prepared:
                result = entry.commit(prepared, dispatch_data(prepared))
                assert isinstance(result, EntryCommitted)
                return result

        accepted = asyncio.run(commit())
        record = accepted.dispatch
        assert record is not None
        assert record.quantity is not None
        assert record.client_id is not None
        journal = risk.runtime.journal
        oms = OMS(journal)
        created = order(
            OrderState.CREATED,
            quantity=record.quantity,
            client_id=record.client_id,
            scope=record.scope,
            key=record.instrument,
            family=record.family,
        )
        snapshot = risk.durable.repository.read(RiskBook.LIVE)
        assert snapshot is not None
        current = FillRig(risk.runtime, journal, oms, record, created, snapshot.ledger)
        yield NativeFillRig(risk, current, NativeOmsPublication(oms, risk.durable))


def dispatch_row(current: NativeFillRig) -> DispatchRow:
    key = key_text(current.fill.dispatch.key)
    clock = current.fill.journal.clock
    row = current.fill.journal.owner.call(
        lambda writer: load_row(writer, DispatchRow, (key,), clock)
    )
    assert row is not None
    return row


def classified_evidence(current: NativeFillRig, outcome: OutcomeClass) -> OrderEvidence:
    return OrderEvidence(
        EvidenceSource.REST,
        current.fill.order.scope,
        current.fill.order.key,
        current.fill.order.family,
        current.fill.order.client_id,
        12_000_000_000,
        result=VenueResult(
            ClassifiedWriteOutcome(
                outcome,
                "synthetic:declared_write_observation",
                segment=current.fill.order.scope.segment,
            ),
            None,
        ),
    )


@pytest.mark.parametrize(
    "status", [OrderStatus.CANCELED, OrderStatus.EXPIRED, OrderStatus.REJECTED]
)
def test_native_zero_fill_terminal_releases_only_original_h1_in_one_financial_transaction(
    tmp_path: Path,
    status: OrderStatus,
) -> None:
    with native_fill_rig(tmp_path) as current:
        before = decode_state(current.risk.durable.repository.financial_snapshot())
        count = financial_count(current)
        evidence = native(current.fill.order, status, Decimal(0), exchange_ms=1200)
        result = current.publisher.outcome(current.fill.dispatch.key, current.fill.order, evidence)
        expected = {
            OrderStatus.CANCELED: (OrderState.CANCELED, "ORDER_CANCELED"),
            OrderStatus.EXPIRED: (OrderState.EXPIRED, "ORDER_EXPIRED"),
            OrderStatus.REJECTED: (OrderState.REJECTED, "ORDER_REJECTED"),
        }
        state, kind = expected[status]
        assert result.order.state is state
        assert not result.duplicate
        assert result.ledger.items[0].phase is ReservationPhase.RELEASED
        assert result.ledger.items[0].retained_units == 0
        assert result.ledger.items[0].known_filled_units == 0
        assert result.effects[0].kind is EffectKind.RELEASE_UNFILLED
        assert result.effects[0].quantity == current.fill.order.quantity
        after = decode_state(current.risk.durable.repository.financial_snapshot())
        assert after == replace(
            before,
            books=(
                replace(
                    before.books[0], revision=before.books[0].revision + 1, ledger=result.ledger
                ),
            ),
        )
        assert financial_count(current) == count + 1
        assert stored_order(current.fill).terminal_unfilled_qty == current.fill.order.quantity
        assert fill_count(current.fill) == 0
        assert evidence_count(current.fill) == 2
        assert outbox(current.fill)[-1].kind == kind
        assert_current(current)


def test_native_partial_fill_then_cancel_retains_known_filled_units_pending_reconciliation(
    tmp_path: Path,
) -> None:
    with native_fill_rig(tmp_path) as current:
        filled = current.publisher.fill(
            current.fill.dispatch.key, current.fill.order, partial(current)
        )
        before = decode_state(current.risk.durable.repository.financial_snapshot())
        evidence = native(
            filled.order, OrderStatus.CANCELED, filled.order.cumulative_quantity, exchange_ms=1200
        )
        result = current.publisher.outcome(current.fill.dispatch.key, filled.order, evidence)
        assert result.order.state is OrderState.CANCELED
        item = result.ledger.items[0]
        assert item.phase is ReservationPhase.TERMINAL_PENDING_RECONCILIATION
        assert item.retained_units == Fraction(filled.order.cumulative_quantity)
        assert item.known_filled_units == Fraction(filled.order.cumulative_quantity)
        assert result.effects[0].kind is EffectKind.RELEASE_UNFILLED
        assert (
            result.effects[0].quantity == filled.order.quantity - filled.order.cumulative_quantity
        )
        after = decode_state(current.risk.durable.repository.financial_snapshot())
        assert after == replace(
            before,
            books=(
                replace(
                    before.books[0], revision=before.books[0].revision + 1, ledger=result.ledger
                ),
            ),
        )
        assert fill_count(current.fill) == 1
        assert outbox(current.fill)[-1].kind == "ORDER_CANCELED"
        assert_current(current)


def test_actual_indeterminate_observation_keeps_whole_h1_and_durable_unknown_obligations(
    tmp_path: Path,
) -> None:
    with native_sent_rig(tmp_path) as current:
        count = financial_count(current)
        evidence = classified_evidence(current, OutcomeClass.INDETERMINATE)
        result = current.publisher.outcome(current.fill.dispatch.key, current.fill.order, evidence)
        assert result.order.state is OrderState.UNKNOWN
        item = result.ledger.items[0]
        assert item.phase is ReservationPhase.UNKNOWN
        assert item.retained_units == Fraction(current.fill.order.quantity)
        assert item.known_filled_units == 0
        assert tuple(effect.kind for effect in result.effects) == (
            EffectKind.FREEZE_ENTRY,
            EffectKind.KEEP_RESERVATION,
            EffectKind.VERIFY_ORDER,
        )
        assert outbox(current.fill)[-1].kind == "ORDER_OUTCOME_UNKNOWN"
        assert outbox(current.fill)[-1].payload["effects"] == [
            {"kind": "FREEZE_ENTRY", "quantity": None},
            {"kind": "KEEP_RESERVATION", "quantity": None},
            {"kind": "VERIFY_ORDER", "quantity": None},
        ]
        assert financial_count(current) == count + 1
        assert fill_count(current.fill) == 0
        assert evidence_count(current.fill) == 1
        assert_current(current)


def test_actual_definitive_no_snapshot_rejection_releases_no_fill_without_fake_ack(
    tmp_path: Path,
) -> None:
    with native_sent_rig(tmp_path) as current:
        evidence = classified_evidence(current, OutcomeClass.REJECTED)
        result = current.publisher.outcome(current.fill.dispatch.key, current.fill.order, evidence)
        assert result.order.state is OrderState.REJECTED
        assert result.ledger.items[0].phase is ReservationPhase.RELEASED
        assert result.ledger.items[0].retained_units == 0
        assert tuple(effect.kind for effect in result.effects) == (
            EffectKind.RELEASE_RESERVATION,
            EffectKind.INTENT_FAILED,
        )
        assert outbox(current.fill)[-1].kind == "ORDER_REJECTED"
        assert fill_count(current.fill) == 0
        assert_current(current)


@pytest.mark.parametrize("mode", ["terminal", "unknown"])
def test_committed_order_outcome_and_obligations_survive_duplicate_and_reopen_without_replay(
    tmp_path: Path,
    mode: str,
) -> None:
    with native_sent_rig(tmp_path) as current:
        evidence = (
            classified_evidence(current, OutcomeClass.INDETERMINATE)
            if mode == "unknown"
            else native(current.fill.order, OrderStatus.CANCELED, Decimal(0), exchange_ms=1200)
        )
        first = current.publisher.outcome(current.fill.dispatch.key, current.fill.order, evidence)
        before = current.risk.durable.repository.financial_snapshot()
        previous = stored_order(current.fill), outbox(current.fill), audit_head(current.fill)
        count = financial_count(current)
        again = current.publisher.outcome(current.fill.dispatch.key, first.order, evidence)
        assert again.duplicate
        assert again.effects == first.effects
        assert again.ledger == first.ledger
        assert (
            stored_order(current.fill),
            outbox(current.fill),
            audit_head(current.fill),
        ) == previous
        current.risk.runtime.close()
        later = ExecutionStoreRuntime(
            ManualClock(current.risk.world.inputs.now_utc_ns),
            journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )
        try:
            later.open_writer(
                core_database_settings(tmp_path, busy_timeout_ms=500), wait_for_dead_holder=True
            )
            financial = DurableRiskPublication(
                later.journal.owner,
                states=(current.risk.world.state,),
                ledgers=(empty_ledger(RiskBook.LIVE),),
                clock_config=clock_config(current.risk.world),
            )
            oms = OMS(later.journal)
            successor = NativeOmsPublication(oms, financial)
            latest = replace(
                current.fill,
                runtime=later,
                journal=later.journal,
                oms=oms,
                order=first.order,
                reservation=first.ledger,
            )
            startup = audit_head(latest)
            recovered = successor.outcome(latest.dispatch.key, latest.order, evidence)
            assert recovered.duplicate
            assert recovered.effects == first.effects
            assert recovered.ledger == first.ledger
            assert stored_order(latest) == previous[0]
            assert outbox(latest) == previous[1]
            assert audit_head(latest) == startup
            assert financial.repository.financial_snapshot() == before
            assert RepositoryClock(financial.repository).now_utc_ns() is None
            assert (
                len(
                    later.journal.owner.call(
                        lambda writer: writer.query("SELECT seq FROM risk_publication")
                    )
                )
                == count
            )
            assert financial.is_durable() is True
        finally:
            later.close()


@pytest.mark.parametrize("stage", ["order", "outbox", "last_checkpoint"])
def test_actual_unknown_sql_failure_rolls_back_whole_outcome_and_financial_state(
    tmp_path: Path,
    stage: str,
) -> None:
    with native_sent_rig(tmp_path) as current:
        before = current.risk.durable.repository.financial_snapshot()
        previous = stored_order(current.fill), outbox(current.fill), audit_head(current.fill)
        count = financial_count(current)
        owner = current.fill.journal.owner
        table = {
            "order": "'order'",
            "outbox": "event_outbox",
            "last_checkpoint": "risk_publication",
        }[stage]
        action = "UPDATE" if stage == "order" else "INSERT"
        owner.call(
            lambda writer: writer.execute(
                "CREATE TRIGGER synthetic_native_outcome_failure BEFORE "
                + action
                + " ON "
                + table
                + " BEGIN SELECT RAISE(ABORT,'synthetic native outcome failure'); END"
            )
        )
        try:
            with pytest.raises(
                AuditWriteError, match="native FULL OMS order outcome Store did not commit"
            ):
                current.publisher.outcome(
                    current.fill.dispatch.key,
                    current.fill.order,
                    classified_evidence(current, OutcomeClass.INDETERMINATE),
                )
            assert current.risk.durable.repository.financial_snapshot() == before
            assert financial_count(current) == count
            assert (
                stored_order(current.fill),
                outbox(current.fill),
                audit_head(current.fill),
            ) == previous
            assert evidence_count(current.fill) == 0
            assert_current(current)
        finally:
            owner.call(
                lambda writer: writer.execute("DROP TRIGGER synthetic_native_outcome_failure")
            )


def test_aggregate_terminal_cumulative_cannot_create_an_unwitnessed_fill(tmp_path: Path) -> None:
    with native_fill_rig(tmp_path) as current:
        before = current.risk.durable.repository.financial_snapshot()
        previous = stored_order(current.fill), outbox(current.fill), audit_head(current.fill)
        evidence = native(
            current.fill.order,
            OrderStatus.CANCELED,
            current.fill.order.quantity / 2,
            exchange_ms=1200,
        )
        with pytest.raises(OmsConflictError, match="REQUIRES_UNIQUE_NATIVE_FILLS"):
            current.publisher.outcome(current.fill.dispatch.key, current.fill.order, evidence)
        assert current.risk.durable.repository.financial_snapshot() == before
        assert (
            stored_order(current.fill),
            outbox(current.fill),
            audit_head(current.fill),
        ) == previous
        assert fill_count(current.fill) == 0


def test_foreign_actual_writer_cannot_publish_prepared_native_order_outcome(tmp_path: Path) -> None:
    (tmp_path / "one").mkdir()
    (tmp_path / "two").mkdir()
    with native_sent_rig(tmp_path / "one") as one, native_sent_rig(tmp_path / "two") as two:
        before_one = one.risk.durable.repository.financial_snapshot()
        before_two = two.risk.durable.repository.financial_snapshot()
        evidence = classified_evidence(one, OutcomeClass.INDETERMINATE)
        prepared = one.fill.oms.prepare_order_outcome(
            one.fill.dispatch.key, one.fill.order, evidence
        )
        with pytest.raises(
            InvalidCommit, match=r"^native durable outcome writer or Clock binding changed$"
        ):
            one.risk.durable.repository.commit_order_outcome(prepared, two.publisher._order_outcome)
        assert one.risk.durable.repository.financial_snapshot() == before_one
        assert two.risk.durable.repository.financial_snapshot() == before_two
        assert evidence_count(one.fill) == evidence_count(two.fill) == 0


def test_prepared_native_order_outcome_loses_ledger_cas_without_effect_replay(
    tmp_path: Path,
) -> None:
    with native_sent_rig(tmp_path) as current:
        evidence = classified_evidence(current, OutcomeClass.INDETERMINATE)
        prepared = current.fill.oms.prepare_order_outcome(
            current.fill.dispatch.key, current.fill.order, evidence
        )
        current.publisher.outcome(current.fill.dispatch.key, current.fill.order, evidence)
        before = current.risk.durable.repository.financial_snapshot()
        previous = outbox(current.fill), audit_head(current.fill)
        result = current.risk.durable.repository.commit_order_outcome(
            prepared, current.publisher._order_outcome
        )
        assert isinstance(result, Stale)
        assert current.risk.durable.repository.financial_snapshot() == before
        assert (outbox(current.fill), audit_head(current.fill)) == previous


def test_prepared_native_write_retains_exact_subtype_metadata_and_canonical_journal_identity(
    tmp_path: Path,
) -> None:
    with native_sent_rig(tmp_path) as current:
        base = classified_evidence(current, OutcomeClass.INDETERMINATE)
        assert base.result is not None
        evidence = replace(
            base,
            result=replace(
                base.result,
                outcome=ClassifiedWriteOutcome(
                    OutcomeClass.INDETERMINATE,
                    "synthetic:all_native_write_metadata",
                    segment=current.fill.order.scope.segment,
                    reason_code=RiskCode.INDETERMINATE,
                    needs_clock_resync=True,
                    retry_after_ms=200,
                ),
            ),
        )
        prepared = current.fill.oms.prepare_order_outcome(
            current.fill.dispatch.key, current.fill.order, evidence
        )
        copied = prepared.data.evidence
        assert type(copied) is OrderEvidence
        assert evidence.result is not None
        assert copied.result is not None
        assert type(copied.result.outcome) is ClassifiedWriteOutcome
        assert copied.result.outcome == evidence.result.outcome
        assert copied.result.outcome.segment is current.fill.order.scope.segment
        assert copied.result.outcome.reason_code is RiskCode.INDETERMINATE
        assert copied.result.outcome.needs_clock_resync is True
        assert copied.result.outcome.retry_after_ms == 200
        assert note_payload(current.fill.dispatch.key, copied) == note_payload(
            current.fill.dispatch.key, evidence
        )
        # The copy is detached; mutating returned metadata cannot alter the seal.
        object.__setattr__(copied.result.outcome, "retry_after_ms", 400)
        fresh = prepared.data.evidence
        assert type(fresh) is OrderEvidence
        assert fresh.result is not None
        assert type(fresh.result.outcome) is ClassifiedWriteOutcome
        assert fresh.result.outcome.retry_after_ms == 200
        assert note_payload(current.fill.dispatch.key, fresh) == note_payload(
            current.fill.dispatch.key, evidence
        )


def test_prepared_native_write_seal_covers_subtype_only_metadata_before_any_store_effect(
    tmp_path: Path,
) -> None:
    with native_sent_rig(tmp_path) as current:
        evidence = classified_evidence(current, OutcomeClass.INDETERMINATE)
        prepared = current.fill.oms.prepare_order_outcome(
            current.fill.dispatch.key, current.fill.order, evidence
        )
        before = current.risk.durable.repository.financial_snapshot()
        previous = outbox(current.fill), audit_head(current.fill)
        assert evidence.result is not None
        assert type(evidence.result.outcome) is ClassifiedWriteOutcome
        object.__setattr__(evidence.result.outcome, "retry_after_ms", 999)
        with pytest.raises(ValueError, match="preparation owner or data changed"):
            current.risk.durable.repository.commit_order_outcome(
                prepared, current.publisher._order_outcome
            )
        assert current.risk.durable.repository.financial_snapshot() == before
        assert (outbox(current.fill), audit_head(current.fill)) == previous
        assert evidence_count(current.fill) == 0


@pytest.mark.parametrize("action", [LocalAction.NOT_SENT, LocalAction.RESTART_NO_TX2])
def test_never_sent_created_order_is_rejected_and_releases_its_reservation_atomically(
    tmp_path: Path, action: LocalAction
) -> None:
    """O2: a CREATED order that never reached tx2 ends REJECTED(NOT_SENT) in one FULL
    transaction with its dispatch row, the reservation release, audit and outbox."""
    with native_created_rig(tmp_path) as current:
        before = decode_state(current.risk.durable.repository.financial_snapshot())
        count = financial_count(current)
        assert dispatch_row(current).state == "CREATED"
        assert current.fill.order.state is OrderState.CREATED
        assert before.books[0].ledger.items[0].retained_units == Fraction(
            current.fill.order.quantity
        )
        fact = LocalEvidence(action, 11_000_000_000)
        result = current.publisher.outcome(current.fill.dispatch.key, current.fill.order, fact)
        assert result.order.state is OrderState.REJECTED
        assert not result.duplicate
        assert tuple(effect.kind for effect in result.effects) == (
            EffectKind.INTENT_FAILED,
            EffectKind.RELEASE_RESERVATION,
        )
        item = result.ledger.items[0]
        assert item.phase is ReservationPhase.RELEASED
        assert item.retained_units == 0
        assert item.known_filled_units == 0
        after = decode_state(current.risk.durable.repository.financial_snapshot())
        assert after == replace(
            before,
            books=(
                replace(
                    before.books[0], revision=before.books[0].revision + 1, ledger=result.ledger
                ),
            ),
        )
        assert financial_count(current) == count + 1
        row = dispatch_row(current)
        assert (row.state, row.outcome_class, row.exchange_id) == ("NOT_SENT", "NOT_SENT", None)
        assert row.sent_utc_ns is None
        stored = stored_order(current.fill)
        assert stored.state == "REJECTED"
        assert stored.terminal_unfilled_qty == current.fill.order.quantity
        assert outbox(current.fill)[-1].kind == "ORDER_REJECTED"
        assert fill_count(current.fill) == 0
        assert_current(current)
        again = current.publisher.outcome(current.fill.dispatch.key, current.fill.order, fact)
        assert again.duplicate
        assert again.order == result.order
        assert again.effects == result.effects
        assert financial_count(current) == count + 1
        assert current.fill.journal.claim_sent(current.fill.dispatch) is False
        assert dispatch_row(current).state == "NOT_SENT"


@pytest.mark.parametrize(
    "action",
    [LocalAction.TX2_COMMITTED, LocalAction.CANCEL_SENT, LocalAction.RESTART_UNRESOLVED],
)
def test_only_never_sent_local_facts_can_publish_a_created_outcome(
    tmp_path: Path, action: LocalAction
) -> None:
    with native_created_rig(tmp_path) as current:
        count = financial_count(current)
        with pytest.raises(OmsEffectError):
            current.publisher.outcome(
                current.fill.dispatch.key,
                current.fill.order,
                LocalEvidence(action, 11_000_000_000),
            )
        assert financial_count(current) == count
        assert dispatch_row(current).state == "CREATED"
        assert stored_order(current.fill).state == "CREATED"


def test_never_sent_fact_cannot_reject_an_order_already_handed_to_the_gate(
    tmp_path: Path,
) -> None:
    with native_sent_rig(tmp_path) as current:
        count = financial_count(current)
        with pytest.raises(OmsEffectError):
            current.publisher.outcome(
                current.fill.dispatch.key,
                current.fill.order,
                LocalEvidence(LocalAction.NOT_SENT, 11_000_000_000),
            )
        assert financial_count(current) == count
        assert dispatch_row(current).state == "SENT"


@pytest.mark.parametrize(
    ("outcome", "state", "dispatch"),
    [
        (OutcomeClass.REJECTED, OrderState.REJECTED, ("OUTCOME", "REJECTED")),
        (OutcomeClass.NOT_SENT, OrderState.REJECTED, ("OUTCOME", "NOT_SENT")),
        (OutcomeClass.INDETERMINATE, OrderState.UNKNOWN, ("SENT", None)),
    ],
)
def test_terminal_outcome_closes_the_sent_dispatch_and_unknown_keeps_it_open(
    tmp_path: Path, outcome: OutcomeClass, state: OrderState, dispatch: tuple[str, str | None]
) -> None:
    with native_sent_rig(tmp_path) as current:
        evidence = classified_evidence(current, outcome)
        result = current.publisher.outcome(current.fill.dispatch.key, current.fill.order, evidence)
        assert result.order.state is state
        row = dispatch_row(current)
        assert (row.state, row.outcome_class) == dispatch
        assert row.exchange_id is None


@pytest.mark.parametrize("complete", [False, True])
def test_final_fill_closes_the_dispatch_with_the_exchange_order_id(
    tmp_path: Path, *, complete: bool
) -> None:
    with native_fill_rig(tmp_path) as current:
        evidence = (
            fill_evidence(current.fill, OrderStatus.FILLED, current.fill.order.quantity)
            if complete
            else partial(current)
        )
        result = current.publisher.fill(current.fill.dispatch.key, current.fill.order, evidence)
        row = dispatch_row(current)
        if complete:
            assert result.order.state is OrderState.FILLED
            assert result.order.order_id is not None
            assert (row.state, row.outcome_class, row.exchange_id) == (
                "OUTCOME",
                None,
                result.order.order_id,
            )
        else:
            assert (row.state, row.outcome_class, row.exchange_id) == ("SENT", None, None)
