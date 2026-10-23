"""Independent Fraction inequalities over R9 outputs (Phase 4 property file two).

Multi-venue task MV14c appends the properties of the AGGREGATE layer across venues
(.cache/mv-design/PLAN.md task MV14; P4 AMENDMENTS 5 and 7): MVP-1 (no AGGREGATE or VENUE cap is
ever exceeded by splitting a book across venues), MVP-2 (split invariance) and MVP-4 (an unknown
venue only shrinks an approval, and an estimated equity never flattens or trips the total-loss
stop). Their books are built by construction on one to three venues (``strategies.mv_draws``: E_v
of 10 to 1,000,000 USD, a multiplier coin, stale venues) and judged against the Fraction oracle
of ``strategies.oracle_rows`` (P4 R7 rows from the raw facts); no engine helper supplies an
expected value. The RK-T06 variant on three venues is in test_engine_evaluate.py.
"""

import hashlib
import math
from dataclasses import replace
from decimal import ROUND_CEILING, ROUND_DOWN, ROUND_FLOOR, Decimal
from fractions import Fraction

import pytest
from hypothesis import example, given, settings
from hypothesis import strategies as st

from tests.safebox import samples
from tests.unit.risk.engine_support import entry_case
from tests.unit.risk.family_support import family_case, family_spec
from tests.unit.risk.input_support import (
    LVA_ID,
    NOW_UTC_NS,
    make_outcome,
    make_position,
    make_reservation,
    make_vau,
)
from tests.unit.risk.strategies import (
    CanaryDraw,
    CeilingDraw,
    EntryDraw,
    FenceDraw,
    HeldDraw,
    LiveGuardDraw,
    PaperGuardDraw,
    PendingDraw,
    ReservationDraw,
    canary_facts,
    ceiling_view,
    fence_draws,
    live_guard_facts,
    paper_guard_account,
)
from tests.unit.risk.support import PER_TRADE_KEY, TRADE_ID, ULID_B, make_limits
from trader_domain.canonical_json import canonical_sha256
from trader_domain.contract_family import ContractFamily
from trader_domain.exchange_models import MarginType, PositionDirection
from trader_domain.guard_wire import (
    CeilingKey,
    CeilingView,
    GuardFacts,
    MarginMode,
    PositionFact,
    VenueGuardFacts,
    decode,
    encode,
)
from trader_domain.risk_ceilings import (
    PaperAccount,
    PaperPool,
    PaperPosition,
    paper_guard_snapshot,
)
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_evaluate import DerivedInputs, EvaluationPolicy, evaluate
from trader_domain.risk_inputs import (
    BracketSource,
    CanaryOtherVenues,
    CanarySource,
    GuardLeverageBound,
    GuardOrigin,
    GuardSource,
    HeldPosition,
    InstrumentRiskSpec,
    LiveAuthorization,
    PoolBalance,
    RiskInputs,
    VenueActivationFacts,
    VenueStateName,
)
from trader_domain.risk_intent import IntentAction, LiveStage, OrderKind, RiskBook, TradeIntent
from trader_domain.risk_limits import LIMIT_FAMILIES, LimitSetStatus, RiskLimitSet, family_key
from trader_domain.risk_ports import GateAnswer
from trader_domain.risk_sizing import kelly_cap, kelly_start, kelly_terms
from trader_domain.risk_state import KellyBucket, Rational, RiskState, WorkingLimits
from trader_domain.risk_verdict import VerdictDecision
from trader_domain.venues import VenueId
from trader_safebox import wire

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


# AMENDMENT 8, R14 (P4:1786): property P9, GUARD-FENCE. For generated books, ceilings, GuardFacts
# (a live safe-box snapshot on LIVE, PaperGuardFacts of a virtual venue on every other book) and
# intents (a new entry, or an ADD to the open ISOLATED position of its trade), every APPROVED
# verdict lies inside the fence of section 3 (P4:1670-1683): G4, G6, G6F, G7 and G9g, and the
# account caps the guard publishes (G8, G9, G10, G16 with its PAUSE rule of P4:1765, G17), with
# risk.guard.fence_margin taken off every guard figure, judged against the snapshot the approval
# cites (P4:1682, 1745). The oracle is that text in Fraction, with the GR-1 terms of si-design 4.5
# it names (X_pos and F_next of a held position, K_p of a coin pool); it calls no engine helper.
# decide() re-checks each approval with its second implementation (verify_approval) and answers
# CALC_FAILURE when the two disagree, so no generated answer may carry that code either: an R9
# fence term that lets through a size the verifier refuses shows there, before any approval can
# leave decide().

_VENUE = VenueId.BINANCE
_EQUITY = D(10_000)
_RESERVED_PRICE = D(100)
# The reservation belongs to another trade than the position an ADD grows (a trade never moves
# venue, MV1).
_OTHER_TRADE = f"trd_{ULID_B}"


def _ceiling_number(case: _Case, key: CeilingKey) -> Fraction:
    ceiling = case[5].ceiling
    assert ceiling is not None
    value = ceiling.values[key]
    assert isinstance(value, Decimal)
    return Fraction(value)


def _live_snapshot(ceiling_sha256: str) -> GuardFacts:
    """An open live safe-box snapshot of the Binance venue alone, bound to his ceilings."""
    facts = replace(
        decode(VenueGuardFacts, wire.encode(samples.venue_guard_facts(quiet=True))),
        funding_reserve_usd=D(0),
        permission_read_at_ns=NOW_UTC_NS,
    )
    return replace(
        decode(GuardFacts, wire.encode(samples.guard_facts())),
        venues={_VENUE: facts},
        human_resumes=(),
        registered_authorities={},
        gap_exposure_usd=D(0),
        release_suspect=None,
        ceiling_set_sha256=ceiling_sha256,
        consent_id=LVA_ID,
        as_of_ns=NOW_UTC_NS,
    )


