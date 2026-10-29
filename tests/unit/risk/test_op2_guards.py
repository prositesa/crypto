"""Phase 10 task OP2, review round 2: the guards each OP2 rule needs (examples and goldens).

Plan: .cache/p10-design/PLAN.md, OP2 items 1 to 6, K28, K38, K39, Q3 and Q10. Every test here
fails without the behaviour it names (the review of 2026-10-29 found each one unguarded, its
mutant named in the docstring as R<n> of the review's table). Engine rules are shown on
``decide``; the independent verifier's own checks are shown the house way
(test_engine_mutation_guards, test_engine_aggregate.rebound): a legitimate approval re-sealed
with ONE changed fact must be refused by ``verify_approval``, and the same re-sealing over a fact
that keeps the approval legal still verifies (the positive control proves the forging sound).

The case is ``op2_support.authorised`` (``engine_support.entry_case`` as an AI ENTER_LONG of
BTCUSDT at 82,760.00, stop 81,518.60, best ask 82,784.40, step 0.001, a 10,000 USD virtual
PAPER account; FAST limits 0.5, 2 and 0.005): 0.018 under a brain PLAN, 0.009 under an ARMING.
A depth cap of 10% of d USD at the best ask allows floor(d / 10 / 82,784.40, 0.001): 0.001 for
d = 1,000 and 0.006 for d = 5,000. The FAST day's cap is 0.005 x 10,000 = 50 USD.
"""

from dataclasses import replace
from decimal import Decimal
from hashlib import sha256
from typing import Any, Final

import pytest

from tests.unit.risk.engine_support import management_case, on_book, registered_for
from tests.unit.risk.family_support import FamilyCase
from tests.unit.risk.input_support import NOW_UTC_NS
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
from tests.unit.risk.support import ARMING_ID, intent_document
from tests.unit.risk.test_engine_aggregate import _ai, judged, rebound, scope, verified, world
from tests.unit.risk.test_engine_evaluate import _terms
from trader_domain.guard_wire import encode
from trader_domain.risk_aggregate import FastBudget, FastUse
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_evaluate import EvaluationPolicy, decide
from trader_domain.risk_inputs import DepthFact, FastBookUse, RiskInputs
from trader_domain.risk_intent import AuthorityKind, IntentEffect, RiskBook, TradeIntent
from trader_domain.risk_ports import GateAnswer
from trader_domain.risk_records import content_hash
from trader_domain.risk_replay import DecisionContext
from trader_domain.risk_verdict import VerdictDecision
from trader_domain.risk_verify import verify_approval
from trader_domain.venues import VenueId

D = Decimal
APPROVED: Final = frozenset({VerdictDecision.APPROVED, VerdictDecision.APPROVED_CLIPPED})
PLAN: Final = AuthorityKind.PLAN
FAST_QUANTITY: Final = D("0.009")
SNAPSHOT_AGE_NS: Final = 5 * NS_PER_S
"""``engine_support.test_gate_policy``'s ``depth_snapshot_max_age_ns``."""
GENESIS: Final = "0" * 64


def _codes(case: FamilyCase) -> tuple[RiskCode, ...]:
    return decide(*case).verdict.reason_codes


def _quantity(case: FamilyCase) -> Decimal | None:
    return decide(*case).verdict.approved_quantity


# --- forging helpers (one changed fact, every seal repaired) --------------------------------------


def _resealed(
    answer: GateAnswer, *, verdict: dict[str, Any], approval: dict[str, Any]
) -> GateAnswer:
    """``answer`` with ``verdict`` and ``approval`` (or ``protection_approval``) changed and the
    verdict hash the approval names repaired."""
    changed = answer.verdict.model_copy(update=verdict)
    update = {**approval, "verdict_hash": changed.verdict_hash}
    if answer.protection_approval is not None:
        moved = answer.protection_approval.model_copy(update=update).sealed()
        return GateAnswer(verdict=changed, approval=None, protection_approval=moved)
    sealed = answer.approval
    assert sealed is not None
    return GateAnswer(verdict=changed, approval=sealed.model_copy(update=update).sealed())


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


