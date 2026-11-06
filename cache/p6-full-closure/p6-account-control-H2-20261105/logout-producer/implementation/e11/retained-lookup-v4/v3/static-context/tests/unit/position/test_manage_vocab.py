"""The OP15 vocabulary pins (Phase 10-11 plan OP15 "the M§22 action set pinned; the M§23 group A
list pinned"; OP0 PLN-8 and PLN-9; OP3 item 5) and the construction checks of every value.

* ManageAction is exactly {TIGHTEN_STOP, ADD_TRAIL, REDUCE, CLOSE, CANCEL_ENTRY}: no ADD, no
  margin or leverage change, no member that removes or loosens a stop (M10-35, M10-36).
* Every management action becomes a P4 intent action that is not an entry and not an ADD.
* The exits are reduce-only MARKET orders (M10-40); the trail and the stop take the two algo slots.
* P4 AMENDMENT 6 floors: break-even never below 1R, trailing never below 1.5R.
"""

from dataclasses import replace
from decimal import Decimal
from typing import Any

import pytest

from tests.unit.position.support import (
    FILL_NS,
    level_target,
    make_facts,
    make_filters,
    make_profile,
    make_short,
    make_state,
    r_target,
)
from trader_domain.exchange_models import PositionDirection
from trader_domain.manage_vocab import (
    ALGO_SLOTS_PER_POSITION,
    ALGO_STYLES,
    DEFAULT_BREAK_EVEN_R,
    DEFAULT_FUNDING_CLOSE_FRACTION,
    DEFAULT_FUNDING_HARD_FRACTION,
    DEFAULT_FUNDING_LEAD_S,
    DEFAULT_TRAIL_ATR_MULTIPLE,
    DEFAULT_TRAIL_START_R,
    INTENT_ACTION_OF,
    M22_ACTIONS,
    M22_COVERAGE,
    REASON_CATEGORY,
    STYLE_OF,
    BreakEvenSpec,
    ClusterMember,
    ClusterPolicy,
    ExitCategory,
    ExitStyle,
    FundingFacts,
    FundingPolicy,
    HoldNote,
    LiquidationFacts,
    ManageAction,
    ManageDecision,
    ManageReason,
    ManageStep,
    ReviewDirective,
    ReviewOutcome,
    SessionPolicy,
    TimeStopSpec,
    TpSlice,
    TpTarget,
    TrailSpec,
)
from trader_domain.risk_intent import ENTRY_ACTIONS, IntentAction

# --- pins ------------------------------------------------------------------------------------


def test_manage_action_is_pinned_and_has_no_risk_increasing_member() -> None:
    assert [member.value for member in ManageAction] == [
        "TIGHTEN_STOP",
        "ADD_TRAIL",
        "REDUCE",
        "CLOSE",
        "CANCEL_ENTRY",
    ]
    names = {member.value for member in ManageAction}
    assert not names & {"ADD", "ADD_MARGIN", "SET_LEVERAGE", "LOOSEN_STOP", "REMOVE_STOP"}


def test_every_management_action_maps_to_a_non_entry_intent_action() -> None:
    assert set(INTENT_ACTION_OF) == set(ManageAction)
    assert set(INTENT_ACTION_OF.values()) == {
        IntentAction.MOVE_PROTECTION,
        IntentAction.REDUCE,
        IntentAction.CLOSE,
        IntentAction.CANCEL_ENTRY,
    }
    for action in INTENT_ACTION_OF.values():
        assert action not in ENTRY_ACTIONS
        assert action is not IntentAction.ADD


def test_the_m22_action_set_is_pinned_and_add_is_never_a_management_step() -> None:
    assert M22_ACTIONS == ("HOLD", "ADD", "REDUCE", "PARTIAL CLOSE", "MOVE PROTECTION", "CLOSE")
    assert tuple(M22_COVERAGE) == M22_ACTIONS
    assert M22_COVERAGE["ADD"] == ()
    assert M22_COVERAGE["HOLD"] == ()
    covered = {action for actions in M22_COVERAGE.values() for action in actions}
    assert covered == set(ManageAction) - {ManageAction.CANCEL_ENTRY}


