"""The stage ladder, LIVE probation and demotion targets (plan 5.9, LR-26, LE13f kernel).

Every control runs the product on a concrete input; its docstring names one mutant of the product
that turns it RED. The expected rungs, moves and targets are written out here by hand from LR-26,
plan 5.9 and LR 8.5, never read back from the product's own tables.
"""

from collections.abc import Callable
from decimal import Decimal
from types import SimpleNamespace
from typing import Any, Final

import pytest
from hypothesis import given
from hypothesis import strategies as st

from trader_domain.promo_stage import (
    STAGES,
    DemotionOutcome,
    DemotionTarget,
    LiveSubState,
    MoveFacts,
    MoveRefusal,
    ProbationPolicy,
    ProbationStatus,
    RungAction,
    Stage,
    StageError,
    StageRefusal,
    canonical_stage,
    demotion_target,
    next_rungs,
    probation_status,
    rung_index,
    upward_move,
)

DAY: Final = 86_400 * 10**9
ENTERED: Final = 1_000 * DAY
GO: Final = MoveFacts(live_authorized=True, go_live_approved=True)
NO_GO: Final = MoveFacts(live_authorized=False, go_live_approved=False)
POLICY: Final = ProbationPolicy(min_trades=100, min_days=14)

# ONE-LIVE-RUNG plus the retained first-LIVE evidence gates, written out by hand.
LADDER: Final = ("LAB", "OBSERVE", "PAPER", "SHADOW", "CONTROLLED_LIVE")
ALLOWED_UP: Final = frozenset(
    {
        ("LAB", "OBSERVE"),
        ("LAB", "PAPER"),  # LR-26: LAB may enter PAPER directly
        ("OBSERVE", "PAPER"),
        ("PAPER", "SHADOW"),
        ("SHADOW", "CONTROLLED_LIVE"),
    }
)
ALL: Final = (*LADDER, "FULL_LIVE", "RETIRED")


def test_the_stage_set_is_closed_with_the_register_spelling() -> None:
    """Mutant: a stage renamed (``CONTROLLED`` for ``CONTROLLED_LIVE``) or the order changed."""
    assert STAGES == LADDER
    assert [stage.value for stage in Stage] == [*LADDER, "FULL_LIVE", "RETIRED"]
    assert [rung_index(name) for name in LADDER] == [0, 1, 2, 3, 4]
    assert [state.value for state in LiveSubState] == ["PROBATION", "ACTIVE"]
    assert [action.value for action in RungAction] == ["ONE_RUNG", "PAPER"]


MISSPELT: Final = ("Paper", "paper", "RETIRE", "", "LIVE", 2, None)
# Each stage argument a caller can misspell, the call that passes it, and the field it is named by.
STAGE_ARGUMENTS: Final[dict[str, tuple[Callable[[Any], object], str]]] = {
    "canonical_stage": (canonical_stage, "stage"),
    "rung_index": (rung_index, "stage"),
    "upward_move.current": (lambda bad: upward_move(bad, "PAPER", GO), "current"),
    "upward_move.target": (lambda bad: upward_move("PAPER", bad, GO), "target"),
    "demotion_target.current": (lambda bad: demotion_target(bad, RungAction.ONE_RUNG), "current"),
}


@pytest.mark.parametrize("bad", MISSPELT)
@pytest.mark.parametrize("argument", sorted(STAGE_ARGUMENTS))
def test_a_misspelt_stage_is_refused_naming_its_argument(argument: str, bad: object) -> None:
    """Mutant: ``_stage`` accepts a case-folded name (``Paper`` read as PAPER), or ``upward_move``
    names its target ``current`` (or skips ``_stage`` on it, so ``rung_index`` refuses it as
    ``stage``), or ``demotion_target`` passes a field name other than ``current``.
    """
    call, field = STAGE_ARGUMENTS[argument]
    with pytest.raises(StageError) as caught:
        call(bad)
    assert caught.value.code is StageRefusal.VALUE_INVALID
    assert caught.value.field == field


