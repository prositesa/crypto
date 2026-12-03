"""Independent family, inverse, A9 and guard-tier examples for R9 sizing.

These expected quantities come from round cash inputs and Fraction formulas;
the production evaluator/verifier supply no expected cap or liquidation value.
"""

from dataclasses import replace
from decimal import Decimal
from fractions import Fraction

import pytest

from tests.unit.risk.family_support import LONG, SHORT, FamilyCase, family_case, family_spec
from tests.unit.risk.input_support import (
    make_pool,
    make_position,
    make_reservation,
    make_working_entry,
)
from tests.unit.risk.support import TRADE_ID, make_limits
from trader_domain.canonical_json import canonical_sha256
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.exchange_models import PositionDirection
from trader_domain.guard_wire import GuardFacts
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_evaluate import evaluate
from trader_domain.risk_inputs import BracketTier, HeldPosition, PoolBalance
from trader_domain.risk_intent import TradeIntent
from trader_domain.risk_limits import family_key
from trader_domain.risk_verdict import ApprovedOrderIntent, RiskVerdict, VerdictDecision
from trader_domain.risk_verify import verify_approval
from trader_domain.venues import VenueId

D = Decimal
INVERSE_FAMILIES = (ContractFamily.COIN_M_PERPETUAL, ContractFamily.COIN_M_DELIVERY)
ORDINARY_FAMILIES = (
    ContractFamily.CRYPTO_PERPETUAL,
    ContractFamily.QUARTERLY_DELIVERY,
    ContractFamily.TRADIFI_PERPETUAL,
)


@pytest.mark.parametrize("family", INVERSE_FAMILIES)
@pytest.mark.parametrize(
    ("coin", "price", "face"), [("BTC", "100000", "100"), ("ETH", "2500", "10")]
)
@pytest.mark.parametrize("side", [LONG, SHORT])
def test_inverse_btc_and_eth_use_their_own_usd_face_and_contract_grid(
    family: ContractFamily,
    coin: str,
    price: str,
    face: str,
    side: PositionDirection,
) -> None:
    case = family_case(family_spec(coin, family), price=D(price), direction=side)
    answer = evaluate(*case)
    assert answer.verdict.decision is VerdictDecision.APPROVED, answer.verdict.reason_codes
    assert answer.approval is not None
    assert Fraction(answer.approval.quantity) == Fraction(100) / Fraction(face)
    assert answer.verdict.approved_notional_usd == D(100)
    # Fees and funding are zero. A one-percent stop on 100 USD face costs one USD.
    assert answer.verdict.max_loss_fraction is not None
    assert Fraction(answer.verdict.max_loss_fraction) == Fraction(1, 10_000)
    assert answer.approval.target_leverage == 1
    assert verify_approval(*case, answer)


@pytest.mark.parametrize("family", ORDINARY_FAMILIES)
@pytest.mark.parametrize("side", [LONG, SHORT])
def test_ordinary_families_size_base_units_at_the_declared_limit(
    family: ContractFamily,
    side: PositionDirection,
) -> None:
    coin = "XAU" if family is ContractFamily.TRADIFI_PERPETUAL else "BTC"
    case = family_case(family_spec(coin, family), price=D(100), direction=side)
    answer = evaluate(*case)
    assert answer.verdict.decision is VerdictDecision.APPROVED, answer.verdict.reason_codes
    assert answer.approval is not None
    assert answer.approval.quantity == D(1)
    assert answer.verdict.approved_notional_usd is not None
    assert answer.verdict.max_loss_fraction is not None
    assert Fraction(answer.verdict.approved_notional_usd) == Fraction(1) * 100
    assert Fraction(answer.verdict.max_loss_fraction) == Fraction(1, 10_000)
    assert verify_approval(*case, answer)


@pytest.mark.parametrize(("coin", "price"), [("BTC", "100000"), ("ETH", "2500")])
def test_short_inverse_funding_uses_larger_adverse_rate_in_usd(
    coin: str,
    price: str,
) -> None:
    case = family_case(
        family_spec(coin, ContractFamily.COIN_M_PERPETUAL),
        price=D(price),
        direction=SHORT,
        predicted_rate=D("-.01"),
        last_rate=D("-.001"),
    )
    answer = evaluate(*case)
    assert answer.verdict.decision is VerdictDecision.APPROVED, answer.verdict.reason_codes
    assert answer.approval is not None
    # Per 100 USD face: 1 USD stop loss + 3 funding prints of 1 USD each.
    assert answer.verdict.max_loss_fraction is not None
    assert Fraction(answer.verdict.max_loss_fraction) == Fraction(4, 10_000)
    assert answer.verdict.approved_notional_usd == D(100)
    assert verify_approval(*case, answer)


