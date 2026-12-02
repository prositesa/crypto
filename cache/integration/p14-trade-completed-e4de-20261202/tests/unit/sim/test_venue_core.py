"""P5 section8 concrete fill and native-money laws; Fraction/literal oracles."""

from dataclasses import replace
from decimal import Decimal, localcontext
from fractions import Fraction
from typing import Never

import pytest

from tests.unit.sim import NOW, core, frame, order, profile
from trader_domain.clock import ManualClock
from trader_domain.exchange_models import OrderStatus, Side, TimeInForce
from trader_domain.exec_ids import BookLetter, ClientIdRole, DispatchKey, DispatchPurpose, client_id
from trader_domain.risk_inputs import BracketTable, BracketTier
from trader_domain.risk_intent import OrderKind, RiskBook
from trader_domain.risk_money import LiquidationStatus
from trader_domain.venue_core import VenueCore
from trader_domain.venue_models import (
    AlgoRequest,
    AlgoStatus,
    AlgoType,
    OrderRequest,
    RespType,
    StpMode,
    VenueScope,
    WorkingType,
)
from trader_domain.venue_profile import VenueProfile

D = Decimal


def test_market_cap_walks_then_expires_remainder_er9() -> None:
    engine, _ = core()
    engine.observe(frame(asks=(("101", "1"), ("104", "2"), ("106", "9"))))
    result = engine.accept(order(engine.profile, quantity="4"))
    assert [(fill.quantity, fill.price) for fill in result.fills] == [
        (D(1), D(101)),
        (D(2), D(104)),
    ]
    assert result.executed_quantity == 3
    assert result.status is OrderStatus.EXPIRED
    assert result.expiry_reason == "9"
    assert result.average_price(inverse=False) == 103
    assert result.calibration == "UNCALIBRATED"
    assert result.model_version == 1


def test_market_best_outside_percent_price_is_rejected_without_fill() -> None:
    engine, _ = core()
    engine.observe(frame(asks=(("111", "5"),)))
    result = engine.accept(order(engine.profile))
    assert result.rejection_code == -4131
    assert result.status is OrderStatus.REJECTED
    assert not result.fills
    assert engine.quantity == 0


def test_ioc_remainder_never_survives_later_book() -> None:
    engine, clock = core()
    engine.observe(frame(asks=(("101", "1"),)))
    result = engine.accept(order(engine.profile, quantity="3", price="101", tif=TimeInForce.IOC))
    assert result.executed_quantity == 1
    assert result.status is OrderStatus.EXPIRED
    clock.advance_ns(1)
    engine.observe(frame(sequence=2, now=clock.now_utc_ns(), asks=(("100", "9"),)))
    assert engine.orders[result.order_id] == result
    assert engine.quantity == 1


def test_fok_failure_is_atomic_and_does_not_consume_liquidity() -> None:
    engine, _ = core()
    engine.observe(frame(asks=(("101", "1"),)))
    before = engine.wallet, engine.collateral, engine.quantity
    refused = engine.accept(order(engine.profile, quantity="2", price="101", tif=TimeInForce.FOK))
    assert refused.rejection_code == -5021
    assert not refused.fills
    assert (engine.wallet, engine.collateral, engine.quantity) == before
    accepted = engine.accept(order(engine.profile, serial=2, price="101", tif=TimeInForce.FOK))
    assert accepted.status is OrderStatus.FILLED
    assert accepted.executed_quantity == 1


@pytest.mark.parametrize(("side", "price"), [(Side.BUY, "101"), (Side.SELL, "99")])
def test_crossing_gtx_rejected_even_on_touch(side: Side, price: str) -> None:
    engine, _ = core()
    engine.observe(frame())
    result = engine.accept(order(engine.profile, side=side, price=price, tif=TimeInForce.GTX))
    assert result.status is OrderStatus.REJECTED
    assert result.rejection_code == -5022
    assert not result.fills


def test_resting_limit_has_no_touch_fill_and_shared_update_quantity_budget() -> None:
    engine, clock = core()
    engine.observe(frame())
    first = engine.accept(order(engine.profile, quantity="2", price="100", tif=TimeInForce.GTC))
    second = engine.accept(
        order(engine.profile, serial=2, quantity="2", price="100", tif=TimeInForce.GTC)
    )
    clock.advance_ns(1)
    engine.observe(
        frame(sequence=2, now=clock.now_utc_ns(), bids=(("98", "5"),), asks=(("100", "5"),))
    )
    assert not engine.orders[first.order_id].fills
    assert not engine.orders[second.order_id].fills
    clock.advance_ns(1)
    engine.observe(
        frame(sequence=3, now=clock.now_utc_ns(), bids=(("98", "5"),), asks=(("99", "3"),))
    )
    a, b = engine.orders[first.order_id], engine.orders[second.order_id]
    assert a.executed_quantity == 2
    assert b.executed_quantity == 1
    assert all(fill.price == 100 and fill.maker for fill in (*a.fills, *b.fills))
    engine.advance()
    assert engine.orders[second.order_id].executed_quantity == 1
    assert sum(fill.commission for fill in (*a.fills, *b.fills)) == D("0.06")


def test_gtd_cancels_at_exact_expiry_and_latency_uses_later_book() -> None:
    p = profile(latency_ns=2_000_000)
    engine, clock = core(p)
    engine.observe(frame())
    delayed = engine.accept(order(p, price="102", tif=TimeInForce.GTD))
    assert not delayed.fills
    clock.advance_ns(1_000_000)
    engine.advance()
    assert engine.orders[delayed.order_id].status is OrderStatus.CANCELED
    market = engine.accept(order(p, serial=2))
    clock.advance_ns(2_000_000)
    engine.observe(frame(sequence=2, now=clock.now_utc_ns(), asks=(("103", "2"),)))
    assert engine.orders[market.order_id].fills[0].price == 103


def test_reduce_only_closes_without_flipping_and_wrong_side_expires() -> None:
    engine, _ = core()
    engine.observe(frame())
    engine.accept(order(engine.profile, quantity="2"))
    wrong = engine.accept(order(engine.profile, serial=2, reduce_only=True))
    assert not wrong.fills
    assert engine.quantity == 2
    closing = engine.accept(
        order(engine.profile, serial=3, quantity="5", side=Side.SELL, reduce_only=True)
    )
    assert closing.executed_quantity == 2
    assert engine.quantity == 0
    assert closing.status is OrderStatus.EXPIRED
    assert sum(fill.realized_pnl for fill in closing.fills) == -4


def test_inverse_contract_vwap_and_coin_pnl_use_harmonic_price() -> None:
    p = profile(inverse=True, fee="0")
    engine, _ = core(p)
    engine.observe(frame(mark="100", asks=(("100", "1"), ("104", "1")), bids=(("99", "5"),)))
    filled = engine.accept(order(p, quantity="2"))
    expected = Fraction(2) / (Fraction(1, 100) + Fraction(1, 104))
    actual = filled.average_price(inverse=True)
    assert actual is not None
    assert abs(Fraction(actual) - expected) < Fraction(1, 10**390)
    assert engine.entry_price == actual
    closing = engine.accept(order(p, serial=2, quantity="2", side=Side.SELL, reduce_only=True))
    pnl = Fraction(100) * (Fraction(1, 100) + Fraction(1, 104) - Fraction(2, 99))
    assert abs(Fraction(sum(fill.realized_pnl for fill in closing.fills)) - pnl) < Fraction(
        1, 10**25
    )
    assert engine.quantity == 0


