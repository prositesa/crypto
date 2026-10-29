"""Adversarial review of Phase 10 task OP2 (test strength): the tests that kill the survivors.

Each test names the review mutant (R<n>, review-teststrength/table.md) it kills. Verifier-only
mutants are killed the way test_engine_mutation_guards.py and test_engine_aggregate.py already
do it: a legitimate approval is re-sealed with ONE changed fact (a larger quantity, another
leverage, inputs that break one OP2 limit) and the independent verifier must refuse it, while
the unchanged or a still-legal re-sealed approval passes (the positive control proves the
forging is sound).
"""

from dataclasses import replace
from decimal import Decimal
from hashlib import sha256
from typing import Any, Final

import pytest

from tests.unit.risk.engine_support import registered_for
from tests.unit.risk.family_support import FamilyCase
from tests.unit.risk.input_support import NOW_UTC_NS, make_position
from tests.unit.risk.op2_support import (
    FAST_LIMITS,
    NS_PER_S,
    PARTIAL_AGE_NS,
    VALID_UNTIL,
    authorised,
    fast_limits,
    fast_use,
    with_partial_depth,
)
from tests.unit.risk.support import ARMING_ID, TRADE_ID, intent_document
from tests.unit.risk.test_engine_aggregate import _ai, judged, rebound, scope, verified, world
from tests.unit.risk.test_engine_evaluate import _terms
from trader_domain.guard_wire import encode
from trader_domain.risk_aggregate import FastBudget, FastUse
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_evaluate import decide
from trader_domain.risk_inputs import DepthFact, FastBookUse, RiskInputs
from trader_domain.risk_intent import AuthorityKind, IntentEffect, TradeIntent
from trader_domain.risk_ports import GateAnswer
from trader_domain.risk_records import content_hash
from trader_domain.risk_verdict import VerdictDecision
from trader_domain.risk_verify import verify_approval
from trader_domain.venues import VenueId

D = Decimal
APPROVED: Final = frozenset({VerdictDecision.APPROVED, VerdictDecision.APPROVED_CLIPPED})
PLAN: Final = AuthorityKind.PLAN


def _codes(case: FamilyCase) -> tuple[RiskCode, ...]:
    return decide(*case).verdict.reason_codes


def _resealed(
    answer: GateAnswer, *, verdict: dict[str, Any], approval: dict[str, Any]
) -> GateAnswer:
    sealed = answer.approval
    assert sealed is not None
    changed = answer.verdict.model_copy(update=verdict)
    moved = sealed.model_copy(update={**approval, "verdict_hash": changed.verdict_hash}).sealed()
    return GateAnswer(verdict=changed, approval=moved)


def _requantified(answer: GateAnswer, quantity: Decimal) -> GateAnswer:
    """``answer`` re-sealed for ``quantity`` (its notional stated generously: the verifier only
    requires the stated notional to cover the real one)."""
    sealed = answer.approval
    assert sealed is not None
    stop = sealed.stop
    if stop.quantity is not None:
        stop = stop.model_copy(update={"quantity": quantity})
    return _resealed(
        answer,
        verdict={
            "approved_quantity": quantity,
            "approved_notional_usd": quantity * 100_000,
            "approved_notional_fraction": quantity * 10,
        },
        approval={"quantity": quantity, "stop": stop},
    )


def _at_leverage(answer: GateAnswer, leverage: int) -> GateAnswer:
    return _resealed(
        answer, verdict={"effective_leverage": leverage}, approval={"target_leverage": leverage}
    )


def _on_inputs(answer: GateAnswer, inputs: RiskInputs) -> GateAnswer:
    """``answer`` re-sealed as if judged on ``inputs`` (only the inputs hash changes)."""
    inputs_hash = content_hash(inputs.canonical_snapshot())
    return _resealed(
        answer, verdict={"inputs_hash": inputs_hash}, approval={"inputs_hash": inputs_hash}
    )


def _with_use(case: FamilyCase, use: FastBookUse) -> FamilyCase:
    intent, inputs, limits, state, derived, policy = case
    return intent, inputs.model_copy(update={"fast_use": use}), limits, state, derived, policy


# --- verifier-only survivors ----------------------------------------------------------------------


def test_r1_the_verifier_refuses_a_fast_approval_above_the_fast_share() -> None:
    """R1: the verifier's FAST share of the normal risk (0.5) is its own check."""
    case = authorised()
    answer = decide(*case)
    assert answer.verdict.approved_quantity == D("0.009")
    assert verify_approval(*case, answer)
    assert verify_approval(*case, _requantified(answer, D("0.008")))
    assert not verify_approval(*case, _requantified(answer, D("0.010")))


