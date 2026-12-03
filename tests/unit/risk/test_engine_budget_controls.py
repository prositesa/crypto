"""Deterministic R9 budget controls that isolate caps hidden by cold-start defaults.

Price 100, raw stop 99, zero fees/funding/slippage: one quantity unit loses one
USD on an equity base of 10,000 USD. The normal request is two units / 200 USD.
Saved Kelly states are produced under explicit PREVIOUS valid limit sets; a
later hard/working tightening cannot be delegated to that old bucket's cap.
"""

from dataclasses import replace
from decimal import Decimal
from fractions import Fraction

import pytest

from tests.unit.risk.family_support import FamilyCase, family_case, family_spec
from tests.unit.risk.input_support import make_outcome
from tests.unit.risk.support import ULID_B, make_limits
from trader_domain.contract_family import ContractFamily
from trader_domain.guard_wire import CeilingKey, GuardFacts
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_evaluate import evaluate
from trader_domain.risk_inputs import TradeOutcome
from trader_domain.risk_limits import LimitSetStatus
from trader_domain.risk_sizing import kelly_start, kelly_terms
from trader_domain.risk_state import KellyBucket, Rational
from trader_domain.risk_verdict import VerdictDecision

D = Decimal
SAVED_CAP = D(".005")
REQUEST_NOTIONAL = D(200)


def _case(
    *, saved_kelly_cap: Decimal = SAVED_CAP, notional: Decimal = REQUEST_NOTIONAL
) -> FamilyCase:
    case = family_case(
        family_spec("BTC", ContractFamily.CRYPTO_PERPETUAL),
        price=D(100),
        notional=notional,
        # This control isolates the original hard/working/Kelly boundary; it is
        # a user-set fixture, not a claim about the current registry ceiling.
        limits=make_limits(
            {"risk.limits.max_risk_per_trade_fraction": SAVED_CAP},
            status=LimitSetStatus.USER_SET,
        ),
    )
    intent, inputs, limits, state, derived, policy = case
    previous = make_limits(
        {
            "risk.limits.initial_risk_fraction": saved_kelly_cap,
            "risk.limits.probe_risk_fraction": min(D(".0001"), saved_kelly_cap),
        }
    )
    saved = kelly_start(
        kelly_terms(previous, policy.method),
        at_utc_ns=inputs.now_utc_ns - 1,
        pooled_cap=None,
    )
    assert saved.cap == saved_kelly_cap
    bucket = KellyBucket(strategy_version_id=intent.strategy_version_id, state=saved)
    state = state.model_copy(update={"kelly": (bucket,)})
    return intent, inputs, limits, state, derived, policy


def _assert_guard_slack(case: FamilyCase, quantity: Decimal) -> None:
    _, _, _, _, _, policy = case
    assert policy.guard is not None
    assert type(policy.guard) is GuardFacts
    assert policy.ceiling is not None
    guard, ceiling = policy.guard, policy.ceiling
    facts = next(iter(guard.venues.values()))
    hard = ceiling.values[CeilingKey.RISK_PER_TRADE]
    assert isinstance(hard, Decimal)
    assert min(hard, facts.steps.risk_per_trade) == D(".005")
    fee = Fraction(ceiling.f_v[next(iter(guard.venues))])
    slip = Fraction(ceiling.slippage_allowance)
    guard_loss = Fraction(quantity) * (1 + fee * 199 + slip * 99)
    budget = Fraction(10_000) * Fraction(".005") * (1 - Fraction(policy.fence_margin))
    assert guard_loss < budget
    assert Fraction(quantity) * 100 < 2500  # Position and underlying notional budgets.
    assert Fraction(quantity) * 30 < 500  # Position stress, even at L=1.


def _assert_quantity(
    case: FamilyCase, quantity: Decimal, *, clipped: bool, binding: RiskCode
) -> None:
    answer = evaluate(*case)
    assert answer.approval is not None, answer.verdict.reason_codes
    assert answer.approval.quantity == quantity
    assert answer.verdict.approved_notional_usd == quantity * 100
    assert answer.verdict.max_loss_fraction == quantity / D(10_000)
    assert answer.verdict.decision is (
        VerdictDecision.APPROVED_CLIPPED if clipped else VerdictDecision.APPROVED
    )
    if clipped:
        assert answer.verdict.binding_constraint is binding
    _assert_guard_slack(case, quantity)