def _held_position(
    draw: HeldDraw, spec: InstrumentRiskSpec, entry: EntryDraw, add: Decimal, stop: Decimal
) -> HeldPosition:
    """The ISOLATED position of the trade an ADD grows: its entry between the ADD's price and the
    declared stop (rounded toward the price), its stop at the declared stop, and N / L_g posted
    (in the margin asset)."""
    sign = 1 if entry.side is PositionDirection.LONG else -1
    price = (add - (add - stop) * draw.profit_pct / 100).quantize(
        spec.tick, ROUND_CEILING if sign > 0 else ROUND_FLOOR
    )
    unit = price if spec.contract_size is None else spec.contract_size
    notional = entry.notional * _EQUITY * draw.notional_pct / 100
    quantity = max(spec.step, (notional / unit).quantize(spec.step, ROUND_DOWN))
    margin = quantity * unit / draw.leverage
    if spec.contract_size is not None:
        margin /= price
    return make_position(
        symbol=spec.symbol,
        venue=spec.venue,
        direction=entry.side,
        quantity=quantity,
        entry_price=price,
        liquidation_price=None,
        leverage=draw.leverage,
        isolated_wallet=margin.quantize(D("1e-8"), ROUND_DOWN),
        margin_asset=spec.margin_asset,
        stop_price=stop,
    )


def _held_records(
    draw: FenceDraw, spec: InstrumentRiskSpec, held: HeldPosition
) -> tuple[PositionFact, PaperPosition]:
    """The guard's record of the held position (LIVE) and the virtual position PaperGuardFacts
    are computed from (every other book): whole cover at its stop, X_pos drawn in basis points of
    its entry notional, F_next at phi_s on its mark-valued notional, its leverage in force."""
    assert draw.held is not None
    assert held.stop_price is not None
    assert held.isolated_wallet is not None
    entry, inverse = draw.entry, spec.contract_size is not None
    sign = 1 if entry.side is PositionDirection.LONG else -1
    size = held.quantity * (held.entry_price if spec.contract_size is None else spec.contract_size)
    at_mark = held.quantity * (entry.price if spec.contract_size is None else spec.contract_size)
    rates = (D(0), D(0)) if spec.family.is_delivery else (entry.predicted_rate, entry.last_rate)
    x_pos = size * draw.held.x_pos_bp / 10_000
    fact = PositionFact(
        symbol=spec.symbol,
        s_star=held.stop_price,
        whole_cover=True,
        x_pos_usd=x_pos,
        f_next_usd=at_mark * max(D(0), sign * rates[0], sign * rates[1]),
    )
    position = PaperPosition(
        symbol=spec.symbol,
        pool_id=spec.margin_asset,
        side=entry.side,
        notional_usd=at_mark,
        x_pos_usd=x_pos,
        isolated_margin_usd=held.isolated_wallet * (entry.price if inverse else 1),
        s_star=held.stop_price,
        whole_cover=True,
        leverage=held.leverage,
        predicted_rate=rates[0],
        last_rate=rates[1],
        is_fast=draw.fast,
        inverse=inverse,
    )
    return fact, position


def _held_account(
    account: PaperAccount, draw: FenceDraw, spec: InstrumentRiskSpec, held: HeldPosition
) -> PaperAccount:
    """The virtual account with the held position (an inverse one on an empty coin pool: the
    isolated margin it posted is its own)."""
    venue = account.venues[0]
    pools = venue.pools
    if spec.contract_size is not None:
        coin = PaperPool(
            pool_id=spec.margin_asset,
            wallet_balance=D(0),
            margin_balance=D(0),
            usd_price=draw.entry.price,
            coin_collateral=True,
        )
        pools = (*pools, coin)
    position = _held_records(draw, spec, held)[1]
    return replace(account, venues=(replace(venue, pools=pools, positions=(position,)),))


def _live_inputs(inputs: RiskInputs, ceiling: CeilingView) -> RiskInputs:
    """``inputs`` on LIVE: a consented, activated venue on a signed bracket read."""
    table = inputs.brackets[0].model_copy(
        update={"source": BracketSource.SIGNED_READ, "as_of_utc_ns": NOW_UTC_NS}
    )
    return inputs.model_copy(
        update={
            "book": RiskBook.LIVE,
            "brackets": (table,),
            "venue_operating": tuple(
                row.model_copy(update={"live_lock_passed": True}) for row in inputs.venue_operating
            ),
            "venue_activations": (
                VenueActivationFacts(
                    venue_id=_VENUE, state=VenueStateName.ACTIVE, as_of_utc_ns=NOW_UTC_NS
                ),
            ),
            "live_authorization": LiveAuthorization(
                confirmation_id=LVA_ID,
                limit_set_hash=ceiling.sha256,
                stage=LiveStage.FULL,
                confirmed_utc_ns=NOW_UTC_NS,
            ),
            "venue_authorizations": (make_vau(limit_set_hash=ceiling.sha256),),
        }
    )


