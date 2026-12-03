"""Isolated guard budgets and registered-authority boundary counterexamples.

All expected monetary bounds use Fraction on explicit raw cash facts. The
private live implementation is never monkeypatched or used to supply an oracle.
M02-027 is equivalent on the public domain: created<=now<deadline already
implies created<deadline. M02-063 is equivalent because at buffered=1 both
branches return zero (floor(0/(1+m_eff))=0 and m_eff>0).

The AMENDMENT 3 / AMD8 M2 goldens pin the whole decide() verdict, as literals,
at the valid_until boundary (with fresh guard facts of any age) and for an id
that registered_authorities lacks, and the registered size factor and the
cluster and family scopes on the approving side.
"""

from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from typing import Any, Final

import pytest

from tests.unit.risk.engine_support import registered_for
from tests.unit.risk.family_support import LONG, FamilyCase, family_case, family_spec
from tests.unit.risk.input_support import NOW_UTC_NS, make_position
from tests.unit.risk.support import ARMING_ID, DECISION_ID, TRADE_ID, make_intent
from trader_domain.canonical_json import canonical_sha256
from trader_domain.clock import NS_PER_S
from trader_domain.contract_family import ContractFamily
from trader_domain.guard_wire import AuthorityKind, AuthoritySide, GuardFacts, RegisteredAuthority
from trader_domain.risk_ceilings import (
    FenceGapCase,
    FenceHeadroomCase,
    FenceLeg,
    FenceLeverageCase,
    FenceRiskCase,
    fence_gap,
    fence_headroom,
    fence_leverage,
    fence_risk,
)
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_evaluate import decide, evaluate
from trader_domain.risk_inputs import BracketTier
from trader_domain.risk_intent import AuthorityKind as IntentAuthorityKind
from trader_domain.risk_intent import TradeIntent
from trader_domain.risk_ports import GateAnswer
from trader_domain.risk_verdict import VerdictDecision
from trader_domain.risk_verify import verify_approval
from trader_domain.venues import VenueId

D = Decimal
ZERO = D(0)
FACTOR = Fraction(98, 100)
STEP = Fraction(1, 1000)
UNIT_W = Fraction(1) + Fraction(6, 10000) * 199 + Fraction(2, 1000) * 99
BOUND_Q = Fraction(98, 100)
CAPS = ("daily", "drawdown", "total", "fast-venue", "fast-total")


def _decimal(value: Fraction) -> Decimal:
    result = D(value.numerator) / D(value.denominator)
    assert Fraction(result) == value
    return result


def _case(cap: str, request: Decimal) -> FamilyCase:
    spec = family_spec("BTC", ContractFamily.CRYPTO_PERPETUAL)
    intent, inputs, limits, state, derived, policy = family_case(
        spec, price=D(100), notional=request
    )
    assert policy.guard is not None
    assert type(policy.guard) is GuardFacts
    facts = replace(
        policy.guard.venues[VenueId.BINANCE],
        headroom_daily_usd=D("1.3174") if cap == "daily" else D(100),
        headroom_drawdown_usd=D("1.3174") if cap == "drawdown" else D(100),
        headroom_total_usd=D("1.3174") if cap == "total" else D(100),
        headroom_fast_usd=D("1.3174") if cap == "fast-venue" else D(100),
    )
    snapshot = replace(
        policy.guard,
        venues={VenueId.BINANCE: facts},
        headroom_total_usd=D("1.3174") if cap == "total" else D(100),
        headroom_fast_total_usd=D("1.3174") if cap == "fast-total" else D(100),
        headroom_gap_usd=D(10000),
    )
    return (
        intent,
        inputs,
        limits,
        state,
        derived,
        replace(policy, guard=snapshot, fast=cap.startswith("fast")),
    )


def _resealed_quantity(case: FamilyCase, answer: GateAnswer, quantity: Fraction) -> GateAnswer:
    assert answer.approval is not None
    value = _decimal(quantity)
    verdict = answer.verdict.model_copy(
        update={
            "approved_quantity": value,
            "approved_notional_usd": value * 100,
            "approved_notional_fraction": value / 100,
        }
    )
    approval = answer.approval.model_copy(
        update={
            "quantity": value,
            "verdict_hash": verdict.verdict_hash,
        }
    ).sealed()
    result = GateAnswer(verdict=verdict, approval=approval)
    assert not verify_approval(*case, result)
    return result


