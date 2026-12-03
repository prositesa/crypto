"""LE2 literal economic identities, UNKNOWN facts, C1 truth table and strict records."""

from decimal import Decimal, localcontext
from fractions import Fraction
from typing import Any

import pytest
from pydantic import BaseModel, ValidationError

from trader_domain import learn_records as records_module
from trader_domain.brain_catalog import ProviderId, Role
from trader_domain.brain_outputs import ObjectionLevel, Stance
from trader_domain.brain_pack import RegimeBucket
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.exchange_models import PositionDirection
from trader_domain.initial_risk import linear_initial_risk
from trader_domain.learn_records import (
    AutopsyPolicy,
    C1Facts,
    CashEvent,
    CauseCode,
    EntryLeg,
    ExactRatio,
    ExecutionRecord,
    ExitLeg,
    FrozenContext,
    FrozenPlan,
    LossClass,
    MultiplierRecord,
    RoleBrainRecord,
    ShortfallInput,
    TradeIdentity,
    TradeOutcome,
    TradePath,
    TradeTiming,
    TrainingExample,
    TrainingOrigin,
    c1_causes,
    fill_vwap,
    loss_class,
    shortfall,
)
from trader_domain.manage_vocab import ExitCategory, Truth
from trader_domain.market_quality import VerdictStatus
from trader_domain.regime_v1 import RegimeGroup
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_sizing import KellyPhase
from trader_domain.venues import InstrumentKey, MarginModel, VenueId

D = Decimal
HASH = "a" * 64
BODY = "0" * 26


def changed[T: BaseModel](model: T, **values: object) -> T:
    fields = {name: getattr(model, name) for name in type(model).model_fields}
    fields.update(values)
    return type(model).model_validate(fields)


def cash(amount: str, *, funding: bool = False, asset: str = "USDT") -> CashEvent:
    return CashEvent(
        event_ref="funding" if funding else "fee",
        asset=asset,
        amount=D(amount),
        at_ns=7,
        liquidity="FUNDING" if funding else "TAKER",
    )


def execution(
    *,
    side: PositionDirection = PositionDirection.LONG,
    legs: int = 1,
) -> ShortfallInput:
    # One entry/exit may be split without changing economics; three exits are multi-TP.
    prices = (D(110),) if legs == 1 else (D(109), D(111)) if legs == 2 else (D(108), D(110), D(112))
    quantity = D(6) / legs
    asset = "USDT"
    return ShortfallInput(
        margin_model=MarginModel.BINANCE_USDM,
        side=side,
        settlement_asset=asset,
        contract_multiplier=D(1),
        planned_entry=D(100),
        planned_stop=D(90) if side is PositionDirection.LONG else D(110),
        decision_mark=D(100),
        entries=tuple(
            EntryLeg(
                quantity=quantity, fill_price=D(101), arrival_mark=D("100.5"), exchange_ns=3 + i
            )
            for i in range(legs)
        ),
        exits=tuple(
            ExitLeg(
                quantity=quantity, fill_price=price, decision_mark=price + D(1), exchange_ns=10 + i
            )
            for i, price in enumerate(prices)
        ),
        fees=(cash("0.6", asset=asset),),
        funding=(cash("-0.12", funding=True, asset=asset),),
        observed_net_pnl=D("53.28"),
        observed_ledger_ref="ledger-actual",
    )


@pytest.mark.parametrize("side", [PositionDirection.LONG, PositionDirection.SHORT])
@pytest.mark.parametrize("legs", [1, 2, 3])
def test_exact_shortfall_identity_for_linear_partial_multi_tp(
    side: PositionDirection, legs: int
) -> None:
    data = execution(side=side, legs=legs)
    result = shortfall(data)
    # Independent cash-flow oracle: quote cash of the fills, without midpoint terms.
    outgoing = sum((Fraction(x.quantity) * Fraction(x.fill_price) for x in data.exits), Fraction())
    incoming = sum(
        (Fraction(x.quantity) * Fraction(x.fill_price) for x in data.entries), Fraction()
    )
    sign = 1 if side is PositionDirection.LONG else -1
    gross = sign * (outgoing - incoming)
    assert result.gross_pnl.fraction() == gross
    assert result.economic_net_r is not None
    assert (
        result.economic_net_r.fraction() == (gross - Fraction("0.72")) / result.risk_unit.fraction()
    )
    terms = result.terms()
    assert terms is not None
    assert sum((term.fraction() for term in terms), Fraction()) == result.economic_net_r.fraction()
    assert result.display_residual is not None
    assert (
        sum((Fraction(term.display()) for term in terms), Fraction())
        + result.display_residual.fraction()
        == result.economic_net_r.fraction()
    )