def _fence_case(draw: FenceDraw) -> _Case:
    """family_case (a 10,000 USD Binance book, flat or holding the position an ADD grows) with the
    draw's book, intent, ceilings, guard facts and fence policy."""
    entry, live = draw.entry, draw.book is RiskBook.LIVE
    assert isinstance(draw.guard, LiveGuardDraw) is live
    spec = family_spec("BTC", entry.family)
    reserved = draw.reservation
    other = family_spec("ETH", ContractFamily.CRYPTO_PERPETUAL)
    sign = 1 if entry.side is PositionDirection.LONG else -1
    price, offset = entry.price, entry.offset_bp
    if draw.held is not None:
        # An ADD is a LIMIT at or better than the mark, on a position entered between it and the
        # stop: R9 checks RK-55 with one quantity step at the mark of a MARKET intent while
        # verify_approval checks the approved quantity at the worst entry price, and R9 cannot
        # measure a stop beyond the combined entry (both answer CALC_FAILURE; reported, L0).
        offset = -sign * abs(offset or 0)
    order: dict[str, object] = {"order_kind": "MARKET", "entry_price": None, "time_in_force": None}
    if offset is not None:
        price = (price + price * offset / 10_000).quantize(spec.tick)
        order = {"order_kind": "LIMIT", "entry_price": format(price, "f"), "time_in_force": "GTC"}
    stop = price - sign * price * entry.stop
    held = None if draw.held is None else _held_position(draw.held, spec, entry, price, stop)
    if held is not None:
        order |= {"action": "ADD", "trade_ref": TRADE_ID, "leg": 1}
    leverage = {family_key(family, "max_leverage"): draw.leverage_cap for family in LIMIT_FAMILIES}
    limits = make_limits(
        {"risk.limits.max_leverage": draw.leverage_cap, **leverage},
        status=LimitSetStatus.LIVE_CONFIRMED if live else LimitSetStatus.REGISTRY_DEFAULT,
    )
    intent, inputs, limits, state, derived, policy = family_case(
        spec,
        price=entry.price,
        direction=entry.side,
        notional=entry.notional * _EQUITY,
        extra_specs=() if reserved is None else (other,),
        prices=None if reserved is None else {other.base_asset: _RESERVED_PRICE},
        positions=() if held is None else (held,),
        limits=limits,
        predicted_rate=entry.predicted_rate,
        last_rate=entry.last_rate,
    )
    intent = TradeIntent.model_validate(
        {
            **intent.model_dump(mode="json"),
            **order,
            "book": draw.book.value,
            "protection": {
                "stop": {"trigger_price": format(stop, "f"), "working_type": "MARK_PRICE"},
                "take_profits": [],
                "trailing": None,
            },
        }
    )
    assert policy.ceiling is not None
    assert policy.guard_leverage is not None
    ceiling = ceiling_view(policy.ceiling, draw.ceiling, _VENUE)
    bound = policy.guard_leverage.model_copy(
        update={
            "m_eff": draw.ceiling.m_min + draw.m_eff_over_floor,
            "max_leverage": draw.guard_l_max,
        }
    )
    canary = draw.guard.canary
    others = None if canary is None else canary.other_venues
    guard: GuardFacts
    if isinstance(draw.guard, LiveGuardDraw):
        guard = live_guard_facts(_live_snapshot(ceiling.sha256), draw.guard, _VENUE)
        if held is not None:
            facts = replace(
                guard.venues[_VENUE],
                positions=(_held_records(draw, spec, held)[0],),
                leverage_in_force={spec.symbol: held.leverage},
            )
            guard = replace(guard, venues={_VENUE: facts})
        origin = GuardOrigin(
            book=RiskBook.LIVE,
            source=GuardSource.SBOX_CLIENT,
            virtual_account_hash=None,
            canary_source=CanarySource.SBOX_LAST,
            canary_other_venues=others,
        )
        inputs = _live_inputs(inputs, ceiling)
        bound = bound.model_copy(
            update={"bracket_sha256": canonical_sha256(inputs.brackets[0].model_dump())}
        )
    else:
        account, steps = paper_guard_account(
            draw.guard, book=draw.book, venue=_VENUE, now_ns=NOW_UTC_NS
        )
        guard, origin = paper_guard_snapshot(
            account if held is None else _held_account(account, draw, spec, held),
            ceiling,
            steps,
            None if canary is None else canary_facts(canary),
            canary_source=CanarySource.UNAVAILABLE if canary is None else CanarySource.SBOX_LAST,
            canary_other_venues=others,
        )
        inputs = inputs.model_copy(update={"book": draw.book})
    policy = replace(
        policy,
        ceiling=ceiling,
        guard=guard,
        guard_origin=origin,
        guard_leverage=bound,
        fence_margin=draw.fence_margin,
        fast=draw.fast,
    )
    if reserved is not None:
        notional = reserved.quantity * _RESERVED_PRICE
        row = make_reservation(
            book=draw.book,
            symbol=other.symbol,
            venue=other.venue,
            direction=PositionDirection.LONG,
            quantity=reserved.quantity,
            entry_price=_RESERVED_PRICE,
            stop_price=_RESERVED_PRICE - _RESERVED_PRICE * reserved.stop,
            margin_asset=other.margin_asset,
            margin=notional * reserved.margin_pct / 100,
            dispatched=reserved.dispatched,
            trade_ref=_OTHER_TRADE,
        )
        inputs = inputs.model_copy(update={"reservations": (row,)})
    state = RiskState.start(
        book=draw.book, scope=state.scope, equity=_EQUITY, durable=False, now_ns=NOW_UTC_NS
    )
    return intent, inputs, limits, state, derived, policy


def _held(case: _Case) -> HeldPosition | None:
    """The open position of the trade an ADD grows; None for a new entry."""
    intent, inputs = case[0], case[1]
    if intent.action is not IntentAction.ADD:
        return None
    return next(
        position
        for account in inputs.accounts
        for position in account.positions
        if position.key == intent.instrument_key and position.trade_ref == intent.trade_ref
    )


def _guarded(case: _Case) -> tuple[TradeIntent, GuardFacts, CeilingView, GuardLeverageBound, int]:
    intent, policy, held = case[0], case[5], _held(case)
    guard, ceiling, bound = policy.guard, policy.ceiling, policy.guard_leverage
    assert guard is not None
    assert ceiling is not None
    assert bound is not None
    side = intent.entry_direction or (None if held is None else held.direction)
    return intent, guard, ceiling, bound, 1 if side is PositionDirection.LONG else -1


