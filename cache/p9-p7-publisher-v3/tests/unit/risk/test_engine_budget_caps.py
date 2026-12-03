"""R9 budget caps bind against explicit cash fixtures and Fraction oracles.

Prices are 100 USD, equity is 10,000 USD, fees/funding are zero and the stop
is 99. The .001 quantity grid therefore changes notional by exactly 0.10 USD.
No production sizing, exposure, stress or CVaR helper supplies an expectation.
"""

from collections.abc import Mapping
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction

import pytest

from tests.unit.risk.family_support import FamilyCase, family_case, family_spec
from tests.unit.risk.input_support import make_reservation
from tests.unit.risk.support import make_limits
from trader_domain.contract_family import ContractFamily
from trader_domain.guard_wire import CeilingKey
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_evaluate import evaluate
from trader_domain.risk_ports import GateAnswer
from trader_domain.risk_verdict import VerdictDecision
from trader_domain.risk_verify import verify_approval

D = Decimal
ZERO = D(0)
E = Fraction(10_000)
P = Fraction(100)
STEP = Fraction(1, 1000)
MOVE = Fraction(3, 10)


def _case(
    overrides: Mapping[str, object],
    *,
    reserved_notional: Decimal = ZERO,
) -> FamilyCase:
    btc = family_spec("BTC", ContractFamily.CRYPTO_PERPETUAL)
    eth = family_spec("ETH", ContractFamily.CRYPTO_PERPETUAL)
    intent, inputs, limits, state, derived, policy = family_case(
        btc,
        price=D(100),
        notional=D(1100),
        extra_specs=(eth,),
        prices={"ETH": D(100)},
        limits=make_limits(overrides),
    )
    if reserved_notional:
        reserve = make_reservation(
            symbol=eth.symbol,
            venue=eth.venue,
            quantity=reserved_notional / D(100),
            entry_price=D(100),
            stop_price=D(99),
            margin=reserved_notional / D(2),
            dispatched=False,
        )
        inputs = inputs.model_copy(update={"reservations": (reserve,)})
    return intent, inputs, limits, state, derived, policy


def _assert_clipped(
    case: FamilyCase, answer: GateAnswer, quantity: Fraction, code: RiskCode
) -> None:
    assert answer.approval is not None, answer.verdict.reason_codes
    assert answer.verdict.decision is VerdictDecision.APPROVED_CLIPPED
    assert answer.verdict.binding_constraint is code
    assert Fraction(answer.approval.quantity) == quantity
    assert answer.verdict.approved_notional_usd is not None
    assert Fraction(answer.verdict.approved_notional_usd) == quantity * P
    _assert_guard_room(case, quantity, answer.approval.target_leverage)
    assert verify_approval(*case, answer)


def _assert_guard_room(case: FamilyCase, quantity: Fraction, leverage: int) -> None:
    """Show that the ceiling guard is strictly inside its budgets in these cap examples."""
    _, inputs, _, _, _, policy = case
    assert policy.guard is not None
    assert policy.ceiling is not None
    guard, ceiling = policy.guard, policy.ceiling
    venue = inputs.accounts[0].venue_id
    facts = guard.venues[venue]
    fee, slip = Fraction(ceiling.f_v[venue]), Fraction(ceiling.slippage_allowance)
    unit_w = 1 + fee * (P + 99) + slip * 99
    reserved_q = sum((Fraction(row.quantity) for row in inputs.reservations), Fraction(0))
    reserved_margin = sum((Fraction(row.margin) for row in inputs.reservations), Fraction(0))
    rate = ceiling.values[CeilingKey.RISK_PER_TRADE]
    assert isinstance(rate, Decimal)
    rate_limit = min(Fraction(rate), Fraction(facts.steps.risk_per_trade))
    factor = 1 - Fraction(policy.fence_margin)
    assert unit_w * (quantity + reserved_q) < rate_limit * Fraction(facts.equity_guard_usd) * factor
    assert (
        unit_w * (quantity + reserved_q)
        < min(
            Fraction(facts.headroom_daily_usd),
            Fraction(facts.headroom_drawdown_usd),
            Fraction(guard.headroom_total_usd),
        )
        * factor
    )
    assert (
        quantity * P / leverage + reserved_margin + 2 * fee * P * (quantity + reserved_q)
        < Fraction(guard.headroom_gap_usd) * factor
    )
    assert not facts.canary.active
    assert not policy.fast
    assert guard.open_count + len(inputs.reservations) + 1 < guard.open_count_max


