"""Real Store fill/reservation outcomes with exact synthetic stream facts."""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from decimal import Decimal
from pathlib import Path
from typing import NoReturn

import pytest

from tests.unit.execution.test_journal_model import make_record
from tests.unit.execution.test_oms import Rig, audit_head, evidence_count, outbox, stored_order
from tests.unit.execution.test_order_table import native, order
from tests.unit.risk.input_support import make_reservation
from tests.unit.risk.support import TRADE_ID
from trader.execution.oms import OMS, OmsConflictError, OmsEffectError
from trader.store import core_database_settings
from trader.store.audit_db import AuditHead
from trader.store.connection import WriterConnection
from trader.store.repos.base import load_row
from trader.store.repos.events import OutboxEvent
from trader.store.repos.models import OrderRow, RiskReservationRow
from trader.store.repos.reservations import ReservationRepository, last_snapshot
from trader.store.runtime import ExecutionStoreRuntime
from trader_domain.clock import ManualClock
from trader_domain.exchange_models import OrderStatus
from trader_domain.exec_journal import DispatchRecord
from trader_domain.exec_machine import EvidenceSource, OrderEvidence, OrderState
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


@dataclass(frozen=True, slots=True)
class FillRig(Rig):
    reservation: ReservationLedger


@contextmanager
def fill_rig(tmp_path: Path) -> Iterator[FillRig]:
    runtime = ExecutionStoreRuntime(ManualClock(0, 0), journal_timeout_ms=500)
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

        def prepare(writer: object) -> None:
            with writer.transaction():
                journal.reserve_pending(writer, dispatch, initial_order=initial)

        journal.owner.call(prepare)
        journal.mark_sent(dispatch.key)
        yield FillRig(runtime, journal, OMS(journal), dispatch, order(quantity=Decimal(1)), ledger)
    finally:
        runtime.close()


def fill_evidence(
    current: FillRig,
    status: OrderStatus = OrderStatus.PARTIALLY_FILLED,
    delta: Decimal = Decimal("0.4"),
    trade_id: str = "trade-001",
    observed: int = 12_000_000_000,
) -> OrderEvidence:
    return native(
        current.order,
        status,
        delta,
        source=EvidenceSource.STREAM,
        observed=observed,
        last_quantity=delta,
        last_price=Decimal("100.1"),
        trade_id=trade_id,
        order_trade_time_ms=1100,
        commission=Decimal("0.01"),
        commission_asset="USDT",
        average_price=Decimal("100.05"),
        realized_pnl=Decimal(0),
    )


def fill_count(current: FillRig) -> int:
    rows = current.journal.owner.call(lambda writer: writer.query("SELECT trade_id FROM fill"))
    return len(rows)


def risk_row(current: FillRig) -> RiskReservationRow:
    reservation_id = current.reservation.items[0].spec.original.reservation_id
    row = current.journal.owner.call(
        lambda writer: load_row(writer, RiskReservationRow, (reservation_id,), current.journal.clock)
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
        current = replace(current, order=first.order)
        before_revision = stored_order(current).revision
        before_audit = audit_head(current)
        before_outbox = outbox(current)
        conflicting = native(
            current.order,
            OrderStatus.PARTIALLY_FILLED,
            Decimal("0.8"),
            source=EvidenceSource.STREAM,
            observed=13_000_000_000,
            last_quantity=Decimal("0.4"),
            last_price=Decimal("100.1"),
            trade_id="trade-001",
            order_trade_time_ms=1101,
        )
        with pytest.raises(OmsConflictError, match="FILL_ID_CONFLICT"):
            current.oms.fill(current.dispatch.key, current.order, conflicting)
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
            event=replace(evidence.event, last_quantity=Decimal("0.5")),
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
