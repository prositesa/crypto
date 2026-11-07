"""Real Store/OMS/financial QUERY effects with explicitly synthetic read DATA.

The controlled SQL receiver exercises the original financial commit API and FULL
transaction. It is NOT the genuine Source/private reader lease, an exchange,
native Clock epoch, PAPER issuer, account restoration or LIVE permission.
"""

from __future__ import annotations

import asyncio
from contextlib import contextmanager
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from hashlib import sha256
from typing import TYPE_CHECKING

import pytest
from pydantic import TypeAdapter

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.execution.test_native_tx1 import dispatch_data, publication
from tests.unit.execution.test_oms_fills import FillRig, event_copy, fill_evidence
from tests.unit.execution.test_order_table import native, snapshot
from tests.unit.recon import test_compare as query_cases
from tests.unit.store.test_order_machine import (
    SETTLE_NS,
    MachineRig,
    baseline,
    db_state,
    native_machine_risk,
)
from trader.execution.oms import OMS, NativeReconPreparation, OmsConflictError
from trader.risk.durable_repository import _issue_native_recon_store
from trader.risk.durable_state import decode_state
from trader.risk.prepared import EntryCommitted
from trader.store.repos.base import load_row
from trader.store.repos.models import FillRow
from trader.store.repos.order_machine import OrderMachineRepository
from trader.store.repos.risk_publication import RiskPublicationRepository
from trader.sys.power.boot import read_boot_id
from trader.sys.service.oms_publication import NativeOmsPublication
from trader_domain.clock import ManualClock
from trader_domain.exchange_models import OrderStatus
from trader_domain.exec_ids import Ownership
from trader_domain.exec_machine import (
    EvidenceSource,
    OrderEvidence,
    OrderRecord,
    OrderState,
    apply_evidence,
)
from trader_domain.exec_publication import PreparedReconPublication, ReconOrderData
from trader_domain.recon_model import ReconLocalState, ReconPolicy, compare
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_ports import AuditWriteError
from trader_domain.risk_reservations import ReservationPhase
from trader_domain.venue_models import VenueFill, VenueResult

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

    from trader.store.connection import WriterConnection

from trader.store.repos.recon_runtime import NativeQueryFillReception


@contextmanager
def query_rig(tmp_path: Path) -> Iterator[MachineRig]:
    """Original native factories; every functional writer wait is the shared budget."""
    with native_machine_risk(
        tmp_path, requested_leverage=1, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
    ) as risk:
        journal = risk.runtime.journal
        boot = read_boot_id()
        machine = OrderMachineRepository(
            journal.owner,
            boot_id=boot,
            timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            settle_window_ns=SETTLE_NS,
        )
        # Original explicit test DATA bounds, not a production timing issuer.
        machine.bind_bounds(500_000_000, 1_000_000_000, 6_000_000_000)
        risk.durable._store.bind_order_machine(machine)
        journal.bind_order_machine(machine)
        entry = publication(risk)

        async def commit() -> EntryCommitted:
            async with risk.engine.prepare_entry(risk.world.intents[0]) as admitted:
                record = replace(dispatch_data(admitted), tx2_boot_id=boot)
                result = entry.commit(admitted, record, baseline(record))
                assert isinstance(result, EntryCommitted)
                return result

        accepted = asyncio.run(commit())
        assert accepted.dispatch is not None
        record = accepted.dispatch
        oms = OMS(journal)
        oms.bind_order_machine(machine)
        assert journal.claim_sent(record)
        initial = machine.read(record.key)
        assert initial.state is OrderState.SENT
        yield MachineRig(risk, machine, record, initial, oms)


