"""Real FULL Store ownership observations; synthetic facts grant no LIVE authority.

The fixture uses original native lifecycle publication, clock measurement,
PortfolioRepository and DbJournal. No exchange, signer, Engine or fake repository
is composed. SYSTEM metadata can only refer to a real native entry lineage.
"""

from __future__ import annotations

import asyncio
import hashlib
from contextlib import contextmanager
from dataclasses import dataclass, replace
from decimal import Decimal
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.execution.test_journal_model import make_record
from tests.unit.execution.test_native_oms_outcome import native_created_rig, native_fill_rig
from tests.unit.execution.test_oms_fills import fill_evidence
from tests.unit.execution.test_order_table import native
from tests.unit.execution.test_reservations_handoff import clock_config, live_world
from tests.unit.risk.support import TRADE_ID, ULID_B, make_intent
from trader.execution.intake import _ownership_refusal
from trader.risk.memory_store import PreparedStateEvents, StateEventsCommitted
from trader.store import core_database_settings
from trader.store.audit_db import AuditContext, AuditLog
from trader.store.repos import execution as execution_repository
from trader.store.repos.base import (
    Repository,
    RepositoryConflictError,
    effect_hash,
    insert_pending,
    load_row,
    replace_pending,
)
from trader.store.repos.models import OrderRow, PositionRow, TradeLegRow, TradeRow
from trader.store.repos.portfolio import PortfolioRepository
from trader.store.runtime import ExecutionStoreRuntime
from trader.store.writer_thread import WriterClosedError
from trader.sys.service.risk_wiring import DurableRiskPublication
from trader.sys.service.trade_wiring import OwnershipUnavailableError, StoreOccupiedInstruments
from trader_domain.clock import ManualClock
from trader_domain.contract_family import ContractFamily
from trader_domain.exchange_models import OrderStatus
from trader_domain.exec_machine import EvidenceSource, LocalAction, LocalEvidence, OrderState
from trader_domain.guard_wire import GateOrigin, WriteRequest
from trader_domain.guard_wire import decode as decode_write
from trader_domain.guard_wire import encode as encode_write
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_intent import IntentOrigin, RiskBook, TradeIntent
from trader_domain.risk_records import JsonObject, plain_object
from trader_domain.risk_reservations import empty_ledger
from trader_domain.risk_state import establish_restored, transition_records
from trader_domain.venue_models import VenueBalance, VenueScope

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

    from tests.unit.risk.test_engine_evaluate import World
    from trader.store.connection import WriterConnection
    from trader.store.repos.execution import IntentRepository
    from trader.store.writer_thread import WriterThread
    from trader_domain.exec_journal import DispatchRecord


def project_order(
    owner: WriterThread,
    context: AuditContext,
    row: OrderRow,
    *,
    expected_revision: int | None,
) -> None:
    """Synthetic exchange projection of an OMS-owned order row.

    The generic Repository refuses order rows (they keep their own writers). This
    fixture writes the same audited ROW_INSERT/ROW_REPLACE shape with the native row
    primitives, still under the SQL order progression guard.
    """

    def write(writer: WriterConnection) -> None:
        with writer.transaction():
            if expected_revision is None:
                payload = {
                    "table": "order",
                    "key": (row.client_id,),
                    "after": plain_object(row),
                    "effect_hash": effect_hash(row),
                }
                audit = AuditLog(writer, owner.clock).append_pending("ROW_INSERT", payload, context)
                insert_pending(writer, row, audit.sequence)
                return
            previous = load_row(writer, OrderRow, (row.client_id,), owner.clock)
            assert previous is not None
            assert previous.revision == expected_revision
            replace_pending(writer, row, previous, owner.clock, context, "ROW_REPLACE")

    owner.call(write)


@dataclass
class OwnershipRig:
    runtime: ExecutionStoreRuntime
    financial: DurableRiskPublication
    clock: ManualClock
    world: World
    source: StoreOccupiedInstruments
    intents: IntentRepository


def balance(runtime: ExecutionStoreRuntime, intent: TradeIntent) -> None:
    PortfolioRepository(runtime.journal.owner).balance(
        VenueBalance(
            scope=VenueScope(
                book=intent.book, venue_id=intent.instrument_key.venue, segment=intent.venue
            ),
            asset="USDT",
            wallet_balance=Decimal(10000),
            available_balance=None,
            unrealized_pnl=None,
            update_time_ms=None,
        )
    )


@contextmanager
def ownership_rig(
    directory: Path, *, restore: bool = True, observe: bool = True, probe: bool = True
) -> Iterator[OwnershipRig]:
    directory.mkdir(parents=True, exist_ok=True)
    world = live_world()
    clock = ManualClock(world.inputs.now_utc_ns)
    runtime = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    try:
        runtime.open_writer(
            core_database_settings(directory, busy_timeout_ms=500), wait_for_dead_holder=True
        )
        financial = DurableRiskPublication(
            runtime.journal.owner,
            states=(world.state,),
            ledgers=(empty_ledger(RiskBook.LIVE),),
            clock_config=replace(clock_config(world), clock=clock),
        )
        if restore:
            before = financial.repository.read(RiskBook.LIVE)
            assert before is not None
            transition = establish_restored(
                world.state,
                ledger=world.state.ledger,
                day=world.state.day,
                now_ns=clock.now_utc_ns(),
                reconciled=True,
            )
            result = financial.repository.commit_state_events(
                PreparedStateEvents(
                    before.stamp,
                    (transition.state,),
                    transition_records(
                        transition, at_utc_ns=clock.now_utc_ns(), prev_hash=before.stamp.audit_head
                    ),
                )
            )
            assert isinstance(result, StateEventsCommitted)
        if probe:
            asyncio.run(financial.repository.clock_source().probe_once())
        if observe:
            balance(runtime, world.intents[0])
        intents = runtime.intents
        source = StoreOccupiedInstruments(intents, financial, book_terms=world.policy.book_terms)
        yield OwnershipRig(runtime, financial, clock, world, source, intents)
    finally:
        runtime.close()


def descriptor(
    intent: TradeIntent | None = None,
    *,
    seed: int = 0,
    system_trade: str | None = None,
    wire_reduce: bool = True,
) -> DispatchRecord:
    base = make_record(seed)
    wire = decode_write(WriteRequest, base.canonical_request)
    key = base.key if intent is None else replace(base.key, intent_id=intent.intent_id)
    params = dict(wire.params)
    if system_trade is not None:
        params["reduceOnly"] = "true" if wire_reduce else "false"
    encoded = encode_write(replace(wire, intent_id=key.intent_id, params=params))
    return replace(
        base,
        key=key,
        origin=GateOrigin.SYSTEM
        if system_trade is not None
        else GateOrigin.AI
        if intent is None
        else GateOrigin(intent.origin.value),
        canonical_request=encoded,
        request_hash=hashlib.sha256(encoded).hexdigest(),
        gate_request_sha256=hashlib.sha256(encoded).hexdigest(),
        reduce_only=system_trade is not None,
        trade_id=system_trade,
    )


def working(rig: OwnershipRig, *, origin: IntentOrigin = IntentOrigin.AI) -> DispatchRecord:
    intent = make_intent(book=RiskBook.LIVE, origin=origin)
    rig.runtime.intents.receive(intent)
    record = descriptor(intent)
    rig.runtime.journal.reserve(record)
    return record


def store_counts(rig: OwnershipRig) -> tuple[int, int, int]:
    def count(sql: str) -> int:
        rows = rig.runtime.journal.owner.call(lambda writer: writer.query(sql))
        value = rows[0][0]
        assert type(value) is int
        return value

    return (
        count("SELECT count(*) FROM audit_log"),
        count("SELECT count(*) FROM event_outbox"),
        count("SELECT count(*) FROM risk_publication"),
    )


