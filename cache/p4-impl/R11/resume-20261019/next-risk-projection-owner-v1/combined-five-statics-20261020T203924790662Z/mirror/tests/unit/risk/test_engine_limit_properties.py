"""Independent Fraction inequalities over R9 outputs (Phase 4 property file two)."""

from dataclasses import replace
from decimal import Decimal
from fractions import Fraction

from hypothesis import given
from hypothesis import strategies as st

from tests.unit.risk.engine_support import entry_case
from tests.unit.risk.input_support import make_outcome
from trader_domain.risk_evaluate import evaluate
from trader_domain.risk_sizing import kelly_cap, kelly_start, kelly_terms
from trader_domain.risk_state import KellyBucket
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


@given(gap=st.integers(min_value=40, max_value=100))
def test_p2_lowest_leverage_and_liquidation_buffer_have_fraction_oracles(gap: int) -> None:
    intent, inputs, limits, state, derived, policy = entry_case()
    assert policy.guard is not None
    assert policy.ceiling is not None
    policy = replace(policy, guard=replace(policy.guard, headroom_gap_usd=D(gap)))
    assert policy.ceiling is not None
    answer = evaluate(intent, inputs, limits, state, derived, policy)
    approval = answer.approval
    assert approval is not None
    assert approval.entry_price is not None
    q, p = Fraction(approval.quantity), Fraction(approval.entry_price)
    fee = Fraction(policy.ceiling.f_v[VenueId.BINANCE])
    gap_after_fees = Fraction(gap) * (1 - Fraction(policy.fence_margin)) - 2 * fee * q * p
    expected = max(1, -(-(q * p) // gap_after_fees))
    assert approval.target_leverage == expected
    # Independent isolated linear formula, first-tier MMR=.010 and cum=0.
    lp = p * (1 - Fraction(1, approval.target_leverage)) / (1 - Fraction("0.010"))
    stop = Fraction(approval.stop.trigger_price)
    assert inputs.markets[0].mark is not None
    assert lp < stop < Fraction(inputs.markets[0].mark.mark_price)
    required = max(
        (1 + Fraction(limits.min_liq_buffer_ratio)) * (p - stop) / p,
        Fraction(limits.min_liq_sigma_multiple) * Fraction("0.005"),
        Fraction(limits.min_liq_distance_fraction),
    )
    assert (p - lp) / p >= required


@given(losses=st.lists(st.integers(min_value=1, max_value=50), min_size=1, max_size=8))
def test_p4_more_losses_never_enlarge_risk_across_kelly_cold_start(losses: list[int]) -> None:
    intent, inputs, limits, state, derived, policy = entry_case()
    assert intent.sizing is not None
    intent = intent.model_copy(
        update={"sizing": intent.sizing.model_copy(update={"value": D("0.005")})}
    )
    terms = kelly_terms(limits, policy.method)
    began = inputs.now_utc_ns - 1000
    history = [
        make_outcome(
            trade_ref=f"trd_{index:026d}",
            r_net=D(1),
            pnl_net=D(1),
            opened_utc_ns=began,
            closed_utc_ns=began + index,
        )
        for index in range(1, terms.n_min)
    ]
    bucket = kelly_start(terms, at_utc_ns=began, pooled_cap=None)
    previous = (D("Infinity"),) * 3
    for index in range(len(losses) + 1):
        if index:
            history.append(
                make_outcome(
                    trade_ref=f"trd_{terms.n_min + index:026d}",
                    risk_fraction=D(losses[index - 1]).scaleb(-4),
                    quantity=D("0.03"),
                    r_net=D(-1),
                    pnl_net=D(-10),
                    opened_utc_ns=began,
                    closed_utc_ns=began + terms.n_min + index,
                )
            )
        bucket = kelly_cap(
            bucket,
            history,
            terms=terms,
            now_utc_ns=inputs.now_utc_ns,
            at_closed_equity_high=False,
            pooled_cap=None,
        )
        state = state.model_copy(
            update={
                "kelly": (
                    KellyBucket(strategy_version_id=intent.strategy_version_id, state=bucket),
                ),
                "consecutive_losses": index,
            }
        )
        current_inputs = inputs.model_copy(update={"outcomes": tuple(history)})
        answer = evaluate(intent, current_inputs, limits, state, derived, policy)
        current = (
            answer.verdict.approved_quantity or D(0),
            answer.verdict.approved_notional_usd or D(0),
            answer.verdict.max_loss_fraction or D(0),
        )
        assert all(new <= old for new, old in zip(current, previous, strict=True))
        previous = current