@pytest.mark.parametrize(("open_trades", "valid"), [(1, True), (2, False)])
def test_r2_the_verifier_refuses_a_new_fast_trade_at_the_open_trade_limit(
    open_trades: int, valid: bool
) -> None:
    """R2: count = limit - 1 verifies, count = limit is refused by the verifier itself."""
    case = authorised()
    answer = decide(*case)
    moved = _with_use(case, fast_use(open_trades=open_trades))
    assert verify_approval(*moved, _on_inputs(answer, moved[1])) is valid


@pytest.mark.parametrize(("loss", "valid"), [(D("49.99999999"), True), (D(50), False)])
def test_r3_the_verifier_refuses_a_fast_entry_at_the_daily_cap(loss: Decimal, valid: bool) -> None:
    """R3: the cap minus 1E-8 verifies, the cap (0.005 x 10,000 = 50 USD) is refused."""
    case = authorised()
    answer = decide(*case)
    moved = _with_use(case, fast_use(day_loss_usd=loss))
    assert verify_approval(*moved, _on_inputs(answer, moved[1])) is valid


def test_r4_the_verifier_takes_the_smaller_recorded_size_factor() -> None:
    """R4: with the recorded factor 0.5 the engine approves 0.004; the 0.009 that the registered
    factor alone allows is refused by the verifier."""
    case = authorised(recorded_factor="0.5")
    answer = decide(*case)
    assert answer.verdict.approved_quantity == D("0.004")
    assert verify_approval(*case, answer)
    assert not verify_approval(*case, _requantified(answer, D("0.009")))


def test_r5_the_verifier_skips_the_lowest_leverage_check_only_at_the_leverage_in_force() -> None:
    """R5: L* is 1; a FAST approval at 3 verifies only while 3 is the symbol's leverage in
    force."""
    kept = authorised(leverage_in_force=3)
    answer = decide(*kept)
    assert answer.verdict.effective_leverage == 3
    assert verify_approval(*kept, answer)
    plain = authorised()
    lowest = decide(*plain)
    assert lowest.verdict.effective_leverage == 1
    assert not verify_approval(*plain, _at_leverage(lowest, 3))
    other = authorised(leverage_in_force=4)
    at_four = decide(*other)
    assert at_four.verdict.effective_leverage == 4
    assert not verify_approval(*other, _at_leverage(at_four, 3))


def test_r6_the_verifier_ages_a_lower_bound_by_the_partial_depth_age() -> None:
    """R6: a 1 s old lower bound verifies; the same approval on a 1 s + 1 ns old one does not."""
    fresh = with_partial_depth(authorised(), ask_usd=D(5000), age_ns=PARTIAL_AGE_NS)
    answer = decide(*fresh)
    assert answer.verdict.approved_quantity == D("0.006")
    assert verify_approval(*fresh, answer)
    stale = with_partial_depth(authorised(), ask_usd=D(5000), age_ns=PARTIAL_AGE_NS + 1)
    assert not verify_approval(*stale, _on_inputs(answer, stale[1]))


def test_r9_the_verifier_refuses_fast_facts_older_than_the_account_age() -> None:
    """R9: facts read 10 s ago (the account age) verify; 10 s + 1 ns ago they do not."""
    case = authorised()
    answer = decide(*case)
    edge = _with_use(case, fast_use(as_of_utc_ns=NOW_UTC_NS - 10 * NS_PER_S))
    assert verify_approval(*edge, _on_inputs(answer, edge[1]))
    old = _with_use(case, fast_use(as_of_utc_ns=NOW_UTC_NS - 10 * NS_PER_S - 1))
    assert not verify_approval(*old, _on_inputs(answer, old[1]))


# --- engine survivors -----------------------------------------------------------------------------


def _one_side(case: FamilyCase, *, bid: DepthFact | None) -> FamilyCase:
    intent, inputs, limits, state, derived, policy = case
    (market,) = inputs.markets
    liquidity = market.liquidity.model_copy(update={"bid_depth": bid})
    market = market.model_copy(update={"liquidity": liquidity})
    return intent, inputs.model_copy(update={"markets": (market,)}), limits, state, derived, policy