def native_trade(
    rig: OwnershipRig, record: DispatchRecord, *, leg_client: str | None = None
) -> None:
    scope = record.scope
    repository = Repository(
        rig.runtime.journal.owner,
        AuditContext(record.origin.value, "ownership.fixture", scope.book),
    )
    repository.insert(
        TradeRow(
            trade_id=TRADE_ID,
            book=scope.book,
            venue_id=scope.venue_id,
            venue=scope.segment,
            symbol=record.instrument.symbol,
            side="LONG",
            family=record.family,
            opened_qty=Decimal(1),
            closed_qty=Decimal(0),
            entry_price=Decimal(100),
            exit_price=None,
            realized_pnl=None,
            fees=None,
            funding=None,
            margin_asset="USDT",
            state="OPEN_PROTECTED",
            opened_utc_ns=rig.clock.now_utc_ns(),
            closed_utc_ns=None,
            ts_utc_ns=rig.clock.now_utc_ns(),
        ),
        event_kind=None,
    )
    repository.insert(
        TradeLegRow(
            leg_id="ownership-entry-leg",
            trade_id=TRADE_ID,
            book=scope.book,
            venue_id=scope.venue_id,
            venue=scope.segment,
            symbol=record.instrument.symbol,
            client_id=record.client_id if leg_client is None else leg_client,
            kind="ENTRY",
            qty=Decimal(1),
            price=Decimal(100),
            fee=None,
            fee_asset=None,
            ts_utc_ns=rig.clock.now_utc_ns(),
        ),
        event_kind=None,
    )


def test_actual_fresh_restored_store_empty_observation_is_read_only(tmp_path: Path) -> None:
    with ownership_rig(tmp_path) as rig:
        before = store_counts(rig)
        result = rig.source.occupied(rig.world.intents[0])
        assert dict(result.owners) == {}
        assert store_counts(rig) == before
        with pytest.raises(TypeError):
            result.owners[rig.world.intents[0].instrument_key] = IntentOrigin.MANUAL  # type: ignore[index]


@pytest.mark.parametrize("origin", [IntentOrigin.AI, IntentOrigin.MANUAL])
def test_actual_native_working_order_preserves_explicit_owner(
    tmp_path: Path, origin: IntentOrigin
) -> None:
    with ownership_rig(tmp_path) as rig:
        record = working(rig, origin=origin)
        result = rig.source.occupied(rig.world.intents[0])
        assert result.owner(record.instrument) is origin


def test_unknown_order_and_filled_quantity_cannot_become_unoccupied(tmp_path: Path) -> None:
    with ownership_rig(tmp_path) as rig:
        record = working(rig)
        repository = Repository(
            rig.runtime.journal.owner, AuditContext("AI", "ownership.fixture", RiskBook.LIVE)
        )
        row = repository.get(OrderRow, record.client_id)
        assert row is not None
        unknown = OrderRow.model_validate(
            {**vars(row), "state": "UNKNOWN", "revision": 2}, strict=True
        )
        project_order(repository.owner, repository.context, unknown, expected_revision=1)
        assert rig.source.occupied(rig.world.intents[0]).owner(record.instrument) is IntentOrigin.AI
        filled = OrderRow.model_validate(
            {**vars(unknown), "state": "FILLED", "cum_qty": Decimal(1), "revision": 3}, strict=True
        )
        project_order(repository.owner, repository.context, filled, expected_revision=2)
        assert rig.source.occupied(rig.world.intents[0]).owner(record.instrument) is IntentOrigin.AI


def test_native_financial_full_fill_retains_ownership_without_working_remainder(
    tmp_path: Path,
) -> None:
    with native_fill_rig(tmp_path) as rig:
        intent = rig.risk.world.intents[0]
        assert intent.origin is IntentOrigin.MANUAL
        balance(rig.risk.runtime, intent)
        source = StoreOccupiedInstruments(
            rig.risk.runtime.intents, rig.risk.durable, book_terms=rig.risk.world.policy.book_terms
        )
        event = fill_evidence(rig.fill, OrderStatus.FILLED, rig.fill.order.quantity)
        result = rig.publisher.fill(rig.fill.dispatch.key, rig.fill.order, event)
        assert result.order.cumulative_quantity == result.order.quantity
        assert source.occupied(intent).owner(intent.instrument_key) is intent.origin


def test_never_sent_outcome_frees_the_symbol_and_the_reserved_money(tmp_path: Path) -> None:
    """O2: before the NOT_SENT outcome the CREATED order and its held reservation occupy the
    symbol; after it nothing does, with no restart recovery needed."""
    with native_created_rig(tmp_path) as rig:
        intent = rig.risk.world.intents[0]
        balance(rig.risk.runtime, intent)
        source = StoreOccupiedInstruments(
            rig.risk.runtime.intents, rig.risk.durable, book_terms=rig.risk.world.policy.book_terms
        )
        assert source.occupied(intent).owner(intent.instrument_key) is intent.origin
        fact = LocalEvidence(LocalAction.NOT_SENT, 11_000_000_000)
        result = rig.publisher.outcome(rig.fill.dispatch.key, rig.fill.order, fact)
        assert result.order.state is OrderState.REJECTED
        assert source.occupied(intent).owner(intent.instrument_key) is None


@pytest.mark.parametrize("owner_origin", [IntentOrigin.AI, IntentOrigin.MANUAL])
def test_actual_system_reduce_record_uses_entry_trade_lineage_not_an_invented_owner(
    tmp_path: Path, owner_origin: IntentOrigin
) -> None:
    with ownership_rig(tmp_path) as rig:
        entry = working(rig, origin=owner_origin)
        native_trade(rig, entry)
        system = descriptor(seed=1, system_trade=TRADE_ID)
        rig.runtime.journal.reserve(system)
        assert rig.source.occupied(rig.world.intents[0]).owner(entry.instrument) is owner_origin


@pytest.mark.parametrize(
    "fault", ["missing-journal", "missing-trade", "wire-risk-increase", "system-entry"]
)
def test_system_actor_or_unproven_lineage_never_supplies_an_owner(
    tmp_path: Path, fault: str
) -> None:
    with ownership_rig(tmp_path) as rig:
        entry = working(rig)
        system = descriptor(
            seed=1,
            system_trade="absent-trade" if fault == "missing-trade" else TRADE_ID,
            wire_reduce=fault != "wire-risk-increase",
        )
        native_trade(rig, entry, leg_client=system.client_id if fault == "system-entry" else None)
        if fault == "missing-journal":
            project_order(
                rig.runtime.journal.owner,
                AuditContext("SYSTEM", "ownership.fixture", RiskBook.LIVE),
                rig.runtime.journal.initial_order(system),
                expected_revision=None,
            )
        else:
            rig.runtime.journal.reserve(system)
        with pytest.raises(OwnershipUnavailableError):
            rig.source.occupied(rig.world.intents[0])


@pytest.mark.parametrize("missing", ["restored", "account", "clock"])
def test_missing_actual_state_account_or_clock_refuses_instead_of_empty(
    tmp_path: Path, missing: str
) -> None:
    with (
        ownership_rig(
            tmp_path,
            restore=missing != "restored",
            observe=missing != "account",
            probe=missing != "clock",
        ) as rig,
        pytest.raises(OwnershipUnavailableError),
    ):
        rig.source.occupied(rig.world.intents[0])


