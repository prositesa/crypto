"""The demotion table, retirement and the re-promotion cooldown (plan 5.9, LE13d kernel).

Every control runs the product on a concrete input; its docstring names one mutant of the product
that turns it RED. The expected actions are written out here from plan 5.9, never read back from
the product's own table.
"""

import operator
from dataclasses import replace
from itertools import combinations
from typing import Any, Final

import pytest

from trader_domain.promo_demote import (
    DemoteError,
    DemoteRefusal,
    DemotionAction,
    DemotionDecision,
    DemotionFacts,
    DemotionPolicy,
    DemotionTrigger,
    action_rank,
    demotion_decision,
    evidence_rows_after,
    repromotion_allowed,
    retire_due,
    strictest,
)

SECOND: Final = 10**9
HOUR: Final = 3600 * SECOND
DAY: Final = 24 * HOUR
NOW: Final = 400 * DAY
POLICY: Final = DemotionPolicy()
QUIET: Final = DemotionFacts(
    cusum_off=False,
    rb4=False,
    protection_failure=False,
    exec_incident_times_ns=(),
    role_quorum_lost_since_ns=None,
    is_brain_plan_family=True,
    dq_failing_since_ns=None,
    now_ns=NOW,
)

# Plan 5.9, written out by hand: the facts that fire exactly one trigger, and its action.
ALONE: Final[tuple[tuple[DemotionTrigger, dict[str, Any], DemotionAction], ...]] = (
    (DemotionTrigger.CUSUM_OFF, {"cusum_off": True}, DemotionAction.OFF),
    (DemotionTrigger.RB4, {"rb4": True}, DemotionAction.OFF),
    (DemotionTrigger.PROTECTION_FAILURE, {"protection_failure": True}, DemotionAction.OFF),
    (
        DemotionTrigger.EXECUTION_INCIDENT,
        {"exec_incident_times_ns": (NOW - DAY,)},
        DemotionAction.THROTTLE,
    ),
    (
        DemotionTrigger.ROLE_QUORUM_LOST,
        {"role_quorum_lost_since_ns": NOW - 100 * HOUR},
        DemotionAction.THROTTLE,
    ),
    (
        DemotionTrigger.DATA_QUALITY_FAILURE,
        {"dq_failing_since_ns": NOW - 13 * HOUR},
        DemotionAction.THROTTLE,
    ),
)
ORDER: Final = tuple(trigger for trigger, _, _ in ALONE)
RANK: Final = {DemotionAction.NONE: 0, DemotionAction.THROTTLE: 1, DemotionAction.OFF: 2}


def _facts(*chosen: int) -> DemotionFacts:
    changes: dict[str, Any] = {}
    for index in chosen:
        changes.update(ALONE[index][1])
    return replace(QUIET, **changes)


def test_the_trigger_and_action_sets_are_closed_and_ordered() -> None:
    """Mutant: a seventh trigger, a renamed one, or THROTTLE ranked above OFF."""
    assert [trigger.value for trigger in DemotionTrigger] == [
        "CUSUM_OFF",
        "RB4",
        "PROTECTION_FAILURE",
        "EXECUTION_INCIDENT",
        "ROLE_QUORUM_LOST",
        "DATA_QUALITY_FAILURE",
    ]
    assert [action.value for action in DemotionAction] == ["NONE", "THROTTLE", "OFF"]
    assert [action_rank(action) for action in DemotionAction] == [0, 1, 2]
    assert strictest([]) is DemotionAction.NONE
    mixed = [DemotionAction.THROTTLE, DemotionAction.OFF, DemotionAction.NONE]
    assert strictest(mixed) is DemotionAction.OFF


