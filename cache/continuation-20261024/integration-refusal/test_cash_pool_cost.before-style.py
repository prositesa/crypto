"""Independent native-unit pool-cost oracles for the existing R7 calculation.

Expected values use exact Fractions and explicit 1e-8 ceilings, not the production
cost-to-open, assumed-price, candidate or new accessor as an expected-value helper.
"""

import math
from decimal import ROUND_DOWN, ROUND_UP, Decimal, Inexact, Rounded, localcontext
from fractions import Fraction

import pytest

from tests.unit.risk.book_support import book_inputs, make_terms
from tests.unit.risk.input_support import (
    NOW_UTC_NS,
    make_bybit_spec,
    make_coin_m_spec,
    make_mark,
    make_market,
    make_okx_spec,
    make_spec,
)
from trader_domain import risk_book
from trader_domain.contract_family import ContractVenue, QuantityUnit
from trader_domain.exchange_models import PositionDirection
from trader_domain.risk_book import BookError, pool_cost_per_unit_usd
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_inputs import InstrumentRiskSpec, MarketFacts, RiskInputs
from trader_domain.risk_intent import OrderKind
from trader_domain.venues import MarginModel


def _spec(row: str) -> InstrumentRiskSpec:
    if row == "usdm":
        return make_spec()
    if row == "coinm":
        return make_coin_m_spec()
    if row == "bybit":
        return make_bybit_spec()
    if row == "okx":
        return make_okx_spec()
    raise AssertionError(row)


def _ceil8(value: Fraction) -> Fraction:
    return Fraction(math.ceil(value * 100_000_000), 100_000_000)


def _oracle(  # noqa: PLR0913, PLR0917 - explicit independent source operands
    row: str,
    spec: InstrumentRiskSpec,
    side: PositionDirection,
    kind: OrderKind,
    entry: Decimal,
    mark: Decimal,
    last: Decimal,
    index: Decimal,
    taker: Decimal,
) -> Fraction:
    p, m, last_p, fee = (
        Fraction(entry),
        Fraction(mark),
        Fraction(last),
        max(Fraction(0), Fraction(taker)),
    )
    if row in {"bybit", "okx"}:
        scale = Fraction(1)
        if row == "okx":
            assert spec.contract_value is not None
            scale = Fraction(spec.contract_value)
        return _ceil8(p * scale * (1 + fee))
    sign = 1 if side is PositionDirection.LONG else -1
    if kind is OrderKind.MARKET:
        assumed = last_p * Fraction(10015, 10000)
        filled = assumed
    else:
        assumed = (
            p if side is PositionDirection.LONG else max(last_p * Fraction(10015, 10000), m, p)
        )
        filled = p
    if row == "coinm":
        assert spec.quantity_unit is QuantityUnit.CONTRACT_INVERSE
        assert spec.contract_size is not None
        face = Fraction(spec.contract_size)
        native_margin = face / min(assumed, m)
        native_loss = face * max(Fraction(0), -sign * (1 / filled - 1 / m))
        return _ceil8(_ceil8(native_margin + native_loss) * Fraction(index) + fee * face)
    native_loss = max(Fraction(0), -sign * (m - filled))
    return _ceil8(_ceil8(assumed + native_loss) + fee * assumed)


@pytest.mark.parametrize("row", ["usdm", "coinm", "bybit", "okx"])
@pytest.mark.parametrize("side", [PositionDirection.LONG, PositionDirection.SHORT])
@pytest.mark.parametrize("kind", [OrderKind.MARKET, OrderKind.LIMIT])
@pytest.mark.parametrize("entry", [Decimal(90), Decimal(110)])
def test_native_one_unit_cost_matches_independent_fraction_oracle(
    row: str, side: PositionDirection, kind: OrderKind, entry: Decimal
) -> None:
    spec = _spec(row)
    taker = Decimal("0.0005")
    inputs = book_inputs((spec,), taker=taker)
    expected = _oracle(
        row, spec, side, kind, entry, Decimal(100), Decimal(100), Decimal(100), taker
    )
    actual = pool_cost_per_unit_usd(
        inputs, spec, make_terms(), side=side, order_kind=kind, entry_price=entry
    )
    assert Fraction(actual) == expected