def test_actual_age_policy_and_current_clock_are_read_afresh(tmp_path: Path) -> None:
    with ownership_rig(tmp_path) as rig:
        rig.source.occupied(rig.world.intents[0])
        rig.clock.advance_ns(rig.world.policy.book_terms.max_account_age_ns + 1)
        with pytest.raises(OwnershipUnavailableError):
            rig.source.occupied(rig.world.intents[0])


def test_paper_or_foreign_real_full_owner_cannot_borrow_live_facts(tmp_path: Path) -> None:
    with ownership_rig(tmp_path / "one") as one, ownership_rig(tmp_path / "two") as two:
        with pytest.raises(OwnershipUnavailableError):
            StoreOccupiedInstruments(
                one.runtime.intents, two.financial, book_terms=one.world.policy.book_terms
            )
        paper = make_intent(book=RiskBook.PAPER)
        with pytest.raises(OwnershipUnavailableError):
            one.source.occupied(paper)
        original = one.intents.owner
        try:
            one.intents.owner = two.intents.owner
            with pytest.raises(OwnershipUnavailableError):
                one.source.occupied(one.world.intents[0])
        finally:
            one.intents.owner = original


def test_foreign_book_intent_cannot_lend_its_origin_to_a_live_order(tmp_path: Path) -> None:
    with ownership_rig(tmp_path) as rig:
        paper = make_intent(book=RiskBook.PAPER)
        rig.runtime.intents.receive(paper)
        # The native dispatch is LIVE, while its explicit intent record belongs to PAPER.
        record = descriptor(paper)
        rig.runtime.journal.reserve(record)
        with pytest.raises(OwnershipUnavailableError):
            rig.source.occupied(rig.world.intents[0])


def test_nonflat_position_without_explicit_entry_lineage_is_not_assumed_manual(
    tmp_path: Path,
) -> None:
    with ownership_rig(tmp_path) as rig:
        intent = rig.world.intents[0]
        repository = Repository(
            rig.runtime.journal.owner, AuditContext("SYSTEM", "ownership.fixture", RiskBook.LIVE)
        )
        repository.insert(
            PositionRow(
                book=RiskBook.LIVE,
                venue_id=intent.instrument_key.venue,
                venue=intent.venue,
                symbol=intent.symbol,
                family=ContractFamily.CRYPTO_PERPETUAL,
                signed_qty=Decimal(1),
                qty_unit="BASE",
                entry_price=None,
                mark_price=None,
                liquidation_price=None,
                leverage=None,
                margin_type="ISOLATED",
                margin_asset="USDT",
                unrealized_pnl=None,
                update_time_ms=None,
                owned_trade_id=None,
                ts_utc_ns=rig.clock.now_utc_ns(),
            ),
            event_kind=None,
        )
        with pytest.raises(OwnershipUnavailableError):
            rig.source.occupied(intent)


def _foreign_position(rig: OwnershipRig, intent: TradeIntent, symbol: str) -> None:
    repository = Repository(
        rig.runtime.journal.owner, AuditContext("SYSTEM", "ownership.fixture", RiskBook.LIVE)
    )
    repository.insert(
        PositionRow(
            book=RiskBook.LIVE,
            venue_id=intent.instrument_key.venue,
            venue=intent.venue,
            symbol=symbol,
            family=ContractFamily.CRYPTO_PERPETUAL,
            signed_qty=Decimal(-2),
            qty_unit="BASE",
            entry_price=None,
            mark_price=None,
            liquidation_price=None,
            leverage=None,
            margin_type="ISOLATED",
            margin_asset="USDT",
            unrealized_pnl=None,
            update_time_ms=None,
            owned_trade_id=None,
            ts_utc_ns=rig.clock.now_utc_ns(),
        ),
        event_kind=None,
    )


def test_foreign_position_on_another_symbol_never_blocks_this_intent(tmp_path: Path) -> None:
    """D3: a foreign position elsewhere is record-only; only its own symbol is frozen."""
    with ownership_rig(tmp_path) as rig:
        intent = rig.world.intents[0]
        assert intent.symbol != "ETHUSDT"
        _foreign_position(rig, intent, "ETHUSDT")
        occupied = rig.source.occupied(intent)
        assert occupied.owner(intent.instrument_key) is None
        assert dict(occupied.owners) == {}
        _foreign_position(rig, intent, intent.symbol)
        with pytest.raises(OwnershipUnavailableError, match="OWNERSHIP_POSITION_ORIGIN_MISSING"):
            rig.source.occupied(intent)


def test_closed_writer_and_changed_financial_predecessor_never_return_empty(tmp_path: Path) -> None:
    with ownership_rig(tmp_path) as rig:
        with pytest.raises(RepositoryConflictError):
            rig.runtime.intents.ownership_snapshot(RiskBook.LIVE, b"not-the-actual-root")
        rig.runtime.close()
        with pytest.raises(WriterClosedError):
            rig.source.occupied(rig.world.intents[0])


def test_actual_reopen_keeps_owner_but_requires_a_new_native_clock_probe(tmp_path: Path) -> None:
    with ownership_rig(tmp_path) as rig:
        record = working(rig, origin=IntentOrigin.MANUAL)
        assert (
            rig.source.occupied(rig.world.intents[0]).owner(record.instrument)
            is IntentOrigin.MANUAL
        )
    with ownership_rig(tmp_path, restore=False, observe=False, probe=False) as reopened:
        before = store_counts(reopened)
        with pytest.raises(OwnershipUnavailableError):
            reopened.source.occupied(reopened.world.intents[0])
        asyncio.run(reopened.financial.repository.clock_source().probe_once())
        assert (
            reopened.source.occupied(reopened.world.intents[0]).owner(record.instrument)
            is IntentOrigin.MANUAL
        )
        assert store_counts(reopened) == before