def _on_policy(answer: GateAnswer, policy: EvaluationPolicy) -> GateAnswer:
    """``answer`` re-sealed as if judged under ``policy`` (its policy hash, and the provenance's
    guard hash, rebound; nothing else changes)."""
    assert policy.guard is not None
    sealed = answer.approval if answer.approval is not None else answer.protection_approval
    assert sealed is not None
    approval: dict[str, Any] = {}
    if sealed.provenance is not None:
        approval["provenance"] = sealed.provenance.model_copy(
            update={"guard_snapshot_sha256": sha256(encode(policy.guard)).hexdigest()}
        )
    return _resealed(answer, verdict={"policy_hash": policy.policy_hash}, approval=approval)


def _with_use(case: FamilyCase, use: FastBookUse) -> FamilyCase:
    intent, inputs, limits, state, derived, policy = case
    return intent, inputs.model_copy(update={"fast_use": use}), limits, state, derived, policy


def _with_policy(case: FamilyCase, **changes: Any) -> FamilyCase:
    intent, inputs, limits, state, derived, policy = case
    return intent, inputs, limits, state, derived, replace(policy, **changes)


def _liquidity(case: FamilyCase, **changes: Any) -> FamilyCase:
    """``case`` whose one market's liquidity facts take ``changes``."""
    intent, inputs, limits, state, derived, policy = case
    (market,) = inputs.markets
    liquidity = market.liquidity.model_copy(update=changes)
    market = market.model_copy(update={"liquidity": liquidity})
    return intent, inputs.model_copy(update={"markets": (market,)}), limits, state, derived, policy


def _sample(case: FamilyCase, *, age_ns: int, band: Decimal | None = None) -> FamilyCase:
    """``case`` whose ``DepthSample`` was read ``age_ns`` ago, over ``band`` when given."""
    sample = case[1].markets[0].liquidity.depth
    assert sample is not None
    update: dict[str, object] = {"as_of_utc_ns": case[1].now_utc_ns - age_ns}
    if band is not None:
        update["band_fraction"] = band
    return _liquidity(case, depth=sample.model_copy(update=update))


def _book_judged(case: FamilyCase, *, judged_book: bool) -> FamilyCase:
    intent, inputs, limits, state, derived, policy = case
    (market,) = inputs.markets
    quality = market.quality.model_copy(update={"book_judged": judged_book})
    market = market.model_copy(update={"quality": quality})
    return intent, inputs.model_copy(update={"markets": (market,)}), limits, state, derived, policy


def _stale_bid() -> DepthFact:
    """A bid-side lower bound one nanosecond older than the partial-depth age."""
    return DepthFact(
        value_usd=D(1_000_000),
        coverage_bps=20,
        exact=False,
        as_of_utc_ns=NOW_UTC_NS - PARTIAL_AGE_NS - 1,
    )


# --- item 5: the depth source is the gate's (review finding 1) ------------------------------------

_SAMPLE_FAULTS: Final[dict[str, dict[str, Any]]] = {
    "older than the snapshot age": {"age_ns": SNAPSHOT_AGE_NS + NS_PER_S},
    "wider than the band": {"age_ns": 0, "band": D("0.02")},
}
"""A ``DepthSample`` the gate does not take although it is within the price age (10 s): read 6 s
ago against the 5 s snapshot age, or measured over 2% of the mid against the 0.5% band."""


@pytest.mark.parametrize("fault", list(_SAMPLE_FAULTS))
def test_item5_a_sample_the_gate_refuses_never_sets_the_depth_cap(fault: str) -> None:
    """Alone the sample is refused RISK.LIQUIDITY_UNKNOWN (P4). With fresh depth facts beside it
    (ask lower bound 1,000 USD), the size is the facts' 0.001 BTC, never the sample's 468,063 USD
    of asks (which would leave the risk budget's 0.009)."""
    alone = _sample(authorised(), **_SAMPLE_FAULTS[fault])
    assert _codes(alone) == (RiskCode.LIQUIDITY_UNKNOWN,)
    case = _sample(
        with_partial_depth(authorised(), ask_usd=D(1000), keep_sample=True),
        **_SAMPLE_FAULTS[fault],
    )
    answer = decide(*case)
    assert answer.verdict.approved_quantity == D("0.001")
    assert answer.verdict.binding_constraint is RiskCode.DEPTH_TOO_THIN
    assert verify_approval(*case, answer)


