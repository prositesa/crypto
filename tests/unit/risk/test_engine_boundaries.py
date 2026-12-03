"""Exact R9 boundaries: independent raw fixtures, inclusive limits and refusal batches.

Drafted against mutation run-0002. Cases exercise the public evaluator; they
never patch the cap chain or use the verifier as their expected-value oracle.
"""

from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from math import ceil

import pytest

from tests.unit.risk.family_support import FamilyCase, family_case, family_spec
from tests.unit.risk.input_support import NOW_UTC_NS, make_pool, make_position
from tests.unit.risk.support import TRADE_ID, make_limits
from trader_domain.canonical_json import canonical_sha256
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.exchange_models import MarginType
from trader_domain.guard_wire import GuardFacts
from trader_domain.risk_codes import RiskCode, catalogue_order
from trader_domain.risk_evaluate import _EntryCase, check_setting_change, evaluate
from trader_domain.risk_inputs import PriceImpact, VolumeSample
from trader_domain.risk_intent import TradeIntent
from trader_domain.risk_ports import GateAnswer
from trader_domain.risk_verdict import VerdictDecision
from trader_domain.risk_verify import verify_approval
from trader_domain.venues import VenueId

D = Decimal


def _case() -> FamilyCase:
    return family_case(family_spec("BTC", ContractFamily.CRYPTO_PERPETUAL), price=D(100))


def _intent(case: FamilyCase, **fields: object) -> FamilyCase:
    intent, inputs, limits, state, derived, policy = case
    changed = TradeIntent.model_validate({**intent.model_dump(mode="json"), **fields})
    return changed, inputs, limits, state, derived, policy


def _approved(case: FamilyCase) -> GateAnswer:
    answer = evaluate(*case)
    assert answer.approval is not None, answer.verdict.reason_codes
    assert verify_approval(*case, answer)
    return answer


@pytest.mark.parametrize(
    ("price", "mark", "stop", "tp", "code"),
    [
        ("100", "101", "100", None, RiskCode.STOP_WRONG_SIDE),
        ("101", "100", "100", None, RiskCode.STOP_ALREADY_CROSSED),
        ("100", "100", "99", "100", RiskCode.TAKE_PROFIT_WRONG_SIDE),
    ],
)
def test_stop_and_take_profit_equalities_are_reported_with_other_early_failures(
    price: str, mark: str, stop: str, tp: str | None, code: RiskCode
) -> None:
    # M02-003..005: a stale intent must not hide the independent geometry
    # violation. A later duplicate stop check cannot restore the omitted code.
    case = _intent(
        _case(),
        entry_price=price,
        created_utc_ns=0,
        protection={
            "stop": {"trigger_price": stop, "working_type": "MARK_PRICE"},
            "take_profits": []
            if tp is None
            else [{"trigger_price": tp, "fraction_of_position": "0.5"}],
            "trailing": None,
        },
    )
    intent, inputs, limits, state, derived, policy = case
    market = inputs.markets[0]
    assert market.mark is not None
    market = market.model_copy(
        update={
            "mark": market.mark.model_copy(update={"mark_price": D(mark), "index_price": D(mark)})
        }
    )
    inputs = inputs.model_copy(update={"markets": (market,)})
    answer = evaluate(intent, inputs, limits, state, derived, policy)
    assert answer.verdict.reason_codes == catalogue_order((RiskCode.STALE_INTENT, code))
    assert answer.approval is None


@pytest.mark.parametrize(("price", "stop"), [("95", "94"), ("105", "99")])
def test_exchange_percent_price_band_includes_both_exact_endpoints(price: str, stop: str) -> None:
    # mark=100, PERCENT_PRICE multipliers .95 and 1.05, tick=.01.
    case = _intent(
        _case(),
        entry_price=price,
        protection={
            "stop": {"trigger_price": stop, "working_type": "MARK_PRICE"},
            "take_profits": [],
            "trailing": None,
        },
    )
    answer = _approved(case)
    assert answer.approval is not None
    assert answer.approval.entry_price == D(price)
    assert Fraction(price) in (Fraction(100) * Fraction(".95"), Fraction(100) * Fraction("1.05"))


