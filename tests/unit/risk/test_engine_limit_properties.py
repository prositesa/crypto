"""Independent Fraction inequalities over R9 outputs (Phase 4 property file two)."""

from dataclasses import replace
from decimal import Decimal
from fractions import Fraction

import pytest
from hypothesis import example, given
from hypothesis import strategies as st

from tests.unit.risk.engine_support import entry_case
from tests.unit.risk.input_support import make_outcome
from tests.unit.risk.support import PER_TRADE_KEY, make_limits
from trader_domain.guard_wire import CeilingKey, MarginMode
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_evaluate import DerivedInputs, EvaluationPolicy, evaluate
from trader_domain.risk_inputs import RiskInputs
from trader_domain.risk_intent import TradeIntent
from trader_domain.risk_limits import RiskLimitSet
from trader_domain.risk_ports import GateAnswer
from trader_domain.risk_sizing import kelly_cap, kelly_start, kelly_terms
from trader_domain.risk_state import KellyBucket, Rational, RiskState, WorkingLimits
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


# AMENDMENTS 6-7 (P4:1611, 1613, 1622, 1699): decide() reads min(working, ceiling) everywhere and
# its fence min(ceiling, guard step), so no approval exceeds a ceiling whatever the working values,
# even above the ceiling (R11 refuses those at load; decide() must not depend on that). The
# ceiling has two readers here: CeilingView in the fence and its M1 copy in the RiskLimitSet
# (P4:1686-1688). A cold-start Kelly cap is min(initial, M1 copy) <= that copy, so the copy can
# decide a size only under a Kelly bucket saved above it (the copy was cut after the bucket was
# saved); the cases draw both. The day and drawdown latches and brakes read min(working, copy)
# too, and the cases draw a peak above the day start, so the drawdown is not just the day's loss.

_Case = tuple[TradeIntent, RiskInputs, RiskLimitSet, RiskState, DerivedInputs, EvaluationPolicy]

# Shares in (0, 1] on two exact grids: hundred-thousandths up to 1 %, where they bind near the
# 0.001 minimum quantity of entry_case, and thousandths up to 1, far above every ceiling.
_SHARES = st.one_of(
    st.integers(min_value=1, max_value=1000).map(lambda n: D(n).scaleb(-5)),
    st.integers(min_value=1, max_value=1000).map(lambda n: D(n).scaleb(-3)),
)
# His risk-per-trade ceiling is at most 10 % (AMENDMENT 7).
_CEILINGS = st.one_of(
    st.integers(min_value=1, max_value=1000).map(lambda n: D(n).scaleb(-5)),
    st.integers(min_value=1, max_value=100).map(lambda n: D(n).scaleb(-3)),
)
_WORKING = st.builds(
    WorkingLimits,
    risk_per_trade=_SHARES,
    daily_loss=_SHARES,
    drawdown=_SHARES,
    fast=_SHARES,
    daily_pending=st.none() | _SHARES,
    drawdown_pending=st.none() | _SHARES,
)
_REQUESTS = st.integers(min_value=1, max_value=1000).map(lambda n: D(n).scaleb(-5))
# The state's loss since its day start. The grid straddles the 2 % daily copy; deep losses also
# straddle the 10 % drawdown copy.
_LOSSES = st.one_of(
    st.just(D(0)), st.integers(min_value=1, max_value=300).map(lambda n: D(n).scaleb(-4))
)
_DEEP_LOSSES = _LOSSES | st.integers(min_value=1, max_value=30).map(lambda n: D(n).scaleb(-2))
# The drawdown the state already had at its day start (its peak lies above the day start). The
# grid straddles the 3 % start of the drawdown brake and the 10 % drawdown copy.
_AT_PEAK = D(0)
_PRIORS = st.just(_AT_PEAK) | st.integers(min_value=1, max_value=120).map(lambda n: D(n).scaleb(-3))
# The limit set's M1 copy of the risk-per-trade ceiling cut below the registry's .5 % (None keeps
# the registry set): from its .25 % initial fraction down to .015 %, about where the .001 minimum
# quantity stops fitting, so most saved Kelly caps lie above it.
_PER_TRADE_COPIES = st.none() | st.integers(min_value=15, max_value=250).map(
    lambda n: D(n).scaleb(-5)
)
# The cap of a Kelly bucket saved under the registry limit set (at most its .5 % copy), or None
# for a cold start.
_SAVED_KELLY = st.none() | st.integers(min_value=1, max_value=500).map(lambda n: D(n).scaleb(-5))
_ABOVE_EVERY_CEILING = WorkingLimits(
    risk_per_trade=D(1),
    daily_loss=D(1),
    drawdown=D(1),
    fast=D(1),
    daily_pending=D(1),
    drawdown_pending=D(1),
)