def test_rung_index_refuses_retired() -> None:
    """Mutant: RETIRED given a rung index (it would count as a rung above FULL_LIVE)."""
    with pytest.raises(StageError) as caught:
        rung_index(Stage.RETIRED)
    assert caught.value.code is StageRefusal.VALUE_INVALID


@pytest.mark.parametrize("current", ALL)
@pytest.mark.parametrize("target", ALL)
def test_a_stage_skip_is_impossible(current: str, target: str) -> None:
    """PLAN LE13 "A stage skip is impossible". Mutant: ``next_rungs`` returns index + 2.

    Every pair of stages is tried with the GO LIVE facts present, so only the ladder decides.
    """
    decision = upward_move(current, target, GO)
    here = "CONTROLLED_LIVE" if current == "FULL_LIVE" else current
    there = "CONTROLLED_LIVE" if target == "FULL_LIVE" else target
    assert decision.current.value == here
    assert decision.target.value == there
    assert decision.allowed is ((here, there) in ALLOWED_UP)
    if here == "RETIRED":
        assert decision.refusals == (MoveRefusal.RETIRED_TERMINAL,)
    elif there == "RETIRED" or LADDER.index(there) <= LADDER.index(here):
        assert decision.refusals == (MoveRefusal.NOT_UPWARD,)
    elif (here, there) not in ALLOWED_UP:
        assert decision.refusals == (MoveRefusal.STAGE_SKIP,)


def test_lab_may_enter_paper_directly_but_observe_may_not_skip_to_shadow() -> None:
    """Mutant: the LR-26 LAB exception removed, or extended to every stage."""
    assert upward_move("LAB", "PAPER", GO).allowed
    assert upward_move("OBSERVE", "SHADOW", GO).refusals == (MoveRefusal.STAGE_SKIP,)
    assert upward_move("LAB", "SHADOW", GO).refusals == (MoveRefusal.STAGE_SKIP,)
    assert next_rungs("LAB") == (Stage.OBSERVE, Stage.PAPER)
    assert next_rungs("PAPER") == (Stage.SHADOW,)
    assert next_rungs("FULL_LIVE") == ()
    assert next_rungs("RETIRED") == ()


@pytest.mark.parametrize(
    ("current", "target"), [("SHADOW", "CONTROLLED_LIVE"), ("SHADOW", "FULL_LIVE")]
)
def test_a_live_tier_needs_both_go_live_facts(current: str, target: str) -> None:
    """Mutant: the ``live_authorized`` or the ``go_live_approved`` check removed (M§77)."""
    assert upward_move(current, target, GO).sub_state is LiveSubState.PROBATION
    only_auth = MoveFacts(live_authorized=True, go_live_approved=False)
    only_go = MoveFacts(live_authorized=False, go_live_approved=True)
    assert upward_move(current, target, only_auth).refusals == (MoveRefusal.GO_LIVE_NOT_APPROVED,)
    assert upward_move(current, target, only_go).refusals == (MoveRefusal.LIVE_NOT_AUTHORIZED,)
    neither = upward_move(current, target, NO_GO)
    assert neither.refusals == (MoveRefusal.LIVE_NOT_AUTHORIZED, MoveRefusal.GO_LIVE_NOT_APPROVED)
    assert not neither.allowed
    assert neither.sub_state is None


def test_a_skip_into_live_lists_every_refusal_in_order() -> None:
    """Mutant: the live facts are checked only when the move is not a skip."""
    decision = upward_move("PAPER", "CONTROLLED_LIVE", NO_GO)
    assert decision.refusals == (
        MoveRefusal.STAGE_SKIP,
        MoveRefusal.LIVE_NOT_AUTHORIZED,
        MoveRefusal.GO_LIVE_NOT_APPROVED,
    )


def test_a_move_below_live_does_not_need_go_live() -> None:
    """Mutant: the GO LIVE facts demanded for every move (PAPER to SHADOW would be refused)."""
    decision = upward_move("PAPER", "SHADOW", NO_GO)
    assert decision.allowed
    assert decision.sub_state is None