def _assert_the_form(answer: GateAnswer, case: _Case) -> tuple[Fraction, Fraction]:
    """G4 over one approval, and the snapshot it cites; the entry P and the declared stop S."""
    intent, guard, ceiling, bound, sign = _guarded(case)
    inputs, policy = case[1], case[5]
    approval = answer.approval
    assert approval is not None
    assert approval.provenance is not None
    assert intent.protection is not None
    assert intent.protection.stop is not None
    spec = next(row for row in inputs.instruments if row.symbol == intent.symbol)
    market = next(row for row in inputs.markets if row.symbol == intent.symbol)
    assert market.mark is not None
    mark = Fraction(market.mark.mark_price)
    # The approval names the snapshot the fence is judged against (P4:1682, 1745): his ceilings,
    # these GuardFacts (their wire hash and sequence), the bracket table and the mark it read.
    cited = approval.provenance
    assert cited.ceiling_set_sha256 == ceiling.sha256 == guard.ceiling_set_sha256
    assert cited.guard_snapshot_sha256 == hashlib.sha256(encode(guard)).hexdigest()
    assert cited.guard_facts_seq == guard.facts_seq
    assert cited.bracket_sha256 == bound.bracket_sha256
    assert cited.mark_event_ms == market.mark.as_of_utc_ns // 1_000_000
    # G4: a LIMIT with a price, ISOLATED, the declared stop S strictly on the loss side of the
    # entry P and of the mark, and the attached stop at S or tighter. A MARKET intent becomes a
    # LIMIT at the mark moved against the trade by at most entry_cap_bps (R9, P4:1733): the
    # policy's cap and his exec.entry.max_slippage_bps of the family, whichever is lower.
    assert approval.order_kind is OrderKind.LIMIT
    assert approval.entry_price is not None
    p, s = Fraction(approval.entry_price), Fraction(cited.declared_stop)
    assert Fraction(cited.worst_entry_price) == p
    assert s == Fraction(intent.protection.stop.trigger_price)
    assert approval.target_margin_type is MarginType.ISOLATED
    assert answer.verdict.margin_type is MarginType.ISOLATED
    assert sign * (p - s) > 0
    assert sign * (mark - s) > 0
    assert sign * (Fraction(approval.stop.trigger_price) - s) >= 0
    if intent.entry_price is None:
        cap = min(
            Fraction(policy.entry_slippage_bps), Fraction(ceiling.max_slippage_bps[spec.family])
        )
        assert 0 <= sign * (p - mark) <= mark * cap / 10_000
    else:
        assert p == Fraction(intent.entry_price)
    return p, s


def _gr1(
    case: _Case, *, symbol: str, sign: int, quantity: Fraction, entry: Fraction, stop: Fraction
) -> tuple[Fraction, Fraction, Fraction]:
    """W, F_next and the USD notional N of one leg, as section 3 states GR-1."""
    inputs, policy = case[1], case[5]
    ceiling = policy.ceiling
    assert ceiling is not None
    spec = next(row for row in inputs.instruments if row.symbol == symbol)
    market = next(row for row in inputs.markets if row.symbol == symbol)
    assert market.mark is not None
    mark, p, s = Fraction(market.mark.mark_price), entry, stop
    # W: linear q (|P - S| + f_v (P + S) + a S), q in base units after the multiplier; inverse
    # n CS (|P - S| / min(P, S) + 2 f_v + a) in USD. N is the USD notional (inverse n CS) at P.
    fee, slip = Fraction(ceiling.f_v[spec.venue_id]), Fraction(ceiling.slippage_allowance)
    if spec.contract_size is not None:
        n = n_mark = quantity * Fraction(spec.contract_size)
        w = n * (abs(p - s) / min(p, s) + 2 * fee + slip)
    else:
        base = quantity * (1 if spec.contract_value is None else Fraction(spec.contract_value))
        n, n_mark = base * p, base * mark
        w = base * (abs(p - s) + fee * (p + s) + slip * s)
    # G6F: F_next at phi_s, the larger adverse of the predicted and last rates, each multiplied by
    # the side before the max, on the mark-valued notional; a delivery contract pays none.
    phi = Fraction(0)
    if not spec.family.is_delivery:
        sample = next(row for row in policy.funding if row.symbol == spec.symbol)
        phi = max(
            Fraction(0), sign * Fraction(sample.predicted_rate), sign * Fraction(sample.last_rate)
        )
    return w, n_mark * phi, n


def _inverse_long_on(
    pool: PoolBalance, spec: InstrumentRiskSpec, side: PositionDirection, asset: str
) -> bool:
    """Whether a leg of ``spec`` on ``side``, margined in ``asset``, is an inverse long of
    ``pool`` (the legs whose stops set its K_p)."""
    return (
        spec.contract_size is not None
        and side is PositionDirection.LONG
        and asset == pool.asset
        and spec.venue is pool.venue
    )


