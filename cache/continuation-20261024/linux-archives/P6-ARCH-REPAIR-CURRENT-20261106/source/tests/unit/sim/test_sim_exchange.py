"""Actual Sim port transitions and native observations, not an OMS mirror."""

import asyncio
from decimal import ROUND_DOWN, Decimal, localcontext
from fractions import Fraction

import pytest
from pydantic import ValidationError

from tests.unit.sim import NOW, frame, order, profile, simulation
from trader.adapters.sim.exchange import SimExchange
from trader.adapters.sim.scripts import FaultScript, PriceScript, PriceStep
from trader.adapters.sim.settings import SimCapital, SimSettings
from trader_domain.clock import ManualClock
from trader_domain.exchange_models import MarginType, Side, TimeInForce
from trader_domain.exec_ids import Ownership
from trader_domain.outcomes import OutcomeClass
from trader_domain.risk_inputs import synthetic_paper_table
from trader_domain.risk_intent import RiskBook
from trader_domain.user_events import AccountEvent, OrderEvent, UserEvent
from trader_domain.venue_models import (
    AlgoRequest,
    AlgoType,
    AmendRequest,
    CancelRequest,
    ConfigKind,
    OrderStatus,
    OrderStore,
    RespType,
    SettingRequest,
    StpMode,
    VenueScope,
    WorkingType,
)
from trader_domain.venue_ports import DispatchToken, VenueEvents, VenueReads, VenueWrites
from trader_domain.venue_profile import VenueProfile
from trader_domain.venues import InstrumentKey

D = Decimal
DEADLINE = 10**15


def test_native_reads_writes_events_protocol_assignment() -> None:
    exchange, _ = simulation()
    reads: VenueReads = exchange
    writes: VenueWrites = exchange
    events: VenueEvents = exchange
    assert reads.scope == writes.scope == events.scope