@pytest.mark.parametrize("cap", CAPS)
@pytest.mark.parametrize("request_notional", [D(98), D("98.1")])
def test_guard_headrooms_follow_venue_scope_at_the_exact_cash_boundary(
    cap: str, request_notional: Decimal
) -> None:
    case = _case(cap, request_notional)
    # The selected raw headroom is UNIT_W dollars. Discounting it by .98
    # permits exactly .980 units; the other four headrooms are 100 dollars.
    assert Fraction("1.3174") * FACTOR == BOUND_Q * UNIT_W
    assert Fraction("1.3174") * FACTOR < (BOUND_Q + STEP) * UNIT_W
    assert Fraction(2) * UNIT_W < Fraction(100) * FACTOR
    answer = evaluate(*case)
    assert answer.approval is not None, answer.verdict.reason_codes
    if cap == "fast-total":
        # The engine uses this venue's fast headroom; another-venue aggregate
        # cannot bind it. The generic kernel still tests both inputs below.
        assert answer.approval.quantity == request_notional / D(100)
        assert answer.verdict.decision is VerdictDecision.APPROVED
        assert answer.verdict.binding_constraint is None
        assert verify_approval(*case, answer)
        return
    assert answer.approval.quantity == D(".980")
    assert answer.approval.target_leverage == 1
    assert answer.verdict.decision is (
        VerdictDecision.APPROVED if request_notional == 98 else VerdictDecision.APPROVED_CLIPPED
    )
    assert answer.verdict.binding_constraint is (
        None if request_notional == 98 else RiskCode.CEILING_HEADROOM
    )
    assert verify_approval(*case, answer)
    if request_notional > 98:
        _resealed_quantity(case, answer, BOUND_Q + STEP)


def _headroom_case(cap: str) -> FenceHeadroomCase:
    return FenceHeadroomCase(
        loss_usd=_decimal(BOUND_Q * UNIT_W),
        next_funding_usd=ZERO,
        daily_usd=D("1.3174") if cap == "daily" else D(100),
        drawdown_usd=D("1.3174") if cap == "drawdown" else D(100),
        total_usd=D("1.3174") if cap == "total" else D(100),
        fast_venue_usd=D("1.3174") if cap == "fast-venue" else D(100),
        fast_total_usd=D("1.3174") if cap == "fast-total" else D(100),
        fence_margin=D(".02"),
        reserved_risk_usd=ZERO,
        reserved_fast_usd=ZERO,
        is_fast=cap.startswith("fast"),
        open_count=0,
        open_count_max=10,
        reserved_new_positions=0,
        candidate_new_position=True,
        canary_active=False,
        canary_open_count=0,
        canary_max_positions=10,
        canary_reserved_new_positions=0,
    )


@pytest.mark.parametrize("cap", CAPS)
def test_guard_kernel_keeps_each_distinct_monetary_limit_at_equality(cap: str) -> None:
    case = _headroom_case(cap)
    assert fence_headroom(case).allowed
    next_step = replace(case, loss_usd=_decimal((BOUND_Q + STEP) * UNIT_W))
    assert not fence_headroom(next_step).allowed


@pytest.mark.parametrize("canary", [False, True])
def test_guard_position_and_canary_counts_allow_the_last_slot_only(*, canary: bool) -> None:
    case = replace(
        _headroom_case("none"),
        open_count=0 if canary else 9,
        canary_active=canary,
        canary_open_count=0,
        canary_max_positions=1,
    )
    assert fence_headroom(case).allowed
    full = replace(case, canary_open_count=1) if canary else replace(case, open_count=10)
    assert not fence_headroom(full).allowed