def prepare(
    current: MachineRig,
    status: OrderStatus,
    *,
    filled: Decimal = Decimal(0),
    existing_fills: tuple[VenueFill, ...] | None = None,
    exchange_ms: int = 2000,
) -> tuple[NativeReconPreparation, tuple[VenueFill, ...]]:
    before = current.machine.read(current.record.key)
    clock = current.risk.runtime.clock
    assert isinstance(clock, ManualClock)
    clock.advance_ns(100)
    at = clock.monotonic_ns()
    observed = snapshot(
        before,
        status,
        filled,
        update_time_ms=exchange_ms,
        average_price=Decimal("100.5") if filled else None,
    )
    if existing_fills is not None:
        fills = existing_fills
    elif filled:
        fills = tuple(
            VenueFill(
                scope=before.scope,
                key=before.key,
                trade_id=f"native-query-fill-{i}",
                order_id=observed.order_id,
                client_id=before.client_id,
                side=observed.side,
                quantity=filled / 2,
                price=Decimal(100 + i),
                commission=Decimal("-0.01"),
                commission_asset="USDT",
                realized_pnl=Decimal("-0.02"),
                event_time_ms=exchange_ms - 10 + i,
                ownership=Ownership.OWN,
            )
            for i in range(2)
        )
    else:
        fills = ()
    packet = query_cases.packet(
        at,
        before.scope,
        orders=query_cases.capture((observed,), before.scope, at),
        all_orders=query_cases.capture((observed,), before.scope, at),
        fills=query_cases.capture(fills, before.scope, at - 2),
    )
    read = query_cases.read(
        at,
        book=before.scope.book,
        venue_id=before.scope.venue_id,
        boot_id=current.machine.boot_id,
        started_mono_ns=at - 5,
        as_of_utc_ns=clock.now_utc_ns(),
        full=False,
        segments=(packet,),
    )
    local = ReconLocalState(
        book=before.scope.book, venue_id=before.scope.venue_id, orders=(before,)
    )
    policy = ReconPolicy()
    selected: list[tuple[OrderRecord, OrderRecord, OrderEvidence]] = []
    verdicts = compare(local, read, policy, order_evidence=selected)
    assert len(selected) == 1
    selected_before, after, evidence = selected[0]
    assert selected_before == before
    assert verdicts.order_updates == (after,)
    assert verdicts.account_entry_hold  # This DATA is not full account/read authority.
    assert packet.fills is not None
    raw = TypeAdapter(VenueResult[tuple[VenueFill, ...]]).dump_json(packet.fills.result)
    receipt = NativeQueryFillReception(
        before.scope, current.machine.boot_id, at - 2, sha256(raw).hexdigest(), fills
    )
    head = RiskPublicationRepository(current.risk.runtime.core_writer).load()
    assert head is not None
    prepared = current.oms.prepare_reconciliation(
        head.sha256,
        local,
        read,
        policy,
        verdicts,
        (ReconOrderData(current.record.key, before, after, evidence),),
        (receipt,),
    )
    return prepared, fills


class SqlReceiver:
    """Controlled real SQL composition, explicitly NOT the private Source lease."""

    def __init__(
        self, current: MachineRig, prepared: NativeReconPreparation, *, fault: str | None = None
    ) -> None:
        self.current, self.prepared, self.fault = current, prepared, fault
        self._owner = current.risk.runtime.core_writer
        self._journal = current.oms._journal
        self._writer, self._clock = self._owner, self._owner.clock
        self.binding = _issue_native_recon_store(
            self.publish, self.verify, self.validate, self, self._owner
        )

    def verify(self) -> None:
        self.current.oms.verify_native_owner()

    def validate(self, lease: object, prepared: PreparedReconPublication) -> None:
        assert lease is self
        self.prepared.check(self.current.oms)
        assert prepared is self.prepared.prepared

    def publish(
        self,
        original: object,
        before: str,
        candidates: tuple[bytes, ...],
        prepared: PreparedReconPublication,
    ) -> None:
        assert original is self._owner
        assert prepared is self.prepared.prepared

        def write(writer: WriterConnection) -> None:
            with writer.transaction():
                self.current.oms.reconciliation_pending(writer, before, candidates, self.prepared)
                if self.fault == "oms":
                    raise RuntimeError("declared failure after OMS")
                RiskPublicationRepository(self._owner).complete_reconciliation_pending(
                    writer, before, candidates, prepared.data
                )
                if self.fault == "financial":
                    raise RuntimeError("declared failure after financial")
                for row in prepared.data.orders:
                    self.current.oms._advance_machine(writer, row.key, row.before, row.evidence)
                if self.fault == "machine":
                    raise RuntimeError("declared failure after machine")

        self._owner.call(write)


def commit(
    current: MachineRig, prepared: NativeReconPreparation, *, fault: str | None = None
) -> None:
    receiver = SqlReceiver(current, prepared, fault=fault)
    assert (
        current.risk.durable.repository.commit_reconciliation(prepared.prepared, receiver.binding)
        is None
    )