def test_the_native_ordering_of_actions_is_the_strictness_order() -> None:
    """Mutant: the four ordering overrides of ``DemotionAction`` removed (text order returns).

    Under the text order "OFF" < "THROTTLE", so ``max`` picks THROTTLE over OFF: the milder one.
    """
    none, throttle, off = DemotionAction.NONE, DemotionAction.THROTTLE, DemotionAction.OFF
    assert max(throttle, off) is off
    assert max(off, throttle) is off
    assert min(throttle, off) is throttle
    assert sorted([off, none, throttle]) == [none, throttle, off]
    assert sorted(DemotionAction) == [none, throttle, off]
    for low in DemotionAction:
        for high in DemotionAction:
            below = RANK[low] < RANK[high]
            same = RANK[low] == RANK[high]
            assert (low < high) is below
            assert (low <= high) is (below or same)
            assert (low > high) is (not below and not same)
            assert (low >= high) is (not below)
            assert (low == high) is same
    assert max(DemotionAction, key=action_rank) is max(DemotionAction)
    assert off == "OFF"
    assert hash(off) == hash("OFF")


@pytest.mark.parametrize("index", range(4))
def test_ordering_an_action_against_a_bare_text_is_refused(index: int) -> None:
    """Mutant: ``_rank_pair`` falls back to the text comparison for a value that is no action.

    "THROTTLE" > "OFF" as text, so a silent fallback would again rank THROTTLE above OFF.
    """
    compare = (
        lambda: DemotionAction.THROTTLE > "OFF",
        lambda: DemotionAction.OFF < "THROTTLE",
        lambda: operator.gt("THROTTLE", DemotionAction.OFF),
        lambda: max("THROTTLE", DemotionAction.OFF),
    )[index]
    with pytest.raises(TypeError, match=r"ordered only against a DemotionAction"):
        compare()


def test_nothing_fired_is_none() -> None:
    """Mutant: the decision starts from THROTTLE instead of NONE."""
    assert demotion_decision(QUIET, POLICY) == DemotionDecision(DemotionAction.NONE, ())


@pytest.mark.parametrize("index", range(len(ALONE)), ids=[trigger.value for trigger in ORDER])
def test_each_trigger_alone_gives_its_action(index: int) -> None:
    """Mutant: any row of TRIGGER_ACTION changed (PROTECTION_FAILURE to THROTTLE, ...)."""
    trigger, _, action = ALONE[index]
    assert demotion_decision(_facts(index), POLICY) == DemotionDecision(action, (trigger,))


def test_every_combination_gives_the_strictest_action_and_lists_all_fired_in_order() -> None:
    """Mutant: ``strictest`` keeps the first action, or ``fired`` follows the input order.

    Monotonicity is in the same sweep: the action of a set is never milder than the action of
    any of its subsets with one trigger removed (adding a fired trigger never lowers the action),
    and never milder than the action of any trigger in it.
    """
    seen = 0
    for size in range(len(ALONE) + 1):
        for chosen in combinations(range(len(ALONE)), size):
            decision = demotion_decision(_facts(*reversed(chosen)), POLICY)
            assert decision.fired == tuple(ORDER[index] for index in chosen)
            expected = max((RANK[ALONE[index][2]] for index in chosen), default=0)
            assert RANK[decision.action] == expected
            for removed in chosen:
                smaller = tuple(index for index in chosen if index != removed)
                without = demotion_decision(_facts(*smaller), POLICY)
                assert RANK[without.action] <= RANK[decision.action]
                assert RANK[decision.action] >= RANK[ALONE[removed][2]]
            seen += 1
    assert seen == 64


def test_a_family_without_brain_plans_ignores_the_role_quorum() -> None:
    """Mutant: the ``is_brain_plan_family`` condition removed."""
    lost = replace(QUIET, role_quorum_lost_since_ns=NOW - 1000 * HOUR)
    assert demotion_decision(lost, POLICY).fired == (DemotionTrigger.ROLE_QUORUM_LOST,)
    other = replace(lost, is_brain_plan_family=False)
    assert demotion_decision(other, POLICY) == DemotionDecision(DemotionAction.NONE, ())


@pytest.mark.parametrize(
    ("since", "fires"),
    [(NOW - 72 * HOUR + 1, False), (NOW - 72 * HOUR, True), (NOW - 72 * HOUR - 1, True)],
)
def test_the_role_quorum_fires_at_exactly_72_hours(since: int, fires: bool) -> None:
    """Mutant: ``>=`` becomes ``>`` (the exact 72 h row goes RED), or 72 becomes 73."""
    decision = demotion_decision(replace(QUIET, role_quorum_lost_since_ns=since), POLICY)
    assert decision.fired == ((DemotionTrigger.ROLE_QUORUM_LOST,) if fires else ())
    assert decision.action is (DemotionAction.THROTTLE if fires else DemotionAction.NONE)


