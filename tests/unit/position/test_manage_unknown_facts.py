"""Real OP15/PositionManager rules with explicitly unavailable observations.

These direct controls do not run a financial source, Risk verdict or venue. Known
numeric goldens stay literal; missing facts are never replaced with false/zero.
"""

from dataclasses import replace
from decimal import Decimal

import pytest
from pydantic import TypeAdapter

from tests.unit.position import test_manager_runtime as runtime_cases
from tests.unit.position.support import (
    FILL_NS,
    HOLD_NS,
    make_facts,
    make_filters,
    make_profile,
    make_state,
    reading,
)
from trader.positions.manager import (
    EventKind,
    ExecutionAvailability,
    ManagementEvent,
    ManagementRecord,
)
from trader_domain.manage_eval import decide_manage, manage_merge
from trader_domain.manage_vocab import (
    BreakEvenSpec,
    EvidenceKind,
    ExitCategory,
    ExitStyle,
    HoldNote,
    LiquidationFacts,
    ManageAction,
    ManageFacts,
    ManageReason,
    ReviewDirective,
    ReviewOutcome,
    Truth,
)
from trader_domain.risk_intent import IntentAction

D = Decimal


def _unknown() -> ManageFacts:
    return make_facts(
        atr=None,
        btc_shock_down=None,
        cluster_longs=None,
        cluster_cap_drift=None,
        invalidation=(reading(Truth.UNKNOWN, EvidenceKind.DATA),),
    )


def test_unknown_readings_roundtrip_as_null_not_false_or_zero() -> None:
    facts = _unknown()
    raw = TypeAdapter(ManageFacts).dump_json(facts)
    for field in ("atr", "btc_shock_down", "cluster_longs", "cluster_cap_drift"):
        assert getattr(facts, field) is None
        assert f'"{field}":null'.encode("ascii") in raw
    restored = TypeAdapter(ManageFacts).validate_json(raw, strict=True)
    assert restored == facts


@pytest.mark.parametrize(
    ("field", "invalid"),
    [("atr", D(0)), ("btc_shock_down", 0), ("cluster_longs", False), ("cluster_cap_drift", 1)],
)
def test_known_readings_keep_their_original_validation(field: str, invalid: object) -> None:
    with pytest.raises((TypeError, ValueError)):
        make_facts(**{field: invalid})


def test_actual_hard_time_close_does_not_need_atr_btc_or_cluster() -> None:
    profile = make_profile()
    facts = replace(_unknown(), now_ns=FILL_NS + HOLD_NS)
    result = decide_manage(profile, make_state(profile), facts, make_filters())
    assert [(row.action, row.reason, row.quantity) for row in result.steps] == [
        (ManageAction.CLOSE, ManageReason.TIME_STOP_HIT, D("10.000"))
    ]
    assert result.steps[0].style is ExitStyle.REDUCE_ONLY_MARKET
    assert result.stop_after == D("98.00")
    assert result.hard_deadline_ns == FILL_NS + HOLD_NS
    assert HoldNote.INVALIDATION_UNKNOWN in result.notes


@pytest.mark.parametrize(
    ("action", "quantity"), [(ManageAction.CLOSE, D(10)), (ManageAction.REDUCE, D(5))]
)
def test_invalidated_review_exit_uses_actual_quantity_without_gap_facts(
    action: ManageAction, quantity: Decimal
) -> None:
    profile, facts, filters = make_profile(), _unknown(), make_filters()
    state = make_state(profile)
    review = ReviewDirective(
        action=action,
        category=ExitCategory.THESIS_INVALIDATED,
        state_ver=state.state_ver,
        stop=None,
        reduce_fraction=D("0.5") if action is ManageAction.REDUCE else None,
    )
    result = manage_merge(
        decide_manage(profile, state, facts, filters),
        review,
        profile=profile,
        state=state,
        facts=facts,
        filters=filters,
    )
    assert [(row.action, row.quantity) for row in result.steps] == [(action, quantity)]
    assert result.review is ReviewOutcome.APPLIED
    assert result.cover_quantity == D(10) - quantity
    assert result.stop_after == D(98)


def test_unknown_liquidation_stop_gap_is_not_an_impossible_restore_close() -> None:
    profile = make_profile()
    facts = replace(
        _unknown(),
        mark=D("98.30"),
        liquidation=LiquidationFacts(price=D("97.70"), buffer=D("0.40")),
    )
    result = decide_manage(profile, make_state(profile), facts, make_filters())
    assert result.is_hold
    assert result.stop_after == D(98)
    assert HoldNote.ATR_UNKNOWN in result.notes
    known = decide_manage(
        profile, make_state(profile), replace(facts, atr=D("1.5")), make_filters()
    )
    assert [(row.action, row.reason) for row in known.steps] == [
        (ManageAction.CLOSE, ManageReason.LIQUIDATION_BUFFER)
    ]


def test_missing_atr_defers_stop_and_exchange_trail_without_closing() -> None:
    profile = make_profile()
    state = make_state(profile, exchange_trail_placed=False)
    result = decide_manage(profile, state, replace(_unknown(), mark=D(104)), make_filters())
    assert result.is_hold
    assert result.stop_after == D(98)
    assert HoldNote.ATR_UNKNOWN in result.notes