@pytest.mark.parametrize("price", [D(80000), D(100000)])
def test_inverse_usd_loss_is_not_converted_again_at_the_coin_index(price: Decimal) -> None:
    case = family_case(family_spec("BTC", ContractFamily.COIN_M_PERPETUAL), price=price)
    answer = evaluate(*case)
    assert answer.approval is not None
    assert answer.approval.quantity == D(1)
    assert answer.verdict.approved_notional_usd == D(100)
    assert answer.verdict.max_loss_fraction == D(".0001")


def _collateral_wallets() -> tuple[PoolBalance, ...]:
    return (
        make_pool(wallet_balance=D(5000), margin_balance=D(5000), available_balance=D(5000)),
        make_pool(
            venue=ContractVenue.COIN_M,
            asset="BTC",
            wallet_balance=D(".05"),
            margin_balance=D(".05"),
            available_balance=D(".05"),
        ),
    )


@pytest.mark.parametrize(
    ("notional", "expected", "clipped"), [("1000", ".010", False), ("1100", ".010", True)]
)
def test_a9_same_sign_addition_is_exact_at_allowance_and_clips_one_quantity_step_above(
    notional: str,
    expected: str,
    *,
    clipped: bool,
) -> None:
    limits = make_limits(
        {
            "risk.limits.max_coin_collateral_fraction": D(".6"),
            "risk.limits.max_position_stress_fraction": D(".04"),
        }
    )
    case = family_case(
        family_spec("BTC", ContractFamily.CRYPTO_PERPETUAL),
        price=D(100000),
        notional=D(notional),
        pools=_collateral_wallets(),
        limits=limits,
    )
    answer = evaluate(*case)
    assert answer.approval is not None, answer.verdict.reason_codes
    assert answer.approval.quantity == D(expected)
    assert Fraction(".05") * 100000 + Fraction(answer.approval.quantity) * 100000 == 6000
    assert answer.verdict.decision is (
        VerdictDecision.APPROVED_CLIPPED if clipped else VerdictDecision.APPROVED
    )
    if clipped:
        assert answer.verdict.binding_constraint is RiskCode.LIMIT_COIN_COLLATERAL
    assert verify_approval(*case, answer)


def test_a9_collateral_over_its_allowance_refuses_an_addition_but_allows_a_hedge() -> None:
    limits = make_limits({"risk.limits.max_coin_collateral_fraction": D(".4")})
    spec = family_spec("BTC", ContractFamily.CRYPTO_PERPETUAL)
    long_case = family_case(
        spec, price=D(100000), notional=D(100), pools=_collateral_wallets(), limits=limits
    )
    rejected = evaluate(*long_case)
    assert rejected.verdict.decision is VerdictDecision.REJECTED
    assert rejected.verdict.reason_codes == (RiskCode.LIMIT_COIN_COLLATERAL,)
    short_case = family_case(
        spec,
        price=D(100000),
        direction=SHORT,
        notional=D(100),
        pools=_collateral_wallets(),
        limits=limits,
    )
    allowed = evaluate(*short_case)
    assert allowed.verdict.decision is VerdictDecision.APPROVED, allowed.verdict.reason_codes
    assert allowed.approval is not None
    assert verify_approval(*short_case, allowed)


def test_a9_coin_wallet_does_not_consume_unrelated_eth_cluster_or_stress_caps() -> None:
    spec = family_spec("ETH", ContractFamily.CRYPTO_PERPETUAL)
    btc = family_spec("BTC", ContractFamily.CRYPTO_PERPETUAL)
    case = family_case(
        spec,
        price=D(2500),
        extra_specs=(btc,),
        prices={"BTC": D(100000)},
        pools=_collateral_wallets(),
    )
    answer = evaluate(*case)
    assert answer.verdict.decision is VerdictDecision.APPROVED, answer.verdict.reason_codes
    assert answer.approval is not None
    assert answer.approval.quantity == D(".040")
    assert verify_approval(*case, answer)