def test_item5_a_sample_older_than_the_price_age_never_sets_the_depth_cap() -> None:
    """With a 3 s price age a sample read 4 s ago passes the snapshot age (5 s) but is no price:
    alone it is refused (P4); beside fresh facts the facts size the entry."""
    three = 3 * NS_PER_S

    def short_prices(case: FamilyCase) -> FamilyCase:
        return _with_policy(case, book_terms=replace(case[5].book_terms, max_price_age_ns=three))

    alone = short_prices(_sample(authorised(), age_ns=4 * NS_PER_S))
    assert _codes(alone) == (RiskCode.LIQUIDITY_UNKNOWN,)
    both = short_prices(
        _sample(
            with_partial_depth(authorised(), ask_usd=D(1000), keep_sample=True),
            age_ns=4 * NS_PER_S,
        )
    )
    assert _quantity(both) == D("0.001")


@pytest.mark.parametrize("fault", list(_SAMPLE_FAULTS))
def test_item5_the_verifier_sizes_on_the_fact_when_the_sample_does_not_count(fault: str) -> None:
    """The verifier's own depth: the 0.001 approval re-sealed for 0.009 is refused over the
    sample the gate refuses, and verifies over the same inputs with that sample counting."""
    facts = with_partial_depth(authorised(), ask_usd=D(1000), keep_sample=True)
    bad = _sample(facts, **_SAMPLE_FAULTS[fault])
    answer = decide(*bad)
    assert answer.verdict.approved_quantity == D("0.001")
    forged = _requantified(answer, FAST_QUANTITY)
    assert not verify_approval(*bad, _on_inputs(forged, bad[1]))
    good = _sample(facts, age_ns=0)
    assert verify_approval(*good, _on_inputs(forged, good[1]))


@pytest.mark.parametrize("bid", ["missing", "stale"])
def test_item5_the_gate_needs_a_fresh_depth_fact_on_both_sides(bid: str) -> None:
    """R10, R26: without a counting DepthSample both sides' facts must be fresh, although a buy
    reads only the asks; the verifier refuses the facts approval re-sealed over such inputs."""
    case = with_partial_depth(authorised(), ask_usd=D(5000))
    answer = decide(*case)
    assert answer.verdict.approved_quantity == D("0.006")
    assert verify_approval(*case, answer)
    one_side = _liquidity(case, bid_depth=None if bid == "missing" else _stale_bid())
    assert _codes(one_side) == (RiskCode.LIQUIDITY_UNKNOWN,)
    assert not verify_approval(*one_side, _on_inputs(answer, one_side[1]))


def test_item5_a_depth_fact_is_also_aged_by_the_price_age() -> None:
    """R11: an exact fact 4 s old is within the 5 s snapshot age but not within a 3 s price age;
    with a 5 s price age it counts."""
    case = with_partial_depth(authorised(), ask_usd=D(5000), exact=True, age_ns=4 * NS_PER_S)
    terms = case[5].book_terms
    short = _with_policy(case, book_terms=replace(terms, max_price_age_ns=3 * NS_PER_S))
    assert _codes(short) == (RiskCode.LIQUIDITY_UNKNOWN,)
    edge = _with_policy(case, book_terms=replace(terms, max_price_age_ns=4 * NS_PER_S))
    assert _quantity(edge) == D("0.006")


def test_item5_the_verifier_ages_a_lower_bound_by_the_partial_depth_age() -> None:
    """R6: a 1 s old lower bound verifies; the same approval on a 1 s + 1 ns old one does not."""
    fresh = with_partial_depth(authorised(), ask_usd=D(5000), age_ns=PARTIAL_AGE_NS)
    answer = decide(*fresh)
    assert answer.verdict.approved_quantity == D("0.006")
    assert verify_approval(*fresh, answer)
    stale = with_partial_depth(authorised(), ask_usd=D(5000), age_ns=PARTIAL_AGE_NS + 1)
    assert not verify_approval(*stale, _on_inputs(answer, stale[1]))


# --- item 5: a warm pair trades on its depth facts (review finding 2, K28, Q3) --------------------


def test_item5_a_warm_pair_trades_on_fresh_depth_facts_of_both_sides() -> None:
    """A pair without a judged local book (``book_judged`` false, about 800 of 819 symbols) is
    admitted on the market view's facts of both sides, as the user's answer to Q3 reads ("a
    top-20-level book minimum for depth on pairs not watched in detail; it can only shrink
    size"); without a sample or facts it has no order book (P4)."""
    warm = _book_judged(with_partial_depth(authorised(), ask_usd=D(5000)), judged_book=False)
    answer = decide(*warm)
    assert answer.verdict.approved_quantity == D("0.006")
    assert answer.verdict.binding_constraint is RiskCode.DEPTH_TOO_THIN
    assert verify_approval(*warm, answer)
    bare = _liquidity(warm, bid_depth=None, ask_depth=None)
    assert RiskCode.MISSING_ORDER_BOOK in _codes(bare)