def fill_rows(current: MachineRig) -> tuple[FillRow, ...]:
    def read(writer: WriterConnection) -> tuple[FillRow, ...]:
        keys = writer.query("SELECT venue_id,venue,symbol,trade_id FROM fill ORDER BY trade_id")
        result = tuple(
            load_row(writer, FillRow, tuple(key), current.risk.runtime.clock) for key in keys
        )
        assert all(type(row) is FillRow for row in result)
        return tuple(row for row in result if row is not None)

    return current.risk.runtime.core_writer.call(read)


@pytest.mark.parametrize(
    "status",
    [
        OrderStatus.NEW,
        OrderStatus.PARTIALLY_FILLED,
        OrderStatus.FILLED,
        OrderStatus.CANCELED,
        OrderStatus.EXPIRED,
        OrderStatus.REJECTED,
    ],
)
def test_actual_query_order_and_unique_fills_share_native_financial_full_transaction(
    tmp_path: Path, status: OrderStatus
) -> None:
    with query_rig(tmp_path) as current:
        quantity = current.record.quantity
        assert quantity is not None
        filled = (
            quantity
            if status is OrderStatus.FILLED
            else quantity / 2
            if status in {OrderStatus.PARTIALLY_FILLED, OrderStatus.CANCELED, OrderStatus.EXPIRED}
            else Decimal(0)
        )
        prepared, observed = prepare(current, status, filled=filled)
        financial_before = decode_state(current.risk.durable.repository.financial_snapshot())
        assert current.machine.read(current.record.key) == current.initial
        assert fill_rows(current) == ()
        data = prepared.prepared.data
        assert data.orders[0].evidence.event is None
        assert all(row.evidence.source is EvidenceSource.QUERY for row in data.orders)
        commit(current, prepared)
        assert current.machine.read(current.record.key) == data.orders[0].after
        assert len(fill_rows(current)) == len(observed)
        for actual, expected in zip(fill_rows(current), observed, strict=True):
            assert (
                actual.trade_id,
                actual.qty,
                actual.price,
                actual.commission,
                actual.commission_asset,
                actual.realized_pnl,
                actual.event_time_ms,
            ) == (
                expected.trade_id,
                expected.quantity,
                expected.price,
                expected.commission,
                expected.commission_asset,
                expected.realized_pnl,
                expected.event_time_ms,
            )
        financial = RiskPublicationRepository(current.risk.runtime.core_writer).load()
        assert financial is not None
        recovered = decode_state(financial.snapshot)
        assert recovered.books[0].ledger == data.ledger_after
        assert recovered.receipts == financial_before.receipts
        assert recovered.contexts == financial_before.contexts
        assert recovered.records == financial_before.records
        assert recovered.books[0].states == financial_before.books[0].states
        assert recovered.books[0].cash_holds == financial_before.books[0].cash_holds
        assert current.risk.durable.is_durable()
        assert data.ledger_after.items[0].known_filled_units == Fraction(filled)
        events = current.risk.runtime.outbox.read(after=0, limit=100)
        query_events = tuple(row for row in events if "query_event_id" in row.payload)
        assert len(query_events) == len(observed)
        for event in query_events:
            reception = event.payload["reception"]
            assert isinstance(reception, dict)
            assert reception["received_mono_ns"] == data.read.observed_mono_ns - 2
            assert reception["boot_id"] == current.machine.boot_id
            assert reception["received_mono_ns"] != data.orders[0].evidence.observed_mono_ns
        assert prepared.prepared is prepared.prepared
        assert prepared.prepared.data is not prepared.prepared.data


@pytest.mark.parametrize("fault", ["oms", "financial", "machine"])
def test_query_failure_rolls_back_original_order_fill_ledger_audit_and_machine(
    tmp_path: Path, fault: str
) -> None:
    with query_rig(tmp_path) as current:
        assert current.record.quantity is not None
        prepared, _ = prepare(current, OrderStatus.FILLED, filled=current.record.quantity)
        before = db_state(current)
        with pytest.raises(AuditWriteError, match="did not commit"):
            commit(current, prepared, fault=fault)
        assert db_state(current) == before
        assert fill_rows(current) == ()
        assert current.risk.durable.is_durable()