def _project_history(
    runtime: ExecutionStoreRuntime,
    record: DispatchRecord,
    trade_id: str,
    *,
    fault: str = "none",
    closed: bool = True,
    flat: bool = True,
    preserve_terminal: bool = False,
) -> None:
    """Persist explicit synthetic exchange projections with the real audited repository."""
    assert record.client_id is not None
    repository = Repository(
        runtime.journal.owner,
        AuditContext(record.origin.value, "ownership.history", record.scope.book),
    )
    order = repository.get(OrderRow, record.client_id)
    assert order is not None
    assert order.qty is not None
    quantity = order.qty
    if preserve_terminal:
        assert order.state in {"CANCELED", "EXPIRED"}
        quantity = order.cum_qty
    elif order.state != "FILLED" or order.cum_qty != quantity or fault == "working":
        project_order(
            repository.owner,
            repository.context,
            OrderRow.model_validate(
                {
                    **vars(order),
                    "state": "ACKED" if fault == "working" else "FILLED",
                    "cum_qty": quantity,
                    "revision": order.revision + 1,
                },
                strict=True,
            ),
            expected_revision=order.revision,
        )
    stamp = runtime.journal.owner.clock.now_utc_ns()

    def position() -> None:
        prior = repository.get(
            PositionRow,
            record.scope.book.value,
            record.scope.venue_id.value,
            record.scope.segment.value,
            record.instrument.symbol,
        )
        value = PositionRow(
            book=record.scope.book,
            venue_id=record.scope.venue_id,
            venue=record.scope.segment,
            symbol=record.instrument.symbol,
            family=record.family,
            signed_qty=Decimal(0) if flat else quantity,
            qty_unit="BASE",
            margin_type="ISOLATED",
            margin_asset="USDT",
            owned_trade_id=None if flat else trade_id,
            revision=1 if prior is None else prior.revision + 1,
            ts_utc_ns=stamp,
        )
        if prior is None:
            repository.insert(value, event_kind=None)
        else:
            repository.replace(value, expected_revision=prior.revision, event_kind=None)

    if fault == "stale-flat":
        position()  # Same native timestamp; its earlier audit sequence must still refuse.
    prior_trade = repository.get(TradeRow, trade_id)
    trade = TradeRow(
        trade_id=trade_id,
        book=record.scope.book,
        venue_id=record.scope.venue_id,
        venue=record.scope.segment,
        symbol=record.instrument.symbol,
        side="LONG",
        family=record.family,
        opened_qty=quantity,
        closed_qty=quantity if closed and fault != "incomplete" else Decimal(0),
        entry_price=order.avg_price or order.price,
        margin_asset="USDT",
        state="CLOSED" if closed else "OPEN_PROTECTED",
        opened_utc_ns=stamp,
        closed_utc_ns=stamp if closed and fault != "missing-close-time" else None,
        revision=1 if prior_trade is None else prior_trade.revision + 1,
        ts_utc_ns=stamp,
    )
    if prior_trade is None:
        repository.insert(trade, event_kind=None)
    else:
        repository.replace(trade, expected_revision=prior_trade.revision, event_kind=None)
    leg_id = "ownership-history-entry-" + trade_id
    prior_leg = repository.get(TradeLegRow, leg_id)
    if prior_leg is None:
        repository.insert(
            TradeLegRow(
                leg_id=leg_id,
                trade_id=trade_id,
                book=record.scope.book,
                venue_id=record.scope.venue_id,
                venue=record.scope.segment,
                symbol=record.instrument.symbol,
                client_id=record.client_id,
                kind="ENTRY",
                qty=quantity,
                price=order.avg_price or order.price,
                ts_utc_ns=stamp,
            ),
            event_kind=None,
        )
    else:
        assert prior_leg.client_id == record.client_id
        assert prior_leg.qty == quantity
    if fault not in {"missing-flat", "stale-flat"}:
        position()


def test_actual_terminal_filled_reservation_and_order_stop_locking_only_after_audited_close_flat(
    tmp_path: Path,
) -> None:
    with native_fill_rig(tmp_path) as rig:
        intent = rig.risk.world.intents[0]
        balance(rig.risk.runtime, intent)
        source = StoreOccupiedInstruments(
            rig.risk.runtime.intents, rig.risk.durable, book_terms=rig.risk.world.policy.book_terms
        )
        event = fill_evidence(rig.fill, OrderStatus.FILLED, rig.fill.order.quantity)
        rig.publisher.fill(rig.fill.dispatch.key, rig.fill.order, event)
        assert source.occupied(intent).owner(intent.instrument_key) is intent.origin
        _project_history(rig.risk.runtime, rig.fill.dispatch, TRADE_ID)
        financial_before = rig.risk.durable.repository.financial_snapshot()
        count_before = rig.fill.journal.owner.call(
            lambda writer: writer.query("SELECT count(*) FROM audit_log")
        )
        replacement = make_intent(
            book=RiskBook.LIVE,
            origin=IntentOrigin.AI,
            opportunity_id=f"opp_{ULID_B}",
            trigger_ref=f"opp_{ULID_B}",
            created_utc_ns=intent.created_utc_ns - 1,
        )
        assert replacement.intent_id != intent.intent_id
        occupied = source.occupied(replacement)
        assert occupied.owner(replacement.instrument_key) is None
        # This is the actual intake ownership predicate only; risk/admission is still required.
        assert _ownership_refusal(replacement, occupied.owner(replacement.instrument_key)) is None
        assert rig.risk.durable.repository.financial_snapshot() == financial_before
        assert (
            rig.fill.journal.owner.call(
                lambda writer: writer.query("SELECT count(*) FROM audit_log")
            )
            == count_before
        )


@pytest.mark.parametrize(
    "fault",
    ["missing-flat", "stale-flat", "nonflat", "incomplete", "missing-close-time", "working"],
)
def test_ambiguous_or_active_closed_history_still_blocks_the_actual_intake_ownership_boundary(
    tmp_path: Path,
    fault: str,
) -> None:
    with ownership_rig(tmp_path) as rig:
        record = working(rig, origin=IntentOrigin.MANUAL)
        _project_history(rig.runtime, record, TRADE_ID, fault=fault, flat=fault != "nonflat")
        candidate = make_intent(book=RiskBook.LIVE, origin=IntentOrigin.AI)
        occupied = rig.source.occupied(candidate)
        assert occupied.owner(candidate.instrument_key) is IntentOrigin.MANUAL
        assert _ownership_refusal(candidate, occupied.owner(candidate.instrument_key)) is (
            RiskCode.SYMBOL_LOCKED_MANUAL
        )


def test_consecutive_origins_preserve_prior_flat_proof_after_current_position_replacement(
    tmp_path: Path,
) -> None:
    with ownership_rig(tmp_path) as rig:
        first = working(rig, origin=IntentOrigin.MANUAL)
        _project_history(rig.runtime, first, TRADE_ID)
        candidate = make_intent(
            book=RiskBook.LIVE,
            origin=IntentOrigin.AI,
            opportunity_id=f"opp_{ULID_B}",
            trigger_ref=f"opp_{ULID_B}",
        )
        assert rig.source.occupied(candidate).owner(candidate.instrument_key) is None
        rig.runtime.intents.receive(candidate)
        second = descriptor(candidate, seed=2)
        rig.runtime.journal.reserve(second)
        second_trade = TRADE_ID + "-second"
        _project_history(rig.runtime, second, second_trade, closed=False, flat=False)
        # The latest position is now nonflat AI; old MANUAL history must not conflict again.
        occupied = rig.source.occupied(candidate)
        assert occupied.owner(candidate.instrument_key) is IntentOrigin.AI
        manual = make_intent(
            book=RiskBook.LIVE,
            origin=IntentOrigin.MANUAL,
            created_utc_ns=candidate.created_utc_ns - 1,
        )
        assert _ownership_refusal(manual, occupied.owner(manual.instrument_key)) is (
            RiskCode.POSITION_CONFLICT
        )
        _project_history(rig.runtime, second, second_trade)
        occupied = rig.source.occupied(manual)
        assert occupied.owner(manual.instrument_key) is None
        assert _ownership_refusal(manual, occupied.owner(manual.instrument_key)) is None