def test_a9_zero_collateral_delta_still_keeps_the_inverse_hedge_in_ordinary_net_caps() -> None:
    eth = family_spec("ETH", ContractFamily.CRYPTO_PERPETUAL)
    btc = family_spec("BTC", ContractFamily.COIN_M_PERPETUAL)
    held = make_position(
        symbol=btc.symbol,
        venue=btc.venue,
        direction=SHORT,
        quantity=D(50),
        entry_price=D(100000),
        leverage=20,
        isolated_wallet=D(".0025"),
        margin_asset="BTC",
        stop_price=D(101000),
        liquidation_price=D(104000),
    )
    limits = make_limits({"risk.limits.max_net_exposure_fraction": D(".1")})
    case = family_case(
        eth,
        price=D(2500),
        direction=SHORT,
        extra_specs=(btc,),
        prices={"BTC": D(100000)},
        pools=_collateral_wallets(),
        positions=(held,),
        limits=limits,
    )
    # D_c is zero, so its allowance cannot catch a missing ordinary hedge delta.
    assert (Fraction(".05") - 50 * 100 / Fraction(100000)) * 100000 == 0
    ordinary_after = -Fraction(50 * 100) - 100
    assert abs(ordinary_after) > Fraction(".1") * 10000
    answer = evaluate(*case)
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert answer.verdict.reason_codes == (RiskCode.LIMIT_ACCOUNT_EXPOSURE,)


def _tier_boundary_case() -> FamilyCase:
    spec = family_spec("BTC", ContractFamily.CRYPTO_PERPETUAL).model_copy(
        update={"step": D(1), "min_qty": D(1), "market_step": D(1), "market_min_qty": D(1)}
    )
    limits = make_limits(
        {
            "risk.limits.max_leverage": 20,
            family_key(ContractFamily.CRYPTO_PERPETUAL, "max_leverage"): 20,
            family_key(ContractFamily.QUARTERLY_DELIVERY, "max_leverage"): 20,
            family_key(ContractFamily.TRADIFI_PERPETUAL, "max_leverage"): 20,
            family_key(ContractFamily.COIN_M_PERPETUAL, "max_leverage"): 20,
            family_key(ContractFamily.COIN_M_DELIVERY, "max_leverage"): 20,
            "risk.limits.min_liq_distance_fraction": D(".01"),
        }
    )
    intent, inputs, limits, state, derived, policy = family_case(
        spec, price=D(100), notional=D(1000), limits=limits
    )
    first = BracketTier(
        floor=D(0), cap=D(1050), maint_margin_ratio=D(".005"), cum=D(0), max_leverage=50
    )
    second = BracketTier(
        floor=D(1050), cap=D("1e12"), maint_margin_ratio=D(".01"), cum=D("5.25"), max_leverage=50
    )
    table = inputs.brackets[0].model_copy(update={"tiers": (first, second)})
    inputs = inputs.model_copy(update={"brackets": (table,)})
    assert policy.guard is not None
    assert policy.guard_leverage is not None
    policy = replace(
        policy,
        fence_margin=D(0),
        guard=replace(policy.guard, headroom_gap_usd=D("51.2")),
        guard_leverage=policy.guard_leverage.model_copy(
            update={
                "m_eff": D(".005"),
                "max_leverage": 21,
                "bracket_sha256": canonical_sha256(table.model_dump()),
            }
        ),
    )
    return intent, inputs, limits, state, derived, policy


def test_g7_bound_notional_exactly_at_next_tier_rejects_stale_smaller_maintenance() -> None:
    case = _tier_boundary_case()
    # Entry N=1,000 is tier 1, but G7's bound N*(1+1/L)=1,050 is tier 2.
    assert Fraction(10 * 100) * (1 + Fraction(1, 20)) == 1050
    correct_maximum = (1 - Fraction(4, 100)) // (Fraction(4, 100) + Fraction(1, 100))
    assert correct_maximum == 19
    answer = evaluate(*case)
    assert answer.approval is not None, answer.verdict.reason_codes
    assert answer.approval.quantity == D(9)
    assert answer.approval.target_leverage == 18
    assert verify_approval(*case, answer)