@pytest.mark.parametrize("side", [PositionDirection.LONG, PositionDirection.SHORT])
def test_original_market_kind_does_not_become_a_limit_at_the_candidate_price(
    side: PositionDirection,
) -> None:
    spec = make_spec()
    inputs, terms = book_inputs((spec,), taker=Decimal("0.0005")), make_terms()
    market = pool_cost_per_unit_usd(
        inputs, spec, terms, side=side, order_kind=OrderKind.MARKET, entry_price=Decimal(110)
    )
    another_candidate_price = pool_cost_per_unit_usd(
        inputs, spec, terms, side=side, order_kind=OrderKind.MARKET, entry_price=Decimal(90)
    )
    limit = pool_cost_per_unit_usd(
        inputs, spec, terms, side=side, order_kind=OrderKind.LIMIT, entry_price=Decimal(110)
    )
    # Written-out USD-M row: margin at 100.15, adverse open loss, then taker fee.
    expected = Fraction("100.350075") if side is PositionDirection.LONG else Fraction("100.200075")
    assert Fraction(market) == expected
    assert another_candidate_price == market
    assert limit != market


@pytest.mark.parametrize("row", ["usdm", "coinm", "bybit", "okx"])
@pytest.mark.parametrize("taker", [Decimal(0), Decimal("-0.001")])
def test_zero_and_rebate_fees_do_not_credit_opening_cost(row: str, taker: Decimal) -> None:
    spec = _spec(row)
    base = book_inputs((spec,), taker=taker)
    # This helper conservatively uses taker even for a LIMIT, not a maker rebate.
    rates = base.fees[0].model_copy(update={"maker_rate": Decimal("-0.01")})
    inputs = RiskInputs.model_validate({**base.model_dump(), "fees": (rates,)})
    expected = _oracle(
        row,
        spec,
        PositionDirection.LONG,
        OrderKind.LIMIT,
        Decimal(110),
        Decimal(100),
        Decimal(100),
        Decimal(100),
        Decimal(0),
    )
    actual = pool_cost_per_unit_usd(
        inputs,
        spec,
        make_terms(),
        side=PositionDirection.LONG,
        order_kind=OrderKind.LIMIT,
        entry_price=Decimal(110),
    )
    assert Fraction(actual) == expected


def test_inverse_native_coin_is_rounded_per_unit_before_usd_and_quantity_scaling() -> None:
    spec = make_coin_m_spec()
    inputs = book_inputs((spec,), prices={spec.key: Decimal(3)})
    actual = pool_cost_per_unit_usd(
        inputs,
        spec,
        make_terms(),
        side=PositionDirection.SHORT,
        order_kind=OrderKind.LIMIT,
        entry_price=Decimal(3),
    )
    # 100 USD face /3 coin-price -> ceil8(100/3) coin, then actual USD index3.
    one_native_coin = _ceil8(Fraction(100, 3))
    one_usd = _ceil8(one_native_coin * 3)
    assert Fraction(actual) == one_usd == Fraction("100.00000002")
    jointly_rounded_three = _ceil8(_ceil8(Fraction(3 * 100, 3)) * 3)
    assert 3 * Fraction(actual) == Fraction("300.00000006")
    assert 3 * Fraction(actual) > jointly_rounded_three == 300


