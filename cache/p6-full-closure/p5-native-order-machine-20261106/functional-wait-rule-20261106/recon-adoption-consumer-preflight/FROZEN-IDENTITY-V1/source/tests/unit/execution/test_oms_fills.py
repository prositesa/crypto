"""Real Store fill/reservation outcomes with exact synthetic stream facts."""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from decimal import Decimal
from pathlib import Path
from typing import NoReturn

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.execution.test_journal_model import make_record
from tests.unit.execution.test_oms import Rig, audit_head, evidence_count, outbox, stored_order
from tests.unit.execution.test_order_table import native, order
from tests.unit.risk.input_support import make_reservation
from tests.unit.risk.support import TRADE_ID
from trader.execution.oms import OMS, OmsConflictError, OmsEffectError
from trader.store import core_database_settings
from trader.store.connection import WriterConnection
from trader.store.journal_db import key_text
from trader.store.repos.base import load_row
from trader.store.repos.models import RiskReservationRow
from trader.store.repos.reservations import ReservationRepository, last_snapshot, ledger_from_data
from trader.store.runtime import ExecutionStoreRuntime
from trader_domain.clock import ManualClock
from trader_domain.exchange_models import OrderStatus
from trader_domain.exec_machine import EffectKind, EvidenceSource, OrderEvidence, OrderState
from trader_domain.risk_book import RiskScope
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_records import JsonObject
from trader_domain.risk_reservations import (
    OrderBinding,
    ReservationEvent,
    ReservationEventKind,
    ReservationLedger,
    ReservationSpec,
    empty_ledger,
    mark_dispatched,
    reserve,
)
from trader_domain.user_events import OrderEvent


@dataclass(frozen=True, slots=True)
class FillRig(Rig):
    reservation: ReservationLedger


@contextmanager
def fill_rig(tmp_path: Path) -> Iterator[FillRig]:
    runtime = ExecutionStoreRuntime(
        ManualClock(0, 0), journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
    )
    try:
        runtime.open_writer(
            core_database_settings(tmp_path, busy_timeout_ms=500),
            wait_for_dead_holder=True,
        )
        journal = runtime.journal
        dispatch = make_record()
        assert dispatch.client_id is not None
        view = make_reservation(
            book=RiskBook.LIVE,
            intent_id=dispatch.key.intent_id,
            quantity=Decimal(1),
            trade_ref=TRADE_ID,
        )
        spec = ReservationSpec(view, RiskScope.of_venue(view.key.venue))
        ledger = reserve(empty_ledger(view.book), spec).ledger
        ReservationRepository(journal.owner).keep(ledger, expected_revision=None)
        binding = OrderBinding(view.book, view.key, view.trade_ref, dispatch.client_id)
        dispatched = ReservationEvent(
            ReservationEventKind.DISPATCH,
            "dispatch-" + dispatch.client_id,
            binding,
            None,
            dispatch.request_hash,
        )
        ledger = mark_dispatched(ledger, view.reservation_id, dispatched).ledger
        ReservationRepository(journal.owner).keep(ledger, expected_revision=1)
        initial = journal.initial_order(dispatch).model_copy(
            update={"reservation_id": view.reservation_id}
        )

        def prepare(writer: WriterConnection) -> None:
            with writer.transaction():
                journal.reserve_pending(writer, dispatch, initial_order=initial)

        journal.owner.call(prepare)
        journal.mark_sent(dispatch.key)
        yield FillRig(runtime, journal, OMS(journal), dispatch, order(quantity=Decimal(1)), ledger)
    finally:
        runtime.close()


def event_copy(event: OrderEvent, **changes: object) -> OrderEvent:
    return OrderEvent.model_validate({**vars(event), **changes}, strict=True)


def fill_evidence(
    current: FillRig,
    status: OrderStatus = OrderStatus.PARTIALLY_FILLED,
    delta: Decimal = Decimal("0.4"),
    trade_id: str = "trade-001",
    observed: int = 12_000_000_000,
) -> OrderEvidence:
    evidence = native(
        current.order,
        status,
        delta,
        source=EvidenceSource.STREAM,
        observed=observed,
    )
    assert evidence.event is not None
    return replace(
        evidence,
        event=event_copy(
            evidence.event,
            last_quantity=delta,
            last_price=Decimal("100.1"),
            trade_id=trade_id,
            order_trade_time_ms=1100,
            commission=Decimal("0.01"),
            commission_asset="USDT",
            average_price=Decimal("100.05"),
            realized_pnl=Decimal(0),
        ),
    )


def fill_count(current: FillRig) -> int:
    rows = current.journal.owner.call(lambda writer: writer.query("SELECT trade_id FROM fill"))
    return len(rows)