def test_independent_verifier_rejects_a_resealed_full_size_order_with_the_wrong_bound_tier() -> (
    None
):
    case = _tier_boundary_case()
    answer = evaluate(*case)
    assert answer.approval is not None
    verdict = RiskVerdict.model_validate(
        {
            **answer.verdict.model_dump(),
            "decision": VerdictDecision.APPROVED,
            "reason_codes": (),
            "binding_constraint": None,
            "approved_quantity": D(10),
            "approved_notional_usd": D(1000),
            "approved_notional_fraction": D(".1"),
            "effective_leverage": 20,
            "max_loss_fraction": D(".001"),
            "liq_price_estimate": D("95.48"),
            "liq_distance_fraction": D(".0452"),
            "liq_required_fraction": D(".04"),
        }
    )
    approval = ApprovedOrderIntent.model_validate(
        {
            **answer.approval.model_dump(),
            "verdict_hash": verdict.verdict_hash,
            "quantity": D(10),
            "target_leverage": 20,
        }
    ).sealed()
    forged = answer.model_copy(update={"verdict": verdict, "approval": approval})
    assert not verify_approval(*case, forged)


@pytest.mark.parametrize(("wallet", "allowed"), [("1", False), ("5", True)])
def test_add_liquidation_uses_actual_held_wallet_plus_only_the_new_initial_margin(
    wallet: str,
    *,
    allowed: bool,
) -> None:
    spec = family_spec("BTC", ContractFamily.CRYPTO_PERPETUAL).model_copy(
        update={"max_qty": D(1), "market_max_qty": D(1)}
    )
    held = make_position(
        quantity=D(1),
        entry_price=D(100),
        stop_price=D(99),
        leverage=20,
        isolated_wallet=D(wallet),
        liquidation_price=D("99.5"),
    )
    limits = make_limits(
        {
            "risk.limits.max_leverage": 20,
            family_key(ContractFamily.CRYPTO_PERPETUAL, "max_leverage"): 20,
            family_key(ContractFamily.QUARTERLY_DELIVERY, "max_leverage"): 20,
            family_key(ContractFamily.TRADIFI_PERPETUAL, "max_leverage"): 20,
            family_key(ContractFamily.COIN_M_PERPETUAL, "max_leverage"): 20,
            family_key(ContractFamily.COIN_M_DELIVERY, "max_leverage"): 20,
            "risk.limits.min_liq_distance_fraction": D(".01"),
        }
    )
    intent, inputs, limits, state, derived, policy = family_case(
        spec, price=D(100), notional=D(1000), positions=(held,), limits=limits
    )
    intent = TradeIntent.model_validate(
        {**intent.model_dump(mode="json"), "action": "ADD", "trade_ref": TRADE_ID, "leg": 1}
    )
    # An ADD of one unit deposits 100/20=5 USD. Previously posted margin is
    # the observed wallet, not the five USD originally posted at entry.
    actual_wallet = Fraction(wallet) + Fraction(100, 20)
    lp = (Fraction(2 * 100) - actual_wallet) / (2 * (1 - Fraction(5, 1000)))
    assert ((100 - lp) / 100 >= Fraction(4, 100)) is allowed
    answer = evaluate(intent, inputs, limits, state, derived, policy)
    if allowed:
        assert answer.approval is not None, answer.verdict.reason_codes
        assert answer.approval.quantity == D(1)
        assert answer.approval.target_leverage == held.leverage == 20
        assert verify_approval(intent, inputs, limits, state, derived, policy, answer)
    else:
        assert answer.verdict.decision is VerdictDecision.REJECTED
        assert answer.verdict.reason_codes == (RiskCode.LIMIT_LIQUIDATION_BUFFER,)
        assert answer.approval is None