def test_literal_linear_cost_components_and_rebate_are_exact() -> None:
    result = shortfall(execution())
    assert tuple(
        x.fraction()
        for x in (result.signal, result.entry_delay, result.entry_spread_impact, result.exit_cost)
    ) == (Fraction(11, 10), Fraction(-1, 20), Fraction(-1, 20), Fraction(-1, 10))
    assert result.economic_net_r == ExactRatio(numerator=111, denominator=125)
    rebate = changed(execution(), fees=(cash("-0.6"),))
    assert shortfall(rebate).fee_r == ExactRatio(numerator=1, denominator=100)


def test_recurring_ratio_and_observed_settlement_are_distinct() -> None:
    # A planned risk of 3 per unit makes every R term a recurring ratio (4/3, 1/3, 5/3).
    data = ShortfallInput(
        margin_model=MarginModel.BINANCE_USDM,
        side=PositionDirection.LONG,
        settlement_asset="USDT",
        contract_multiplier=D(1),
        planned_entry=D(10),
        planned_stop=D(7),
        decision_mark=D(10),
        entries=(EntryLeg(quantity=D(1), fill_price=D(10), arrival_mark=D(10), exchange_ns=1),),
        exits=(ExitLeg(quantity=D(1), fill_price=D(15), decision_mark=D(14), exchange_ns=2),),
        fees=(),
        funding=(),
        observed_net_pnl=D("4.99999999"),
        observed_ledger_ref="observed-ledger",
    )
    result = shortfall(data)
    assert result.risk_unit.fraction() == 3
    assert result.gross_pnl.fraction() == 5
    assert result.signal.fraction() == Fraction(4, 3)
    assert result.exit_cost.fraction() == Fraction(1, 3)
    assert result.economic_net_r is not None
    assert result.economic_net_r.fraction() == Fraction(5, 3)
    assert result.observed_net_r is not None
    assert result.observed_net_r.fraction() == Fraction("4.99999999") / 3
    assert result.settlement_difference_r is not None
    assert result.settlement_difference_r.fraction() == Fraction("4.99999999") / 3 - Fraction(5, 3)
    third = ExactRatio(numerator=1, denominator=3)
    assert third.display() == D("0.3333333333333333333333333333333333")
    assert Fraction(third.display()) != third.fraction()
    assert result.display_residual is not None
    assert result.display_residual.numerator != 0


def test_missing_cash_never_becomes_zero_or_erases_the_observed_ledger() -> None:
    result = shortfall(changed(execution(), fees=None))
    assert result.fee_r is None
    assert result.economic_net_r is None
    assert result.display_residual is None
    assert result.settlement_difference_r is None
    assert result.observed_net_r is not None


def test_shortfall_is_independent_of_ambient_decimal_context() -> None:
    data = execution(legs=3)
    expected = shortfall(data).canonical_bytes()
    with localcontext() as context:
        context.prec = 2
        assert shortfall(data).canonical_bytes() == expected


@pytest.mark.parametrize(
    "corruption",
    [0.1, True, "1", D("NaN"), D("1e1000000"), D("1.00000000000000000000000000000000000000001")],
)
def test_raw_money_rejects_native_coercion_and_unbounded_inputs(corruption: Any) -> None:
    with pytest.raises((TypeError, ValueError)):
        shortfall(changed(execution(), planned_entry=corruption))


@pytest.mark.parametrize(
    "changes",
    [
        {"fees": (cash("0.1", asset="BTC"),)},
        {"funding": (cash("0.1"),)},
        {"fees": (cash("0.1"), cash("0.1"))},
        {"side": "LONG"},
        {"observed_ledger_ref": None},
        {
            "entries": (
                EntryLeg(quantity=D(1), fill_price=D(100), arrival_mark=D(100), exchange_ns=1),
            )
        },
    ],
)
def test_malformed_or_unbound_execution_facts_fail_closed(changes: dict[str, object]) -> None:
    with pytest.raises((TypeError, ValueError)):
        shortfall(changed(execution(), **changes))


def policy() -> AutopsyPolicy:
    # Explicit synthetic policy, not an installed config default or an evidence grant.
    return AutopsyPolicy(
        policy_hash=HASH,
        slip_excess_fraction=D("0.25"),
        late_entry_extension_r=D(1),
        stop_min_atr=D(1),
        stop_max_atr=D(3),
        early_exit_r=D(1),
        overtrading_excess_fraction=D("0.5"),
        news_window_ns=10,
        good_process_score=D("0.6"),
        loss_overrun_r=D("0.25"),
        good_loss_causes=(
            CauseCode.NORMAL_LOSS,
            CauseCode.TREND_REVERSAL,
            CauseCode.NEWS,
            CauseCode.ABNORMAL_VOLATILITY,
        ),
    )