def test_the_m23_group_a_list_is_pinned_verbatim() -> None:
    assert [member.value for member in ExitCategory] == [
        "THESIS_INVALIDATED",
        "REGIME_CHANGE",
        "TARGET_REACHED",
        "MOMENTUM_EXHAUSTION",
        "REVERSAL",
        "RISK_INCREASE",
        "LIQUIDITY_CHANGE",
        "BETTER_OPPORTUNITY",
        "PORTFOLIO_RISK",
        "EMERGENCY",
    ]


def test_the_op3_group_b_rows_keep_their_m23_category() -> None:
    op3 = {
        ManageReason.TIME_STOP_HIT: ExitCategory.MOMENTUM_EXHAUSTION,
        ManageReason.PLAN_INVALIDATED: ExitCategory.THESIS_INVALIDATED,
        ManageReason.FUNDING_AVOIDANCE: ExitCategory.RISK_INCREASE,
        ManageReason.CLUSTER_DRIFT_REDUCE: ExitCategory.PORTFOLIO_RISK,
        ManageReason.TRADFI_SESSION_CLOSE: ExitCategory.LIQUIDITY_CHANGE,
        ManageReason.BTC_SHOCK_TIGHTEN: ExitCategory.RISK_INCREASE,
    }
    for reason, category in op3.items():
        assert REASON_CATEGORY[reason] is category
    routine = {
        ManageReason.TRAIL_STEP,
        ManageReason.BREAK_EVEN,
        ManageReason.TRAIL_ADDED,
        ManageReason.REVIEW_TIGHTEN,
    }
    assert set(REASON_CATEGORY) == set(ManageReason) - routine


def test_manage_reason_precedence_is_pinned() -> None:
    assert [member.value for member in ManageReason] == [
        "LIQUIDATION_BUFFER",
        "PLAN_INVALIDATED",
        "REVIEW_INVALIDATED",
        "TIME_STOP_HIT",
        "TRADFI_SESSION_CLOSE",
        "FUNDING_AVOIDANCE",
        "CLUSTER_DRIFT_REDUCE",
        "INVALIDATION_TIGHTEN",
        "BTC_SHOCK_TIGHTEN",
        "CLUSTER_DRIFT_TIGHTEN",
        "REVIEW_TIGHTEN",
        "TRAIL_STEP",
        "BREAK_EVEN",
        "TRAIL_ADDED",
    ]


def test_exits_are_reduce_only_market_and_two_algo_slots_suffice() -> None:
    """M10-40: an emergency exit is always reduce-only."""
    assert STYLE_OF[ManageAction.CLOSE] is ExitStyle.REDUCE_ONLY_MARKET
    assert STYLE_OF[ManageAction.REDUCE] is ExitStyle.REDUCE_ONLY_MARKET
    assert STYLE_OF[ManageAction.TIGHTEN_STOP] is ExitStyle.STOP_MARKET
    assert STYLE_OF[ManageAction.ADD_TRAIL] is ExitStyle.TRAILING_STOP_MARKET
    assert STYLE_OF[ManageAction.CANCEL_ENTRY] is ExitStyle.CANCEL
    assert ExitStyle.REDUCE_ONLY_LIMIT not in ALGO_STYLES
    assert len(ALGO_STYLES) == ALGO_SLOTS_PER_POSITION == 2


# --- parameters --------------------------------------------------------------------------------


def test_parameter_defaults_are_the_plans() -> None:
    assert Decimal("1.0") == DEFAULT_BREAK_EVEN_R
    assert Decimal("1.5") == DEFAULT_TRAIL_START_R
    assert DEFAULT_TRAIL_ATR_MULTIPLE == 3
    assert DEFAULT_FUNDING_LEAD_S == 600
    assert Decimal("0.10") == DEFAULT_FUNDING_CLOSE_FRACTION
    assert Decimal("0.25") == DEFAULT_FUNDING_HARD_FRACTION
    assert BreakEvenSpec().trigger_r == DEFAULT_BREAK_EVEN_R
    assert TrailSpec().start_r == DEFAULT_TRAIL_START_R
    assert TrailSpec().exchange_trail is True
    assert FundingPolicy().lead_s == DEFAULT_FUNDING_LEAD_S
    assert ClusterPolicy().auto_reduce is False
    assert SessionPolicy(pre_close_s=300).weekend_hold is False