def _coin_rise(case: _Case, *, side: PositionDirection, stop: Fraction) -> Fraction:
    """The rise of K_p (si-design 4.5, Q24 = USD) that G9 charges beside W (si-design G9, dK):
    each coin pool's C_p max(0, I_p - S_low) (1 + a), S_low the lowest of the stops of its open
    inverse longs (S* under whole cover, else the liquidation price) and of its pending inverse
    longs, before and after this order and the book's own undispatched reservations join them."""
    intent, inputs, policy = case[0], case[1], case[5]
    guard, ceiling = policy.guard, policy.ceiling
    assert guard is not None
    assert ceiling is not None
    specs = {row.key: row for row in inputs.instruments}
    rise = Fraction(0)
    for account in inputs.accounts:
        published = guard.venues[account.venue_id].positions
        for pool in account.pools:
            if pool.asset in {"USDT", "USDC"}:
                continue
            standing: list[Fraction] = []
            for position in account.positions:
                spec = specs[position.key]
                if _inverse_long_on(pool, spec, position.direction, position.margin_asset):
                    fact = next(row for row in published if row.symbol == position.symbol)
                    low = fact.s_star if fact.whole_cover else position.liquidation_price
                    assert low is not None
                    standing.append(Fraction(low))
            standing.extend(
                Fraction(row.stop_price)
                for row in account.working_entries
                if row.stop_price is not None
                and _inverse_long_on(
                    pool, specs[row.key], row.direction, specs[row.key].margin_asset
                )
            )
            joining: list[Fraction] = []
            for row in inputs.reservations:
                if _inverse_long_on(pool, specs[row.key], row.direction, row.margin_asset):
                    (standing if row.dispatched else joining).append(Fraction(row.stop_price))
            spec = specs[intent.instrument_key]
            if _inverse_long_on(pool, spec, side, spec.margin_asset):
                joining.append(stop)
            if not joining:
                continue
            coin = next(row for row in inputs.instruments if row.base_asset == pool.asset)
            market = inputs.market(coin.key)
            assert market is not None
            assert market.mark is not None
            index = Fraction(market.mark.index_price)
            old = max(Fraction(0), index - min(standing)) if standing else Fraction(0)
            new = max(Fraction(0), index - min(standing + joining))
            slip = Fraction(ceiling.slippage_allowance)
            rise += Fraction(pool.wallet_balance) * (new - old) * (1 + slip)
    return rise


def _fence_terms(
    case: _Case, *, quantity: Fraction, leverage: int, entry: Fraction, stop: Fraction
) -> dict[str, bool]:
    """Whether an order of ``quantity`` at ``entry`` and ``leverage``, stopped at ``stop``, lies
    inside each term of the fence of AMENDMENT 8 section 3 on the case's snapshot."""
    intent, guard, ceiling, bound, sign = _guarded(case)
    inputs, policy = case[1], case[5]
    facts = guard.venues[_VENUE]
    w, f_next, n = _gr1(
        case, symbol=intent.symbol, sign=sign, quantity=quantity, entry=entry, stop=stop
    )
    fee = Fraction(ceiling.f_v[_VENUE])
    # P4 subtracts its own reservations that are not yet dispatched: their W + F_next from every
    # risk budget, their margin plus 2 f_v N from the gap headroom, and the new venue-symbol
    # pairs they open from the counts. A dispatched one is the guard's (a pending entry).
    reserved_risk, reserved_gap, pairs = Fraction(0), Fraction(0), set()
    for row in inputs.reservations:
        if row.dispatched:
            continue
        assert row.margin_asset in {"USDT", "USDC"}
        risk, funding, notional = _gr1(
            case,
            symbol=row.symbol,
            sign=1 if row.direction is PositionDirection.LONG else -1,
            quantity=Fraction(row.quantity),
            entry=Fraction(row.entry_price),
            stop=Fraction(row.stop_price),
        )
        reserved_risk += risk + funding
        reserved_gap += Fraction(row.margin) + 2 * fee * notional
        pairs.add(row.key)
    held_keys = {position.key for account in inputs.accounts for position in account.positions}
    held = _held(case)
    # A new entry opens a pair (it is refused on a held or reserved one); an ADD grows its own.
    assert intent.instrument_key not in pairs
    assert (intent.instrument_key in held_keys) is (held is not None)
    opening, new_pairs = int(held is None), len(pairs - held_keys)
    increment, reference = w + f_next, entry
    if held is not None:
        # An ADD sums its legs under the position's one declared stop (P4:1673), for W and for
        # F_next, and G7 reads d at their averaged entry (si-design G7): quantity-weighted, and
        # harmonic for an inverse contract. A_v already holds the position at its published
        # X_pos and F_next, so G9 and G10 charge only what the ADD adds to them.
        q_h, p_h = Fraction(held.quantity), Fraction(held.entry_price)
        w_h, f_h, _ = _gr1(case, symbol=held.symbol, sign=sign, quantity=q_h, entry=p_h, stop=stop)
        w, f_next = w + w_h, f_next + f_h
        old = next(row for row in facts.positions if row.symbol == intent.symbol)
        increment = max(Fraction(0), w - max(Fraction(0), -Fraction(old.x_pos_usd))) + max(
            Fraction(0), f_next - Fraction(old.f_next_usd)
        )
        if next(row for row in inputs.instruments if row.key == held.key).contract_size is None:
            reference = (q_h * p_h + quantity * entry) / (q_h + quantity)
        else:
            reference = (q_h + quantity) / (q_h / p_h + quantity / entry)
    keep = 1 - Fraction(policy.fence_margin)
    # The canary cap (G16) and the guard step (G17) join his ceiling in r_eff.
    r_eff = min(
        _ceiling_number(case, CeilingKey.RISK_PER_TRADE), Fraction(facts.steps.risk_per_trade)
    )
    if facts.canary.active:
        assert facts.canary.risk_cap_fraction is not None
        r_eff = min(r_eff, Fraction(facts.canary.risk_cap_fraction))
    # G7 with d = |P - S| / P: refused at (B + 1) d >= 1.
    buffer = _ceiling_number(case, CeilingKey.LIQ_BUFFER_MULT)
    spread = (buffer + 1) * abs(reference - stop) / reference
    unified = math.floor((1 - spread) / (spread + Fraction(bound.m_eff))) if spread < 1 else 0
    leverage_max = min(
        50, bound.max_leverage, int(_ceiling_number(case, CeilingKey.LEVERAGE)), unified
    )
    published = (facts.headroom_daily_usd, facts.headroom_drawdown_usd, guard.headroom_total_usd)
    fast = min(Fraction(facts.headroom_fast_usd), Fraction(guard.headroom_fast_total_usd))
    open_max = min(guard.open_count_max, int(_ceiling_number(case, CeilingKey.OPEN_POSITIONS)))
    canary_held = len(facts.positions) + facts.pending_entries + new_pairs
    rise = _coin_rise(
        case, side=PositionDirection.LONG if sign > 0 else PositionDirection.SHORT, stop=stop
    )
    origin = policy.guard_origin
    assert origin is not None
    return {
        # G6 and G6F: W + F_next <= r_eff E_v (1 - margin), less the own reservations.
        "G6": w + f_next <= r_eff * Fraction(facts.equity_guard_usd) * keep - reserved_risk,
        # G7: L <= 50, L_max, his leverage ceiling, floor((1 - (B+1) d) / ((B+1) d + m_eff)).
        "G7": leverage <= leverage_max,
        # G15: an ADD keeps the open position's leverage in force (L_x of G9g).
        "G15": held is None or facts.leverage_in_force.get(intent.symbol) == leverage,
        # G9g, unless the guard reports the gap budget off:
        # N / L_x + 2 f_v N + sum(margin + 2 f_v N of the own reservations) <= gap headroom.
        "G9g": not guard.gap_budget_on
        or n / leverage + 2 * fee * n + reserved_gap <= Fraction(guard.headroom_gap_usd) * keep,
        # G8: the new venue-symbol pairs fit the open count under min(published max, ceiling).
        "G8": guard.open_count + new_pairs + opening <= open_max,
        # G9: the daily, drawdown and total headrooms (A_v already taken off by the guard), with
        # the rise of the coin pools' K_p.
        "G9": increment + rise
        <= min(Fraction(value) for value in published) * keep - reserved_risk,
        # G10: the fast budget, per venue and in total, on the fast path.
        "G10": not policy.fast or increment <= fast * keep - reserved_risk,
        # G16: the canary's positions per venue, its open positions and pending entries included.
        "G16": not facts.canary.active
        or canary_held + opening <= facts.canary.max_positions_per_venue,
        # G16 with canary.other_venues PAUSE: no venue but the evidence venue opens risk.
        "G16p": not facts.canary.active
        or origin.canary_other_venues is not CanaryOtherVenues.PAUSE
        or facts.canary.evidence_venue is _VENUE,
    }