def risk_row(current: FillRig) -> RiskReservationRow:
    reservation_id = current.reservation.items[0].spec.original.reservation_id
    row = current.journal.owner.call(
        lambda writer: load_row(
            writer, RiskReservationRow, (reservation_id,), current.journal.clock
        )
    )
    assert row is not None
    return row


def reservation_snapshot(current: FillRig) -> JsonObject:
    snapshot = current.journal.owner.call(lambda writer: last_snapshot(writer, RiskBook.LIVE))
    assert snapshot is not None
    return snapshot


def test_partial_fill_commits_order_fill_ledger_audit_and_outbox(tmp_path: Path) -> None:
    with fill_rig(tmp_path) as current:
        before_audit = audit_head(current)
        before_outbox = outbox(current)
        result = current.oms.fill(current.dispatch.key, current.order, fill_evidence(current))
        assert result.order.state is OrderState.PARTIALLY_FILLED
        assert result.ledger.revision == 3
        assert result.effects[0].quantity == Decimal("0.4")
        row = stored_order(current)
        assert row.state == OrderState.PARTIALLY_FILLED.value
        assert row.revision == 3
        assert row.cum_qty == Decimal("0.4")
        assert row.avg_price == Decimal("100.05")
        assert row.terminal_unfilled_qty is None
        assert fill_count(current) == 1
        assert evidence_count(current) == 1
        reservation = risk_row(current)
        assert reservation.state == "DISPATCHED"
        assert reservation.filled_quantity == Decimal("0.4")
        assert reservation.retained_quantity == Decimal(1)
        assert reservation_snapshot(current)["ledger_revision"] == 3
        assert audit_head(current).sequence == before_audit.sequence + 4
        after_outbox = outbox(current)
        assert len(after_outbox) == len(before_outbox) + 1
        assert after_outbox[-1].kind == "ORDER_PARTIAL_FILL"


def test_full_fill_retains_filled_exposure_pending_reconciliation(tmp_path: Path) -> None:
    with fill_rig(tmp_path) as current:
        result = current.oms.fill(
            current.dispatch.key,
            current.order,
            fill_evidence(current, OrderStatus.FILLED, Decimal(1), "trade-full"),
        )
        assert result.order.state is OrderState.FILLED
        assert result.ledger.revision == 4
        row = stored_order(current)
        assert row.state == OrderState.FILLED.value
        assert row.terminal_unfilled_qty == Decimal(0)
        reservation = risk_row(current)
        assert reservation.state == "TERMINAL_PENDING_RECONCILIATION"
        assert reservation.filled_quantity == Decimal(1)
        assert reservation.retained_quantity == Decimal(1)
        assert reservation_snapshot(current)["ledger_revision"] == 4
        assert outbox(current)[-1].kind == "ORDER_FILLED"


def test_identical_fill_does_not_duplicate_any_effect(tmp_path: Path) -> None:
    with fill_rig(tmp_path) as current:
        evidence = fill_evidence(current)
        first = current.oms.fill(current.dispatch.key, current.order, evidence)
        revision = stored_order(current).revision
        before_audit = audit_head(current)
        before_outbox = outbox(current)
        second = current.oms.fill(current.dispatch.key, current.order, evidence)
        assert second.duplicate
        assert second.order == first.order
        assert second.ledger.revision == 3
        assert stored_order(current).revision == revision
        assert audit_head(current) == before_audit
        assert outbox(current) == before_outbox
        assert fill_count(current) == 1
        assert evidence_count(current) == 1


def test_existing_native_trade_id_conflict_rolls_back(tmp_path: Path) -> None:
    with fill_rig(tmp_path) as current:
        first = current.oms.fill(current.dispatch.key, current.order, fill_evidence(current))
        latest = replace(current, order=first.order)
        before_revision = stored_order(current).revision
        before_audit = audit_head(current)
        before_outbox = outbox(current)
        conflicting = native(
            latest.order,
            OrderStatus.PARTIALLY_FILLED,
            Decimal("0.8"),
            source=EvidenceSource.STREAM,
            observed=13_000_000_000,
        )
        assert conflicting.event is not None
        conflicting = replace(
            conflicting,
            event=event_copy(
                conflicting.event,
                last_quantity=Decimal("0.4"),
                last_price=Decimal("100.1"),
                trade_id="trade-001",
                order_trade_time_ms=1101,
            ),
        )
        with pytest.raises(OmsConflictError, match="FILL_ID_CONFLICT"):
            current.oms.fill(current.dispatch.key, latest.order, conflicting)
        assert stored_order(current).revision == before_revision
        assert audit_head(current) == before_audit
        assert outbox(current) == before_outbox
        assert evidence_count(current) == 1
        assert fill_count(current) == 1
        assert risk_row(current).filled_quantity == Decimal("0.4")


