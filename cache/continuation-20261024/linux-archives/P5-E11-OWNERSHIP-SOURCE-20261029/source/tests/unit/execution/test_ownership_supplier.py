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

from tests.unit.execution.test_journal_model import make_record
from tests.unit.execution.test_native_oms_outcome import native_fill_rig
from tests.unit.execution.test_oms_fills import fill_evidence
from tests.unit.execution.test_reservations_handoff import clock_config, live_world
from tests.unit.risk.support import TRADE_ID, make_intent
from trader.risk.memory_store import PreparedStateEvents, StateEventsCommitted
from trader.store import core_database_settings
from trader.store.audit_db import AuditContext
from trader.store.repos.base import Repository, RepositoryConflictError
from trader.store.repos.models import OrderRow, PositionRow, TradeLegRow, TradeRow
from trader.store.repos.portfolio import PortfolioRepository
from trader.store.runtime import ExecutionStoreRuntime
from trader.store.writer_thread import WriterClosedError
from trader.sys.service.risk_wiring import DurableRiskPublication
from trader.sys.service.trade_wiring import OwnershipUnavailableError, StoreOccupiedInstruments
from trader_domain.clock import ManualClock
from trader_domain.contract_family import ContractFamily
from trader_domain.exchange_models import OrderStatus
from trader_domain.guard_wire import GateOrigin, WriteRequest
from trader_domain.guard_wire import decode as decode_write
from trader_domain.guard_wire import encode as encode_write
from trader_domain.risk_intent import IntentOrigin, RiskBook, TradeIntent
from trader_domain.risk_reservations import empty_ledger
from trader_domain.risk_state import establish_restored, transition_records
from trader_domain.venue_models import VenueBalance, VenueScope

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

    from tests.unit.risk.test_engine_evaluate import World
    from trader_domain.exec_journal import DispatchRecord


@dataclass
class OwnershipRig:
    runtime: ExecutionStoreRuntime
    financial: DurableRiskPublication
    clock: ManualClock
    world: World
    source: StoreOccupiedInstruments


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
    world = live_world()
    clock = ManualClock(world.inputs.now_utc_ns)
    runtime = ExecutionStoreRuntime(clock, journal_timeout_ms=500)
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
        source = StoreOccupiedInstruments(
            runtime.intents, financial, book_terms=world.policy.book_terms
        )
        yield OwnershipRig(runtime, financial, clock, world, source)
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
        repository.replace(unknown, expected_revision=1, event_kind=None)
        assert rig.source.occupied(rig.world.intents[0]).owner(record.instrument) is IntentOrigin.AI
        filled = OrderRow.model_validate(
            {**vars(unknown), "state": "FILLED", "cum_qty": Decimal(1), "revision": 3}, strict=True
        )
        repository.replace(filled, expected_revision=2, event_kind=None)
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
            repository = Repository(
                rig.runtime.journal.owner,
                AuditContext("SYSTEM", "ownership.fixture", RiskBook.LIVE),
            )
            repository.insert(rig.runtime.journal.initial_order(system), event_kind=None)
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
        original = one.runtime.intents.owner
        try:
            one.runtime.intents.owner = two.runtime.intents.owner
            with pytest.raises(OwnershipUnavailableError):
                one.source.occupied(one.world.intents[0])
        finally:
            one.runtime.intents.owner = original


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