def test_actual_fresh_terminal_metadata_does_not_relock_closed_history_but_economic_changes_do(
    tmp_path: Path,
) -> None:
    with native_fill_rig(tmp_path) as rig:
        original = rig.risk.world.intents[0]
        balance(rig.risk.runtime, original)
        source = StoreOccupiedInstruments(
            rig.risk.runtime.intents, rig.risk.durable, book_terms=rig.risk.world.policy.book_terms
        )
        filled = rig.publisher.fill(
            rig.fill.dispatch.key,
            rig.fill.order,
            fill_evidence(rig.fill, delta=rig.fill.order.quantity / 2),
        )
        canceled = rig.publisher.outcome(
            rig.fill.dispatch.key,
            filled.order,
            native(
                filled.order,
                OrderStatus.CANCELED,
                filled.order.cumulative_quantity,
                exchange_ms=1200,
            ),
        )
        assert canceled.order.state is OrderState.CANCELED
        _project_history(rig.risk.runtime, rig.fill.dispatch, TRADE_ID, preserve_terminal=True)
        candidate = make_intent(
            book=RiskBook.LIVE,
            origin=IntentOrigin.AI,
            opportunity_id=f"opp_{ULID_B}",
            trigger_ref=f"opp_{ULID_B}",
        )
        assert source.occupied(candidate).owner(candidate.instrument_key) is None
        rig.risk.runtime.intents.receive(candidate)
        second = descriptor(candidate, seed=3)
        rig.risk.runtime.journal.reserve(second)
        _project_history(
            rig.risk.runtime, second, TRADE_ID + "-metadata-next", closed=False, flat=False
        )
        assert source.occupied(candidate).owner(candidate.instrument_key) is IntentOrigin.AI
        owner = rig.fill.journal.owner
        repository = Repository(owner, AuditContext("SYSTEM", "ownership.metadata", RiskBook.LIVE))
        before = repository.get(OrderRow, canceled.order.client_id)
        assert before is not None
        prior = rig.risk.runtime.intents.ownership_snapshot(
            RiskBook.LIVE, rig.risk.durable.repository.financial_snapshot()
        )
        clock = owner.clock
        assert isinstance(clock, ManualClock)
        clock_source = rig.risk.durable.repository.clock_source()
        financial_clock = clock_source._clock  # original injected fixture port
        assert isinstance(financial_clock, ManualClock)
        assert (clock.now_utc_ns(), clock.monotonic_ns()) == (
            financial_clock.now_utc_ns(),
            financial_clock.monotonic_ns(),
        )
        clock.advance_ns(1)
        if financial_clock is not clock:
            financial_clock.advance_ns(1)
        assert (clock.now_utc_ns(), clock.monotonic_ns()) == (
            financial_clock.now_utc_ns(),
            financial_clock.monotonic_ns(),
        )
        refreshed = rig.publisher.outcome(
            rig.fill.dispatch.key,
            canceled.order,
            native(
                canceled.order,
                OrderStatus.CANCELED,
                canceled.order.cumulative_quantity,
                exchange_ms=1201,
            ),
        )
        assert refreshed.duplicate is False
        after = repository.get(OrderRow, canceled.order.client_id)
        assert after is not None
        changed = {
            name for name in OrderRow.model_fields if getattr(before, name) != getattr(after, name)
        }
        assert changed == {"revision", "ts_utc_ns"}
        current = rig.risk.runtime.intents.ownership_snapshot(
            RiskBook.LIVE, rig.risk.durable.repository.financial_snapshot()
        )
        client = canceled.order.client_id
        assert dict(current.order_sequences)[client] > dict(prior.order_sequences)[client]
        assert (
            dict(current.order_economic_sequences)[client]
            == (dict(prior.order_economic_sequences)[client])
        )
        assert source.occupied(candidate).owner(candidate.instrument_key) is IntentOrigin.AI
        # Each positive economic change resets its own anchor even if an earlier fault
        # already invalidated the original flat proof; no extra native Risk setup is needed.
        for field in ("cum_qty", "reservation_id"):
            latest = repository.get(OrderRow, client)
            assert latest is not None
            changed_value = (
                latest.cum_qty + Decimal(1) if field == "cum_qty" else "foreign-reservation"
            )
            project_order(
                repository.owner,
                repository.context,
                OrderRow.model_validate(
                    {**vars(latest), field: changed_value, "revision": latest.revision + 1},
                    strict=True,
                ),
                expected_revision=latest.revision,
            )
            observation = rig.risk.runtime.intents.ownership_snapshot(
                RiskBook.LIVE, rig.risk.durable.repository.financial_snapshot()
            )
            assert (
                dict(observation.order_economic_sequences)[client]
                == (dict(observation.order_sequences)[client])
            )
            with pytest.raises(OwnershipUnavailableError):
                source.occupied(candidate)


def test_ownership_history_projects_only_audit_rows_after_its_verified_head(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """P5 RiskDelta: an observation no longer re-reads the book's whole audit history."""
    with native_fill_rig(tmp_path) as rig:
        intents = rig.risk.runtime.intents
        repository = rig.risk.durable.repository
        first = intents.ownership_snapshot(RiskBook.LIVE, repository.financial_digest())
        projected: list[int] = []
        original = execution_repository._ownership_order_projection

        def counted(
            payload: JsonObject,
            action: str,
            book: RiskBook,
            sequence: int,
            previous: dict[str, tuple[OrderRow, int, int]],
        ) -> None:
            projected.append(sequence)
            original(payload, action, book, sequence, previous)

        monkeypatch.setattr(execution_repository, "_ownership_order_projection", counted)
        again = intents.ownership_snapshot(RiskBook.LIVE, repository.financial_digest())
        assert projected == []  # nothing new since this writer's verified head
        assert again.position_history == first.position_history
        assert again.order_economic_sequences == first.order_economic_sequences
        execution_repository._OWNERSHIP_HISTORY.clear()
        full = intents.ownership_snapshot(RiskBook.LIVE, repository.financial_digest())
        assert projected  # the order history exists and the full projection reads it
        assert full.position_history == first.position_history
        assert full.order_economic_sequences == first.order_economic_sequences


def _absence_codec_data() -> execution_repository.PositionAbsenceProof:
    """Untrusted codec DATA only; no read, native pass or financial owner is minted."""
    intent = make_intent()
    before = PositionRow(
        book=intent.book,
        venue_id=intent.instrument_key.venue,
        venue=intent.venue,
        symbol=intent.symbol,
        family=ContractFamily.CRYPTO_PERPETUAL,
        signed_qty=Decimal(2),
        qty_unit="BASE",
        margin_type="ISOLATED",
        margin_asset="USDT",
        ts_utc_ns=1,
    )
    projection = PositionRow.model_validate(
        {
            **vars(before),
            "signed_qty": Decimal(0),
            "margin_type": "UNKNOWN",
            "revision": before.revision + 1,
            "ts_utc_ns": 2,
        },
        strict=True,
    )
    return execution_repository.PositionAbsenceProof(
        before,
        1,
        projection,
        "1" * 64,
        "2" * 64,
        "3" * 64,
        "4" * 64,
        "codec-data-only",
        1,
        2,
        2,
    )


def test_position_absence_codec_distinguishes_projection_from_exchange_observation() -> None:
    proof = _absence_codec_data()
    body = proof.body()
    decoded = execution_repository.position_absence_proof(body, proof.projection)
    assert decoded == proof
    assert decoded.before.signed_qty == Decimal(2)
    assert decoded.projection.signed_qty == Decimal(0)
    assert decoded.projection.update_time_ms is None
    assert decoded.projection.mark_price is None
    assert decoded.projection.unrealized_pnl is None
    assert decoded.projection.margin_type == "UNKNOWN"
    assert body["before_hash"] == effect_hash(proof.before)
    assert body["projection_hash"] == effect_hash(proof.projection)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("signed_qty", Decimal(1)),
        ("mark_price", Decimal(1)),
        ("unrealized_pnl", Decimal(0)),
        ("update_time_ms", 1),
        ("margin_type", "ISOLATED"),
        ("symbol", "FOREIGN"),
        ("revision", 1),
        ("ts_utc_ns", 3),
    ],
)
def test_position_absence_codec_refuses_donated_exchange_or_foreign_facts(
    field: str, value: object
) -> None:
    proof = _absence_codec_data()
    projection = PositionRow.model_validate({**vars(proof.projection), field: value}, strict=True)
    with pytest.raises(RepositoryConflictError, match="OWNERSHIP_POSITION_ABSENCE_DATA_CHANGED"):
        replace(proof, projection=projection).body()