@pytest.mark.parametrize("cap", ["hard", "working", "kelly"])
@pytest.mark.parametrize("notional", [D(150), D("150.1"), D(200)])
def test_each_current_budget_binds_below_the_other_independent_caps(
    cap: str,
    notional: Decimal,
) -> None:
    # A current Kelly cap of .00015 can legitimately survive a later, higher hard
    # limit. Conversely a previous .005 Kelly bucket survives a hard tightening.
    case = _case(saved_kelly_cap=D(".00015") if cap == "kelly" else D(".005"), notional=notional)
    intent, inputs, limits, state, derived, policy = case
    if cap == "hard":
        limits = make_limits(
            {
                "risk.limits.probe_risk_fraction": D(".0001"),
                "risk.limits.initial_risk_fraction": D(".00015"),
                "risk.limits.max_risk_per_trade_fraction": D(".00015"),
            }
        )
        assert state.working.risk_per_trade == D(".005")
        assert state.kelly[0].state.cap == D(".005")
    elif cap == "working":
        state = state.model_copy(
            update={
                "working": state.working.model_copy(update={"risk_per_trade": D(".00015")}),
            }
        )
        assert limits.max_risk_per_trade_fraction == D(".005")
        assert state.kelly[0].state.cap == D(".005")
    else:
        assert limits.max_risk_per_trade_fraction == state.working.risk_per_trade == D(".005")
    case = intent, inputs, limits, state, derived, policy
    _assert_quantity(case, D("1.5"), clipped=notional > 150, binding=RiskCode.LIMIT_RISK_PER_TRADE)
    # One .001 exchange step has $1.501 stop loss, above the $1.50 isolated budget.
    assert Fraction("1.5") == Fraction(".00015") * 10_000
    assert Fraction("1.501") > Fraction(".00015") * 10_000


@pytest.mark.parametrize(
    ("factors", "expected"),
    [
        ((), D(2)),
        ((D(".5"),), D(1)),
        ((D(".5"), D(".5")), D(".5")),
        ((D(0),), D(0)),
    ],
)
def test_downward_factors_multiply_once_and_zero_vetoes(
    factors: tuple[Decimal, ...],
    expected: Decimal,
) -> None:
    intent, inputs, limits, state, derived, policy = _case()
    policy = replace(policy, downward_multipliers=factors)
    case = intent, inputs, limits, state, derived, policy
    if expected == 0:
        answer = evaluate(*case)
        assert answer.verdict.decision is VerdictDecision.REJECTED
        assert answer.approval is None
        return
    _assert_quantity(case, expected, clipped=bool(factors), binding=RiskCode.LIMIT_RISK_PER_TRADE)
    product = Fraction(1)
    for factor in factors:
        product *= Fraction(factor)
    assert Fraction(expected) == 2 * product


@pytest.mark.parametrize(("remaining", "expected"), [(0, D(2)), (1, D(1))])
def test_resume_multiplier_is_applied_only_while_its_counter_remains(
    remaining: int,
    expected: Decimal,
) -> None:
    intent, inputs, limits, state, derived, policy = _case()
    state = state.model_copy(update={"resume_remaining": remaining, "resume_multiplier": D(".5")})
    _assert_quantity(
        (intent, inputs, limits, state, derived, policy),
        expected,
        clipped=remaining > 0,
        binding=RiskCode.LIMIT_RISK_PER_TRADE,
    )