def _assert_inside_the_guard_fence(answer: GateAnswer, case: _Case) -> None:
    """AMENDMENT 8 section 3 over one approval and the snapshot it cites, in Fraction."""
    p, s = _assert_the_form(answer, case)
    approval = answer.approval
    assert approval is not None
    terms = _fence_terms(
        case,
        quantity=Fraction(approval.quantity),
        leverage=approval.target_leverage,
        entry=p,
        stop=s,
    )
    assert all(terms.values()), terms


# Pinned cases, each on the edge of one fence term (P4 section 3: "use @example for edges"): a
# 900 USD LIMIT long at 100 stopped at 99 on a quiet 10,000 USD book that the core approves whole,
# then one guard figure cut until it binds. With his defaults W is 1.3174 USD a unit.
_P9_ENTRY = EntryDraw(
    family=ContractFamily.CRYPTO_PERPETUAL,
    side=PositionDirection.LONG,
    price=D(100),
    offset_bp=0,
    stop=D("0.01"),
    notional=D("0.09"),
    predicted_rate=D(0),
    last_rate=D(0),
)
_P9_CEILING = CeilingDraw(
    risk_per_trade=D("0.1"),
    leverage=50,
    buffer=D(3),
    open_positions=10,
    fee=D("0.0006"),
    slippage=D("0.002"),
    m_min=D("0.005"),
    gap_budget_on=True,
    max_slippage_bps=D(20),
)
_P9_PAPER = PaperGuardDraw(
    day_start_usd=_EQUITY,
    daily=D("0.2"),
    day_used=0,
    drawdown=D("0.25"),
    peak_used=0,
    reference=50,
    fast=D("0.1"),
    fast_used=0,
    step=D("0.1"),
    pending=(),
    canary=None,
)
_P9_LIVE = LiveGuardDraw(
    equity_usd=_EQUITY,
    step=D("0.1"),
    daily_usd=D(2000),
    drawdown_usd=D(2500),
    total_usd=D(4000),
    fast_usd=D(1000),
    fast_total_usd=D(1000),
    gap_usd=D(4000),
    gap_budget_on=True,
    open_count=0,
    open_count_max=10,
    pending_entries=0,
    canary=None,
)
_P9_QUIET = FenceDraw(
    book=RiskBook.PAPER,
    entry=_P9_ENTRY,
    ceiling=_P9_CEILING,
    guard=_P9_PAPER,
    fence_margin=D("0.02"),
    m_eff_over_floor=D(0),
    guard_l_max=50,
    leverage_cap=50,
    fast=False,
    reservation=None,
    held=None,
)
# An own reservation of 2 ETH at 100 stopped at 99 (W 2.6348 USD) holding 50 USD of margin.
_P9_RESERVED = ReservationDraw(quantity=D(2), stop=D("0.01"), margin_pct=25, dispatched=False)
# A held 1.8 BTC long at 100 (a fifth of the request; W 2.37132 USD at the declared stop 99) at
# leverage 1, published at an X_pos of -2.376 USD.
_P9_HELD = HeldDraw(notional_pct=20, profit_pct=0, leverage=1, x_pos_bp=-132)
# An active canary of one position on this venue, its evidence venue.
_P9_CANARY = CanaryDraw(
    risk_cap=D("0.1"), max_positions=1, evidence_venue=_VENUE, other_venues=CanaryOtherVenues.PAUSE
)
# (draw, the fence term that binds it, the code R9 names for that term, P4:1734-1739)
_P9_BINDING: dict[str, tuple[FenceDraw, str, RiskCode]] = {
    # G6F: a .1 % guard step and a .3 % adverse rate; W + F_next = 1.6174 q <= 9.5 gives 5.873
    # (without F_next 7.211, without the 5 % margin 6.182).
    "g6-funding": (
        replace(
            _P9_QUIET,
            entry=replace(_P9_ENTRY, predicted_rate=D("0.003"), last_rate=D("0.001")),
            guard=replace(_P9_PAPER, step=D("0.001")),
            fence_margin=D("0.05"),
        ),
        "G6",
        RiskCode.LIMIT_RISK_PER_TRADE,
    ),
    # G7 against G9g: a 5 % stop and B = 3 allow L <= floor(.8 / .205) = 3 (B for B + 1, or the
    # numerator dropped, allow 5 and 4), and a 100 USD gap headroom (reference capital 165 % of E
    # under the .40 ceiling) would pay a larger entry at L = 4.
    "g7-gap": (
        replace(
            _P9_QUIET,
            entry=replace(_P9_ENTRY, stop=D("0.05")),
            guard=replace(_P9_PAPER, reference=165),
        ),
        "G7",
        RiskCode.CEILING_HEADROOM,
    ),
    # G9: a .1 % daily step leaves 10 USD of daily headroom, 9 after a 10 % margin.
    "g9-daily": (
        replace(_P9_QUIET, guard=replace(_P9_PAPER, daily=D("0.001")), fence_margin=D("0.1")),
        "G9",
        RiskCode.CEILING_HEADROOM,
    ),
    # The reservation's W comes off those 9 USD too: 1.3174 q <= 6.3652 gives 4.831.
    "g9-reserved": (
        replace(
            _P9_QUIET,
            guard=replace(_P9_PAPER, daily=D("0.001")),
            fence_margin=D("0.1"),
            reservation=_P9_RESERVED,
        ),
        "G9",
        RiskCode.CEILING_HEADROOM,
    ),
    # G9g at the limit set's leverage cap 3: N / 3 + .0012 N <= 90 (100 without the margin).
    "g9g-margin": (
        replace(
            _P9_QUIET,
            guard=replace(_P9_PAPER, reference=165),
            fence_margin=D("0.1"),
            leverage_cap=3,
        ),
        "G9g",
        RiskCode.CEILING_HEADROOM,
    ),
    # G10: a .1 % fast step leaves 10 USD of fast budget on the fast path.
    "g10-fast": (
        replace(_P9_QUIET, guard=replace(_P9_PAPER, fast=D("0.001")), fast=True),
        "G10",
        RiskCode.CEILING_HEADROOM,
    ),
    # G16: an active canary caps the risk at .05 % of E_v (the PAPER copy of the sbox block).
    "g16-canary": (
        replace(
            _P9_QUIET,
            guard=replace(_P9_PAPER, canary=replace(_P9_CANARY, risk_cap=D("0.0005"))),
        ),
        "G6",
        RiskCode.LIMIT_RISK_PER_TRADE,
    ),
    # G6 and G17 on LIVE: a .05 % guard step.
    "live-step": (
        replace(_P9_QUIET, book=RiskBook.LIVE, guard=replace(_P9_LIVE, step=D("0.0005"))),
        "G6",
        RiskCode.LIMIT_RISK_PER_TRADE,
    ),
    # G9 on LIVE: 5 USD of total headroom, 4.5 after a 10 % margin.
    "live-total": (
        replace(
            _P9_QUIET,
            book=RiskBook.LIVE,
            guard=replace(_P9_LIVE, total_usd=D(5)),
            fence_margin=D("0.1"),
        ),
        "G9",
        RiskCode.CEILING_HEADROOM,
    ),
    # The reservation's W comes off a .1 % step's 9.8 USD: 1.3174 q <= 7.1652 gives 5.438.
    "g6-reserved": (
        replace(_P9_QUIET, guard=replace(_P9_PAPER, step=D("0.001")), reservation=_P9_RESERVED),
        "G6",
        RiskCode.LIMIT_RISK_PER_TRADE,
    ),
    # Dispatched, it is the guard's pending entry and P4 subtracts nothing: 9.8 / 1.3174, 7.438.
    "g6-dispatched": (
        replace(
            _P9_QUIET,
            guard=replace(_P9_PAPER, step=D("0.001")),
            reservation=replace(_P9_RESERVED, dispatched=True),
        ),
        "G6",
        RiskCode.LIMIT_RISK_PER_TRADE,
    ),
    # Its margin plus 2 f_v N (50.24 USD) comes off the 98 USD gap budget at the leverage cap 3:
    # N / 3 + .0012 N <= 47.76.
    "g9g-reserved": (
        replace(
            _P9_QUIET,
            guard=replace(_P9_PAPER, reference=165),
            leverage_cap=3,
            reservation=_P9_RESERVED,
        ),
        "G9g",
        RiskCode.CEILING_HEADROOM,
    ),
    # Inverse W (n CS, in USD) on a COIN-M short MARKET entry with an off-tick stop and the
    # adverse predicted rate, under a .15 % guard step.
    "inverse-short": (
        replace(
            _P9_QUIET,
            book=RiskBook.SIMULATION,
            entry=replace(
                _P9_ENTRY,
                family=ContractFamily.COIN_M_PERPETUAL,
                side=PositionDirection.SHORT,
                offset_bp=None,
                stop=D("0.01237"),
                predicted_rate=D("-0.002"),
                last_rate=D("0.0005"),
            ),
            guard=replace(_P9_PAPER, step=D("0.0015")),
        ),
        "G6",
        RiskCode.LIMIT_RISK_PER_TRADE,
    ),
    # K_p: a COIN-M long (1.3301 USD of W a contract) stopped at 99 lowers the 10 BTC coin pool's
    # floor from the index 100 to 99, 10.02 USD; of 19.6 USD of daily headroom 7 contracts fit
    # (14 without K_p).
    "inverse-long-coin-pool": (
        replace(
            _P9_QUIET,
            entry=replace(_P9_ENTRY, family=ContractFamily.COIN_M_PERPETUAL),
            guard=replace(_P9_PAPER, daily=D("0.002")),
        ),
        "G9",
        RiskCode.CEILING_HEADROOM,
    ),
    # An ADD sums its legs under the one declared stop: the held 2.37132 USD come off a .1 %
    # step's 9.8 USD, 1.3174 q <= 7.42868 gives 5.638 (7.438 for the new leg alone).
    "add-held-leg": (
        replace(_P9_QUIET, guard=replace(_P9_PAPER, step=D("0.001")), held=_P9_HELD),
        "G6",
        RiskCode.LIMIT_RISK_PER_TRADE,
    ),
    # On LIVE an ADD charges G9 only what it adds to the published X_pos of -2.376 USD: of 4.5
    # USD of total headroom, 1.3174 q - .00468 <= 4.5 gives 3.419 (1.615 with no credit).
    "add-live-increment": (
        replace(
            _P9_QUIET,
            book=RiskBook.LIVE,
            guard=replace(_P9_LIVE, total_usd=D(5), open_count=1),
            fence_margin=D("0.1"),
            held=_P9_HELD,
        ),
        "G9",
        RiskCode.CEILING_HEADROOM,
    ),
}
# Refused by a count or by the canary's PAUSE whatever the size (no generated or mutated R9 may
# approve them): G8 on LIVE with the open count at its published maximum; G8 with his one open
# position taken by the own reservation's new pair; G16 with the canary's one slot taken by a
# pending entry; and PAUSE on a venue that is not the canary's evidence venue.
_P9_FULL = replace(_P9_QUIET, book=RiskBook.LIVE, guard=replace(_P9_LIVE, open_count=10))
_P9_PAIR_FULL = replace(
    _P9_QUIET, ceiling=replace(_P9_CEILING, open_positions=1), reservation=_P9_RESERVED
)
_P9_CANARY_FULL = replace(
    _P9_QUIET,
    guard=replace(_P9_PAPER, pending=(PendingDraw(D(1), 2),), canary=_P9_CANARY),
)
_P9_PAUSED = replace(
    _P9_QUIET,
    guard=replace(_P9_PAPER, canary=replace(_P9_CANARY, evidence_venue=VenueId.BYBIT)),
)
# A MARKET entry under his 5 bp entry cap, below the policy's 20 bp.
_P9_MARKET = replace(
    _P9_QUIET,
    entry=replace(_P9_ENTRY, offset_bp=None),
    ceiling=replace(_P9_CEILING, max_slippage_bps=D(5)),
)


