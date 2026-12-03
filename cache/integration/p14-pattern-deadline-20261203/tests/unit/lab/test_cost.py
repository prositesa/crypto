"""BT9 literal public-summary goldens, exact model identities and adversarial native inputs."""

from decimal import Decimal, localcontext
from fractions import Fraction
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import BaseModel, ValidationError

from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.cost_model import (
    DAY_NS,
    CostPolicy,
    CostRequest,
    CostSource,
    CostTableRow,
    DepthPoint,
    ImpactInputs,
    OwnConsumption,
    estimate_cost,
)
from trader_domain.data_manifest import InstrumentEpoch
from trader_domain.exchange_models import PositionDirection
from trader_domain.latency_model import Profile
from trader_domain.risk_inputs import LiquiditySource
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_money import CostTerms, loss_per_unit
from trader_domain.venues import InstrumentKey

D = Decimal
NOW = 2 * DAY_NS
SECOND = 1_000_000_000


def changed[T: BaseModel](value: T, **changes: object) -> T:
    return type(value).model_validate(value.model_copy(update=changes))


def _epoch() -> InstrumentEpoch:
    return InstrumentEpoch(
        key=InstrumentKey(ContractVenue.USD_M, "BTCUSDT"),
        family=ContractFamily.CRYPTO_PERPETUAL,
        epoch_id="synthetic-epoch",
        listed_from_ns=0,
        listed_to_ns=None,
        contract_multiplier=D(1),
        source_ref="synthetic-only",
        source_sha256="a" * 64,
    )


def _policy() -> CostPolicy:
    return CostPolicy(
        policy_ref="explicit-planned-method",
        stress_multiple=D(2),
        max_row_age_ns=30 * DAY_NS,
        own_decay_ns=10 * SECOND,
        impact_y=D(1),
    )


def _row(*, empty: bool = False) -> CostTableRow:
    curve = () if empty else (DepthPoint(edge_bps=D(0), cumulative_quote=D(10000)),)
    return CostTableRow(
        model_version="cost-v1",
        row_ref="synthetic-row",
        epoch=_epoch(),
        quote_currency="USDT",
        bucket_utc=0,
        measurement_end_ns=NOW - SECOND,
        as_of_ns=NOW - SECOND,
        available_ns=NOW - SECOND,
        source=CostSource.TERCILE_PRIOR,
        liquidity_source=LiquiditySource.LIQUIDITY_PROXY,
        spread_p50_bps=D(4),
        spread_p90_bps=D(6),
        bid_p50=curve,
        ask_p50=curve,
        bid_p10=curve,
        ask_p10=curve,
    )


def _impact() -> ImpactInputs:
    return ImpactInputs(
        observation_ref="explicit-daily",
        epoch=_epoch(),
        quote_currency="USDT",
        window_start_ns=DAY_NS,
        window_end_ns=NOW,
        available_ns=NOW,
        daily_quote_volume=D(10000),
        daily_relative_volatility=D("0.04"),
    )


def _order() -> CostRequest:
    return CostRequest(
        epoch=_epoch(),
        quote_currency="USDT",
        decision_ns=NOW,
        side=PositionDirection.LONG,
        book=RiskBook.BACKTEST,
        profile=Profile.BASE,
        reference_price=D(100),
        quote_notional=D(100),
        fee_rate=D("0.0005"),
        funding_quote_cost=D("0.1"),
        latency_drift_bps=D(0),
        fallback=_impact(),
    )