def test_missing_unique_query_fills_refuses_before_any_native_effect(tmp_path: Path) -> None:
    with query_rig(tmp_path) as current:
        assert current.record.quantity is not None
        before = db_state(current)
        with pytest.raises(OmsConflictError, match="UNIQUE_NATIVE_FILLS_REQUIRED"):
            prepare(current, OrderStatus.FILLED, filled=current.record.quantity, existing_fills=())
        assert db_state(current) == before


def test_query_same_trade_with_changed_price_cannot_rewrite_original_native_fill(
    tmp_path: Path,
) -> None:
    with query_rig(tmp_path) as current:
        assert current.record.quantity is not None
        prepared, fills = prepare(
            current, OrderStatus.PARTIALLY_FILLED, filled=current.record.quantity / 2
        )
        commit(current, prepared)
        before = db_state(current)
        altered = (
            VenueFill.model_validate(
                fills[0].model_dump(mode="python") | {"price": Decimal(999)}, strict=True
            ),
            fills[1],
        )
        with pytest.raises(OmsConflictError, match="FILL_ID_CONFLICT"):
            prepare(
                current,
                OrderStatus.PARTIALLY_FILLED,
                filled=current.record.quantity / 2,
                existing_fills=altered,
            )
        assert db_state(current) == before


def test_existing_full_transaction_and_exact_original_oms_are_required(tmp_path: Path) -> None:
    with query_rig(tmp_path) as current:
        prepared, _ = prepare(current, OrderStatus.NEW)
        before = db_state(current)
        with pytest.raises(OmsConflictError, match="EXISTING_FULL_TRANSACTION_REQUIRED"):
            current.risk.runtime.core_writer.call(
                lambda writer: current.oms.reconciliation_pending(
                    writer, prepared.prepared.data.financial_before, (), prepared
                )
            )
        foreign = OMS(current.risk.runtime.journal)

        def wrong(writer: WriterConnection) -> None:
            with writer.transaction():
                foreign.reconciliation_pending(
                    writer, prepared.prepared.data.financial_before, (), prepared
                )

        with pytest.raises(OmsConflictError, match="OWNER_CHANGED"):
            current.risk.runtime.core_writer.call(wrong)
        assert db_state(current) == before


def test_query_fill_can_be_retained_by_later_original_stream_without_repeating_effects(
    tmp_path: Path,
) -> None:
    with query_rig(tmp_path) as current:
        assert current.record.quantity is not None
        prepared, fills = prepare(current, OrderStatus.FILLED, filled=current.record.quantity)
        commit(current, prepared)
        current_order = current.machine.read(current.record.key)
        assert current_order.last_observed_mono_ns is not None
        retained = current.risk.durable.repository.read(RiskBook.LIVE)
        assert retained is not None
        rig = FillRig(
            current.risk.runtime,
            current.risk.runtime.journal,
            current.oms,
            current.record,
            current_order,
            retained.ledger,
        )
        one = fills[0]
        evidence = fill_evidence(
            rig,
            delta=one.quantity,
            trade_id=one.trade_id,
            observed=current_order.last_observed_mono_ns,
        )
        assert evidence.event is not None
        evidence = replace(
            evidence,
            event=event_copy(
                evidence.event,
                last_price=one.price,
                commission=one.commission,
                commission_asset=one.commission_asset,
                realized_pnl=one.realized_pnl,
                order_trade_time_ms=one.event_time_ms,
            ),
        )
        before = db_state(current)
        result = NativeOmsPublication(current.oms, current.risk.durable).fill(
            current.record.key, current_order, evidence
        )
        assert result.duplicate
        assert db_state(current) == before
        assert fill_rows(current)[0].trade_id == one.trade_id


def test_second_actual_query_retains_unique_fill_rows_cash_and_original_reception(
    tmp_path: Path,
) -> None:
    with query_rig(tmp_path) as current:
        assert current.record.quantity is not None
        quantity = current.record.quantity / 2
        prepared, fills = prepare(current, OrderStatus.PARTIALLY_FILLED, filled=quantity)
        commit(current, prepared)
        before_rows = fill_rows(current)
        before = current.risk.durable.repository.financial_snapshot()
        events = current.risk.runtime.outbox.read(after=0, limit=100)
        repeated, _ = prepare(
            current, OrderStatus.PARTIALLY_FILLED, filled=quantity, existing_fills=fills
        )
        assert repeated.prepared.data.lifecycle == ()
        commit(current, repeated)
        assert fill_rows(current) == before_rows
        assert current.risk.durable.repository.financial_snapshot() == before
        assert current.risk.runtime.outbox.read(after=0, limit=100) == events
        assert current.risk.durable.is_durable()