@pytest.mark.parametrize(
    ("since", "fires"),
    [(NOW - 12 * HOUR + 1, False), (NOW - 12 * HOUR, True), (NOW - 12 * HOUR - 1, True)],
)
def test_a_data_quality_failure_fires_at_exactly_12_hours(since: int, fires: bool) -> None:
    """Mutant: ``>=`` becomes ``>``, or the data-quality span reads the 72 h quorum value."""
    decision = demotion_decision(replace(QUIET, dq_failing_since_ns=since), POLICY)
    assert decision.fired == ((DemotionTrigger.DATA_QUALITY_FAILURE,) if fires else ())
    assert decision.action is (DemotionAction.THROTTLE if fires else DemotionAction.NONE)


@pytest.mark.parametrize(
    ("at", "fires"),
    [(NOW - 30 * DAY - 1, False), (NOW - 30 * DAY, True), (NOW - 30 * DAY + 1, True)],
)
def test_an_incident_counts_up_to_exactly_30_days_back(at: int, fires: bool) -> None:
    """Mutant: ``<=`` becomes ``<`` (the exact 30 d row goes RED), or 30 becomes 29."""
    decision = demotion_decision(replace(QUIET, exec_incident_times_ns=(at,)), POLICY)
    assert decision.fired == ((DemotionTrigger.EXECUTION_INCIDENT,) if fires else ())
    assert decision.action is (DemotionAction.THROTTLE if fires else DemotionAction.NONE)


def test_one_recent_incident_among_old_ones_fires() -> None:
    """Mutant: only the first (or only the last) incident time is read."""
    old = NOW - 200 * DAY
    for times in ((old, NOW - DAY, old + DAY), (NOW - DAY, old), (old, NOW - DAY)):
        facts = replace(QUIET, exec_incident_times_ns=times)
        assert demotion_decision(facts, POLICY).action is DemotionAction.THROTTLE
    none_recent = replace(QUIET, exec_incident_times_ns=(old, old + DAY))
    assert demotion_decision(none_recent, POLICY).action is DemotionAction.NONE


@pytest.mark.parametrize(
    ("change", "trigger"),
    [
        ({"exec_incident_times_ns": (NOW + 1,)}, DemotionTrigger.EXECUTION_INCIDENT),
        ({"role_quorum_lost_since_ns": NOW + 1}, DemotionTrigger.ROLE_QUORUM_LOST),
        ({"dq_failing_since_ns": NOW + 1}, DemotionTrigger.DATA_QUALITY_FAILURE),
    ],
)
def test_a_time_after_now_takes_the_strict_side(
    change: dict[str, Any], trigger: DemotionTrigger
) -> None:
    """Mutant: the ``> now_ns`` clause removed (a negative age then reads as 'not long enough')."""
    decision = demotion_decision(replace(QUIET, **change), POLICY)
    assert decision == DemotionDecision(DemotionAction.THROTTLE, (trigger,))


def test_the_policy_windows_are_read_from_the_policy() -> None:
    """Mutant: a window read from the module default instead of the policy record."""
    short = DemotionPolicy(exec_incident_window_days=2, role_quorum_max_hours=5, dq_max_hours=3)
    facts = replace(
        QUIET,
        exec_incident_times_ns=(NOW - 3 * DAY,),
        role_quorum_lost_since_ns=NOW - 6 * HOUR,
        dq_failing_since_ns=NOW - 4 * HOUR,
    )
    assert demotion_decision(facts, POLICY).fired == (DemotionTrigger.EXECUTION_INCIDENT,)
    assert demotion_decision(facts, short).fired == (
        DemotionTrigger.ROLE_QUORUM_LOST,
        DemotionTrigger.DATA_QUALITY_FAILURE,
    )
    nearer = replace(facts, exec_incident_times_ns=(NOW - 2 * DAY,))
    assert demotion_decision(nearer, short).fired[0] is DemotionTrigger.EXECUTION_INCIDENT