@pytest.mark.parametrize(
    ("price", "mark", "code"),
    [("101", "100", RiskCode.STOP_ALREADY_CROSSED), ("100", "101", RiskCode.STOP_WRONG_SIDE)],
)
def test_stop_tick_rounding_cannot_attach_at_the_mark_or_entry(
    price: str, mark: str, code: RiskCode
) -> None:
    # Raw S=99.995 remains on the loss side; tightening to the .01 tick
    # produces S=100.00. Equality is invalid even though the raw price passed.
    case = _intent(
        _case(),
        entry_price=price,
        protection={
            "stop": {"trigger_price": "99.995", "working_type": "MARK_PRICE"},
            "take_profits": [],
            "trailing": None,
        },
    )
    intent, inputs, limits, state, derived, policy = case
    market = inputs.markets[0]
    assert market.mark is not None
    market = market.model_copy(
        update={
            "mark": market.mark.model_copy(update={"mark_price": D(mark), "index_price": D(mark)})
        }
    )
    inputs = inputs.model_copy(update={"markets": (market,)})
    answer = evaluate(intent, inputs, limits, state, derived, policy)
    assert answer.verdict.reason_codes == (code,)
    assert answer.approval is None


# The maximum is min(registry 50, family 50, the absolute 50, flat tier 0 at 50x) = 50
# (RISK-LIMITS-USER-20261127); 51 is one above it.
@pytest.mark.parametrize(("leverage", "allowed"), [(1, True), (50, True), (51, False)])
def test_flat_setting_leverage_range_includes_one_and_its_exact_maximum(
    leverage: int, *, allowed: bool
) -> None:
    intent, inputs, limits, _, _, _ = _case()
    codes = check_setting_change(
        inputs,
        limits,
        key=intent.instrument_key,
        leverage=leverage,
        margin_type=MarginType.ISOLATED,
    )
    assert codes == (() if allowed else (RiskCode.LIMIT_LEVERAGE,))


@pytest.mark.parametrize("field", ["mark", "funding", "volume", "depth", "impact"])
@pytest.mark.parametrize("offset", [-1, 0, 1])
def test_input_freshness_includes_the_exact_age_limit(field: str, offset: int) -> None:
    intent, inputs, limits, state, derived, policy = _case()
    market = inputs.markets[0]
    age_limit = (
        policy.max_guard_age_ns if field == "funding" else policy.book_terms.max_price_age_ns
    )
    if field == "depth":
        assert policy.gate_policy is not None
        age_limit = min(age_limit, policy.gate_policy.depth_snapshot_max_age_ns)
    at = NOW_UTC_NS - age_limit - offset
    expected_quantity = D(1)
    if field == "mark":
        assert market.mark is not None
        market = market.model_copy(
            update={"mark": market.mark.model_copy(update={"as_of_utc_ns": at})}
        )
    elif field == "funding":
        policy = replace(
            policy, funding=(policy.funding[0].model_copy(update={"as_of_utc_ns": at}),)
        )
    elif field == "volume":
        limits = make_limits({"risk.limits.max_notional_share_of_volume_24h": D(".000015")})
        volume = VolumeSample(quote_volume_24h=D(5000000), as_of_utc_ns=at)
        market = market.model_copy(
            update={"liquidity": market.liquidity.model_copy(update={"volume": volume})}
        )
        expected_quantity = D(".750")
    elif field == "depth":
        assert market.liquidity.depth is not None
        depth = market.liquidity.depth.model_copy(
            update={"ask_notional": D(750), "as_of_utc_ns": at}
        )
        market = market.model_copy(
            update={"liquidity": market.liquidity.model_copy(update={"depth": depth})}
        )
        expected_quantity = D(".750")
    else:
        impact = PriceImpact(fraction_per_million_notional=D(25), window_s=60, as_of_utc_ns=at)
        market = market.model_copy(
            update={"liquidity": market.liquidity.model_copy(update={"impact": impact})}
        )
        expected_quantity = D(1) if offset > 0 else D(".800")
    inputs = inputs.model_copy(update={"markets": (market,)})
    case = intent, inputs, limits, state, derived, policy
    if offset > 0 and field != "impact":
        answer = evaluate(*case)
        expected = (
            RiskCode.LIQUIDITY_UNKNOWN if field in {"volume", "depth"} else RiskCode.CALC_FAILURE
        )
        assert answer.verdict.reason_codes == (expected,)
        assert answer.approval is None
    else:
        answer = _approved(case)
        assert answer.approval is not None
        assert answer.approval.quantity == expected_quantity