def clean_facts() -> C1Facts:
    return C1Facts(
        actual_slippage_r=D("0.1"),
        model_slippage_r=D("0.1"),
        late_entry_extension_r=D(0),
        stop_distance_atr=D(2),
        left_on_table_r=D(0),
        execution_incidents=0,
        data_quality_incident=Truth.FALSE,
        expected_regime=RegimeGroup.RANGE,
        observed_regime=RegimeGroup.RANGE,
        realised_risk=D("0.01"),
        approved_risk=D("0.01"),
        risk_errors=0,
        actual_leverage=D(2),
        approved_leverage=D(2),
        trade_count=10,
        baseline_trade_count=D(10),
        nearest_news_distance_ns=11,
    )


@pytest.mark.parametrize(
    ("cause", "changes"),
    [
        (CauseCode.SLIPPAGE, {"actual_slippage_r": D("0.126")}),
        (CauseCode.LATE_ENTRY, {"late_entry_extension_r": D("1.01")}),
        (CauseCode.STOP_TOO_TIGHT, {"stop_distance_atr": D("0.99")}),
        (CauseCode.STOP_TOO_WIDE, {"stop_distance_atr": D("3.01")}),
        (CauseCode.EARLY_EXIT, {"left_on_table_r": D(1)}),
        (CauseCode.EXECUTION_FAILURE, {"execution_incidents": 1}),
        (CauseCode.DATA_QUALITY, {"data_quality_incident": Truth.TRUE}),
        (CauseCode.WRONG_REGIME, {"observed_regime": RegimeGroup.STRESS}),
        (CauseCode.BAD_POSITION_SIZE, {"realised_risk": D("0.011")}),
        (CauseCode.RISK_ERROR, {"risk_errors": 1}),
        (CauseCode.EXCESSIVE_LEVERAGE, {"actual_leverage": D(3)}),
        (CauseCode.OVERTRADING, {"trade_count": 16}),
        (CauseCode.NEWS, {"nearest_news_distance_ns": 10}),
    ],
)
def test_c1_literal_single_cause_goldens(cause: CauseCode, changes: dict[str, object]) -> None:
    report = c1_causes(changed(clean_facts(), **changes), policy())
    assert tuple(x.cause for x in report.checks if x.incident is Truth.TRUE) == (cause,)
    assert all(x.incident is not Truth.UNKNOWN for x in report.checks)


def test_c1_missing_facts_remain_unknown_and_normal_loss_is_not_inferred() -> None:
    facts = changed(
        clean_facts(),
        actual_slippage_r=None,
        execution_incidents=None,
        data_quality_incident=Truth.UNKNOWN,
        expected_regime=None,
    )
    report = c1_causes(facts, policy())
    assert {x.cause for x in report.checks if x.incident is Truth.UNKNOWN} == {
        CauseCode.SLIPPAGE,
        CauseCode.EXECUTION_FAILURE,
        CauseCode.DATA_QUALITY,
        CauseCode.WRONG_REGIME,
    }
    assert not report.all_clean
    assert CauseCode.NORMAL_LOSS not in {x.cause for x in report.checks}


@pytest.mark.parametrize(
    ("score", "realised", "cause", "dirty", "expected"),
    [
        (D("0.6"), D("-1.25"), CauseCode.NORMAL_LOSS, False, LossClass.GOOD_LOSS),
        (D("0.59"), D(-1), CauseCode.NORMAL_LOSS, False, LossClass.BAD_LOSS),
        (None, D(-1), CauseCode.NORMAL_LOSS, False, LossClass.BAD_LOSS),
        (D(1), D("-1.25000001"), CauseCode.NORMAL_LOSS, False, LossClass.BAD_LOSS),
        (D(1), D(-1), CauseCode.UNKNOWN, False, LossClass.BAD_LOSS),
        (D(1), D(-1), CauseCode.NEWS, True, LossClass.BAD_LOSS),
    ],
)
def test_good_bad_loss_truth_table(
    score: Decimal | None, realised: Decimal, cause: CauseCode, *, dirty: bool, expected: LossClass
) -> None:
    facts = changed(clean_facts(), execution_incidents=None) if dirty else clean_facts()
    assert (
        loss_class(
            process_score=score,
            realised_r=realised,
            planned_loss_r=D(1),
            primary_cause=cause,
            checks=c1_causes(facts, policy()),
            policy=policy(),
        )
        is expected
    )