@pytest.mark.parametrize(
    "facts",
    [
        MoveFacts(live_authorized=None, go_live_approved=True),
        MoveFacts(live_authorized=True, go_live_approved=None),
        MoveFacts(live_authorized=1, go_live_approved=True),  # type: ignore[arg-type]
        MoveFacts(live_authorized=True, go_live_approved="yes"),  # type: ignore[arg-type]
    ],
)
def test_a_go_live_fact_is_never_inferred(facts: MoveFacts) -> None:
    """Mutant: ``_fact`` reads ``None`` as False or a truthy value as True.

    A move below the live tiers is used, so the fact is refused even where it would not decide.
    """
    with pytest.raises(StageError) as caught:
        upward_move("PAPER", "SHADOW", facts)
    assert caught.value.code is StageRefusal.FACT_MISSING


@pytest.mark.parametrize(
    "facts",
    [
        None,
        (True, True),
        {"live_authorized": True, "go_live_approved": True},
        SimpleNamespace(live_authorized=True, go_live_approved=True),
    ],
    ids=["none", "tuple", "dict", "look-alike"],
)
@pytest.mark.parametrize(
    ("current", "target"), [("PAPER", "SHADOW"), ("SHADOW", "CONTROLLED_LIVE")]
)
def test_facts_that_are_not_move_facts_are_refused(current: str, target: str, facts: Any) -> None:
    """Mutant: the ``MoveFacts`` type check removed from ``upward_move``.

    ``None``, a tuple and a dict then raise ``AttributeError`` (the closed refusal domain leaks),
    and a look-alike object with both attributes is read as GO LIVE facts and the move allowed.
    """
    with pytest.raises(StageError) as caught:
        upward_move(current, target, facts)
    assert caught.value.code is StageRefusal.FACT_MISSING
    assert caught.value.field == "facts"


@pytest.mark.parametrize("current", ["CONTROLLED_LIVE", "FULL_LIVE"])
@pytest.mark.parametrize("target", ["CONTROLLED_LIVE", "FULL_LIVE"])
def test_live_label_change_cannot_create_a_second_promotion_or_probation(
    current: str, target: str
) -> None:
    """ONE-LIVE-RUNG: an account capital-step label cannot restart strategy probation."""
    move = upward_move(current, target, GO)
    assert not move.allowed
    assert move.refusals == (MoveRefusal.NOT_UPWARD,)
    assert move.current is Stage.CONTROLLED_LIVE
    assert move.target is Stage.CONTROLLED_LIVE
    assert move.sub_state is None


@pytest.mark.parametrize("value", [Stage.FULL_LIVE, "FULL_LIVE"])
def test_legacy_live_stage_decodes_to_the_single_rung(value: Stage | str) -> None:
    """The historical spelling remains readable without retaining its obsolete extra rung."""
    assert canonical_stage(value) is Stage.CONTROLLED_LIVE
    assert rung_index(value) == 4
    assert next_rungs(value) == ()
    entry = upward_move(Stage.SHADOW, value, GO)
    assert entry.allowed
    assert entry.target is Stage.CONTROLLED_LIVE
    assert entry.sub_state is LiveSubState.PROBATION


def test_reading_one_rung_below_paper_follows_the_literal_ladder() -> None:
    """Reading (LR 8.5 does not fix where ONE_RUNG lands below PAPER): the literal ladder.

    Mutant: ONE_RUNG below PAPER reported UNCHANGED (as LAB is), or OBSERVE skipped so PAPER
    lands on LAB.
    """
    assert [demotion_target(stage, RungAction.ONE_RUNG) for stage in ("PAPER", "OBSERVE")] == [
        DemotionTarget(DemotionOutcome.MOVED, Stage.OBSERVE),
        DemotionTarget(DemotionOutcome.MOVED, Stage.LAB),
    ]