@pytest.mark.parametrize("bid", ["missing", "stale"])
def test_r10_r26_the_gate_needs_a_fresh_depth_fact_on_both_sides(bid: str) -> None:
    """R10, R26: without a fresh DepthSample both sides' facts must be fresh (deviation 6), even
    though a buy reads only the asks."""
    case = with_partial_depth(authorised(), ask_usd=D(5000))
    assert decide(*case).verdict.approved_quantity == D("0.006")
    fact = (
        None
        if bid == "missing"
        else DepthFact(
            value_usd=D(1_000_000),
            coverage_bps=20,
            exact=False,
            as_of_utc_ns=NOW_UTC_NS - PARTIAL_AGE_NS - 1,
        )
    )
    assert _codes(_one_side(case, bid=fact)) == (RiskCode.LIQUIDITY_UNKNOWN,)


def test_r11_a_depth_fact_is_also_aged_by_the_price_age() -> None:
    """R11: an exact fact 4 s old is within the 5 s snapshot age but not within a 3 s price age."""
    intent, inputs, limits, state, derived, policy = with_partial_depth(
        authorised(), ask_usd=D(5000), exact=True, age_ns=4 * NS_PER_S
    )
    terms = replace(policy.book_terms, max_price_age_ns=3 * NS_PER_S)
    case = intent, inputs, limits, state, derived, replace(policy, book_terms=terms)
    assert _codes(case) == (RiskCode.LIQUIDITY_UNKNOWN,)


def _latched(case: FamilyCase, where: str) -> FamilyCase:
    intent, inputs, limits, state, derived, policy = case
    assert policy.guard is not None
    assert not policy.fast
    guard = policy.guard
    if where == "total":
        guard = replace(guard, fast_latch_total=True)
    else:
        venues = {venue: replace(facts, fast_latch=True) for venue, facts in guard.venues.items()}
        guard = replace(guard, venues=venues)
    return intent, inputs, limits, state, derived, replace(policy, guard=guard)


@pytest.mark.parametrize("where", ["total", "venue"])
def test_r12_a_fast_latch_blocks_a_fast_class_entry_but_not_a_normal_one(where: str) -> None:
    """R12: the guard's FAST latches stop a recorded FAST entry under a P4 (non-fast) policy."""
    assert _codes(_latched(authorised(), where)) == (RiskCode.GUARD_BLOCKED,)
    assert decide(*_latched(authorised(PLAN), where)).verdict.decision in APPROVED


def _tight_fast_headroom(case: FamilyCase) -> FamilyCase:
    intent, inputs, limits, state, derived, policy = case
    assert policy.guard is not None
    venues = {
        venue: replace(facts, headroom_fast_usd=D(1))
        for venue, facts in policy.guard.venues.items()
    }
    guard = replace(policy.guard, venues=venues, headroom_fast_total_usd=D(1))
    return intent, inputs, limits, state, derived, replace(policy, guard=guard)


def test_r13_a_fast_class_entry_is_charged_to_the_fast_headroom() -> None:
    """R13: a 1 USD fast headroom refuses or shrinks the FAST entry (0.009 risks about 11 USD); a
    NORMAL entry on the same guard is not charged to it."""
    assert _codes(_tight_fast_headroom(authorised())) == (RiskCode.CEILING_HEADROOM,)
    normal = decide(*_tight_fast_headroom(authorised(PLAN)))
    assert normal.verdict.approved_quantity == D("0.018")


def _arming(case: FamilyCase) -> FamilyCase:
    """``world``'s AI entry as a FAST-class ARMING with the FAST limits and empty FAST facts."""
    intent, inputs, limits, state, derived, policy = _ai(case)
    document = intent.model_dump(mode="json") | {
        "authority_ref": ARMING_ID,
        "authority_kind": "ARMING",
        "authority_valid_until_utc_ns": VALID_UNTIL,
        "budget_class": "FAST",
    }
    changed = TradeIntent.model_validate(document)
    assert policy.guard is not None
    guard = replace(policy.guard, registered_authorities={ARMING_ID: registered_for(changed)})
    inputs = inputs.model_copy(update={"fast_use": fast_use()})
    return (
        changed,
        inputs,
        limits,
        state,
        derived,
        replace(policy, guard=guard, fast_limits=FAST_LIMITS),
    )


def test_r15_a_fast_class_aggregate_entry_needs_a_known_aggregate_fast_budget() -> None:
    """R15: on an AGGREGATE scope a FAST-class entry is a fast candidate (P4 policy not fast)."""
    case = _arming(world())
    assert not case[5].fast
    answer = judged(case, scope(case))
    assert answer.verdict.reason_codes == (RiskCode.CALC_FAILURE,)
    assert answer.verdict.gates is not None
    assert "aggregate fast budget: UNKNOWN" in answer.verdict.gates.notes