def training_example() -> TrainingExample:
    data = execution()
    return TrainingExample(
        example_id="tex_" + BODY,
        release_id="release-observed",
        identity=TradeIdentity(
            trade_id="trade",
            book=RiskBook.PAPER,
            venue=VenueId.BINANCE,
            key=InstrumentKey(ContractVenue.USD_M, "BTCUSDT"),
            family=ContractFamily.CRYPTO_PERPETUAL,
            side=PositionDirection.LONG,
            origin=TrainingOrigin.RULE,
            lineage_id="lineage",
            strategy_version_id="strategy",
            rule_version="rv_" + BODY,
            plan_id="plan",
            plan_family_id=None,
            decision_id="decision",
            trade_intent_id="intent",
            limit_set_hash=HASH,
            adapt_set_id="ads_" + BODY,
            brain_weight_snapshot_hash=HASH,
            fill_model_version="fill-v1",
            cost_model_version="cost-v1",
            cluster_id="cluster",
        ),
        timing=TradeTiming(
            trigger_event_t=1,
            decision_ns=2,
            order_send_ns=3,
            first_fill_t=4,
            exit_trigger_t=5,
            last_fill_t=6,
            holding_s=D(2),
            entry_to_stop_window_ms=None,
        ),
        context=FrozenContext(
            regime_entry=RegimeBucket.RANGE_NORMAL,
            regime_exit="UNKNOWN",
            bocpd_alarm=Truth.UNKNOWN,
            session="UTC",
            sigma_1h=None,
            atr14=None,
            spread_bps=None,
            depth_half_percent=None,
            imbalance=None,
            btc_shock_state="UNKNOWN",
            funding=None,
            oi_change=None,
            event_window=Truth.UNKNOWN,
            dq_verdict=VerdictStatus.PASS,
            liquidity_tercile=1,
            pack_hash=HASH,
        ),
        brains=(
            RoleBrainRecord(
                role=Role.FORECASTER,
                provider=ProviderId.OLLAMA,
                model="observed-model",
                cli_version="1",
                stance=Stance.LONG,
                probability_up=D(50),
                probability_flat=D(30),
                probability_down=D(20),
                p_tp_first_pct=D(60),
                objection_level=ObjectionLevel.NONE,
                stated_ev_r=None,
                confidence_pct=D(99),
                weight_in_force=D(1),
                latency_ns=1,
                dissent=False,
                self_critique_answer_refs=(),
                original_output_ref="stored-answer",
            ),
        ),
        plan=FrozenPlan(
            trigger_spec_hash=HASH,
            planned_entry=D(100),
            planned_stop=D(90),
            planned_tps=(D(110),),
            invalidation_spec_hash=HASH,
            valid_until_ns=100,
            planned_r=D(1),
            requested_risk_fraction=D("0.01"),
            approved_risk_fraction=D("0.01"),
            multiplier_chain=(
                MultiplierRecord(name="m_learn", value=D(1), source_ref="adapt-snapshot"),
            ),
            kelly_phase=KellyPhase.BOOTSTRAP,
            kelly_state_ref="kelly-state",
        ),
        execution=ExecutionRecord(
            shortfall_input=data,
            entry_vwap=ExactRatio(numerator=101, denominator=1),
            exit_vwap=ExactRatio(numerator=110, denominator=1),
            rejects=(),
            latency_segment_refs=(),
            protection_incident_refs=(),
        ),
        path=TradePath(
            mfe_r=None,
            mfe_at_ns=None,
            mae_r=None,
            mae_at_ns=None,
            barrier_label="UNKNOWN",
            post_exit_1h_r=None,
            post_exit_4h_r=None,
            post_exit_24h_r=None,
            path_complete=False,
        ),
        outcome=TradeOutcome(
            observed_pnl=D("53.28"),
            observed_pnl_asset="USDT",
            gross_r=D("0.9"),
            net_r=D("0.888"),
            shortfall=shortfall(data),
            exit_reason=ExitCategory.TARGET_REACHED,
            loss_class=None,
            causes=(),
            quality_flags=(),
            excluded_from_learning=False,
        ),
    )


def test_training_example_round_trip_confidence_and_original_references() -> None:
    example = training_example()
    assert TrainingExample.from_bytes(example.canonical_bytes()) == example
    assert example.brains[0].confidence_pct == 99
    assert example.brains[0].probability_up == 50
    assert example.identity.book is RiskBook.PAPER
    assert example.context.regime_exit == "UNKNOWN"
    assert example.release_id == "release-observed"