@pytest.mark.parametrize(
    ("stop", "expected"), [(D(99), ReviewOutcome.FACTS_UNKNOWN), (D(97), ReviewOutcome.NOT_TIGHTER)]
)
def test_review_stop_requires_known_gap_but_keeps_independent_widening_refusal(
    stop: Decimal, expected: ReviewOutcome
) -> None:
    profile, state, facts, filters = make_profile(), make_state(), _unknown(), make_filters()
    review = ReviewDirective(
        action=ManageAction.TIGHTEN_STOP,
        category=ExitCategory.THESIS_INVALIDATED,
        state_ver=state.state_ver,
        stop=stop,
        reduce_fraction=None,
    )
    result = manage_merge(
        decide_manage(profile, state, facts, filters),
        review,
        profile=profile,
        state=state,
        facts=facts,
        filters=filters,
    )
    assert result.is_hold
    assert result.stop_after == D(98)
    assert result.review is expected


@pytest.mark.parametrize(
    ("shock", "count", "note"),
    [(None, 2, HoldNote.BTC_SHOCK_UNKNOWN), (True, None, HoldNote.CLUSTER_UNKNOWN)],
)
def test_btc_rule_does_not_replace_unknown_predicate_or_count(
    shock: bool | None, count: int | None, note: HoldNote
) -> None:
    profile = make_profile(break_even=BreakEvenSpec(trigger_r=D(2)))
    facts = make_facts(mark=D(102), btc_shock_down=shock, cluster_longs=count)
    result = decide_manage(profile, make_state(profile), facts, make_filters())
    assert result.is_hold
    assert note in result.notes
    known = decide_manage(
        profile,
        make_state(profile),
        replace(facts, btc_shock_down=True, cluster_longs=2),
        make_filters(),
    )
    assert [(row.reason, row.stop) for row in known.steps] == [
        (ManageReason.BTC_SHOCK_TIGHTEN, D("100.27"))
    ]


def test_unknown_cluster_drift_is_not_false_and_known_drift_still_requests_review() -> None:
    profile = make_profile(break_even=BreakEvenSpec(trigger_r=D(2)))
    facts = make_facts(mark=D(102), cluster_cap_drift=None)
    result = decide_manage(profile, make_state(profile), facts, make_filters())
    assert result.is_hold
    assert result.review_requested is None
    assert HoldNote.CLUSTER_UNKNOWN in result.notes
    known = decide_manage(
        profile, make_state(profile), replace(facts, cluster_cap_drift=True), make_filters()
    )
    assert known.review_requested is ExitCategory.PORTFOLIO_RISK
    assert [(row.reason, row.stop) for row in known.steps] == [
        (ManageReason.CLUSTER_DRIFT_TIGHTEN, D("100.27"))
    ]


def test_actual_data_invalidation_close_does_not_wait_for_unknown_protection_inputs() -> None:
    profile = make_profile()
    facts = replace(_unknown(), invalidation=(reading(Truth.TRUE, EvidenceKind.DATA),))
    result = decide_manage(profile, make_state(profile), facts, make_filters())
    assert [(row.action, row.reason, row.quantity) for row in result.steps] == [
        (ManageAction.CLOSE, ManageReason.PLAN_INVALIDATED, D(10))
    ]


@pytest.mark.parametrize("cause", ["time", "review_close", "review_reduce"])
def test_same_position_manager_prepares_original_exit_without_risk_or_execution_substitutes(
    cause: str,
) -> None:
    manager, _clock, risk, execution, journal = runtime_cases._runtime()
    trade = runtime_cases._trade()
    profile = trade.profile
    state = make_state(profile)
    record = ManagementRecord(trade=trade, state=state)
    facts = _unknown()
    review = None
    expected_action = ManageAction.CLOSE
    if cause == "time":
        facts = replace(facts, now_ns=FILL_NS + HOLD_NS)
        kind = EventKind.MARK
    else:
        kind = EventKind.REVIEW
        if cause == "review_reduce":
            expected_action = ManageAction.REDUCE
        review = ReviewDirective(
            action=expected_action,
            category=ExitCategory.THESIS_INVALIDATED,
            state_ver=state.state_ver,
            stop=None,
            reduce_fraction=D("0.5") if expected_action is ManageAction.REDUCE else None,
        )
    event = ManagementEvent(
        trade_ref=trade.trade_ref,
        sequence=0,
        event_ref="actual-unknown-facts-control",
        kind=kind,
        expected_state_ver=state.state_ver,
        facts=facts,
        availability=ExecutionAvailability.ACTIVE,
        review=review,
    )
    updated, ids = manager.prepared_event(record, event, now_ns=facts.now_ns)
    assert len(ids) == len(updated.pending) == 1
    command = updated.pending[0].command
    assert command.step.action is expected_action
    assert command.intent.action is (
        IntentAction.REDUCE if expected_action is ManageAction.REDUCE else IntentAction.CLOSE
    )
    assert command.step.style is ExitStyle.REDUCE_ONLY_MARKET
    assert command.step.quantity == (D(5) if expected_action is ManageAction.REDUCE else D(10))
    assert not risk.calls
    assert not execution.calls
    assert not journal.writes
