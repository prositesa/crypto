"""Phase 10 task OP2: the Phase 4 amendments the opportunity plan needs (examples and goldens).

Plan: .cache/p10-design/PLAN.md, OP2 items 1 to 7 (append-only; existing limits and codes keep
their meaning), K25, K28, K38, K39, Q3 and Q10. Each test names the item it pins; the boundary
goldens are the plan's: a count at limit - 1 and at the limit, a day loss at the cap minus
1E-8 and at the cap, and UTC midnight on the exchange clock with the creation stamp (the host
clock that wrote the intent) on the other day. The properties are in P4's existing property file
two (``test_engine_limit_properties.py``, OP2 section), never in a new property file.

Every expected number is derived here: the case is ``engine_support.entry_case`` (BTCUSDT long,
entry 82,760.00, stop 81,518.60, 10,000 USD virtual PAPER account, step 0.001, best ask
82,784.40) asking 0.5% of equity at risk, which the per-trade cap (0.005) binds: 0.018 BTC under
a brain PLAN, half of that (0.009) under an ARMING (FAST share 0.5).
"""

from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from typing import Final

import pytest

from tests.unit.risk.family_support import FamilyCase
from tests.unit.risk.input_support import NOW_UTC_NS, make_position
from tests.unit.risk.op2_support import (
    DAY_NS,
    EQUITY,
    FAST_LIMITS,
    NS_PER_S,
    PARTIAL_AGE_NS,
    authorised,
    fast_limits,
    fast_use,
    with_partial_depth,
)
from tests.unit.risk.support import TRADE_ID, intent_document
from trader_domain import plan_vocab
from trader_domain.guard_wire import CeilingKey
from trader_domain.risk_aggregate import FastBudget, FastUse
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_evaluate import decide, evaluate_gates, fast_budget_within
from trader_domain.risk_inputs import DepthFact, FastBookUse
from trader_domain.risk_intent import (
    BUDGET_CLASS_OF,
    PLAN_ID_PREFIX,
    AuthorityKind,
    BudgetClass,
    IntentEffect,
    TradeIntent,
)
from trader_domain.risk_limits import (
    FAST_DAILY_LOSS_KEY,
    FAST_LIMIT_KEYS,
    FAST_MAX_OPEN_POSITIONS_KEY,
    FAST_RISK_FRACTION_KEY,
    FastLimits,
    LimitSetStatus,
    RiskLimitSet,
    fast_limit_contradictions,
    fast_looser_keys,
)
from trader_domain.risk_records import plain_object
from trader_domain.risk_replay import DecisionContextV2
from trader_domain.risk_verdict import VerdictDecision
from trader_domain.venues import VenueId

D = Decimal
APPROVED: Final = frozenset({VerdictDecision.APPROVED, VerdictDecision.APPROVED_CLIPPED})
ARMING, PLAN = AuthorityKind.ARMING, AuthorityKind.PLAN
NORMAL_QUANTITY: Final = D("0.018")
FAST_QUANTITY: Final = D("0.009")
PLAN_ID: Final = "pln_" + "0" * 26
ADAPT_SET: Final = "ads_" + "1" * 26
RELEASE: Final = "a" * 64
GENESIS: Final = "0" * 64


def _codes(case: FamilyCase) -> tuple[RiskCode, ...]:
    return decide(*case).verdict.reason_codes


def _quantity(case: FamilyCase) -> Decimal | None:
    return decide(*case).verdict.approved_quantity


def _midnight() -> int:
    """The UTC midnight of the decision moment's day (exchange clock)."""
    return NOW_UTC_NS - NOW_UTC_NS % DAY_NS


def _long_ages(case: FamilyCase) -> FamilyCase:
    """``case`` whose account and intent ages admit facts and stamps of the previous UTC day."""
    intent, inputs, limits, state, derived, policy = case
    terms = replace(policy.book_terms, max_account_age_ns=DAY_NS)
    policy = replace(policy, book_terms=terms, intent_ttl_ns=DAY_NS)
    return intent, inputs, limits, state, derived, policy


# --- item 1: the recorded block of TradeIntent ----------------------------------------------------


def _recorded(**changes: object) -> dict[str, object]:
    document: dict[str, object] = intent_document(
        lineage_id="crp1_pump_follow",
        plan_id=PLAN_ID,
        authority_size_factor="0.75",
        not_after_utc_ns=NOW_UTC_NS,
        fire_ref_price="82760.10",
        adapt_set_id=ADAPT_SET,
    )
    document.update(changes)
    return document