def test_the_policy_defaults_are_the_plan_values() -> None:
    """Mutant: any default changed (30 d, 72 h, 12 h)."""
    assert POLICY.exec_incident_window_days == 30
    assert POLICY.role_quorum_max_hours == 72
    assert POLICY.dq_max_hours == 12


@pytest.mark.parametrize(
    "field", ["exec_incident_window_days", "role_quorum_max_hours", "dq_max_hours"]
)
@pytest.mark.parametrize("bad", [None, 0, -1, True, "30"])
def test_a_missing_policy_value_is_policy_incomplete_even_when_nothing_fired(
    field: str, bad: object
) -> None:
    """Mutant: a missing value takes its default, or is checked only if its trigger fired."""
    changes: dict[str, Any] = {field: bad}
    policy = replace(POLICY, **changes)
    for facts in (QUIET, _facts(0)):
        with pytest.raises(DemoteError) as caught:
            demotion_decision(facts, policy)
        assert caught.value.code is DemoteRefusal.POLICY_INCOMPLETE
        assert caught.value.code.value == "SYS.POLICY_INCOMPLETE"
        assert caught.value.field == field
        assert str(caught.value) == f"SYS.POLICY_INCOMPLETE: {field}"


@pytest.mark.parametrize(
    ("change", "field"),
    [
        ({"cusum_off": 1}, "cusum_off"),
        ({"rb4": None}, "rb4"),
        ({"protection_failure": "yes"}, "protection_failure"),
        ({"is_brain_plan_family": 0}, "is_brain_plan_family"),
        ({"now_ns": -1}, "now_ns"),
        ({"now_ns": True}, "now_ns"),
        ({"exec_incident_times_ns": [NOW]}, "exec_incident_times_ns"),
        ({"exec_incident_times_ns": (NOW - DAY, -1)}, "exec_incident_times_ns"),
        ({"role_quorum_lost_since_ns": True}, "role_quorum_lost_since_ns"),
        ({"dq_failing_since_ns": -5}, "dq_failing_since_ns"),
    ],
)
def test_a_malformed_fact_is_refused(change: dict[str, Any], field: str) -> None:
    """Mutant: the exact-type check dropped (a truthy 1 then fires, a -1 time reads as old)."""
    with pytest.raises(DemoteError) as caught:
        demotion_decision(replace(QUIET, **change), POLICY)
    assert (caught.value.code, caught.value.field) == (DemoteRefusal.VALUE_INVALID, field)


def test_retirement_needs_three_demotions_in_ninety_days() -> None:
    """Mutant: ``>=`` becomes ``>`` (3 in the window goes RED), or the default becomes 2."""
    assert retire_due((), NOW) is False
    assert retire_due((NOW - 20 * DAY, NOW - DAY), NOW) is False
    assert retire_due((NOW - 40 * DAY, NOW - 20 * DAY, NOW - DAY), NOW) is True
    assert retire_due((NOW - 80 * DAY, NOW - 40 * DAY, NOW - 20 * DAY, NOW), NOW) is True


def test_three_demotions_spread_over_ninety_one_days_do_not_retire() -> None:
    """Mutant: the window test removed (every past demotion counted), or 90 becomes 91."""
    assert retire_due((NOW - 91 * DAY, NOW - 45 * DAY, NOW), NOW) is False
    assert retire_due((NOW - 90 * DAY - 1, NOW - 45 * DAY, NOW), NOW) is False
    assert retire_due((NOW - 90 * DAY, NOW - 45 * DAY, NOW), NOW) is True
    assert retire_due((NOW - 300 * DAY, NOW - 200 * DAY, NOW - 100 * DAY), NOW) is False


def test_retirement_reads_its_two_keys() -> None:
    """Mutant: a parameter ignored in favour of its default."""
    times = (NOW - 5 * DAY, NOW - DAY)
    assert retire_due(times, NOW, max_demotions=2) is True
    assert retire_due(times, NOW, max_demotions=2, window_days=4) is False
    assert retire_due(times, NOW, max_demotions=1, window_days=1) is True