@pytest.mark.parametrize("name", ["balance", "bench", "bench_daily", "account_balance"])
def test_training_example_forbids_extra_balance_or_benchmark_fields(name: str) -> None:
    with pytest.raises(ValidationError):
        TrainingExample.model_validate(
            {**training_example().model_dump(mode="python"), name: D(10000)}
        )


def test_manual_and_missing_quality_still_record_everything_but_are_excluded() -> None:
    example = training_example()
    manual = changed(example.identity, origin=TrainingOrigin.MANUAL)
    with pytest.raises(ValueError, match="excluded"):
        changed(example, identity=manual)
    excluded = changed(example.outcome, excluded_from_learning=True)
    recorded = changed(example, identity=manual, outcome=excluded)
    assert recorded.identity.origin is TrainingOrigin.MANUAL
    assert recorded.outcome.observed_pnl == example.outcome.observed_pnl
    missing = changed(example.execution, protection_incident_refs=None)
    with pytest.raises(ValueError, match="excluded"):
        changed(example, execution=missing)


def test_training_example_requires_a_nonempty_release_reference() -> None:
    with pytest.raises(ValidationError):
        changed(training_example(), release_id="")


@pytest.mark.parametrize(
    "changes",
    [
        {"observed_pnl": D("54")},
        {"observed_pnl_asset": "BTC"},
        {"net_r": D("0.9")},
        {"gross_r": D("0.8")},
    ],
)
def test_training_example_rejects_inconsistent_observed_cash_and_return(
    changes: dict[str, object],
) -> None:
    example = training_example()
    inconsistent = changed(example.outcome, **changes)
    with pytest.raises(ValueError, match=r"observed|gross|ledger"):
        changed(example, outcome=inconsistent)


def test_missing_observed_ledger_cannot_substitute_economic_net_as_actual_return() -> None:
    example = training_example()
    missing = changed(
        example.execution.shortfall_input, observed_net_pnl=None, observed_ledger_ref=None
    )
    outcome = changed(
        example.outcome,
        observed_pnl=None,
        observed_pnl_asset=None,
        shortfall=shortfall(missing),
        excluded_from_learning=True,
    )
    with pytest.raises(ValueError, match=r"observed|ledger"):
        changed(
            example, execution=changed(example.execution, shortfall_input=missing), outcome=outcome
        )
    recorded = changed(
        example,
        execution=changed(example.execution, shortfall_input=missing),
        outcome=changed(outcome, net_r=None),
    )
    assert recorded.outcome.net_r is None
    assert recorded.outcome.shortfall.economic_net_r is not None
    assert recorded.outcome.excluded_from_learning


# --- C1 boundaries and UNKNOWN regimes ----------------------------------------------------------


@pytest.mark.parametrize(
    "changes",
    [
        {"actual_slippage_r": D("0.125")},  # exactly model 0.1 x (1 + 0.25)
        {"late_entry_extension_r": D(1)},
        {"stop_distance_atr": D(1)},
        {"stop_distance_atr": D(3)},
        {"trade_count": 15},  # exactly baseline 10 x (1 + 0.5)
    ],
    ids=["slippage", "late-entry", "stop-min", "stop-max", "overtrading"],
)
def test_c1_excess_thresholds_are_strict_at_their_exact_boundary(
    changes: dict[str, object],
) -> None:
    # "More than the allowed excess" fires; exactly the allowance is clean. EARLY_EXIT and NEWS
    # are inclusive at their thresholds (left_on_table 1R and distance 10 ns fire in the goldens).
    assert c1_causes(changed(clean_facts(), **changes), policy()).all_clean


@pytest.mark.parametrize(
    "changes",
    [
        {"expected_regime": RegimeGroup.UNKNOWN, "observed_regime": RegimeGroup.STRESS},
        {"expected_regime": RegimeGroup.STRESS, "observed_regime": RegimeGroup.UNKNOWN},
        {"expected_regime": None, "observed_regime": RegimeGroup.STRESS},
    ],
)
def test_an_unknown_regime_is_unknown_never_a_wrong_regime(changes: dict[str, object]) -> None:
    report = c1_causes(changed(clean_facts(), **changes), policy())
    assert next(x.incident for x in report.checks if x.cause is CauseCode.WRONG_REGIME) is (
        Truth.UNKNOWN
    )


def test_c1_report_covers_the_exact_ordered_catalogue() -> None:
    report = c1_causes(clean_facts(), policy())
    with pytest.raises(ValidationError, match="exact ordered catalogue"):
        changed(report, checks=tuple(reversed(report.checks)))
    with pytest.raises(ValidationError, match="exact ordered catalogue"):
        changed(report, checks=report.checks[:-1])