def test_item1_the_recorded_fields_are_read_and_written_back_exactly() -> None:
    intent = TradeIntent.model_validate(_recorded(budget_class="NORMAL"))
    assert intent.lineage_id == "crp1_pump_follow"
    assert intent.plan_id == PLAN_ID
    assert intent.budget_class is BudgetClass.NORMAL
    assert intent.authority_size_factor == D("0.75")
    assert intent.not_after_utc_ns == NOW_UTC_NS
    assert intent.fire_ref_price == D("82760.10")
    assert intent.adapt_set_id == ADAPT_SET
    assert TradeIntent.model_validate(plain_object(intent)) == intent
    assert TradeIntent.model_validate(intent_document(adapt_set_id="genesis")).adapt_set_id == (
        "genesis"
    )


def test_item1_the_recorded_fields_are_not_inputs_of_the_intent_id() -> None:
    plain = TradeIntent.model_validate(intent_document())
    recorded = TradeIntent.model_validate(_recorded(budget_class="NORMAL"))
    assert recorded.intent_id == plain.intent_id
    assert recorded.intent_key == plain.intent_key


def test_item1_an_intent_without_the_block_dumps_exactly_its_phase_4_members() -> None:
    """LEGACY BYTES: absent members stay out of the dump (every P4 golden byte-identical)."""
    plain = plain_object(TradeIntent.model_validate(intent_document()))
    assert set(plain) == set(intent_document())
    recorded = plain_object(TradeIntent.model_validate(_recorded()))
    assert set(recorded) - set(plain) == {
        "lineage_id",
        "plan_id",
        "authority_size_factor",
        "not_after_utc_ns",
        "fire_ref_price",
        "adapt_set_id",
    }


@pytest.mark.parametrize(
    ("kind", "budget"),
    [
        ("PLAN", "NORMAL"),
        ("ARMING", "FAST"),
        ("LAB_ASSUMED_ARMED", "FAST"),
    ],
)
def test_item1_core_derives_the_budget_class_from_the_authority_kind(
    kind: str, budget: str
) -> None:
    """K38: every ARMING-authorized entry (and the lab's assumed arming) is FAST; a PLAN is
    NORMAL. The schema refuses any other pairing."""
    assert BUDGET_CLASS_OF[AuthorityKind(kind)] is BudgetClass(budget)
    ref = "dec_" if kind == "PLAN" else "arm_"
    document = intent_document(
        authority_kind=kind, authority_ref=ref + "0" * 26, budget_class=budget
    )
    assert TradeIntent.model_validate(document).budget_class is BudgetClass(budget)
    other = "NORMAL" if budget == "FAST" else "FAST"
    with pytest.raises(ValueError, match="budget_class is the class of the authority kind"):
        TradeIntent.model_validate(document | {"budget_class": other})


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"authority_size_factor": "1.5"}, "authority_size_factor"),
        ({"authority_size_factor": "0"}, "authority_size_factor"),
        ({"authority_size_factor": 0.5}, "authority_size_factor"),
        ({"budget_class": "FAST", "authority_kind": None}, "budget_class"),
        ({"authority_size_factor": "0.5", "authority_kind": None}, "brain authority"),
        ({"not_after_utc_ns": NOW_UTC_NS + 3601 * NS_PER_S}, "K39"),
        ({"lineage_id": "Crp1"}, "lineage_id"),
        ({"lineage_id": "c1"}, "lineage_id"),
        ({"plan_id": "pln_" + "0" * 25}, "plan_id"),
        ({"plan_id": "dec_" + "0" * 26}, "plan_id"),
        ({"adapt_set_id": "ads_" + "I" * 26}, "adapt_set_id"),
        ({"fire_ref_price": "0"}, "fire_ref_price"),
        ({"fire_ref_price": 100}, "fire_ref_price"),
        ({"budget_class": "fast"}, "budget_class"),
    ],
)
def test_item1_a_malformed_or_disagreeing_recorded_field_is_refused(
    changes: dict[str, object], message: str
) -> None:
    """A size factor lies in (0, 1] (a factor above 1 is refused: OP2 mutation); a class or a
    factor belongs to an authority; not_after is at most the authority's valid_until (K39)."""
    document = intent_document(authority_valid_until_utc_ns=NOW_UTC_NS + 3600 * NS_PER_S)
    document.update(changes)
    if document.get("authority_kind") is None:
        document.update(
            origin="MANUAL",
            authority_ref=None,
            authority_valid_until_utc_ns=None,
            authority_scope=None,
        )
    with pytest.raises(ValueError, match=message):
        TradeIntent.model_validate(document)


def test_item1_the_restated_lineage_and_plan_patterns_agree_with_the_trigger_vocabulary() -> None:
    assert PLAN_ID_PREFIX == plan_vocab.PLAN_ID_PREFIX
    for text in ("crp1_pump_follow", "abc", "a" * 40, "a" * 41, "ab", "Abc", "1ab", "a-b", "a_b9"):
        accepted = True
        try:
            TradeIntent.model_validate(intent_document(lineage_id=text))
        except ValueError:
            accepted = False
        assert accepted is plan_vocab.is_lineage_id(text), text