def test_all_read_ports_return_scoped_native_snapshots() -> None:
    async def scenario() -> None:
        exchange, p = simulation()
        req = order(p)
        placed = await exchange.submit_order(
            DispatchToken(req.dispatch_key), req, deadline_ns=DEADLINE
        )
        assert placed.outcome.outcome_class is OutcomeClass.ACCEPTED
        assert placed.snapshot is not None
        assert placed.snapshot.executed_quantity == 1
        found = await exchange.order_by_client_id(p.key, req.client_id, deadline_ns=DEADLINE)
        assert found.snapshot == placed.snapshot
        assert (
            await exchange.algo_by_client_id(p.key, req.client_id, deadline_ns=DEADLINE)
        ).snapshot is None
        assert (await exchange.working_orders(None, deadline_ns=DEADLINE)).snapshot == ()
        assert (await exchange.working_algos(None, deadline_ns=DEADLINE)).snapshot == ()
        positions = (await exchange.positions(p.key, deadline_ns=DEADLINE)).snapshot
        assert positions is not None
        assert positions[0].signed_quantity == 1
        balances = (await exchange.balances(deadline_ns=DEADLINE)).snapshot
        assert balances is not None
        assert balances[0].asset == "USDT"
        fills = (await exchange.fills_since(p.key, 0, until_ms=None, deadline_ns=DEADLINE)).snapshot
        assert fills is not None
        assert len(fills) == 1
        assert fills[0].price == 101
        assert (
            len(
                (
                    await exchange.orders_since(p.key, 0, until_ms=None, deadline_ns=DEADLINE)
                ).snapshot
                or ()
            )
            == 1
        )
        assert (
            await exchange.algos_since(p.key, 0, until_ms=None, deadline_ns=DEADLINE)
        ).snapshot == ()
        assert (
            await exchange.liquidations_since(None, 0, until_ms=None, deadline_ns=DEADLINE)
        ).snapshot == ()
        assert (
            await exchange.income_window(0, NOW // 1_000_000, deadline_ns=DEADLINE)
        ).snapshot == ()
        for answer, kind in [
            (await exchange.symbol_config(p.key, deadline_ns=DEADLINE), ConfigKind.SYMBOL_CONFIG),
            (await exchange.account_config(deadline_ns=DEADLINE), ConfigKind.ACCOUNT_CONFIG),
            (await exchange.position_mode(deadline_ns=DEADLINE), ConfigKind.POSITION_MODE),
            (await exchange.asset_mode(deadline_ns=DEADLINE), ConfigKind.ASSET_MODE),
            (await exchange.trading_status(None, deadline_ns=DEADLINE), ConfigKind.TRADING_STATUS),
            (await exchange.commission(p.key, deadline_ns=DEADLINE), ConfigKind.COMMISSION),
        ]:
            assert answer.snapshot is not None
            assert answer.snapshot.scope == p.capabilities.scope
            assert answer.snapshot.kind is kind
        assert (await exchange.brackets(p.key, deadline_ns=DEADLINE)).snapshot == p.brackets
        events = [event async for event in exchange.events()]
        trades = [
            event
            for event in events
            if isinstance(event, OrderEvent) and event.execution_type == "TRADE"
        ]
        assert len(trades) == 1
        assert trades[0].last_quantity == 1
        assert trades[0].last_price == 101
        assert any(
            isinstance(event, AccountEvent) and event.reason_raw == "ORDER" for event in events
        )

    asyncio.run(scenario())


def test_duplicate_cid_and_mismatched_token_cannot_reexecute() -> None:
    async def scenario() -> None:
        exchange, p = simulation()
        req = order(p)
        token = DispatchToken(req.dispatch_key)
        await exchange.submit_order(token, req, deadline_ns=DEADLINE)
        refused = await exchange.submit_order(token, req, deadline_ns=DEADLINE)
        # Binance -4116 "clientOrderId is duplicated": E1 STATE_CONFLICT (query, never fail).
        assert refused.outcome.outcome_class is OutcomeClass.STATE_CONFLICT
        assert refused.outcome.exchange_code == -4116
        assert refused.snapshot is None
        assert len(exchange.cores[p.key].fills) == 1
        other = order(p, serial=2)
        with pytest.raises(ValueError, match="token"):
            await exchange.submit_order(token, other, deadline_ns=DEADLINE)
        assert len(exchange.cores[p.key].fills) == 1

    asyncio.run(scenario())


def test_cancel_and_expired_deadline_have_no_unintended_fill() -> None:
    async def scenario() -> None:
        exchange, p = simulation()

        req = order(p, price="98", tif=TimeInForce.GTC)
        placed = await exchange.submit_order(
            DispatchToken(req.dispatch_key), req, deadline_ns=DEADLINE
        )
        assert placed.snapshot is not None
        assert placed.snapshot.status is OrderStatus.NEW
        cancel = CancelRequest(
            scope=req.scope,
            key=req.key,
            dispatch_key=req.dispatch_key,
            client_id=req.client_id,
            venue_order_id=None,
            store=OrderStore.ORDER,
        )
        canceled = await exchange.cancel_order(
            DispatchToken(cancel.dispatch_key), cancel, deadline_ns=DEADLINE
        )
        assert canceled.snapshot is not None
        assert canceled.snapshot.status is OrderStatus.CANCELED
        expired = await exchange.submit_order(DispatchToken(req.dispatch_key), req, deadline_ns=0)
        assert expired.outcome.outcome_class is OutcomeClass.NOT_SENT
        assert not exchange.cores[p.key].fills

    asyncio.run(scenario())


def test_explicit_setting_and_funding_native_event() -> None:
    async def scenario() -> None:
        exchange, p = simulation()
        req = order(p)
        setting = SettingRequest(
            scope=req.scope,
            key=req.key,
            dispatch_key=req.dispatch_key,
            leverage=5,
            margin_type=None,
        )
        changed = await exchange.set_leverage(
            DispatchToken(setting.dispatch_key), setting, deadline_ns=DEADLINE
        )
        assert changed.snapshot is not None
        assert changed.snapshot.leverage == 5
        margin = SettingRequest(
            scope=req.scope,
            key=req.key,
            dispatch_key=req.dispatch_key,
            leverage=None,
            margin_type=MarginType.ISOLATED,
        )
        assert (
            await exchange.set_margin_type(
                DispatchToken(margin.dispatch_key), margin, deadline_ns=DEADLINE
            )
        ).outcome.data_trustworthy
        await exchange.submit_order(DispatchToken(req.dispatch_key), req, deadline_ns=DEADLINE)
        income = exchange.funding(p.key, "explicit-funding", D("0.001"), utc_ns=NOW)
        assert income.amount == D("-0.1")
        events = [event async for event in exchange.events()]
        funding = [
            event
            for event in events
            if isinstance(event, AccountEvent) and event.reason_raw == "FUNDING_FEE"
        ]
        assert len(funding) == 1
        assert funding[0].funding_symbol == p.key.symbol
        assert funding[0].balances is not None
        assert funding[0].balances[0].balance_change == D("-0.1")

    asyncio.run(scenario())


def test_algo_cancel_amend_and_explicit_adl_update_real_native_state() -> None:
    async def scenario() -> None:

        exchange, p = simulation()
        req = order(p, price="98", tif=TimeInForce.GTC)
        placed = await exchange.submit_order(
            DispatchToken(req.dispatch_key), req, deadline_ns=DEADLINE
        )
        assert placed.snapshot is not None
        amend = AmendRequest(
            scope=req.scope,
            key=req.key,
            dispatch_key=req.dispatch_key,
            envelope=None,
            client_id=req.client_id,
            venue_order_id=None,
            quantity=D(2),
            price=D(97),
        )
        revised = await exchange.amend_order(
            DispatchToken(amend.dispatch_key), amend, deadline_ns=DEADLINE
        )
        assert revised.snapshot is not None
        assert revised.snapshot.quantity == 2
        assert revised.snapshot.price == 97
        stop_base = order(p, serial=2)
        stop = AlgoRequest(
            scope=stop_base.scope,
            key=p.key,
            dispatch_key=stop_base.dispatch_key,
            envelope=None,
            client_id=stop_base.client_id,
            side=Side.SELL,
            stp=StpMode.NONE,
            resp_type=RespType.RESULT,
            algo_type=AlgoType.STOP_MARKET,
            quantity=None,
            trigger_price=D(95),
            limit_price=None,
            tif=None,
            good_till_date_ms=None,
            working_type=WorkingType.MARK_PRICE,
            reduce_only=False,
            close_position=True,
            price_protect=False,
            callback_rate=None,
            activation_price=None,
        )
        submitted = await exchange.submit_algo(
            DispatchToken(stop.dispatch_key), stop, deadline_ns=DEADLINE
        )
        assert submitted.snapshot is not None
        cancel = CancelRequest(
            scope=stop.scope,
            key=p.key,
            dispatch_key=stop.dispatch_key,
            client_id=stop.client_id,
            venue_order_id=None,
            store=OrderStore.ALGO,
        )
        canceled = await exchange.cancel_algo(
            DispatchToken(cancel.dispatch_key), cancel, deadline_ns=DEADLINE
        )
        assert canceled.snapshot is not None
        assert canceled.snapshot.status.value == "CANCELED"
        entry = order(p, serial=3, quantity="2")
        await exchange.submit_order(DispatchToken(entry.dispatch_key), entry, deadline_ns=DEADLINE)
        external = exchange.inject_adl(p.key, D(1), D(99), D("0.01"))
        assert external.ownership is Ownership.EXCHANGE_ADL
        assert external.executed_quantity == 1
        assert external.order_id.startswith("adl-SIM-")
        assert exchange.cores[p.key].quantity == 1
        facts = (await exchange.fills_since(p.key, 0, until_ms=None, deadline_ns=DEADLINE)).snapshot
        assert facts is not None
        assert facts[-1].ownership is Ownership.EXCHANGE_ADL
        assert facts[-1].commission == D("0.01")
        with pytest.raises(ValueError, match="reduce"):
            exchange.inject_adl(p.key, D(2), D(99), D(0))

    asyncio.run(scenario())


def test_resting_order_emits_one_native_new_without_unscheduled_duplicate() -> None:
    async def scenario() -> None:
        exchange, p = simulation()
        req = order(p, price="98", tif=TimeInForce.GTC)
        await exchange.submit_order(DispatchToken(req.dispatch_key), req, deadline_ns=DEADLINE)
        events = [event async for event in exchange.events()]
        native_new = [
            event
            for event in events
            if isinstance(event, OrderEvent) and event.execution_type == "NEW"
        ]
        assert len(native_new) == 1
        # Later captures (advance_to, a new frame, another write) never re-emit the unchanged
        # resting order: a duplicate is solely a scheduled STREAM_DUP fault.
        exchange.advance_to(NOW + 1)
        exchange.observe(
            p.key, frame(sequence=2, now=NOW + 2, bids=(("99", "100"),), asks=(("101", "100"),))
        )
        other = order(p, serial=2, price="97", tif=TimeInForce.GTC)
        await exchange.submit_order(DispatchToken(other.dispatch_key), other, deadline_ns=DEADLINE)
        later = [event async for event in exchange.events() if isinstance(event, OrderEvent)]
        assert [(event.client_id, event.execution_type) for event in later] == [
            (other.client_id, "NEW")
        ]
        assert not [event for event in later if event.client_id == req.client_id]

    asyncio.run(scenario())


def test_price_script_matches_latency_order_against_supplied_current_book() -> None:
    async def scenario() -> None:
        exchange, p = simulation(supplied_profile=profile(latency_ns=2))
        req = order(p)
        placed = await exchange.submit_order(
            DispatchToken(req.dispatch_key), req, deadline_ns=DEADLINE
        )
        assert placed.snapshot is not None
        assert placed.snapshot.executed_quantity == 0
        PriceScript((PriceStep(p.key, frame(sequence=2, now=NOW + 2, asks=(("103", "2"),))),)).play(
            exchange
        )
        result = await exchange.order_by_client_id(p.key, req.client_id, deadline_ns=DEADLINE)
        assert result.snapshot is not None
        assert result.snapshot.executed_quantity == 1
        assert result.snapshot.average_price == 103

    asyncio.run(scenario())


def test_replayed_future_book_refusal_does_not_advance_time_or_native_state() -> None:
    exchange, p = simulation()
    before = exchange.clock.now_utc_ns(), exchange.clock.monotonic_ns(), exchange.cores[p.key].frame
    with pytest.raises(ValueError, match="sequence"):
        exchange.observe(p.key, frame(sequence=1, now=NOW + 10))
    assert (
        exchange.clock.now_utc_ns(),
        exchange.clock.monotonic_ns(),
        exchange.cores[p.key].frame,
    ) == before


def test_multiinstrument_unrealized_cancellation_is_ambient_precision_independent() -> None:
    async def scenario() -> None:
        p = profile(fee="0")
        second_key = InstrumentKey(p.key.segment, "ETHUSDT")
        second_table = synthetic_paper_table(second_key, p.family)
        assert second_table is not None
        second = p.model_copy(update={"key": second_key, "brackets": second_table})
        settings = SimSettings(
            scope=p.capabilities.scope,
            profiles=(p, second),
            capital=(
                SimCapital(key=p.key, wallet=D(100000), isolated_collateral=D(10000), leverage=10),
                SimCapital(
                    key=second.key, wallet=D(100000), isolated_collateral=D(10000), leverage=10
                ),
            ),
            dual_side_position=False,
            multi_assets_margin=False,
            closed_client_id_reusable=False,
        )
        exchange = SimExchange(settings, ManualClock(NOW), FaultScript(()))
        exchange.observe(
            p.key, frame(mark="1", contract="1", bids=(("0.99", "10"),), asks=(("1", "10"),))
        )
        exchange.observe(
            second.key, frame(mark="2", contract="2", bids=(("2", "10"),), asks=(("2.01", "10"),))
        )
        buy, sell = order(p), order(second, serial=2, side=Side.SELL)
        await exchange.submit_order(DispatchToken(buy.dispatch_key), buy, deadline_ns=DEADLINE)
        await exchange.submit_order(DispatchToken(sell.dispatch_key), sell, deadline_ns=DEADLINE)
        mark = "2." + "0" * 38 + "1"
        exchange.observe(
            p.key,
            frame(
                sequence=2,
                now=NOW + 1,
                mark=mark,
                contract="2",
                bids=(("1.99", "10"),),
                asks=(("2.01", "10"),),
            ),
        )
        exchange.observe(
            second.key,
            frame(
                sequence=2,
                now=NOW + 1,
                mark="3",
                contract="3",
                bids=(("2.99", "10"),),
                asks=(("3.01", "10"),),
            ),
        )
        # Independent exact oracle: long(mark-1) + short(2-3) = 1e-39.
        expected = (Fraction(D(mark)) - 1) + (2 - Fraction(3))
        assert expected == Fraction(1, 10**39)
        for precision in (6, 28, 80):
            with localcontext() as context:
                context.prec = precision
                context.rounding = ROUND_DOWN
                result = await exchange.balances(deadline_ns=DEADLINE)
                assert result.snapshot is not None
                assert len(result.snapshot) == 1
                value = result.snapshot[0].unrealized_pnl
                assert value is not None
                assert Fraction(value) == expected

    asyncio.run(scenario())


async def _bankruptcy_exchange() -> tuple[SimExchange, VenueProfile]:
    p = profile(fee="0")
    exchange = SimExchange(
        SimSettings(
            scope=p.capabilities.scope,
            profiles=(p,),
            capital=(SimCapital(key=p.key, wallet=D(11), isolated_collateral=D(11), leverage=10),),
            dual_side_position=False,
            multi_assets_margin=False,
            closed_client_id_reusable=False,
        ),
        ManualClock(NOW),
        FaultScript(()),
    )
    exchange.observe(p.key, frame())
    entry = order(p, side=Side.SELL)
    await exchange.submit_order(DispatchToken(entry.dispatch_key), entry, deadline_ns=DEADLINE)
    pending = order(p, serial=2, price="98", tif=TimeInForce.GTC, reduce_only=True)
    await exchange.submit_order(DispatchToken(pending.dispatch_key), pending, deadline_ns=DEADLINE)
    base = order(p, serial=3)
    stop = AlgoRequest(
        scope=base.scope,
        key=p.key,
        dispatch_key=base.dispatch_key,
        envelope=None,
        client_id=base.client_id,
        side=Side.BUY,
        stp=StpMode.NONE,
        resp_type=RespType.RESULT,
        algo_type=AlgoType.STOP_MARKET,
        quantity=None,
        trigger_price=D(110),
        limit_price=None,
        tif=None,
        good_till_date_ms=None,
        working_type=WorkingType.MARK_PRICE,
        reduce_only=False,
        close_position=True,
        price_protect=False,
        callback_rate=None,
        activation_price=None,
    )
    await exchange.submit_algo(DispatchToken(stop.dispatch_key), stop, deadline_ns=DEADLINE)
    return exchange, p


def _sim_funding_state(exchange: SimExchange, p: VenueProfile) -> tuple[object, ...]:
    engine = exchange.cores[p.key]
    return (
        engine.quantity,
        engine.entry_price,
        engine.wallet,
        engine.collateral,
        tuple(engine.orders.items()),
        tuple(engine.algos.items()),
        tuple(engine.fills),
        tuple(engine.income),
        frozenset(engine._funding_ids),
        engine._serial,
        tuple(engine._budget.items()),
        engine._last_time,
        engine.frame,
        tuple(exchange._events),
        tuple(exchange._seen_orders.items()),
        tuple(exchange._seen_algos.items()),
        tuple(exchange._seen_fills.items()),
        tuple(exchange.log),
    )


def test_sim_funding_bankruptcy_emits_explicit_synthetic_debt_and_real_liquidation() -> None:
    async def scenario() -> None:
        exchange, p = await _bankruptcy_exchange()
        assert exchange.cores[p.key].quantity == -1
        result = exchange.funding(p.key, "sim-bankruptcy", D(-2), utc_ns=NOW)
        assert result.amount == -200
        assert result.income_type == "FUNDING_FEE"
        balances = await exchange.balances(deadline_ns=DEADLINE)
        assert balances.snapshot is not None
        assert balances.snapshot[0].wallet_balance == D("-191.25")
        assert balances.snapshot[0].unrealized_pnl == 0
        events = [event async for event in exchange.events()]
        liquidations = [
            event
            for event in events
            if isinstance(event, OrderEvent)
            and event.client_id is not None
            and event.client_id.startswith("autoclose-PAPER-funding-bankruptcy-UNCALIBRATED-")
        ]
        assert len(liquidations) == 2
        assert liquidations[0].execution_type == "NEW"
        assert liquidations[1].last_price == 100
        assert liquidations[1].realized_pnl == -1
        assert liquidations[1].commission == D("1.25")
        funding = [
            event
            for event in events
            if isinstance(event, AccountEvent) and event.reason_raw == "FUNDING_FEE"
        ]
        assert len(funding) == 1
        assert funding[0].balances is not None
        assert funding[0].balances[0].balance_change == -200
        assert funding[0].balances[0].wallet_balance == D("-191.25")
        assert exchange.cores[p.key].quantity == 0

    asyncio.run(scenario())


@pytest.mark.parametrize("failure", ["validation", "recording"])
def test_sim_funding_failure_restores_native_capture_and_core_before_same_id_retry(
    failure: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        exchange, p = await _bankruptcy_exchange()
        before = _sim_funding_state(exchange, p)
        original_emit = exchange._emit

        def unavailable(event: UserEvent, *, delay_ns: int = 0) -> None:
            original_emit(event, delay_ns=delay_ns)
            if isinstance(event, AccountEvent) and event.reason_raw == "ORDER":
                raise RuntimeError("native event recording unavailable")

        with monkeypatch.context() as patch:
            if failure == "recording":
                patch.setattr(exchange, "_emit", unavailable)
                with pytest.raises(RuntimeError, match="native event recording unavailable"):
                    exchange.funding(p.key, "same-id", D(-2), utc_ns=NOW)
            else:
                with pytest.raises(ValidationError, match="contains no NUL"):
                    exchange.funding(p.key, "\x00", D(-2), utc_ns=NOW)
        assert _sim_funding_state(exchange, p) == before
        result = exchange.funding(p.key, "same-id", D(-2), utc_ns=NOW)
        assert result.amount == -200
        assert exchange.cores[p.key].quantity == 0
        assert len(exchange.cores[p.key].income) == 1

    asyncio.run(scenario())


def test_sim_partial_reduction_preserves_residual_debt_and_rejected_increase_finances() -> None:
    async def scenario() -> None:
        p = profile(fee="0")
        exchange = SimExchange(
            SimSettings(
                scope=p.capabilities.scope,
                profiles=(p,),
                capital=(
                    SimCapital(key=p.key, wallet=D(10), isolated_collateral=D(10), leverage=10),
                ),
                dual_side_position=False,
                multi_assets_margin=False,
                closed_client_id_reusable=False,
            ),
            ManualClock(NOW),
            FaultScript(()),
        )
        exchange.observe(p.key, frame(asks=(("100", "100"),)))
        entry = order(p)
        await exchange.submit_order(DispatchToken(entry.dispatch_key), entry, deadline_ns=DEADLINE)
        exchange.observe(
            p.key,
            frame(
                sequence=2,
                now=NOW + 1,
                mark="200",
                contract="200",
                bids=(("199", "100"),),
                asks=(("201", "100"),),
            ),
        )
        assert exchange.funding(p.key, "sim-covered-debt", D("0.1"), utc_ns=NOW + 1).amount == -20
        closing = order(p, serial=2, quantity="0.1", side=Side.SELL, reduce_only=True)
        result = await exchange.submit_order(
            DispatchToken(closing.dispatch_key), closing, deadline_ns=DEADLINE
        )
        assert result.outcome.data_trustworthy
        assert result.snapshot is not None
        assert result.snapshot.status is OrderStatus.FILLED
        assert result.snapshot.executed_quantity == D("0.1")
        assert result.snapshot.average_price == 199
        engine = exchange.cores[p.key]
        assert engine.quantity == D("0.9")
        assert engine.wallet == D("-0.1")
        assert engine.collateral == D("-0.1")
        before = (
            engine.quantity,
            engine.entry_price,
            engine.wallet,
            engine.collateral,
            tuple(engine.fills),
            tuple(engine.income),
        )
        for attempt in (
            order(p, serial=3, quantity="0.1"),
            order(p, serial=4, quantity="10", side=Side.SELL),
        ):
            refused = await exchange.submit_order(
                DispatchToken(attempt.dispatch_key), attempt, deadline_ns=DEADLINE
            )
            assert refused.outcome.outcome_class is OutcomeClass.REJECTED
            assert refused.outcome.exchange_code == -2019
            assert refused.snapshot is None
            assert (
                engine.quantity,
                engine.entry_price,
                engine.wallet,
                engine.collateral,
                tuple(engine.fills),
                tuple(engine.income),
            ) == before
        balances = await exchange.balances(deadline_ns=DEADLINE)
        assert balances.snapshot is not None
        assert balances.snapshot[0].wallet_balance == D("-0.1")
        assert balances.snapshot[0].unrealized_pnl == 90
        events = [event async for event in exchange.events()]
        fills = [
            event
            for event in events
            if isinstance(event, OrderEvent)
            and event.client_id == closing.client_id
            and event.execution_type == "TRADE"
        ]
        assert len(fills) == 1
        assert fills[0].last_price == 199
        assert fills[0].realized_pnl == D("9.9")
        accounts = [
            event
            for event in events
            if isinstance(event, AccountEvent)
            and event.reason_raw == "ORDER"
            and event.balances is not None
            and event.balances[0].wallet_balance == D("-0.1")
        ]
        assert len(accounts) == 1

    asyncio.run(scenario())


def test_cancelled_native_funding_recording_restores_core_capture_and_same_id_retry(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        exchange, p = await _bankruptcy_exchange()
        before = _sim_funding_state(exchange, p)
        original_emit = exchange._emit

        def cancelled(event: UserEvent, *, delay_ns: int = 0) -> None:
            original_emit(event, delay_ns=delay_ns)
            if isinstance(event, AccountEvent) and event.reason_raw == "ORDER":
                raise asyncio.CancelledError("native record cancelled after emit")

        with monkeypatch.context() as patch:
            patch.setattr(exchange, "_emit", cancelled)
            with pytest.raises(asyncio.CancelledError, match="native record cancelled after emit"):
                exchange.funding(p.key, "cancelled-same-id", D(-2), utc_ns=NOW)
        assert _sim_funding_state(exchange, p) == before
        assert exchange.funding(p.key, "cancelled-same-id", D(-2), utc_ns=NOW).amount == -200
        assert exchange.cores[p.key].quantity == 0
        assert len(exchange.cores[p.key].income) == 1

    asyncio.run(scenario())


@pytest.mark.parametrize("reusable", [False, True])
def test_reused_client_id_follows_the_switch_and_never_hides_a_second_execution(
    reusable: bool,
) -> None:
    async def scenario() -> None:
        exchange, p = simulation(closed_client_id_reusable=reusable)
        req = order(p)
        token = DispatchToken(req.dispatch_key)
        first = await exchange.submit_order(token, req, deadline_ns=DEADLINE)
        assert first.snapshot is not None
        assert first.snapshot.status is OrderStatus.FILLED
        again = await exchange.submit_order(token, req, deadline_ns=DEADLINE)
        engine = exchange.cores[p.key]
        if reusable:
            # FakeBinance switch: a terminal order's id executes again, visibly twice.
            assert again.outcome.outcome_class is OutcomeClass.ACCEPTED
            assert again.snapshot is not None
            assert again.snapshot.order_id != first.snapshot.order_id
            assert len(engine.fills) == 2
            assert engine.quantity == 2
            assert (
                sum(call.executed for call in exchange.log if call.client_id == req.client_id) == 2
            )
            latest = await exchange.order_by_client_id(p.key, req.client_id, deadline_ns=DEADLINE)
            assert latest.snapshot is not None
            assert latest.snapshot.order_id == again.snapshot.order_id
        else:
            assert again.outcome.outcome_class is OutcomeClass.STATE_CONFLICT
            assert again.outcome.exchange_code == -4116
            assert again.snapshot is None
            assert len(engine.fills) == 1
            assert engine.quantity == 1
        # A working order's id is refused under both switch values: -4116, STATE_CONFLICT.
        working = order(p, serial=2, price="98", tif=TimeInForce.GTC)
        placed = await exchange.submit_order(
            DispatchToken(working.dispatch_key), working, deadline_ns=DEADLINE
        )
        assert placed.snapshot is not None
        assert placed.snapshot.status is OrderStatus.NEW
        duplicate = await exchange.submit_order(
            DispatchToken(working.dispatch_key), working, deadline_ns=DEADLINE
        )
        assert duplicate.outcome.outcome_class is OutcomeClass.STATE_CONFLICT
        assert duplicate.outcome.exchange_code == -4116
        assert len([row for row in engine.orders.values() if row.request == working]) == 1

    asyncio.run(scenario())


def test_price_gap_matches_a_ready_order_against_the_book_current_at_its_ready_time() -> None:
    async def scenario() -> None:
        exchange, p = simulation(supplied_profile=profile(latency_ns=2))
        req = order(p)
        placed = await exchange.submit_order(
            DispatchToken(req.dispatch_key), req, deadline_ns=DEADLINE
        )
        assert placed.snapshot is not None
        assert placed.snapshot.executed_quantity == 0
        # The next book arrives 1 ms later at ask 150; the order was ready at NOW + 2 ns,
        # when the ask was still 101 (section 8: walk the book at t + latency).
        PriceScript(
            (
                PriceStep(
                    p.key,
                    frame(
                        sequence=2,
                        now=NOW + 1_000_000,
                        mark="150",
                        contract="150",
                        bids=(("149", "100"),),
                        asks=(("150", "100"),),
                    ),
                ),
            )
        ).play(exchange)
        engine = exchange.cores[p.key]
        assert [(fill.quantity, fill.price, fill.utc_ns) for fill in engine.fills] == [
            (D(1), D(101), NOW + 2)
        ]
        assert engine.frame is not None
        assert engine.frame.sequence == 2
        result = await exchange.order_by_client_id(p.key, req.client_id, deadline_ns=DEADLINE)
        assert result.snapshot is not None
        assert result.snapshot.average_price == 101

    asyncio.run(scenario())


def test_advance_to_matches_a_ready_order_before_its_good_till_date() -> None:
    async def scenario() -> None:
        exchange, p = simulation(supplied_profile=profile(latency_ns=2))
        # GTD expires at NOW//1e6 + 1 ms; the order is ready at NOW + 2 ns, long before.
        req = order(p, price="102", tif=TimeInForce.GTD)
        await exchange.submit_order(DispatchToken(req.dispatch_key), req, deadline_ns=DEADLINE)
        exchange.advance_to(NOW + 5_000_000)
        engine = exchange.cores[p.key]
        assert [(fill.price, fill.utc_ns) for fill in engine.fills] == [(D(101), NOW + 2)]
        row = next(iter(engine.orders.values()))
        assert row.status is OrderStatus.FILLED

    asyncio.run(scenario())


def test_cancel_by_client_id_after_adl_targets_only_the_own_order() -> None:
    async def scenario() -> None:
        exchange, p = simulation()
        entry = order(p, quantity="2")
        await exchange.submit_order(DispatchToken(entry.dispatch_key), entry, deadline_ns=DEADLINE)
        take = order(
            p, serial=2, side=Side.SELL, price="105", tif=TimeInForce.GTC, reduce_only=True
        )
        working = await exchange.submit_order(
            DispatchToken(take.dispatch_key), take, deadline_ns=DEADLINE
        )
        assert working.snapshot is not None
        assert working.snapshot.status is OrderStatus.NEW
        external = exchange.inject_adl(p.key, D(1), D(99), D(0))
        assert external.ownership is Ownership.EXCHANGE_ADL
        assert external.client_id == external.order_id
        cancel = CancelRequest(
            scope=take.scope,
            key=take.key,
            dispatch_key=take.dispatch_key,
            client_id=take.client_id,
            venue_order_id=None,
            store=OrderStore.ORDER,
        )
        canceled = await exchange.cancel_order(
            DispatchToken(cancel.dispatch_key), cancel, deadline_ns=DEADLINE
        )
        assert canceled.outcome.outcome_class is OutcomeClass.ACCEPTED
        assert canceled.snapshot is not None
        assert canceled.snapshot.order_id == working.snapshot.order_id
        assert canceled.snapshot.status is OrderStatus.CANCELED
        own = await exchange.order_by_client_id(p.key, take.client_id, deadline_ns=DEADLINE)
        assert own.snapshot is not None
        assert own.snapshot.order_id == working.snapshot.order_id
        adl = await exchange.order_by_client_id(p.key, external.order_id, deadline_ns=DEADLINE)
        assert adl.snapshot is not None
        assert adl.snapshot.ownership is Ownership.EXCHANGE_ADL
        assert adl.snapshot.status is OrderStatus.FILLED

    asyncio.run(scenario())


def test_cancel_by_client_id_after_liquidation_answers_the_own_terminal_order() -> None:
    async def scenario() -> None:
        p = profile(fee="0")
        exchange = SimExchange(
            SimSettings(
                scope=p.capabilities.scope,
                profiles=(p,),
                capital=(
                    SimCapital(key=p.key, wallet=D(11), isolated_collateral=D(11), leverage=10),
                ),
                dual_side_position=False,
                multi_assets_margin=False,
                closed_client_id_reusable=False,
            ),
            ManualClock(NOW),
            FaultScript(()),
        )
        exchange.observe(p.key, frame())
        entry = order(p)
        await exchange.submit_order(DispatchToken(entry.dispatch_key), entry, deadline_ns=DEADLINE)
        take = order(
            p, serial=2, side=Side.SELL, price="105", tif=TimeInForce.GTC, reduce_only=True
        )
        working = await exchange.submit_order(
            DispatchToken(take.dispatch_key), take, deadline_ns=DEADLINE
        )
        assert working.snapshot is not None
        # Mark 90 crosses the synthetic boundary 1000/11: liquidation cancels the take-profit.
        exchange.observe(
            p.key,
            frame(
                sequence=2,
                now=NOW + 1,
                mark="90",
                contract="90",
                bids=(("89", "9"),),
                asks=(("91", "9"),),
            ),
        )
        engine = exchange.cores[p.key]
        assert engine.quantity == 0
        liquidation = next(
            row for row in engine.orders.values() if row.ownership is Ownership.EXCHANGE_LIQUIDATION
        )
        cancel = CancelRequest(
            scope=take.scope,
            key=take.key,
            dispatch_key=take.dispatch_key,
            client_id=take.client_id,
            venue_order_id=None,
            store=OrderStore.ORDER,
        )
        again = await exchange.cancel_order(
            DispatchToken(cancel.dispatch_key), cancel, deadline_ns=DEADLINE
        )
        # Binance -2011 for the own terminal order, never an ambiguous -2010 refusal.
        assert again.outcome.outcome_class is OutcomeClass.STATE_CONFLICT
        assert again.outcome.exchange_code == -2011
        own = await exchange.order_by_client_id(p.key, take.client_id, deadline_ns=DEADLINE)
        assert own.snapshot is not None
        assert own.snapshot.order_id == working.snapshot.order_id
        assert own.snapshot.status is OrderStatus.CANCELED
        closed = await exchange.order_by_client_id(
            p.key, liquidation.order_id, deadline_ns=DEADLINE
        )
        assert closed.snapshot is not None
        assert closed.snapshot.ownership is Ownership.EXCHANGE_LIQUIDATION
        assert closed.snapshot.status is OrderStatus.FILLED

    asyncio.run(scenario())


def test_amend_crossing_post_only_cancels_and_terminal_targets_are_state_conflicts() -> None:
    async def scenario() -> None:
        exchange, p = simulation()
        req = order(p, price="98", tif=TimeInForce.GTX)
        placed = await exchange.submit_order(
            DispatchToken(req.dispatch_key), req, deadline_ns=DEADLINE
        )
        assert placed.snapshot is not None
        assert placed.snapshot.status is OrderStatus.NEW

        def amend(price: str) -> AmendRequest:
            return AmendRequest(
                scope=req.scope,
                key=req.key,
                dispatch_key=req.dispatch_key,
                envelope=None,
                client_id=req.client_id,
                venue_order_id=None,
                quantity=D(1),
                price=D(price),
            )

        same = await exchange.amend_order(
            DispatchToken(req.dispatch_key), amend("98"), deadline_ns=DEADLINE
        )
        assert (same.outcome.outcome_class, same.outcome.exchange_code) == (
            OutcomeClass.STATE_CONFLICT,
            -5027,
        )
        # A GTX price at or through the ask (101) cancels the working order (Binance modify).
        crossing = await exchange.amend_order(
            DispatchToken(req.dispatch_key), amend("101"), deadline_ns=DEADLINE
        )
        assert crossing.outcome.outcome_class is OutcomeClass.ACCEPTED
        assert crossing.snapshot is not None
        assert crossing.snapshot.status is OrderStatus.CANCELED
        assert not exchange.cores[p.key].fills
        terminal = await exchange.amend_order(
            DispatchToken(req.dispatch_key), amend("97"), deadline_ns=DEADLINE
        )
        assert (terminal.outcome.outcome_class, terminal.outcome.exchange_code) == (
            OutcomeClass.STATE_CONFLICT,
            -2011,
        )
        cancel = CancelRequest(
            scope=req.scope,
            key=req.key,
            dispatch_key=req.dispatch_key,
            client_id=req.client_id,
            venue_order_id=None,
            store=OrderStore.ORDER,
        )
        cancelled = await exchange.cancel_order(
            DispatchToken(cancel.dispatch_key), cancel, deadline_ns=DEADLINE
        )
        assert (cancelled.outcome.outcome_class, cancelled.outcome.exchange_code) == (
            OutcomeClass.STATE_CONFLICT,
            -2011,
        )
        unknown = order(p, serial=3)
        missing = CancelRequest(
            scope=unknown.scope,
            key=unknown.key,
            dispatch_key=unknown.dispatch_key,
            client_id=unknown.client_id,
            venue_order_id=None,
            store=OrderStore.ORDER,
        )
        absent = await exchange.cancel_order(
            DispatchToken(missing.dispatch_key), missing, deadline_ns=DEADLINE
        )
        assert (absent.outcome.outcome_class, absent.outcome.exchange_code) == (
            OutcomeClass.STATE_CONFLICT,
            -2013,
        )

    asyncio.run(scenario())


def test_leverage_change_is_refused_with_a_position_or_a_working_order() -> None:
    async def scenario() -> None:
        exchange, p = simulation()
        base = order(p)

        def setting(leverage: int) -> SettingRequest:
            return SettingRequest(
                scope=base.scope,
                key=base.key,
                dispatch_key=base.dispatch_key,
                leverage=leverage,
                margin_type=None,
            )

        working = order(p, serial=2, price="98", tif=TimeInForce.GTC)
        await exchange.submit_order(
            DispatchToken(working.dispatch_key), working, deadline_ns=DEADLINE
        )
        refused = await exchange.set_leverage(
            DispatchToken(base.dispatch_key), setting(5), deadline_ns=DEADLINE
        )
        assert refused.outcome.outcome_class is OutcomeClass.REJECTED
        assert refused.snapshot is None
        assert exchange.cores[p.key].leverage == 10
        cancel = CancelRequest(
            scope=working.scope,
            key=working.key,
            dispatch_key=working.dispatch_key,
            client_id=working.client_id,
            venue_order_id=None,
            store=OrderStore.ORDER,
        )
        await exchange.cancel_order(
            DispatchToken(cancel.dispatch_key), cancel, deadline_ns=DEADLINE
        )
        await exchange.submit_order(DispatchToken(base.dispatch_key), base, deadline_ns=DEADLINE)
        assert exchange.cores[p.key].quantity == 1
        holding = await exchange.set_leverage(
            DispatchToken(base.dispatch_key), setting(5), deadline_ns=DEADLINE
        )
        assert holding.outcome.outcome_class is OutcomeClass.REJECTED
        assert exchange.cores[p.key].leverage == 10

    asyncio.run(scenario())


@pytest.mark.parametrize("book", list(RiskBook))
def test_sim_settings_serve_only_virtual_books(book: RiskBook) -> None:
    base = profile()
    scope = VenueScope(
        book=book, venue_id=base.capabilities.scope.venue_id, segment=base.key.segment
    )
    p = base.model_copy(
        update={"capabilities": base.capabilities.model_copy(update={"scope": scope})}
    )

    def build() -> SimSettings:
        return SimSettings(
            scope=scope,
            profiles=(p,),
            capital=(
                SimCapital(key=p.key, wallet=D(100000), isolated_collateral=D(10000), leverage=10),
            ),
            dual_side_position=False,
            multi_assets_margin=False,
            closed_client_id_reusable=False,
        )

    if book in {RiskBook.SIMULATION, RiskBook.BACKTEST}:
        assert build().scope.book is book
    else:
        with pytest.raises(ValidationError, match="only explicit virtual books"):
            build()