def _assert_one_step_over_refused(case: FamilyCase, answer: GateAnswer, quantity: Fraction) -> None:
    """Repair every seal, so the oracle exercises arithmetic rather than hash damage."""
    assert answer.approval is not None
    increased = quantity + STEP
    value = D(increased.numerator) / D(increased.denominator)
    assert Fraction(value) == increased
    verdict = answer.verdict.model_copy(
        update={
            "approved_quantity": value,
            "approved_notional_usd": value * D(100),
            "approved_notional_fraction": value / D(100),
        }
    )
    approval = answer.approval.model_copy(
        update={"quantity": value, "verdict_hash": verdict.verdict_hash}
    ).sealed()
    assert not verify_approval(*case, GateAnswer(verdict=verdict, approval=approval))


def test_position_stress_clips_at_the_lowest_feasible_leverage() -> None:
    case = _case(
        {
            # Explicit local leverage budget; do not rely on the HUMAN default50.
            "risk.limits.max_leverage": 5,
            "risk.limits.family.crypto_perpetual.max_leverage": 5,
            "risk.limits.family.quarterly_delivery.max_leverage": 5,
            "risk.limits.family.tradifi_perpetual.max_leverage": 5,
            "risk.limits.family.coin_m_perpetual.max_leverage": 5,
            "risk.limits.family.coin_m_delivery.max_leverage": 5,
            "risk.limits.max_position_stress_fraction": D(".02"),
        }
    )
    answer = evaluate(*case)
    budget = E * Fraction(".02")
    # With L<=5, one quantity unit consumes 100/5=20 USD of position stress.
    quantity = budget / (P * Fraction(1, 5))
    assert quantity == 10
    _assert_clipped(case, answer, quantity, RiskCode.LIMIT_STRESS_LOSS)
    assert answer.approval is not None
    assert answer.approval.target_leverage == 5
    assert quantity * P * min(MOVE, Fraction(1, 5)) == budget
    for lower in range(1, 5):
        assert quantity * P * min(MOVE, Fraction(1, lower)) > budget
    assert (quantity + STEP) * P * Fraction(1, 5) > budget
    # The separate leverage-free total stress and margin budgets have room.
    assert quantity * P * MOVE < E * Fraction(case[2].max_stress_loss_fraction)
    assert quantity * P / 5 < E * Fraction(case[2].max_margin_fraction)
    assert any(
        use.code is RiskCode.LIMIT_STRESS_LOSS
        and Fraction(use.used) == budget == Fraction(use.limit)
        and use.headroom_after == 0
        for use in answer.verdict.utilization
    )
    _assert_one_step_over_refused(case, answer, quantity)


@pytest.mark.parametrize("reserved", [D(500), D(600)])
def test_total_stress_reservations_consume_the_leverage_free_book_budget(reserved: Decimal) -> None:
    case = _case({"risk.limits.max_stress_loss_fraction": D(".03")}, reserved_notional=reserved)
    answer = evaluate(*case)
    budget = E * Fraction(".03")
    used = Fraction(reserved) * MOVE
    quantity = (budget - used) / (P * MOVE)
    assert quantity == (5 if reserved == 500 else 4)
    _assert_clipped(case, answer, quantity, RiskCode.LIMIT_STRESS_LOSS)
    assert answer.approval is not None
    assert answer.approval.target_leverage == 1
    assert used + quantity * P * MOVE == budget
    assert used + (quantity + STEP) * P * MOVE > budget
    assert quantity * P * MOVE < E * Fraction(case[2].max_position_stress_fraction)
    assert Fraction(reserved) / 2 + quantity * P < E * Fraction(case[2].max_margin_fraction)
    assert any(
        use.code is RiskCode.LIMIT_STRESS_LOSS
        and Fraction(use.used) == budget == Fraction(use.limit)
        and use.headroom_after == 0
        for use in answer.verdict.utilization
    )
    _assert_one_step_over_refused(case, answer, quantity)


def _margin_limits() -> Mapping[str, object]:
    # R1 requires gross <= L_max * margin. The ETH reservation uses real L=2
    # margin, leaving the gross/notional caps slack when remaining margin binds.
    return {
        "risk.limits.max_margin_fraction": D(".04"),
        "risk.limits.max_gross_exposure_fraction": D(".2"),
        "risk.limits.max_net_exposure_fraction": D(".2"),
        "risk.limits.max_position_notional_fraction": D(".2"),
        "risk.limits.max_position_stress_fraction": D(".04"),
    }