@pytest.mark.parametrize("fault", ["bid missing", "bid stale", "partial age unknown"])
def test_item5_a_warm_pair_without_fresh_facts_of_both_sides_has_no_order_book(
    fault: str,
) -> None:
    warm = _book_judged(with_partial_depth(authorised(), ask_usd=D(5000)), judged_book=False)
    answer = decide(*warm)
    if fault == "partial age unknown":
        gates = warm[5].gate_policy
        assert gates is not None
        case = _with_policy(warm, gate_policy=replace(gates, partial_depth_max_age_ns=None))
    else:
        case = _liquidity(warm, bid_depth=None if fault == "bid missing" else _stale_bid())
    assert RiskCode.MISSING_ORDER_BOOK in _codes(case)
    if fault != "partial age unknown":
        assert not verify_approval(*case, _on_inputs(answer, case[1]))


# --- K38: the class in force is the authority kind's (review findings 3 and 13) -------------------


def test_k38_the_verifier_derives_the_fast_class_itself() -> None:
    """An ARMING entry that does not record its class is approved at the FAST size (0.009) and
    verified; re-sealed for 0.010 (above half the normal risk) the verifier refuses it on its
    own reading of the authority kind, while 0.008 still verifies."""
    case = authorised(budget=False)
    assert case[0].budget_class is None
    answer = decide(*case)
    assert answer.verdict.approved_quantity == FAST_QUANTITY
    assert verify_approval(*case, answer)
    assert verify_approval(*case, _requantified(answer, D("0.008")))
    assert not verify_approval(*case, _requantified(answer, D("0.010")))


def test_k38_the_lab_assumed_arming_draws_on_the_fast_budget() -> None:
    """The lab's assumption of an arming stands for one (H-5): on SIMULATION it takes the FAST
    share and meets the FAST gates, recorded or not; the verifier reads the lab's kind as FAST
    on its own (0.010, above half the normal risk, refused; 0.008 verified)."""
    lab = authorised(budget=False, book="SIMULATION", authority_kind="LAB_ASSUMED_ARMED")
    case = on_book(lab, RiskBook.SIMULATION)
    assert case[0].authority_kind is AuthorityKind.LAB_ASSUMED_ARMED
    answer = decide(*case)
    assert answer.verdict.approved_quantity == FAST_QUANTITY
    assert verify_approval(*case, _requantified(answer, D("0.008")))
    assert not verify_approval(*case, _requantified(answer, D("0.010")))
    assert _codes(_with_use(case, fast_use(open_trades=2))) == (RiskCode.FAST_POSITIONS_MAX,)


# --- item 4: the FAST gates of a risk-increasing protection move (findings 4 and R28) -------------


def _armed_widening(*, limits: Any = FAST_LIMITS, use: FastBookUse | None = None) -> FamilyCase:
    """``engine_support.management_case`` (a fully funded 0.001 BTC long whose stop widens from
    82,000 to 81,518.60) under a registered ARMING that does not record its class, with the FAST
    ``limits`` and the book's FAST facts ``use`` (default: nothing open, nothing lost)."""
    intent, inputs, limits_set, state, derived, policy = management_case()
    document = intent.model_dump(mode="json") | {
        "origin": "AI",
        "authority_ref": ARMING_ID,
        "authority_kind": "ARMING",
        "authority_valid_until_utc_ns": VALID_UNTIL,
        "authority_scope": {
            "symbols": [intent.reference_symbol],
            "clusters": [],
            "families": [],
            "excluded_symbols": [],
            "sides": ["LONG"],
        },
    }
    intent = TradeIntent.model_validate(document)
    assert policy.guard is not None
    guard = replace(policy.guard, registered_authorities={ARMING_ID: registered_for(intent)})
    policy = replace(policy, guard=guard, fast_limits=limits)
    inputs = inputs.model_copy(update={"fast_use": fast_use() if use is None else use})
    return intent, inputs, limits_set, state, derived, policy