@pytest.mark.parametrize(("losses", "expected"), [(4, D(2)), (5, D(1)), (6, D(1))])
def test_loss_streak_brake_includes_the_exact_trigger_count(
    losses: int,
    expected: Decimal,
) -> None:
    intent, inputs, limits, state, derived, policy = _case()
    assert policy.method.brake_streak_losses == 5
    assert policy.method.brake_streak_multiplier == D(".5")
    state = state.model_copy(update={"consecutive_losses": losses})
    _assert_quantity(
        (intent, inputs, limits, state, derived, policy),
        expected,
        clipped=losses >= 5,
        binding=RiskCode.LIMIT_RISK_PER_TRADE,
    )


@pytest.mark.parametrize(
    ("sigma", "expected"),
    [(D(".005"), D(2)), (D(".01"), D(1)), (D(".04"), D(".5"))],
)
def test_volatility_brake_uses_the_ratio_and_its_explicit_floor(
    sigma: Decimal,
    expected: Decimal,
) -> None:
    intent, inputs, limits, state, derived, policy = _case()
    assert limits.vol_multiplier_floor == D(".25")
    estimates = tuple(
        replace(row, volatility=replace(row.volatility, sigma_now=sigma))
        for row in derived.instruments
    )
    old_model = derived.cvar_model
    scenarios = replace(old_model.scenarios, sigmas={"BTC": sigma})
    derived = replace(
        derived,
        instruments=estimates,
        cvar_model=replace(old_model, scenarios=scenarios),
        scenario_set_hash=scenarios.scenario_set_hash,
    )
    _assert_quantity(
        (intent, inputs, limits, state, derived, policy),
        expected,
        clipped=sigma > D(".005"),
        binding=RiskCode.LIMIT_RISK_PER_TRADE,
    )
    assert Fraction(expected) == 2 * max(
        Fraction(".25"), min(Fraction(1), Fraction(".005") / Fraction(sigma))
    )


def _loss(case: FamilyCase, *, quantity: Decimal, risk: Decimal, age: int) -> TradeOutcome:
    intent, inputs, _, _, _, _ = case
    return make_outcome(
        symbol=intent.symbol,
        venue=intent.venue,
        quantity=quantity,
        risk_fraction=risk,
        r_net=D(-1),
        pnl_net=-risk * 10_000,
        opened_utc_ns=inputs.now_utc_ns - age - 1,
        closed_utc_ns=inputs.now_utc_ns - age,
    )


@pytest.mark.parametrize("cap", ["risk", "quantity"])
@pytest.mark.parametrize(
    "edge", ["one-nanosecond-inside", "exact-window", "one-nanosecond-outside"]
)
def test_reentry_caps_are_independent_and_the_window_end_is_excluded(cap: str, edge: str) -> None:
    case = _case()
    intent, inputs, limits, state, derived, policy = case
    window = policy.method.martingale_window_s * 1_000_000_000
    age = {
        "one-nanosecond-inside": window - 1,
        "exact-window": window,
        "one-nanosecond-outside": window + 1,
    }[edge]
    loss = _loss(
        case,
        quantity=D(3) if cap == "risk" else D("1.5"),
        risk=D(".00015") if cap == "risk" else D(".0003"),
        age=age,
    )
    inputs = inputs.model_copy(update={"outcomes": (loss,)})
    # A single loss does not meet the five-loss streak brake.
    state = state.model_copy(update={"consecutive_losses": 1})
    inside = age < window
    _assert_quantity(
        (intent, inputs, limits, state, derived, policy),
        D("1.5") if inside else D(2),
        clipped=inside,
        binding=RiskCode.INV_LOSS_CHASING,
    )
    if cap == "risk":
        assert loss.quantity > D(2)  # Quantity cannot accidentally kill the risk-cap mutant.
    else:
        assert loss.risk_fraction * 10_000 > D(2)  # Risk cannot hide a missing quantity cap.


def test_a_breakeven_close_resets_an_older_reentry_loss() -> None:
    case = _case()
    intent, inputs, limits, state, derived, policy = case
    loss = _loss(case, quantity=D("1.5"), risk=D(".00015"), age=2)
    breakeven = loss.model_copy(
        update={
            "trade_ref": f"trd_{ULID_B}",
            "closed_utc_ns": inputs.now_utc_ns - 1,
            "r_net": D(0),
            "pnl_net": D(0),
        }
    )
    inputs = inputs.model_copy(update={"outcomes": (loss, breakeven)})
    _assert_quantity(
        (intent, inputs, limits, state, derived, policy),
        D(2),
        clipped=False,
        binding=RiskCode.INV_LOSS_CHASING,
    )