@pytest.mark.parametrize(
    ("updates", "message"),
    [
        ({"stop_min_atr": D(4)}, "stop interval is ordered"),
        ({"good_loss_causes": (CauseCode.NEWS, CauseCode.NEWS)}, "occur once"),
    ],
)
def test_autopsy_policy_refuses_a_reversed_stop_interval_and_repeated_causes(
    updates: dict[str, object], message: str
) -> None:
    with pytest.raises(ValidationError, match=message):
        changed(policy(), **updates)


# --- exact records: ratios, shortfall identity, execution inputs ---------------------------------


@pytest.mark.parametrize(
    ("numerator", "denominator", "message"),
    [
        (2, 4, "normalized"),
        (-1, -3, "greater than 0"),
        (1, 0, "greater than 0"),
        (1 << 8193, 1, "allocation bound"),
    ],
)
def test_exact_ratio_is_normalized_with_a_positive_bounded_denominator(
    numerator: int, denominator: int, message: str
) -> None:
    with pytest.raises(ValidationError, match=message):
        ExactRatio(numerator=numerator, denominator=denominator)


@pytest.mark.parametrize(
    ("updates", "message"),
    [
        ({"economic_net_r": ExactRatio(numerator=1, denominator=1)}, "exact component sum"),
        ({"display_residual": ExactRatio(numerator=1, denominator=1)}, "display residual"),
        ({"settlement_difference_r": ExactRatio(numerator=1, denominator=1)}, "observed ledger"),
        ({"settlement_difference_r": None}, "observed ledger"),
        ({"risk_unit": ExactRatio(numerator=0, denominator=1)}, "risk unit is positive"),
        ({"fee_r": None}, "missing cash facts"),
        ({"observed_net_r": None}, "settlement difference requires both"),
    ],
)
def test_a_forged_shortfall_record_is_refused(updates: dict[str, object], message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        changed(shortfall(execution()), **updates)


@pytest.mark.parametrize(
    ("updates", "message"),
    [
        ({"side": PositionDirection.FLAT, "planned_stop": D(90)}, "LONG or SHORT"),
        ({"planned_stop": D(100)}, "risk unit must be positive"),
        ({"planned_stop": D(110)}, "long planned stop is on the loss side"),
        ({"contract_multiplier": D(2)}, "multiplier one"),
        ({"margin_model": MarginModel.BINANCE_COINM}, "linear contracts only"),
    ],
)
def test_shortfall_input_refuses_flat_zero_risk_wrong_side_stops_multipliers_and_coin_margin(
    updates: dict[str, object], message: str
) -> None:
    with pytest.raises(ValidationError, match=message):
        changed(execution(), **updates)
    with pytest.raises(ValidationError, match="short planned stop is on the loss side"):
        changed(execution(side=PositionDirection.SHORT), planned_stop=D(90))


def test_a_contract_sized_swap_keeps_its_contract_multiplier() -> None:
    # OKX swaps are sized in contracts of ctVal x ctMult coin each (MarginModel.OKX_SWAP).
    swap = changed(execution(), margin_model=MarginModel.OKX_SWAP)
    data = changed(swap, contract_multiplier=D("0.01"))
    unit = shortfall(swap).risk_unit.fraction()
    assert shortfall(data).risk_unit.fraction() == Fraction(1, 100) * unit


def test_vwaps_are_the_exact_quantity_weighted_fills_of_the_legs() -> None:
    entries = (
        EntryLeg(quantity=D(1), fill_price=D(100), arrival_mark=D(100), exchange_ns=1),
        EntryLeg(quantity=D(2), fill_price=D(101), arrival_mark=D(100), exchange_ns=2),
    )
    exits = (ExitLeg(quantity=D(3), fill_price=D(110), decision_mark=D(110), exchange_ns=3),)
    linear = changed(execution(), entries=entries, exits=exits)
    # Oracle: quantity-weighted price (1 x 100 + 2 x 101) / 3.
    assert fill_vwap(entries) == Fraction(302, 3)
    assert fill_vwap(exits) == 110
    with pytest.raises(ValueError, match="at least one fill"):
        fill_vwap(())
    record = training_example().execution
    recurring = changed(
        record,
        shortfall_input=linear,
        entry_vwap=ExactRatio(numerator=302, denominator=3),
        exit_vwap=ExactRatio(numerator=110, denominator=1),
    )
    assert recurring.entry_vwap.fraction() == Fraction(302, 3)
    # The whole quantity at the VWAP has the legs' gross economics (330 - 302 = 28).
    assert shortfall(linear).gross_pnl.fraction() == 3 * (110 - Fraction(302, 3))


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("entry_vwap", ExactRatio(numerator=100, denominator=1)),
        ("exit_vwap", ExactRatio(numerator=111, denominator=1)),
        ("entry_vwap", ExactRatio(numerator=304, denominator=3)),
    ],
)
def test_a_vwap_that_contradicts_the_recorded_legs_is_refused(
    field: str, value: ExactRatio
) -> None:
    with pytest.raises(ValidationError, match="quantity-weighted fills"):
        changed(training_example().execution, **{field: value})