def test_zero_measured_impact_does_not_divide_by_zero_or_restrict_the_order() -> None:
    intent, inputs, limits, state, derived, policy = _case()
    market = inputs.markets[0]
    impact = PriceImpact(fraction_per_million_notional=D(0), window_s=60, as_of_utc_ns=NOW_UTC_NS)
    market = market.model_copy(
        update={"liquidity": market.liquidity.model_copy(update={"impact": impact})}
    )
    inputs = inputs.model_copy(update={"markets": (market,)})
    answer = _approved((intent, inputs, limits, state, derived, policy))
    assert answer.approval is not None
    assert answer.approval.quantity == D(1)


def test_one_funding_interval_is_valid_and_covers_the_next_payment() -> None:
    case = family_case(
        family_spec("BTC", ContractFamily.CRYPTO_PERPETUAL),
        price=D(100),
        predicted_rate=D(".01"),
    )
    intent, inputs, limits, state, derived, policy = case
    policy = replace(policy, funding_intervals=1)
    answer = _approved((intent, inputs, limits, state, derived, policy))
    assert answer.approval is not None
    assert answer.approval.quantity == D(1)
    # 100 USD * (1% stop + one 1% funding print), on 10,000 USD equity.
    assert answer.verdict.max_loss_fraction == D(".0002")


@pytest.mark.parametrize("tie", ["exchange_max", "book_cap"])
def test_equal_caps_preserve_the_first_binding_constraint(tie: str) -> None:
    spec = family_spec("BTC", ContractFamily.CRYPTO_PERPETUAL)
    limits = make_limits()
    expected = RiskCode.INSUFFICIENT_MARGIN
    if tie == "exchange_max":
        spec = spec.model_copy(update={"max_qty": D(1)})
    else:
        limits = make_limits({"risk.limits.max_position_notional_fraction": D(".01")})
        expected = RiskCode.LIMIT_POSITION_NOTIONAL
    case = family_case(
        spec,
        price=D(100),
        notional=D(200),
        pools=(make_pool(available_balance=D(100)),),
        limits=limits,
    )
    # Both active caps allow exactly one unit, below the two-unit request.
    answer = _approved(case)
    assert answer.verdict.decision is VerdictDecision.APPROVED_CLIPPED
    assert answer.verdict.binding_constraint is expected
    assert answer.approval is not None
    assert answer.approval.quantity == D(1)


def test_a9_zero_measured_collateral_does_not_activate_its_separate_allowance() -> None:
    limits = make_limits({"risk.limits.max_coin_collateral_fraction": D(".00001")})
    case = family_case(
        family_spec("BTC", ContractFamily.CRYPTO_PERPETUAL), price=D(100), limits=limits
    )
    # D_c=0; no same-sign collateral exists. The independent .10 USD
    # allowance is smaller than this ordinary 100 USD order and must not bind.
    assert Fraction(limits.max_coin_collateral_fraction) * 10000 == Fraction(".10")
    answer = _approved(case)
    assert answer.approval is not None
    assert answer.approval.quantity == D(1)


def test_a9_equal_allowance_does_not_replace_the_already_binding_pool_cap() -> None:
    spec = family_spec("BTC", ContractFamily.CRYPTO_PERPETUAL)
    limits = make_limits({"risk.limits.max_coin_collateral_fraction": D(".51")})
    pools = (
        make_pool(wallet_balance=D(5000), margin_balance=D(5000), available_balance=D(100)),
        make_pool(
            venue=ContractVenue.COIN_M,
            asset="BTC",
            wallet_balance=D(".05"),
            margin_balance=D(".05"),
            available_balance=D(".05"),
        ),
    )
    case = family_case(spec, price=D(100000), notional=D(200), limits=limits, pools=pools)
    # D=5,000, allowance=5,100, room=100, equal to the paying pool's room.
    assert Fraction(".51") * 10000 - Fraction(".05") * 100000 == 100
    answer = _approved(case)
    assert answer.verdict.binding_constraint is RiskCode.INSUFFICIENT_MARGIN
    assert answer.approval is not None
    assert answer.approval.quantity == D(".001")