@pytest.mark.parametrize("row", ["usdm", "coinm", "bybit", "okx"])
@pytest.mark.parametrize("rounding", [ROUND_DOWN, ROUND_UP])
def test_per_unit_ceiling_does_not_depend_on_hostile_ambient_decimal_context(
    row: str, rounding: str
) -> None:
    spec = _spec(row)
    entry = Decimal("110.1234567890123456789012345678")
    mark, last, index = (
        Decimal("100.0123456789"),
        Decimal("99.876543210987654321"),
        Decimal("102.3"),
    )
    taker = Decimal("0.00051111222233334444")
    market = make_market(
        spec.symbol,
        spec.venue,
        mark=make_mark(mark_price=mark, index_price=index),
        last_price=last,
    )
    base = book_inputs((spec,), taker=taker)
    inputs = RiskInputs.model_validate({**base.model_dump(), "markets": (market,)})
    terms = make_terms()
    expected = _oracle(
        row, spec, PositionDirection.SHORT, OrderKind.MARKET, entry, mark, last, index, taker
    )
    with localcontext() as ctx:
        ctx.prec = 2
        ctx.rounding = rounding
        ctx.traps[Inexact] = True
        ctx.traps[Rounded] = True
        ctx.clear_flags()
        actual = pool_cost_per_unit_usd(
            inputs,
            spec,
            terms,
            side=PositionDirection.SHORT,
            order_kind=OrderKind.MARKET,
            entry_price=entry,
        )
        assert Fraction(actual) == expected
        assert not ctx.flags[Inexact]
        assert not ctx.flags[Rounded]


@pytest.mark.parametrize("row", ["usdm", "coinm", "bybit", "okx"])
def test_missing_actual_fee_row_is_a_calc_failure(row: str) -> None:
    spec = _spec(row)
    base = book_inputs((spec,))
    assert (
        pool_cost_per_unit_usd(
            base,
            spec,
            make_terms(),
            side=PositionDirection.LONG,
            order_kind=OrderKind.LIMIT,
            entry_price=Decimal(100),
        )
        > 0
    )
    missing = RiskInputs.model_validate({**base.model_dump(), "fees": ()})
    with pytest.raises(BookError) as raised:
        pool_cost_per_unit_usd(
            missing,
            spec,
            make_terms(),
            side=PositionDirection.LONG,
            order_kind=OrderKind.LIMIT,
            entry_price=Decimal(100),
        )
    assert raised.value.code is RiskCode.CALC_FAILURE


@pytest.mark.parametrize("row", ["usdm", "coinm"])
@pytest.mark.parametrize(
    "missing",
    [
        "market",
        "mark",
        "last",
        "stale_mark",
        "future_mark",
        "stale_last",
        "future_last",
    ],
)
def test_binance_actual_price_sources_are_required_and_fresh(row: str, missing: str) -> None:
    spec = _spec(row)
    base, terms = book_inputs((spec,)), make_terms()
    assert (
        pool_cost_per_unit_usd(
            base,
            spec,
            terms,
            side=PositionDirection.LONG,
            order_kind=OrderKind.LIMIT,
            entry_price=Decimal(100),
        )
        > 0
    )
    market = base.markets[0]
    markets: tuple[MarketFacts, ...]
    if missing == "market":
        markets = ()
    else:
        if missing == "mark":
            market = market.model_copy(update={"mark": None})
        elif missing == "last":
            market = market.model_copy(update={"last_price": None, "last_price_as_of_utc_ns": None})
        elif missing.endswith("mark"):
            assert market.mark is not None
            at = (
                NOW_UTC_NS + 1
                if missing == "future_mark"
                else NOW_UTC_NS - terms.max_price_age_ns - 1
            )
            market = market.model_copy(
                update={"mark": market.mark.model_copy(update={"as_of_utc_ns": at})}
            )
        else:
            at = (
                NOW_UTC_NS + 1
                if missing == "future_last"
                else NOW_UTC_NS - terms.max_price_age_ns - 1
            )
            market = market.model_copy(update={"last_price_as_of_utc_ns": at})
        markets = (market,)
    inputs = RiskInputs.model_validate({**base.model_dump(), "markets": markets})
    with pytest.raises(BookError) as raised:
        pool_cost_per_unit_usd(
            inputs,
            spec,
            terms,
            side=PositionDirection.LONG,
            order_kind=OrderKind.LIMIT,
            entry_price=Decimal(100),
        )
    assert raised.value.code is RiskCode.CALC_FAILURE


def test_inverse_requires_the_actual_coin_index_metadata() -> None:
    spec = make_coin_m_spec()
    base = book_inputs((spec,))
    # The observed mark/last still exist, but no instrument identifies its coin index.
    inputs = RiskInputs.model_validate({**base.model_dump(), "instruments": ()})
    with pytest.raises(BookError, match="no index prices the coin BTC") as raised:
        pool_cost_per_unit_usd(
            inputs,
            spec,
            make_terms(),
            side=PositionDirection.LONG,
            order_kind=OrderKind.LIMIT,
            entry_price=Decimal(100),
        )
    assert raised.value.code is RiskCode.CALC_FAILURE