# --- item 2: the FAST hard limits (held outside the limit set) ------------------------------------


def _fast_values(**changes: object) -> dict[str, object]:
    values: dict[str, object] = {
        FAST_RISK_FRACTION_KEY: D("0.5"),
        FAST_MAX_OPEN_POSITIONS_KEY: 2,
        FAST_DAILY_LOSS_KEY: D("0.005"),
    }
    values.update(changes)
    return values


def test_item2_the_fast_limits_read_exactly_their_three_keys() -> None:
    assert FAST_LIMIT_KEYS == (
        "risk.limits.fast.risk_fraction_of_normal",
        "risk.limits.fast.max_open_positions",
        "risk.limits.fast.daily_loss_fraction",
    )
    limits = FastLimits.from_values({**_fast_values(), "risk.limits.daily_loss_fraction": 1})
    assert limits == FAST_LIMITS
    assert limits.to_values() == _fast_values()
    for key in FAST_LIMIT_KEYS:
        with pytest.raises(ValueError, match="fast limits missing"):
            FastLimits.from_values({k: v for k, v in _fast_values().items() if k != key})
    with pytest.raises(ValueError, match=r"unknown: risk\.limits\.fast\.extra"):
        FastLimits.from_values(_fast_values(**{"risk.limits.fast.extra": 1}))


@pytest.mark.parametrize(
    ("key", "value", "valid"),
    [
        (FAST_RISK_FRACTION_KEY, D(1), True),
        (FAST_RISK_FRACTION_KEY, D("1.0001"), False),
        (FAST_RISK_FRACTION_KEY, D(0), False),
        (FAST_MAX_OPEN_POSITIONS_KEY, 0, True),
        (FAST_MAX_OPEN_POSITIONS_KEY, 6, True),
        (FAST_MAX_OPEN_POSITIONS_KEY, 7, False),
        (FAST_MAX_OPEN_POSITIONS_KEY, -1, False),
        (FAST_MAX_OPEN_POSITIONS_KEY, True, False),
        (FAST_DAILY_LOSS_KEY, D(0), False),
        (FAST_DAILY_LOSS_KEY, D("1.5"), False),
    ],
)
def test_item2_each_fast_limit_keeps_its_technical_range(
    key: str, value: object, valid: bool
) -> None:
    values = _fast_values(**{key: value})
    if valid:
        assert FastLimits.from_values(values).to_values()[key] == value
    else:
        with pytest.raises(ValueError, match=key.removeprefix("risk.limits.fast.")):
            FastLimits.from_values(values)


def test_item2_the_fast_limits_are_ordered_against_the_set() -> None:
    """Rules 11 and 12: at most max_open_positions fast trades; a fast daily cap in
    (0, daily_loss_fraction]. The set's own limits keep every value and its hash."""
    _, _, limits, _, _, _ = authorised()
    assert limits.max_open_positions == 6
    assert limits.daily_loss_fraction == D("0.02")
    assert fast_limit_contradictions(FAST_LIMITS, limits) == ()
    edge = FastLimits.from_values(
        _fast_values(**{FAST_MAX_OPEN_POSITIONS_KEY: 6, FAST_DAILY_LOSS_KEY: D("0.02")})
    )
    assert fast_limit_contradictions(edge, limits) == ()
    tight = limits.model_copy(update={"max_open_positions": 1, "daily_loss_fraction": D("0.004")})
    found = fast_limit_contradictions(FAST_LIMITS, tight)
    assert [(item.rule, item.key) for item in found] == [
        (11, FAST_MAX_OPEN_POSITIONS_KEY),
        (12, FAST_DAILY_LOSS_KEY),
    ]
    assert all(str(item.rule) in item.message for item in found)
    values = {**limits.to_values(), **_fast_values()}
    again = RiskLimitSet.from_values(values, status=LimitSetStatus.REGISTRY_DEFAULT)
    assert again.content_hash == limits.content_hash
    with pytest.raises(ValueError, match=r"unknown: risk\.limits\.fast\.extra"):
        RiskLimitSet.from_values(
            {**values, "risk.limits.fast.extra": 1}, status=LimitSetStatus.REGISTRY_DEFAULT
        )


def test_item2_smaller_is_tighter_for_every_fast_key() -> None:
    looser = FastLimits.from_values(
        _fast_values(
            **{
                FAST_RISK_FRACTION_KEY: D("0.6"),
                FAST_MAX_OPEN_POSITIONS_KEY: 3,
                FAST_DAILY_LOSS_KEY: D("0.006"),
            }
        )
    )
    assert fast_looser_keys(looser, FAST_LIMITS) == FAST_LIMIT_KEYS
    assert fast_looser_keys(FAST_LIMITS, looser) == ()
    assert fast_looser_keys(FAST_LIMITS, FAST_LIMITS) == ()
    # No fast limits refuse every FAST entry: the tightest value of every key.
    assert fast_looser_keys(None, FAST_LIMITS) == ()
    assert fast_looser_keys(FAST_LIMITS, None) == FAST_LIMIT_KEYS