def test_r14_the_aggregate_fast_budget_is_tightened_by_the_fast_limits_in_decide() -> None:
    """R14: a budget of 5 trades with 2 used on Bybit is full for a FAST-class entry whose own
    limit is 2 trades; with 1 used it has room."""
    case = _arming(world())
    budget = FastBudget(
        max_trades=5,
        daily_loss_fraction=D("0.02"),
        day_start_equity_usd=D(11_000),
        uses=(FastUse(venue=VenueId.BYBIT, trades=2, day_loss_usd=D(0)),),
    )
    full = judged(case, scope(case, fast=budget))
    assert full.verdict.reason_codes == (RiskCode.LIMIT_OPEN_POSITIONS,)
    room = replace(budget, uses=(FastUse(venue=VenueId.BYBIT, trades=1, day_loss_usd=D(0)),))
    assert judged(case, scope(case, fast=room)).verdict.decision in APPROVED


# --- schema, inputs and wiring survivors ----------------------------------------------------------


def test_r16_not_after_may_equal_the_authoritys_valid_until() -> None:
    """R16 (K39): not_after = min(plan valid_until, authority valid_until) equals the authority's
    valid_until whenever the authority expires first."""
    until = NOW_UTC_NS + 3600 * NS_PER_S
    document = intent_document(authority_valid_until_utc_ns=until, not_after_utc_ns=until)
    assert TradeIntent.model_validate(document).not_after_utc_ns == until


@pytest.mark.parametrize(
    ("start", "loss", "refused"),
    [(D(5000), D(25), True), (D(5000), D("24.99"), False), (D(20_000), D(60), False)],
)
def test_r17_the_fast_cap_is_a_share_of_the_day_start_equity(
    start: Decimal, loss: Decimal, refused: bool
) -> None:
    """R17: the cap is 0.005 x the day-start equity of the facts, never the equity now (10,000)."""
    case = authorised(use=fast_use(day_start_equity_usd=start, day_loss_usd=loss))
    if refused:
        assert _codes(case) == (RiskCode.FAST_DAILY_LOSS,)
    else:
        assert decide(*case).verdict.approved_quantity == D("0.009")


def test_r18_the_partial_depth_age_enters_the_policy_hash_when_given() -> None:
    policy = with_partial_depth(authorised(), ask_usd=D(5000))[5]
    assert policy.gate_policy is not None
    older = replace(policy.gate_policy, partial_depth_max_age_ns=2 * PARTIAL_AGE_NS)
    assert replace(policy, gate_policy=older).policy_hash != policy.policy_hash


def test_r19_policy_terms_carry_the_fast_limits_into_the_policy() -> None:
    policy = authorised()[5]
    terms = replace(_terms(policy), fast_limits=FAST_LIMITS)
    made = terms.policy(
        funding=policy.funding,
        reference_equity=policy.reference_equity,
        gate_codes=policy.gate_codes,
        ceiling=policy.ceiling,
        guard=policy.guard,
        guard_origin=policy.guard_origin,
        guard_leverage=policy.guard_leverage,
    )
    assert made.fast_limits == FAST_LIMITS


@pytest.mark.parametrize("field", ["day_loss_usd", "open_trades", "day_start_equity_usd"])
def test_r20_r33_fast_book_facts_refuse_a_negative_value(field: str) -> None:
    value: object = -1 if field == "open_trades" else D(-1)
    with pytest.raises(ValueError, match=field):
        fast_use(**{field: value})


def test_r24_a_leverage_in_force_below_l_star_is_never_kept() -> None:
    """R24: with the whole normal share (0.018 needs leverage 5: L* = 5) a FAST entry whose
    symbol is at leverage 2 keeps L* and the full size, never 2 with a smaller one."""
    case = authorised(limits=fast_limits(risk_fraction_of_normal=D(1)), leverage_in_force=2)
    answer = decide(*case)
    assert answer.verdict.approved_quantity == D("0.018")
    assert answer.verdict.effective_leverage == 5


def test_r25_the_fast_facts_age_is_the_account_age_not_the_price_age() -> None:
    """R25: with an account age of 20 s and a price age of 10 s, facts 15 s old count."""
    intent, inputs, limits, state, derived, policy = authorised(
        use=fast_use(as_of_utc_ns=NOW_UTC_NS - 15 * NS_PER_S)
    )
    terms = replace(policy.book_terms, max_account_age_ns=20 * NS_PER_S)
    case = intent, inputs, limits, state, derived, replace(policy, book_terms=terms)
    assert decide(*case).verdict.approved_quantity == D("0.009")