# --- the training example binds its own execution -----------------------------------------------


def test_the_recorded_shortfall_binds_its_execution_inputs() -> None:
    example = training_example()
    data = example.execution.shortfall_input
    # Same fills, another arrival mark: the gross is equal, the decomposition is forged.
    forged = shortfall(
        changed(
            data,
            entries=(
                EntryLeg(quantity=D(6), fill_price=D(101), arrival_mark=D("100.8"), exchange_ns=3),
            ),
        )
    )
    assert forged.gross_pnl == example.outcome.shortfall.gross_pnl
    assert forged != example.outcome.shortfall
    with pytest.raises(ValidationError, match="exact execution inputs"):
        changed(example, outcome=changed(example.outcome, shortfall=forged))


@pytest.mark.parametrize(("field", "value"), [("planned_entry", D(99)), ("planned_stop", D(91))])
def test_the_frozen_plan_entry_and_stop_bind_the_shortfall_risk(field: str, value: Decimal) -> None:
    # PLAN 5.1: R_unit uses the PLANNED entry and stop that the plan block froze.
    example = training_example()
    with pytest.raises(ValidationError, match="frozen planned entry and stop"):
        changed(example, plan=changed(example.plan, **{field: value}))


def test_the_identity_side_and_instrument_bind_the_execution() -> None:
    example = training_example()
    with pytest.raises(ValidationError, match="native instrument and direction"):
        changed(example, identity=changed(example.identity, side=PositionDirection.SHORT))
    # Another venue's linear perpetual: a valid identity whose margin model is not the execution's.
    other = InstrumentKey(ContractVenue.BYBIT_LINEAR, "BTCUSDT")
    with pytest.raises(ValidationError, match="native instrument and direction"):
        changed(example, identity=changed(example.identity, key=other, venue=VenueId.BYBIT))


@pytest.mark.parametrize(
    ("plan_id", "family_id"), [("plan", "family"), (None, None)], ids=["both", "neither"]
)
def test_an_automated_example_names_exactly_one_plan(
    plan_id: str | None, family_id: str | None
) -> None:
    identity = training_example().identity
    with pytest.raises(ValidationError, match="exactly one plan"):
        changed(identity, plan_id=plan_id, plan_family_id=family_id)
    manual = changed(
        identity, origin=TrainingOrigin.MANUAL, plan_id=plan_id, plan_family_id=family_id
    )
    assert manual.origin is TrainingOrigin.MANUAL


@pytest.mark.parametrize(
    ("updates", "message"),
    [
        ({"side": PositionDirection.FLAT}, "non-flat direction"),
        ({"venue": VenueId.OKX}, "actual venue"),
    ],
)
def test_trade_identity_has_its_actual_venue_and_a_direction(
    updates: dict[str, object], message: str
) -> None:
    with pytest.raises(ValidationError, match=message):
        changed(training_example().identity, **updates)


@pytest.mark.parametrize(
    "chain",
    [
        (MultiplierRecord(name="m_kelly", value=D(1), source_ref="kelly"),),
        (
            MultiplierRecord(name="m_learn", value=D(1), source_ref="adapt"),
            MultiplierRecord(name="m_learn", value=D("0.5"), source_ref="adapt"),
        ),
    ],
    ids=["no-m_learn", "repeated-key"],
)
def test_the_multiplier_chain_records_m_learn_once(chain: tuple[MultiplierRecord, ...]) -> None:
    with pytest.raises(ValidationError, match="including m_learn"):
        changed(training_example().plan, multiplier_chain=chain)


@pytest.mark.parametrize(
    "updates",
    [{"probability_down": D(30)}, {"probability_down": None}],
    ids=["sum-110", "incomplete"],
)
def test_a_brain_probability_vector_is_complete_and_sums_to_one_hundred(
    updates: dict[str, object],
) -> None:
    with pytest.raises(ValidationError, match=r"sum to 100|complete or unknown"):
        changed(training_example().brains[0], **updates)
    unknown = changed(
        training_example().brains[0],
        probability_up=None,
        probability_flat=None,
        probability_down=None,
    )
    assert unknown.probability_up is None