def test_item4_a_fast_class_widening_draws_on_the_fast_day() -> None:
    """R28 (item 4: every risk-INCREASING FAST intent): the widening is approved with the day
    clear, refused RISK.FAST_DAILY_LOSS at the cap; the verifier refuses the protection approval
    re-sealed over the day at its cap, and verifies it 1E-8 below."""
    clear = _armed_widening()
    answer = decide(*clear)
    assert answer.verdict.effect is IntentEffect.RISK_INCREASING
    assert answer.verdict.decision is VerdictDecision.APPROVED
    assert answer.protection_approval is not None
    assert verify_approval(*clear, answer)
    at_cap = _armed_widening(use=fast_use(day_loss_usd=D(50)))
    assert _codes(at_cap) == (RiskCode.FAST_DAILY_LOSS,)
    assert not verify_approval(*at_cap, _on_inputs(answer, at_cap[1]))
    below = _armed_widening(use=fast_use(day_loss_usd=D("49.99999999")))
    assert verify_approval(*below, _on_inputs(answer, below[1]))


def test_item4_a_zero_limit_closes_the_fast_path_for_a_widening_too() -> None:
    """Finding 4: with risk.limits.fast.max_open_positions at 0 the widening (which opens no
    trade) is refused RISK.FAST_POSITIONS_MAX; the verifier refuses its approval re-sealed under
    that policy and verifies it under a limit of 1."""
    answer = decide(*_armed_widening())
    assert answer.protection_approval is not None
    closed = _armed_widening(limits=fast_limits(max_open_positions=0))
    assert _codes(closed) == (RiskCode.FAST_POSITIONS_MAX,)
    assert not verify_approval(*closed, _on_policy(answer, closed[5]))
    one = _armed_widening(limits=fast_limits(max_open_positions=1))
    assert verify_approval(*one, _on_policy(answer, one[5]))


# --- the verifier's own FAST checks (review finding: R1 to R9) ------------------------------------


def test_r1_the_verifier_refuses_a_fast_approval_above_the_fast_share() -> None:
    case = authorised()
    answer = decide(*case)
    assert answer.verdict.approved_quantity == FAST_QUANTITY
    assert verify_approval(*case, answer)
    assert verify_approval(*case, _requantified(answer, D("0.008")))
    assert not verify_approval(*case, _requantified(answer, D("0.010")))


@pytest.mark.parametrize(("open_trades", "valid"), [(1, True), (2, False)])
def test_r2_the_verifier_refuses_a_new_fast_trade_at_the_open_trade_limit(
    open_trades: int, *, valid: bool
) -> None:
    """Count = limit - 1 verifies; count = limit is refused by the verifier itself."""
    case = authorised()
    answer = decide(*case)
    moved = _with_use(case, fast_use(open_trades=open_trades))
    assert verify_approval(*moved, _on_inputs(answer, moved[1])) is valid


@pytest.mark.parametrize(("loss", "valid"), [(D("49.99999999"), True), (D(50), False)])
def test_r3_the_verifier_refuses_a_fast_entry_at_the_daily_cap(
    loss: Decimal, *, valid: bool
) -> None:
    """The cap minus 1E-8 verifies, the cap (0.005 x 10,000 = 50 USD) is refused."""
    case = authorised()
    answer = decide(*case)
    moved = _with_use(case, fast_use(day_loss_usd=loss))
    assert verify_approval(*moved, _on_inputs(answer, moved[1])) is valid


def test_r4_the_verifier_takes_the_smaller_recorded_size_factor() -> None:
    """With the recorded factor 0.5 the engine approves 0.004; the 0.009 that the registered
    factor alone allows is refused by the verifier."""
    case = authorised(recorded_factor="0.5")
    answer = decide(*case)
    assert answer.verdict.approved_quantity == D("0.004")
    assert verify_approval(*case, answer)
    assert not verify_approval(*case, _requantified(answer, FAST_QUANTITY))


def test_r5_the_verifier_skips_the_lowest_leverage_check_only_at_the_leverage_in_force() -> None:
    """L* is 1; a FAST approval at 3 verifies only while 3 is the symbol's leverage in force."""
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