def test_item2_the_fast_limits_enter_the_policy_hash_only_when_given() -> None:
    _, _, _, _, _, policy = authorised(limits=None)
    _, _, _, _, _, with_limits = authorised()
    assert replace(with_limits, fast_limits=None).policy_hash == policy.policy_hash
    assert with_limits.policy_hash != policy.policy_hash
    other = replace(with_limits, fast_limits=fast_limits(max_open_positions=1))
    assert other.policy_hash != with_limits.policy_hash
    with pytest.raises(TypeError, match="FastLimits"):
        replace(policy, fast_limits=_fast_values())  # type: ignore[arg-type]


# --- item 3: the clip chain -----------------------------------------------------------------------


def test_item3_a_fast_entry_takes_the_fast_share_of_the_normal_risk() -> None:
    normal = decide(*authorised(PLAN))
    fast = decide(*authorised(ARMING))
    assert normal.verdict.decision in APPROVED
    assert fast.verdict.decision in APPROVED
    assert normal.verdict.approved_quantity == NORMAL_QUANTITY
    assert fast.verdict.approved_quantity == FAST_QUANTITY
    assert normal.verdict.max_loss_fraction is not None
    assert fast.verdict.max_loss_fraction is not None
    # Same unit loss: the FAST loss is exactly half of the NORMAL one at these sizes.
    assert Fraction(fast.verdict.max_loss_fraction) * 2 == Fraction(
        normal.verdict.max_loss_fraction
    )
    quarter = authorised(limits=fast_limits(risk_fraction_of_normal=D("0.25")))
    assert _quantity(quarter) == D("0.004")


def test_item3_an_unrecorded_arming_draws_on_the_fast_budget_all_the_same() -> None:
    """K38: every ARMING-authorized entry counts against risk.limits.fast.*, whatever the intent
    records (the engine derives the class from the authority kind and does not trust its
    producer to fill the field): the FAST share, the refusal while the limits are unknown and
    both FAST gates apply to an intent without ``budget_class``."""
    assert _quantity(authorised(budget=False)) == FAST_QUANTITY
    assert _codes(authorised(budget=False, limits=None)) == (RiskCode.CALC_FAILURE,)
    exhausted = fast_use(open_trades=2, day_loss_usd=D(50))
    assert _codes(authorised(budget=False, use=exhausted)) == (
        RiskCode.FAST_POSITIONS_MAX,
        RiskCode.FAST_DAILY_LOSS,
    )
    # A brain PLAN without the record stays NORMAL and never reads the FAST facts.
    assert _quantity(authorised(PLAN, budget=False, limits=None, use=exhausted)) == (
        NORMAL_QUANTITY
    )


@pytest.mark.parametrize(
    ("kind", "budget"),
    [
        (None, BudgetClass.NORMAL),
        ("PLAN", BudgetClass.NORMAL),
        ("ARMING", BudgetClass.FAST),
        ("LAB_ASSUMED_ARMED", BudgetClass.FAST),
    ],
)
def test_item1_the_class_in_force_is_the_one_of_the_authority_kind(
    kind: str | None, budget: BudgetClass
) -> None:
    """The recorded class is a record only: with or without it the class in force is the
    authority kind's (K38), so ``fast_budget`` never depends on the producer filling it."""
    if kind is None:
        document = intent_document(
            origin="MANUAL",
            authority_ref=None,
            authority_kind=None,
            authority_valid_until_utc_ns=None,
            authority_scope=None,
        )
    else:
        ref = "dec_" if kind == "PLAN" else "arm_"
        document = intent_document(authority_kind=kind, authority_ref=ref + "0" * 26)
    plain = TradeIntent.model_validate(document)
    assert plain.budget_class is None
    assert plain.derived_budget_class is budget
    assert plain.fast_budget is (budget is BudgetClass.FAST)
    if kind is not None:
        recorded = TradeIntent.model_validate(document | {"budget_class": budget.value})
        assert recorded.derived_budget_class is budget
        assert recorded.fast_budget is plain.fast_budget


@pytest.mark.parametrize(
    ("registered", "recorded", "expected"),
    [
        (D(1), None, FAST_QUANTITY),
        (D(1), "1", FAST_QUANTITY),
        (D(1), "0.5", D("0.004")),
        (D("0.5"), None, D("0.004")),
        (D("0.5"), "1", D("0.004")),
        (D("0.5"), "0.25", D("0.002")),
    ],
)
def test_item3_the_size_factor_is_the_smaller_of_the_registered_and_the_recorded(
    registered: Decimal, recorded: str | None, expected: Decimal
) -> None:
    """The result can only shrink: a recorded factor never raises the registered one."""
    assert _quantity(authorised(registered_factor=registered, recorded_factor=recorded)) == expected