@pytest.mark.parametrize("minimum", ["lot", "notional", "market"])
def test_exact_minimum_quantity_and_notional_are_admissible(minimum: str) -> None:
    spec = family_spec("BTC", ContractFamily.CRYPTO_PERPETUAL)
    if minimum == "lot":
        spec = spec.model_copy(update={"min_qty": D(".5"), "min_notional": D(25)})
    elif minimum == "market":
        spec = spec.model_copy(update={"market_min_qty": D(".5")})
    case = family_case(spec, price=D(100), notional=D("50.1") if minimum == "market" else D(50))
    if minimum == "market":
        case = _intent(case, order_kind="MARKET", entry_price=None, time_in_force=None)
    answer = _approved(case)
    assert answer.approval is not None
    assert answer.approval.quantity == D(".500")
    assert Fraction(".500") * 100 == 50


@pytest.mark.parametrize(
    ("required", "quantity", "leverage"),
    [(".1959", "1", 5), (".1960", ".8", 4)],
)
def test_exact_liquidation_distance_is_inclusive_and_a_tighter_limit_reduces_size(
    required: str, quantity: str, leverage: int
) -> None:
    limits = make_limits(
        {
            "risk.limits.max_margin_fraction": D(".002"),
            "risk.limits.max_gross_exposure_fraction": D(".01"),
            "risk.limits.max_net_exposure_fraction": D(".01"),
            "risk.limits.max_position_notional_fraction": D(".01"),
            "risk.limits.max_underlying_notional_fraction": D(".01"),
            "risk.limits.min_liq_distance_fraction": D(required),
        }
    )
    case = family_case(
        family_spec("BTC", ContractFamily.CRYPTO_PERPETUAL), price=D(100), limits=limits
    )
    intent, inputs, limits, state, derived, policy = case
    table = inputs.brackets[0]
    table = table.model_copy(
        update={"tiers": (table.tiers[0].model_copy(update={"max_leverage": 5}),)}
    )
    inputs = inputs.model_copy(update={"brackets": (table,)})
    assert policy.guard_leverage is not None
    policy = replace(
        policy,
        guard_leverage=policy.guard_leverage.model_copy(
            update={"bracket_sha256": canonical_sha256(table.model_dump())}
        ),
    )
    case = intent, inputs, limits, state, derived, policy
    # L=5 is the only way to fit one full unit into 20 USD of margin.
    # LP=(100-20)/(1-.005), rounded toward the position at the .01 tick.
    lp = Fraction(ceil(Fraction(80) / Fraction(".995") * 100), 100)
    assert lp == Fraction("80.41")
    assert (100 - lp) / 100 == Fraction(".1959")
    answer = _approved(case)
    assert answer.approval is not None
    assert answer.approval.quantity == D(quantity)
    assert answer.approval.target_leverage == leverage


def test_management_exact_budget_and_held_leverage_upper_bound_are_inclusive() -> None:
    spec = family_spec("BTC", ContractFamily.CRYPTO_PERPETUAL)
    held = make_position(
        quantity=D(1),
        entry_price=D(100),
        stop_price=D(99),
        leverage=1,
        isolated_wallet=D(100),
        liquidation_price=D(".5"),
    )
    case = family_case(spec, price=D(103), positions=(held,))
    case = _intent(
        case,
        action="MOVE_PROTECTION",
        trade_ref=TRADE_ID,
        entry_price=None,
        sizing=None,
        order_kind=None,
        time_in_force=None,
        leverage_request=None,
        margin_type_pref=None,
        protection={
            "stop": {"trigger_price": "98", "working_type": "MARK_PRICE"},
            "take_profits": [],
            "trailing": None,
        },
    )
    intent, inputs, limits, state, derived, policy = case
    assert policy.guard is not None
    assert type(policy.guard) is GuardFacts
    assert policy.guard_leverage is not None
    facts = policy.guard.venues[VenueId.BINANCE]
    facts = replace(facts, positions=(replace(facts.positions[0], x_pos_usd=D("-1.2574")),))
    policy = replace(
        policy,
        downward_multipliers=(D(".2"),),
        guard=replace(policy.guard, venues={VenueId.BINANCE: facts}),
        guard_leverage=policy.guard_leverage.model_copy(update={"max_leverage": 1}),
    )
    assert limits.initial_risk_fraction == D(".0025")
    assert Fraction(".0025") * Fraction(".2") * 10000 == 103 - 98 == 5
    answer = evaluate(intent, inputs, limits, state, derived, policy)
    assert answer.protection_approval is not None, answer.verdict.reason_codes
    assert answer.protection_approval.held_quantity == D(1)
    assert answer.protection_approval.held_leverage == 1
    assert verify_approval(intent, inputs, limits, state, derived, policy, answer)