def test_r9_the_verifier_refuses_fast_facts_older_than_the_account_age() -> None:
    """Facts read 10 s ago (the account age) verify; 10 s + 1 ns ago they do not."""
    case = authorised()
    answer = decide(*case)
    edge = _with_use(case, fast_use(as_of_utc_ns=NOW_UTC_NS - 10 * NS_PER_S))
    assert verify_approval(*edge, _on_inputs(answer, edge[1]))
    old = _with_use(case, fast_use(as_of_utc_ns=NOW_UTC_NS - 10 * NS_PER_S - 1))
    assert not verify_approval(*old, _on_inputs(answer, old[1]))


def _latched(case: FamilyCase, where: str) -> FamilyCase:
    """``case`` (a P4 policy that is not fast) with the guard's FAST latch set ``where``."""
    policy = case[5]
    assert policy.guard is not None
    assert not policy.fast
    guard = policy.guard
    if where == "total":
        guard = replace(guard, fast_latch_total=True)
    else:
        venues = {venue: replace(facts, fast_latch=True) for venue, facts in guard.venues.items()}
        guard = replace(guard, venues=venues)
    return _with_policy(case, guard=guard)


@pytest.mark.parametrize("where", ["total", "venue"])
def test_r8_r12_a_fast_latch_blocks_a_fast_class_entry_but_not_a_normal_one(where: str) -> None:
    """R12, R27: the guard's FAST latches stop an ARMING entry under a P4 (non-fast) policy and
    leave a brain PLAN entry alone; R8: the verifier refuses the ARMING approval re-sealed under
    the latch."""
    case = authorised()
    assert _codes(_latched(case, where)) == (RiskCode.GUARD_BLOCKED,)
    assert decide(*_latched(authorised(PLAN), where)).verdict.decision in APPROVED
    answer = decide(*case)
    assert verify_approval(*case, _on_policy(answer, case[5]))
    latched = _latched(case, where)
    assert not verify_approval(*latched, _on_policy(answer, latched[5]))


def _tight_fast_headroom(case: FamilyCase) -> FamilyCase:
    policy = case[5]
    assert policy.guard is not None
    venues = {
        venue: replace(facts, headroom_fast_usd=D(1))
        for venue, facts in policy.guard.venues.items()
    }
    guard = replace(policy.guard, venues=venues, headroom_fast_total_usd=D(1))
    return _with_policy(case, guard=guard)


def test_r13_a_fast_class_entry_is_charged_to_the_fast_headroom() -> None:
    """A 1 USD fast headroom refuses the FAST entry (0.009 risks about 11 USD); a NORMAL entry on
    the same guard is not charged to it."""
    assert _codes(_tight_fast_headroom(authorised())) == (RiskCode.CEILING_HEADROOM,)
    assert _quantity(_tight_fast_headroom(authorised(PLAN))) == D("0.018")


def _arming(case: FamilyCase) -> FamilyCase:
    """``world``'s AI entry as an ARMING (class not recorded) with the FAST limits and facts."""
    intent, inputs, limits, state, derived, policy = _ai(case)
    document = intent.model_dump(mode="json") | {
        "authority_ref": ARMING_ID,
        "authority_kind": "ARMING",
        "authority_valid_until_utc_ns": VALID_UNTIL,
    }
    changed = TradeIntent.model_validate(document)
    assert policy.guard is not None
    guard = replace(policy.guard, registered_authorities={ARMING_ID: registered_for(changed)})
    inputs = inputs.model_copy(update={"fast_use": fast_use()})
    policy = replace(policy, guard=guard, fast_limits=FAST_LIMITS)
    return changed, inputs, limits, state, derived, policy


def test_r15_a_fast_class_aggregate_entry_needs_a_known_aggregate_fast_budget() -> None:
    """On an AGGREGATE scope an ARMING entry is a fast candidate (the P4 policy is not fast)."""
    case = _arming(world())
    assert not case[5].fast
    answer = judged(case, scope(case))
    assert answer.verdict.reason_codes == (RiskCode.CALC_FAILURE,)
    assert answer.verdict.gates is not None
    assert "aggregate fast budget: UNKNOWN" in answer.verdict.gates.notes


def _budget(trades: int) -> FastBudget:
    return FastBudget(
        max_trades=5,
        daily_loss_fraction=D("0.02"),
        day_start_equity_usd=D(11_000),
        uses=(FastUse(venue=VenueId.BYBIT, trades=trades, day_loss_usd=D(0)),),
    )