def _bounded_case(  # noqa: PLR0913 - the drawn values, the last three keyword-only
    working: WorkingLimits,
    step: Decimal,
    ceiling: Decimal,
    request: Decimal,
    loss: Decimal,
    *,
    per_trade: Decimal | None = None,
    saved: Decimal | None = None,
    prior: Decimal = _AT_PEAK,
) -> _Case:
    """entry_case with the drawn working values, BINANCE risk step, risk ceiling and request;
    the state's NAV is marked ``loss`` below its day start, which lay ``prior`` below its peak.
    ``per_trade`` cuts the limit set's M1 copy (its initial and probe fractions follow it down) and
    ``saved`` is the cap of a Kelly bucket saved under the registry limit set."""
    intent, inputs, limits, state, derived, policy = entry_case()
    assert intent.sizing is not None
    assert policy.guard is not None
    assert policy.ceiling is not None
    intent = intent.model_copy(
        update={"sizing": intent.sizing.model_copy(update={"value": request})}
    )
    kelly: tuple[KellyBucket, ...] = ()
    if saved is not None:
        previous = make_limits(
            {
                "risk.limits.initial_risk_fraction": saved,
                "risk.limits.probe_risk_fraction": min(limits.probe_risk_fraction, saved),
            }
        )
        bucket = kelly_start(
            kelly_terms(previous, policy.method), at_utc_ns=inputs.now_utc_ns - 1, pooled_cap=None
        )
        assert bucket.cap == saved
        kelly = (KellyBucket(strategy_version_id=intent.strategy_version_id, state=bucket),)
    if per_trade is not None:
        initial = min(limits.initial_risk_fraction, per_trade)
        limits = make_limits(
            {
                PER_TRADE_KEY: per_trade,
                "risk.limits.initial_risk_fraction": initial,
                "risk.limits.probe_risk_fraction": min(limits.probe_risk_fraction, initial),
            }
        )
    equity = state.ledger.equity
    peak = Rational.of(1 / (1 - Fraction(prior)))
    ledger = state.ledger.mark(equity - equity * loss)
    state = state.model_copy(
        update={
            "working": working,
            "kelly": kelly,
            "ledger": ledger.model_copy(update={"hwm_nav": peak, "hwm_closed_nav": peak}),
        }
    )
    venue = policy.guard.venues[VenueId.BINANCE]
    steps = replace(venue.steps, risk_per_trade=step)
    values: dict[CeilingKey, Decimal | MarginMode] = {
        **policy.ceiling.values,
        CeilingKey.RISK_PER_TRADE: ceiling,
    }
    policy = replace(
        policy,
        guard=replace(policy.guard, venues={VenueId.BINANCE: replace(venue, steps=steps)}),
        ceiling=replace(policy.ceiling, values=values),
    )
    return intent, inputs, limits, state, derived, policy