@pytest.mark.parametrize(
    ("part", "age", "allowed"),
    [
        ("guard", -1, False),
        ("guard", 0, True),
        ("guard", 3000000000, True),
        ("guard", 3000000001, False),
        ("bound", -1, False),
        ("bound", 0, True),
        ("bound", 3000000000, True),
        ("bound", 3000000001, False),
    ],
)
def test_guard_and_leverage_read_age_include_zero_and_maximum(
    part: str, age: int, *, allowed: bool
) -> None:
    intent, inputs, limits, state, derived, policy = _case("none", D(100))
    assert policy.guard is not None
    assert policy.guard_leverage is not None
    bound = policy.guard_leverage
    at = inputs.now_utc_ns - age
    if part == "guard":
        policy = replace(policy, guard=replace(policy.guard, as_of_ns=at))
    else:
        policy = replace(policy, guard_leverage=bound.model_copy(update={"as_of_utc_ns": at}))
    answer = evaluate(intent, inputs, limits, state, derived, policy)
    if allowed:
        assert answer.approval is not None, answer.verdict.reason_codes
        assert answer.approval.quantity == D(1)
    else:
        assert answer.approval is None
        assert answer.verdict.reason_codes == (RiskCode.CALC_FAILURE,)


@pytest.mark.parametrize(("delta", "allowed"), [(1, True), (0, False), (-1, False)])
def test_registered_authority_now_must_precede_deadline_by_one_nanosecond(
    delta: int, *, allowed: bool
) -> None:
    _, inputs, limits, state, derived, policy = _case("none", D(100))
    assert policy.guard is not None
    expiry = inputs.now_utc_ns + policy.authority_margin_ns + delta
    intent = make_intent(
        entry_price="100",
        invalidation_price=None,
        sizing={"basis": "NOTIONAL_FRACTION", "value": "0.01"},
        authority_valid_until_utc_ns=expiry,
        protection={
            "stop": {"trigger_price": "99", "working_type": "MARK_PRICE"},
            "take_profits": [],
            "trailing": None,
        },
    )
    assert intent.authority_ref is not None
    authority = RegisteredAuthority(
        kind=AuthorityKind.PLAN,
        symbols=(intent.symbol,),
        families=(),
        excluded_symbols=(),
        exclude_venues=(),
        sides=(AuthoritySide.LONG,),
        size_factor=D(1),
        valid_until_utc_ns=expiry,
    )
    policy = replace(
        policy,
        guard=replace(policy.guard, registered_authorities={intent.authority_ref: authority}),
    )
    answer = evaluate(intent, inputs, limits, state, derived, policy)
    if allowed:
        assert answer.approval is not None, answer.verdict.reason_codes
        assert answer.approval.quantity == D(1)
    else:
        assert answer.approval is None
        assert answer.verdict.reason_codes == (RiskCode.NO_BRAIN_AUTHORITY,)


@pytest.mark.parametrize(("maintenance", "quantity"), [(".006", ".980"), (".005", ".979")])
def test_guard_bound_uses_inclusive_new_tier_floor_and_exclusive_old_cap(
    maintenance: str, quantity: str
) -> None:
    intent, inputs, limits, state, derived, policy = _case("none", D(98))
    intent = intent.model_copy(update={"leverage_request": 1})
    assert policy.guard_leverage is not None
    tiers = (
        BracketTier(floor=ZERO, cap=D(196), maint_margin_ratio=D(".005"), cum=ZERO, max_leverage=1),
        BracketTier(
            floor=D(196), cap=D("1e12"), maint_margin_ratio=D(".006"), cum=ZERO, max_leverage=1
        ),
    )
    table = inputs.brackets[0].model_copy(update={"tiers": tiers})
    inputs = inputs.model_copy(update={"brackets": (table,)})
    policy = replace(
        policy,
        guard_leverage=policy.guard_leverage.model_copy(
            update={
                "m_eff": D(maintenance),
                "max_leverage": 1,
                "bracket_sha256": canonical_sha256(table.model_dump()),
            }
        ),
    )
    # At q=.980, L=1: N*(1+1/L)=196, exactly the second tier's floor.
    assert Fraction(".980") * 100 * (1 + Fraction(1, 1)) == 196
    answer = evaluate(intent, inputs, limits, state, derived, policy)
    assert answer.approval is not None, answer.verdict.reason_codes
    assert answer.approval.quantity == D(quantity)
    assert answer.approval.target_leverage == 1
    assert answer.verdict.decision is (
        VerdictDecision.APPROVED if maintenance == ".006" else VerdictDecision.APPROVED_CLIPPED
    )
    assert verify_approval(intent, inputs, limits, state, derived, policy, answer)