def test_zero_effective_budget_refuses_an_add_even_with_locked_old_profit() -> None:
    spec = family_spec("BTC", ContractFamily.CRYPTO_PERPETUAL)
    held = make_position(
        quantity=D(1),
        entry_price=D(100),
        stop_price=D(102),
        leverage=1,
        isolated_wallet=D(100),
        liquidation_price=D(".5"),
    )
    case = family_case(spec, price=D(103), positions=(held,))
    case = _intent(
        case,
        action="ADD",
        trade_ref=TRADE_ID,
        leg=1,
        protection={
            "stop": {"trigger_price": "102", "working_type": "MARK_PRICE"},
            "take_profits": [],
            "trailing": None,
        },
    )
    intent, inputs, limits, state, derived, policy = case
    policy = replace(policy, downward_multipliers=(D(0),))
    # Room=budget-old_cost=0, old movement=-2, new movement=+1, costs=0.
    # The explicit zero-room branch must refuse rather than spend old profit.
    answer = evaluate(intent, inputs, limits, state, derived, policy)
    assert answer.verdict.reason_codes == (RiskCode.SIZE_BELOW_MINIMUM,)
    assert answer.approval is None


def test_quantity_search_never_revisits_a_candidate_at_one_leverage(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original = _EntryCase._fences
    visited: set[tuple[Decimal, int]] = set()

    def observe(case: _EntryCase, quantity: Decimal, leverage: int) -> None:
        candidate = quantity, leverage
        # Search shrinks an integer interval after every real evaluation.
        # A repeated point means no progress, rather than another cap value.
        assert candidate not in visited, "quantity search revisited a converged interval"
        visited.add(candidate)
        original(case, quantity, leverage)

    monkeypatch.setattr(_EntryCase, "_fences", observe)
    answer = _approved(_case())
    assert answer.approval is not None
    assert answer.approval.quantity == D(1)
    assert answer.approval.target_leverage == 1
    assert visited


@pytest.mark.parametrize("offset", [-1, 0, 1])
def test_economic_depth_age_includes_equality_when_the_gate_also_allows_it(
    offset: int,
) -> None:
    intent, inputs, limits, state, derived, policy = _case()
    assert policy.gate_policy is not None
    maximum = min(policy.book_terms.max_price_age_ns, policy.gate_policy.depth_snapshot_max_age_ns)
    assert maximum > 0
    # Tighten the economic age to meet the unchanged external gate, so neither masks equality.
    policy = replace(policy, book_terms=replace(policy.book_terms, max_price_age_ns=maximum))
    market = inputs.markets[0]
    assert market.liquidity.depth is not None
    depth = market.liquidity.depth.model_copy(
        update={"ask_notional": D(750), "as_of_utc_ns": NOW_UTC_NS - maximum - offset}
    )
    market = market.model_copy(
        update={"liquidity": market.liquidity.model_copy(update={"depth": depth})}
    )
    inputs = inputs.model_copy(update={"markets": (market,)})
    answer = evaluate(intent, inputs, limits, state, derived, policy)
    if offset > 0:
        assert answer.verdict.reason_codes == (RiskCode.LIQUIDITY_UNKNOWN,)
        assert answer.approval is None
    else:
        assert answer.approval is not None, answer.verdict.reason_codes
        assert answer.approval.quantity == D(".750")