def _assert_inside_the_lowest_bound(
    answer: GateAnswer,
    case: _Case,
    *,
    working: WorkingLimits,
    step: Decimal,
    ceiling: Decimal,
) -> None:
    """The oracle of one approval, from the drawn values only."""
    _, inputs, limits, _, _, policy = case
    approval = answer.approval
    assert approval is not None
    assert answer.verdict.approved_quantity == approval.quantity
    assert approval.entry_price is not None
    assert approval.provenance is not None
    assert policy.guard is not None
    assert policy.ceiling is not None
    q, p = Fraction(approval.quantity), Fraction(approval.entry_price)
    s = Fraction(approval.provenance.declared_stop)
    equity = Fraction(inputs.accounts[0].pools[0].wallet_balance)
    guard_equity = Fraction(policy.guard.venues[VenueId.BINANCE].equity_guard_usd)
    taker = max(Fraction(0), Fraction(inputs.fees[0].taker_rate))
    fee = Fraction(policy.ceiling.f_v[VenueId.BINANCE])
    slip = Fraction(policy.ceiling.slippage_allowance)
    # The GTC entry pays the taker fee both ways, and the fence charges fee >= taker plus slip >= 0,
    # so this core loss is a lower bound of the loss each layer limits.
    assert taker <= fee
    assert slip >= 0
    core_loss = q * (abs(p - s) + taker * (p + s))
    guard_loss = q * (abs(p - s) + fee * (p + s) + slip * s)
    lowest = min(
        Fraction(working.risk_per_trade),
        Fraction(step),
        Fraction(ceiling),
        Fraction(limits.max_risk_per_trade_fraction),
    )
    assert core_loss <= lowest * min(equity, guard_equity)
    core_cap = min(Fraction(working.risk_per_trade), Fraction(limits.max_risk_per_trade_fraction))
    assert core_loss <= core_cap * equity
    fence_cap = min(Fraction(ceiling), Fraction(step))
    assert guard_loss <= fence_cap * guard_equity * (1 - Fraction(policy.fence_margin))


def _assert_the_latches_read_the_lowest_limit(
    answer: GateAnswer, case: _Case, *, working: WorkingLimits, loss: Decimal, prior: Decimal
) -> None:
    """The oracle of every answer, approved or not: the day and drawdown latches refuse exactly
    when the loss reaches min(working, ceiling copy), each with its own code. No answer is the
    verifier's CALC_FAILURE, which is what an engine latch or brake reading a looser limit than
    the verifier's min(working, copy) produces."""
    limits = case[2]
    codes = set(answer.verdict.reason_codes)
    drawdown = 1 - (1 - Fraction(loss)) * (1 - Fraction(prior))
    day = Fraction(loss) >= min(Fraction(working.daily_loss), Fraction(limits.daily_loss_fraction))
    deep = drawdown >= min(Fraction(working.drawdown), Fraction(limits.max_drawdown_fraction))
    assert RiskCode.CALC_FAILURE not in codes
    assert (RiskCode.LIMIT_DAILY_LOSS in codes) is day
    assert (RiskCode.LIMIT_DRAWDOWN in codes) is deep


@given(
    working=_WORKING,
    step=_SHARES,
    ceiling=_CEILINGS,
    request=_REQUESTS,
    loss=_LOSSES,
    per_trade=_PER_TRADE_COPIES,
    saved=_SAVED_KELLY,
    prior=_PRIORS,
)
@example(
    working=_ABOVE_EVERY_CEILING,
    step=D("0.005"),
    ceiling=D("0.1"),
    request=D("0.005"),
    loss=D("0.019"),
    per_trade=None,
    saved=None,
    prior=D(0),
)
# The M1 copy cut to .1 % under a .5 % Kelly bucket saved before the cut: with every working value
# at 1 and the guard step and ceiling far above, that copy alone is the lowest bound.
@example(
    working=_ABOVE_EVERY_CEILING,
    step=D("0.05"),
    ceiling=D("0.1"),
    request=D("0.01"),
    loss=D(0),
    per_trade=D("0.001"),
    saved=D("0.005"),
    prior=D(0),
)
# A .5 % day loss reaches half the .8 % working daily limit (the day brake), not half the 2 % copy.
@example(
    working=_ABOVE_EVERY_CEILING.model_copy(update={"daily_loss": D("0.008")}),
    step=D("0.005"),
    ceiling=D("0.1"),
    request=D("0.005"),
    loss=D("0.005"),
    per_trade=None,
    saved=None,
    prior=D(0),
)
def test_amd6_every_approval_obeys_min_of_working_guard_step_and_ceiling(  # noqa: PLR0913
    *,
    working: WorkingLimits,
    step: Decimal,
    ceiling: Decimal,
    request: Decimal,
    loss: Decimal,
    per_trade: Decimal | None,
    saved: Decimal | None,
    prior: Decimal,
) -> None:
    case = _bounded_case(
        working, step, ceiling, request, loss, per_trade=per_trade, saved=saved, prior=prior
    )
    answer = evaluate(*case)
    _assert_the_latches_read_the_lowest_limit(answer, case, working=working, loss=loss, prior=prior)
    if answer.approval is None:
        assert answer.verdict.decision is VerdictDecision.REJECTED
        assert answer.verdict.reason_codes
        assert answer.verdict.approved_quantity is None
        return
    _assert_inside_the_lowest_bound(answer, case, working=working, step=step, ceiling=ceiling)