def test_r14_r7_the_aggregate_fast_budget_is_tightened_by_the_fast_limits() -> None:
    """R14 (decide's call site): a budget of 5 trades with 2 used on Bybit is full for an ARMING
    entry whose own limit is 2 trades; with 1 used it has room. R7 (the verifier): that approval
    re-sealed for the scope with 2 used is refused."""
    case = _arming(world())
    full = judged(case, scope(case, fast=_budget(2)))
    assert full.verdict.reason_codes == (RiskCode.LIMIT_OPEN_POSITIONS,)
    room = scope(case, fast=_budget(1))
    approved = judged(case, room)
    assert approved.verdict.decision in APPROVED
    assert verified(case, rebound(case, approved, room, case[1]), room)
    used = scope(case, fast=_budget(2))
    assert not verified(case, rebound(case, approved, used, case[1]), used)


# --- schema, inputs and wiring --------------------------------------------------------------------


def test_r16_not_after_may_equal_the_authoritys_valid_until() -> None:
    """K39: not_after = min(plan valid_until, authority valid_until) equals the authority's
    valid_until whenever the authority expires first (every code-rule fire)."""
    until = NOW_UTC_NS + 3600 * NS_PER_S
    document = intent_document(authority_valid_until_utc_ns=until, not_after_utc_ns=until)
    assert TradeIntent.model_validate(document).not_after_utc_ns == until


@pytest.mark.parametrize(
    ("start", "loss", "refused"),
    [(D(5000), D(25), True), (D(5000), D("24.99"), False), (D(20_000), D(60), False)],
)
def test_r17_the_fast_cap_is_a_share_of_the_day_start_equity(
    start: Decimal, loss: Decimal, *, refused: bool
) -> None:
    """The cap is 0.005 x the day-start equity of the facts, never the equity now (10,000)."""
    case = authorised(use=fast_use(day_start_equity_usd=start, day_loss_usd=loss))
    if refused:
        assert _codes(case) == (RiskCode.FAST_DAILY_LOSS,)
    else:
        assert _quantity(case) == FAST_QUANTITY


def test_r18_the_partial_depth_age_enters_the_policy_hash_when_given() -> None:
    policy = with_partial_depth(authorised(), ask_usd=D(5000))[5]
    assert policy.gate_policy is not None
    older = replace(policy.gate_policy, partial_depth_max_age_ns=2 * PARTIAL_AGE_NS)
    assert replace(policy, gate_policy=older).policy_hash != policy.policy_hash
    absent = replace(policy.gate_policy, partial_depth_max_age_ns=None)
    assert "partial_depth_max_age_ns" not in absent.canonical()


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
    """With the whole normal share (0.018 needs leverage 5: L* = 5) a FAST entry whose symbol is
    at leverage 2 keeps L* and the full size, never 2 with a smaller one."""
    case = authorised(limits=fast_limits(risk_fraction_of_normal=D(1)), leverage_in_force=2)
    answer = decide(*case)
    assert answer.verdict.approved_quantity == D("0.018")
    assert answer.verdict.effective_leverage == 5


def test_r25_the_fast_facts_age_is_the_account_age_not_the_price_age() -> None:
    """With an account age of 20 s and a price age of 10 s, facts 15 s old count."""
    case = authorised(use=fast_use(as_of_utc_ns=NOW_UTC_NS - 15 * NS_PER_S))
    terms = replace(case[5].book_terms, max_account_age_ns=20 * NS_PER_S)
    assert _quantity(_with_policy(case, book_terms=terms)) == FAST_QUANTITY


# --- the frozen v1 decision context (review finding 5) --------------------------------------------


def test_a_v1_context_refuses_the_fast_limits_and_the_partial_age() -> None:
    """v1 cannot hold either operand, so its capture refuses them (a FAST decision stored as v1
    would replay without its limits); a P4 policy without them is captured as before."""

    def capture(case: FamilyCase) -> DecisionContext:
        return DecisionContext.capture(*case, record_prev_hash=GENESIS, record_at_utc_ns=0)

    with pytest.raises(ValueError, match="v1 cannot store the FAST limits"):
        capture(authorised())
    plain = authorised(PLAN, budget=False, limits=None)
    with pytest.raises(ValueError, match="partial-depth age"):
        capture(with_partial_depth(plain, ask_usd=D(5000)))
    plain_inputs = plain[1].model_copy(update={"fast_use": None})
    assert capture((plain[0], plain_inputs, *plain[2:])).payload.version == 1