# --- item 4: the FAST gates -----------------------------------------------------------------------


@pytest.mark.parametrize(("open_trades", "refused"), [(0, False), (1, False), (2, True), (3, True)])
def test_item4_a_new_fast_trade_needs_room_under_the_open_trade_limit(
    open_trades: int, refused: bool
) -> None:
    """Golden: count = limit - 1 approved, count = limit refused RISK.FAST_POSITIONS_MAX."""
    case = authorised(use=fast_use(open_trades=open_trades))
    if refused:
        assert _codes(case) == (RiskCode.FAST_POSITIONS_MAX,)
    else:
        assert _quantity(case) == FAST_QUANTITY


def test_item4_a_zero_fast_trade_limit_closes_the_fast_path() -> None:
    """A limit of 0 refuses every risk-increasing FAST intent, not only a new trade: an ADD to a
    held FAST trade meets RISK.FAST_POSITIONS_MAX too (with the limit at 1 it does not)."""
    case = authorised(limits=fast_limits(max_open_positions=0))
    assert _codes(case) == (RiskCode.FAST_POSITIONS_MAX,)
    intent, inputs, limits, state, _, policy = case
    add = TradeIntent.model_validate(
        intent.model_dump(mode="json") | {"action": "ADD", "trade_ref": TRADE_ID, "leg": 1}
    )
    assert RiskCode.FAST_POSITIONS_MAX in evaluate_gates(add, inputs, limits, state, policy).codes
    one = replace(policy, fast_limits=fast_limits(max_open_positions=1))
    assert RiskCode.FAST_POSITIONS_MAX not in evaluate_gates(add, inputs, limits, state, one).codes


def test_item4_only_a_new_trade_is_counted() -> None:
    """An ADD opens no trade: the open-trade limit is not its refusal (the day's cap is)."""
    intent, inputs, limits, state, _, policy = authorised(use=fast_use(open_trades=2))
    add = TradeIntent.model_validate(
        intent.model_dump(mode="json") | {"action": "ADD", "trade_ref": TRADE_ID, "leg": 1}
    )
    assert (
        RiskCode.FAST_POSITIONS_MAX in evaluate_gates(intent, inputs, limits, state, policy).codes
    )
    assert (
        RiskCode.FAST_POSITIONS_MAX not in evaluate_gates(add, inputs, limits, state, policy).codes
    )
    exhausted = inputs.model_copy(update={"fast_use": fast_use(day_loss_usd=D(50))})
    assert RiskCode.FAST_DAILY_LOSS in evaluate_gates(add, exhausted, limits, state, policy).codes


@pytest.mark.parametrize(
    ("loss", "refused"),
    [(D(0), False), (D("49.99999999"), False), (D(50), True), (D(1000), True)],
)
def test_item4_the_fast_day_holds_below_its_cap(loss: Decimal, refused: bool) -> None:
    """Golden: the cap is 0.005 x 10,000 = 50 USD; 50 - 1E-8 approved, 50 refused."""
    case = authorised(use=fast_use(day_loss_usd=loss))
    if refused:
        assert _codes(case) == (RiskCode.FAST_DAILY_LOSS,)
    else:
        assert _quantity(case) == FAST_QUANTITY


def test_item4_the_fast_cap_is_the_smallest_of_the_key_the_working_limit_and_his_ceiling() -> None:
    """Reconciled, never duplicated: min(risk.limits.fast.daily_loss_fraction, working fast,
    the ceiling FAST_DAILY_LOSS) x day-start equity."""
    intent, inputs, limits, state, derived, policy = authorised(use=fast_use(day_loss_usd=D(10)))
    assert _quantity((intent, inputs, limits, state, derived, policy)) == FAST_QUANTITY
    working = state.model_copy(
        update={"working": state.working.model_copy(update={"fast": D("0.001")})}
    )
    assert _codes((intent, inputs, limits, working, derived, policy)) == (RiskCode.FAST_DAILY_LOSS,)
    assert policy.ceiling is not None
    assert policy.ceiling.values[CeilingKey.FAST_DAILY_LOSS] == D("0.1")
    ceiling = replace(
        policy.ceiling, values={**policy.ceiling.values, CeilingKey.FAST_DAILY_LOSS: D("0.001")}
    )
    report = evaluate_gates(intent, inputs, limits, state, replace(policy, ceiling=ceiling))
    assert RiskCode.FAST_DAILY_LOSS in report.codes
    loose = authorised(
        limits=fast_limits(daily_loss_fraction=D("0.0009")),
        use=fast_use(day_loss_usd=D(10)),
    )
    assert _codes(loose) == (RiskCode.FAST_DAILY_LOSS,)