@pytest.mark.parametrize(("notional", "quantity"), [("100", None), ("200", "1")])
def test_add_whole_trade_stop_risk_consumes_the_same_effective_budget(
    notional: str, quantity: str | None
) -> None:
    spec = family_spec("BTC", ContractFamily.CRYPTO_PERPETUAL)
    held = make_position(
        quantity=D(1),
        entry_price=D(100),
        stop_price=D(99),
        leverage=1,
        isolated_wallet=D(100),
        liquidation_price=D(".5"),
    )
    intent, inputs, limits, state, derived, policy = family_case(
        spec, price=D(100), notional=D(notional), positions=(held,)
    )
    intent = TradeIntent.model_validate(
        {**intent.model_dump(mode="json"), "action": "ADD", "trade_ref": TRADE_ID, "leg": 1}
    )
    # Zero costs: each base unit loses exactly one dollar at S=99. RK-46
    # gives the whole trade the request's budget, rather than each new leg.
    budget = Fraction(notional) / 100
    answer = evaluate(intent, inputs, limits, state, derived, policy)
    if quantity is None:
        assert budget == 1
        assert answer.verdict.decision is VerdictDecision.REJECTED
        assert answer.approval is None
    else:
        assert answer.approval is not None, answer.verdict.reason_codes
        assert answer.approval.quantity == D(quantity)
        assert Fraction(held.quantity) + Fraction(answer.approval.quantity) == budget == 2
        assert verify_approval(intent, inputs, limits, state, derived, policy, answer)


def _widening_case(*, old_stop: Decimal, old_x: Decimal, headroom: Decimal) -> FamilyCase:
    spec = family_spec("BTC", ContractFamily.CRYPTO_PERPETUAL)
    held = make_position(
        quantity=D(1),
        entry_price=D(100),
        stop_price=old_stop,
        leverage=1,
        isolated_wallet=D(100),
        liquidation_price=D(".5"),
    )
    intent, inputs, limits, state, derived, policy = family_case(
        spec, price=D(103), positions=(held,)
    )
    intent = TradeIntent.model_validate(
        {
            **intent.model_dump(mode="json"),
            "action": "MOVE_PROTECTION",
            "trade_ref": TRADE_ID,
            "entry_price": None,
            "sizing": None,
            "order_kind": None,
            "time_in_force": None,
            "leverage_request": None,
            "margin_type_pref": None,
            "protection": {
                "stop": {"trigger_price": "98", "working_type": "MARK_PRICE"},
                "take_profits": [],
                "trailing": None,
            },
        }
    )
    assert policy.guard is not None
    assert type(policy.guard) is GuardFacts
    facts = policy.guard.venues[VenueId.BINANCE]
    facts = replace(
        facts,
        positions=(replace(facts.positions[0], s_star=old_stop, x_pos_usd=old_x),),
        headroom_daily_usd=headroom,
        headroom_drawdown_usd=headroom,
    )
    policy = replace(
        policy,
        guard=replace(policy.guard, venues={VenueId.BINANCE: facts}, headroom_total_usd=headroom),
    )
    return intent, inputs, limits, state, derived, policy


@pytest.mark.parametrize(
    ("old_stop", "old_x", "headroom", "allowed"),
    [("102", "1.7348", "1", False), ("102", "1.7348", "3", True), ("99", "-1.2574", "1.1", True)],
)
def test_g9_widening_credits_old_stop_loss_but_never_old_profit(
    old_stop: str, old_x: str, headroom: str, *, allowed: bool
) -> None:
    case = _widening_case(old_stop=D(old_stop), old_x=D(old_x), headroom=D(headroom))
    # Exit-only X is signed PnL. A profitable old stop consumes zero A; it
    # cannot finance the new loss after a widening crosses the entry price.
    fee, slip = Fraction(6, 10000), Fraction(2, 1000)
    old_signed = Fraction(old_stop) - 100 - (fee + slip) * Fraction(old_stop)
    new_signed = Fraction(98) - 100 - (fee + slip) * 98
    assert old_signed == Fraction(old_x)
    old_loss, new_loss = max(Fraction(0), -old_signed), max(Fraction(0), -new_signed)
    w = Fraction(2) + fee * 198 + slip * 98
    bound = max(Fraction(0), w - old_loss)
    room = Fraction(headroom) * Fraction(98, 100)
    assert (bound <= room) is allowed
    # Independent pool oracle: max(0, losses+U) is 1-Lipschitz. Crediting
    # old_loss is conservative for every pool offset, including losing pools.
    for other_losses in (Fraction(0), Fraction(7), Fraction(100)):
        for pool_u in (Fraction(-110), Fraction(-5), Fraction(0), Fraction(12)):
            before = max(Fraction(0), old_loss + other_losses + pool_u)
            after = max(Fraction(0), new_loss + other_losses + pool_u)
            assert max(Fraction(0), after - before) <= bound
    answer = evaluate(*case)
    if allowed:
        assert answer.protection_approval is not None, answer.verdict.reason_codes
        assert verify_approval(*case, answer)
    else:
        assert new_loss > Fraction(headroom)
        assert answer.verdict.decision is VerdictDecision.REJECTED
        assert answer.verdict.reason_codes == (RiskCode.CEILING_HEADROOM,)
        assert answer.protection_approval is None