@given(draw=fence_draws())
@example(draw=_P9_QUIET)
@example(draw=_P9_FULL)
@example(draw=_P9_PAIR_FULL)
@example(draw=_P9_CANARY_FULL)
@example(draw=_P9_PAUSED)
@example(draw=_P9_MARKET)
@example(draw=_P9_BINDING["g6-funding"][0])
@example(draw=_P9_BINDING["g7-gap"][0])
@example(draw=_P9_BINDING["g9-daily"][0])
@example(draw=_P9_BINDING["g9-reserved"][0])
@example(draw=_P9_BINDING["g9g-margin"][0])
@example(draw=_P9_BINDING["g10-fast"][0])
@example(draw=_P9_BINDING["g16-canary"][0])
@example(draw=_P9_BINDING["live-step"][0])
@example(draw=_P9_BINDING["live-total"][0])
@example(draw=_P9_BINDING["inverse-short"][0])
@example(draw=_P9_BINDING["inverse-long-coin-pool"][0])
@example(draw=_P9_BINDING["g6-reserved"][0])
@example(draw=_P9_BINDING["g9g-reserved"][0])
@example(draw=_P9_BINDING["add-held-leg"][0])
@example(draw=_P9_BINDING["add-live-increment"][0])
def test_p9_every_approval_lies_inside_the_guard_fence(draw: FenceDraw) -> None:
    case = _fence_case(draw)
    answer = evaluate(*case)
    assert RiskCode.CALC_FAILURE not in answer.verdict.reason_codes
    if answer.approval is None:
        assert answer.verdict.decision is VerdictDecision.REJECTED
        assert answer.verdict.reason_codes
        assert answer.verdict.approved_quantity is None
        return
    _assert_inside_the_guard_fence(answer, case)


@pytest.mark.parametrize(("draw", "term", "code"), _P9_BINDING.values(), ids=_P9_BINDING.keys())
def test_p9_each_fence_term_binds_an_approval_at_its_edge(
    draw: FenceDraw, term: str, code: RiskCode
) -> None:
    """P9 is not vacuous: each term of the fence decides an approval, which R9 sizes up to that
    term exactly (one quantity step more leaves it) and names with the term's code. For G7 the
    gap headroom decides the size at the highest leverage G7 allows."""
    case = _fence_case(draw)
    answer = evaluate(*case)
    approval = answer.approval
    assert approval is not None
    assert answer.verdict.binding_constraint is code
    _assert_inside_the_guard_fence(answer, case)
    p, s = _assert_the_form(answer, case)
    q, step = Fraction(approval.quantity), Fraction(approval.quantity_step)
    leverage = approval.target_leverage
    if term == "G7":
        above = _fence_terms(case, quantity=q, leverage=leverage + 1, entry=p, stop=s)
        assert [name for name, inside in above.items() if not inside] == ["G7"]
        term = "G9g"
    larger = _fence_terms(case, quantity=q + step, leverage=leverage, entry=p, stop=s)
    assert [name for name, inside in larger.items() if not inside] == [term]