def test_older_native_query_with_actual_new_fills_keeps_unknown_and_all_original_holds(
    tmp_path: Path,
) -> None:
    with query_rig(tmp_path) as current:
        clock = current.risk.runtime.clock
        before = current.machine.read(current.record.key)
        accepted = current.oms.acknowledge(
            current.record.key,
            before,
            native(
                before,
                OrderStatus.NEW,
                source=EvidenceSource.QUERY,
                observed=clock.monotonic_ns(),
                exchange_ms=3000,
            ),
        )
        assert accepted.order.state is OrderState.ACKED
        assert current.record.quantity is not None
        prepared, _ = prepare(
            current,
            OrderStatus.PARTIALLY_FILLED,
            filled=current.record.quantity / 2,
            exchange_ms=1000,
        )
        assert prepared.prepared.data.orders[0].after.state is OrderState.UNKNOWN
        commit(current, prepared)
        after = current.machine.read(current.record.key)
        assert after.state is OrderState.UNKNOWN
        assert current.risk.runtime.journal.dispatch_state(current.record.key) == "SENT"
        data = prepared.prepared.data
        assert data.ledger_after.items[0].phase is ReservationPhase.UNKNOWN
        assert data.ledger_after.items[0].retained_units == Fraction(current.record.quantity)
        assert data.verdicts.account_entry_hold


def test_missing_original_query_fill_receptions_never_become_a_financial_preparation(
    tmp_path: Path,
) -> None:
    with query_rig(tmp_path) as current:
        assert current.record.quantity is not None
        valid, _ = prepare(current, OrderStatus.FILLED, filled=current.record.quantity)
        data = valid.prepared.data
        before = db_state(current)
        with pytest.raises(OmsConflictError, match="FILL_RECEPTION_MISSING"):
            current.oms.prepare_reconciliation(
                data.financial_before,
                data.local,
                data.read,
                data.policy,
                data.verdicts,
                data.orders,
                (),
            )
        assert db_state(current) == before


def test_unsafe_changed_prepared_fill_is_refused_before_the_real_writer_effect(
    tmp_path: Path,
) -> None:
    with query_rig(tmp_path) as current:
        assert current.record.quantity is not None
        prepared, _ = prepare(current, OrderStatus.FILLED, filled=current.record.quantity)
        before = db_state(current)
        # Explicit hostile DATA mutation; no native receipt/peer/Clock is mocked.
        object.__setattr__(prepared._plans[0].fills[0].fill, "price", Decimal(777))
        with pytest.raises(ValueError, match="changed"):
            prepared.check(current.oms)
        assert db_state(current) == before


def test_same_after_with_changed_query_average_price_refuses_before_any_native_effect(
    tmp_path: Path,
) -> None:
    with query_rig(tmp_path) as current:
        valid, _ = prepare(current, OrderStatus.NEW)
        data = valid.prepared.data
        original = data.orders[0]
        assert original.evidence.result is not None
        observed = original.evidence.result.snapshot
        assert observed is not None
        changed = type(observed).model_validate(
            observed.model_dump(mode="python") | {"average_price": Decimal(777)}, strict=True
        )
        evidence = replace(
            original.evidence,
            result=VenueResult(original.evidence.result.outcome, changed),
        )
        after, effects = apply_evidence(original.before, evidence)
        original_after, original_effects = apply_evidence(original.before, original.evidence)
        assert after == original_after == original.after
        assert effects == original_effects
        assert changed.average_price != observed.average_price
        before = db_state(current)
        with pytest.raises(OmsConflictError, match="SELECTED_QUERY_EVIDENCE_CHANGED"):
            current.oms.prepare_reconciliation(
                data.financial_before,
                data.local,
                data.read,
                data.policy,
                data.verdicts,
                (ReconOrderData(original.key, original.before, after, evidence),),
                valid._receptions,
            )
        assert db_state(current) == before
        assert fill_rows(current) == ()