def test_guard_trade_and_funding_budget_includes_exact_equality() -> None:
    case = FenceRiskCase(
        legs=(FenceLeg(side=LONG, entry_price=D(100), quantity=D(".980"), contract_size=None),),
        declared_stop=D(99),
        fee_rate=D(".0006"),
        slippage_allowance=D(".002"),
        equity_guard_usd=D("263.48"),
        ceiling_fraction=D(".1"),
        guard_step_fraction=D(".005"),
        canary_cap_fraction=None,
        fence_margin=D(".02"),
        reserved_risk_usd=ZERO,
        next_funding_usd=ZERO,
    )
    expected = Fraction("263.48") * Fraction(".005") * FACTOR
    assert expected == BOUND_Q * UNIT_W
    result = fence_risk(case)
    assert Fraction(result.loss_usd) == expected == Fraction(result.budget_usd)
    assert result.allowed
    assert not fence_risk(replace(case, next_funding_usd=D(".00000001"))).allowed


def test_guard_unified_leverage_allows_its_exact_integer_bound() -> None:
    case = FenceLeverageCase(
        entry_price=D(100),
        declared_stop=D(99),
        buffer_beyond_stop=D(3),
        m_eff=D(".005"),
        guard_l_max=50,
        ceiling_l_max=50,
        target_leverage=21,
    )
    exact = (1 - 4 * Fraction(1, 100)) / (4 * Fraction(1, 100) + Fraction(".005"))
    assert 21 <= exact < 22
    assert fence_leverage(case).allowed
    assert not fence_leverage(replace(case, target_leverage=22)).allowed


def test_guard_gap_budget_includes_exact_margin_plus_fee_boundary() -> None:
    case = FenceGapCase(
        notional_usd=D(98),
        target_leverage=1,
        fee_rate=D(".0006"),
        headroom_gap_usd=D("100.12"),
        fence_margin=D(".02"),
        reserved_gap_usd=ZERO,
        gap_budget_on=True,
    )
    exposure = Fraction(98) * (1 + 2 * Fraction(".0006"))
    assert exposure == Fraction("100.12") * FACTOR
    result = fence_gap(case)
    assert Fraction(result.exposure_usd) == exposure == Fraction(result.budget_usd)
    assert result.allowed
    assert not fence_gap(replace(case, notional_usd=D("98.1"))).allowed


@pytest.mark.parametrize(("old_funding", "quantity"), [("0", None), (".9", ".635")])
def test_g9_loss_credit_and_next_funding_are_clamped_separately(
    old_funding: str, quantity: str | None
) -> None:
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
        {
            **intent.model_dump(mode="json"),
            "action": "ADD",
            "trade_ref": TRADE_ID,
            "leg": 1,
        }
    )
    assert policy.guard is not None
    assert type(policy.guard) is GuardFacts
    facts = policy.guard.venues[VenueId.BINANCE]
    old = replace(
        facts.positions[0], whole_cover=False, x_pos_usd=D(-100), f_next_usd=D(old_funding)
    )
    facts = replace(
        facts,
        positions=(old,),
        headroom_daily_usd=D(100),
        headroom_drawdown_usd=D(".75"),
        headroom_fast_usd=D(100),
    )
    policy = replace(
        policy,
        guard=replace(
            policy.guard,
            venues={VenueId.BINANCE: facts},
            headroom_total_usd=D(100),
            headroom_fast_total_usd=D(100),
            headroom_gap_usd=D(10000),
        ),
    )
    # W_new is below the old uncovered 100 USD loss: its loss increment is zero.
    # Even if pool U offsets both old and new stop losses, funding still consumes
    # max(0, F_new-F_old), independently of that improvement.
    assert (1 + Fraction(1)) * UNIT_W < 100
    answer = evaluate(intent, inputs, limits, state, derived, policy)
    if quantity is None:
        assert Fraction(1) > Fraction(".75") * FACTOR
        assert answer.approval is None
        assert answer.verdict.reason_codes == (RiskCode.CEILING_HEADROOM,)
    else:
        q = Fraction(quantity)
        assert max(Fraction(0), (1 + q) * UNIT_W - 100) == 0
        assert 1 + q - Fraction(old_funding) == Fraction(".75") * FACTOR
        assert 1 + q + STEP - Fraction(old_funding) > Fraction(".75") * FACTOR
        assert answer.approval is not None, answer.verdict.reason_codes
        assert answer.approval.quantity == D(quantity)
        assert answer.verdict.decision is VerdictDecision.APPROVED_CLIPPED
        assert answer.verdict.binding_constraint is RiskCode.CEILING_HEADROOM
        assert verify_approval(intent, inputs, limits, state, derived, policy, answer)
        _resealed_quantity((intent, inputs, limits, state, derived, policy), answer, q + STEP)