@pytest.mark.parametrize(
    ("times", "code"),
    [
        ((NOW - DAY, NOW - 2 * DAY), DemoteRefusal.TIMES_UNSORTED),
        ((NOW - DAY, NOW - DAY), DemoteRefusal.TIMES_DUPLICATE),
        ((NOW - DAY, NOW + 1), DemoteRefusal.TIME_IN_FUTURE),
        ((NOW - DAY, -1), DemoteRefusal.VALUE_INVALID),
        ((True,), DemoteRefusal.VALUE_INVALID),
    ],
)
def test_retirement_refuses_unsorted_repeated_and_future_times(
    times: tuple[int, ...], code: DemoteRefusal
) -> None:
    """Mutant: the matching refusal removed (the history is then sorted, merged or counted)."""
    with pytest.raises(DemoteError) as caught:
        retire_due(times, NOW)
    assert (caught.value.code, caught.value.field) == (code, "demotion_times_ns")


@pytest.mark.parametrize(
    ("arguments", "field"),
    [
        ({"max_demotions": None}, "max_demotions"),
        ({"max_demotions": 0}, "max_demotions"),
        ({"window_days": None}, "window_days"),
        ({"window_days": 0}, "window_days"),
        ({"window_days": True}, "window_days"),
    ],
)
def test_retirement_without_a_policy_value_is_policy_incomplete(
    arguments: dict[str, int | None], field: str
) -> None:
    """Mutant: ``None`` replaced by the default 3 or 90."""
    with pytest.raises(DemoteError) as caught:
        retire_due((NOW - 3 * DAY, NOW - 2 * DAY, NOW - DAY), NOW, **arguments)
    assert caught.value.code.value == "SYS.POLICY_INCOMPLETE"
    assert caught.value.field == field


def test_the_cooldown_ends_exactly_at_its_last_second() -> None:
    """Mutant: ``>=`` becomes ``>``, or the cooldown is read as nanoseconds instead of seconds."""
    cooldown = 1_209_600
    demoted = NOW - cooldown * SECOND
    assert repromotion_allowed(NOW - 1, demoted, cooldown) is False
    assert repromotion_allowed(NOW, demoted, cooldown) is True
    assert repromotion_allowed(NOW + 1, demoted, cooldown) is True
    assert repromotion_allowed(demoted, demoted, cooldown) is False
    assert repromotion_allowed(demoted, demoted, 0) is True


def test_a_version_never_demoted_has_no_cooldown_but_still_needs_the_key() -> None:
    """Mutant: the policy check moved below the ``None`` shortcut."""
    assert repromotion_allowed(NOW, None, 1_209_600) is True
    bad_values: tuple[Any, ...] = (None, -1, True)
    for bad in bad_values:
        for last in (None, NOW - DAY):
            with pytest.raises(DemoteError) as caught:
                repromotion_allowed(NOW, last, bad)
            assert caught.value.code is DemoteRefusal.POLICY_INCOMPLETE
            assert caught.value.field == "cooldown_s"


def test_a_demotion_after_now_is_refused_for_the_cooldown() -> None:
    """Mutant: the future check removed (a negative elapsed time is then just 'not yet')."""
    with pytest.raises(DemoteError) as caught:
        repromotion_allowed(NOW, NOW + 1, 0)
    assert caught.value.code is DemoteRefusal.TIME_IN_FUTURE
    assert caught.value.field == "last_demotion_ns"


def test_only_rows_strictly_after_the_demotion_are_evidence() -> None:
    """Mutant: ``>`` becomes ``>=`` (the row at the demotion instant leaks in), or rows sorted."""
    demoted = NOW - 10 * DAY
    rows = (demoted + 5, demoted - 1, demoted, demoted + 1, NOW, 0)
    assert evidence_rows_after(demoted, rows) == (demoted + 5, demoted + 1, NOW)
    assert evidence_rows_after(demoted, ()) == ()
    assert evidence_rows_after(demoted, [demoted]) == ()
    bad_rows: tuple[tuple[Any, ...], ...] = ((demoted + 1, -1), (True,))
    for bad in bad_rows:
        with pytest.raises(DemoteError) as caught:
            evidence_rows_after(demoted, bad)
        assert caught.value.code is DemoteRefusal.VALUE_INVALID
        assert caught.value.field == "row_times_ns"
    with pytest.raises(DemoteError) as refused:
        evidence_rows_after(-1, rows)
    assert refused.value.field == "demotion_ns"