def test_item4_the_fast_day_ends_at_utc_midnight_on_the_exchange_clock() -> None:
    """Golden: a read of the previous UTC day at the cap holds no loss of today (released); a
    read of today at the cap refuses. The intent's creation stamp (written by the host clock
    that made it) lies on the other day each time and decides nothing."""
    before, after = _midnight() - 1, _midnight() + 1
    yesterday = _long_ages(
        authorised(use=fast_use(day_loss_usd=D(50), as_of_utc_ns=before), created_utc_ns=after)
    )
    assert _quantity(yesterday) == FAST_QUANTITY
    today = _long_ages(
        authorised(use=fast_use(day_loss_usd=D(50), as_of_utc_ns=after), created_utc_ns=before)
    )
    assert _codes(today) == (RiskCode.FAST_DAILY_LOSS,)


@pytest.mark.parametrize(
    "use",
    [
        None,
        fast_use(as_of_utc_ns=NOW_UTC_NS + 1),
        fast_use(as_of_utc_ns=NOW_UTC_NS - 10 * NS_PER_S - 1),
    ],
    ids=["unknown", "from the future (a host clock ahead)", "older than the account age"],
)
def test_item4_unknown_fast_facts_refuse_a_fast_entry(use: FastBookUse | None) -> None:
    intent, inputs, limits, state, derived, policy = authorised()
    inputs = inputs.model_copy(update={"fast_use": use})
    assert _codes((intent, inputs, limits, state, derived, policy)) == (RiskCode.CALC_FAILURE,)


def test_item4_unknown_fast_limits_or_ceiling_refuse_a_fast_entry() -> None:
    """Fail closed until the registry holds risk.limits.fast.* (needs_other_files)."""
    assert _codes(authorised(limits=None)) == (RiskCode.CALC_FAILURE,)
    intent, inputs, limits, state, _, policy = authorised()
    report = evaluate_gates(intent, inputs, limits, state, replace(policy, ceiling=None))
    assert RiskCode.CALC_FAILURE in report.codes
    assert "fast budget: UNKNOWN" in report.notes


def test_item4_a_normal_entry_never_reads_the_fast_budget() -> None:
    exhausted = fast_use(open_trades=9, day_loss_usd=D(10_000))
    assert _quantity(authorised(PLAN, limits=None, use=exhausted)) == NORMAL_QUANTITY


def _reduction(action: str) -> FamilyCase:
    """A risk-reducing ``action`` of the held FAST trade under its arming, with every FAST
    budget fact exhausted and no FAST limits known."""
    intent, inputs, limits, state, derived, policy = authorised(
        limits=None, use=fast_use(open_trades=9, day_loss_usd=D(10_000))
    )
    held = make_position(quantity=D("0.009"))
    (account,) = inputs.accounts
    inputs = inputs.model_copy(
        update={"accounts": (account.model_copy(update={"positions": (held,)}),)}
    )
    document = intent.model_dump(mode="json") | {
        "action": action,
        "trade_ref": TRADE_ID,
        "leg": 2,
        "sizing": None,
        "leverage_request": None,
        "margin_type_pref": None,
        "invalidation_price": None,
    }
    if action == "REDUCE":
        document |= {
            "order_kind": "MARKET",
            "entry_price": None,
            "time_in_force": None,
            "reduce_fraction": "0.5",
            "protection": None,
            "timeframe": None,
        }
    elif action == "CLOSE":
        document |= {
            "order_kind": "MARKET",
            "entry_price": None,
            "time_in_force": None,
            "protection": None,
            "timeframe": None,
        }
    else:
        document |= {
            "order_kind": None,
            "entry_price": None,
            "time_in_force": None,
            "protection": {
                "stop": {"trigger_price": "82000.00", "working_type": "MARK_PRICE"},
                "take_profits": [],
                "trailing": None,
            },
        }
    reduction = TradeIntent.model_validate(document)
    assert reduction.fast_budget
    return reduction, inputs, limits, state, derived, policy


@pytest.mark.parametrize("action", ["REDUCE", "CLOSE", "MOVE_PROTECTION"])
def test_item4_inverse_every_reduction_close_and_tightening_passes_an_exhausted_fast_budget(
    action: str,
) -> None:
    answer = decide(*_reduction(action))
    assert answer.verdict.effect is IntentEffect.RISK_REDUCING
    assert answer.verdict.decision is VerdictDecision.APPROVED
    assert answer.verdict.reason_codes == ()