# --- AMENDMENT 3 with AMD8 M2: decide() goldens -------------------------------------------------

MARGIN_NS: Final = 2_000_000_000
"""risk.guard.authority_margin_ms of the fixture policy (2,000 ms), in nanoseconds."""
MAX_GUARD_AGE_NS: Final = 3 * NS_PER_S
"""risk.guard.facts_max_age_ms of the fixture policy (3,000 ms): older guard facts are refused."""
HOUR_NS: Final = 3600 * NS_PER_S
NO_AUTHORITY_VERDICT: Final[dict[str, Any]] = {
    "book": "PAPER",
    "venue": "USD_M",
    "effect": "RISK_INCREASING",
    "decision": "REJECTED",
    "reason_codes": ["RISK.NO_BRAIN_AUTHORITY"],
    "binding_constraint": None,
    "approved_quantity": None,
    "approved_notional_usd": None,
    "approved_notional_fraction": None,
    "effective_leverage": None,
    "margin_type": None,
    "margin_asset": None,
    "max_loss_fraction": None,
    "worst_case_loss_r": None,
    "risk_reward_net": None,
    "liq_price_estimate": None,
    "liq_distance_fraction": None,
    "liq_required_fraction": None,
    "cvar_contribution_fraction": None,
    "utilization": [],
    "limit_set_status": "REGISTRY_DEFAULT",
    "valid_until_utc_ns": None,
    "engine_version": "p4-r10",
    "dry_run": False,
    "reservation_id": None,
    "binding_scope": None,
    "gates": {
        "codes": [],
        "notes": [
            "guard facts: PAPER",
            "guard facts: PAPER (sbox unavailable)",
            "market integrity: INACTIVE (explicit HUMAN policy)",
        ],
    },
}
"""The whole refusal but its identity and hashes: every gate open, nothing sized or reserved, and
RISK.NO_BRAIN_AUTHORITY the only code."""
APPROVED_ENTRY: Final[dict[str, Any]] = {
    "decision": "APPROVED",
    "reason_codes": [],
    "binding_constraint": None,
    "approved_quantity": "1.000",
    "approved_notional_usd": "100.00000000",
    "approved_notional_fraction": "0.010000000000",
    "effective_leverage": 1,
    "max_loss_fraction": "0.000100000000",
}
"""One unit at 100 with its stop at 99: 1 USD at risk, .0001 of the 10,000 USD account."""
SNAPSHOT: Final = ("intent_id", "limit_set_hash", "inputs_hash", "derived_hash")


