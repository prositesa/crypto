"""Original Engine/SYSTEM census and actual Source/FULL controls.

The primitive controls reach the native census through the original V2 issuer.
The whole receiver uses historical native TX1/TX2 and the actual current Source;
its private peer facts are DATA, never Source, financial or LIVE authority.
Native qualification and complete close/cancel/replay acceptance remain open.
"""

from __future__ import annotations

import asyncio
import sys
from contextlib import contextmanager
from dataclasses import dataclass, replace
from hashlib import sha256
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.service.test_system_startup_recovery import (
    _native_system_actors,
    _real_clock_risk,
    _system_settings,
)
from tests.unit.store.test_system_order_snapshots import issued_system_actors, system_record
from trader.store.audit_db import AuditLog
from trader.store.journal_db import DbJournal, system_orders_for
from trader.store.repos.recon_runtime import NativeReconRepository
from trader_domain.clock import ManualClock, SystemClock
from trader_domain.exec_journal import JournalConflictError
from trader_domain.exec_machine import OrderState
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_ports import AuditWriteError
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path
    from types import CodeType

    from tests.unit.risk.test_engine_evaluate import World
    from tests.unit.service.test_native_recon_absence_receiver import _Receiver
    from trader.adapters.base.sbox_verbs import GateReadRequest
    from trader.execution.protection import Cover, ProtectionDesk
    from trader.store.audit_db import AuditHead
    from trader.store.connection import WriterConnection
    from trader.store.runtime import ExecutionStoreRuntime
    from trader.sys.service.recon_runtime import NativeLocalStateSource
    from trader_domain.exec_journal import DispatchRecord
    from trader_domain.guard_wire import GateOutcome


def test_actual_v2_system_order_is_in_the_original_owned_writer_census(tmp_path: Path) -> None:
    """Real Engine issuance and original TX1/TX2 precede the same-turn read."""
    with _real_clock_risk(tmp_path / "risk") as risk:
        settings = _system_settings(tmp_path / "settings")

        async def scenario() -> None:
            async with issued_system_actors(settings, risk) as (actors, record):
                journal = actors.engine._journal
                assert type(journal) is DbJournal
                snapshots = system_orders_for(journal)
                assert snapshots is not None
                journal.reserve(record)
                assert journal.claim_sent(record)
                repository = NativeReconRepository(
                    risk.runtime.intents,
                    snapshots.machine,
                    timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
                )
                digest = risk.durable.repository._digest

                def physical(writer: WriterConnection) -> tuple[object, ...]:
                    assert writer is journal.owner._writer
                    assert journal.owner.audit_connection_is_owned(writer)
                    audit = AuditLog(writer, journal.clock)
                    audit.verify()
                    return (
                        audit.head(),
                        tuple(writer.query('SELECT * FROM "order" ORDER BY client_id')),
                        tuple(writer.query("SELECT * FROM dispatch ORDER BY dk")),
                        tuple(writer.query("SELECT * FROM order_machine ORDER BY dk")),
                    )

                before = await asyncio.to_thread(
                    journal.owner.call, physical, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
                )
                census = await asyncio.to_thread(
                    repository._local_census_owned,
                    RiskBook.LIVE,
                    VenueId.BINANCE,
                    digest,
                    system_journal=journal,
                )
                assert census.inventory.machines == ()
                assert len(census.inventory.orders) == 1
                assert len(census.inventory.system_orders) == 1
                retained, order = census.inventory.system_orders[0]
                assert retained.body() == record.body()
                assert order is census.inventory.orders[0]
                assert order.state is OrderState.SENT
                assert order.client_id == record.client_id
                assert order.scope == record.scope
                assert order.key == record.instrument
                assert order.quantity == record.quantity
                assert census.inventory.audit == before[0]
                # Default None retains the old PRIMARY-only observation ABI.
                old = await asyncio.to_thread(
                    repository._local_census_owned, RiskBook.LIVE, VenueId.BINANCE, digest
                )
                assert old.inventory.orders == ()
                assert old.inventory.machines == ()
                assert old.inventory.system_orders == ()
                assert (
                    await asyncio.to_thread(
                        journal.owner.call, physical, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
                    )
                    == before
                )
                assert risk.durable.repository._digest == digest
                assert actors.owner._system_unobserved == {}

        asyncio.run(scenario())


@dataclass(frozen=True)
class _NativeSourceHistory:
    """Original durable history facts, never a current Source or admission owner."""

    directory: Path
    clock: ManualClock
    world: World
    boot_id: str
    record: DispatchRecord
    plan_sha256: str
    audit_sequence: int
    audit_row_hash: str