@pytest.mark.parametrize(("p50", "p90"), [("4.27", "8.31"), ("3.39", "7.76"), ("1.80", "5.76")])
def test_retained_568_perpetual_summary_spreads_preserve_bps_and_profile_multiplier(
    p50: str, p90: str
) -> None:
    # Literal 2026-10-15 public snapshot summary,3 liquidity terciles; synthetic prices/depth.
    # Rounded bps summaries do not reconstruct the original9 raw books or a calibrated producer.
    row = changed(_row(), spread_p50_bps=D(p50), spread_p90_bps=D(p90))
    base = estimate_cost(row, _order(), _policy(), prior_consumptions=())
    stress = estimate_cost(
        row, changed(_order(), profile=Profile.STRESS), _policy(), prior_consumptions=()
    )
    assert base.terms is not None
    assert stress.terms is not None
    assert base.terms.half_spread_bps == D(p50) / 2
    assert stress.terms.half_spread_bps == D(p90)
    assert stress.terms.model_total_quote.fraction() >= base.terms.model_total_quote.fraction()


def test_sqrt_fallback_and_cost_identity_match_exact_fraction_oracle() -> None:
    base = estimate_cost(_row(empty=True), _order(), _policy(), prior_consumptions=())
    stress = estimate_cost(
        _row(empty=True),
        changed(_order(), profile=Profile.STRESS),
        _policy(),
        prior_consumptions=(),
    )
    assert base.status == stress.status == "ESTIMATE"
    assert base.method == "SQRT_FALLBACK"
    assert base.terms is not None
    assert stress.terms is not None
    assert base.terms.slippage_bps is None
    assert base.terms.impact_bps == D(40)
    assert base.terms.model_total_quote.fraction() == Fraction(57, 100)
    assert stress.terms.model_total_quote.fraction() == Fraction(101, 100)
    assert base.terms.fee_quote == stress.terms.fee_quote
    assert base.terms.funding_quote == stress.terms.funding_quote
    assert base.terms.model_total_quote.fraction() == sum(
        (
            base.terms.fee_quote.fraction(),
            base.terms.funding_quote.fraction(),
            base.terms.nonfee_quote.fraction(),
        ),
        Fraction(),
    )


def test_incomplete_depth_or_missing_spread_never_becomes_free_execution() -> None:
    no_fallback = changed(_order(), fallback=None)
    missing = estimate_cost(_row(empty=True), no_fallback, _policy(), prior_consumptions=())
    assert missing.status == "UNKNOWN"
    assert missing.terms is None
    assert "DEPTH_OR_FALLBACK_UNKNOWN" in missing.reasons
    no_spread = estimate_cost(
        changed(_row(), spread_p50_bps=None), _order(), _policy(), prior_consumptions=()
    )
    assert no_spread.status == "UNKNOWN"
    assert no_spread.terms is None
    assert "SPREAD_UNKNOWN" in no_spread.reasons
    with pytest.raises(ValidationError):
        changed(_order(), funding_quote_cost=None)


def test_stress_censored_fallback_cannot_undercut_the_known_base_walk() -> None:
    rich = (DepthPoint(edge_bps=D(100), cumulative_quote=D(10000)),)
    thin = (DepthPoint(edge_bps=D(100), cumulative_quote=D(1)),)
    row = changed(_row(), bid_p50=rich, ask_p50=rich, bid_p10=thin, ask_p10=thin)
    fallback = changed(_impact(), daily_relative_volatility=D(0))
    order = changed(_order(), fallback=fallback)
    base = estimate_cost(row, order, _policy(), prior_consumptions=())
    stress = estimate_cost(
        row, changed(order, profile=Profile.STRESS), _policy(), prior_consumptions=()
    )
    assert base.terms is not None
    assert stress.terms is not None
    assert stress.method == "SQRT_FALLBACK"
    assert "STRESS_BASE_EXECUTION_FLOOR" in stress.reasons
    assert stress.terms.model_total_quote.fraction() >= base.terms.model_total_quote.fraction()