def _authority_case(
    until: int,
    *,
    registered_until: int | None = None,
    keys: tuple[str, ...] | None = None,
    margin_ns: int = MARGIN_NS,
    scope: dict[str, Any] | None = None,
    row: dict[str, Any] | None = None,
    guard_age_ns: int = 0,
) -> FamilyCase:
    """The 1-unit BTC entry at 100 as an AI plan valid until ``until`` (with ``scope`` when given).
    The guard registers the row that matches the intent, valid until ``registered_until`` (default
    ``until``) and changed by ``row``, under ``keys`` (default: the intent's own id); the policy's
    authority margin is ``margin_ns``, and the guard facts were taken ``guard_age_ns`` before the
    evaluation time (still fresh)."""
    _, inputs, limits, state, derived, policy = _case("none", D(100))
    assert inputs.now_utc_ns == NOW_UTC_NS
    assert policy.guard is not None
    assert policy.guard.as_of_ns == NOW_UTC_NS
    assert policy.authority_margin_ns == MARGIN_NS
    assert policy.max_guard_age_ns == MAX_GUARD_AGE_NS
    assert 0 <= guard_age_ns <= MAX_GUARD_AGE_NS
    intent = make_intent(
        entry_price="100",
        invalidation_price=None,
        sizing={"basis": "NOTIONAL_FRACTION", "value": "0.01"},
        authority_valid_until_utc_ns=until,
        protection={
            "stop": {"trigger_price": "99", "working_type": "MARK_PRICE"},
            "take_profits": [],
            "trailing": None,
        },
        **({} if scope is None else {"authority_scope": scope}),
    )
    assert intent.authority_ref == DECISION_ID
    registered = registered_for(
        intent,
        valid_until_utc_ns=until if registered_until is None else registered_until,
        **(row or {}),
    )
    registry = dict.fromkeys((DECISION_ID,) if keys is None else keys, registered)
    policy = replace(
        policy,
        guard=replace(
            policy.guard, registered_authorities=registry, as_of_ns=NOW_UTC_NS - guard_age_ns
        ),
        authority_margin_ns=margin_ns,
    )
    return intent, inputs, limits, state, derived, policy


def _assert_approved(case: FamilyCase, answer: GateAnswer) -> None:
    dump = answer.verdict.model_dump(mode="json")
    assert {name: dump[name] for name in APPROVED_ENTRY} == APPROVED_ENTRY
    assert answer.approval is not None
    assert answer.approval.provenance is not None
    assert answer.approval.provenance.authority_ref == DECISION_ID
    assert answer.approval.provenance.authority_kind is IntentAuthorityKind.PLAN
    assert verify_approval(*case, answer)


def _assert_refused(case: FamilyCase, answer: GateAnswer) -> None:
    """``answer`` is exactly the golden refusal. Its identity and snapshot hashes are those of the
    same entry approved under a registered authority valid for another hour."""
    control = decide(*_authority_case(NOW_UTC_NS + HOUR_NS))
    assert control.approval is not None
    dump = answer.verdict.model_dump(mode="json")
    approved = control.verdict.model_dump(mode="json")
    snapshot = {name: dump.pop(name) for name in SNAPSHOT}
    assert snapshot == {name: approved[name] for name in SNAPSHOT}
    assert dump.pop("policy_hash") == case[5].policy_hash
    assert dump == NO_AUTHORITY_VERDICT
    assert answer.approval is None
    assert answer.protection_approval is None


@pytest.mark.parametrize(
    ("margin_ns", "ahead_ns", "approved"),
    [
        (0, 1, True),
        (0, 0, False),
        (0, -1, False),
        (MARGIN_NS, MARGIN_NS + 1, True),
        (MARGIN_NS, MARGIN_NS, False),
        (MARGIN_NS, MARGIN_NS - 1, False),
        (MARGIN_NS, 0, False),
        (MARGIN_NS, -1, False),
    ],
)
@pytest.mark.parametrize("guard_age_ns", [0, NS_PER_S, MAX_GUARD_AGE_NS])
def test_decide_golden_at_the_authority_valid_until_boundary(
    margin_ns: int, ahead_ns: int, guard_age_ns: int, *, approved: bool
) -> None:
    """AMENDMENT 3 and AMD8 M2: an AI entry is REJECTED when the intent time is at or after
    authority_valid_until minus risk.guard.authority_margin_ms. ``ahead_ns`` is valid_until (on the
    intent and in the registry alike) minus the evaluation time. The deadline is judged at the
    evaluation time, never at the time of the guard facts, which may be up to
    risk.guard.facts_max_age_ms older and still fresh."""
    case = _authority_case(NOW_UTC_NS + ahead_ns, margin_ns=margin_ns, guard_age_ns=guard_age_ns)
    answer = decide(*case)
    if approved:
        _assert_approved(case, answer)
    else:
        _assert_refused(case, answer)