@pytest.mark.parametrize("fault", ["none", "missing-marker", "duplicate-reference", "rollback"])
def test_position_absence_native_sql_pair_is_closed_data_not_adoption(
    tmp_path: Path, fault: str
) -> None:
    """Real FULL row/history mechanics only; no complete read or Source permission."""
    with ownership_rig(tmp_path, observe=False) as rig:
        owner = rig.runtime.journal.owner
        repository = Repository(owner, AuditContext("SYSTEM", "absence.codec-data", RiskBook.LIVE))
        data = _absence_codec_data()
        before = PositionRow.model_validate(
            {**vars(data.before), "book": RiskBook.LIVE, "ts_utc_ns": rig.clock.now_utc_ns()},
            strict=True,
        )
        repository.insert(before, event_kind=None)
        projection = PositionRow.model_validate(
            {**vars(data.projection), "book": RiskBook.LIVE, "ts_utc_ns": rig.clock.now_utc_ns()},
            strict=True,
        )

        def write(writer: WriterConnection) -> None:
            with writer.transaction():
                rows = writer.query(
                    'SELECT audit_seq FROM "position" WHERE book=? AND venue_id=? '
                    "AND venue=? AND symbol=?",
                    (before.book.value, before.venue_id.value, before.venue.value, before.symbol),
                )
                assert len(rows) == 1
                assert type(rows[0][0]) is int
                proof = replace(
                    data,
                    before=before,
                    projection=projection,
                    before_audit_sequence=rows[0][0],
                    as_of_utc_ns=projection.ts_utc_ns,
                )
                reference = rig.intents.position_absence_pending(writer, proof)
                if fault != "missing-marker":
                    AuditLog(writer, rig.clock).append_pending(
                        "reconciliation.native.full_pass",
                        {
                            "format": "trader.native-reconciliation-publication.v1",
                            "native_pass_sha256": proof.native_pass_sha256,
                            "financial_before_sha256": proof.financial_before_sha256,
                            "financial_after_sha256": proof.financial_after_sha256,
                            "position_absence_effects": [reference, reference]
                            if fault == "duplicate-reference"
                            else [reference],
                        },
                        repository.context,
                    )
                if fault == "rollback":
                    raise RuntimeError("declared rollback")

        if fault == "rollback":
            with pytest.raises(RuntimeError, match="declared rollback"):
                owner.call(write)
            assert (
                repository.get(
                    PositionRow,
                    *(before.book.value, before.venue_id.value, before.venue.value, before.symbol),
                )
                == before
            )
            return
        owner.call(write)
        financial = rig.financial.repository.financial_snapshot()
        if fault != "none":
            with pytest.raises(RepositoryConflictError):
                rig.intents.ownership_snapshot(RiskBook.LIVE, financial)
            return
        observed = rig.intents.ownership_snapshot(RiskBook.LIVE, financial)
        assert len(observed.position_history) == 1
        history = observed.position_history[0]
        assert history.absence is not None
        assert history.absence.before == before
        assert history.row == projection
        assert (
            repository.get(
                PositionRow,
                *(before.book.value, before.venue_id.value, before.venue.value, before.symbol),
            )
            == projection
        )
        assert rig.financial.repository.financial_snapshot() == financial


@pytest.mark.parametrize("scenario", ["partial", "full", "zero-new-fill", "terminal"])
def test_actual_query_order_history_requires_its_native_producer_protocol(
    tmp_path: Path, scenario: str
) -> None:
    """Original Query producer and financial commit, including its real two-fill batch."""
    from tests.unit.execution import test_native_query_reconciliation as query_oms  # noqa: PLC0415
    from tests.unit.store.test_order_machine import db_state  # noqa: PLC0415

    with query_oms.query_rig(tmp_path) as current:
        qty = current.record.quantity
        assert qty is not None
        status = (
            OrderStatus.FILLED
            if scenario == "full"
            else OrderStatus.CANCELED
            if scenario == "terminal"
            else OrderStatus.PARTIALLY_FILLED
        )
        prepared, fills = query_oms.prepare(
            current, status, filled=qty if scenario == "full" else qty / 2
        )
        assert len(fills) == 2  # Each original fresh fill has its own audit/outbox.
        query_oms.commit(current, prepared)
        if scenario == "zero-new-fill":
            later, _ = query_oms.prepare(
                current, status, filled=qty / 2, existing_fills=fills, exchange_ms=3000
            )
            query_oms.commit(current, later)
        runtime = current.risk.runtime
        before = db_state(current)
        financial = current.risk.durable.repository.financial_digest()
        snapshot = runtime.intents.ownership_snapshot(RiskBook.LIVE, financial)
        row = next(
            order for order in snapshot.orders if order.client_id == current.record.client_id
        )
        assert row.cum_qty == (qty if scenario == "full" else qty / 2)
        assert row.state == status.value
        assert row.last_source == EvidenceSource.QUERY.value
        assert db_state(current) == before
        assert current.risk.durable.repository.financial_digest() == financial
        assert (
            runtime.intents.ownership_snapshot(RiskBook.LIVE, financial).orders == snapshot.orders
        )
        if scenario == "zero-new-fill":

            def exact_no_outbox(writer: WriterConnection) -> None:
                sequences = writer.query(
                    'SELECT audit_seq FROM "order" WHERE client_id=?',
                    (current.record.client_id,),
                )
                assert len(sequences) == 1
                assert (
                    writer.query("SELECT seq FROM event_outbox WHERE audit_seq=?", sequences[0])
                    == []
                )

            runtime.core_writer.call(exact_no_outbox, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)