def test_margin_utilization_without_a_reservation_chooses_the_minimal_integer_leverage() -> None:
    case = _case(_margin_limits())
    answer = evaluate(*case)
    assert answer.verdict.decision is VerdictDecision.APPROVED, answer.verdict.reason_codes
    assert answer.approval is not None
    assert answer.approval.quantity == D(11)
    assert answer.approval.target_leverage == 3
    budget, notional = E * Fraction(".04"), Fraction(1100)
    assert notional / 3 < budget < notional / 2
    assert notional * MOVE < E * Fraction(case[2].max_position_stress_fraction)
    _assert_guard_room(case, Fraction(11), 3)
    assert verify_approval(*case, answer)


def test_reserved_margin_clips_quantity_with_other_exposure_budgets_slack() -> None:
    case = _case(
        {
            **_margin_limits(),
            # Match the independent L<=5 margin oracle below in this case only.
            "risk.limits.max_leverage": 5,
            "risk.limits.family.crypto_perpetual.max_leverage": 5,
            "risk.limits.family.quarterly_delivery.max_leverage": 5,
            "risk.limits.family.tradifi_perpetual.max_leverage": 5,
            "risk.limits.family.coin_m_perpetual.max_leverage": 5,
            "risk.limits.family.coin_m_delivery.max_leverage": 5,
        },
        reserved_notional=D(400),
    )
    answer = evaluate(*case)
    budget, used = E * Fraction(".04"), Fraction(200)
    quantity = (budget - used) * 5 / P
    assert quantity == 10
    _assert_clipped(case, answer, quantity, RiskCode.LIMIT_MARGIN_BUDGET)
    assert answer.approval is not None
    assert answer.approval.target_leverage == 5
    assert used + quantity * P / 5 == budget
    assert used + (quantity + STEP) * P / 5 > budget
    for lower in range(1, 5):
        assert used + quantity * P / lower > budget
    assert 400 + quantity * P < E * Fraction(case[2].max_gross_exposure_fraction)
    assert quantity * P < E * Fraction(case[2].max_position_notional_fraction)
    assert quantity * P / 5 < E * Fraction(case[2].max_position_stress_fraction)
    assert (400 + quantity * P) * MOVE < E * Fraction(case[2].max_stress_loss_fraction)
    assert any(
        use.code is RiskCode.LIMIT_MARGIN_BUDGET
        and Fraction(use.used) == budget == Fraction(use.limit)
        and use.headroom_after == 0
        for use in answer.verdict.utilization
    )
    _assert_one_step_over_refused(case, answer, quantity)


@pytest.mark.parametrize("reserved", [D(0), D(200)])
def test_historical_cvar_binds_exactly_and_counts_undispatched_reservations(
    reserved: Decimal,
) -> None:
    intent, inputs, limits, state, derived, policy = _case({}, reserved_notional=reserved)
    old_model = derived.cvar_model
    scenarios = replace(old_model.scenarios, moves=((D("-.5"), D("-.5")), (D(".5"), D(".5"))))
    derived = replace(
        derived,
        cvar_model=replace(old_model, scenarios=scenarios),
        scenario_set_hash=scenarios.scenario_set_hash,
    )
    case = intent, inputs, limits, state, derived, policy
    answer = evaluate(*case)
    budget, loss_rate = E * Fraction(".04"), Fraction(1, 2)
    quantity = (budget / loss_rate - Fraction(reserved)) / P
    assert quantity == (8 if reserved == 0 else 6)
    _assert_clipped(case, answer, quantity, RiskCode.LIMIT_CVAR)
    assert answer.approval is not None
    assert answer.approval.target_leverage == 1
    # Of two scenarios, ceil(.025*2)=1 is in the tail. The -50% row gives this
    # exact loss. The normal floor is <= 1.4*2.3378*.005*sum(abs(N)) < 400,
    # independently of correlation, so it cannot be the active CVaR term.
    total = Fraction(reserved) + quantity * P
    assert total * loss_rate == budget
    assert (total + STEP * P) * loss_rate > budget
    assert Fraction("1.4") * Fraction("2.3378") * Fraction(".005") * total < budget
    assert quantity * P * MOVE < E * Fraction(limits.max_position_stress_fraction)
    assert total * MOVE < E * Fraction(limits.max_stress_loss_fraction)
    assert Fraction(reserved) / 2 + quantity * P < E * Fraction(limits.max_margin_fraction)
    _assert_one_step_over_refused(case, answer, quantity)