@pytest.mark.parametrize("shift_ns", [-1, 1])
def test_decide_golden_refuses_a_deadline_other_than_the_registered_one(shift_ns: int) -> None:
    """AMD8 M2: the intent's valid_until must be the registered one; a nanosecond either way, an
    hour ahead of the evaluation time, is the golden refusal."""
    until = NOW_UTC_NS + HOUR_NS
    case = _authority_case(until, registered_until=until + shift_ns)
    _assert_refused(case, decide(*case))


@pytest.mark.parametrize(
    "keys",
    [
        (),
        (ARMING_ID,),
        ("arm_" + DECISION_ID.removeprefix("dec_"),),
        ("dec_01JB0000000000000000000000",),
        (DECISION_ID.lower(), " " + DECISION_ID, DECISION_ID[:-1]),
    ],
    ids=["empty", "an-arming", "its-ulid-as-an-arming", "another-plan", "near-spellings"],
)
def test_decide_golden_refuses_an_authority_ref_absent_from_registered_authorities(
    keys: tuple[str, ...],
) -> None:
    """AMD8 M2: decide() learns that the decision of the brains exists from
    GuardFacts.registered_authorities. The matching row registered under any other id covers
    nothing: the verdict is the golden refusal. Under the intent's own id it approves."""
    case = _authority_case(NOW_UTC_NS + HOUR_NS, keys=keys)
    _assert_refused(case, decide(*case))
    registered = _authority_case(NOW_UTC_NS + HOUR_NS, keys=(*keys, DECISION_ID))
    _assert_approved(registered, decide(*registered))


def _scope(**fields: Any) -> dict[str, Any]:
    return {
        "symbols": [],
        "clusters": [],
        "families": [],
        "excluded_symbols": [],
        "sides": ["LONG"],
        **fields,
    }


SCOPE_PARTS: Final[dict[str, tuple[dict[str, Any] | None, dict[str, Any]]]] = {
    "side outside": (_scope(symbols=["BTCUSDT"], sides=["SHORT"]), {}),
    "symbol outside": (_scope(symbols=["ETHUSDT", "SOLUSDT"]), {}),
    "cluster without it": (
        _scope(clusters=[{"name": "alts", "symbols": ["ETHUSDT", "SOLUSDT"]}]),
        {},
    ),
    "excluded": (
        _scope(symbols=["BTCUSDT"], families=["CRYPTO_PERPETUAL"], excluded_symbols=["BTCUSDT"]),
        {},
    ),
    "family outside": (_scope(families=["TRADIFI_PERPETUAL", "COIN_M_PERPETUAL"]), {}),
    "venue excluded": (None, {"exclude_venues": (VenueId.BINANCE,)}),
    "registered symbols differ": (None, {"symbols": ("BTCUSDT", "ETHUSDT")}),
    "registered families differ": (None, {"families": (ContractFamily.CRYPTO_PERPETUAL,)}),
    "registered exclusions differ": (None, {"excluded_symbols": ("ETHUSDT",)}),
    "registered sides differ": (None, {"sides": (AuthoritySide.LONG, AuthoritySide.SHORT)}),
    "registered as an arming": (None, {"kind": AuthorityKind.ARMING}),
    # The registered row a strict subset of a scope that covers the entry: the brains claim more
    # than the safe box registered.
    "intent symbols wider": (_scope(symbols=["BTCUSDT", "ETHUSDT"]), {"symbols": ("BTCUSDT",)}),
    "intent cluster wider": (
        _scope(clusters=[{"name": "majors", "symbols": ["BTCUSDT", "ETHUSDT"]}]),
        {"symbols": ("BTCUSDT",)},
    ),
    "registered symbols empty": (None, {"symbols": ()}),
    "intent families wider": (
        _scope(symbols=["BTCUSDT"], families=["CRYPTO_PERPETUAL"]),
        {"families": ()},
    ),
    "intent excludes more": (
        _scope(symbols=["BTCUSDT"], excluded_symbols=["ETHUSDT"]),
        {"excluded_symbols": ()},
    ),
    "intent sides wider": (
        _scope(symbols=["BTCUSDT"], sides=["LONG", "SHORT"]),
        {"sides": (AuthoritySide.LONG,)},
    ),
}
"""Each way the scope or the registered row fails one entry long on BTCUSDT (Binance, a crypto
perpetual), as the brains wrote it and as the safe box registered it. The registered parts differ
in both directions: wider than the intent's scope (``registered ... differ``) and narrower."""