@pytest.mark.parametrize("value", ["0.5", "0.99", "2.01"])
def test_break_even_is_never_before_one_r(value: str) -> None:
    """P4 AMENDMENT 6: break-even only after +1R (the plan's 0.5 lower bound is overruled)."""
    with pytest.raises(ValueError, match="break-even"):
        BreakEvenSpec(trigger_r=Decimal(value))


@pytest.mark.parametrize("value", ["1.0", "1.49", "3.01"])
def test_trailing_never_starts_before_one_and_a_half_r(value: str) -> None:
    """P4 AMENDMENT 6: trailing only after +1.5R (the plan's 1.0 lower bound is overruled)."""
    with pytest.raises(ValueError, match="trailing start"):
        TrailSpec(start_r=Decimal(value))


@pytest.mark.parametrize("value", ["1.9", "4.1"])
def test_the_chandelier_multiple_lies_in_two_to_four(value: str) -> None:
    with pytest.raises(ValueError, match="ATR multiple"):
        TrailSpec(atr_multiple=Decimal(value))


def test_the_range_edges_are_accepted() -> None:
    assert BreakEvenSpec(trigger_r=Decimal(1)).trigger_r == 1
    assert BreakEvenSpec(trigger_r=Decimal(2)).trigger_r == 2
    assert TrailSpec(start_r=Decimal("1.5"), atr_multiple=Decimal(2)).atr_multiple == 2
    assert TrailSpec(start_r=Decimal(3), atr_multiple=Decimal(4)).start_r == 3
    assert FundingPolicy(lead_s=300).lead_s == 300
    assert FundingPolicy(lead_s=1800).lead_s == 1800


@pytest.mark.parametrize("lead", [299, 1801, True])
def test_the_funding_lead_lies_in_300_to_1800_seconds(lead: object) -> None:
    with pytest.raises(ValueError, match="funding lead"):
        FundingPolicy(lead_s=lead)  # type: ignore[arg-type]


def test_the_hard_funding_share_is_at_least_the_soft_one() -> None:
    with pytest.raises(ValueError, match="at least the close fraction"):
        FundingPolicy(close_fraction=Decimal("0.3"), hard_fraction=Decimal("0.25"))


def test_time_stops_need_a_positive_hold_and_a_share() -> None:
    with pytest.raises(ValueError, match="hard time stop"):
        TimeStopSpec(
            hard_hold_ns=0, soft_fraction=Decimal(1), soft_mfe_r=Decimal(0), expiry_close_ns=None
        )
    with pytest.raises(ValueError, match="soft time-stop fraction"):
        TimeStopSpec(
            hard_hold_ns=1, soft_fraction=Decimal(0), soft_mfe_r=Decimal(0), expiry_close_ns=None
        )


# --- the exit profile ----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("side", "stop"),
    [
        (PositionDirection.LONG, "100.00"),
        (PositionDirection.LONG, "100.01"),
        (PositionDirection.SHORT, "99.99"),
        (PositionDirection.SHORT, "100.00"),
    ],
)
def test_the_stop_lies_on_the_loss_side_of_the_entry(side: PositionDirection, stop: str) -> None:
    with pytest.raises(ValueError, match="loss side"):
        make_profile(side=side, stop=Decimal(stop))


def test_a_flat_side_is_refused() -> None:
    with pytest.raises(ValueError, match="LONG or SHORT"):
        make_profile(side=PositionDirection.FLAT)