def _kraken_cash_sources() -> tuple[InstrumentRiskSpec, RiskInputs]:
    """Complete arithmetic sources, without constructing Kraken account or entry authority."""
    spec = make_spec(
        venue=ContractVenue.KRAKEN_PF,
        symbol="PF_XBTUSD",
        base_asset="XBT",
        quote_asset="USD",
        margin_asset="USD",
        min_notional=None,
        step=Decimal(".0001"),
        min_qty=Decimal(".0001"),
        market_step=Decimal(".0001"),
        market_min_qty=Decimal(".0001"),
    )
    assert spec.margin_model is MarginModel.KRAKEN_PF
    inputs = book_inputs((spec,), accounts=(), taker=Decimal(".0005"))
    assert inputs.instrument(spec.key) == spec
    assert inputs.fees[0].key == spec.key
    assert inputs.fees[0].as_of_utc_ns == inputs.now_utc_ns
    market = inputs.market(spec.key)
    assert market is not None and market.mark is not None
    assert market.mark.as_of_utc_ns == inputs.now_utc_ns
    assert market.last_price_as_of_utc_ns == inputs.now_utc_ns
    return spec, inputs


def test_kraken_has_no_documented_legacy_pool_cost_even_with_complete_sources() -> None:
    spec, inputs = _kraken_cash_sources()
    refusal = None
    try:
        pool_cost_per_unit_usd(
            inputs,
            spec,
            make_terms(),
            side=PositionDirection.LONG,
            order_kind=OrderKind.LIMIT,
            entry_price=Decimal(100),
        )
    except BookError as error:
        refusal = error
    assert refusal is not None, "KRAKEN_PF was given an undocumented opening pool cost"
    assert refusal.code is RiskCode.CALC_FAILURE
    assert "KRAKEN_PF" in str(refusal) and "pool cost" in str(refusal)


def test_kraken_has_no_documented_raw_pool_cost_even_with_complete_sources() -> None:
    spec, inputs = _kraken_cash_sources()
    refusal = None
    try:
        risk_book._pool_cost_exact(  # noqa: SLF001 - pin its independent unsupported-model branch
            inputs,
            spec,
            make_terms(),
            side=PositionDirection.LONG,
            order_kind=OrderKind.LIMIT,
            entry_price=Decimal(100),
        )
    except BookError as error:
        refusal = error
    assert refusal is not None, "KRAKEN_PF was given an undocumented raw opening pool cost"
    assert refusal.code is RiskCode.CALC_FAILURE
    assert "KRAKEN_PF" in str(refusal) and "pool cost" in str(refusal)


@pytest.mark.parametrize("row", ["bybit", "okx"])
def test_documented_model_budget_preserves_raw_and_legacy_pool_rows(row: str) -> None:
    spec = _spec(row)
    inputs = book_inputs((spec,), accounts=(), taker=Decimal(".0005"))
    terms = make_terms()
    raw = risk_book._pool_cost_exact(  # noqa: SLF001 - pin both admitted model-budget rows
        inputs,
        spec,
        terms,
        side=PositionDirection.SHORT,
        order_kind=OrderKind.MARKET,
        entry_price=Decimal(100),
    )
    legacy = pool_cost_per_unit_usd(
        inputs,
        spec,
        terms,
        side=PositionDirection.SHORT,
        order_kind=OrderKind.MARKET,
        entry_price=Decimal(100),
    )
    # Bybit BASE uses 100 USD; OKX's captured .01 base/contract uses 1 USD.
    expected_margin = Fraction(100) if row == "bybit" else Fraction(1)
    expected_fee = Fraction(".05") if row == "bybit" else Fraction(".0005")
    expected_legacy = Fraction("100.05") if row == "bybit" else Fraction("1.0005")
    assert raw.margin == expected_margin
    assert raw.fee == expected_fee
    assert raw.quantum == 0
    assert Fraction(legacy) == expected_legacy