def test_row_staleness_forces_stress_without_fitting_from_future_observations() -> None:
    policy = changed(_policy(), max_row_age_ns=SECOND)
    boundary = estimate_cost(_row(), _order(), policy, prior_consumptions=())
    assert boundary.profile is Profile.BASE
    stale = estimate_cost(
        _row(), changed(_order(), decision_ns=NOW + 1), policy, prior_consumptions=()
    )
    assert stale.profile is Profile.STRESS
    assert "COSTS_OUT_OF_WINDOW" in stale.reasons
    with pytest.raises(ValueError, match="future"):
        estimate_cost(
            changed(_row(), available_ns=NOW + 1), _order(), _policy(), prior_consumptions=()
        )
    with pytest.raises(ValueError, match="bucket"):
        estimate_cost(changed(_row(), bucket_utc=1), _order(), _policy(), prior_consumptions=())
    with pytest.raises(ValueError, match="epoch"):
        estimate_cost(
            changed(_row(), epoch=changed(_epoch(), epoch_id="foreign")),
            _order(),
            _policy(),
            prior_consumptions=(),
        )


@pytest.mark.parametrize("book", [RiskBook.PAPER, RiskBook.LIVE])
def test_actual_existing_liquidity_proxy_admissibility_is_reused(book: RiskBook) -> None:
    result = estimate_cost(_row(), changed(_order(), book=book), _policy(), prior_consumptions=())
    assert result.status == "UNKNOWN"
    assert result.reasons == ("LIQUIDITY_PROXY_NOT_ADMISSIBLE",)


def test_own_depth_consumption_decays_with_explicit_clock_and_never_crosses_scope() -> None:
    curve = (
        DepthPoint(edge_bps=D(0), cumulative_quote=D(100)),
        DepthPoint(edge_bps=D(100), cumulative_quote=D(10000)),
    )
    row = changed(_row(), bid_p50=curve, ask_p50=curve, bid_p10=curve, ask_p10=curve)
    order = changed(_order(), quote_notional=D(90))
    debit = OwnConsumption(
        consumption_ref="own-fill",
        epoch=_epoch(),
        quote_currency="USDT",
        side=PositionDirection.LONG,
        timestamp_ns=NOW,
        quote_notional=D(95),
    )
    values = [
        estimate_cost(
            row,
            changed(order, decision_ns=NOW + elapsed * SECOND),
            _policy(),
            prior_consumptions=(debit,),
        )
        for elapsed in (0, 10, 100)
    ]
    assert all(x.terms is not None for x in values)
    costs = [x.terms.model_total_quote.fraction() for x in values if x.terms is not None]
    assert costs[0] > costs[1] > costs[2]
    for history in (
        (debit, debit),
        (changed(debit, epoch=changed(_epoch(), epoch_id="foreign")),),
        (changed(debit, timestamp_ns=NOW + 1),),
        (
            changed(
                debit, epoch=changed(_epoch(), key=InstrumentKey(ContractVenue.USD_M, "ETHUSDT"))
            ),
        ),
    ):
        with pytest.raises(ValueError, match=r"duplicate|epoch|future"):
            estimate_cost(row, order, _policy(), prior_consumptions=history)


@pytest.mark.parametrize("bad", [0.1, True, "0.1", D("NaN"), D("Infinity")])
def test_cost_models_reject_native_money_coercion(bad: Any) -> None:
    for model, field in (
        (_order(), "quote_notional"),
        (_row(), "spread_p50_bps"),
        (_policy(), "impact_y"),
    ):
        with pytest.raises((TypeError, ValueError)):
            estimate_cost(
                model.model_copy(update={field: bad})
                if isinstance(model, CostTableRow)
                else _row(),
                model.model_copy(update={field: bad})
                if isinstance(model, CostRequest)
                else _order(),
                model.model_copy(update={field: bad})
                if isinstance(model, CostPolicy)
                else _policy(),
                prior_consumptions=(),
            )


def test_json_decoding_is_separate_and_tampered_native_enums_are_revalidated() -> None:
    row = CostTableRow.from_bytes(_row().canonical_bytes())
    assert row == _row()
    with pytest.raises(ValidationError):
        estimate_cost(
            row, _order().model_copy(update={"profile": "BASE"}), _policy(), prior_consumptions=()
        )
    with pytest.raises(ValidationError):
        estimate_cost(
            row, _order().model_copy(update={"side": "LONG"}), _policy(), prior_consumptions=()
        )