def test_the_ladder_has_at_most_three_targets_within_the_position() -> None:
    with pytest.raises(ValueError, match="at most three"):
        make_profile(take_profits=tuple(r_target(str(k), "0.1") for k in range(1, 5)))
    with pytest.raises(ValueError, match="sum to at most 1"):
        make_profile(take_profits=(r_target("1", "0.6"), r_target("2", "0.5")))
    assert len(make_profile(take_profits=(r_target("1", "0.5"), r_target("2", "0.5")))
               .take_profits) == 2  # fmt: skip


def test_the_ladder_order_is_checked_at_entry() -> None:
    """Targets beyond the entry, each further than the one before (anchors: ``r d_stop`` or the
    level itself), so a later ATR can never make a valid profile raise in the loop."""
    for targets in (
        (r_target("2", "0.5"), r_target("1", "0.5")),
        (r_target("1", "0.5"), r_target("1", "0.5")),
        (level_target("99.90", "0.5"),),
        (level_target("100.00", "0.5"),),
        (r_target("1", "0.5"), level_target("102.00", "0.5")),
    ):
        with pytest.raises(ValueError, match="further than the one before"):
            make_profile(take_profits=targets)
    with pytest.raises(ValueError, match="above zero"):
        make_short(take_profits=(r_target("50", "0.5"),))
    accepted = make_profile(take_profits=(r_target("1", "0.5"), level_target("102.01", "0.5")))
    assert len(accepted.take_profits) == 2
    short = make_short(take_profits=(r_target("1", "0.5"), level_target("97.99", "0.5")))
    assert len(short.take_profits) == 2
    with pytest.raises(ValueError, match="further than the one before"):
        make_short(take_profits=(level_target("100.01", "0.5"),))


def test_a_float_is_refused_everywhere() -> None:
    with pytest.raises(ValueError, match="finite Decimal"):
        make_profile(entry_price=100.0)
    with pytest.raises(ValueError, match="finite Decimal"):
        make_facts(mark=Decimal("NaN"))
    with pytest.raises(ValueError, match="finite Decimal"):
        TpTarget(kind=r_target("1", "0.5").kind, value=Decimal(1), fraction=0.5)  # type: ignore[arg-type]


def test_filters_and_facts_check_their_ranges() -> None:
    with pytest.raises(ValueError, match="tick"):
        make_filters(tick=Decimal(0))
    with pytest.raises(ValueError, match="contract size"):
        make_filters(contract_size=Decimal(0))
    with pytest.raises(ValueError, match="round-trip cost"):
        make_facts(cost_rt=Decimal(1))
    with pytest.raises(ValueError, match="cluster reduction"):
        make_facts(cluster_reduce=Decimal("1.1"))
    with pytest.raises(TypeError, match="bar_closed"):
        make_facts(bar_closed=1)
    with pytest.raises(ValueError, match="following funding time"):
        FundingFacts(rate=Decimal(0), funding_time_ns=10, following_time_ns=10)
    with pytest.raises(ValueError, match="liquidation buffer"):
        LiquidationFacts(price=Decimal(90), buffer=Decimal(-1))
    with pytest.raises(ValueError, match="key"):
        ClusterMember(key="", remaining_r=Decimal(0), contribution=Decimal(1))


def test_the_state_keeps_its_times_ordered() -> None:
    state = make_state()
    with pytest.raises(ValueError, match="hard deadline"):
        replace(state, hard_deadline_ns=FILL_NS)
    with pytest.raises(ValueError, match="best-mark time"):
        replace(state, best_at_ns=FILL_NS - 1)
    with pytest.raises(ValueError, match="at most three"):
        replace(state, tp_filled=4)


# --- the review directive and the decision values ------------------------------------------


def _review(**changes: Any) -> ReviewDirective:
    base = ReviewDirective(
        action=None,
        category=ExitCategory.THESIS_INVALIDATED,
        state_ver=0,
        stop=None,
        reduce_fraction=None,
    )
    return replace(base, **changes)