def test_retired_is_terminal() -> None:
    """Mutant: RETIRED treated as a rung below LAB (it could then move up)."""
    for target in LADDER:
        assert upward_move("RETIRED", target, GO).refusals == (MoveRefusal.RETIRED_TERMINAL,)
    for current in LADDER:
        assert upward_move(current, "RETIRED", GO).refusals == (MoveRefusal.NOT_UPWARD,)
    for action in RungAction:
        assert demotion_target("RETIRED", action) == DemotionTarget(
            DemotionOutcome.RETIRED_TERMINAL, None
        )


def test_probation_boundaries_are_exact() -> None:
    """Mutant: ``>=`` replaced by ``>`` on the trades or the days, or ``and`` by ``or``."""
    probation = ProbationStatus(LiveSubState.PROBATION, Decimal("0.5"))
    active = ProbationStatus(LiveSubState.ACTIVE, Decimal(1))
    fourteen = ENTERED + 14 * DAY
    assert probation_status(ENTERED, 100, fourteen, POLICY) == active
    assert probation_status(ENTERED, 99, fourteen, POLICY) == probation
    assert probation_status(ENTERED, 100, fourteen - 1, POLICY) == probation
    assert probation_status(ENTERED, 10_000, fourteen - 1, POLICY) == probation
    assert probation_status(ENTERED, 0, ENTERED + 400 * DAY, POLICY) == probation
    assert probation_status(ENTERED, 0, ENTERED, POLICY) == probation


def test_probation_numbers_come_from_the_policy() -> None:
    """Mutant: the plan numbers 100 and 14 hard-coded in place of the policy values."""
    short = ProbationPolicy(min_trades=50, min_days=5)  # the P12 AMENDMENT 1 evidence rule
    assert probation_status(ENTERED, 50, ENTERED + 5 * DAY, short).sub_state is LiveSubState.ACTIVE
    assert probation_status(ENTERED, 49, ENTERED + 5 * DAY, short).sub_state is (
        LiveSubState.PROBATION
    )
    long = ProbationPolicy(min_trades=200, min_days=30)
    assert probation_status(ENTERED, 150, ENTERED + 20 * DAY, long).sub_state is (
        LiveSubState.PROBATION
    )


@pytest.mark.parametrize(
    "policy",
    [
        ProbationPolicy(min_trades=None, min_days=14),
        ProbationPolicy(min_trades=100, min_days=None),
        ProbationPolicy(min_trades=0, min_days=14),
        ProbationPolicy(min_trades=100, min_days=0),
        ProbationPolicy(min_trades=True, min_days=14),
        ProbationPolicy(min_trades=100, min_days=14.0),  # type: ignore[arg-type]
    ],
)
def test_a_missing_probation_value_is_policy_incomplete(policy: ProbationPolicy) -> None:
    """Mutant: a missing value falls back to the plan default (100 trades, 14 days)."""
    with pytest.raises(StageError) as caught:
        probation_status(ENTERED, 1_000, ENTERED + 400 * DAY, policy)
    assert caught.value.code is StageRefusal.POLICY_INCOMPLETE
    assert str(caught.value).startswith("SYS.POLICY_INCOMPLETE")


def test_probation_refuses_an_entry_after_now_and_bad_counts() -> None:
    """Mutant: an entry after ``now_ns`` read as zero days, or a negative trade count accepted."""
    with pytest.raises(StageError) as future:
        probation_status(ENTERED + 1, 100, ENTERED, POLICY)
    assert future.value.code is StageRefusal.TIME_IN_FUTURE
    with pytest.raises(StageError) as negative:
        probation_status(ENTERED, -1, ENTERED + 20 * DAY, POLICY)
    assert negative.value.code is StageRefusal.VALUE_INVALID