@given(
    working=_WORKING,
    step=_SHARES,
    ceiling=_CEILINGS,
    request=_REQUESTS,
    loss=_DEEP_LOSSES,
    per_trade=_PER_TRADE_COPIES,
    saved=_SAVED_KELLY,
    prior=_PRIORS,
)
@example(
    working=_ABOVE_EVERY_CEILING,
    step=D("0.005"),
    ceiling=D("0.1"),
    request=D("0.005"),
    loss=D("0.025"),
    per_trade=None,
    saved=None,
    prior=D(0),
)
@example(
    working=_ABOVE_EVERY_CEILING,
    step=D("0.005"),
    ceiling=D("0.1"),
    request=D("0.005"),
    loss=D("0.12"),
    per_trade=None,
    saved=None,
    prior=D(0),
)
# The clamp at the M1 copy decides this size (the case pinned in the property above).
@example(
    working=_ABOVE_EVERY_CEILING,
    step=D("0.05"),
    ceiling=D("0.1"),
    request=D("0.01"),
    loss=D(0),
    per_trade=D("0.001"),
    saved=D("0.005"),
    prior=D(0),
)
def test_amd6_a_working_value_above_its_ceiling_changes_no_answer(  # noqa: PLR0913
    *,
    working: WorkingLimits,
    step: Decimal,
    ceiling: Decimal,
    request: Decimal,
    loss: Decimal,
    per_trade: Decimal | None,
    saved: Decimal | None,
    prior: Decimal,
) -> None:
    """Clamping each working value at the ceiling copy decide() reads gives the same answer."""
    case = _bounded_case(
        working, step, ceiling, request, loss, per_trade=per_trade, saved=saved, prior=prior
    )
    intent, inputs, limits, state, derived, policy = case
    clamped = working.model_copy(
        update={
            "risk_per_trade": min(working.risk_per_trade, limits.max_risk_per_trade_fraction),
            "daily_loss": min(working.daily_loss, limits.daily_loss_fraction),
            "drawdown": min(working.drawdown, limits.max_drawdown_fraction),
        }
    )
    answer = evaluate(*case)
    _assert_the_latches_read_the_lowest_limit(answer, case, working=working, loss=loss, prior=prior)
    state = state.model_copy(update={"working": clamped})
    assert evaluate(intent, inputs, limits, state, derived, policy) == answer