def _seed_native_primary_history(  # noqa: PLR0915 -- Preserve the original native producer inputs and complete close before reopening its SQLite.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> _NativeSourceHistory:
    """Use the original fixture593 producer, losing observation only after TX2.

    Synthetic market/Guard facts remain explicit DATA. Neither these nor the
    historical producer fixture establish current Source/LIVE readiness.
    """
    from tests.unit.execution.test_engine import DEADLINE, START_MONO  # noqa: PLC0415
    from tests.unit.execution.test_reservations_handoff import (  # noqa: PLC0415
        HandoffRig,
        HandoffSource,
    )
    from tests.unit.marketdata.support import mark_event, receipt_at, tick, top_event  # noqa: PLC0415
    from tests.unit.risk.fakes import StaticGuard, StaticLeverage  # noqa: PLC0415
    from tests.unit.risk.test_collector import _terms  # noqa: PLC0415
    from tests.unit.risk.test_engine_evaluate import RELEASE  # noqa: PLC0415
    from tests.unit.service.test_binance_capabilities import _native_parts, _publish_data  # noqa: PLC0415
    from tests.unit.service.test_order_records import compose_records  # noqa: PLC0415
    from tests.unit.service.test_runtime_inputs import _predispatch_projection_data  # noqa: PLC0415
    from tests.unit.store.test_order_machine import native_machine_risk  # noqa: PLC0415
    from trader.adapters.base.sbox_client import SignedVenueClient  # noqa: PLC0415
    from trader.marketdata.state import SourceClass  # noqa: PLC0415
    from trader.risk.engine import RiskEngine  # noqa: PLC0415
    from trader.risk.inputs import GuardSources, OwnedInstruments  # noqa: PLC0415
    from trader.store.repos.native import intent_copy  # noqa: PLC0415
    from trader.sys.power.boot import read_boot_id  # noqa: PLC0415
    from trader.sys.service.risk_wiring import DurableRiskPublication  # noqa: PLC0415
    from trader.sys.service.runtime_inputs import NativeMarketPlans  # noqa: PLC0415
    from trader.sys.service.sbox_channel import NativeImageRegistry  # noqa: PLC0415
    from trader_domain.canonical_json import canonical_bytes  # noqa: PLC0415
    from trader_domain.guard_wire import GuardFacts  # noqa: PLC0415
    from trader_domain.risk_intent import parse_intent_json  # noqa: PLC0415
    from trader_domain.risk_records import plain_object  # noqa: PLC0415
    from trader_domain.venues import InstrumentKey  # noqa: PLC0415

    directory = tmp_path / "history"
    directory.mkdir(mode=0o700, parents=True)
    _publish_data(monkeypatch)
    history: _NativeSourceHistory | None = None
    with native_machine_risk(
        directory, requested_leverage=1, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
    ) as baseline:
        writer_owner = baseline.runtime.core_writer
        intent_data = plain_object(intent_copy(baseline.world.intents[0]))
        intent_data["time_in_force"] = "IOC"
        initial = baseline.world.intents[0]
        market = next(
            row
            for row in baseline.world.inputs.markets
            if row.key == InstrumentKey(initial.venue, initial.symbol)
        )
        assert market.liquidity.top is not None
        intent_data["entry_price"] = str(market.liquidity.top.best_ask)
        original = replace(
            baseline,
            world=replace(
                baseline.world,
                intents=(parse_intent_json(canonical_bytes(intent_data)),),
            ),
        )
        clock = original.runtime.clock
        assert type(clock) is ManualClock
        clock.advance_ns(START_MONO)
        clock.step_utc_ns(-START_MONO)

        async def seed() -> _NativeSourceHistory:  # noqa: PLR0915 -- One genuine native producer lifetime, with no donated origin.
            async with _native_parts(tmp_path / "market", original, prepare_risk=True) as (
                capabilities,
                _clock,
            ):
                bundle, source, hub = (
                    capabilities._bundle,
                    capabilities._source,
                    capabilities._hub,
                )
                financial = bundle.financial
                assert type(financial) is DurableRiskPublication
                key = InstrumentKey(initial.venue, initial.symbol)
                captured = source.reader.capture_risk_listing(key.segment)
                assert captured is not None
                native_spec = OwnedInstruments(bundle.repository.market_source()).instrument(key)
                assert native_spec is not None
                assert native_spec == captured.listing.spec(key.symbol)
                consumed_world = replace(
                    original.world,
                    inputs=original.world.inputs.model_copy(
                        update={
                            "instruments": tuple(
                                native_spec if item.key == key else item
                                for item in original.world.inputs.instruments
                            )
                        }
                    ),
                )
                actual = HandoffRig(
                    original.runtime,
                    financial,
                    RiskEngine(
                        bundle.repository,
                        HandoffSource(consumed_world, bundle.repository),
                        release_sha256=RELEASE,
                    ),
                    consumed_world,
                )
                intent = actual.world.intents[0]
                observed = next(row for row in actual.world.inputs.markets if row.key == key)
                assert observed.mark is not None
                assert observed.liquidity.top is not None
                event_ms = clock.now_utc_ns() // 1_000_000
                hub._store.apply_book_top(
                    top_event(
                        symbol=intent.symbol,
                        event_ms=event_ms,
                        bid=str(observed.liquidity.top.best_bid),
                        ask=str(observed.liquidity.top.best_ask),
                    ),
                    receipt_at(clock),
                    source_class=SourceClass.REALTIME,
                    connection="fstream/public",
                )
                hub._store.apply_mark(
                    mark_event(
                        tick(
                            symbol=intent.symbol,
                            event_ms=event_ms,
                            mark=observed.mark.mark_price,
                        )
                    ),
                    receipt_at(clock),
                    connection="fstream/market",
                )
                policy = actual.world.policy_of(intent)
                assert policy.ceiling is not None
                assert type(policy.guard) is GuardFacts
                assert policy.guard_leverage is not None
                guard_data = StaticGuard(view=policy.ceiling, snapshot=policy.guard)
                registry_source = capabilities._registry.source
                assert type(registry_source) is NativeImageRegistry
                settings = registry_source._settings
                from trader.execution.intake import IntentIntake  # noqa: PLC0415

                intake = IntentIntake(actual.engine)
                async with _predispatch_projection_data(
                    monkeypatch, settings, actual.runtime, financial, key
                ) as (projection, _read_calls):
                    plans = NativeMarketPlans(
                        settings,
                        bundle,
                        source,
                        hub,
                        scope=capabilities._scope,
                        intake=intake,
                        capabilities=capabilities,
                        guards=GuardSources(
                            live_ceilings=guard_data,
                            live_facts=guard_data,
                            live_leverage=StaticLeverage(
                                {policy.guard_leverage.key: policy.guard_leverage}
                            ),
                        ),
                        terms=_terms(policy),
                        projection=projection,
                    )
                    async with compose_records(
                        settings, actual, plans=plans, intake=intake
                    ) as current:
                        # Observe the original send coroutine AFTER real TX2.
                        # No return, signed reply, NOT_SENT or readiness is supplied.
                        code = SignedVenueClient.write.__code__
                        reached: list[CodeType] = []

                        def lose_observer(actual_code: CodeType, _offset: int) -> None:
                            assert actual_code is code
                            reached.append(actual_code)
                            raise asyncio.CancelledError("controlled observation loss after TX2")

                        available = tuple(i for i in range(6) if sys.monitoring.get_tool(i) is None)
                        assert available
                        tool = available[0]
                        sys.monitoring.use_tool_id(tool, "historical-primary-post-tx2")
                        try:
                            sys.monitoring.register_callback(
                                tool, sys.monitoring.events.PY_START, lose_observer
                            )
                            sys.monitoring.set_local_events(
                                tool, code, sys.monitoring.events.PY_START
                            )
                            with pytest.raises(asyncio.CancelledError):
                                await current.engine.submit(intent, deadline_ns=DEADLINE)
                        finally:
                            sys.monitoring.set_local_events(tool, code, 0)
                            sys.monitoring.register_callback(
                                tool, sys.monitoring.events.PY_START, None
                            )
                            sys.monitoring.free_tool_id(tool)
                        assert reached == [code]
                        assert sys.monitoring.get_tool(tool) is None
                        journal = current.engine._journal
                        assert type(journal) is DbJournal
                        record = await asyncio.to_thread(journal.record, current.key)
                        assert record is not None
                        assert record.tx2_boot_id == read_boot_id()
                        assert await asyncio.to_thread(journal.dispatch_state, current.key) in {
                            "SENT",
                            "UNKNOWN",
                        }
                        raw = await asyncio.to_thread(
                            current.records._machine._plan_origin_owned, current.key
                        )
                        assert raw is not None

                        def audit_sequence(writer: WriterConnection) -> AuditHead:
                            assert writer is writer_owner._writer
                            assert writer_owner.audit_connection_is_owned(writer)
                            return AuditLog(writer, clock).verify()

                        sequence = await asyncio.to_thread(
                            writer_owner.call,
                            audit_sequence,
                            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
                        )
                        return _NativeSourceHistory(
                            directory,
                            clock,
                            consumed_world,
                            record.tx2_boot_id,
                            record,
                            sha256(raw).hexdigest(),
                            sequence.sequence,
                            sequence.row_hash,
                        )

        history = asyncio.run(seed())

        # Capture the real final physical prefix AFTER original actor/worker
        # cleanup; that cleanup is allowed to append its own genuine records.
        def final_sequence(writer: WriterConnection) -> AuditHead:
            assert writer is writer_owner._writer
            assert writer_owner.audit_connection_is_owned(writer)
            return AuditLog(writer, clock).verify()

        final = writer_owner.call(final_sequence, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        history = replace(
            history,
            audit_sequence=final.sequence,
            audit_row_hash=final.row_hash,
        )
    assert writer_owner.closed
    assert history is not None
    return history


@contextmanager
def _reopen_native_source_history(history: _NativeSourceHistory) -> Iterator[ExecutionStoreRuntime]:
    """Open the SAME real SQLite and original Clock, without a state reconstruction."""
    from trader.store import core_database_settings  # noqa: PLC0415
    from trader.store.runtime import ExecutionStoreRuntime  # noqa: PLC0415
    from trader.sys.power.boot import read_boot_id  # noqa: PLC0415

    assert read_boot_id() == history.boot_id
    assert (history.directory / "core.db").is_file()
    store = ExecutionStoreRuntime(history.clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    try:
        store.open_writer(
            core_database_settings(history.directory, busy_timeout_ms=500),
            wait_for_dead_holder=True,
        )
        assert store.clock is history.clock
        writer_owner = store.core_writer
        grade = store.grade()

        def verify(writer: WriterConnection) -> None:
            assert writer is writer_owner._writer
            assert writer_owner.audit_connection_is_owned(writer)
            audit = AuditLog(writer, history.clock)
            head = audit.verify()
            assert head.sequence == history.audit_sequence + 1
            assert writer.query(
                "SELECT row_hash FROM audit_log WHERE seq=?", (history.audit_sequence,)
            ) == [(history.audit_row_hash,)]
            assert writer.query(
                "SELECT action,book,actor,component,prev_hash FROM audit_log WHERE seq=?",
                (head.sequence,),
            ) == [
                (
                    "SQLITE_STARTUP_GRADE",
                    "LIVE",
                    "SYSTEM",
                    "execution.store.startup",
                    history.audit_row_hash,
                )
            ]
            assert audit.payload(head.sequence) == grade.to_audit_payload()

        writer_owner.call(verify, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        yield store
    finally:
        store.close()


@contextmanager
def _historical_system_receiver(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[tuple[_Receiver, _NativeSourceHistory]]:
    """Keep the actual Source22 startup/owner graph, borrowing historical real SQL."""
    from tests.unit.service.test_native_recon_absence_receiver import _receiver  # noqa: PLC0415

    history = _seed_native_primary_history(tmp_path / "seed", monkeypatch)
    with (
        _reopen_native_source_history(history) as store,
        _receiver(tmp_path / "receiver", monkeypatch, preopened=(store, history.world)) as world,
    ):
        yield world, history


def test_actual_source_system_query_keeps_same_full_and_original_ownership(  # noqa: C901, PLR0915 -- Keep actual historical producer, Source passes, private facts and physical custody in one lifetime.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Actual Source QUERY/financial FULL; current factory/LIVE remain held.

    The synthetic peer supplies ordinary private-read business facts. No Source
    result, plan origin, Cover, TradeRow, signing answer or readiness is donated.
    """
    from decimal import Decimal  # noqa: PLC0415

    from tests.unit.adapters.binance.test_recon_reads import _position_facts_body, sent  # noqa: PLC0415
    from trader.adapters.base.sbox_client import SignedVenueClient  # noqa: PLC0415
    from trader.adapters.base.sbox_verbs import SboxGateReader, read_request_body  # noqa: PLC0415
    from trader.adapters.binance.recon_reads import BinanceReconReads  # noqa: PLC0415
    from trader.execution.protection import CloseRole, close_request  # noqa: PLC0415
    from trader.store.repos.base import load_row  # noqa: PLC0415
    from trader.store.repos.models import FillRow  # noqa: PLC0415
    from trader.sys.venues.start import VenueStart  # noqa: PLC0415
    from trader_domain.exchange_models import Side  # noqa: PLC0415
    from trader_domain.guard_wire import GateOrigin, MarginMode, WriteRequest, decode  # noqa: PLC0415

    with _historical_system_receiver(tmp_path, monkeypatch) as (world, history):
        store, inputs = world.risk.runtime, world.inputs
        writer_owner = store.core_writer
        assert store.clock is history.clock
        clock = history.clock
        record = history.record
        assert record.client_id is not None
        assert record.quantity is not None
        assert record.side is not None
        price = history.world.intents[0].entry_price
        assert price is not None
        entry_wire = decode(WriteRequest, record.canonical_request)
        entry_envelope = entry_wire.envelope
        assert entry_envelope is not None
        assert entry_envelope.margin_type is MarginMode.ISOLATED
        margin_label = entry_envelope.margin_type.value
        target_leverage = entry_envelope.target_leverage
        assert type(target_leverage) is int
        orders: list[dict[str, object]] = []
        fills: list[dict[str, object]] = []
        signed_quantity = [record.quantity if record.side is Side.BUY else -record.quantity]

        async def scenario() -> None:  # noqa: C901, PLR0915 -- All real owners and every admitted physical job retire here.
            owner = world.factory.create(world.settings, store)
            try:
                await owner.start()
                world.factory.bind(owner)
                await inputs.financial.repository.clock_source().probe_once()
                await inputs.start_execution(owner)
                assert len(world.lanes) == len(world.engines) == 1
                actual = world.lanes[0]
                source, recon = actual.local, actual.recon
                assert source._system_query is not None
                assert source._guard_binding is not None
                assert source._guard_binding_error is None
                assert type(inputs._startup) is VenueStart
                assert not inputs._startup.report.aggregate_open
                reader = recon._reads[record.scope.segment]
                assert type(reader) is BinanceReconReads
                gate = reader._reader
                assert type(gate) is SboxGateReader
                original_exchange = gate._exchange

                def order_body(original: DispatchRecord, order_id: int) -> dict[str, object]:
                    assert original.side is not None
                    assert original.quantity is not None
                    return {
                        "symbol": original.instrument.symbol,
                        "orderId": order_id,
                        "clientOrderId": original.client_id,
                        "side": original.side.value,
                        "type": "MARKET" if original.reduce_only else "LIMIT",
                        "timeInForce": "IOC",
                        "status": "FILLED",
                        "origQty": str(original.quantity),
                        "executedQty": str(original.quantity),
                        "price": "0" if original.reduce_only else str(price),
                        "avgPrice": str(price),
                        "reduceOnly": original.reduce_only,
                        "closePosition": False,
                        "positionSide": "BOTH",
                        "time": clock.now_utc_ns() // 1_000_000,
                        "updateTime": clock.now_utc_ns() // 1_000_000,
                    }

                def fill_body(
                    original: DispatchRecord,
                    order_id: int,
                    trade_id: int,
                    *,
                    pnl: str,
                    commission: str,
                ) -> dict[str, object]:
                    assert original.side is not None
                    assert original.quantity is not None
                    return {
                        "id": trade_id,
                        "orderId": order_id,
                        "symbol": original.instrument.symbol,
                        "side": original.side.value,
                        "qty": str(original.quantity),
                        "price": str(price),
                        "quoteQty": str(original.quantity * price),
                        "commission": commission,
                        "commissionAsset": "USDT",
                        "realizedPnl": pnl,
                        "time": clock.now_utc_ns() // 1_000_000,
                        "buyer": original.side is Side.BUY,
                        "maker": False,
                    }

                orders.append(order_body(record, 1001))
                fills.append(fill_body(record, 1001, 2001, pnl="0", commission="0.01"))

                async def exchange(
                    request: GateReadRequest, body: bytes, deadline_ns: int
                ) -> GateOutcome:
                    assert body == read_request_body(request)
                    assert clock.monotonic_ns() < deadline_ns
                    result: object
                    if request.read_id == "BN-UM-R-ALL-ORDERS":
                        result = orders
                    elif request.read_id == "BN-UM-R-OPEN-ORDERS":
                        result = []
                    elif request.read_id == "BN-UM-R-USER-TRADES":
                        result = fills
                    elif request.read_id == "BN-UM-R-ORDER":
                        params = dict(request.params)
                        matched = [
                            row
                            for row in orders
                            if str(row["orderId"]) == params.get("orderId")
                            or row["clientOrderId"] == params.get("origClientOrderId")
                        ]
                        assert len(matched) == 1
                        result = matched[0]
                    elif request.read_id == "BN-UM-R-SYMBOL-CONFIG":
                        result = [
                            {
                                "symbol": record.instrument.symbol,
                                "marginType": margin_label,
                                "isAutoAddMargin": "false",
                                "leverage": target_leverage,
                                "maxNotionalValue": "INF",
                            }
                        ]
                    elif request.read_id == "BN-UM-R-POSITION-RISK":
                        row = _position_facts_body(record.instrument.symbol)
                        row.update(
                            positionAmt=str(signed_quantity[0]),
                            entryPrice=str(price) if signed_quantity[0] else "0",
                            markPrice=str(price),
                            unRealizedProfit="0",
                            notional=str(signed_quantity[0] * price),
                            updateTime=clock.now_utc_ns() // 1_000_000,
                        )
                        result = [row]
                    else:
                        return await original_exchange(request, body, deadline_ns)
                    world.requests.append(request.read_id)
                    return sent(request.request_id, result)

                # Only the external peer seam changes. Original Source/read
                # parser, pass receipts, OMS and physical callbacks all run.
                monkeypatch.setattr(gate, "_exchange", exchange)
                first = await recon.full(
                    "SYSTEM_SOURCE_PRIMARY_QUERY_FILL", boot=True, execute=False
                )
                assert first is not None
                second = await recon.full(
                    "SYSTEM_SOURCE_ORIGINAL_FIRST_COVER", boot=True, execute=False
                )
                assert second is not None
                desk = source._desks[record.scope]
                covers = desk.covers()
                assert len(covers) == 1
                cover = covers[0]
                assert cover.binding.intent_id == record.key.intent_id
                assert cover.trade.entry_client_id == record.client_id
                assert cover.trade.filled_quantity == record.quantity
                assert cover.trade.first_fill_mono_ns is not None
                assert cover.trade.reduced_quantity == 0
                assert desk._checkpoint_owner is source
                quantity = cover.trade.filled_quantity - cover.trade.reduced_quantity
                request = close_request(
                    cover.binding,
                    CloseRole.KILL,
                    quantity,
                    long=cover.long,
                    attempt=cover.closes.get(CloseRole.KILL, 0),
                )
                code = SignedVenueClient.write.__code__
                reached: list[CodeType] = []

                def lose_observer(actual_code: CodeType, _offset: int) -> None:
                    assert actual_code is code
                    reached.append(actual_code)
                    raise asyncio.CancelledError("controlled SYSTEM observation loss after TX2")

                available = tuple(i for i in range(6) if sys.monitoring.get_tool(i) is None)
                assert available
                tool = available[0]
                sys.monitoring.use_tool_id(tool, "source-system-post-tx2")
                try:
                    sys.monitoring.register_callback(
                        tool, sys.monitoring.events.PY_START, lose_observer
                    )
                    sys.monitoring.set_local_events(tool, code, sys.monitoring.events.PY_START)
                    with pytest.raises(asyncio.CancelledError):
                        await world.engines[0].submit_system(
                            request,
                            family=cover.trade.family,
                            envelope=request.envelope,
                            origin=GateOrigin.SYSTEM,
                            trade_id=cover.trade.trade_id,
                            safety_exit=True,
                            deadline_ns=clock.monotonic_ns()
                            + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000,
                        )
                finally:
                    sys.monitoring.set_local_events(tool, code, 0)
                    sys.monitoring.register_callback(tool, sys.monitoring.events.PY_START, None)
                    sys.monitoring.free_tool_id(tool)
                assert reached == [code]
                assert sys.monitoring.get_tool(tool) is None
                journal = world.engines[0]._journal
                assert type(journal) is DbJournal
                system = await asyncio.to_thread(journal.record, request.dispatch_key)
                assert system is not None
                assert await asyncio.to_thread(journal.dispatch_state, system.key) in {
                    "SENT",
                    "UNKNOWN",
                }
                assert system.trade_id == cover.trade.trade_id
                assert system.side is not cover.trade.entry_side
                assert system.key.intent_id == cover.binding.intent_id
                orders.append(order_body(system, 1002))
                fills.append(fill_body(system, 1002, 2002, pnl="7.5", commission="-0.02"))
                signed_quantity[0] = Decimal(0)
                third = await recon.full(
                    "SYSTEM_SOURCE_ACTUAL_QUERY_FULL", boot=True, execute=False
                )
                assert third is not None
                assert source._physical_pass is None
                assert source._captured_pass is None
                assert source._owned_jobs is not None
                assert not source._owned_jobs.uncollected
                assert desk._native_recon_prepared == {}
                assert not desk._locks[cover.trade.trade_id].locked()

                def inspect(writer: WriterConnection) -> None:
                    assert writer is writer_owner._writer
                    assert writer_owner.audit_connection_is_owned(writer)
                    assert not writer.transaction_active
                    audit = AuditLog(writer, clock)
                    audit.verify()
                    markers = writer.query(
                        "SELECT seq FROM audit_log WHERE action=? ORDER BY seq",
                        ("reconciliation.native.full_pass",),
                    )
                    assert len(markers) >= 3
                    previous_marker, final_marker = markers[-2][0], markers[-1][0]
                    assert type(previous_marker) is int
                    assert type(final_marker) is int
                    marker = audit.payload(final_marker)
                    assert set(marker) == {
                        "format",
                        "native_pass_sha256",
                        "financial_before_sha256",
                        "financial_after_sha256",
                        "position_absence_effects",
                    }
                    assert marker["position_absence_effects"] == []
                    selected = []
                    for (sequence,) in writer.query(
                        "SELECT seq FROM audit_log WHERE action=? AND seq>? AND seq<? ORDER BY seq",
                        ("OMS_SYSTEM_QUERY_ORDER_RECONCILED", previous_marker, final_marker),
                    ):
                        assert type(sequence) is int
                        payload = audit.payload(sequence)
                        after = payload["after"]
                        assert type(after) is dict
                        if after["client_id"] == system.client_id:
                            selected.append(sequence)
                    assert len(selected) == 1
                    row = load_row(
                        writer,
                        FillRow,
                        (
                            system.scope.venue_id.value,
                            system.instrument.segment.value,
                            system.instrument.symbol,
                            "2002",
                        ),
                        clock,
                    )
                    assert row is not None
                    physical_fill = writer.query(
                        "SELECT audit_seq FROM fill WHERE venue_id=? AND venue=? "
                        "AND symbol=? AND trade_id=?",
                        (
                            system.scope.venue_id.value,
                            system.instrument.segment.value,
                            system.instrument.symbol,
                            "2002",
                        ),
                    )
                    assert len(physical_fill) == 1
                    fill_sequence = physical_fill[0][0]
                    assert type(fill_sequence) is int
                    assert previous_marker < fill_sequence < final_marker
                    assert row.trade_ref == cover.trade.trade_id
                    assert row.qty == quantity
                    assert row.realized_pnl == Decimal("7.5")
                    assert row.commission == Decimal("-0.02")
                    snapshots = system_orders_for(journal)
                    assert snapshots is not None
                    assert snapshots.current_pending(writer, system).state is OrderState.FILLED

                await asyncio.to_thread(
                    writer_owner.call, inspect, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
                )
                snapshot = await asyncio.to_thread(
                    store.intents.ownership_snapshot,
                    RiskBook.LIVE,
                    inputs.financial.repository._digest,
                )
                assert any(row.client_id == system.client_id for row in snapshot.orders)
                # Actual unresolved policy/effect work is retained; no current
                # closedB/Root/factory or LIVE acceptance follows this witness.
                assert not inputs._startup.report.aggregate_open
            finally:
                inputs.revoke()
                try:
                    await inputs.quiesce()
                finally:
                    await owner.reap()
                    await world.opener.close()
                    await world.profile.close()
                    assert owner.physical_reaped
                    assert owner.disposal_ready

        asyncio.run(scenario())


def test_direct_system_data_without_original_snapshot_is_not_an_empty_census(
    tmp_path: Path,
) -> None:
    """A real legacy row is held; direct DATA never borrows the Engine issuer."""
    with _real_clock_risk(tmp_path / "risk") as risk:
        settings = _system_settings(tmp_path / "settings")

        async def scenario() -> None:
            async with _native_system_actors(settings, risk) as actors:
                journal = actors.engine._journal
                assert type(journal) is DbJournal
                snapshots = system_orders_for(journal)
                assert snapshots is not None
                record = system_record(actors.engine)
                await asyncio.to_thread(journal.reserve, record)
                repository = NativeReconRepository(
                    risk.runtime.intents,
                    snapshots.machine,
                    timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
                )
                digest = risk.durable.repository._digest

                def physical(writer: WriterConnection) -> tuple[object, ...]:
                    assert writer is journal.owner._writer
                    assert journal.owner.audit_connection_is_owned(writer)
                    audit = AuditLog(writer, journal.clock)
                    audit.verify()
                    return (
                        audit.head(),
                        tuple(writer.query('SELECT * FROM "order" ORDER BY client_id')),
                        tuple(writer.query("SELECT * FROM dispatch ORDER BY dk")),
                    )

                before = await asyncio.to_thread(
                    journal.owner.call, physical, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
                )
                with pytest.raises(
                    JournalConflictError, match=r"^SYSTEM_ORDER_ORIGINAL_SNAPSHOT_MISSING$"
                ):
                    await asyncio.to_thread(
                        repository._local_census_owned,
                        RiskBook.LIVE,
                        VenueId.BINANCE,
                        digest,
                        system_journal=journal,
                    )
                assert (
                    await asyncio.to_thread(
                        journal.owner.call, physical, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
                    )
                    == before
                )
                assert risk.durable.repository._digest == digest

        asyncio.run(scenario())


@contextmanager
def _native_close_publication_diagnostic(  # noqa: C901, PLR0912, PLR0915 -- One bounded observer retains the original Task/Writer/lock evidence without changing any product operation.
    source: NativeLocalStateSource, desk: ProtectionDesk, cover: Cover
) -> Iterator[None]:
    import json  # noqa: PLC0415
    from pathlib import Path  # noqa: PLC0415
    from threading import Lock, get_ident  # noqa: PLC0415
    from types import CodeType  # noqa: PLC0415

    import pydantic  # noqa: PLC0415
    from pydantic import TypeAdapter  # noqa: PLC0415
    from pydantic._internal._generate_schema import GenerateSchema  # noqa: PLC0415

    from trader.execution.oms import OMS, NativeReconPreparation  # noqa: PLC0415
    from trader.execution.protection import ProtectionDesk  # noqa: PLC0415
    from trader.risk.durable_repository import NativeReconOutcomeStore  # noqa: PLC0415
    from trader.store.writer_thread import WriterThread  # noqa: PLC0415
    from trader.sys.service.recon_runtime import NativeLocalStateSource  # noqa: PLC0415
    from trader.sys.service.retained_job import RetainedJob  # noqa: PLC0415
    from trader_domain import exec_publication  # noqa: PLC0415

    original_write = tuple(
        child
        for child in NativeLocalStateSource._publish_full_owned.__code__.co_consts
        if isinstance(child, CodeType) and child.co_name == "write"
    )
    assert len(original_write) == 1
    aliases = {
        operation.__code__: label
        for operation, label in (
            (NativeLocalStateSource._prepare_native_algo_batch, "SOURCE_PREPARE"),
            (NativeLocalStateSource._complete_native_algo_publication, "SOURCE_COMPLETE"),
            (NativeLocalStateSource._commit_full_owned, "SOURCE_COMMIT"),
            (NativeLocalStateSource._publish_full_owned, "SOURCE_PUBLISH"),
            (NativeLocalStateSource._prepare_native_close_data, "SOURCE_CLOSE_DATA"),
            (NativeLocalStateSource._collect_native_full_physical, "SOURCE_COLLECT"),
            (ProtectionDesk._prepare_native_recon_absence, "COVER_LOCK_PREPARE"),
            (ProtectionDesk._prepare_native_recon_close, "COVER_CLOSE_PREPARE"),
            (RetainedJob._run, "RETAINED_WORKER"),
            (RetainedJob._collect, "RETAINED_COLLECT"),
            (WriterThread.call, "WRITER_CALL"),
            (WriterThread._work, "WRITER_WORK"),
            (NativeReconRepository._trade_fill_close_references_pending, "STORE_B2_REFS"),
            (NativeReconRepository._trade_fill_close_checkpoint_pending, "STORE_B2_WRITE"),
            (OMS.prepare_reconciliation, "OMS_PREPARE"),
        )
    }
    aliases[original_write[0]] = "SOURCE_WRITE"
    assert len(aliases) == 16
    trace: list[tuple[str, str, int, str, int]] = []
    trace_lock = Lock()
    # Separate observer only; the actual case/product ManualClock is unchanged.
    diagnostic_clock = SystemClock()
    started_ns = diagnostic_clock.monotonic_ns()
    overflow = False
    snapshot: dict[str, object] = {}
    prepared_data = vars(exec_publication.PreparedReconPublication)["data"]
    assert isinstance(prepared_data, property)
    assert prepared_data.fget is not None
    leaf_operations = (
        (exec_publication._recon_bytes, "DOMAIN_RECON_BYTES"),
        (exec_publication.PreparedReconPublication.check, "PREPARED_CHECK"),
        (prepared_data.fget, "PREPARED_DATA"),
        (NativeReconPreparation.check, "OMS_PREPARATION_CHECK"),
        (NativeReconOutcomeStore.check, "OUTCOME_CHECK"),
        (NativeLocalStateSource._validate_full_pass, "SOURCE_VALIDATE_FULL"),
        (NativeLocalStateSource._validate_native_close_commit, "SOURCE_VALIDATE_CLOSE_COMMIT"),
        (NativeLocalStateSource._validate_native_close_captures, "SOURCE_VALIDATE_CLOSE_CAPTURE"),
    )
    library_operations = (
        (TypeAdapter.__init__, "ADAPTER_INIT"),
        (GenerateSchema.generate_schema, "GENERATE_SCHEMA"),
    )
    leaf_aliases = {operation.__code__: label for operation, label in leaf_operations}
    library_aliases = {operation.__code__: label for operation, label in library_operations}
    root_code = exec_publication._recon_bytes.__code__
    assert len(leaf_aliases) == 8
    assert len(library_aliases) == 2
    assert not (aliases.keys() & leaf_aliases.keys())
    assert not (aliases.keys() & library_aliases.keys())
    assert not (leaf_aliases.keys() & library_aliases.keys())
    assert pydantic.__version__ == "2.13.5"
    leaf_identities = tuple(
        {
            "label": label,
            "module": operation.__module__,
            "qualname": operation.__qualname__,
            "first_line": operation.__code__.co_firstlineno,
        }
        for operation, label in leaf_operations
    )
    library_identities = tuple(
        {
            "label": label,
            "module": operation.__module__,
            "qualname": operation.__qualname__,
            "first_line": operation.__code__.co_firstlineno,
            "file_sha256": sha256(Path(operation.__code__.co_filename).read_bytes()).hexdigest(),
        }
        for operation, label in library_operations
    )

    @dataclass(slots=True)
    class LeafState:
        stack: list[tuple[CodeType, int]]
        root_depth: int
        invalid: bool

    states: dict[int, LeafState] = {}
    aggregates: dict[tuple[str, int], tuple[int, int, int, int, str | None]] = {}
    loop_thread, writer_thread = get_ident(), source._writer._owner
    leaf_overflow = False

    def leaf_start(code: CodeType) -> None:
        nonlocal leaf_overflow
        if code not in leaf_aliases and code not in library_aliases:
            return
        identity = get_ident()
        with trace_lock:
            state = states.get(identity)
            # No library state/metric is created for another thread or scope.
            if code in library_aliases and (state is None or state.root_depth == 0):
                return
            if state is None:
                if len(states) >= 8:
                    leaf_overflow = True
                    return
                state = LeafState([], 0, invalid=False)
                states[identity] = state
            if state.invalid:
                return
            if len(state.stack) >= 128:
                state.invalid = leaf_overflow = True
                return
            state.stack.append((code, diagnostic_clock.monotonic_ns()))
            if code is root_code:
                state.root_depth += 1

    def leaf_finish(code: CodeType, failure: BaseException | None = None) -> None:
        nonlocal leaf_overflow
        if code not in leaf_aliases and code not in library_aliases:
            return
        identity = get_ident()
        with trace_lock:
            state = states.get(identity)
            if code in library_aliases and (state is None or state.root_depth == 0):
                return
            if state is None or state.invalid:
                return
            if not state.stack or state.stack[-1][0] is not code:
                state.invalid = leaf_overflow = True
                return
            _original, begin = state.stack.pop()
            elapsed = diagnostic_clock.monotonic_ns() - begin
            error_type = None if failure is None else type(failure).__name__
            if code is root_code:
                state.root_depth -= 1
            key = (leaf_aliases.get(code, library_aliases.get(code, "")), identity)
            if key not in aggregates and len(aggregates) >= 30:
                state.invalid = leaf_overflow = True
                return
            calls, total, maximum, unwinds, last_error = aggregates.get(key, (0, 0, 0, 0, None))
            aggregates[key] = (
                calls + 1,
                total + elapsed,
                max(maximum, elapsed),
                unwinds + int(error_type is not None),
                error_type if error_type is not None else last_error,
            )

    def record(code: CodeType, event: str, location: int, detail: str = "") -> None:
        nonlocal overflow
        if code not in aliases:
            return
        with trace_lock:
            if len(trace) < 1024:
                source_line = next(
                    (
                        number
                        for begin, end, number in code.co_lines()
                        if number is not None and begin <= location < end
                    ),
                    0,
                )
                trace.append(
                    (
                        aliases[code],
                        event,
                        source_line,
                        detail,
                        diagnostic_clock.monotonic_ns() - started_ns,
                    )
                )
            else:
                overflow = True

    def entered(code: CodeType, offset: int) -> None:
        record(code, "START_OR_RESUME", offset)
        leaf_start(code)

    def yielded(code: CodeType, offset: int, _value: object) -> None:
        record(code, "YIELD", offset)

    def returned(code: CodeType, offset: int, value: object) -> None:
        leaf_finish(code)
        record(code, "RETURN", offset, "NONE" if value is None else "VALUE")

    def unwound(code: CodeType, offset: int, failure: BaseException) -> None:
        # PY_UNWIND is global-only in 3.14; filter before inspecting its type.
        if code in aliases:
            record(code, "UNWIND", offset, type(failure).__name__)
        if code in leaf_aliases or code in library_aliases:
            leaf_finish(code, failure)

    available = tuple(i for i in range(6) if sys.monitoring.get_tool(i) is None)
    assert available
    tool = available[0]
    sys.monitoring.use_tool_id(tool, "source-b2-publication-diagnostic")
    callbacks = (
        (sys.monitoring.events.PY_START, entered),
        (sys.monitoring.events.PY_RESUME, entered),
        (sys.monitoring.events.PY_YIELD, yielded),
        (sys.monitoring.events.PY_RETURN, returned),
        (sys.monitoring.events.PY_UNWIND, unwound),
    )
    local_events = (
        sys.monitoring.events.PY_START
        | sys.monitoring.events.PY_RESUME
        | sys.monitoring.events.PY_YIELD
        | sys.monitoring.events.PY_RETURN
    )
    try:
        for event, callback in callbacks:
            sys.monitoring.register_callback(tool, event, callback)
        for code, label in aliases.items():
            if label not in {"WRITER_CALL", "WRITER_WORK"}:
                sys.monitoring.set_local_events(tool, code, local_events)
        for code in (*leaf_aliases, *library_aliases):
            sys.monitoring.set_local_events(
                tool, code, sys.monitoring.events.PY_START | sys.monitoring.events.PY_RETURN
            )
        sys.monitoring.set_events(tool, sys.monitoring.events.PY_UNWIND)
        try:
            yield
        except BaseException as observed:
            snapshot["observer_error_type"] = type(observed).__name__
            raise
        finally:
            completion, jobs, lease = (
                source._algo_completion,
                source._owned_jobs,
                source._physical_pass,
            )
            snapshot["completion_present"] = completion is not None
            if completion is not None:
                snapshot["completion_done"] = completion.done()
                snapshot["completion_cancelled"] = completion.cancelled()
                snapshot["completion_fixed_stack"] = tuple(
                    (aliases[frame.f_code], frame.f_lineno)
                    for frame in completion.get_stack(limit=8)
                    if frame.f_code in aliases
                )
                if completion.done() and not completion.cancelled():
                    failure = completion.exception()
                    snapshot["completion_error_type"] = (
                        None if failure is None else type(failure).__name__
                    )
            if jobs is not None:
                worker, bridge = jobs._native, jobs._bridge
                snapshot["worker_present"] = worker is not None
                if worker is not None:
                    snapshot["worker_done"] = worker.done()
                    snapshot["worker_running"] = worker.running()
                    if worker.done() and not worker.cancelled():
                        failure = worker.exception()
                        snapshot["worker_error_type"] = (
                            None if failure is None else type(failure).__name__
                        )
                snapshot["bridge_done"] = None if bridge is None else bridge.done()
                snapshot["retained_last_error"] = jobs.last_error
            snapshot["source_job_lock"] = (
                None if source._job_lock is None else source._job_lock.locked()
            )
            snapshot["cover_lock"] = desk._locks[cover.trade.trade_id].locked()
            snapshot["lease_present"] = lease is not None
            if lease is not None:
                snapshot["lease_receipt"] = lease.receipt is not None
                snapshot["lease_finalized"] = lease.finalized is not None
                snapshot["lease_installed"] = lease.installed is not None
    finally:
        sys.monitoring.set_events(tool, 0)
        for code in (*aliases, *leaf_aliases, *library_aliases):
            sys.monitoring.set_local_events(tool, code, 0)
        for event, _callback in callbacks:
            sys.monitoring.register_callback(tool, event, None)
        sys.monitoring.free_tool_id(tool)
        leaf_incomplete = any(
            state.invalid or state.stack or state.root_depth for state in states.values()
        )
        snapshot.update(
            events=trace,
            event_columns=("original_code", "phase", "source_line", "detail", "elapsed_ns"),
            elapsed_ns=diagnostic_clock.monotonic_ns() - started_ns,
            sample_phase="AFTER_ORIGINAL_RECON_FULL_EXIT",
            overflow=overflow,
            retired=True,
            leaf_identities=leaf_identities,
            library_identities=library_identities,
            leaf_overflow=leaf_overflow,
            leaf_incomplete=leaf_incomplete,
            leaf_bounds={"threads": 8, "depth": 128, "keys": 30},
            leaf_scope="Library metrics ONLY inside original_recon_bytes on that actual thread",
            leaf_timing="Inclusive; nested totals are NOT additive; overflow/incomplete UNKNOWN",
            leaf_aggregates=tuple(
                {
                    "label": key[0],
                    "thread_index": tuple(states).index(key[1]),
                    "role": "LOOP"
                    if key[1] == loop_thread
                    else "WRITER"
                    if key[1] == writer_thread
                    else "WORKER",
                    "calls": value[0],
                    "inclusive_ns": value[1],
                    "max_ns": value[2],
                    "unwinds": value[3],
                    "last_error_type": value[4],
                }
                for key, value in sorted(aggregates.items())
            ),
        )
        print("SOURCE_B2_PUBLICATION_DIAG " + json.dumps(snapshot, sort_keys=True))  # noqa: T201 -- Fixed bounded causal evidence only, no payloads or frame locals.


@pytest.mark.parametrize("b2_fault", ["none", "write-rollback", "postcommit-cancel"])
def test_actual_source_system_trade_fill_close_physical_custody(  # noqa: C901, PLR0915 -- Keep actual historical producer, Source passes, private facts and physical custody in one lifetime.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, b2_fault: str
) -> None:
    """Actual Source QUERY/financial FULL; current factory/LIVE remain held.

    The synthetic peer supplies ordinary private-read business facts. No Source
    result, plan origin, Cover, TradeRow, signing answer or readiness is donated.
    """
    from decimal import Decimal  # noqa: PLC0415
    from threading import Event  # noqa: PLC0415

    from tests.unit.adapters.binance.test_recon_reads import _position_facts_body, sent  # noqa: PLC0415
    from trader.adapters.base.sbox_client import SignedVenueClient  # noqa: PLC0415
    from trader.adapters.base.sbox_verbs import SboxGateReader, read_request_body  # noqa: PLC0415
    from trader.adapters.binance.recon_reads import BinanceReconReads  # noqa: PLC0415
    from trader.execution.protection import CloseRole  # noqa: PLC0415
    from trader.store.repos.base import load_row  # noqa: PLC0415
    from trader.store.repos.models import FillRow  # noqa: PLC0415
    from trader.store.repos.recon_runtime import NativeTradeFillCloseData  # noqa: PLC0415
    from trader.sys.service.recon_runtime import (  # noqa: PLC0415
        NativeLocalStateSource,
        NativeReconHeldError,
    )
    from trader.sys.venues.start import VenueStart  # noqa: PLC0415
    from trader_domain.exchange_models import OrderKind, Side  # noqa: PLC0415
    from trader_domain.exec_machine import TradeState  # noqa: PLC0415
    from trader_domain.guard_wire import MarginMode, WriteRequest, decode  # noqa: PLC0415

    with _historical_system_receiver(tmp_path, monkeypatch) as (world, history):
        store, inputs = world.risk.runtime, world.inputs
        writer_owner = store.core_writer
        assert store.clock is history.clock
        clock = history.clock
        record = history.record
        assert record.client_id is not None
        assert record.quantity is not None
        assert record.side is not None
        price = history.world.intents[0].entry_price
        assert price is not None
        entry_wire = decode(WriteRequest, record.canonical_request)
        entry_envelope = entry_wire.envelope
        assert entry_envelope is not None
        assert entry_envelope.margin_type is MarginMode.ISOLATED
        margin_label = entry_envelope.margin_type.value
        target_leverage = entry_envelope.target_leverage
        assert type(target_leverage) is int
        orders: list[dict[str, object]] = []
        fills: list[dict[str, object]] = []
        signed_quantity = [record.quantity if record.side is Side.BUY else -record.quantity]

        async def scenario() -> None:  # noqa: C901, PLR0912, PLR0915 -- All real owners and every admitted physical job retire here.
            owner = world.factory.create(world.settings, store)
            signed_tool: int | None = None
            fault_tool: int | None = None
            fault_code: CodeType | None = None
            committed, release = Event(), Event()
            unknown_sends: list[CodeType] = []
            rollback_failure: AuditWriteError | None = None
            cancelled_lease: object | None = None
            cancelled_completion: asyncio.Task[str] | None = None
            try:
                await owner.start()
                world.factory.bind(owner)
                await inputs.financial.repository.clock_source().probe_once()
                await inputs.start_execution(owner)
                assert len(world.lanes) == len(world.engines) == 1
                actual = world.lanes[0]
                source, recon = actual.local, actual.recon
                assert source._system_query is not None
                assert source._guard_binding is not None
                assert source._guard_binding_error is None
                assert type(inputs._startup) is VenueStart
                assert not inputs._startup.report.aggregate_open
                reader = recon._reads[record.scope.segment]
                assert type(reader) is BinanceReconReads
                gate = reader._reader
                assert type(gate) is SboxGateReader
                original_exchange = gate._exchange

                def order_body(original: DispatchRecord, order_id: int) -> dict[str, object]:
                    assert original.side is not None
                    assert original.quantity is not None
                    return {
                        "symbol": original.instrument.symbol,
                        "orderId": order_id,
                        "clientOrderId": original.client_id,
                        "side": original.side.value,
                        "type": "MARKET" if original.reduce_only else "LIMIT",
                        "timeInForce": "IOC",
                        "status": "FILLED",
                        "origQty": str(original.quantity),
                        "executedQty": str(original.quantity),
                        "price": "0" if original.reduce_only else str(price),
                        "avgPrice": str(price),
                        "reduceOnly": original.reduce_only,
                        "closePosition": False,
                        "positionSide": "BOTH",
                        "time": clock.now_utc_ns() // 1_000_000,
                        "updateTime": clock.now_utc_ns() // 1_000_000,
                    }

                def fill_body(
                    original: DispatchRecord,
                    order_id: int,
                    trade_id: int,
                    *,
                    pnl: str,
                    commission: str,
                ) -> dict[str, object]:
                    assert original.side is not None
                    assert original.quantity is not None
                    return {
                        "id": trade_id,
                        "orderId": order_id,
                        "symbol": original.instrument.symbol,
                        "side": original.side.value,
                        "qty": str(original.quantity),
                        "price": str(price),
                        "quoteQty": str(original.quantity * price),
                        "commission": commission,
                        "commissionAsset": "USDT",
                        "realizedPnl": pnl,
                        "time": clock.now_utc_ns() // 1_000_000,
                        "buyer": original.side is Side.BUY,
                        "maker": False,
                    }

                orders.append(order_body(record, 1001))
                fills.append(fill_body(record, 1001, 2001, pnl="0", commission="0.01"))

                async def exchange(
                    request: GateReadRequest, body: bytes, deadline_ns: int
                ) -> GateOutcome:
                    assert body == read_request_body(request)
                    assert clock.monotonic_ns() < deadline_ns
                    result: object
                    if request.read_id == "BN-UM-R-ALL-ORDERS":
                        result = orders
                    elif request.read_id == "BN-UM-R-OPEN-ORDERS":
                        result = []
                    elif request.read_id == "BN-UM-R-USER-TRADES":
                        result = fills
                    elif request.read_id == "BN-UM-R-ORDER":
                        params = dict(request.params)
                        matched = [
                            row
                            for row in orders
                            if str(row["orderId"]) == params.get("orderId")
                            or row["clientOrderId"] == params.get("origClientOrderId")
                        ]
                        if not matched:
                            return sent(
                                request.request_id,
                                {"code": -2013, "msg": "Order does not exist"},
                                400,
                            )
                        assert len(matched) == 1
                        result = matched[0]
                    elif request.read_id == "BN-UM-R-SYMBOL-CONFIG":
                        result = [
                            {
                                "symbol": record.instrument.symbol,
                                "marginType": margin_label,
                                "isAutoAddMargin": "false",
                                "leverage": target_leverage,
                                "maxNotionalValue": "INF",
                            }
                        ]
                    elif request.read_id == "BN-UM-R-POSITION-RISK":
                        row = _position_facts_body(record.instrument.symbol)
                        row.update(
                            positionAmt=str(signed_quantity[0]),
                            entryPrice=str(price) if signed_quantity[0] else "0",
                            markPrice=str(price),
                            unRealizedProfit="0",
                            notional=str(signed_quantity[0] * price),
                            updateTime=clock.now_utc_ns() // 1_000_000,
                        )
                        result = [row]
                    else:
                        return await original_exchange(request, body, deadline_ns)
                    world.requests.append(request.read_id)
                    return sent(request.request_id, result)

                # Only the external peer seam changes. Original Source/read
                # parser, pass receipts, OMS and physical callbacks all run.
                monkeypatch.setattr(gate, "_exchange", exchange)
                first = await recon.full(
                    "SYSTEM_SOURCE_PRIMARY_QUERY_FILL", boot=True, execute=False
                )
                assert first is not None
                signed_code = SignedVenueClient.write.__code__

                def lose_write_observation(actual_code: CodeType, _offset: int) -> None:
                    assert actual_code is signed_code
                    unknown_sends.append(actual_code)
                    # A real exception after original TX2; only the original
                    # dispatcher classifies it and the original Desk acts on it.
                    raise OSError("declared post-TX2 observation loss")

                available = tuple(i for i in range(6) if sys.monitoring.get_tool(i) is None)
                assert available
                signed_tool = available[0]
                sys.monitoring.use_tool_id(signed_tool, "source-b2-original-write-loss")
                sys.monitoring.register_callback(
                    signed_tool, sys.monitoring.events.PY_START, lose_write_observation
                )
                sys.monitoring.set_local_events(
                    signed_tool, signed_code, sys.monitoring.events.PY_START
                )
                second = await recon.full(
                    "SYSTEM_SOURCE_ORIGINAL_FIRST_COVER", boot=True, execute=False
                )
                assert second is not None
                desk = source._desks[record.scope]
                covers = desk.covers()
                assert len(covers) == 1
                cover = covers[0]
                assert cover.binding.intent_id == record.key.intent_id
                assert cover.trade.entry_client_id == record.client_id
                assert cover.trade.filled_quantity == record.quantity
                assert cover.trade.first_fill_mono_ns is not None
                assert cover.trade.reduced_quantity == 0
                assert desk._checkpoint_owner is source
                quantity = cover.trade.filled_quantity - cover.trade.reduced_quantity
                original_first = cover.trade.first_fill_mono_ns
                original_deadline = cover.trade.protection_deadline_mono_ns
                await desk.emergency(cover.trade.trade_id, CloseRole.KILL)
                before_trade = cover.trade
                assert before_trade.state in {TradeState.CLOSING, TradeState.UNKNOWN}
                flight = cover.closing
                assert flight is not None
                journal = world.engines[0]._journal
                assert type(journal) is DbJournal

                def original_closing_record() -> DispatchRecord:
                    records = tuple(journal.record(key) for key in journal.load_keys())
                    selected = tuple(
                        row
                        for row in records
                        if row is not None
                        and row.client_id == flight.client_id
                        and row.kind is OrderKind.ORDER
                        and row.reduce_only
                        and row.trade_id == cover.trade.trade_id
                    )
                    assert len(selected) == 1
                    return selected[0]

                system = await asyncio.to_thread(original_closing_record)
                assert await asyncio.to_thread(journal.dispatch_state, system.key) in {
                    "SENT",
                    "UNKNOWN",
                }
                assert system.side is not cover.trade.entry_side
                assert unknown_sends
                sys.monitoring.set_local_events(signed_tool, signed_code, 0)
                sys.monitoring.register_callback(signed_tool, sys.monitoring.events.PY_START, None)
                sys.monitoring.free_tool_id(signed_tool)
                signed_tool = None

                def native_rows(writer: WriterConnection) -> tuple[object, ...]:
                    assert writer is writer_owner._writer
                    assert writer_owner.audit_connection_is_owned(writer)
                    rows = tuple(
                        tuple(writer.query(query))
                        for query in (
                            'SELECT * FROM "order" ORDER BY client_id',
                            "SELECT * FROM fill ORDER BY trade_id",
                            "SELECT * FROM dispatch ORDER BY dk",
                            'SELECT * FROM "position" ORDER BY book,venue_id,venue,symbol',
                            (
                                "SELECT seq FROM audit_log WHERE "
                                "action='reconciliation.native.full_pass' ORDER BY seq"
                            ),
                        )
                    )
                    return (
                        *rows,
                        source._financial_store._read(writer),
                        tuple(
                            writer.query(
                                "SELECT seq,action,row_hash FROM audit_log WHERE action IN "
                                "('OMS_SYSTEM_QUERY_FILL_RECORDED','OMS_SYSTEM_QUERY_ORDER_RECONCILED',"
                                "'execution.native.trade_close.pending','protection.native.cover') "
                                "ORDER BY seq"
                            )
                        ),
                    )

                before_rows = await asyncio.to_thread(
                    writer_owner.call, native_rows, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
                )
                orders.append(order_body(system, 1002))
                fills.append(fill_body(system, 1002, 2002, pnl="7.5", commission="-0.02"))
                signed_quantity[0] = Decimal(0)
                if b2_fault != "none":
                    available = tuple(i for i in range(6) if sys.monitoring.get_tool(i) is None)
                    assert available
                    fault_tool = available[0]
                    sys.monitoring.use_tool_id(fault_tool, "source-b2-physical-control")
                if b2_fault == "write-rollback":
                    fault_code = NativeReconRepository._trade_fill_close_checkpoint_pending.__code__
                    rollback_fault = RuntimeError("declared B2 physical rollback")

                    def fail_original_write(actual_code: CodeType, _offset: int) -> None:
                        assert actual_code is fault_code
                        raise rollback_fault

                    assert fault_tool is not None
                    sys.monitoring.register_callback(
                        fault_tool, sys.monitoring.events.PY_START, fail_original_write
                    )
                    sys.monitoring.set_local_events(
                        fault_tool, fault_code, sys.monitoring.events.PY_START
                    )
                    with pytest.raises(
                        AuditWriteError, match=r"^native FULL reconciliation Store did not commit$"
                    ) as write_failure:
                        await recon.full("SYSTEM_SOURCE_B2_ABORT", boot=True, execute=False)
                    assert write_failure.value.__cause__ is rollback_fault
                    rollback_failure = write_failure.value
                    assert (
                        await asyncio.to_thread(
                            writer_owner.call,
                            native_rows,
                            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
                        )
                        == before_rows
                    )
                    assert cover.trade.state is not TradeState.CLOSED
                    assert cover.trade.reduced_quantity == 0
                    assert source._observation_failed
                    return
                if b2_fault == "postcommit-cancel":
                    fault_code = NativeLocalStateSource._publish_full_owned.__code__

                    def hold_after_commit(
                        actual_code: CodeType, _offset: int, _result: object
                    ) -> None:
                        assert actual_code is fault_code
                        committed.set()
                        assert release.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)

                    assert fault_tool is not None
                    sys.monitoring.register_callback(
                        fault_tool, sys.monitoring.events.PY_RETURN, hold_after_commit
                    )
                    sys.monitoring.set_local_events(
                        fault_tool, fault_code, sys.monitoring.events.PY_RETURN
                    )
                    observer = asyncio.create_task(
                        recon.full("SYSTEM_SOURCE_B2_CANCEL", boot=True, execute=False)
                    )
                    assert await asyncio.to_thread(
                        committed.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1000
                    )
                    assert desk._locks[cover.trade.trade_id].locked()
                    assert cover.trade.state is not TradeState.CLOSED
                    # A separate original Writer observation sees real COMMIT
                    # before the Source loop may install its final image.
                    assert (
                        await asyncio.to_thread(
                            writer_owner.call,
                            native_rows,
                            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
                        )
                        != before_rows
                    )
                    cancelled_lease = source._physical_pass
                    assert cancelled_lease is not None
                    observer.cancel()
                    with pytest.raises(asyncio.CancelledError):
                        await observer
                    completion = source._algo_completion
                    assert completion is not None
                    cancelled_completion = completion
                    release.set()
                    await asyncio.shield(completion)
                else:
                    assert b2_fault == "none"
                    with _native_close_publication_diagnostic(source, desk, cover):
                        third = await recon.full(
                            "SYSTEM_SOURCE_B2_ACTUAL_FULL", boot=True, execute=False
                        )
                    assert third is not None
                assert cover.trade.state is TradeState.CLOSED
                assert cover.trade.reduced_quantity == quantity
                assert cover.trade.first_fill_mono_ns == original_first
                assert cover.trade.protection_deadline_mono_ns == original_deadline
                pending = await asyncio.to_thread(
                    source._native._trade_close_pending_owned,
                    RiskBook.LIVE,
                    record.scope.venue_id,
                    wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
                )
                completed = tuple(
                    item for item in pending if item.data.image.trade_id == cover.trade.trade_id
                )
                assert len(completed) == 1
                assert type(completed[0].data) is NativeTradeFillCloseData
                assert completed[0].data.after == cover.trade
                assert completed[0].data.references
                assert completed[0].data.fills.fills[0].client_id == system.client_id
                if b2_fault == "postcommit-cancel":
                    lease = source._physical_pass
                    assert lease is not None
                    assert lease is cancelled_lease
                    receipt, finalized, installed = lease.receipt, lease.finalized, lease.installed
                    assert receipt is not None
                    assert receipt.physical is lease
                    assert receipt.writer is writer_owner
                    assert finalized is not None
                    assert finalized.committed is receipt
                    assert finalized.financial_sha256 == receipt.after
                    assert finalized.financial_sha256 == inputs.financial.repository._digest
                    assert installed is not None
                    assert installed.finalized is finalized
                    assert cancelled_completion is not None
                    assert installed.task is cancelled_completion
                    assert source._algo_completion is cancelled_completion
                    assert cancelled_completion.done()
                    assert not cancelled_completion.cancelled()
                    assert cancelled_completion.exception() is None
                    assert source._observation_failed
                    with pytest.raises(
                        NativeReconHeldError, match=r"^RECON_NATIVE_READ_UNCONFIRMED$"
                    ):
                        source._check()
                else:
                    assert source._physical_pass is None
                assert source._captured_pass is None
                assert source._owned_jobs is not None
                assert not source._owned_jobs.uncollected
                assert desk._native_recon_prepared == {}
                assert not desk._locks[cover.trade.trade_id].locked()

                def inspect(writer: WriterConnection) -> None:
                    assert writer is writer_owner._writer
                    assert writer_owner.audit_connection_is_owned(writer)
                    assert not writer.transaction_active
                    audit = AuditLog(writer, clock)
                    audit.verify()
                    markers = writer.query(
                        "SELECT seq FROM audit_log WHERE action=? ORDER BY seq",
                        ("reconciliation.native.full_pass",),
                    )
                    assert len(markers) >= 3
                    previous_marker, final_marker = markers[-2][0], markers[-1][0]
                    assert type(previous_marker) is int
                    assert type(final_marker) is int
                    marker = audit.payload(final_marker)
                    assert set(marker) == {
                        "format",
                        "native_pass_sha256",
                        "financial_before_sha256",
                        "financial_after_sha256",
                        "position_absence_effects",
                    }
                    assert marker["position_absence_effects"] == []
                    selected = []
                    for (sequence,) in writer.query(
                        "SELECT seq FROM audit_log WHERE action=? AND seq>? AND seq<? ORDER BY seq",
                        ("OMS_SYSTEM_QUERY_ORDER_RECONCILED", previous_marker, final_marker),
                    ):
                        assert type(sequence) is int
                        payload = audit.payload(sequence)
                        after = payload["after"]
                        assert type(after) is dict
                        if after["client_id"] == system.client_id:
                            selected.append(sequence)
                    assert len(selected) == 1
                    row = load_row(
                        writer,
                        FillRow,
                        (
                            system.scope.venue_id.value,
                            system.instrument.segment.value,
                            system.instrument.symbol,
                            "2002",
                        ),
                        clock,
                    )
                    assert row is not None
                    physical_fill = writer.query(
                        "SELECT audit_seq FROM fill WHERE venue_id=? AND venue=? "
                        "AND symbol=? AND trade_id=?",
                        (
                            system.scope.venue_id.value,
                            system.instrument.segment.value,
                            system.instrument.symbol,
                            "2002",
                        ),
                    )
                    assert len(physical_fill) == 1
                    fill_sequence = physical_fill[0][0]
                    assert type(fill_sequence) is int
                    assert previous_marker < fill_sequence < final_marker
                    assert row.trade_ref == cover.trade.trade_id
                    assert row.qty == quantity
                    assert row.realized_pnl == Decimal("7.5")
                    assert row.commission == Decimal("-0.02")
                    snapshots = system_orders_for(journal)
                    assert snapshots is not None
                    assert snapshots.current_pending(writer, system).state is OrderState.FILLED

                await asyncio.to_thread(
                    writer_owner.call, inspect, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
                )
                snapshot = await asyncio.to_thread(
                    store.intents.ownership_snapshot,
                    RiskBook.LIVE,
                    inputs.financial.repository._digest,
                )
                assert any(row.client_id == system.client_id for row in snapshot.orders)
                # Actual unresolved policy/effect work is retained; no current
                # closedB/Root/factory or LIVE acceptance follows this witness.
                assert not inputs._startup.report.aggregate_open
            finally:
                release.set()
                if signed_tool is not None:
                    sys.monitoring.set_local_events(
                        signed_tool, SignedVenueClient.write.__code__, 0
                    )
                    sys.monitoring.register_callback(
                        signed_tool, sys.monitoring.events.PY_START, None
                    )
                    sys.monitoring.free_tool_id(signed_tool)
                if fault_tool is not None:
                    if fault_code is not None:
                        sys.monitoring.set_local_events(fault_tool, fault_code, 0)
                    sys.monitoring.register_callback(
                        fault_tool, sys.monitoring.events.PY_START, None
                    )
                    sys.monitoring.register_callback(
                        fault_tool, sys.monitoring.events.PY_RETURN, None
                    )
                    sys.monitoring.free_tool_id(fault_tool)
                inputs.revoke()
                try:
                    if rollback_failure is None:
                        await inputs.quiesce()
                    else:
                        with pytest.raises(
                            ExceptionGroup, match=r"^NATIVE_RECONCILIATION_RETIREMENT_UNCONFIRMED"
                        ) as retirement:
                            await inputs.quiesce()
                        assert retirement.value.message == (
                            "NATIVE_RECONCILIATION_RETIREMENT_UNCONFIRMED"
                        )
                        assert len(retirement.value.exceptions) == 1
                        assert retirement.value.exceptions[0] is rollback_failure
                finally:
                    await owner.reap()
                    await world.opener.close()
                    await world.profile.close()
                    assert owner.physical_reaped
                    assert owner.disposal_ready

        asyncio.run(scenario())


def test_actual_source_close_adopts_system_fills_from_two_physical_full_intervals_once(  # noqa: C901, PLR0915 -- Keep actual historical producer, Source passes, private facts and physical custody in one lifetime.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Actual partial financial FULL precedes a later flat close; not LIVE readiness.

    The synthetic peer supplies ordinary private-read business facts. No Source
    result, plan origin, Cover, TradeRow, signing answer or readiness is donated.
    """
    from decimal import Decimal  # noqa: PLC0415

    from tests.unit.adapters.binance.test_recon_reads import _position_facts_body, sent  # noqa: PLC0415
    from trader.adapters.base.sbox_client import SignedVenueClient  # noqa: PLC0415
    from trader.adapters.base.sbox_verbs import SboxGateReader, read_request_body  # noqa: PLC0415
    from trader.adapters.binance.recon_reads import BinanceReconReads  # noqa: PLC0415
    from trader.execution.protection import CloseRole  # noqa: PLC0415
    from trader.store.repos.base import load_row  # noqa: PLC0415
    from trader.store.repos.models import FillRow  # noqa: PLC0415
    from trader.sys.venues.start import VenueStart  # noqa: PLC0415
    from trader_domain.exchange_models import OrderKind, Side  # noqa: PLC0415
    from trader_domain.exec_machine import TradeState  # noqa: PLC0415
    from trader_domain.guard_wire import MarginMode, WriteRequest, decode  # noqa: PLC0415

    with _historical_system_receiver(tmp_path, monkeypatch) as (world, history):
        store, inputs = world.risk.runtime, world.inputs
        writer_owner = store.core_writer
        assert store.clock is history.clock
        clock = history.clock
        record = history.record
        assert record.client_id is not None
        assert record.quantity is not None
        assert record.side is not None
        price = history.world.intents[0].entry_price
        assert price is not None
        entry_wire = decode(WriteRequest, record.canonical_request)
        entry_envelope = entry_wire.envelope
        assert entry_envelope is not None
        assert entry_envelope.margin_type is MarginMode.ISOLATED
        margin_label = entry_envelope.margin_type.value
        target_leverage = entry_envelope.target_leverage
        assert type(target_leverage) is int
        orders: list[dict[str, object]] = []
        fills: list[dict[str, object]] = []
        signed_quantity = [record.quantity if record.side is Side.BUY else -record.quantity]

        async def scenario() -> None:  # noqa: C901, PLR0915 -- All real owners and every admitted physical job retire here.
            owner = world.factory.create(world.settings, store)
            signed_tool: int | None = None
            unknown_sends: list[CodeType] = []
            try:
                await owner.start()
                world.factory.bind(owner)
                await inputs.financial.repository.clock_source().probe_once()
                await inputs.start_execution(owner)
                assert len(world.lanes) == len(world.engines) == 1
                actual = world.lanes[0]
                source, recon = actual.local, actual.recon
                assert source._system_query is not None
                assert source._guard_binding is not None
                assert source._guard_binding_error is None
                assert type(inputs._startup) is VenueStart
                assert not inputs._startup.report.aggregate_open
                reader = recon._reads[record.scope.segment]
                assert type(reader) is BinanceReconReads
                gate = reader._reader
                assert type(gate) is SboxGateReader
                original_exchange = gate._exchange

                def order_body(
                    original: DispatchRecord,
                    order_id: int,
                    *,
                    cumulative: Decimal | None = None,
                    status: str = "FILLED",
                ) -> dict[str, object]:
                    assert original.side is not None
                    assert original.quantity is not None
                    return {
                        "symbol": original.instrument.symbol,
                        "orderId": order_id,
                        "clientOrderId": original.client_id,
                        "side": original.side.value,
                        "type": "MARKET" if original.reduce_only else "LIMIT",
                        "timeInForce": "IOC",
                        "status": status,
                        "origQty": str(original.quantity),
                        "executedQty": str(original.quantity if cumulative is None else cumulative),
                        "price": "0" if original.reduce_only else str(price),
                        "avgPrice": str(price),
                        "reduceOnly": original.reduce_only,
                        "closePosition": False,
                        "positionSide": "BOTH",
                        "time": clock.now_utc_ns() // 1_000_000,
                        "updateTime": clock.now_utc_ns() // 1_000_000,
                    }

                def fill_body(
                    original: DispatchRecord,
                    order_id: int,
                    trade_id: int,
                    *,
                    pnl: str,
                    commission: str,
                    quantity: Decimal | None = None,
                ) -> dict[str, object]:
                    assert original.side is not None
                    assert original.quantity is not None
                    return {
                        "id": trade_id,
                        "orderId": order_id,
                        "symbol": original.instrument.symbol,
                        "side": original.side.value,
                        "qty": str(original.quantity if quantity is None else quantity),
                        "price": str(price),
                        "quoteQty": str(
                            (original.quantity if quantity is None else quantity) * price
                        ),
                        "commission": commission,
                        "commissionAsset": "USDT",
                        "realizedPnl": pnl,
                        "time": clock.now_utc_ns() // 1_000_000,
                        "buyer": original.side is Side.BUY,
                        "maker": False,
                    }

                orders.append(order_body(record, 1001))
                fills.append(fill_body(record, 1001, 2001, pnl="0", commission="0.01"))

                async def exchange(
                    request: GateReadRequest, body: bytes, deadline_ns: int
                ) -> GateOutcome:
                    assert body == read_request_body(request)
                    assert clock.monotonic_ns() < deadline_ns
                    result: object
                    if request.read_id == "BN-UM-R-ALL-ORDERS":
                        result = orders
                    elif request.read_id == "BN-UM-R-OPEN-ORDERS":
                        result = [
                            row for row in orders if row["status"] in {"NEW", "PARTIALLY_FILLED"}
                        ]
                    elif request.read_id == "BN-UM-R-USER-TRADES":
                        result = fills
                    elif request.read_id == "BN-UM-R-ORDER":
                        params = dict(request.params)
                        matched = [
                            row
                            for row in orders
                            if str(row["orderId"]) == params.get("orderId")
                            or row["clientOrderId"] == params.get("origClientOrderId")
                        ]
                        if not matched:
                            return sent(
                                request.request_id,
                                {"code": -2013, "msg": "Order does not exist"},
                                400,
                            )
                        assert len(matched) == 1
                        result = matched[0]
                    elif request.read_id == "BN-UM-R-SYMBOL-CONFIG":
                        result = [
                            {
                                "symbol": record.instrument.symbol,
                                "marginType": margin_label,
                                "isAutoAddMargin": "false",
                                "leverage": target_leverage,
                                "maxNotionalValue": "INF",
                            }
                        ]
                    elif request.read_id == "BN-UM-R-POSITION-RISK":
                        row = _position_facts_body(record.instrument.symbol)
                        row.update(
                            positionAmt=str(signed_quantity[0]),
                            entryPrice=str(price) if signed_quantity[0] else "0",
                            markPrice=str(price),
                            unRealizedProfit="0",
                            notional=str(signed_quantity[0] * price),
                            updateTime=clock.now_utc_ns() // 1_000_000,
                        )
                        result = [row]
                    else:
                        return await original_exchange(request, body, deadline_ns)
                    world.requests.append(request.read_id)
                    return sent(request.request_id, result)

                # Only the external peer seam changes. Original Source/read
                # parser, pass receipts, OMS and physical callbacks all run.
                monkeypatch.setattr(gate, "_exchange", exchange)
                first = await recon.full(
                    "SYSTEM_SOURCE_PRIMARY_QUERY_FILL", boot=True, execute=False
                )
                assert first is not None
                signed_code = SignedVenueClient.write.__code__

                def lose_write_observation(actual_code: CodeType, _offset: int) -> None:
                    assert actual_code is signed_code
                    unknown_sends.append(actual_code)
                    # A real exception after original TX2; only the original
                    # dispatcher classifies it and the original Desk acts on it.
                    raise OSError("declared post-TX2 observation loss")

                available = tuple(i for i in range(6) if sys.monitoring.get_tool(i) is None)
                assert available
                signed_tool = available[0]
                sys.monitoring.use_tool_id(signed_tool, "source-b2-original-write-loss")
                sys.monitoring.register_callback(
                    signed_tool, sys.monitoring.events.PY_START, lose_write_observation
                )
                sys.monitoring.set_local_events(
                    signed_tool, signed_code, sys.monitoring.events.PY_START
                )
                second = await recon.full(
                    "SYSTEM_SOURCE_ORIGINAL_FIRST_COVER", boot=True, execute=False
                )
                assert second is not None
                desk = source._desks[record.scope]
                covers = desk.covers()
                assert len(covers) == 1
                cover = covers[0]
                assert cover.binding.intent_id == record.key.intent_id
                assert cover.trade.entry_client_id == record.client_id
                assert cover.trade.filled_quantity == record.quantity
                assert cover.trade.first_fill_mono_ns is not None
                assert cover.trade.reduced_quantity == 0
                assert desk._checkpoint_owner is source
                quantity = cover.trade.filled_quantity - cover.trade.reduced_quantity
                original_first = cover.trade.first_fill_mono_ns
                original_deadline = cover.trade.protection_deadline_mono_ns
                await desk.emergency(cover.trade.trade_id, CloseRole.KILL)
                before_trade = cover.trade
                assert before_trade.state in {TradeState.CLOSING, TradeState.UNKNOWN}
                flight = cover.closing
                assert flight is not None
                journal = world.engines[0]._journal
                assert type(journal) is DbJournal

                def original_closing_record() -> DispatchRecord:
                    records = tuple(journal.record(key) for key in journal.load_keys())
                    selected = tuple(
                        row
                        for row in records
                        if row is not None
                        and row.client_id == flight.client_id
                        and row.kind is OrderKind.ORDER
                        and row.reduce_only
                        and row.trade_id == cover.trade.trade_id
                    )
                    assert len(selected) == 1
                    return selected[0]

                system = await asyncio.to_thread(original_closing_record)
                assert await asyncio.to_thread(journal.dispatch_state, system.key) in {
                    "SENT",
                    "UNKNOWN",
                }
                assert system.side is not cover.trade.entry_side
                assert unknown_sends
                sys.monitoring.set_local_events(signed_tool, signed_code, 0)
                sys.monitoring.register_callback(signed_tool, sys.monitoring.events.PY_START, None)
                sys.monitoring.free_tool_id(signed_tool)
                signed_tool = None

                partial_quantity = quantity / 2
                remaining_quantity = quantity - partial_quantity
                assert 0 < partial_quantity < quantity
                assert remaining_quantity > 0
                system_row = order_body(
                    system, 1002, cumulative=partial_quantity, status="PARTIALLY_FILLED"
                )
                orders.append(system_row)
                original_fill = fill_body(
                    system,
                    1002,
                    2002,
                    pnl="3.5",
                    commission="-0.01",
                    quantity=partial_quantity,
                )
                fills.append(original_fill)
                original_fill_time = original_fill["time"]
                signed_quantity[0] = (
                    remaining_quantity if record.side is Side.BUY else -remaining_quantity
                )
                prior_pass = await recon.full(
                    "SYSTEM_SOURCE_GENUINE_PARTIAL_PRIOR_FULL", boot=True, execute=False
                )
                assert prior_pass is not None
                prior_trade = cover.trade
                assert prior_trade.state is not TradeState.CLOSED

                def partial_cause(writer: WriterConnection) -> tuple[FillRow, int, int, str]:
                    assert writer is writer_owner._writer
                    assert writer_owner.audit_connection_is_owned(writer)
                    assert not writer.transaction_active
                    audit = AuditLog(writer, clock)
                    audit.verify()
                    key = (
                        system.scope.venue_id.value,
                        system.instrument.segment.value,
                        system.instrument.symbol,
                        "2002",
                    )
                    row = load_row(writer, FillRow, key, clock)
                    assert row is not None
                    assert row.trade_ref == cover.trade.trade_id
                    assert row.qty == partial_quantity
                    assert row.realized_pnl == Decimal("3.5")
                    assert row.commission == Decimal("-0.01")
                    physical = writer.query(
                        "SELECT audit_seq FROM fill WHERE venue_id=? AND venue=? "
                        "AND symbol=? AND trade_id=?",
                        key,
                    )
                    assert len(physical) == 1
                    sequence = physical[0][0]
                    assert type(sequence) is int
                    markers = writer.query(
                        "SELECT seq FROM audit_log WHERE action=? AND seq>? ORDER BY seq LIMIT 1",
                        ("reconciliation.native.full_pass", sequence),
                    )
                    assert len(markers) == 1
                    marker_sequence = markers[0][0]
                    assert type(marker_sequence) is int
                    publication = source._financial_store._read(writer)
                    assert publication is not None
                    marker = audit.payload(marker_sequence)
                    assert marker["financial_after_sha256"] == publication.sha256
                    assert publication.sha256 == inputs.financial.repository._digest
                    snapshots = system_orders_for(journal)
                    assert snapshots is not None
                    current = snapshots.current_pending(writer, system)
                    assert current.state is OrderState.PARTIALLY_FILLED
                    assert current.cumulative_quantity == partial_quantity
                    return row, sequence, marker_sequence, publication.sha256

                old_fill, old_sequence, old_marker, old_financial = await asyncio.to_thread(
                    writer_owner.call,
                    partial_cause,
                    wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
                )
                # The next complete packet retains the original old trade facts.
                # It supplies neither prior Source membership nor a close receipt.
                system_row.update(status="FILLED", executedQty=str(quantity))
                fills.append(
                    fill_body(
                        system,
                        1002,
                        2003,
                        pnl="4",
                        commission="-0.01",
                        quantity=remaining_quantity,
                    )
                )
                signed_quantity[0] = Decimal(0)
                assert original_fill["time"] == original_fill_time
                final_pass = await recon.full(
                    "SYSTEM_SOURCE_CLOSE_WITH_GENUINE_PRIOR_FULL_FILL", boot=True, execute=False
                )
                assert final_pass is not None
                # This is the functional subject, not a guessed refusal string.
                # Either original partial adoption or later historical adoption
                # must preserve exactly-once identities and all original policy.
                assert cover.trade.state is TradeState.CLOSED
                assert cover.trade.reduced_quantity == quantity
                assert cover.trade.open_quantity == 0
                assert cover.trade.first_fill_mono_ns == original_first
                assert cover.trade.protection_deadline_mono_ns == original_deadline
                assert cover.trade.fill_ids.count(("1002", "2002")) == 1
                assert cover.trade.fill_ids.count(("1002", "2003")) == 1
                assert cover.trade.fill_ids[: len(prior_trade.fill_ids)] == prior_trade.fill_ids
                assert source._physical_pass is None
                assert source._captured_pass is None
                assert source._owned_jobs is not None
                assert not source._owned_jobs.uncollected
                assert desk._native_recon_prepared == {}
                assert not desk._locks[cover.trade.trade_id].locked()

                def final_causes(writer: WriterConnection) -> None:
                    assert writer is writer_owner._writer
                    assert writer_owner.audit_connection_is_owned(writer)
                    assert not writer.transaction_active
                    audit = AuditLog(writer, clock)
                    audit.verify()
                    rows: list[FillRow] = []
                    sequences: list[int] = []
                    for identity in ("2002", "2003"):
                        key = (
                            system.scope.venue_id.value,
                            system.instrument.segment.value,
                            system.instrument.symbol,
                            identity,
                        )
                        row = load_row(writer, FillRow, key, clock)
                        assert row is not None
                        assert row.trade_ref == cover.trade.trade_id
                        rows.append(row)
                        found = writer.query(
                            "SELECT audit_seq FROM fill WHERE venue_id=? AND venue=? "
                            "AND symbol=? AND trade_id=?",
                            key,
                        )
                        assert len(found) == 1
                        sequence = found[0][0]
                        assert type(sequence) is int
                        sequences.append(sequence)
                    assert rows[0] == old_fill
                    assert sequences[0] == old_sequence
                    assert rows[1].qty == remaining_quantity
                    assert rows[1].realized_pnl == Decimal(4)
                    assert rows[1].commission == Decimal("-0.01")
                    assert sum(row.qty for row in rows) == quantity
                    first_pnl, last_pnl = rows[0].realized_pnl, rows[1].realized_pnl
                    first_fee, last_fee = rows[0].commission, rows[1].commission
                    assert first_pnl is not None
                    assert last_pnl is not None
                    assert first_fee is not None
                    assert last_fee is not None
                    assert first_pnl + last_pnl == Decimal("7.5")
                    assert first_fee + last_fee == Decimal("-0.02")
                    assert writer.query(
                        "SELECT COUNT(*) FROM fill WHERE venue_id=? AND venue=? "
                        "AND symbol=? AND client_id=?",
                        (
                            system.scope.venue_id.value,
                            system.instrument.segment.value,
                            system.instrument.symbol,
                            system.client_id,
                        ),
                    ) == [(2,)]
                    markers = writer.query(
                        "SELECT seq FROM audit_log WHERE action=? AND seq>? ORDER BY seq",
                        ("reconciliation.native.full_pass", old_marker),
                    )
                    assert len(markers) == 1
                    final_marker = markers[0][0]
                    assert type(final_marker) is int
                    assert old_sequence < old_marker < sequences[1] < final_marker
                    marker = audit.payload(final_marker)
                    assert set(marker) == {
                        "format",
                        "native_pass_sha256",
                        "financial_before_sha256",
                        "financial_after_sha256",
                        "position_absence_effects",
                    }
                    assert marker["financial_before_sha256"] == old_financial
                    publication = source._financial_store._read(writer)
                    assert publication is not None
                    assert marker["financial_after_sha256"] == publication.sha256
                    assert publication.sha256 == inputs.financial.repository._digest
                    snapshots = system_orders_for(journal)
                    assert snapshots is not None
                    current = snapshots.current_pending(writer, system)
                    assert current.state is OrderState.FILLED
                    assert current.cumulative_quantity == quantity

                await asyncio.to_thread(
                    writer_owner.call,
                    final_causes,
                    wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
                )
                assert not inputs._startup.report.aggregate_open
            finally:
                if signed_tool is not None:
                    sys.monitoring.set_local_events(
                        signed_tool, SignedVenueClient.write.__code__, 0
                    )
                    sys.monitoring.register_callback(
                        signed_tool, sys.monitoring.events.PY_START, None
                    )
                    sys.monitoring.free_tool_id(signed_tool)
                inputs.revoke()
                try:
                    await inputs.quiesce()
                finally:
                    await owner.reap()
                    await world.opener.close()
                    await world.profile.close()
                    assert owner.physical_reaped
                    assert owner.disposal_ready

        asyncio.run(scenario())


@pytest.mark.parametrize(
    "method_name",
    [
        "_capture_native_historical_system_trade_fills",
        "_validate_native_historical_system_trade_fills",
    ],
)
def test_actual_source_historical_fill_methods_refuse_a_class_swap_before_callback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, method_name: str
) -> None:
    """An actual bound Source checks its defining functions before lookup/use."""
    from trader.sys.service.recon_runtime import NativeReconHeldError  # noqa: PLC0415

    with _historical_system_receiver(tmp_path, monkeypatch) as (world, _history):
        inputs, store = world.inputs, world.risk.runtime

        async def scenario() -> None:
            owner = world.factory.create(world.settings, store)
            try:
                await owner.start()
                world.factory.bind(owner)
                await inputs.financial.repository.clock_source().probe_once()
                await inputs.start_execution(owner)
                assert len(world.lanes) == 1
                source = world.lanes[0].local
                source._check()
                calls: list[bool] = []

                def trap(*_args: object, **_kwargs: object) -> None:
                    calls.append(True)
                    raise AssertionError("changed Source method must never run")

                with monkeypatch.context() as patch:
                    patch.setattr(type(source), method_name, trap)
                    with pytest.raises(
                        NativeReconHeldError,
                        match=r"^RECON_SYSTEM_ORIGINAL_SOURCE_OPERATION_CHANGED$",
                    ):
                        source._check()
                    assert calls == []
                source._check()
            finally:
                inputs.revoke()
                try:
                    await inputs.quiesce()
                finally:
                    await owner.reap()
                    await world.opener.close()
                    await world.profile.close()
                    assert owner.physical_reaped
                    assert owner.disposal_ready

        asyncio.run(scenario())