def test_margin_rejection_rolls_back_all_accounting_and_book() -> None:
    engine, _ = core(collateral="1")
    engine.observe(frame())
    before = engine.quantity, engine.wallet, engine.collateral, engine.entry_price
    refused = engine.accept(order(engine.profile, quantity="10"))
    assert refused.status is OrderStatus.REJECTED
    assert refused.rejection_code == -2019
    assert (engine.quantity, engine.wallet, engine.collateral, engine.entry_price) == before
    assert not engine.fills


def test_funding_sign_and_exact_once_native_asset() -> None:
    engine, _ = core(profile(fee="0"))
    engine.observe(frame())
    engine.accept(order(engine.profile, quantity="2"))
    before = engine.wallet
    income = engine.funding("fund-1", D("0.001"), utc_ns=NOW)
    assert income.amount == D("-0.2")
    assert engine.wallet == before - D("0.2")
    assert income.income_type == "FUNDING_FEE"
    with pytest.raises(ValueError, match="twice"):
        engine.funding("fund-1", D("0.001"), utc_ns=NOW)


@pytest.mark.parametrize(
    ("inverse", "side", "collateral", "debit_rate", "expected_root"),
    [
        (False, Side.BUY, "100", "0.002", Fraction(20, 99)),
        (True, Side.SELL, "1", "-0.01", Fraction(9900)),
    ],
)
def test_liquidation_status_follows_actual_fill_funding_and_close(
    inverse: bool,
    side: Side,
    collateral: str,
    debit_rate: str,
    expected_root: Fraction,
) -> None:
    p = profile(inverse=inverse, fee="0")
    engine, clock = core(p, collateral=collateral)
    assert (engine.frame, engine.entry_price) == (None, None)
    assert engine.liquidation_result() == (None, None)
    engine.observe(
        frame(
            bids=(("100" if inverse else "99", "10"),),
            asks=(("101" if inverse else "100", "10"),),
        )
    )
    assert engine.liquidation_result() == (None, None)  # Observed but still flat.
    opening = engine.accept(order(p, side=side))
    assert opening.status is OrderStatus.FILLED
    opened_entry = engine.entry_price
    assert opened_entry == 100
    status, price = engine.liquidation_result()
    assert status is not None
    assert status.value == "NONE"
    assert price is None
    assert engine.liquidation_price() is None

    debit = engine.funding("none-to-price", D(debit_rate), utc_ns=clock.now_utc_ns())
    assert debit.amount < 0
    status, boundary = engine.liquidation_result()
    assert status is LiquidationStatus.PRICE
    assert boundary is not None
    assert abs(Fraction(boundary) - expected_root) < Fraction(1, 10**390)
    assert engine.liquidation_price() == boundary
    credit = engine.funding("price-to-none", -D(debit_rate), utc_ns=clock.now_utc_ns())
    assert credit.amount == -debit.amount
    status, price = engine.liquidation_result()
    assert status is not None
    assert status.value == "NONE"
    assert price is None

    opposite = Side.BUY if side is Side.SELL else Side.SELL
    closing = engine.accept(order(p, serial=2, side=opposite, reduce_only=True))
    assert closing.status is OrderStatus.FILLED
    assert engine.quantity == 0
    assert engine.entry_price is None
    assert engine.liquidation_result() == (None, None)
    assert engine.liquidation_price() is None


def test_no_positive_root_with_an_uncovered_entry_tier_remains_unknown() -> None:
    p = profile(fee="0")
    clock = ManualClock(NOW)
    engine = VenueCore(p, clock, wallet=D(1200000), isolated_collateral=D(1100000), leverage=5)
    engine.observe(
        frame(mark="1000", contract="1000", bids=(("999", "1000"),), asks=(("1000", "1000"),))
    )
    first = engine.accept(order(p, quantity="990"))
    assert first.status is OrderStatus.FILLED
    status, price = engine.liquidation_result()
    assert status is not None
    assert status.value == "NONE"
    assert price is None
    clock.advance_ns(1)
    engine.observe(
        frame(
            sequence=2,
            now=clock.now_utc_ns(),
            mark="900",
            contract="900",
            bids=(("899", "1000"),),
            asks=(("900", "1000"),),
        )
    )
    added = engine.accept(order(p, serial=2, quantity="20"))
    assert added.status is OrderStatus.FILLED
    assert engine.quantity == 1010
    assert engine.entry_price is not None
    # Actual fills total1,008,000 at entry, although the current909,000 notional fits a tier.
    assert engine.quantity * engine.entry_price > p.brackets.max_size
    assert engine.quantity * D(900) < p.brackets.max_size
    assert engine.liquidation_result() == (None, None)
    assert engine.liquidation_price() is None


def test_nonzero_cum_cannot_make_an_under_collateralized_position_known_none() -> None:
    base = profile(fee="0")
    table = BracketTable(
        symbol=base.key.symbol,
        venue=base.key.segment,
        source=base.brackets.source,
        basis=base.brackets.basis,
        tiers=(
            BracketTier(
                floor=D(0),
                cap=D(50000),
                maint_margin_ratio=D("0.01"),
                cum=D(50),
                max_leverage=20,
            ),
        ),
        as_of_utc_ns=None,
    )
    p = VenueProfile.model_validate({**dict(base), "brackets": table}, strict=True)
    engine, _ = core(p, collateral="80")
    engine.observe(frame(bids=(("99", "10"),), asks=(("100", "10"),)))
    opened = engine.accept(order(p))
    assert opened.status is OrderStatus.FILLED
    assert engine.entry_price == 100
    assert engine.collateral == 80
    # The schema accepts this supplied cum, but a nonpositive formula candidate alone is
    # not proof that a position with80 collateral against100 entry value can never liquidate.
    assert engine.liquidation_result() == (None, None)
    assert engine.liquidation_price() is None


def test_synthetic_liquidation_cross_executes_at_computed_boundary_and_explicit_fee() -> None:
    engine, clock = core(profile(fee="0"), collateral="11")
    engine.observe(frame())
    entry = engine.accept(order(engine.profile))
    assert entry.status is OrderStatus.FILLED
    boundary = engine.liquidation_price()
    assert boundary is not None
    status, price = engine.liquidation_result()
    assert status is not None
    assert status.value == "PRICE"
    assert price == boundary
    assert abs(Fraction(boundary) - Fraction(90, 1) / Fraction(99, 100)) < Fraction(1, 10**390)
    clock.advance_ns(1)
    engine.observe(
        frame(
            sequence=2,
            now=clock.now_utc_ns(),
            mark="90",
            bids=(("89", "9"),),
            asks=(("91", "9"),),
            contract="90",
        )
    )
    closing = engine.fills[-1]
    assert closing.liquidation
    # Plan979 closes at the computed boundary; mark90 proves the adverse cross.
    assert abs(Fraction(closing.price) - Fraction(1000, 11)) < Fraction(1, 10**390)
    assert closing.quantity == 1
    assert abs(Fraction(closing.commission) - Fraction(25, 22)) < Fraction(1, 10**390)
    assert engine.quantity == 0
    assert closing.order_id.startswith("autoclose-PAPER-")
    # The liquidation cancels only working orders: the filled entry keeps its history.
    assert engine.orders[entry.order_id] == entry
    assert engine.orders[entry.order_id].status is OrderStatus.FILLED