@pytest.mark.parametrize("source", ["drawdown-hard", "drawdown-working", "day-hard", "day-working"])
@pytest.mark.parametrize("edge", [-1, 0, 1])
def test_state_loss_limit_rejects_at_equality_with_the_specific_reason(
    source: str,
    edge: int,
) -> None:
    intent, inputs, limits, state, derived, policy = _case()
    working = state.working
    if source == "drawdown-working":
        working = working.model_copy(update={"drawdown": D(".10")})
    elif source == "day-working":
        working = working.model_copy(update={"daily_loss": D(".01")})
    drawdown_test = source.startswith("drawdown")
    threshold = (
        min(Fraction(limits.max_drawdown_fraction), Fraction(working.drawdown))
        if drawdown_test
        else min(Fraction(limits.daily_loss_fraction), Fraction(working.daily_loss))
    )
    depth = threshold + edge * Fraction(1, 1_000_000_000_000)
    assert state.day.start_equity is not None
    if drawdown_test:
        # Current equity/NAV stay at 10,000/1. This is a legitimate higher historical
        # high water mark.
        prior_nav = Rational.of(Fraction(1) / (1 - depth))
        ledger = state.ledger.model_copy(update={"hwm_nav": prior_nav, "hwm_closed_nav": prior_nav})
        day = state.day
    else:
        # The daily loss counts closed net results only (RISK-LIMITS-USER-20261127,
        # DayLedger.loss); NAV and its high water mark stay, so no drawdown brake joins the
        # day brake on the edge -1 entry.
        ledger = state.ledger
        day = state.day.model_copy(
            update={"realized_net": Rational.of(-depth * Fraction(state.day.start_equity))}
        )
    state = state.model_copy(update={"ledger": ledger, "day": day, "working": working})
    measured = state.ledger.drawdown if drawdown_test else state.day.loss(state.ledger.nav)
    assert measured == depth
    code = RiskCode.LIMIT_DRAWDOWN if drawdown_test else RiskCode.LIMIT_DAILY_LOSS
    answer = evaluate(intent, inputs, limits, state, derived, policy)
    if edge < 0:
        assert answer.approval is not None, answer.verdict.reason_codes
        assert code not in answer.verdict.reason_codes
    else:
        assert answer.verdict.decision is VerdictDecision.REJECTED
        assert answer.approval is None
        # A verifier's later CALC_FAILURE is not an acceptable replacement for
        # the exact closed-state reason at this public boundary.
        assert answer.verdict.reason_codes == (code,)


@pytest.mark.parametrize(
    ("previous_quantity", "expected", "binding"),
    [
        (D("1.499"), D("1.499"), RiskCode.INV_LOSS_CHASING),
        (D("1.500"), D("1.500"), RiskCode.LIMIT_RISK_PER_TRADE),
        (D("1.501"), D("1.500"), RiskCode.LIMIT_RISK_PER_TRADE),
    ],
)
def test_reentry_quantity_tie_does_not_replace_the_constraint_that_really_clipped(
    previous_quantity: Decimal,
    expected: Decimal,
    binding: RiskCode,
) -> None:
    case = _case()
    intent, inputs, limits, state, derived, policy = case
    state = state.model_copy(
        update={
            "working": state.working.model_copy(update={"risk_per_trade": D(".00015")}),
            "consecutive_losses": 1,
        }
    )
    # Risk $3 is above the current $1.50 working cap, so only the prior quantity
    # comparison can change the binding reason in this three-point boundary.
    loss = _loss(case, quantity=previous_quantity, risk=D(".0003"), age=1)
    inputs = inputs.model_copy(update={"outcomes": (loss,)})
    _assert_quantity(
        (intent, inputs, limits, state, derived, policy),
        expected,
        clipped=True,
        binding=binding,
    )