def test_mismatched_last_quantity_refuses_before_io(tmp_path: Path) -> None:
    with fill_rig(tmp_path) as current:
        evidence = fill_evidence(current)
        assert evidence.event is not None
        wrong = replace(
            evidence,
            event=event_copy(evidence.event, last_quantity=Decimal("0.5")),
        )
        with pytest.raises(OmsConflictError, match="FILL_FACTS_REFUSED"):
            current.oms.fill(current.dispatch.key, current.order, wrong)
        assert stored_order(current).state == OrderState.SENT.value
        assert evidence_count(current) == 0
        assert fill_count(current) == 0


def test_aggregate_rest_evidence_is_not_synthesized_into_a_fill(tmp_path: Path) -> None:
    with fill_rig(tmp_path) as current:
        evidence = native(current.order, OrderStatus.PARTIALLY_FILLED, Decimal("0.4"))
        with pytest.raises(OmsEffectError):
            current.oms.fill(current.dispatch.key, current.order, evidence)
        assert stored_order(current).state == OrderState.SENT.value
        assert evidence_count(current) == 0
        assert fill_count(current) == 0


def test_reservation_failure_rolls_back_every_fill_write(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with fill_rig(tmp_path) as current:
        before_audit = audit_head(current)
        before_outbox = outbox(current)
        before_snapshot = reservation_snapshot(current)

        def fail(*_args: object, **_kwargs: object) -> NoReturn:
            raise OSError("synthetic reservation failure")

        monkeypatch.setattr("trader.execution.oms.keep_pending", fail)
        with pytest.raises(OSError, match="synthetic reservation failure"):
            current.oms.fill(current.dispatch.key, current.order, fill_evidence(current))
        assert stored_order(current).state == OrderState.SENT.value
        assert evidence_count(current) == 0
        assert fill_count(current) == 0
        assert audit_head(current) == before_audit
        assert outbox(current) == before_outbox
        assert reservation_snapshot(current) == before_snapshot
        assert risk_row(current).filled_quantity == Decimal(0)


def test_fill_outbox_preserves_original_ordered_protection_and_verification(tmp_path: Path) -> None:
    with fill_rig(tmp_path) as current:
        result = current.oms.fill(current.dispatch.key, current.order, fill_evidence(current))
        event = outbox(current)[-1]
        assert tuple(effect.kind for effect in result.effects) == (
            EffectKind.PROTECT_FILL,
            EffectKind.VERIFY_ORDER,
        )
        assert event.payload["dispatch_key"] == key_text(current.dispatch.key)
        assert event.payload["effects"] == [
            {"kind": "PROTECT_FILL", "quantity": "0.4"},
            {"kind": "VERIFY_ORDER", "quantity": None},
        ]
        committed = event.payload["order"]
        assert isinstance(committed, dict)
        assert committed["key"] == [current.order.client_id]
        after = committed["after"]
        assert isinstance(after, dict)
        assert after["cum_qty"] == "0.4"
        assert after["state"] == OrderState.PARTIALLY_FILLED.value
        fill = event.payload["after"]
        assert isinstance(fill, dict)
        assert fill["commission_asset"] == "USDT"


def test_duplicate_using_current_order_returns_durable_effects_without_writes(
    tmp_path: Path,
) -> None:
    with fill_rig(tmp_path) as current:
        evidence = fill_evidence(current)
        first = current.oms.fill(current.dispatch.key, current.order, evidence)
        before_order, before_audit, before_outbox = (
            stored_order(current),
            audit_head(current),
            outbox(current),
        )
        second = current.oms.fill(current.dispatch.key, first.order, evidence)
        assert second.duplicate
        assert second.effects == first.effects
        assert second.ledger == first.ledger
        assert stored_order(current) == before_order
        assert audit_head(current) == before_audit
        assert outbox(current) == before_outbox
        assert evidence_count(current) == 1
        assert fill_count(current) == 1


def test_same_native_trade_with_later_receive_stamp_is_idempotent(tmp_path: Path) -> None:
    with fill_rig(tmp_path) as current:
        first = current.oms.fill(current.dispatch.key, current.order, fill_evidence(current))
        latest = replace(current, order=first.order)
        before_order, before_audit, before_outbox = (
            stored_order(current),
            audit_head(current),
            outbox(current),
        )
        second = current.oms.fill(
            current.dispatch.key,
            first.order,
            fill_evidence(latest, observed=13_000_000_000),
        )
        assert second.duplicate
        assert second.effects == first.effects
        assert stored_order(current) == before_order
        assert audit_head(current) == before_audit
        assert outbox(current) == before_outbox
        assert evidence_count(current) == 1
        assert fill_count(current) == 1


def test_same_native_trade_with_changed_commission_asset_is_refused(tmp_path: Path) -> None:
    with fill_rig(tmp_path) as current:
        evidence = fill_evidence(current)
        first = current.oms.fill(current.dispatch.key, current.order, evidence)
        assert evidence.event is not None
        changed = replace(evidence, event=event_copy(evidence.event, commission_asset="BUSD"))
        before_order, before_audit, before_outbox = (
            stored_order(current),
            audit_head(current),
            outbox(current),
        )
        with pytest.raises(OmsConflictError, match="FILL_ID_CONFLICT"):
            current.oms.fill(current.dispatch.key, first.order, changed)
        assert stored_order(current) == before_order
        assert audit_head(current) == before_audit
        assert outbox(current) == before_outbox
        assert evidence_count(current) == 1
        assert fill_count(current) == 1


def test_reopened_store_recovers_original_durable_fill_effects(tmp_path: Path) -> None:
    with fill_rig(tmp_path) as current:
        evidence = fill_evidence(current, OrderStatus.FILLED, Decimal(1), "trade-full-reopen")
        first = current.oms.fill(current.dispatch.key, current.order, evidence)
        before_order, before_audit, before_outbox = (
            stored_order(current),
            audit_head(current),
            outbox(current),
        )
        current.runtime.close()
        reopened = ExecutionStoreRuntime(
            ManualClock(0, 0), journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
        )
        try:
            reopened.open_writer(
                core_database_settings(tmp_path, busy_timeout_ms=500), wait_for_dead_holder=True
            )
            latest = replace(
                current,
                runtime=reopened,
                journal=reopened.journal,
                oms=OMS(reopened.journal),
                order=first.order,
            )
            before_audit = audit_head(latest)
            second = latest.oms.fill(latest.dispatch.key, latest.order, evidence)
            assert second.duplicate
            assert second.effects == first.effects
            assert second.ledger == first.ledger
            assert stored_order(latest) == before_order
            assert audit_head(latest) == before_audit
            assert outbox(latest) == before_outbox
            assert evidence_count(latest) == 1
            assert fill_count(latest) == 1
        finally:
            reopened.close()


def test_outbox_failure_rolls_back_fill_order_reservation_and_evidence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with fill_rig(tmp_path) as current:
        before_order, before_audit, before_outbox = (
            stored_order(current),
            audit_head(current),
            outbox(current),
        )
        before_ledger = reservation_snapshot(current)

        def fail_outbox(*_args: object, **_kwargs: object) -> NoReturn:
            raise RuntimeError("outbox unavailable")

        monkeypatch.setattr("trader.execution.oms.outbox_pending", fail_outbox)
        with pytest.raises(RuntimeError, match="outbox unavailable"):
            current.oms.fill(current.dispatch.key, current.order, fill_evidence(current))
        assert stored_order(current) == before_order
        assert audit_head(current) == before_audit
        assert outbox(current) == before_outbox
        assert reservation_snapshot(current) == before_ledger
        assert evidence_count(current) == 0
        assert fill_count(current) == 0


@pytest.mark.parametrize(
    ("field", "wrong"), [("book", False), ("revision", True), ("revision", "3")]
)
def test_ledger_reader_refuses_non_native_identity_or_revision(
    tmp_path: Path, field: str, wrong: object
) -> None:
    with fill_rig(tmp_path) as current:
        snapshot = reservation_snapshot(current)["ledger"]
        assert isinstance(snapshot, dict)
        damaged = {**snapshot, field: wrong}
        with pytest.raises(ValueError, match=r"reservation snapshot .* refused"):
            ledger_from_data(damaged)


def test_caller_snapshot_with_another_cumulative_quantity_is_stale(tmp_path: Path) -> None:
    """The OMS CAS covers cum_qty: a caller snapshot that counts a fill the Store never
    recorded cannot apply a further fill on top of it (mutation M09)."""
    with fill_rig(tmp_path) as current:
        stale = replace(current.order, cumulative_quantity=Decimal("0.2"))
        evidence = native(
            stale,
            OrderStatus.PARTIALLY_FILLED,
            Decimal("0.6"),
            source=EvidenceSource.STREAM,
            observed=12_000_000_000,
        )
        assert evidence.event is not None
        evidence = replace(
            evidence,
            event=event_copy(
                evidence.event,
                last_quantity=Decimal("0.4"),
                last_price=Decimal("100.1"),
                trade_id="trade-stale",
                order_trade_time_ms=1100,
            ),
        )
        before_revision = stored_order(current).revision
        before_audit = audit_head(current)
        before_outbox = outbox(current)
        with pytest.raises(OmsConflictError, match="OMS_STALE_OR_FOREIGN_ORDER"):
            current.oms.fill(current.dispatch.key, stale, evidence)
        assert stored_order(current).revision == before_revision
        assert stored_order(current).cum_qty == Decimal(0)
        assert audit_head(current) == before_audit
        assert outbox(current) == before_outbox
        assert evidence_count(current) == 0
        assert fill_count(current) == 0