def test_stop_gap_triggers_market_after_latency_never_at_trigger() -> None:
    p = profile(latency_ns=1)
    engine, clock = core(p)
    engine.observe(frame())
    opening = engine.accept(order(p))
    clock.advance_ns(1)
    engine.advance()
    assert engine.orders[opening.order_id].status is OrderStatus.FILLED
    base = order(p, serial=2, side=Side.SELL)
    stop = AlgoRequest(
        scope=base.scope,
        key=base.key,
        dispatch_key=base.dispatch_key,
        envelope=None,
        client_id=base.client_id,
        side=base.side,
        stp=StpMode.NONE,
        resp_type=RespType.RESULT,
        algo_type=AlgoType.STOP_MARKET,
        quantity=None,
        trigger_price=D(98),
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
    conditional = engine.conditional(stop)
    clock.advance_ns(1)
    engine.observe(
        frame(
            sequence=2,
            now=clock.now_utc_ns(),
            mark="95",
            bids=(("94", "10"),),
            asks=(("96", "10"),),
            contract="95",
        )
    )
    triggered = engine.algos[conditional.algo_id]
    assert triggered.status is AlgoStatus.TRIGGERED
    assert triggered.child_order_id is not None
    assert not engine.orders[triggered.child_order_id].fills
    clock.advance_ns(1)
    engine.advance()
    assert engine.orders[triggered.child_order_id].fills[0].price == 94
    assert engine.quantity == 0


def test_ambient_decimal_context_does_not_change_engine_money() -> None:
    outputs = []
    for precision in (6, 28, 80):
        with localcontext() as context:
            context.prec = precision
            engine, _ = core()
            engine.observe(frame())
            filled = engine.accept(order(engine.profile, quantity="1.123"))
            outputs.append((engine.wallet, engine.entry_price, filled.fills))
    assert outputs[0] == outputs[1] == outputs[2]


@pytest.mark.parametrize("quantity", ["1", "2", "3"])
def test_fm11_larger_order_cannot_improve_vwap_and_buy_sell_mirror(quantity: str) -> None:
    averages = []
    for amount in (quantity, str(int(quantity) + 1)):
        engine, _ = core(profile(fee="0"))
        engine.observe(frame(bids=(("99", "2"), ("98", "8")), asks=(("101", "2"), ("102", "8"))))
        buy = engine.accept(order(engine.profile, quantity=amount))
        sell = engine.accept(order(engine.profile, serial=2, quantity=amount, side=Side.SELL))
        buy_average, sell_average = (
            buy.average_price(inverse=False),
            sell.average_price(inverse=False),
        )
        assert buy_average is not None
        assert sell_average is not None
        assert buy_average + sell_average == 200
        averages.append(buy_average)
    assert averages[1] >= averages[0]


@pytest.mark.parametrize(
    ("side", "rate", "expected"),
    [
        (Side.BUY, "0.001", "-0.1"),
        (Side.SELL, "0.001", "0.1"),
        (Side.BUY, "-0.001", "0.1"),
        (Side.SELL, "-0.001", "-0.1"),
    ],
)
def test_signed_funding_pays_and_receives_in_both_directions(
    side: Side, rate: str, expected: str
) -> None:
    engine, _ = core(profile(fee="0"))
    engine.observe(frame())
    engine.accept(order(engine.profile, side=side))
    assert engine.funding("funding-sign", D(rate), utc_ns=NOW).amount == D(expected)


def test_invalid_native_quantity_and_replayed_book_are_refused() -> None:
    engine, _ = core(profile(inverse=True))
    engine.observe(frame())
    with pytest.raises(ValueError, match=r"quantity|integer"):
        engine.accept(order(engine.profile, quantity="1.5"))
    with pytest.raises(ValueError, match="advance"):
        engine.observe(frame())


def test_funding_can_cause_labelled_synthetic_liquidation() -> None:
    engine, _ = core(profile(fee="0"), collateral="11")
    engine.observe(frame())
    engine.accept(order(engine.profile))
    income = engine.funding("funding-cross", D("0.11"), utc_ns=NOW)
    assert income.amount == -11
    assert engine.quantity == 0
    assert engine.fills[-1].liquidation


def test_adl_injection_refuses_off_step_native_quantity_without_accounting_change() -> None:
    engine, _ = core(profile(fee="0"))
    engine.observe(frame())
    engine.accept(order(engine.profile))
    before = engine.quantity, engine.wallet, engine.collateral, tuple(engine.fills)
    with pytest.raises(ValueError, match="step"):
        engine.delever(D("0.0005"), D(99), D(0))
    assert (engine.quantity, engine.wallet, engine.collateral, tuple(engine.fills)) == before


def test_conditional_refuses_profile_without_verified_parameters() -> None:
    p = profile()
    p = p.model_copy(
        update={"capabilities": p.capabilities.model_copy(update={"algo_params_verified": False})}
    )
    engine, _ = core(p)
    engine.observe(frame())
    base = order(p)
    conditional = AlgoRequest(
        scope=base.scope,
        key=base.key,
        dispatch_key=base.dispatch_key,
        envelope=None,
        client_id=base.client_id,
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
    with pytest.raises(ValueError, match="verified"):
        engine.conditional(conditional)
    assert not engine.algos
    assert not engine.orders
    assert engine.quantity == 0


def test_funding_debit_keeps_partial_reduce_only_admissible_above_maintenance() -> None:
    engine, _ = core(profile(fee="0"), collateral="11")
    engine.observe(frame())
    engine.accept(order(engine.profile))
    income = engine.funding("funding-partial-reduction", D("0.07"), utc_ns=NOW)
    assert income.amount == -7
    assert engine.collateral == 4
    assert engine.quantity == 1
    # Exact independent facts: equity4+(100-101)=3 > maintenance100*0.01=1.
    closing = engine.accept(
        order(engine.profile, serial=2, quantity="0.5", side=Side.SELL, reduce_only=True)
    )
    assert closing.status is OrderStatus.FILLED
    assert closing.executed_quantity == D("0.5")
    assert engine.quantity == D("0.5")
    assert engine.collateral == 3
    assert closing.fills[0].realized_pnl == -1
    before = engine.quantity, engine.collateral, engine.wallet, len(engine.fills)
    adding = engine.accept(order(engine.profile, serial=3, quantity="0.1"))
    flipping = engine.accept(order(engine.profile, serial=4, quantity="1", side=Side.SELL))
    assert adding.rejection_code == -2019
    assert flipping.rejection_code == -2019
    assert (engine.quantity, engine.collateral, engine.wallet, len(engine.fills)) == before


@pytest.mark.parametrize("operation", ["close_position", "adl"])
def test_whole_position_and_adl_keep_exact40digit_quantity_under_ambient_context(
    operation: str,
) -> None:
    whole = D("1000000000." + "0" * 29 + "1")
    p = profile(fee="0").model_copy(
        update={
            "quantity_step": D("1e-30"),
            "minimum_quantity": D("1e-30"),
            "maximum_quantity": D("2000000000"),
            "price_tick": D("1e-11"),
        }
    )
    engine, clock = core(p)
    engine.observe(
        frame(
            mark="1e-9",
            contract="1e-9",
            bids=(("0.99e-9", "2000000000"),),
            asks=(("1.01e-9", "2000000000"),),
        )
    )
    engine.accept(order(p, quantity=str(whole)))
    assert engine.quantity == whole
    with localcontext() as context:
        context.prec = 6
        if operation == "adl":
            result = engine.delever(whole, D("0.99e-9"), D(0))
        else:
            base = order(p, serial=2, side=Side.SELL)
            stop = AlgoRequest(
                scope=base.scope,
                key=p.key,
                dispatch_key=base.dispatch_key,
                envelope=None,
                client_id=base.client_id,
                side=Side.SELL,
                stp=StpMode.NONE,
                resp_type=RespType.RESULT,
                algo_type=AlgoType.STOP_MARKET,
                quantity=None,
                trigger_price=D("0.98e-9"),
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
            placed = engine.conditional(stop)
            clock.advance_ns(1)
            engine.observe(
                frame(
                    sequence=2,
                    now=clock.now_utc_ns(),
                    mark="0.95e-9",
                    bids=(("0.94e-9", "2000000000"),),
                    asks=(("0.96e-9", "2000000000"),),
                    contract="0.95e-9",
                )
            )
            child = engine.algos[placed.algo_id].child_order_id
            assert child is not None
            result = engine.orders[child]
        assert result.request.quantity == whole
        assert result.executed_quantity == whole
        assert engine.quantity == 0


def _bankruptcy_core() -> tuple[VenueCore, str, str]:
    p = profile(fee="0")
    engine = VenueCore(p, ManualClock(NOW), wallet=D(11), isolated_collateral=D(11), leverage=10)
    engine.observe(frame())
    engine.accept(order(p, side=Side.SELL))
    resting = engine.accept(order(p, serial=2, price="98", tif=TimeInForce.GTC, reduce_only=True))
    base = order(p, serial=3)
    protective = engine.conditional(
        AlgoRequest(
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
    )
    return engine, resting.order_id, protective.algo_id


def _funding_core_state(engine: VenueCore) -> tuple[object, ...]:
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
    )


def test_funding_bankruptcy_uses_observed_mark_preserves_debt_and_cancels_both_stores() -> None:
    engine, resting, protective = _bankruptcy_core()
    assert engine.quantity == -1
    entry = next(iter(engine.orders.values()))
    assert entry.status is OrderStatus.FILLED
    income = engine.funding("synthetic-bankruptcy", D(-2), utc_ns=NOW)
    closing = engine.fills[-1]
    assert income.amount == -200
    assert income.income_type == "FUNDING_FEE"
    assert closing.price == 100
    assert closing.quantity == 1
    assert closing.realized_pnl == -1
    assert closing.commission == D("1.25")
    assert closing.liquidation
    assert closing.liquidation_reason == "SYNTHETIC_FUNDING_BANKRUPTCY"
    assert closing.liquidation_price_source == "INJECTED_OBSERVED_MARK"
    assert closing.calibration == "UNCALIBRATED"
    assert closing.order_id.startswith("autoclose-PAPER-funding-bankruptcy-UNCALIBRATED-")
    assert engine.wallet == D("-191.25")
    assert engine.collateral == D("-191.25")
    assert engine.quantity == 0
    assert engine.entry_price is None
    assert engine.orders[resting].status is OrderStatus.CANCELED
    assert engine.algos[protective].status is AlgoStatus.CANCELED
    assert engine.orders[entry.order_id] == entry
    assert engine.orders[entry.order_id].status is OrderStatus.FILLED
    assert len(engine.income) == 1
    before = _funding_core_state(engine)
    with pytest.raises(ValueError, match="twice"):
        engine.funding("synthetic-bankruptcy", D(-2), utc_ns=NOW)
    assert _funding_core_state(engine) == before


def test_funding_fill_record_failure_restores_full_core_and_same_id_can_retry(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    engine, _, _ = _bankruptcy_core()
    before = _funding_core_state(engine)

    def unavailable(*_args: object, **_kwargs: object) -> Never:
        raise RuntimeError("native fill record unavailable")

    with monkeypatch.context() as patch:
        patch.setattr("trader_domain.venue_core.CoreFill", unavailable)
        with pytest.raises(RuntimeError, match="native fill record unavailable"):
            engine.funding("retry-same-funding", D(-2), utc_ns=NOW)
    assert _funding_core_state(engine) == before
    assert engine.funding("retry-same-funding", D(-2), utc_ns=NOW).amount == -200
    assert engine.quantity == 0
    assert len(engine.income) == 1


def test_residual_cash_debt_does_not_block_safe_partial_reduction_or_admit_new_risk() -> None:
    p = profile(fee="0")
    clock = ManualClock(NOW)
    engine = VenueCore(p, clock, wallet=D(10), isolated_collateral=D(10), leverage=10)
    engine.observe(frame(asks=(("100", "100"),)))
    engine.accept(order(p))
    assert engine.entry_price == 100
    clock.advance_ns(1)
    engine.observe(
        frame(
            sequence=2,
            now=clock.now_utc_ns(),
            mark="200",
            contract="200",
            bids=(("199", "100"),),
            asks=(("201", "100"),),
        )
    )
    assert engine.funding("covered-cash-debt", D("0.1"), utc_ns=clock.now_utc_ns()).amount == -20
    assert engine.quantity == 1
    assert engine.wallet == -10
    assert engine.collateral == -10
    closing = engine.accept(order(p, serial=2, quantity="0.1", side=Side.SELL, reduce_only=True))
    assert closing.status is OrderStatus.FILLED
    assert closing.executed_quantity == D("0.1")
    assert closing.fills[0].price == 199
    assert closing.fills[0].realized_pnl == D("9.9")
    assert engine.quantity == D("0.9")
    assert engine.entry_price == 100
    assert engine.wallet == D("-0.1")
    assert engine.collateral == D("-0.1")
    # Independent exact native-fact oracle at mark200: before90-2=88;
    # after(-0.1+0.9*(200-100)) -0.9*200*1%=88.1, debt not clamped.
    equity = Fraction(engine.collateral) + Fraction(engine.quantity) * (200 - 100)
    maintenance = Fraction(engine.quantity) * 200 / 100
    assert equity == Fraction(899, 10)
    assert maintenance == Fraction(9, 5)
    assert equity - maintenance == Fraction(881, 10)
    assert equity - maintenance > 88
    before = (
        engine.quantity,
        engine.entry_price,
        engine.wallet,
        engine.collateral,
        tuple(engine.fills),
        tuple(engine.income),
    )
    increasing = engine.accept(order(p, serial=3, quantity="0.1"))
    flipping = engine.accept(order(p, serial=4, quantity="10", side=Side.SELL))
    assert increasing.rejection_code == -2019
    assert flipping.rejection_code == -2019
    assert (
        engine.quantity,
        engine.entry_price,
        engine.wallet,
        engine.collateral,
        tuple(engine.fills),
        tuple(engine.income),
    ) == before


@pytest.mark.parametrize("inverse", [False, True])
def test_funding_owned_time_survives_native_snapshot_and_restore(inverse: bool) -> None:
    engine, clock = core(profile(inverse=inverse))
    engine.observe(frame())
    assert engine.accept(order(engine.profile)).executed_quantity == 1
    previous = engine.export_state()
    clock.advance_ns(1)
    income = engine.funding("PUBLIC-ADVANCED-FUNDING", D(".001"), utc_ns=clock.now_utc_ns())
    assert income.amount == D("-.001" if inverse else "-.1")
    current = engine.export_state()
    assert current.last_time_ns == income.utc_ns == previous.last_time_ns + 1
    assert current.frame == previous.frame
    restored = VenueCore.restore_snapshot(
        current,
        clock,
        initial_wallet=D("100000"),
        initial_collateral=D("10000"),
        initial_leverage=10,
    )
    assert restored.export_state() == current


def test_funding_time_rolls_back_with_all_native_state_and_same_id_can_retry() -> None:
    engine, clock = core()
    engine.observe(frame())
    assert engine.accept(order(engine.profile)).executed_quantity == 1
    previous = engine.export_state()
    clock.advance_ns(1)

    def publish_then_fail() -> None:
        with engine.funding_transaction():
            engine.funding("PUBLIC-TIME-ROLLBACK", D(".001"), utc_ns=clock.now_utc_ns())
            assert engine.export_state().last_time_ns == clock.now_utc_ns()
            raise RuntimeError("PUBLIC-AFTER-FUNDING-FAILURE")

    with pytest.raises(RuntimeError, match="PUBLIC-AFTER-FUNDING-FAILURE"):
        publish_then_fail()
    assert engine.export_state() == previous
    income = engine.funding("PUBLIC-TIME-ROLLBACK", D(".001"), utc_ns=clock.now_utc_ns())
    assert income.amount == D("-.1")
    assert engine.export_state().last_time_ns == income.utc_ns


def test_funding_regressed_owned_clock_refuses_before_any_native_money_change() -> None:
    engine, clock = core()
    engine.observe(frame())
    assert engine.accept(order(engine.profile)).executed_quantity == 1
    previous = engine.export_state()
    clock.step_utc_ns(-1)
    with pytest.raises(ValueError, match="synthetic exchange time cannot move backwards"):
        engine.funding("PUBLIC-BACKWARDS-FUNDING", D(".001"), utc_ns=clock.now_utc_ns())
    clock.step_utc_ns(1)
    assert engine.export_state() == previous


def _conditional(  # noqa: PLR0913 - one explicit field per conditional parameter
    p: VenueProfile,
    serial: int,
    *,
    side: Side,
    algo_type: AlgoType,
    trigger: str | None = None,
    quantity: str | None = None,
    reduce_only: bool = False,
    price_protect: bool = False,
    callback: str | None = None,
    activation: str | None = None,
    cid: str | None = None,
) -> AlgoRequest:
    base = order(p, serial=serial)
    return AlgoRequest(
        scope=base.scope,
        key=p.key,
        dispatch_key=base.dispatch_key,
        envelope=None,
        client_id=base.client_id if cid is None else cid,
        side=side,
        stp=StpMode.NONE,
        resp_type=RespType.RESULT,
        algo_type=algo_type,
        quantity=None if quantity is None else D(quantity),
        trigger_price=None if trigger is None else D(trigger),
        limit_price=None,
        tif=None,
        good_till_date_ms=None,
        working_type=WorkingType.MARK_PRICE,
        reduce_only=reduce_only,
        close_position=quantity is None,
        price_protect=price_protect,
        callback_rate=None if callback is None else D(callback),
        activation_price=None if activation is None else D(activation),
    )


def _mark(engine: VenueCore, clock: ManualClock, mark: str, *, contract: str | None = None) -> None:
    """One later book whose touch sits one unit either side of ``mark``."""
    assert engine.frame is not None
    clock.advance_ns(1)
    engine.observe(
        frame(
            sequence=engine.frame.sequence + 1,
            now=clock.now_utc_ns(),
            mark=mark,
            contract=mark if contract is None else contract,
            bids=((str(D(mark) - 1), "10"),),
            asks=((str(D(mark) + 1), "10"),),
        )
    )


def _scoped(p: VenueProfile, book: RiskBook) -> tuple[VenueProfile, VenueScope]:
    scope = VenueScope(
        book=book,
        venue_id=p.capabilities.scope.venue_id,
        segment=p.capabilities.scope.segment,
    )
    caps = p.capabilities.model_copy(update={"scope": scope})
    return p.model_copy(update={"capabilities": caps}), scope


def test_triggered_stop_child_is_reduce_only_and_never_flips() -> None:
    engine, clock = core(profile(fee="0"))
    engine.observe(frame())
    engine.accept(order(engine.profile))
    assert engine.quantity == 1
    placed = engine.conditional(
        _conditional(
            engine.profile,
            2,
            side=Side.SELL,
            algo_type=AlgoType.STOP_MARKET,
            trigger="95",
            quantity="2",
            reduce_only=True,
        )
    )
    _mark(engine, clock, "94")
    triggered = engine.algos[placed.algo_id]
    assert triggered.status is AlgoStatus.TRIGGERED
    assert triggered.child_order_id is not None
    child = engine.orders[triggered.child_order_id]
    # Section 8: a stop triggers a reduce-only MARKET walk; quantity 2 against long 1.
    assert child.request.reduce_only
    assert child.request.order_type is OrderKind.MARKET
    assert child.request.quantity == 2
    assert child.executed_quantity == 1
    assert [(fill.quantity, fill.price) for fill in child.fills] == [(D(1), D(93))]
    assert child.status is OrderStatus.EXPIRED
    assert engine.quantity == 0


@pytest.mark.parametrize(
    ("side", "activation", "marks", "fires_at"),
    [
        # SELL trail, callback 1%: extreme is the MAX; 105 x 0.99 = 103.95 is the trigger.
        (Side.SELL, None, ("100", "105", "103.96", "103.95"), 3),
        # Activation 104: nothing tracks or triggers below it (a fall to 98 is ignored).
        (Side.SELL, "104", ("100", "103", "98", "105", "104", "103.95"), 5),
        # BUY trail: extreme is the MIN; 95 x 1.01 = 95.95 is the trigger.
        (Side.BUY, None, ("100", "95", "95.94", "95.95"), 3),
        # Activation 96: active only at or below it (a rise to 102 is ignored).
        (Side.BUY, "96", ("100", "99", "102", "95", "95.95"), 4),
    ],
)
def test_trailing_stop_tracks_extreme_and_triggers_on_callback(
    side: Side, activation: str | None, marks: tuple[str, ...], fires_at: int
) -> None:
    engine, clock = core(profile(fee="0"))
    engine.observe(frame())
    entry_side = Side.SELL if side is Side.BUY else Side.BUY
    engine.accept(order(engine.profile, side=entry_side))
    placed = engine.conditional(
        _conditional(
            engine.profile,
            2,
            side=side,
            algo_type=AlgoType.TRAILING_STOP_MARKET,
            quantity="1",
            reduce_only=True,
            callback="1",
            activation=activation,
        )
    )
    tracked = [
        D(mark)
        for mark in marks[: fires_at + 1]
        if activation is None
        or (D(mark) >= D(activation) if side is Side.SELL else D(mark) <= D(activation))
    ]
    extreme = max(tracked) if side is Side.SELL else min(tracked)
    for index, mark in enumerate(marks):
        _mark(engine, clock, mark)
        row = engine.algos[placed.algo_id]
        if index < fires_at:
            assert row.status is AlgoStatus.NEW, mark
            assert abs(engine.quantity) == 1
        else:
            assert row.status is AlgoStatus.TRIGGERED, mark
    row = engine.algos[placed.algo_id]
    assert row.activated
    assert row.extreme == extreme
    assert engine.quantity == 0
    # Literal callback oracle: the firing mark is exactly the extreme moved by 1%.
    limit = Fraction(extreme) * (Fraction(99, 100) if side is Side.SELL else Fraction(101, 100))
    assert Fraction(D(marks[fires_at])) == limit


def test_trailing_stop_is_inactive_and_untracked_before_its_activation_price() -> None:
    engine, clock = core(profile(fee="0"))
    engine.observe(frame())
    engine.accept(order(engine.profile))
    placed = engine.conditional(
        _conditional(
            engine.profile,
            2,
            side=Side.SELL,
            algo_type=AlgoType.TRAILING_STOP_MARKET,
            quantity="1",
            reduce_only=True,
            callback="1",
            activation="104",
        )
    )
    for mark in ("100", "90"):
        _mark(engine, clock, mark)
        row = engine.algos[placed.algo_id]
        assert row.status is AlgoStatus.NEW
        assert not row.activated
        assert row.extreme is None
    assert engine.quantity == 1


@pytest.mark.parametrize(
    ("contract", "suppressed"),
    [
        ("101", True),  # |95-101|/101 = 6/101 > 1/20: suppressed
        ("100", False),  # |95-100|/100 = 1/20, not above trigger_protect: triggers
        ("98", False),  # |95-98|/98 = 3/98 < 1/20: triggers
    ],
)
def test_price_protect_suppresses_trigger_beyond_trigger_protect(
    contract: str, suppressed: bool
) -> None:
    engine, clock = core(profile(fee="0"))
    assert engine.profile.trigger_protect == D("0.05")
    engine.observe(frame())
    engine.accept(order(engine.profile))
    placed = engine.conditional(
        _conditional(
            engine.profile,
            2,
            side=Side.SELL,
            algo_type=AlgoType.STOP_MARKET,
            trigger="95",
            price_protect=True,
        )
    )
    gap = abs(Fraction(95) - Fraction(D(contract))) / Fraction(D(contract))
    assert (gap > Fraction(1, 20)) is suppressed
    _mark(engine, clock, "95", contract=contract)
    row = engine.algos[placed.algo_id]
    if suppressed:
        assert row.status is AlgoStatus.NEW
        assert row.child_order_id is None
        assert engine.quantity == 1
        # The same mark triggers once the contract price is back inside the bound.
        _mark(engine, clock, "95", contract="96")
        row = engine.algos[placed.algo_id]
    assert row.status is AlgoStatus.TRIGGERED
    assert engine.quantity == 0


def test_cancel_never_rewrites_a_terminal_order() -> None:
    engine, _ = core()
    engine.observe(frame(asks=(("101", "1"),)))
    filled = engine.accept(order(engine.profile))
    expired = engine.accept(
        order(engine.profile, serial=2, quantity="2", price="101", tif=TimeInForce.IOC)
    )
    rejected = engine.accept(order(engine.profile, serial=3, price="101", tif=TimeInForce.GTX))
    assert (filled.status, expired.status, rejected.status) == (
        OrderStatus.FILLED,
        OrderStatus.EXPIRED,
        OrderStatus.REJECTED,
    )
    before = dict(engine.orders)
    for row in (filled, expired, rejected):
        assert engine.cancel(row.order_id) == row
    assert engine.orders == before


def test_bracket_tier_max_leverage_refuses_increase_into_lower_leverage_tier() -> None:
    engine, _ = core(collateral="40000")
    assert engine.leverage == 10
    engine.observe(
        frame(mark="1000", contract="1000", bids=(("999", "400"),), asks=(("1001", "400"),))
    )
    before = engine.quantity, engine.wallet, engine.collateral, engine.entry_price
    # 300 x 1001 = 300,300 lies in the synthetic 250,000-1,000,000 tier (5x). Its margin at
    # 10x, 30,030, is inside the 40,000 collateral: only the tier's leverage cap refuses it.
    assert Fraction(300 * 1001, 10) < 40_000
    refused = engine.accept(order(engine.profile, quantity="300"))
    assert refused.status is OrderStatus.REJECTED
    assert refused.rejection_code == -2019
    assert not refused.fills
    assert (engine.quantity, engine.wallet, engine.collateral, engine.entry_price) == before
    assert not engine.fills
    # 40 x 1001 = 40,040 stays in the first tier (20x): the same leverage is admitted.
    admitted = engine.accept(order(engine.profile, serial=2, quantity="40"))
    assert admitted.status is OrderStatus.FILLED
    assert engine.quantity == 40


@pytest.mark.parametrize("inverse", [False, True])
def test_flip_realizes_closed_part_and_resets_entry_to_fill_price(inverse: bool) -> None:
    p = profile(inverse=inverse, fee="0")
    engine, _ = core(p)
    engine.observe(frame(bids=(("99", "10"),), asks=(("101", "10"),)))
    engine.accept(order(p))
    assert engine.quantity == 1
    assert engine.entry_price == 101
    flip = engine.accept(order(p, serial=2, quantity="3", side=Side.SELL))
    assert flip.status is OrderStatus.FILLED
    assert [(fill.quantity, fill.price) for fill in flip.fills] == [(D(3), D(99))]
    assert engine.quantity == -2
    # The new side opens at the flip's own fill price, never the closed side's entry.
    assert engine.entry_price == 99
    realized = Fraction(flip.fills[0].realized_pnl)
    if inverse:
        # Only the closed contract realizes: 1 x 100 x (1/101 - 1/99) coin.
        expected = Fraction(100) * (Fraction(1, 101) - Fraction(1, 99))
        assert abs(realized - expected) < Fraction(1, 10**390)
    else:
        assert realized == -2
        assert engine.wallet == 100000 - 2
        assert engine.collateral == 10000 - 2


def _paper_order(p: VenueProfile, scope: VenueScope) -> OrderRequest:
    dispatch = DispatchKey("ti_" + "0" * 25 + "1", DispatchPurpose.PRIMARY, 0, 0)
    return OrderRequest(
        scope=scope,
        key=p.key,
        dispatch_key=dispatch,
        envelope=None,
        client_id=client_id(dispatch, ClientIdRole.ENT, BookLetter.PAPER, p.key.segment, 0),
        side=Side.BUY,
        stp=StpMode.NONE,
        resp_type=RespType.RESULT,
        order_type=OrderKind.MARKET,
        quantity=D(1),
        price=None,
        tif=None,
        good_till_date_ms=None,
        reduce_only=False,
    )


def test_adl_injection_refused_outside_virtual_books() -> None:
    p, scope = _scoped(profile(fee="0"), RiskBook.PAPER)
    engine = VenueCore(
        p, ManualClock(NOW), wallet=D(100000), isolated_collateral=D(10000), leverage=10
    )
    engine.observe(frame())
    engine.accept(_paper_order(p, scope))
    assert engine.quantity == 1
    before = (
        engine.quantity,
        engine.entry_price,
        engine.wallet,
        engine.collateral,
        tuple(engine.fills),
        tuple(engine.orders.items()),
    )
    # Section 8: "ADL: not modelled in PAPER (documented); injected in SIM."
    with pytest.raises(ValueError, match="ADL injection belongs only"):
        engine.delever(D(1), D(99), D(0))
    assert (
        engine.quantity,
        engine.entry_price,
        engine.wallet,
        engine.collateral,
        tuple(engine.fills),
        tuple(engine.orders.items()),
    ) == before


@pytest.mark.parametrize("book", list(RiskBook))
def test_venue_core_refuses_live_book(book: RiskBook) -> None:
    p, _ = _scoped(profile(), book)
    if book is RiskBook.LIVE:
        with pytest.raises(ValueError, match="never operates a LIVE book"):
            VenueCore(
                p, ManualClock(NOW), wallet=D(100000), isolated_collateral=D(10000), leverage=10
            )
        return
    engine = VenueCore(
        p, ManualClock(NOW), wallet=D(100000), isolated_collateral=D(10000), leverage=10
    )
    assert engine.profile.capabilities.scope.book is book
    assert book in {RiskBook.SIMULATION, RiskBook.BACKTEST, RiskBook.PAPER}


def test_mark_rally_above_last_bracket_cap_measures_last_tier_and_applies_frame() -> None:
    p = profile(fee="0")
    clock = ManualClock(NOW)
    engine = VenueCore(p, clock, wallet=D(200000), isolated_collateral=D(200000), leverage=5)
    engine.observe(
        frame(mark="1000", contract="1000", bids=(("999", "1000"),), asks=(("1000", "1000"),))
    )
    engine.accept(order(p, quantity="990"))
    # A legal 5x position: 990 x 1000 = 990,000, inside the last cap of 1,000,000.
    assert (engine.quantity, engine.entry_price) == (D(990), D(1000))
    placed = engine.conditional(
        _conditional(p, 2, side=Side.SELL, algo_type=AlgoType.TAKE_PROFIT_MARKET, trigger="1010")
    )
    # At mark 1011 the notional 1,000,890 passes the last cap: the last tier measures it,
    # as P4 liquidation_price does: 1,000,890 x 5% - 8,000 = 42,044.5.
    assert engine.maintenance(D(1011)) == D("42044.5")
    clock.advance_ns(1)
    engine.observe(
        frame(
            sequence=2,
            now=clock.now_utc_ns(),
            mark="1011",
            contract="1011",
            bids=(("1010", "1000"),),
            asks=(("1012", "1000"),),
        )
    )
    assert engine.frame is not None
    assert engine.frame.sequence == 2
    triggered = engine.algos[placed.algo_id]
    assert triggered.status is AlgoStatus.TRIGGERED
    assert engine.quantity == 0
    closing = engine.fills[-1]
    assert (closing.quantity, closing.price, closing.realized_pnl) == (D(990), D(1010), D(9900))


@pytest.mark.parametrize("reusable", [False, True])
def test_trigger_child_with_used_client_id_rejects_algo_and_still_applies_frame(
    reusable: bool,
) -> None:
    p = profile(fee="0")
    clock = ManualClock(NOW)
    engine = VenueCore(
        p,
        clock,
        wallet=D(100000),
        isolated_collateral=D(10000),
        leverage=10,
        closed_client_id_reusable=reusable,
    )
    engine.observe(frame())
    entry = engine.accept(order(p))
    placed = engine.conditional(
        _conditional(
            p,
            2,
            side=Side.SELL,
            algo_type=AlgoType.STOP_MARKET,
            trigger="95",
            cid=entry.request.client_id,
        )
    )
    _mark(engine, clock, "94")
    assert engine.frame is not None
    assert engine.frame.sequence == 2
    row = engine.algos[placed.algo_id]
    assert engine.orders[entry.order_id] == entry
    if reusable:
        # A terminal order's id may be sent again: the child executes.
        assert row.status is AlgoStatus.TRIGGERED
        assert row.child_order_id not in {None, entry.order_id}
        assert engine.quantity == 0
    else:
        # FakeBinance _activate: a refused child leaves the conditional REJECTED.
        assert row.status is AlgoStatus.REJECTED
        assert row.child_order_id is None
        assert engine.quantity == 1
        assert len(engine.orders) == 1


def test_frame_without_a_synthetic_liquidation_boundary_is_refused_whole() -> None:
    p = profile(fee="0")
    clock = ManualClock(NOW)
    engine = VenueCore(p, clock, wallet=D(200000), isolated_collateral=D(200000), leverage=5)
    engine.observe(
        frame(mark="1000", contract="1000", bids=(("1000", "1000"),), asks=(("1001", "1000"),))
    )
    engine.accept(order(p, quantity="990", side=Side.SELL))
    assert (engine.quantity, engine.entry_price) == (D(-990), D(1000))
    assert engine.liquidation_result() == (None, None)
    assert engine.liquidation_price() is None
    resting = engine.accept(
        order(p, serial=2, quantity="990", price="900", tif=TimeInForce.GTC, reduce_only=True)
    )
    placed = engine.conditional(
        _conditional(p, 3, side=Side.BUY, algo_type=AlgoType.STOP_MARKET, trigger="1100")
    )

    def state() -> tuple[object, ...]:
        return (
            engine.frame,
            tuple(engine._budget.items()),
            tuple(engine.orders.items()),
            tuple(engine.algos.items()),
            tuple(engine.fills),
            engine.quantity,
            engine.wallet,
            engine.collateral,
            engine._serial,
            engine._last_time,
        )

    before = state()
    # Mark 1153: equity 200,000 - 990 x 153 = 48,530 is below the last-tier maintenance
    # 990 x 1153 x 5% - 8,000 = 49,073.5, and the last tier's own root 1,198,000 / 1,039.5
    # lies beyond its cap: P4 liquidation_price fails here as well (CALC_FAILURE).
    assert Fraction(200000 - 990 * 153) < Fraction(990 * 1153 * 5, 100) - 8000
    assert 990 * Fraction(11980000, 10395) >= 1_000_000
    clock.advance_ns(1)
    with pytest.raises(ValueError, match="no positive liquidation boundary"):
        engine.observe(
            frame(
                sequence=2,
                now=clock.now_utc_ns(),
                mark="1153",
                contract="1153",
                bids=(("1152", "1000"),),
                asks=(("1154", "1000"),),
            )
        )
    assert state() == before
    assert engine.orders[resting.order_id].status is OrderStatus.NEW
    assert engine.algos[placed.algo_id].status is AlgoStatus.NEW
    # The refused frame consumed nothing: the same sequence applies with a covered mark.
    engine.observe(
        frame(
            sequence=2,
            now=clock.now_utc_ns(),
            mark="1100",
            contract="1100",
            bids=(("1099", "1000"),),
            asks=(("1101", "1000"),),
        )
    )
    assert engine.algos[placed.algo_id].status is AlgoStatus.TRIGGERED
    assert engine.quantity == 0


def _market_profile(
    original: VenueProfile, *, minimum: str, maximum: str, step: str
) -> VenueProfile:
    fields = {name: getattr(original, name) for name in VenueProfile.model_fields}
    fields.update(
        market_minimum_quantity=D(minimum),
        market_maximum_quantity=D(maximum),
        market_quantity_step=D(step),
    )
    return VenueProfile.model_validate(fields, strict=True)


def test_market_quantity_bound_does_not_clamp_a_valid_limit_order() -> None:
    supplied = _market_profile(profile(), minimum="0.001", maximum="120", step="0.001")
    engine, _ = core(supplied)
    engine.observe(frame(asks=(("101", "200"),)))
    quantity = D(121)
    assert supplied.minimum_quantity <= quantity <= supplied.maximum_quantity
    assert quantity % supplied.quantity_step == 0
    limit = engine.accept(order(supplied, quantity="121", price="98", tif=TimeInForce.GTC))
    assert limit.status is OrderStatus.NEW
    assert limit.request.quantity == quantity
    assert not limit.fills
    before = dict(engine.orders), engine.wallet, engine.collateral, engine.quantity
    with pytest.raises(ValueError, match=r"^quantity violates the explicit native filters$"):
        engine.accept(order(supplied, serial=2, quantity="121"))
    assert (dict(engine.orders), engine.wallet, engine.collateral, engine.quantity) == before


def test_market_quantity_inclusive_upper_boundary_uses_the_original_fill_model() -> None:
    supplied = _market_profile(profile(), minimum="0.001", maximum="120", step="0.001")
    engine, _ = core(supplied)
    engine.observe(frame(asks=(("101", "200"),)))
    result = engine.accept(order(supplied, quantity="120"))
    assert result.status is OrderStatus.FILLED
    assert result.executed_quantity == D(120)
    assert result.request.quantity == D(120)
    assert engine.quantity == D(120)


@pytest.mark.parametrize("quantity", ["1", "2.25"])
def test_market_minimum_and_step_refuse_before_any_order_or_money_effect(quantity: str) -> None:
    supplied = _market_profile(profile(), minimum="2", maximum="120", step="0.5")
    value = D(quantity)
    assert supplied.minimum_quantity <= value <= supplied.maximum_quantity
    assert value % supplied.quantity_step == 0
    engine, _ = core(supplied)
    engine.observe(frame())
    before = dict(engine.orders), engine.wallet, engine.collateral, engine.quantity
    with pytest.raises(ValueError, match=r"^quantity violates the explicit native filters$"):
        engine.accept(order(supplied, quantity=quantity))
    assert (dict(engine.orders), engine.wallet, engine.collateral, engine.quantity) == before


@pytest.mark.parametrize("quantity", ["0.5", "1001"])
def test_market_filters_do_not_remove_the_original_general_lot_rules(quantity: str) -> None:
    original = profile()
    fields = {name: getattr(original, name) for name in VenueProfile.model_fields}
    fields.update(quantity_step=D(1), minimum_quantity=D(1))
    supplied = _market_profile(
        VenueProfile.model_validate(fields, strict=True), minimum="0.1", maximum="2000", step="0.1"
    )
    value = D(quantity)
    assert supplied.market_minimum_quantity is not None
    assert supplied.market_maximum_quantity is not None
    assert supplied.market_quantity_step is not None
    assert supplied.market_minimum_quantity <= value <= supplied.market_maximum_quantity
    assert value % supplied.market_quantity_step == 0
    engine, _ = core(supplied)
    engine.observe(frame())
    with pytest.raises(ValueError, match=r"^quantity violates the explicit native filters$"):
        engine.accept(order(supplied, quantity=quantity))
    assert engine.orders == {}
    assert engine.quantity == 0


@pytest.mark.parametrize("conditional", [False, True])
def test_cancel_with_stale_frame_roundtrips_without_running_ready_work(
    *, conditional: bool
) -> None:
    p = profile(latency_ns=2_000_000)
    engine, clock = core(p)
    engine.observe(frame())
    target = engine.accept(order(p, price="98", tif=TimeInForce.GTC))
    target_algo = engine.conditional(
        _conditional(
            p, 2, side=Side.BUY, algo_type=AlgoType.STOP_MARKET, trigger="110", quantity="1"
        )
    )
    ready = engine.accept(order(p, serial=3))
    trigger = engine.conditional(
        _conditional(
            p, 4, side=Side.BUY, algo_type=AlgoType.STOP_MARKET, trigger="95", quantity="1"
        )
    )
    before = engine.export_state()
    assert target.status is ready.status is OrderStatus.NEW
    assert target_algo.status is trigger.status is AlgoStatus.NEW
    clock.advance_ns(p.latency_ns + 1)
    now = clock.now_utc_ns()
    assert ready.ready_ns < now
    assert before.frame is not None
    assert before.frame.mark_price > D(95)
    assert before.frame.utc_ns < now
    if conditional:
        canceled_algo = engine.cancel_conditional(target_algo.algo_id)
        assert canceled_algo == replace(target_algo, status=AlgoStatus.CANCELED, updated_ns=now)
        assert engine.algos[target_algo.algo_id] == canceled_algo
    else:
        canceled = engine.cancel(target.order_id)
        assert canceled == replace(target, status=OrderStatus.CANCELED, updated_ns=now)
        assert engine.orders[target.order_id] == canceled
    current = engine.export_state()
    assert current.last_time_ns == now
    assert current.frame == before.frame
    assert engine.orders[ready.order_id] == ready
    assert engine.algos[trigger.algo_id] == trigger
    assert trigger.child_order_id is None
    assert engine.quantity == 0
    assert not current.fills
    assert not current.income
    if conditional:
        assert current.orders == before.orders
        assert current.algos[1:] == before.algos[1:]
    else:
        assert current.algos == before.algos
        assert current.orders[1:] == before.orders[1:]
    # Only the real canceled row and canonical operation instant changed. This
    # also preserves budget, cash/collateral, funding IDs and native allocation.
    assert (
        replace(current, orders=before.orders, algos=before.algos, last_time_ns=before.last_time_ns)
        == before
    )
    restored = VenueCore.restore_snapshot(
        current, clock, initial_wallet=D(100000), initial_collateral=D(10000), initial_leverage=10
    )
    assert restored.export_state() == current


@pytest.mark.parametrize("conditional", [False, True])
def test_cancel_refuses_clock_rewind_without_changing_any_state(*, conditional: bool) -> None:
    engine, clock = core()
    engine.observe(frame())
    target = engine.accept(order(engine.profile, price="98", tif=TimeInForce.GTC))
    target_algo = engine.conditional(
        _conditional(
            engine.profile,
            2,
            side=Side.BUY,
            algo_type=AlgoType.STOP_MARKET,
            trigger="110",
            quantity="1",
        )
    )
    before = engine.export_state()
    clock.step_utc_ns(-1)
    if conditional:
        with pytest.raises(ValueError, match="synthetic exchange time cannot move backwards"):
            engine.cancel_conditional(target_algo.algo_id)
    else:
        with pytest.raises(ValueError, match="synthetic exchange time cannot move backwards"):
            engine.cancel(target.order_id)
    assert engine.export_state() == before