def test_a_review_directive_has_exactly_the_review_v1_fields() -> None:
    """Plan 6.10: ReviewV1 has no ADD, no widening and no horizon field, by schema."""
    assert tuple(ReviewDirective.__dataclass_fields__) == (
        "action",
        "category",
        "state_ver",
        "stop",
        "reduce_fraction",
    )
    with pytest.raises(TypeError):
        ReviewDirective(  # type: ignore[call-arg]
            action=None,
            category=ExitCategory.THESIS_INVALIDATED,
            state_ver=0,
            stop=None,
            reduce_fraction=None,
            hard_deadline_ns=1,
        )


def test_a_take_profit_slice_uses_up_one_to_three_targets() -> None:
    assert TpSlice(price=Decimal(102), quantity=Decimal(1), through=3).through == 3
    for through in (0, 4):
        with pytest.raises(ValueError, match="targets"):
            TpSlice(price=Decimal(102), quantity=Decimal(1), through=through)


def test_a_review_carries_exactly_the_fields_of_its_action() -> None:
    assert _review(action=ManageAction.TIGHTEN_STOP, stop=Decimal(99)).stop == 99
    with pytest.raises(ValueError, match="TIGHTEN_STOP only"):
        _review(action=ManageAction.CLOSE, stop=Decimal(99))
    with pytest.raises(ValueError, match="TIGHTEN_STOP only"):
        _review(action=ManageAction.TIGHTEN_STOP)
    with pytest.raises(ValueError, match="REDUCE only"):
        _review(action=ManageAction.REDUCE)
    with pytest.raises(ValueError, match=r"share in \(0, 1\)"):
        _review(action=ManageAction.REDUCE, reduce_fraction=Decimal(1))


def _step(**changes: Any) -> ManageStep:
    base = ManageStep(
        action=ManageAction.CLOSE,
        reason=ManageReason.PLAN_INVALIDATED,
        category=ExitCategory.THESIS_INVALIDATED,
        style=ExitStyle.REDUCE_ONLY_MARKET,
        stop=None,
        quantity=Decimal(1),
        activate_price=None,
        callback_rate=None,
    )
    return replace(base, **changes)


def test_a_step_is_sent_only_in_its_actions_style() -> None:
    """M10-40 by type: a CLOSE sent as anything but a reduce-only MARKET is refused."""
    assert _step().style is ExitStyle.REDUCE_ONLY_MARKET
    for style in set(ExitStyle) - {ExitStyle.REDUCE_ONLY_MARKET}:
        with pytest.raises(ValueError, match="is sent as"):
            _step(style=style)


def test_a_step_carries_exactly_the_fields_of_its_action() -> None:
    with pytest.raises(ValueError, match="TIGHTEN_STOP only"):
        _step(stop=Decimal(99))
    with pytest.raises(ValueError, match="carries a quantity"):
        _step(quantity=None)
    with pytest.raises(ValueError, match="belong to ADD_TRAIL"):
        _step(callback_rate=Decimal("0.01"))
    with pytest.raises(ValueError, match="carries a quantity"):
        _step(
            action=ManageAction.CANCEL_ENTRY,
            style=ExitStyle.CANCEL,
            quantity=Decimal(1),
        )


def test_a_decision_always_names_a_stop_in_force_and_orders_its_notes() -> None:
    decision = ManageDecision(
        steps=(),
        stop_after=Decimal(98),
        cover_quantity=Decimal(10),
        hard_deadline_ns=FILL_NS + 1,
        notes=(HoldNote.LIQUIDATION_UNKNOWN, HoldNote.TRAIL_GAP),
        review=ReviewOutcome.NONE,
        review_requested=None,
    )
    assert decision.is_hold
    assert decision.action_set() == frozenset()
    with pytest.raises(ValueError, match="stop in force"):
        replace(decision, stop_after=Decimal(0))
    with pytest.raises(ValueError, match="definition order"):
        replace(decision, notes=(HoldNote.TRAIL_GAP, HoldNote.LIQUIDATION_UNKNOWN))
    with pytest.raises(ValueError, match="definition order"):
        replace(decision, notes=(HoldNote.TRAIL_GAP, HoldNote.TRAIL_GAP))