def test_a_brain_role_occurs_once_per_example() -> None:
    example = training_example()
    with pytest.raises(ValidationError, match="role occurs once"):
        changed(example, brains=(example.brains[0], example.brains[0]))
    bear = changed(example.brains[0], role=Role.BEAR)
    assert len(changed(example, brains=(example.brains[0], bear)).brains) == 2


def _without_cash(field: str) -> dict[str, object]:
    example = training_example()
    data = changed(example.execution.shortfall_input, **{field: None})
    return {
        "execution": changed(example.execution, shortfall_input=data),
        "outcome": changed(example.outcome, shortfall=shortfall(data)),
    }


def _without_ledger() -> dict[str, object]:
    example = training_example()
    data = changed(
        example.execution.shortfall_input, observed_net_pnl=None, observed_ledger_ref=None
    )
    outcome = changed(
        example.outcome,
        observed_pnl=None,
        observed_pnl_asset=None,
        net_r=None,
        shortfall=shortfall(data),
    )
    return {"execution": changed(example.execution, shortfall_input=data), "outcome": outcome}


@pytest.mark.parametrize(
    "build",
    [
        lambda: {"outcome": changed(training_example().outcome, quality_flags=("stale-book",))},
        lambda: {"context": changed(training_example().context, dq_verdict=VerdictStatus.FAIL)},
        lambda: {"context": changed(training_example().context, dq_verdict=VerdictStatus.UNKNOWN)},
        lambda: _without_cash("fees"),
        lambda: _without_cash("funding"),
        _without_ledger,
    ],
    ids=["quality-flag", "dq-fail", "dq-unknown", "no-fees", "no-funding", "no-ledger"],
)
def test_a_quality_tainted_or_cash_incomplete_example_is_recorded_but_excluded(
    build: Any,
) -> None:
    updates: dict[str, object] = build()
    example = training_example()
    with pytest.raises(ValidationError, match="excluded"):
        changed(example, **updates)
    outcome = updates.get("outcome", example.outcome)
    assert isinstance(outcome, TradeOutcome)
    recorded = changed(
        example, **{**updates, "outcome": changed(outcome, excluded_from_learning=True)}
    )
    assert recorded.outcome.excluded_from_learning
    # WARN is a usable verdict: the clean example with WARN stays in learning.
    warn = changed(example, context=changed(example.context, dq_verdict=VerdictStatus.WARN))
    assert not warn.outcome.excluded_from_learning


def test_contract_shortfall_delegates_original_prices_and_total_filled_contracts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    data = ShortfallInput(
        margin_model=MarginModel.OKX_SWAP,
        side=PositionDirection.LONG,
        settlement_asset="USDT",
        contract_multiplier=D("0.01"),
        planned_entry=D(100),
        planned_stop=D(90),
        decision_mark=D(100),
        entries=(
            EntryLeg(
                quantity=D("1.5"),
                fill_price=D(101),
                arrival_mark=D("100.5"),
                exchange_ns=1,
            ),
            EntryLeg(
                quantity=D("2.5"),
                fill_price=D(102),
                arrival_mark=D(101),
                exchange_ns=2,
            ),
        ),
        exits=(ExitLeg(quantity=D(4), fill_price=D(110), decision_mark=D(111), exchange_ns=3),),
        fees=(),
        funding=(),
        observed_net_pnl=None,
        observed_ledger_ref=None,
    )
    calls: list[tuple[Decimal, Decimal, Fraction, Decimal]] = []

    def capture(
        *,
        planned_entry: Decimal,
        initial_stop: Decimal,
        quantity: Fraction,
        contract_multiplier: Decimal,
    ) -> Fraction:
        calls.append((planned_entry, initial_stop, quantity, contract_multiplier))
        return linear_initial_risk(
            planned_entry=planned_entry,
            initial_stop=initial_stop,
            quantity=quantity,
            contract_multiplier=contract_multiplier,
        )

    monkeypatch.setattr(records_module, "linear_initial_risk", capture)
    result = records_module.shortfall(data)
    assert calls == [(D(100), D(90), Fraction(4), D("0.01"))]
    assert result.risk_unit.fraction() == Fraction(2, 5)
    assert result.gross_pnl.fraction() == Fraction(67, 200)
    assert result.economic_net_r is not None
    assert result.economic_net_r.fraction() == Fraction(67, 80)