@pytest.mark.parametrize(
    ("risk", "step", "ceiling", "per_trade", "saved"),
    [
        pytest.param(D("0.001"), D("0.005"), D("0.1"), None, None, id="working-lowest"),
        pytest.param(D("0.00025"), D("0.0002"), D("0.1"), None, None, id="guard-step-lowest"),
        pytest.param(D("0.00025"), D("0.005"), D("0.0002"), None, None, id="ceiling-lowest"),
        pytest.param(D(1), D("0.005"), D("0.1"), None, None, id="working-above-every-ceiling"),
        pytest.param(
            D(1),
            D("0.05"),
            D("0.1"),
            D("0.001"),
            D("0.005"),
            id="m1-copy-lowest-with-working-above-it",
        ),
    ],
)
def test_amd6_an_entry_is_approved_inside_whichever_bound_is_lowest(
    risk: Decimal,
    step: Decimal,
    ceiling: Decimal,
    per_trade: Decimal | None,
    saved: Decimal | None,
) -> None:
    """The property above is not vacuous: each bound can be the lowest of an approval."""
    working = WorkingLimits(risk_per_trade=risk)
    case = _bounded_case(working, step, ceiling, D("0.005"), D(0), per_trade=per_trade, saved=saved)
    answer = evaluate(*case)
    _assert_the_latches_read_the_lowest_limit(answer, case, working=working, loss=D(0), prior=D(0))
    _assert_inside_the_lowest_bound(answer, case, working=working, step=step, ceiling=ceiling)


def test_amd6_the_m1_copy_decides_the_size_under_a_kelly_bucket_saved_above_it() -> None:
    """With the copy cut to .1 % under a .5 % Kelly bucket saved before the cut and every working
    value at 1, the copy is strictly the lowest bound and it decides the size: the registry's .5 %
    copy approves more. A cold start could not show this (its Kelly cap is at most the copy)."""
    working, step, ceiling, request, saved = (
        _ABOVE_EVERY_CEILING,
        D("0.05"),
        D("0.1"),
        D("0.01"),
        D("0.005"),
    )
    case = _bounded_case(working, step, ceiling, request, D(0), per_trade=D("0.001"), saved=saved)
    copy = case[2].max_risk_per_trade_fraction
    assert all(copy < bound for bound in (working.risk_per_trade, step, ceiling, request, saved))
    answer = evaluate(*case)
    _assert_the_latches_read_the_lowest_limit(answer, case, working=working, loss=D(0), prior=D(0))
    _assert_inside_the_lowest_bound(answer, case, working=working, step=step, ceiling=ceiling)
    registry = evaluate(*_bounded_case(working, step, ceiling, request, D(0), saved=saved))
    assert answer.approval is not None
    assert registry.approval is not None
    assert answer.approval.quantity < registry.approval.quantity


@pytest.mark.parametrize(
    ("working", "code"),
    [
        pytest.param(
            _ABOVE_EVERY_CEILING.model_copy(update={"drawdown": D("0.005")}),
            RiskCode.LIMIT_DRAWDOWN,
            id="drawdown",
        ),
        pytest.param(
            _ABOVE_EVERY_CEILING.model_copy(update={"daily_loss": D("0.005")}),
            RiskCode.LIMIT_DAILY_LOSS,
            id="day",
        ),
    ],
)
def test_amd6_a_working_loss_limit_below_its_copy_refuses_with_its_own_code(
    working: WorkingLimits, code: RiskCode
) -> None:
    """A .6 % loss lies below both copies (2 % daily, 10 % drawdown) and reaches the .5 % working
    limit: the latch reading min(working, copy) refuses, with its own code alone."""
    loss = D("0.006")
    case = _bounded_case(working, D("0.005"), D("0.1"), D("0.005"), loss)
    limits = case[2]
    assert loss < min(limits.daily_loss_fraction, limits.max_drawdown_fraction)
    answer = evaluate(*case)
    assert answer.approval is None
    assert answer.verdict.reason_codes == (code,)