def test_g9_loss_improvement_cannot_pay_for_a_larger_next_funding_print() -> None:
    spec = family_spec("BTC", ContractFamily.CRYPTO_PERPETUAL).model_copy(
        update={"max_qty": D(1), "market_max_qty": D(1)}
    )
    held = make_position(
        quantity=D(1),
        entry_price=D(100),
        stop_price=D(99),
        leverage=1,
        isolated_wallet=D(100),
        liquidation_price=D(".5"),
    )
    intent, inputs, limits, state, derived, policy = family_case(
        spec, price=D(100), notional=D(1000), positions=(held,), predicted_rate=D(".01")
    )
    intent = TradeIntent.model_validate(
        {**intent.model_dump(mode="json"), "action": "ADD", "trade_ref": TRADE_ID, "leg": 1}
    )
    assert policy.guard is not None
    assert type(policy.guard) is GuardFacts
    facts = policy.guard.venues[VenueId.BINANCE]
    facts = replace(
        facts,
        positions=(replace(facts.positions[0], whole_cover=False, x_pos_usd=D(-100)),),
        headroom_daily_usd=D(".5"),
        headroom_drawdown_usd=D(".5"),
    )
    policy = replace(
        policy,
        guard=replace(policy.guard, venues={VenueId.BINANCE: facts}, headroom_total_usd=D(".5")),
    )
    # Old pool U=-100 offsets the uncovered loss. Covering it can lower A
    # without releasing cash for funding: even a minimum ADD leaves the held
    # leg's new 1 USD print, above the .49 USD available after fence margin.
    old_a = max(0, Fraction(100) - 100)
    new_a = max(0, Fraction(3) - 100)
    assert old_a == new_a == 0
    assert Fraction(100) * Fraction(".01") > Fraction(".5") * Fraction(".98")
    answer = evaluate(intent, inputs, limits, state, derived, policy)
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert answer.verdict.reason_codes == (RiskCode.CEILING_HEADROOM,)
    assert answer.approval is None


def test_inverse_non_round_held_entry_does_not_block_an_unrelated_ordinary_entry() -> None:
    btc = family_spec("BTC", ContractFamily.COIN_M_PERPETUAL)
    eth = family_spec("ETH", ContractFamily.CRYPTO_PERPETUAL)
    held = make_position(
        symbol=btc.symbol,
        venue=btc.venue,
        margin_asset="BTC",
        quantity=D(1),
        entry_price=D(82760),
        stop_price=D(81000),
        leverage=1,
        isolated_wallet=D(".0013"),
        liquidation_price=D(40000),
    )
    pools = (
        make_pool(wallet_balance=D(9000), margin_balance=D(9000), available_balance=D(9000)),
        make_pool(
            venue=btc.venue,
            asset="BTC",
            wallet_balance=D(".01"),
            margin_balance=D(".01"),
            available_balance=D(".01"),
        ),
    )
    case = family_case(
        eth,
        price=D(2500),
        extra_specs=(btc,),
        prices={"BTC": D(100000)},
        pools=pools,
        positions=(held,),
    )
    signed_delta = Fraction(100 * 100000, 82760)
    assert signed_delta.denominator % 5
    assert signed_delta.denominator % 2
    answer = evaluate(*case)
    assert answer.verdict.decision is VerdictDecision.APPROVED, answer.verdict.reason_codes
    assert answer.approval is not None
    assert answer.approval.quantity == D(".040")
    assert verify_approval(*case, answer)