# LR 8.5, written out by hand: (current, action) -> (outcome, stage).
DEMOTIONS: Final = {
    ("FULL_LIVE", "ONE_RUNG"): (DemotionOutcome.MOVED, Stage.SHADOW),
    ("CONTROLLED_LIVE", "ONE_RUNG"): (DemotionOutcome.MOVED, Stage.SHADOW),
    ("SHADOW", "ONE_RUNG"): (DemotionOutcome.MOVED, Stage.PAPER),
    ("PAPER", "ONE_RUNG"): (DemotionOutcome.MOVED, Stage.OBSERVE),
    ("OBSERVE", "ONE_RUNG"): (DemotionOutcome.MOVED, Stage.LAB),
    ("LAB", "ONE_RUNG"): (DemotionOutcome.UNCHANGED, Stage.LAB),
    ("FULL_LIVE", "PAPER"): (DemotionOutcome.MOVED, Stage.PAPER),
    ("CONTROLLED_LIVE", "PAPER"): (DemotionOutcome.MOVED, Stage.PAPER),
    ("SHADOW", "PAPER"): (DemotionOutcome.MOVED, Stage.PAPER),
    ("PAPER", "PAPER"): (DemotionOutcome.UNCHANGED, Stage.PAPER),
    ("OBSERVE", "PAPER"): (DemotionOutcome.UNCHANGED, Stage.OBSERVE),
    ("LAB", "PAPER"): (DemotionOutcome.UNCHANGED, Stage.LAB),
}


@pytest.mark.parametrize(("current", "action"), sorted(DEMOTIONS))
def test_each_demotion_target(current: str, action: str) -> None:
    """Mutant: legacy FULL_LIVE keeps the retired undecided branch, or PAPER raises LAB."""
    outcome, stage = DEMOTIONS[(current, action)]
    assert demotion_target(current, action) == DemotionTarget(outcome, stage)


@pytest.mark.parametrize("bad", ["one_rung", "OFF", "THROTTLE", "", None])
def test_an_unknown_demotion_action_is_refused(bad: object) -> None:
    """Mutant: an unknown action read as ONE_RUNG (the default branch)."""
    with pytest.raises(StageError) as caught:
        demotion_target("SHADOW", bad)  # type: ignore[arg-type]
    assert caught.value.code is StageRefusal.VALUE_INVALID
    assert caught.value.field == "action"


stages = st.sampled_from(list(Stage))
facts = st.builds(MoveFacts, live_authorized=st.booleans(), go_live_approved=st.booleans())


@given(st.lists(st.tuples(stages, facts), max_size=12))
def test_no_sequence_of_moves_skips_a_rung(moves: list[tuple[Stage, MoveFacts]]) -> None:
    """Property. Mutant: ``next_rungs`` lets any higher rung through (or STAGE_SKIP dropped).

    Each allowed move raises the rung index by exactly one, except LAB to PAPER (two).
    """
    here = Stage.LAB
    for target, given_facts in moves:
        decision = upward_move(here, target, given_facts)
        if not decision.allowed:
            continue
        expected_target = "CONTROLLED_LIVE" if target is Stage.FULL_LIVE else target.value
        step = LADDER.index(expected_target) - LADDER.index(here.value)
        assert step == 1 or (here.value, expected_target) == ("LAB", "PAPER")
        if expected_target == "CONTROLLED_LIVE":
            assert given_facts.live_authorized
            assert given_facts.go_live_approved
            assert decision.sub_state is LiveSubState.PROBATION
        here = decision.target


@given(st.lists(st.sampled_from(list(RungAction)), max_size=12), stages)
def test_no_demotion_raises_a_stage(actions: list[RungAction], start: Stage) -> None:
    """Property. Mutant: PAPER from LAB or OBSERVE returns PAPER (a raise)."""
    here: Stage | None = start
    for action in actions:
        if here is None or here is Stage.RETIRED:
            break
        result = demotion_target(here, action)
        if result.stage is not None:
            old_rung = "CONTROLLED_LIVE" if here is Stage.FULL_LIVE else here.value
            assert LADDER.index(result.stage.value) <= LADDER.index(old_rung)
            assert (result.outcome is DemotionOutcome.MOVED) is (result.stage is not here)
        here = result.stage