def test_item4_the_aggregate_fast_budget_is_never_looser_than_the_fast_limits() -> None:
    """MV14's budget across venues counts the same two limits: a FAST intent reads the smaller
    of the budget's and the user's numbers; any other intent reads the budget as given."""
    fast, _, _, _, _, _ = authorised()
    normal, _, _, _, _, _ = authorised(PLAN)
    budget = FastBudget(
        max_trades=5,
        daily_loss_fraction=D("0.02"),
        day_start_equity_usd=EQUITY,
        uses=(FastUse(venue=VenueId.BYBIT, trades=2, day_loss_usd=D(0)),),
    )
    tightened = fast_budget_within(budget, fast, FAST_LIMITS)
    assert (tightened.max_trades, tightened.daily_loss_fraction) == (2, D("0.005"))
    assert fast_budget_within(budget, normal, FAST_LIMITS) == budget
    assert fast_budget_within(budget, fast, None) == budget
    looser = fast_limits(max_open_positions=6, daily_loss_fraction=D("0.05"))
    assert fast_budget_within(budget, fast, looser) == budget
    closed = fast_budget_within(budget, fast, fast_limits(max_open_positions=0))
    assert closed.max_trades == 1


# --- item 5: the depth input ----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("ask_usd", "expected"),
    [(D(5000), D("0.006")), (D(1000), D("0.001")), (D(100_000), FAST_QUANTITY)],
)
def test_item5_a_lower_bound_feeds_the_depth_cap_unchanged(
    ask_usd: Decimal, expected: Decimal
) -> None:
    """10% of the lower bound d at the best ask 82,784.40, floored to the step: 5,000 USD gives
    floor(500 / 82,784.40, 0.001) = 0.006; 1,000 gives 0.001; a deep side leaves the risk cap."""
    case = with_partial_depth(authorised(), ask_usd=ask_usd)
    answer = decide(*case)
    assert answer.verdict.approved_quantity == expected
    if expected != FAST_QUANTITY:
        assert answer.verdict.binding_constraint is RiskCode.DEPTH_TOO_THIN
    oracle = Fraction(ask_usd) / 10 / Fraction(D("82784.40"))
    assert Fraction(expected) <= oracle or expected == FAST_QUANTITY


def test_item5_a_lower_bound_that_leaves_no_step_refuses_depth_too_thin() -> None:
    assert _codes(with_partial_depth(authorised(), ask_usd=D(500))) == (RiskCode.DEPTH_TOO_THIN,)


@pytest.mark.parametrize(
    ("age_ns", "partial_age_ns", "exact", "known"),
    [
        (PARTIAL_AGE_NS, PARTIAL_AGE_NS, False, True),
        (PARTIAL_AGE_NS + 1, PARTIAL_AGE_NS, False, False),
        (0, None, False, False),
        (4 * NS_PER_S, PARTIAL_AGE_NS, True, True),
        (4 * NS_PER_S, None, True, True),
        (5 * NS_PER_S + 1, PARTIAL_AGE_NS, True, False),
    ],
)
def test_item5_a_depth_fact_counts_while_fresh_by_its_own_age(
    age_ns: int, partial_age_ns: int | None, exact: bool, known: bool
) -> None:
    """A lower bound at most data.max_age_ms.partial_depth (1000 ms) old, never while that
    setting is unknown; an exact fact ages as a depth snapshot (5 s here)."""
    case = with_partial_depth(
        authorised(), ask_usd=D(5000), exact=exact, age_ns=age_ns, partial_age_ns=partial_age_ns
    )
    if known:
        assert _quantity(case) == D("0.006")
    else:
        assert _codes(case) == (RiskCode.LIQUIDITY_UNKNOWN,)


def test_item5_a_fresh_depth_sample_decides_exactly_as_before() -> None:
    """With the P4 DepthSample fresh, the facts are not read: the same answer, only the inputs
    hash names the extra facts."""
    plain = decide(*authorised())
    both = decide(*with_partial_depth(authorised(), ask_usd=D(1), keep_sample=True))
    assert both.verdict.approved_quantity == plain.verdict.approved_quantity == FAST_QUANTITY
    assert both.verdict.reason_codes == plain.verdict.reason_codes


def test_item5_an_exact_depth_fact_covers_the_whole_band() -> None:
    with pytest.raises(ValueError, match="whole band"):
        DepthFact(value_usd=D(1), coverage_bps=20, exact=True, as_of_utc_ns=NOW_UTC_NS)
    for coverage in (0, 51):
        with pytest.raises(ValueError, match="coverage_bps"):
            DepthFact(value_usd=D(1), coverage_bps=coverage, exact=False, as_of_utc_ns=0)


# --- item 6: the FAST leverage preference ---------------------------------------------------------


