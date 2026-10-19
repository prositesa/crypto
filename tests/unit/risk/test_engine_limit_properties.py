"""Independent Fraction inequalities over R9 outputs (Phase 4 property file two)."""

from dataclasses import replace
from decimal import Decimal
from fractions import Fraction

from hypothesis import given
from hypothesis import strategies as st

from tests.unit.risk.engine_support import entry_case
from trader_domain.risk_evaluate import evaluate
from trader_domain.risk_verdict import VerdictDecision
from trader_domain.venues import VenueId

D = Decimal


@given(
    request=st.integers(min_value=1, max_value=5000), brake=st.integers(min_value=1, max_value=10)
)
def test_p1_every_approval_obeys_independent_core_and_guard_inequalities(
    request: int,
    brake: int,
) -> None:
    intent, inputs, limits, state, derived, policy = entry_case()
    fraction = D(request).scaleb(-6)
    assert intent.sizing is not None
    intent = intent.model_copy(
        update={"sizing": intent.sizing.model_copy(update={"value": fraction})}
    )
    policy = replace(policy, downward_multipliers=(D(brake) / D(10),))
    answer = evaluate(intent, inputs, limits, state, derived, policy)
    if answer.verdict.decision is VerdictDecision.REJECTED:
        assert answer.verdict.reason_codes
        assert answer.approval is None
        assert answer.verdict.approved_quantity is None
        return
    approval = answer.approval
    assert approval is not None
    assert approval.provenance is not None
    assert approval.entry_price is not None
    q = Fraction(approval.quantity)
    p = Fraction(approval.entry_price)
    s = Fraction(approval.provenance.declared_stop)
    spec, fees = inputs.instruments[0], inputs.fees[0]
    equity = Fraction(inputs.accounts[0].pools[0].wallet_balance)
    core_loss = q * (p - s + max(Fraction(0), Fraction(fees.taker_rate)) * (p + s))
    assert core_loss <= Fraction(fraction) * equity
    assert core_loss <= Fraction(limits.max_risk_per_trade_fraction) * equity
    assert (q / Fraction(spec.step)).denominator == 1
    assert Fraction(spec.min_qty) <= q <= Fraction(spec.max_qty)
    notional = q * p
    assert notional <= Fraction(limits.max_position_notional_fraction) * equity
    assert notional <= Fraction(limits.max_underlying_notional_fraction) * equity
    assert notional <= Fraction(limits.max_gross_exposure_fraction) * equity
    assert notional <= Fraction(limits.max_net_exposure_fraction) * equity
    assert notional / approval.target_leverage <= Fraction(limits.max_margin_fraction) * equity
    assert policy.ceiling is not None
    assert policy.guard is not None
    guard = policy.guard.venues[VenueId.BINANCE]
    fee = Fraction(policy.ceiling.f_v[VenueId.BINANCE])
    slip = Fraction(policy.ceiling.slippage_allowance)
    guard_loss = q * (abs(p - s) + fee * (p + s) + slip * s)
    allowed = min(
        Fraction(limits.max_risk_per_trade_fraction), Fraction(guard.steps.risk_per_trade)
    )
    assert guard_loss <= allowed * Fraction(guard.equity_guard_usd) * (
        1 - Fraction(policy.fence_margin)
    )
    distance = abs(p - s) / p
    assert policy.guard_leverage is not None
    bound = (1 - 4 * distance) // (4 * distance + Fraction(policy.guard_leverage.m_eff))
    assert approval.target_leverage <= min(50, bound)


@given(first=st.integers(min_value=1, max_value=10), second=st.integers(min_value=1, max_value=10))
def test_tightening_a_downward_multiplier_never_enlarges_quantity(first: int, second: int) -> None:
    intent, inputs, limits, state, derived, policy = entry_case()
    assert intent.sizing is not None
    intent = intent.model_copy(
        update={"sizing": intent.sizing.model_copy(update={"value": D("0.005")})}
    )
    factors = sorted((D(first) / D(10), D(second) / D(10)), reverse=True)
    before = evaluate(
        intent, inputs, limits, state, derived, replace(policy, downward_multipliers=(factors[0],))
    )
    after = evaluate(
        intent, inputs, limits, state, derived, replace(policy, downward_multipliers=(factors[1],))
    )
    assert (after.verdict.approved_quantity or D(0)) <= (before.verdict.approved_quantity or D(0))