@pytest.mark.parametrize("bad", ["1", 1.0, True])
def test_existing_epoch_multiplier_is_not_coerced_at_the_new_cost_boundary(bad: Any) -> None:
    epoch = _epoch()
    object.__setattr__(epoch, "contract_multiplier", bad)
    with pytest.raises((TypeError, ValueError)):
        CostRequest.model_validate(_order().model_copy(update={"epoch": epoch}))
    with pytest.raises((TypeError, ValueError)):
        CostTableRow.model_validate(_row().model_copy(update={"epoch": epoch}))


def test_bad_quantile_grid_units_or_partial_daily_facts_are_refused() -> None:
    with pytest.raises(ValidationError, match="quantiles"):
        changed(_row(), spread_p90_bps=D(1))
    with pytest.raises(ValidationError, match="p10"):
        changed(_row(), ask_p10=(DepthPoint(edge_bps=D(0), cumulative_quote=D(20000)),))
    with pytest.raises(ValidationError, match="grid"):
        changed(_row(), ask_p10=(DepthPoint(edge_bps=D(1), cumulative_quote=D(1)),))
    with pytest.raises(ValidationError, match="horizon"):
        changed(_impact(), window_start_ns=DAY_NS + 1)
    with pytest.raises(ValueError, match="quote unit"):
        estimate_cost(
            _row(empty=True),
            changed(_order(), fallback=changed(_impact(), quote_currency="USD")),
            _policy(),
            prior_consumptions=(),
        )


def test_fallback_cannot_borrow_same_currency_statistics_from_a_foreign_instrument() -> None:
    facts = changed(
        _impact(), epoch=changed(_epoch(), key=InstrumentKey(ContractVenue.USD_M, "ETHUSDT"))
    )
    with pytest.raises(ValueError, match="epoch"):
        estimate_cost(
            _row(empty=True), changed(_order(), fallback=facts), _policy(), prior_consumptions=()
        )


def test_finite_precision_model_keeps_existing_risk_money_engine_unchanged() -> None:
    # Actual existing sizing primitive, not a second fee/funding/stop-loss engine.
    value = loss_per_unit(
        side=PositionDirection.LONG,
        entry_price=D(100),
        stop_price=D(90),
        stop_slippage=D(1),
        costs=CostTerms(
            entry_fee_rate=D("0.001"),
            exit_fee_rate=D("0.002"),
            funding_rate=D("0.0001"),
            funding_intervals=2,
            slippage_k=D(2),
        ),
        contract_size=None,
    )
    assert value == D("12.296")
    expected = estimate_cost(_row(empty=True), _order(), _policy(), prior_consumptions=())
    with localcontext() as ctx:
        ctx.prec = 6
        assert (
            estimate_cost(_row(empty=True), _order(), _policy(), prior_consumptions=()) == expected
        )


@given(
    st.integers(min_value=1, max_value=10000),
    st.integers(min_value=0, max_value=100),
    st.integers(min_value=0, max_value=100),
)
def test_stress_never_costs_less_than_base_on_complete_explicit_inputs(
    notional: int, spread: int, drift: int
) -> None:
    order = changed(_order(), quote_notional=D(notional), latency_drift_bps=D(drift))
    row = changed(_row(), spread_p50_bps=D(spread), spread_p90_bps=D(spread + 1))
    base = estimate_cost(row, order, _policy(), prior_consumptions=())
    stress = estimate_cost(
        row, changed(order, profile=Profile.STRESS), _policy(), prior_consumptions=()
    )
    assert base.terms is not None
    assert stress.terms is not None
    assert stress.terms.model_total_quote.fraction() >= base.terms.model_total_quote.fraction()