@pytest.mark.parametrize(
    ("in_force", "expected"),
    [(None, 1), (1, 1), (2, 2), (3, 3), (5, 5), (6, 1), (50, 1)],
)
def test_item6_a_fast_entry_keeps_the_leverage_in_force_inside_l_star_and_l_hi(
    in_force: int | None, expected: int
) -> None:
    """Q10: L* = 1 (the lowest leverage with the largest size), L_hi = 5 (the family cap: every
    leverage 1..5 gives 0.009); a leverage in force in [1, 5] is kept, anything else is L*. The
    approved quantity never changes, and the verifier checked every limit at the kept one."""
    answer = decide(*authorised(leverage_in_force=in_force))
    assert answer.verdict.approved_quantity == FAST_QUANTITY
    assert answer.verdict.effective_leverage == expected
    assert answer.approval is not None
    assert answer.approval.target_leverage == expected
    distance, required = answer.verdict.liq_distance_fraction, answer.verdict.liq_required_fraction
    assert required is not None
    assert distance is None or distance >= required


def test_item6_a_leverage_above_l_hi_is_never_kept() -> None:
    """A stop at 79,000.00 lies d = 3,760 / 82,760 (about 4.54%) away; the guard's leverage line
    G7 allows floor((1 - 4d) / (4d + 0.010)) = 4, so L_hi = 4 while the family cap is 5: a
    leverage of 4 in force is kept, a leverage of 5 is not (L* = 1 again, same quantity)."""
    protection: dict[str, object] = {
        "stop": {"trigger_price": "79000.00", "working_type": "MARK_PRICE"},
        "take_profits": [],
        "trailing": None,
    }
    d = Fraction(3760, 82760)
    assert (1 - 4 * d) // (4 * d + Fraction("0.010")) == 4
    kept = decide(*authorised(leverage_in_force=4, protection=protection))
    assert kept.verdict.decision in APPROVED
    assert kept.verdict.effective_leverage == 4
    above = decide(*authorised(leverage_in_force=5, protection=protection))
    assert above.verdict.decision in APPROVED
    assert above.verdict.effective_leverage == 1
    assert above.verdict.approved_quantity == kept.verdict.approved_quantity


def test_item6_a_normal_entry_never_keeps_the_leverage_in_force() -> None:
    assert decide(*authorised(PLAN, leverage_in_force=3)).verdict.effective_leverage == 5


# --- item 7 and the replay ------------------------------------------------------------------------


@pytest.mark.parametrize("kind", [PLAN, ARMING])
def test_item7_the_ai_unavailable_gate_is_unchanged(kind: AuthorityKind) -> None:
    """K1: no brain available refuses every entry, FAST or NORMAL, with exactly its code."""
    intent, inputs, limits, state, derived, policy = authorised(kind)
    operating = inputs.operating.model_copy(update={"ai_available": False})
    inputs = inputs.model_copy(update={"operating": operating})
    assert _codes((intent, inputs, limits, state, derived, policy)) == (RiskCode.AI_UNAVAILABLE,)


def test_a_fast_decision_replays_from_its_v2_context_with_its_limits_and_partial_age() -> None:
    case = with_partial_depth(authorised(), ask_usd=D(5000))
    policy = case[5]
    answer = decide(*case)
    assert answer.verdict.approved_quantity == D("0.006")
    context = DecisionContextV2.capture(
        *case,
        original_ceiling=policy.ceiling,
        original_guard=policy.guard,
        expected_answer=answer,
        release_sha256=RELEASE,
        record_prev_hash=GENESIS,
        record_at_utc_ns=NOW_UTC_NS,
    )
    stored = DecisionContextV2.from_bytes(
        context.to_bytes(), expected_context_hash=context.context_hash
    )
    restored = stored.evaluation_policy()
    assert restored.fast_limits == FAST_LIMITS
    assert restored.gate_policy is not None
    assert restored.gate_policy.partial_depth_max_age_ns == PARTIAL_AGE_NS
    assert restored.policy_hash == policy.policy_hash
    assert stored.payload.decision.intent == case[0]
    assert stored.payload.decision.inputs.fast_use == case[1].fast_use


def test_a_phase_4_context_keeps_its_bytes() -> None:
    """Without the OP2 operands the v2 payload names none of them (LEGACY BYTES): a brain PLAN
    entry, which never reads the FAST limits or facts."""
    case = authorised(PLAN, budget=False, limits=None)
    policy = case[5]
    answer = decide(*case)
    inputs = case[1].model_copy(update={"fast_use": None})
    context = DecisionContextV2.capture(
        case[0],
        inputs,
        *case[2:],
        original_ceiling=policy.ceiling,
        original_guard=policy.guard,
        expected_answer=decide(case[0], inputs, *case[2:]),
        release_sha256=RELEASE,
        record_prev_hash=GENESIS,
        record_at_utc_ns=NOW_UTC_NS,
    )
    payload = plain_object(context.payload)
    assert "fast_limits" not in payload
    assert "partial_depth_max_age_ns" not in payload
    assert "fast_use" not in plain_object(context.payload.decision.inputs)
    assert answer.verdict.approved_quantity == NORMAL_QUANTITY