@pytest.mark.parametrize(
    "damage",
    [
        "unknown-action",
        "missing-context",
        "extra-field",
        "missing-field",
        "wrong-key",
        "before-hash",
        "effect-hash",
        "revision-gap",
        "utc-regression",
        "foreign-symbol",
        "foreign-origin",
        "changed-quantity",
        "cum-regression",
        "overfill",
        "bound-order-id",
        "foreign-actor",
        "foreign-component",
        "missing-note",
    ],
)
def test_actual_query_order_history_refuses_audited_donated_successors(  # noqa: C901, PLR0915 -- Keep real audited defects and their exact original guard/site oracles together.
    tmp_path: Path, damage: str
) -> None:
    """Malformed but genuinely appended audit DATA never becomes a Query successor."""
    from tests.unit.execution import test_native_query_reconciliation as query_oms  # noqa: PLC0415

    with query_oms.query_rig(tmp_path) as current:
        qty = current.record.quantity
        assert qty is not None
        prepared, _ = query_oms.prepare(current, OrderStatus.PARTIALLY_FILLED, filled=qty / 2)
        query_oms.commit(current, prepared)
        runtime = current.risk.runtime
        financial = current.risk.durable.repository.financial_digest()
        observed = runtime.intents.ownership_snapshot(RiskBook.LIVE, financial)
        old = next(row for row in observed.orders if row.client_id == current.record.client_id)
        old_sequence = dict(observed.order_sequences)[old.client_id]

        def write(writer: WriterConnection) -> None:
            with writer.transaction():
                values = {**vars(old), "revision": old.revision + 1, "ts_utc_ns": old.ts_utc_ns + 1}
                changes: dict[str, object] = {
                    "revision-gap": old.revision + 2,
                    "utc-regression": old.ts_utc_ns - 1,
                    "foreign-symbol": "ETHUSDT",
                    "foreign-origin": "DONATED_ORIGIN",
                    "changed-quantity": qty + 1,
                    "cum-regression": old.cum_qty - qty / 4,
                    "overfill": qty + 1,
                    "bound-order-id": "DONATED_OPAQUE_ID",
                }
                field = {
                    "revision-gap": "revision",
                    "utc-regression": "ts_utc_ns",
                    "foreign-symbol": "symbol",
                    "foreign-origin": "origin",
                    "changed-quantity": "qty",
                    "cum-regression": "cum_qty",
                    "overfill": "cum_qty",
                    "bound-order-id": "order_id",
                }.get(damage)
                if field is not None:
                    values[field] = changes[damage]
                successor = OrderRow.model_validate(values, strict=True)
                payload: dict[str, object] = {
                    "table": "order",
                    "key": [old.client_id],
                    "after": plain_object(successor),
                    "effect_hash": effect_hash(successor),
                    "before_hash": effect_hash(old),
                }
                if damage == "extra-field":
                    payload["donated"] = True
                elif damage == "missing-field":
                    del payload["before_hash"]
                elif damage == "wrong-key":
                    payload["key"] = ["DONATED_CLIENT"]
                elif damage == "before-hash":
                    payload["before_hash"] = "0" * 64
                elif damage == "effect-hash":
                    payload["effect_hash"] = "0" * 64
                action = (
                    "DONATED_QUERY_ACTION"
                    if damage == "unknown-action"
                    else "OMS_QUERY_ORDER_RECONCILED"
                )
                context = AuditContext(
                    "DONATED_ACTOR" if damage == "foreign-actor" else old.origin,
                    "donated.query" if damage == "foreign-component" else "execution.oms.query",
                    old.book,
                )
                audit = AuditLog(writer, runtime.clock)
                sequence = audit.append_pending(action, payload, context).sequence
                actual = audit.payload(sequence)
                previous = {old.client_id: (old, old_sequence, old_sequence)}
                if damage == "missing-context":
                    with pytest.raises(RepositoryConflictError) as caught:
                        execution_repository._ownership_order_projection(
                            actual, action, old.book, sequence, previous
                        )
                else:
                    with pytest.raises(RepositoryConflictError) as caught:
                        execution_repository._ownership_order_projection(
                            actual, action, old.book, sequence, previous, writer=writer, audit=audit
                        )
                expected = {
                    "unknown-action": "OWNERSHIP_ORDER_HISTORY_ACTION_REFUSED",
                    "missing-context": "OWNERSHIP_QUERY_NATIVE_CONTEXT_REQUIRED",
                    "extra-field": "OWNERSHIP_QUERY_NATIVE_CONTEXT_REQUIRED",
                    "missing-field": "OWNERSHIP_QUERY_NATIVE_CONTEXT_REQUIRED",
                    "wrong-key": "OWNERSHIP_QUERY_SUCCESSOR_CHANGED",
                    "before-hash": "OWNERSHIP_QUERY_SUCCESSOR_CHANGED",
                    "effect-hash": "OWNERSHIP_ORDER_HISTORY_EFFECT_CHANGED",
                    "revision-gap": "OWNERSHIP_QUERY_SUCCESSOR_CHANGED",
                    "utc-regression": "OWNERSHIP_QUERY_SUCCESSOR_CHANGED",
                    "foreign-symbol": "OWNERSHIP_QUERY_SUCCESSOR_CHANGED",
                    "foreign-origin": "OWNERSHIP_QUERY_SUCCESSOR_CHANGED",
                    "changed-quantity": "OWNERSHIP_QUERY_SUCCESSOR_CHANGED",
                    "cum-regression": "OWNERSHIP_QUERY_SUCCESSOR_CHANGED",
                    "overfill": "OWNERSHIP_QUERY_SUCCESSOR_CHANGED",
                    "bound-order-id": "OWNERSHIP_QUERY_SUCCESSOR_CHANGED",
                    "foreign-actor": "OWNERSHIP_QUERY_AUDIT_OWNER_CHANGED",
                    "foreign-component": "OWNERSHIP_QUERY_AUDIT_OWNER_CHANGED",
                }
                if damage != "missing-note":
                    assert str(caught.value) == expected[damage]
                if damage in {"foreign-actor", "foreign-component"}:
                    query_code = execution_repository._ownership_query_projection.__code__
                    context_codes = tuple(
                        value
                        for value in query_code.co_consts
                        if isinstance(value, type(write.__code__)) and value.co_name == "context"
                    )
                    assert len(context_codes) == 1
                    actual_context_sequences: list[int] = []
                    trace = caught.value.__traceback__
                    while trace is not None:
                        if trace.tb_frame.f_code is context_codes[0]:
                            at = trace.tb_frame.f_locals["at"]
                            assert type(at) is int
                            actual_context_sequences.append(at)
                        trace = trace.tb_next
                    # A later missing-note context has the same error label;
                    # only this actual order-audit site proves the selected guard.
                    assert actual_context_sequences == [sequence]
                assert previous == {old.client_id: (old, old_sequence, old_sequence)}

        runtime.core_writer.call(write, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        assert current.risk.durable.repository.financial_digest() == financial


@pytest.mark.parametrize(
    "damage", ["event-source", "missing-event", "outbox-kind", "missing-outbox", "outcome-outbox"]
)
def test_actual_query_order_history_refuses_broken_physical_causal_rows(  # noqa: PLR0915 -- Keep original protection, one media fault and restored-schema consumer oracle together.
    tmp_path: Path, damage: str
) -> None:
    """Corrupt one physical row of an otherwise genuine original Query commit."""
    import sqlite3  # noqa: PLC0415

    from tests.unit.execution import test_native_query_reconciliation as query_oms  # noqa: PLC0415
    from trader.store.audit_db import AuditIntegrityError  # noqa: PLC0415

    with query_oms.query_rig(tmp_path) as current:
        qty = current.record.quantity
        assert qty is not None
        status = (
            OrderStatus.CANCELED if damage == "outcome-outbox" else OrderStatus.PARTIALLY_FILLED
        )
        prepared, _ = query_oms.prepare(current, status, filled=qty / 2)
        query_oms.commit(current, prepared)
        runtime = current.risk.runtime
        financial = current.risk.durable.repository.financial_digest()

        def corrupt(writer: WriterConnection) -> None:
            with writer.transaction():
                params: tuple[int | float | str | bytes | None, ...] = ()
                if damage == "event-source":
                    sql = "UPDATE order_event SET source=? WHERE source=?"
                    params = (EvidenceSource.STREAM.value, EvidenceSource.QUERY.value)
                    trigger = "order_event_no_update"
                elif damage == "missing-event":
                    sql = "DELETE FROM order_event WHERE source=?"
                    params = (EvidenceSource.QUERY.value,)
                    trigger = "order_event_no_delete"
                else:
                    action = (
                        "OMS_QUERY_OUTCOME_RECORDED"
                        if damage == "outcome-outbox"
                        else "OMS_QUERY_FILL_RECORDED"
                    )
                    rows = writer.query(
                        "SELECT seq FROM audit_log WHERE action=? ORDER BY seq LIMIT 1", (action,)
                    )
                    assert len(rows) == 1
                    params = rows[0]
                    if damage == "missing-outbox":
                        sql = "DELETE FROM event_outbox WHERE audit_seq=?"
                        trigger = "event_outbox_no_delete"
                    else:
                        sql = "UPDATE event_outbox SET kind='DONATED' WHERE audit_seq=?"
                        trigger = "event_outbox_no_update"
                schema = writer.query(
                    "SELECT sql FROM sqlite_master WHERE type='trigger' AND name=?", (trigger,)
                )
                assert len(schema) == 1
                assert type(schema[0][0]) is str
                definition = schema[0][0]
                with pytest.raises(
                    sqlite3.IntegrityError, match=r"append-only row|Phase5 rows cannot be deleted"
                ):
                    writer.execute(sql, params)
                # Original E4/PAPER media-fault fixture pattern. Restore the
                # exact original trigger before the real consumer is observed.
                drop = {
                    "order_event_no_update": "DROP TRIGGER order_event_no_update",
                    "order_event_no_delete": "DROP TRIGGER order_event_no_delete",
                    "event_outbox_no_update": "DROP TRIGGER event_outbox_no_update",
                    "event_outbox_no_delete": "DROP TRIGGER event_outbox_no_delete",
                }[trigger]
                writer.execute(drop)
                try:
                    result = writer.execute(sql, params)
                finally:
                    writer.execute(definition)
                assert result.rowcount >= 1
                assert writer.query(
                    "SELECT sql FROM sqlite_master WHERE type='trigger' AND name=?", (trigger,)
                ) == [(definition,)]

        runtime.core_writer.call(corrupt, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        with pytest.raises((RepositoryConflictError, AuditIntegrityError)):
            runtime.intents.ownership_snapshot(RiskBook.LIVE, financial)
        assert current.risk.durable.repository.financial_digest() == financial


@pytest.mark.parametrize("action", ["OMS_SYSTEM_QUERY_ORDER_RECONCILED", "SYSTEM_ORDER_NOT_SENT"])
def test_system_history_actions_require_original_writer_context(
    tmp_path: Path, action: str
) -> None:
    """A complete donated after-image cannot grant its missing native audit context.

    Unlike the original PRIMARY fixture, this refusal control borrows a real
    registered Engine solely to construct its native request metadata. It never
    reserves, sends, publishes a SYSTEM snapshot or claims a native positive.
    """
    from tests.unit.service.test_system_startup_recovery import (  # noqa: PLC0415
        _native_system_actors,
        _real_clock_risk,
        _system_settings,
    )
    from tests.unit.store.test_system_order_snapshots import system_record  # noqa: PLC0415
    from trader.store.journal_db import DbJournal  # noqa: PLC0415

    with _real_clock_risk(tmp_path / "risk") as risk:
        settings = _system_settings(tmp_path / "settings")
        writer_owner = risk.runtime.core_writer

        def physical(writer: WriterConnection) -> tuple[object, ...]:
            assert writer is writer_owner._writer
            assert writer_owner.audit_connection_is_owned(writer)
            return (
                AuditLog(writer, risk.runtime.clock).verify(),
                tuple(writer.query('SELECT * FROM "order"')),
                tuple(writer.query('SELECT * FROM "dispatch"')),
                tuple(writer.query('SELECT * FROM "event_outbox"')),
            )

        async def snapshot() -> tuple[object, ...]:
            return await asyncio.to_thread(
                writer_owner.call, physical, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
            )

        async def scenario() -> None:
            async with _native_system_actors(settings, risk) as actors:
                record = system_record(actors.engine)
                journal = actors.engine._journal
                assert type(journal) is DbJournal
                before = journal.initial_order(record)
                after = OrderRow.model_validate(
                    {
                        **vars(before),
                        "state": "UNKNOWN"
                        if action == "OMS_SYSTEM_QUERY_ORDER_RECONCILED"
                        else "REJECTED",
                        "revision": before.revision + 1,
                        "ts_utc_ns": before.ts_utc_ns + 1,
                    },
                    strict=True,
                )
                payload: JsonObject = {
                    "table": "order",
                    "key": [after.client_id],
                    "after": plain_object(after),
                    "effect_hash": effect_hash(after),
                    "before_hash": effect_hash(before),
                }
                previous = {before.client_id: (before, 1, 1)}
                database = await snapshot()
                financial = risk.durable.repository.financial_snapshot()
                with pytest.raises(RepositoryConflictError) as caught:
                    execution_repository._ownership_order_projection(
                        payload, action, before.book, 3, previous
                    )
                assert str(caught.value) == "OWNERSHIP_SYSTEM_NATIVE_CONTEXT_REQUIRED"
                assert previous == {before.client_id: (before, 1, 1)}
                assert await snapshot() == database
                assert risk.durable.repository.financial_snapshot() == financial
                assert not actors.engine._submitted
                assert actors.owner._users == {}
                assert actors.owner._system_unobserved == {}

        asyncio.run(scenario())


def test_original_v2_system_query_has_complete_ownership_projection(tmp_path: Path) -> None:  # noqa: PLR0915 -- Keep genuine issuer, FULL, ownership projection and financial oracles in the same native lifetime.
    """Actual original V2 QUERY/FULL, then the unchanged public ownership reader.

    The selected query/fill inputs are declared DATA. The actual original
    Engine issues the SYSTEM record, and original OMS/Writer/financial methods
    publish it. This is native SQL consumer evidence, never a Source context,
    Cover, native venue report, factory or LIVE permission.
    """
    from tests.unit.execution.test_system_query_publication import (  # noqa: PLC0415
        SystemSqlReceiver,
        prepare_system,
    )
    from tests.unit.service.test_system_startup_recovery import (  # noqa: PLC0415
        _real_clock_risk,
        _system_settings,
    )
    from tests.unit.store.test_system_order_snapshots import issued_system_actors  # noqa: PLC0415
    from trader.store.journal_db import DbJournal  # noqa: PLC0415
    from trader.store.repos.models import FillRow  # noqa: PLC0415

    with _real_clock_risk(tmp_path / "risk") as risk:
        settings = _system_settings(tmp_path / "settings")

        async def scenario() -> None:
            async with issued_system_actors(settings, risk) as (actors, record):
                journal = actors.engine._journal
                assert type(journal) is DbJournal
                journal.reserve(record)
                assert journal.claim_sent(record)
                oms = actors.owner.native_composition()._oms
                prepared, fill = await asyncio.to_thread(prepare_system, oms, record)
                data = prepared.prepared.data
                assert data.lifecycle == ()
                assert data.ledger_before == data.ledger_after
                before = risk.durable.repository.financial_snapshot()
                receiver = SystemSqlReceiver(risk, oms, prepared)
                await asyncio.to_thread(
                    risk.durable.repository.commit_reconciliation,
                    prepared.prepared,
                    receiver.binding,
                )
                financial = risk.durable.repository._digest
                actual = await asyncio.to_thread(
                    risk.runtime.intents.ownership_snapshot, RiskBook.LIVE, financial
                )
                rows = tuple(row for row in actual.orders if row.client_id == record.client_id)
                assert len(rows) == 1
                row = rows[0]
                assert row.state == OrderState.PARTIALLY_FILLED.value
                assert row.cum_qty == fill.quantity
                assert row.reduce_only
                assert row.origin == GateOrigin.SYSTEM.value
                assert row.reservation_id is None
                assert record.side is not None
                assert row.side == record.side.value
                assert actual.publication.sha256 == financial
                assert dict(actual.order_sequences)[row.client_id] > 0
                assert risk.durable.repository.financial_snapshot() == before

                def inspect(writer: WriterConnection) -> None:
                    assert writer is journal.owner._writer
                    assert journal.owner.audit_connection_is_owned(writer)
                    audit = AuditLog(writer, journal.clock)
                    audit.verify()
                    stored = load_row(
                        writer,
                        FillRow,
                        (
                            fill.scope.venue_id.value,
                            fill.key.segment.value,
                            fill.key.symbol,
                            fill.trade_id,
                        ),
                        journal.clock,
                    )
                    assert stored is not None
                    assert stored.trade_ref == record.trade_id
                    assert stored.side == row.side
                    assert stored.qty == fill.quantity
                    assert stored.realized_pnl == fill.realized_pnl
                    assert stored.commission == fill.commission
                    assert stored.commission_asset == fill.commission_asset

                await asyncio.to_thread(
                    journal.owner.call, inspect, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
                )

        asyncio.run(scenario())