@pytest.mark.parametrize("quantity", [D(1), D(3)])
def test_inverse_non_round_held_delta_per_unit_allows_whole_position_management(
    quantity: Decimal,
) -> None:
    btc = family_spec("BTC", ContractFamily.COIN_M_PERPETUAL)
    held = make_position(
        symbol=btc.symbol,
        venue=btc.venue,
        margin_asset="BTC",
        quantity=quantity,
        entry_price=D(82760),
        stop_price=D(82500),
        leverage=1,
        isolated_wallet=D(".004"),
        liquidation_price=D(40000),
    )
    pools = (
        make_pool(wallet_balance=D(9170), margin_balance=D(9170), available_balance=D(9170)),
        make_pool(
            venue=btc.venue,
            asset="BTC",
            wallet_balance=D(".01"),
            margin_balance=D(".01"),
            available_balance=D(".01"),
        ),
    )
    intent, inputs, limits, state, derived, policy = family_case(
        btc, price=D(83000), positions=(held,), pools=pools
    )
    intent = TradeIntent.model_validate(
        {
            **intent.model_dump(mode="json"),
            "action": "MOVE_PROTECTION",
            "trade_ref": TRADE_ID,
            "entry_price": None,
            "sizing": None,
            "order_kind": None,
            "time_in_force": None,
            "leverage_request": None,
            "margin_type_pref": None,
            "protection": {
                "stop": {"trigger_price": "82000", "working_type": "MARK_PRICE"},
                "take_profits": [],
                "trailing": None,
            },
        }
    )
    answer = evaluate(intent, inputs, limits, state, derived, policy)
    assert answer.protection_approval is not None, answer.verdict.reason_codes
    assert answer.protection_approval.held_quantity == quantity
    assert verify_approval(intent, inputs, limits, state, derived, policy, answer)


@pytest.mark.parametrize("baseline", ["none", "working", "dispatched", "uncovered"])
def test_inverse_collateral_delta_uses_every_published_low_stop_once(baseline: str) -> None:
    btc = family_spec("BTC", ContractFamily.COIN_M_PERPETUAL)
    delivery = family_spec("BTC", ContractFamily.COIN_M_DELIVERY)
    held: tuple[HeldPosition, ...] = ()
    if baseline == "uncovered":
        held = (
            make_position(
                symbol=delivery.symbol,
                venue=delivery.venue,
                margin_asset="BTC",
                quantity=D(1),
                entry_price=D(100000),
                stop_price=None,
                leverage=1,
                isolated_wallet=D(".001"),
                liquidation_price=D(90000),
            ),
        )
    intent, inputs, limits, state, derived, policy = family_case(
        btc, price=D(100000), extra_specs=(delivery,), positions=held
    )
    if baseline == "working":
        entry = make_working_entry(
            symbol=delivery.symbol,
            venue=delivery.venue,
            quantity=D(1),
            price=D(100000),
            stop_price=D(90000),
        )
        account = inputs.accounts[0].model_copy(update={"working_entries": (entry,)})
        inputs = inputs.model_copy(update={"accounts": (account,)})
    elif baseline == "dispatched":
        reservation = make_reservation(
            symbol=delivery.symbol,
            venue=delivery.venue,
            margin_asset="BTC",
            quantity=D(1),
            entry_price=D(100000),
            stop_price=D(90000),
            margin=D(".001"),
            dispatched=True,
        )
        inputs = inputs.model_copy(update={"reservations": (reservation,)})
    assert policy.guard is not None
    assert type(policy.guard) is GuardFacts
    facts = policy.guard.venues[VenueId.BINANCE]
    facts = replace(
        facts,
        headroom_daily_usd=D(2),
        headroom_drawdown_usd=D(2),
        pending_entries=1 if baseline in {"working", "dispatched"} else 0,
    )
    policy = replace(
        policy,
        guard=replace(policy.guard, venues={VenueId.BINANCE: facts}, headroom_total_usd=D(2)),
    )
    # At I=100000, C=.01, a=.002, S_new=99000: unpublished-only K=10.02.
    # A published long already reaches 90000, so K_before=K_after=100.20.
    old_stop = 100000 if baseline == "none" else 90000
    before = Fraction(".01") * (100000 - old_stop) * Fraction("1.002")
    after = Fraction(".01") * (100000 - min(old_stop, 99000)) * Fraction("1.002")
    assert after - before == (Fraction("10.02") if baseline == "none" else 0)
    answer = evaluate(intent, inputs, limits, state, derived, policy)
    if baseline == "none":
        assert answer.verdict.decision is VerdictDecision.REJECTED
        assert answer.verdict.reason_codes == (RiskCode.CEILING_HEADROOM,)
        assert answer.approval is None
    else:
        assert answer.approval is not None, answer.verdict.reason_codes
        assert answer.approval.quantity == D(1)
        assert verify_approval(intent, inputs, limits, state, derived, policy, answer)