def _widening(loss: Decimal) -> FamilyCase:
    """The held FAST trade (0.009 BTC from 82,760.00, stop 81,518.60) widening its stop to
    81,000.00 under its arming, the FAST day at ``loss`` of its 50 USD cap."""
    intent, inputs, limits, state, derived, policy = authorised(use=fast_use(day_loss_usd=loss))
    held = make_position(quantity=D("0.009"))
    (account,) = inputs.accounts
    inputs = inputs.model_copy(
        update={"accounts": (account.model_copy(update={"positions": (held,)}),)}
    )
    document = intent.model_dump(mode="json") | {
        "action": "MOVE_PROTECTION",
        "trade_ref": TRADE_ID,
        "leg": 2,
        "sizing": None,
        "leverage_request": None,
        "margin_type_pref": None,
        "invalidation_price": None,
        "order_kind": None,
        "entry_price": None,
        "time_in_force": None,
        "protection": {
            "stop": {"trigger_price": "81000.00", "working_type": "MARK_PRICE"},
            "take_profits": [],
            "trailing": None,
        },
    }
    return TradeIntent.model_validate(document), inputs, limits, state, derived, policy


def test_r28_a_fast_class_widening_draws_on_the_fast_day() -> None:
    """R28 (item 4: every risk-INCREASING FAST intent): a widened stop of a FAST trade is refused
    RISK.FAST_DAILY_LOSS once the FAST day is at its cap (its own refusal without the exhausted
    day is the per-trade risk limit: the FAST day is what the code names)."""
    fresh = decide(*_widening(D(0)))
    assert fresh.verdict.effect is IntentEffect.RISK_INCREASING
    assert fresh.verdict.reason_codes == (RiskCode.LIMIT_RISK_PER_TRADE,)
    exhausted = decide(*_widening(D(50)))
    assert exhausted.verdict.effect is IntentEffect.RISK_INCREASING
    assert exhausted.verdict.reason_codes == (RiskCode.FAST_DAILY_LOSS,)


def _on_guard(answer: GateAnswer, case: FamilyCase) -> GateAnswer:
    """``answer`` re-sealed as if judged under ``case``'s guard snapshot (policy hash and the
    provenance's guard hash rebound; nothing else changes)."""
    policy = case[5]
    sealed = answer.approval
    assert sealed is not None
    assert sealed.provenance is not None
    assert policy.guard is not None
    provenance = sealed.provenance.model_copy(
        update={"guard_snapshot_sha256": sha256(encode(policy.guard)).hexdigest()}
    )
    return _resealed(
        answer, verdict={"policy_hash": policy.policy_hash}, approval={"provenance": provenance}
    )


@pytest.mark.parametrize("where", ["total", "venue"])
def test_r8_the_verifier_refuses_a_fast_class_approval_under_a_fast_latch(where: str) -> None:
    """R8: the verifier's own raw-gate check of the guard's FAST latches covers a recorded FAST
    entry under a P4 (non-fast) policy."""
    case = authorised()
    answer = decide(*case)
    assert verify_approval(*case, _on_guard(answer, case))
    latched = _latched(case, where)
    assert not verify_approval(*latched, _on_guard(answer, latched))


def test_r7_the_verifier_tightens_the_aggregate_fast_budget_by_the_fast_limits() -> None:
    """R7: an approval judged with 1 FAST trade used on Bybit, re-sealed for a scope with 2 used
    of a 5-trade budget, is refused: the FAST-class entry's own limit is 2 trades."""
    case = _arming(world())
    budget = FastBudget(
        max_trades=5,
        daily_loss_fraction=D("0.02"),
        day_start_equity_usd=D(11_000),
        uses=(FastUse(venue=VenueId.BYBIT, trades=1, day_loss_usd=D(0)),),
    )
    room = scope(case, fast=budget)
    approved = judged(case, room)
    assert approved.verdict.decision in APPROVED
    assert verified(case, rebound(case, approved, room, case[1]), room)
    used = (FastUse(venue=VenueId.BYBIT, trades=2, day_loss_usd=D(0)),)
    full = scope(case, fast=replace(budget, uses=used))
    assert not verified(case, rebound(case, approved, full, case[1]), full)