@pytest.mark.parametrize(
    ("working", "loss", "prior"),
    [
        # A 5 % drawdown from a peak before the day start (no loss today) and a 6 % working limit:
        # the brake runs from its 3 % start to 6 %, 1 - .75 x 2/3 = 1/2 (to 10 %, 1 - .75 x 2/7).
        pytest.param(
            _ABOVE_EVERY_CEILING.model_copy(update={"drawdown": D("0.06")}),
            D(0),
            D("0.05"),
            id="drawdown",
        ),
        # A .5 % day loss reaches half the .8 % working daily limit (not half the 2 % copy): 1/2.
        pytest.param(
            _ABOVE_EVERY_CEILING.model_copy(update={"daily_loss": D("0.008")}),
            D("0.005"),
            D(0),
            id="day",
        ),
    ],
)
def test_amd6_each_brake_reads_its_working_limit(
    working: WorkingLimits, loss: Decimal, prior: Decimal
) -> None:
    """A working limit under its copy brakes the size by its own distance: the fraction in force
    is halved, and the same entry asking for that half with no brake gets the same size."""
    step, ceiling, request = D("0.005"), D("0.1"), D("0.005")
    case = _bounded_case(working, step, ceiling, request, loss, prior=prior)
    _, inputs, limits, _, _, policy = case
    method = policy.method
    assert (method.brake_drawdown_start, method.brake_drawdown_floor) == (D("0.03"), D("0.25"))
    assert (method.brake_day_trigger_share, method.brake_day_multiplier) == (D("0.5"), D("0.5"))
    # The cold-start Kelly cap min(initial, copy) is the lowest fraction in force.
    kelly = min(limits.initial_risk_fraction, limits.max_risk_per_trade_fraction)
    assert kelly < min(request, working.risk_per_trade, step, ceiling)
    answer = evaluate(*case)
    _assert_the_latches_read_the_lowest_limit(answer, case, working=working, loss=loss, prior=prior)
    _assert_inside_the_lowest_bound(answer, case, working=working, step=step, ceiling=ceiling)
    approval = answer.approval
    assert approval is not None
    assert approval.entry_price is not None
    assert approval.provenance is not None
    p, s = Fraction(approval.entry_price), Fraction(approval.provenance.declared_stop)
    taker = max(Fraction(0), Fraction(inputs.fees[0].taker_rate))
    equity = Fraction(inputs.accounts[0].pools[0].wallet_balance)
    core_loss = Fraction(approval.quantity) * (abs(p - s) + taker * (p + s))
    assert core_loss <= Fraction(kelly) / 2 * equity
    # Every working limit at 1 and the peak at the day start: neither brake reaches this loss.
    halved = evaluate(*_bounded_case(_ABOVE_EVERY_CEILING, step, ceiling, kelly / 2, loss))
    assert halved.approval is not None
    assert approval.quantity == halved.approval.quantity


@pytest.mark.parametrize(
    ("step", "ceiling"),
    [
        pytest.param(D("0.0001"), D("0.1"), id="guard-step"),
        pytest.param(D("0.005"), D("0.0001"), id="ceiling"),
    ],
)
def test_amd6_the_fence_refuses_when_not_even_the_minimum_fits_its_lowest_bound(
    step: Decimal, ceiling: Decimal
) -> None:
    """With every working value at 1 the fence itself refuses (its code, not the verifier's)."""
    case = _bounded_case(_ABOVE_EVERY_CEILING, step, ceiling, D("0.005"), D(0))
    intent, inputs, _, _, _, policy = case
    assert intent.entry_price is not None
    assert intent.protection is not None
    assert intent.protection.stop is not None
    assert policy.guard is not None
    assert policy.ceiling is not None
    p, s = Fraction(intent.entry_price), Fraction(intent.protection.stop.trigger_price)
    fee = Fraction(policy.ceiling.f_v[VenueId.BINANCE])
    slip = Fraction(policy.ceiling.slippage_allowance)
    smallest = Fraction(inputs.instruments[0].min_qty) * (abs(p - s) + fee * (p + s) + slip * s)
    budget = (
        min(Fraction(step), Fraction(ceiling))
        * Fraction(policy.guard.venues[VenueId.BINANCE].equity_guard_usd)
        * (1 - Fraction(policy.fence_margin))
    )
    assert smallest > budget
    answer = evaluate(*case)
    assert answer.approval is None
    assert answer.verdict.reason_codes == (RiskCode.LIMIT_RISK_PER_TRADE,)