@pytest.mark.parametrize("part", SCOPE_PARTS)
def test_decide_golden_refuses_each_scope_part_the_registry_does_not_cover(part: str) -> None:
    """AMENDMENT 3 and AMD8 M2: the symbol, side, family and venue must be inside the scope, and
    the scope, side and kind must be the registered ones. Each part alone gives the golden
    refusal; when the part is in the registered row, the same scope registered as written
    approves."""
    scope, row = SCOPE_PARTS[part]
    case = _authority_case(NOW_UTC_NS + HOUR_NS, scope=scope, row=row)
    _assert_refused(case, decide(*case))
    if row:
        control = _authority_case(NOW_UTC_NS + HOUR_NS, scope=scope)
        _assert_approved(control, decide(*control))


@pytest.mark.parametrize(
    "scope",
    [
        _scope(clusters=[{"name": "majors", "symbols": ["BTCUSDT", "ETHUSDT"]}]),
        _scope(families=["CRYPTO_PERPETUAL"]),
        _scope(
            families=["CRYPTO_PERPETUAL"], excluded_symbols=["ETHUSDT"], sides=["SHORT", "LONG"]
        ),
    ],
    ids=["cluster", "family", "family-excluding-another-both-sides"],
)
def test_decide_golden_approves_a_cluster_or_family_scope(scope: dict[str, Any]) -> None:
    """AMENDMENT 3: a scope covers the symbol through a listed cluster or a listed family as well
    as by name. Registered as written, such an AI entry is the golden approval."""
    case = _authority_case(NOW_UTC_NS + HOUR_NS, scope=scope)
    _assert_approved(case, decide(*case))


@pytest.mark.parametrize(
    ("size_factor", "quantity", "notional", "fraction", "max_loss"),
    [
        (D(".5"), "0.500", "50.00000000", "0.005000000000", "0.000050000000"),
        (D(".75"), "0.750", "75.00000000", "0.007500000000", "0.000075000000"),
    ],
)
def test_decide_golden_scales_by_the_registered_size_factor(
    size_factor: Decimal, quantity: str, notional: str, fraction: str, max_loss: str
) -> None:
    """AMD8 M2: the size factor the safe box registered for the authority scales the entry. The
    1-unit request (1 USD at risk) is clipped to ``size_factor`` units, which the independent
    verifier accepts, and the same approval resealed at the full unit is refused."""
    case = _authority_case(NOW_UTC_NS + HOUR_NS, row={"size_factor": size_factor})
    answer = decide(*case)
    dump = answer.verdict.model_dump(mode="json")
    expected = {
        "decision": "APPROVED_CLIPPED",
        "reason_codes": ["RISK.LIMIT_RISK_PER_TRADE", "RISK.SIZE_CLIPPED"],
        "binding_constraint": "RISK.LIMIT_RISK_PER_TRADE",
        "approved_quantity": quantity,
        "approved_notional_usd": notional,
        "approved_notional_fraction": fraction,
        "effective_leverage": 1,
        "max_loss_fraction": max_loss,
    }
    assert {name: dump[name] for name in expected} == expected
    assert answer.approval is not None
    assert answer.approval.quantity == D(quantity)
    assert verify_approval(*case, answer)
    _resealed_quantity(case, answer, Fraction(1))
