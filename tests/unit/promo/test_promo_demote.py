"""The demotion tables, the landing rung, retirement and the re-promotion cooldown (LE13d).

Plan 5.9 and LR 8.5. Every control runs the product on a concrete input; its docstring (or its
row) names one mutant of the product that turns it RED. The expected actions, keys, boundaries
and stages are written out here from plan 5.9 and LR 8.5, never read back from the product's own
tables.
"""

import inspect
import operator
from collections.abc import Iterator, Mapping
from dataclasses import FrozenInstanceError, dataclass, fields, replace
from decimal import Context, Decimal
from itertools import combinations
from typing import Any, Final

import pytest
from hypothesis import given
from hypothesis import strategies as st

from trader_domain import promo_demote
from trader_domain.promo_demote import (
    DEMOTION_POLICY_KEYS,
    STAGE_POLICY_KEYS,
    STAGE_TRIGGER_NAME,
    TEMPLATE_LR85_STAGE,
    TEMPLATE_PLAN59_DEMOTION,
    TEMPLATE_RETIRE_MAX_DEMOTIONS,
    TEMPLATE_RETIRE_WINDOW_DAYS,
    DemoteError,
    DemoteRefusal,
    DemotionAction,
    DemotionCause,
    DemotionDecision,
    DemotionEntry,
    DemotionFacts,
    DemotionPolicy,
    DemotionTrigger,
    StageDemotion,
    StageDemotionFacts,
    StageDemotionPolicy,
    StageTrigger,
    action_rank,
    demotion_decision,
    demotion_policies_from_values,
    evidence_rows_after,
    refusal_episode_landing,
    refused_landing,
    repromotion_allowed,
    retire_due,
    stage_demotion,
    stage_landing,
    strictest,
    strictest_rung,
    trigger_demotion_times,
)
from trader_domain.promo_stage import (
    DemotionOutcome,
    DemotionTarget,
    RungAction,
    Stage,
    demotion_target,
    rung_index,
)

SECOND: Final = 10**9
HOUR: Final = 3600 * SECOND
DAY: Final = 24 * HOUR
NOW: Final = 400 * DAY
POLICY: Final = DemotionPolicy(
    exec_incidents_window_days=30,
    exec_incidents_max=1,
    role_quorum_max_hours=72,
    dq_max_hours=12,
)
POLICY_FIELDS: Final = (
    "exec_incidents_window_days",
    "exec_incidents_max",
    "role_quorum_max_hours",
    "dq_max_hours",
)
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

# LR 8.5, written out by hand: the proposed defaults and actions (drawdown: reading 2).
STAGE_POLICY: Final = StageDemotionPolicy(
    drawdown_soft_fraction=Decimal("0.08"),
    drawdown_hard_fraction=Decimal("0.15"),
    drawdown_action=RungAction.ONE_RUNG,
    expectancy_action=RungAction.ONE_RUNG,
    exec_incidents_max=1,
    exec_incidents_window_days=30,
    exec_incidents_action=RungAction.ONE_RUNG,
    protection_failures_max=1,
    protection_failures_action=RungAction.PAPER,
    aal_max_hours=72,
    aal_action=RungAction.ONE_RUNG,
    dq_max_hours=12,
    dq_action=RungAction.ONE_RUNG,
    slip_error=Decimal("0.50"),
    slip_error_action=RungAction.ONE_RUNG,
)
STAGE_FIELDS: Final = (
    "drawdown_soft_fraction",
    "drawdown_hard_fraction",
    "drawdown_action",
    "expectancy_action",
    "exec_incidents_max",
    "exec_incidents_window_days",
    "exec_incidents_action",
    "protection_failures_max",
    "protection_failures_action",
    "aal_max_hours",
    "aal_action",
    "dq_max_hours",
    "dq_action",
    "slip_error",
    "slip_error_action",
)
ACTION_FIELDS: Final = (
    "drawdown_action",
    "expectancy_action",
    "exec_incidents_action",
    "protection_failures_action",
    "aal_action",
    "dq_action",
    "slip_error_action",
)
# The rows of LR 8.5 in their fixed order, with the field of their action (None: always PAPER).
STAGE_ROWS: Final[tuple[tuple[StageTrigger, str | None], ...]] = (
    (StageTrigger.DRAWDOWN_SOFT, "drawdown_action"),
    (StageTrigger.DRAWDOWN_HARD, None),
    (StageTrigger.EXPECTANCY, "expectancy_action"),
    (StageTrigger.EXEC_INCIDENTS, "exec_incidents_action"),
    (StageTrigger.PROTECTION_FAILURES, "protection_failures_action"),
    (StageTrigger.AAL, "aal_action"),
    (StageTrigger.DQ, "dq_action"),
    (StageTrigger.SLIP_ERROR, "slip_error_action"),
)
STAGE_QUIET: Final = StageDemotionFacts(
    drawdown_fraction=Decimal("0.01"),
    expectancy_cusum_alarm=False,
    exec_incident_times_ns=(),
    protection_failure_count=0,
    aal_below_full_since_ns=None,
    dq_failing_since_ns=None,
    real_fills_exist=False,
    slip_error=None,
    now_ns=NOW,
)
# The LR 8.5 facts, written out by hand: no family fact (reading 3, every row on every version),
# and the real-fills fact that makes a missing slippage error a refusal.
STAGE_FACT_FIELDS: Final = (
    "drawdown_fraction",
    "expectancy_cusum_alarm",
    "exec_incident_times_ns",
    "protection_failure_count",
    "aal_below_full_since_ns",
    "dq_failing_since_ns",
    "real_fills_exist",
    "slip_error",
    "now_ns",
)
# The facts that fire exactly one LR 8.5 row (the hard drawdown never fires without the soft one).
STAGE_ALONE: Final[tuple[tuple[StageTrigger, dict[str, Any], str], ...]] = (
    (StageTrigger.DRAWDOWN_SOFT, {"drawdown_fraction": Decimal("0.10")}, "drawdown_action"),
    (StageTrigger.EXPECTANCY, {"expectancy_cusum_alarm": True}, "expectancy_action"),
    (
        StageTrigger.EXEC_INCIDENTS,
        {"exec_incident_times_ns": (NOW - DAY,)},
        "exec_incidents_action",
    ),
    (
        StageTrigger.PROTECTION_FAILURES,
        {"protection_failure_count": 1},
        "protection_failures_action",
    ),
    (StageTrigger.AAL, {"aal_below_full_since_ns": NOW - 100 * HOUR}, "aal_action"),
    (StageTrigger.DQ, {"dq_failing_since_ns": NOW - 13 * HOUR}, "dq_action"),
    (
        StageTrigger.SLIP_ERROR,
        {"real_fills_exist": True, "slip_error": Decimal("0.60")},
        "slip_error_action",
    ),
)
ONE: Final = RungAction.ONE_RUNG
PAPER: Final = RungAction.PAPER
RUNG_RANK: Final[dict[RungAction | None, int]] = {None: 0, ONE: 1, PAPER: 2}
STEP: Final = Context(prec=34)
"""One step beyond a Decimal threshold: ``next_plus`` / ``next_minus`` at 34 digits."""
RUNGS: Final = (
    Stage.LAB,
    Stage.OBSERVE,
    Stage.PAPER,
    Stage.SHADOW,
    Stage.CONTROLLED_LIVE,
    Stage.FULL_LIVE,
)


def _facts(*chosen: int) -> DemotionFacts:
    changes: dict[str, Any] = {}
    for index in chosen:
        changes.update(ALONE[index][1])
    return replace(QUIET, **changes)


def _forced(record: Any, field: str, value: object) -> Any:
    """A copy of a valid policy with one field set AFTER construction (past its own check)."""
    copy = replace(record)
    object.__setattr__(copy, field, value)
    return copy


def _with(record: Any, **changes: Any) -> Any:
    return replace(record, **changes)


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


@pytest.mark.parametrize(("count", "fires"), [(1, False), (2, True), (3, True)])
def test_the_incident_count_fires_at_exactly_exec_incidents_max(count: int, fires: bool) -> None:
    """LR 8.5 ``exec_incidents.max``. Mutant: ``>=`` becomes ``>`` on the count (two of two goes
    RED), or ``exec_incidents_max`` ignored (any one incident fires: the one-of-two row goes RED).
    """
    policy = replace(POLICY, exec_incidents_max=2)
    times = tuple(NOW - (index + 1) * DAY for index in range(count))
    decision = demotion_decision(replace(QUIET, exec_incident_times_ns=times), policy)
    assert decision.fired == ((DemotionTrigger.EXECUTION_INCIDENT,) if fires else ())
    assert decision.action is (DemotionAction.THROTTLE if fires else DemotionAction.NONE)


def test_only_incidents_inside_the_window_are_counted_toward_the_max() -> None:
    """Mutant: every incident counted once any one lies in the window (the window test dropped)."""
    policy = replace(POLICY, exec_incidents_max=2)
    edge = NOW - 30 * DAY
    inside = replace(QUIET, exec_incident_times_ns=(edge, NOW - DAY))
    assert demotion_decision(inside, policy).fired == (DemotionTrigger.EXECUTION_INCIDENT,)
    one_out = replace(QUIET, exec_incident_times_ns=(edge - 1, NOW - DAY))
    assert demotion_decision(one_out, policy) == DemotionDecision(DemotionAction.NONE, ())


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
    """Mutant: a window read from the plan template instead of the policy record."""
    short = DemotionPolicy(
        exec_incidents_window_days=2,
        exec_incidents_max=1,
        role_quorum_max_hours=5,
        dq_max_hours=3,
    )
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


def test_the_templates_are_the_proposed_values() -> None:
    """Mutant: a template value changed (30 d, 1, 72 h, 12 h; 0.08, 0.15, the PAPER of a
    protection failure, 0.50; 3 in 90 days).
    """
    assert TEMPLATE_PLAN59_DEMOTION == POLICY
    assert TEMPLATE_LR85_STAGE == STAGE_POLICY
    assert (TEMPLATE_RETIRE_MAX_DEMOTIONS, TEMPLATE_RETIRE_WINDOW_DAYS) == (3, 90)


@pytest.mark.parametrize("record", [DemotionPolicy, StageDemotionPolicy])
def test_every_policy_field_defaults_to_the_missing_key(record: Any) -> None:
    """Mutant: a silent default restored on a policy field (the r1c 30 d, 72 h or 12 h)."""
    assert [field.default for field in fields(record)] == [None] * len(fields(record))


@pytest.mark.parametrize(
    ("record", "first"),
    [
        (DemotionPolicy, "exec_incidents_window_days"),
        (StageDemotionPolicy, "drawdown_soft_fraction"),
    ],
)
def test_an_empty_policy_refuses_and_never_decides_on_a_default(record: Any, first: str) -> None:
    """Plan section 8 (fail closed). Mutant: ``__post_init__`` removed, so ``DemotionPolicy()``
    builds a record of missing keys without a refusal, or the refusal names another field.
    """
    with pytest.raises(DemoteError) as caught:
        record()
    assert caught.value.code is DemoteRefusal.POLICY_INCOMPLETE
    assert caught.value.field == first
    assert str(caught.value) == f"SYS.POLICY_INCOMPLETE: {first}"


@pytest.mark.parametrize("field", POLICY_FIELDS)
@pytest.mark.parametrize("bad", [None, 0, -1, True, "30", 30.0])
def test_a_missing_policy_value_refuses_at_construction(field: str, bad: object) -> None:
    """Mutant: a missing value takes its template value, or a ``bool``/``float`` is accepted."""
    with pytest.raises(DemoteError) as caught:
        _with(POLICY, **{field: bad})
    assert caught.value.code is DemoteRefusal.POLICY_INCOMPLETE
    assert caught.value.code.value == "SYS.POLICY_INCOMPLETE"
    assert caught.value.field == field
    assert str(caught.value) == f"SYS.POLICY_INCOMPLETE: {field}"


@pytest.mark.parametrize("field", POLICY_FIELDS)
@pytest.mark.parametrize("bad", [None, 0, True])
def test_a_policy_changed_after_construction_refuses_even_when_nothing_fired(
    field: str, bad: object
) -> None:
    """Mutant: ``demotion_decision`` trusts the construction check and stops reading the policy,
    or reads a key only when its trigger fired.
    """
    policy = _forced(POLICY, field, bad)
    for facts in (QUIET, _facts(0)):
        with pytest.raises(DemoteError) as caught:
            demotion_decision(facts, policy)
        assert (caught.value.code, caught.value.field) == (DemoteRefusal.POLICY_INCOMPLETE, field)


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
        (
            {"role_quorum_lost_since_ns": True, "is_brain_plan_family": False},
            "role_quorum_lost_since_ns",
        ),
        (
            {"role_quorum_lost_since_ns": -1, "is_brain_plan_family": False},
            "role_quorum_lost_since_ns",
        ),
        (
            {"role_quorum_lost_since_ns": "x", "is_brain_plan_family": False},
            "role_quorum_lost_since_ns",
        ),
        ({"dq_failing_since_ns": -5}, "dq_failing_since_ns"),
    ],
)
def test_a_malformed_fact_is_refused(change: dict[str, Any], field: str) -> None:
    """Mutant: the exact-type check dropped (a truthy 1 then fires, a -1 time reads as old), or
    the quorum time checked only behind the ``is_brain_plan_family`` short-circuit (the r1c gap:
    a malformed time of a family without brain plans then passed silently).

    The facts are built before the ``pytest.raises`` block, so only ``demotion_decision`` can
    raise inside it.
    """
    facts = replace(QUIET, **change)
    with pytest.raises(DemoteError) as caught:
        demotion_decision(facts, POLICY)
    assert (caught.value.code, caught.value.field) == (DemoteRefusal.VALUE_INVALID, field)


def test_retirement_needs_three_demotions_in_ninety_days() -> None:
    """Mutant: ``>=`` becomes ``>`` (3 in the window goes RED)."""
    assert retire_due((), NOW, 3, 90) is False
    assert retire_due((NOW - 20 * DAY, NOW - DAY), NOW, 3, 90) is False
    assert retire_due((NOW - 40 * DAY, NOW - 20 * DAY, NOW - DAY), NOW, 3, 90) is True
    assert retire_due((NOW - 80 * DAY, NOW - 40 * DAY, NOW - 20 * DAY, NOW), NOW, 3, 90) is True


def test_three_demotions_spread_over_ninety_one_days_do_not_retire() -> None:
    """Mutant: the window test removed (every past demotion counted), or ``<=`` becomes ``<``."""
    assert retire_due((NOW - 91 * DAY, NOW - 45 * DAY, NOW), NOW, 3, 90) is False
    assert retire_due((NOW - 90 * DAY - 1, NOW - 45 * DAY, NOW), NOW, 3, 90) is False
    assert retire_due((NOW - 90 * DAY, NOW - 45 * DAY, NOW), NOW, 3, 90) is True
    assert retire_due((NOW - 300 * DAY, NOW - 200 * DAY, NOW - 100 * DAY), NOW, 3, 90) is False


def test_retirement_reads_its_two_keys() -> None:
    """Mutant: a key ignored in favour of the template value (3 or 90)."""
    times = (NOW - 5 * DAY, NOW - DAY)
    assert retire_due(times, NOW, max_demotions=2, window_days=90) is True
    assert retire_due(times, NOW, max_demotions=2, window_days=4) is False
    assert retire_due(times, NOW, max_demotions=1, window_days=1) is True


def test_retirement_has_no_default_keys() -> None:
    """Plan section 8. Mutant: the r1c parameter defaults (3, 90) restored on ``retire_due``."""
    parameters = inspect.signature(retire_due).parameters
    assert parameters["max_demotions"].default is inspect.Parameter.empty
    assert parameters["window_days"].default is inspect.Parameter.empty
    with pytest.raises(TypeError):
        retire_due((), NOW)  # type: ignore[call-arg]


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
        retire_due(times, NOW, 3, 90)
    assert (caught.value.code, caught.value.field) == (code, "demotion_times_ns")


@pytest.mark.parametrize(
    ("arguments", "field"),
    [
        ({"max_demotions": None, "window_days": 90}, "max_demotions"),
        ({"max_demotions": 0, "window_days": 90}, "max_demotions"),
        ({"max_demotions": 3, "window_days": None}, "window_days"),
        ({"max_demotions": 3, "window_days": 0}, "window_days"),
        ({"max_demotions": 3, "window_days": True}, "window_days"),
    ],
)
def test_retirement_without_a_policy_value_is_policy_incomplete(
    arguments: dict[str, Any], field: str
) -> None:
    """Mutant: ``None`` replaced by the template value 3 or 90."""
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


def test_a_future_time_fires_both_tables_but_retirement_and_cooldown_refuse_it() -> None:
    """The documented clock asymmetry, on one future time. Mutant: ``retire_due`` or
    ``repromotion_allowed`` reads the future time as 'just now' instead of refusing, or a table
    drops its strict side.
    """
    future = NOW + SECOND
    decision = demotion_decision(replace(QUIET, exec_incident_times_ns=(future,)), POLICY)
    assert decision == DemotionDecision(
        DemotionAction.THROTTLE, (DemotionTrigger.EXECUTION_INCIDENT,)
    )
    rung = stage_demotion(replace(STAGE_QUIET, exec_incident_times_ns=(future,)), STAGE_POLICY)
    assert rung == StageDemotion(ONE, ((StageTrigger.EXEC_INCIDENTS, ONE),))
    with pytest.raises(DemoteError) as retired:
        retire_due((future,), NOW, 1, 90)
    assert retired.value.code is DemoteRefusal.TIME_IN_FUTURE
    with pytest.raises(DemoteError) as cooled:
        repromotion_allowed(NOW, future, 0)
    assert cooled.value.code is DemoteRefusal.TIME_IN_FUTURE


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


# ---- The LR 8.5 stage table -------------------------------------------------------------------


def test_the_stage_rows_and_keys_have_the_register_spelling() -> None:
    """Mutant: a key misspelt (``exec_incident.max``), a field renamed (the r1c
    ``exec_incident_window_days`` back on ``DemotionPolicy``), or a row reordered.

    The seven action keys are those of the LR-32 register (``_DEMOTE_TRIGGERS`` of
    ``trader_domain.promo_pin``, spelt here by hand because that module is on another branch).
    """
    assert [trigger.value for trigger in StageTrigger] == [
        "DRAWDOWN_SOFT",
        "DRAWDOWN_HARD",
        "EXPECTANCY",
        "EXEC_INCIDENTS",
        "PROTECTION_FAILURES",
        "AAL",
        "DQ",
        "SLIP_ERROR",
    ]
    assert [STAGE_TRIGGER_NAME[trigger] for trigger in StageTrigger] == [
        "drawdown",
        "drawdown",
        "expectancy",
        "exec_incidents",
        "protection_failures",
        "aal",
        "dq",
        "slip_error",
    ]
    assert tuple(field.name for field in fields(StageDemotionPolicy)) == STAGE_FIELDS
    assert dict(STAGE_POLICY_KEYS) == {
        "drawdown_soft_fraction": "promo.demote.drawdown.soft_fraction",
        "drawdown_hard_fraction": "promo.demote.drawdown.hard_fraction",
        "drawdown_action": "promo.demote.drawdown.action",
        "expectancy_action": "promo.demote.expectancy.action",
        "exec_incidents_max": "promo.demote.exec_incidents.max",
        "exec_incidents_window_days": "promo.demote.exec_incidents.window_days",
        "exec_incidents_action": "promo.demote.exec_incidents.action",
        "protection_failures_max": "promo.demote.protection_failures.max",
        "protection_failures_action": "promo.demote.protection_failures.action",
        "aal_max_hours": "promo.demote.aal.max_hours",
        "aal_action": "promo.demote.aal.action",
        "dq_max_hours": "promo.demote.dq.max_hours",
        "dq_action": "promo.demote.dq.action",
        "slip_error": "promo.demote.slip_error",
        "slip_error_action": "promo.demote.slip_error.action",
    }
    action_keys = [STAGE_POLICY_KEYS[field] for field in ACTION_FIELDS]
    assert action_keys == [
        f"promo.demote.{trigger}.action"
        for trigger in (
            "drawdown",
            "expectancy",
            "exec_incidents",
            "protection_failures",
            "aal",
            "dq",
            "slip_error",
        )
    ]
    assert tuple(field.name for field in fields(DemotionPolicy)) == POLICY_FIELDS
    assert dict(DEMOTION_POLICY_KEYS) == {
        "exec_incidents_window_days": "promo.demote.exec_incidents.window_days",
        "exec_incidents_max": "promo.demote.exec_incidents.max",
        "role_quorum_max_hours": "promo.demote.aal.max_hours",
        "dq_max_hours": "promo.demote.dq.max_hours",
    }
    shared = ("exec_incidents_window_days", "exec_incidents_max", "dq_max_hours")
    assert [DEMOTION_POLICY_KEYS[field] for field in shared] == [
        STAGE_POLICY_KEYS[field] for field in shared
    ]


def test_paper_is_stricter_than_one_rung() -> None:
    """Mutant: the rung ranks reversed, or ``strictest_rung`` keeps the first (or last) action."""
    assert strictest_rung([]) is None
    assert strictest_rung([ONE]) is ONE
    assert strictest_rung([ONE, ONE]) is ONE
    assert strictest_rung([ONE, PAPER]) is PAPER
    assert strictest_rung([PAPER, ONE]) is PAPER
    assert strictest_rung([ONE, PAPER, ONE]) is PAPER


def test_nothing_fired_has_no_rung_action() -> None:
    """Mutant: the result starts from ONE_RUNG instead of no action."""
    assert stage_demotion(STAGE_QUIET, STAGE_POLICY) == StageDemotion(None, ())


@pytest.mark.parametrize("action", [ONE, PAPER])
@pytest.mark.parametrize(
    "index", range(len(STAGE_ALONE)), ids=[row[0].value for row in STAGE_ALONE]
)
def test_each_stage_trigger_alone_takes_its_own_action_key(index: int, action: RungAction) -> None:
    """Mutant: a row reads another row's action key or a fixed action (one of the two action
    values then goes RED), or a row stops firing.
    """
    trigger, change, key_field = STAGE_ALONE[index]
    policy = _with(STAGE_POLICY, **{key_field: action})
    result = stage_demotion(replace(STAGE_QUIET, **change), policy)
    assert result == StageDemotion(action, ((trigger, action),))


def test_every_row_reads_its_own_key_when_all_fire() -> None:
    """Mutant: two action keys swapped (``aal`` reading ``dq_action``, ...)."""
    every = replace(
        STAGE_QUIET,
        drawdown_fraction=Decimal("0.20"),
        expectancy_cusum_alarm=True,
        exec_incident_times_ns=(NOW - DAY,),
        protection_failure_count=1,
        aal_below_full_since_ns=NOW - 100 * HOUR,
        dq_failing_since_ns=NOW - 13 * HOUR,
        real_fills_exist=True,
        slip_error=Decimal("0.60"),
    )
    for paper_field in ACTION_FIELDS:
        actions: dict[str, Any] = dict.fromkeys(ACTION_FIELDS, ONE)
        actions[paper_field] = PAPER
        result = stage_demotion(every, _with(STAGE_POLICY, **actions))
        expected = tuple(
            (trigger, PAPER if field in (None, paper_field) else ONE)
            for trigger, field in STAGE_ROWS
        )
        assert result == StageDemotion(PAPER, expected)


def test_the_hard_drawdown_takes_paper_whatever_the_drawdown_action() -> None:
    """Reading 2 ("one rung; PAPER"). Mutant: the hard row takes ``drawdown_action`` (ONE_RUNG)
    or is not a row at all (the result is then ONE_RUNG).
    """
    deep = replace(STAGE_QUIET, drawdown_fraction=Decimal("0.20"))
    assert stage_demotion(deep, STAGE_POLICY) == StageDemotion(
        PAPER, ((StageTrigger.DRAWDOWN_SOFT, ONE), (StageTrigger.DRAWDOWN_HARD, PAPER))
    )
    paper_policy = _with(STAGE_POLICY, drawdown_action=PAPER)
    assert stage_demotion(deep, paper_policy) == StageDemotion(
        PAPER, ((StageTrigger.DRAWDOWN_SOFT, PAPER), (StageTrigger.DRAWDOWN_HARD, PAPER))
    )


def test_a_hard_fraction_below_the_soft_fraction_is_refused() -> None:
    """Reading 2. Mutant: the ``hard < soft`` check removed (swapped thresholds are accepted), or
    it refuses equal fractions too (the equal-fractions row goes RED).
    """
    with pytest.raises(DemoteError) as caught:
        _with(
            STAGE_POLICY,
            drawdown_soft_fraction=Decimal("0.15"),
            drawdown_hard_fraction=Decimal("0.08"),
        )
    assert caught.value.code is DemoteRefusal.POLICY_INCOMPLETE
    assert caught.value.field == "drawdown_hard_fraction"
    equal = _with(STAGE_POLICY, drawdown_hard_fraction=Decimal("0.08"))
    at_both = replace(STAGE_QUIET, drawdown_fraction=Decimal("0.08"))
    assert stage_demotion(at_both, equal).fired == (
        (StageTrigger.DRAWDOWN_SOFT, ONE),
        (StageTrigger.DRAWDOWN_HARD, PAPER),
    )


# Boundaries under a policy whose numbers all differ from the LR 8.5 template, so a threshold
# hard-coded to its template value goes RED as well.
OTHER_SOFT: Final = Decimal("0.05")
OTHER_HARD: Final = Decimal("0.30")
OTHER_SLIP: Final = Decimal("0.25")
OTHER_STAGE: Final = replace(
    STAGE_POLICY,
    drawdown_soft_fraction=OTHER_SOFT,
    drawdown_hard_fraction=OTHER_HARD,
    exec_incidents_max=2,
    exec_incidents_window_days=2,
    protection_failures_max=2,
    aal_max_hours=5,
    dq_max_hours=3,
    slip_error=OTHER_SLIP,
)
_SOFT_ROW: Final = (StageTrigger.DRAWDOWN_SOFT, ONE)
_HARD_ROW: Final = (StageTrigger.DRAWDOWN_HARD, PAPER)
_EXEC_ROW: Final = (StageTrigger.EXEC_INCIDENTS, ONE)
_PROTECTION_ROW: Final = (StageTrigger.PROTECTION_FAILURES, PAPER)
_AAL_ROW: Final = (StageTrigger.AAL, ONE)
_DQ_ROW: Final = (StageTrigger.DQ, ONE)
_SLIP_ROW: Final = (StageTrigger.SLIP_ERROR, ONE)
BOUNDARIES: Final[tuple[tuple[str, dict[str, Any], tuple[Any, ...]], ...]] = (
    ("soft-short", {"drawdown_fraction": OTHER_SOFT.next_minus(STEP)}, ()),
    ("soft-at", {"drawdown_fraction": OTHER_SOFT}, (_SOFT_ROW,)),
    ("soft-beyond", {"drawdown_fraction": OTHER_SOFT.next_plus(STEP)}, (_SOFT_ROW,)),
    ("hard-short", {"drawdown_fraction": OTHER_HARD.next_minus(STEP)}, (_SOFT_ROW,)),
    ("hard-at", {"drawdown_fraction": OTHER_HARD}, (_SOFT_ROW, _HARD_ROW)),
    ("hard-beyond", {"drawdown_fraction": OTHER_HARD.next_plus(STEP)}, (_SOFT_ROW, _HARD_ROW)),
    ("incidents-short", {"exec_incident_times_ns": (NOW - HOUR,)}, ()),
    ("incidents-at", {"exec_incident_times_ns": (NOW - HOUR, NOW - DAY)}, (_EXEC_ROW,)),
    (
        "incidents-beyond",
        {"exec_incident_times_ns": (NOW - HOUR, NOW - DAY, NOW - 2 * HOUR)},
        (_EXEC_ROW,),
    ),
    ("window-at", {"exec_incident_times_ns": (NOW - 2 * DAY, NOW - DAY)}, (_EXEC_ROW,)),
    ("window-beyond", {"exec_incident_times_ns": (NOW - 2 * DAY - 1, NOW - DAY)}, ()),
    ("protection-short", {"protection_failure_count": 1}, ()),
    ("protection-at", {"protection_failure_count": 2}, (_PROTECTION_ROW,)),
    ("protection-beyond", {"protection_failure_count": 3}, (_PROTECTION_ROW,)),
    ("aal-short", {"aal_below_full_since_ns": NOW - 5 * HOUR + 1}, ()),
    ("aal-at", {"aal_below_full_since_ns": NOW - 5 * HOUR}, (_AAL_ROW,)),
    ("aal-beyond", {"aal_below_full_since_ns": NOW - 5 * HOUR - 1}, (_AAL_ROW,)),
    ("dq-short", {"dq_failing_since_ns": NOW - 3 * HOUR + 1}, ()),
    ("dq-at", {"dq_failing_since_ns": NOW - 3 * HOUR}, (_DQ_ROW,)),
    ("dq-beyond", {"dq_failing_since_ns": NOW - 3 * HOUR - 1}, (_DQ_ROW,)),
    (
        "slip-short",
        {"real_fills_exist": True, "slip_error": OTHER_SLIP.next_minus(STEP)},
        (),
    ),
    ("slip-at", {"real_fills_exist": True, "slip_error": OTHER_SLIP}, (_SLIP_ROW,)),
    (
        "slip-beyond",
        {"real_fills_exist": True, "slip_error": OTHER_SLIP.next_plus(STEP)},
        (_SLIP_ROW,),
    ),
    ("slip-none-without-real-fills", {"real_fills_exist": False, "slip_error": None}, ()),
)


@pytest.mark.parametrize(
    ("change", "fired"),
    [(change, fired) for _, change, fired in BOUNDARIES],
    ids=[name for name, _, _ in BOUNDARIES],
)
def test_every_stage_threshold_fires_exactly_at_its_value(
    change: dict[str, Any], fired: tuple[Any, ...]
) -> None:
    """Mutant: ``>=`` becomes ``>`` on any threshold or count (its ``-at`` row goes RED), ``<=``
    becomes ``<`` on the incident window (``window-at`` goes RED), a threshold hard-coded to its
    LR 8.5 template value, or the ``None`` slippage error without real fills read as a value.
    """
    result = stage_demotion(replace(STAGE_QUIET, **change), OTHER_STAGE)
    assert result.fired == fired
    actions = [action for _, action in fired]
    assert result.action is (PAPER if PAPER in actions else (ONE if actions else None))


@pytest.mark.parametrize(
    ("change", "row"),
    [
        ({"exec_incident_times_ns": (NOW + 1,)}, (StageTrigger.EXEC_INCIDENTS, ONE)),
        ({"aal_below_full_since_ns": NOW + 1}, (StageTrigger.AAL, ONE)),
        ({"dq_failing_since_ns": NOW + 1}, (StageTrigger.DQ, ONE)),
    ],
)
def test_a_stage_time_after_now_takes_the_strict_side(
    change: dict[str, Any], row: tuple[StageTrigger, RungAction]
) -> None:
    """Mutant: the ``> now_ns`` clause removed from the stage table (a negative age reads short)."""
    assert stage_demotion(replace(STAGE_QUIET, **change), STAGE_POLICY) == StageDemotion(
        row[1], (row,)
    )


@pytest.mark.parametrize("action", [ONE, PAPER])
def test_a_family_without_brain_plans_still_fires_the_aal_row(action: RungAction) -> None:
    """Reading 3: LR 8.5 gives the AAL row no scope, plan 5.9 keeps its brain-plan scope.

    One lineage that is no brain plan family, below AI_FULL (its role quorum lost) for 1000 h:
    plan 5.9 fires no ROLE_QUORUM_LOST, and LR 8.5 fires AAL with ``aal_action``. Mutant
    'brain-only condition re-added': a family fact put back on ``StageDemotionFacts`` to gate the
    AAL row (the exact fact list goes RED), or plan 5.9's own scope dropped (its decision then
    fires ROLE_QUORUM_LOST).
    """
    lost = NOW - 1000 * HOUR
    other_family = replace(QUIET, role_quorum_lost_since_ns=lost, is_brain_plan_family=False)
    assert demotion_decision(other_family, POLICY) == DemotionDecision(DemotionAction.NONE, ())
    assert tuple(field.name for field in fields(StageDemotionFacts)) == STAGE_FACT_FIELDS
    facts = replace(STAGE_QUIET, aal_below_full_since_ns=lost)
    policy = _with(STAGE_POLICY, aal_action=action)
    assert stage_demotion(facts, policy) == StageDemotion(action, ((StageTrigger.AAL, action),))


@pytest.mark.parametrize("field", STAGE_FIELDS)
def test_each_missing_stage_key_is_policy_incomplete_naming_it(field: str) -> None:
    """Mutant: a missing key takes its template value, or the refusal names another field."""
    with pytest.raises(DemoteError) as caught:
        _with(STAGE_POLICY, **{field: None})
    assert caught.value.code is DemoteRefusal.POLICY_INCOMPLETE
    assert caught.value.field == field
    assert str(caught.value) == f"SYS.POLICY_INCOMPLETE: {field}"


_FRACTION_BAD: Final = (
    Decimal(0),
    Decimal("-0.01"),
    Decimal("1.0001"),
    Decimal("NaN"),
    Decimal("Infinity"),
    0.08,
    "0.08",
    1,
)
_COUNT_BAD: Final = (0, -1, True, 1.0, "1", Decimal(1))
_ACTION_BAD: Final = ("one_rung", "Paper", "PAPER ", "OFF", "THROTTLE", "", 1, DemotionAction.OFF)
_SLIP_BAD: Final = (Decimal(0), Decimal("-0.5"), Decimal("NaN"), Decimal("-Infinity"), 0.5, "0.50")
INVALID_STAGE_VALUES: Final = (
    *(("drawdown_soft_fraction", bad) for bad in _FRACTION_BAD),
    *(("drawdown_hard_fraction", bad) for bad in _FRACTION_BAD),
    *(
        (field, bad)
        for field in (
            "exec_incidents_max",
            "exec_incidents_window_days",
            "protection_failures_max",
            "aal_max_hours",
            "dq_max_hours",
        )
        for bad in _COUNT_BAD
    ),
    *((field, bad) for field in ACTION_FIELDS for bad in _ACTION_BAD),
    *(("slip_error", bad) for bad in _SLIP_BAD),
)


@pytest.mark.parametrize(("field", "bad"), INVALID_STAGE_VALUES)
def test_an_invalid_stage_key_is_policy_incomplete_naming_it(field: str, bad: object) -> None:
    """Mutant: a domain check dropped (a fraction of 0 or above 1, a NaN, a float, a ``bool``
    count, a case-folded or plan 5.9 action such as ``OFF`` accepted).
    """
    with pytest.raises(DemoteError) as caught:
        _with(STAGE_POLICY, **{field: bad})
    assert (caught.value.code, caught.value.field) == (DemoteRefusal.POLICY_INCOMPLETE, field)


TINY: Final = Decimal("1E-34")
"""The smallest positive value at the 34 digits of ``STEP``."""


def test_a_drawdown_fraction_of_one_is_accepted_at_the_bound() -> None:
    """Accept row at the upper bound of a fraction. Mutant: ``<= _ONE`` changed to ``< _ONE`` in
    ``_policy_fraction`` (the record then refuses a fraction of exactly 1).
    """
    whole = _with(
        STAGE_POLICY, drawdown_soft_fraction=Decimal(1), drawdown_hard_fraction=Decimal(1)
    )
    assert (whole.drawdown_soft_fraction, whole.drawdown_hard_fraction) == (Decimal(1), Decimal(1))
    at_one = replace(STAGE_QUIET, drawdown_fraction=Decimal(1))
    assert stage_demotion(at_one, whole).fired == (_SOFT_ROW, _HARD_ROW)
    short = replace(STAGE_QUIET, drawdown_fraction=Decimal(1).next_minus(STEP))
    assert stage_demotion(short, whole).fired == ()


def test_the_smallest_positive_fraction_and_slip_error_are_accepted() -> None:
    """Accept row at the lower bound. Mutant: a floor above 0 in ``_policy_fraction`` or
    ``_policy_positive`` (for example ``value <= _ZERO`` changed to ``value < Decimal('1E-4')``),
    or a rounding to fixed places before the check (1E-34 then reads as 0 and is refused).
    """
    tiny = _with(
        STAGE_POLICY, drawdown_soft_fraction=TINY, drawdown_hard_fraction=TINY, slip_error=TINY
    )
    assert (tiny.drawdown_soft_fraction, tiny.drawdown_hard_fraction, tiny.slip_error) == (
        TINY,
        TINY,
        TINY,
    )
    reached = replace(STAGE_QUIET, drawdown_fraction=TINY, real_fills_exist=True, slip_error=TINY)
    assert stage_demotion(reached, tiny).fired == (_SOFT_ROW, _HARD_ROW, _SLIP_ROW)
    zero = replace(
        STAGE_QUIET, drawdown_fraction=Decimal(0), real_fills_exist=True, slip_error=Decimal(0)
    )
    assert stage_demotion(zero, tiny).fired == ()


def test_counts_hours_and_windows_of_one_are_accepted() -> None:
    """Accept row at the lower bound of every whole-number key. Mutant: the minimum 1 raised to
    2 (``value < minimum`` changed to ``value <= minimum`` in ``_policy_int``).
    """
    ones = _with(
        STAGE_POLICY,
        exec_incidents_max=1,
        exec_incidents_window_days=1,
        protection_failures_max=1,
        aal_max_hours=1,
        dq_max_hours=1,
    )
    at = replace(
        STAGE_QUIET,
        exec_incident_times_ns=(NOW - DAY,),
        protection_failure_count=1,
        aal_below_full_since_ns=NOW - HOUR,
        dq_failing_since_ns=NOW - HOUR,
    )
    assert stage_demotion(at, ones).fired == (_EXEC_ROW, _PROTECTION_ROW, _AAL_ROW, _DQ_ROW)
    short = replace(
        STAGE_QUIET,
        exec_incident_times_ns=(NOW - DAY - 1,),
        aal_below_full_since_ns=NOW - HOUR + 1,
        dq_failing_since_ns=NOW - HOUR + 1,
    )
    assert stage_demotion(short, ones).fired == ()
    plan = DemotionPolicy(
        exec_incidents_window_days=1,
        exec_incidents_max=1,
        role_quorum_max_hours=1,
        dq_max_hours=1,
    )
    quorum = replace(
        QUIET,
        exec_incident_times_ns=(NOW - DAY,),
        role_quorum_lost_since_ns=NOW - HOUR,
        dq_failing_since_ns=NOW - HOUR,
    )
    assert demotion_decision(quorum, plan).fired == (
        DemotionTrigger.EXECUTION_INCIDENT,
        DemotionTrigger.ROLE_QUORUM_LOST,
        DemotionTrigger.DATA_QUALITY_FAILURE,
    )


def test_a_drawdown_fact_above_one_is_accepted_and_fires() -> None:
    """A loss beyond the book's peak equity still demotes. Mutant: an upper bound of 1 added to
    the drawdown fact (``_decimal_fact`` refusing 1.5 would block the demotion).
    """
    beyond = replace(STAGE_QUIET, drawdown_fraction=Decimal("1.5"))
    assert stage_demotion(beyond, STAGE_POLICY) == StageDemotion(PAPER, (_SOFT_ROW, _HARD_ROW))


def test_an_action_given_as_its_exact_text_is_read_as_the_rung_action() -> None:
    """Mutant: the text spelling passed on as a bare ``str`` (``demotion_target`` would still
    accept it, but the result would no longer be a ``RungAction``).
    """
    policy = _with(STAGE_POLICY, dq_action="PAPER")
    result = stage_demotion(replace(STAGE_QUIET, dq_failing_since_ns=NOW - 13 * HOUR), policy)
    assert result.action is PAPER
    assert result.fired == ((StageTrigger.DQ, PAPER),)
    assert type(result.fired[0][1]) is RungAction


@pytest.mark.parametrize("field", STAGE_FIELDS)
def test_a_stage_policy_changed_after_construction_refuses_even_when_nothing_fired(
    field: str,
) -> None:
    """Mutant: ``stage_demotion`` trusts the construction check and stops reading the policy, or
    reads a key only when its row fired.
    """
    policy = _forced(STAGE_POLICY, field, None)
    with pytest.raises(DemoteError) as caught:
        stage_demotion(STAGE_QUIET, policy)
    assert (caught.value.code, caught.value.field) == (DemoteRefusal.POLICY_INCOMPLETE, field)


@pytest.mark.parametrize(
    ("change", "field"),
    [
        ({"drawdown_fraction": 0.1}, "drawdown_fraction"),
        ({"drawdown_fraction": Decimal("-0.01")}, "drawdown_fraction"),
        ({"drawdown_fraction": Decimal("NaN")}, "drawdown_fraction"),
        ({"drawdown_fraction": None}, "drawdown_fraction"),
        ({"expectancy_cusum_alarm": 1}, "expectancy_cusum_alarm"),
        ({"expectancy_cusum_alarm": None}, "expectancy_cusum_alarm"),
        ({"exec_incident_times_ns": [NOW]}, "exec_incident_times_ns"),
        ({"exec_incident_times_ns": (NOW - DAY, -1)}, "exec_incident_times_ns"),
        ({"exec_incident_times_ns": (True,)}, "exec_incident_times_ns"),
        ({"protection_failure_count": -1}, "protection_failure_count"),
        ({"protection_failure_count": True}, "protection_failure_count"),
        ({"protection_failure_count": None}, "protection_failure_count"),
        ({"aal_below_full_since_ns": True}, "aal_below_full_since_ns"),
        ({"aal_below_full_since_ns": -1}, "aal_below_full_since_ns"),
        ({"dq_failing_since_ns": -5}, "dq_failing_since_ns"),
        ({"real_fills_exist": True, "slip_error": 0.5}, "slip_error"),
        ({"real_fills_exist": True, "slip_error": Decimal("-0.1")}, "slip_error"),
        ({"real_fills_exist": True, "slip_error": Decimal("Infinity")}, "slip_error"),
        ({"now_ns": -1}, "now_ns"),
        ({"now_ns": True}, "now_ns"),
    ],
)
def test_a_malformed_stage_fact_is_refused(change: dict[str, Any], field: str) -> None:
    """Mutant: an exact-type or range check dropped (a float drawdown, a truthy 1, a negative
    count, or a ``True`` or negative AAL time read as long ago: the AAL row then fires on it).

    The facts are built before the ``pytest.raises`` block, so only ``stage_demotion`` can raise
    inside it.
    """
    facts = replace(STAGE_QUIET, **change)
    with pytest.raises(DemoteError) as caught:
        stage_demotion(facts, STAGE_POLICY)
    assert (caught.value.code, caught.value.field) == (DemoteRefusal.VALUE_INVALID, field)


# The slippage error against the real-fills fact (review p16 r3 MINOR): (id, facts, field, mutant).
REAL_FILL_REFUSALS: Final[tuple[tuple[str, dict[str, Any], str, str], ...]] = (
    (
        "missing-with-real-fills",
        {"real_fills_exist": True, "slip_error": None},
        "slip_error",
        "real_fills_exist ignored: a missing measurement read as 'no fills' (the r3b fail-open)",
    ),
    (
        "given-without-real-fills",
        {"real_fills_exist": False, "slip_error": Decimal("0.60")},
        "slip_error",
        "a slippage error accepted without real fills (a modelled fill compared as a real one)",
    ),
    (
        "zero-without-real-fills",
        {"real_fills_exist": False, "slip_error": Decimal(0)},
        "slip_error",
        "the no-real-fills refusal applied only to an error that would fire",
    ),
    (
        "fills-flag-int",
        {"real_fills_exist": 1, "slip_error": None},
        "real_fills_exist",
        "the exact bool check of real_fills_exist dropped (a truthy 1 read as True)",
    ),
    (
        "fills-flag-none",
        {"real_fills_exist": None, "slip_error": None},
        "real_fills_exist",
        "the exact bool check of real_fills_exist dropped (a missing fact read as False)",
    ),
)


@pytest.mark.parametrize(
    ("change", "field", "mutant"),
    [row[1:] for row in REAL_FILL_REFUSALS],
    ids=[row[0] for row in REAL_FILL_REFUSALS],
)
def test_the_slip_error_must_match_the_real_fills_fact(
    change: dict[str, Any], field: str, mutant: str
) -> None:
    """Each row is refused with VALUE_INVALID naming its field; its mutant is in the row."""
    facts = replace(STAGE_QUIET, **change)
    with pytest.raises(DemoteError) as caught:
        stage_demotion(facts, STAGE_POLICY)
    assert (caught.value.code, caught.value.field) == (DemoteRefusal.VALUE_INVALID, field), mutant


def _stage_facts(level: int, flags: list[bool]) -> StageDemotionFacts:
    """Facts under ``STAGE_POLICY``: drawdown level 0 (none), 1 (soft) or 2 (soft and hard), then
    one flag per row from EXPECTANCY to SLIP_ERROR (True: the row fires).
    """
    expectancy, incident, protection, aal, dq, slip = flags
    return replace(
        STAGE_QUIET,
        drawdown_fraction=(Decimal("0.01"), Decimal("0.10"), Decimal("0.20"))[level],
        expectancy_cusum_alarm=expectancy,
        exec_incident_times_ns=(NOW - DAY,) if incident else (NOW - 31 * DAY,),
        protection_failure_count=1 if protection else 0,
        aal_below_full_since_ns=NOW - 100 * HOUR if aal else NOW - HOUR,
        dq_failing_since_ns=NOW - 13 * HOUR if dq else None,
        real_fills_exist=True,
        slip_error=Decimal("0.60") if slip else Decimal("0.10"),
    )


@given(
    level=st.sampled_from((0, 1, 2)),
    flags=st.lists(st.booleans(), min_size=6, max_size=6),
    chosen=st.lists(st.sampled_from((ONE, PAPER)), min_size=7, max_size=7),
)
def test_the_strictest_rung_action_wins_and_every_fired_row_is_listed(
    level: int, flags: list[bool], chosen: list[RungAction]
) -> None:
    """Property. Mutant: ``strictest_rung`` keeps the first or the last action (a PAPER then
    loses to a later ONE_RUNG), ``fired`` drops a row or follows another order, or a fired row
    lowers the action of the rows without it.
    """
    policy = _with(STAGE_POLICY, **dict(zip(ACTION_FIELDS, chosen, strict=True)))
    by_field = dict(zip(ACTION_FIELDS, chosen, strict=True))
    on = (level >= 1, level >= 2, *flags)
    expected = tuple(
        (trigger, PAPER if field is None else by_field[field])
        for (trigger, field), fires in zip(STAGE_ROWS, on, strict=True)
        if fires
    )
    result = stage_demotion(_stage_facts(level, flags), policy)
    assert result.fired == expected
    actions = [action for _, action in expected]
    if not actions:
        assert result.action is None
    elif PAPER in actions:
        assert result.action is PAPER
    else:
        assert result.action is ONE
    for position, fires in enumerate(flags):
        if fires:
            fewer = [*flags[:position], False, *flags[position + 1 :]]
            smaller = stage_demotion(_stage_facts(level, fewer), policy)
            assert RUNG_RANK[smaller.action] <= RUNG_RANK[result.action]


# ---- The landing rung (rereview p16 r3, MAJOR) ------------------------------------------------

DQ_FIRED: Final[dict[str, Any]] = {"dq_failing_since_ns": NOW - 13 * HOUR}  # ONE_RUNG
PROTECTION_FIRED: Final[dict[str, Any]] = {"protection_failure_count": 1}  # PAPER
BOTH_FIRED: Final[dict[str, Any]] = {**DQ_FIRED, **PROTECTION_FIRED}
MOVED: Final = DemotionOutcome.MOVED
UNCHANGED: Final = DemotionOutcome.UNCHANGED
UNDECIDED: Final = DemotionOutcome.UNDECIDED_FIRST_LIVE
TERMINAL: Final = DemotionOutcome.RETIRED_TERMINAL
# LR 8.5 and promo_stage.demotion_target, written out by hand: (id, current, facts, outcome,
# stage). The ``both-`` rows fire one ONE_RUNG trigger (dq) and one PAPER trigger (protection).
LANDINGS: Final[tuple[tuple[str, str, dict[str, Any], DemotionOutcome, Stage | None], ...]] = (
    ("both-lab", "LAB", BOTH_FIRED, UNCHANGED, Stage.LAB),
    ("both-observe", "OBSERVE", BOTH_FIRED, MOVED, Stage.LAB),
    ("both-paper", "PAPER", BOTH_FIRED, MOVED, Stage.OBSERVE),
    ("both-shadow", "SHADOW", BOTH_FIRED, MOVED, Stage.PAPER),
    ("both-controlled-live", "CONTROLLED_LIVE", BOTH_FIRED, MOVED, Stage.PAPER),
    ("both-full-live", "FULL_LIVE", BOTH_FIRED, MOVED, Stage.PAPER),
    ("both-retired", "RETIRED", BOTH_FIRED, TERMINAL, None),
    ("one-rung-alone-full-live", "FULL_LIVE", DQ_FIRED, UNDECIDED, None),
    ("one-rung-alone-controlled-live", "CONTROLLED_LIVE", DQ_FIRED, MOVED, Stage.SHADOW),
    ("one-rung-alone-paper", "PAPER", {"expectancy_cusum_alarm": True}, MOVED, Stage.OBSERVE),
    ("one-rung-alone-lab", "LAB", DQ_FIRED, UNCHANGED, Stage.LAB),
    ("paper-alone-controlled-live", "CONTROLLED_LIVE", PROTECTION_FIRED, MOVED, Stage.PAPER),
    ("paper-alone-paper", "PAPER", PROTECTION_FIRED, UNCHANGED, Stage.PAPER),
    ("paper-alone-observe", "OBSERVE", PROTECTION_FIRED, UNCHANGED, Stage.OBSERVE),
    (
        "hard-drawdown-full-live",
        "FULL_LIVE",
        {"drawdown_fraction": Decimal("0.15")},
        MOVED,
        Stage.PAPER,
    ),
    ("nothing-paper", "PAPER", {}, UNCHANGED, Stage.PAPER),
    ("nothing-full-live", "FULL_LIVE", {}, UNCHANGED, Stage.FULL_LIVE),
    ("nothing-retired", "RETIRED", {}, TERMINAL, None),
)


@pytest.mark.parametrize(
    ("current", "change", "outcome", "stage"),
    [row[1:] for row in LANDINGS],
    ids=[row[0] for row in LANDINGS],
)
def test_the_version_lands_on_the_lowest_decided_rung(
    current: str, change: dict[str, Any], outcome: DemotionOutcome, stage: Stage | None
) -> None:
    """Mutant 'landing taken from result.action alone' (``demotion_target(current,
    result.action)``): ``both-paper`` and ``both-observe`` go RED, because PAPER is UNCHANGED at
    PAPER and OBSERVE. Mutant 'the highest decided rung taken instead of the lowest':
    ``both-controlled-live`` (SHADOW instead of PAPER), ``both-paper`` (UNCHANGED at PAPER
    instead of OBSERVE) and ``both-observe`` (UNCHANGED at OBSERVE instead of LAB) go RED. Also
    RED: an undecided first-live landing hiding a decided PAPER (``both-full-live``), RETIRED or
    an empty result not handled.
    """
    result = stage_demotion(replace(STAGE_QUIET, **change), STAGE_POLICY)
    assert stage_landing(current, result) == DemotionTarget(outcome, stage)
    assert stage_landing(Stage(current), result) == DemotionTarget(outcome, stage)


def test_the_action_stays_the_register_strictness_and_is_not_the_landing() -> None:
    """LR-32: ``action`` keeps the strictness order (PAPER over ONE_RUNG) while the version lands
    one rung below PAPER. Mutant: ``action`` replaced by the action of the landing (ONE_RUNG), or
    the landing taken from ``action`` (UNCHANGED at PAPER, the fail-open of r3b).
    """
    result = stage_demotion(replace(STAGE_QUIET, **BOTH_FIRED), STAGE_POLICY)
    assert result == StageDemotion(PAPER, (_PROTECTION_ROW, _DQ_ROW))
    strictness = result.action
    assert strictness is PAPER
    assert demotion_target("PAPER", strictness) == DemotionTarget(UNCHANGED, Stage.PAPER)
    assert stage_landing("PAPER", result) == DemotionTarget(MOVED, Stage.OBSERVE)


@dataclass(frozen=True, slots=True)
class _LookAlike:
    """Not a ``StageDemotion``, with the same fields and a valid content."""

    action: RungAction | None
    fired: tuple[tuple[StageTrigger, RungAction], ...]


def _forged(action: Any, fired: Any) -> StageDemotion:
    return StageDemotion(action=action, fired=fired)


# Results ``stage_demotion`` cannot produce: (id, result, mutant).
FORGED_RESULTS: Final[tuple[tuple[str, Any, str], ...]] = (
    ("none", None, "the StageDemotion type check dropped"),
    (
        "look-alike",
        _LookAlike(ONE, ((StageTrigger.DQ, ONE),)),
        "the StageDemotion type check dropped (a look-alike record lands)",
    ),
    ("plain-tuple", (ONE, ((StageTrigger.DQ, ONE),)), "the StageDemotion type check dropped"),
    ("fired-list", _forged(ONE, [(StageTrigger.DQ, ONE)]), "the tuple check of fired dropped"),
    ("fired-triple", _forged(ONE, ((StageTrigger.DQ, ONE, ONE),)), "the pair length check dropped"),
    ("text-trigger", _forged(ONE, (("DQ", ONE),)), "the StageTrigger type check dropped"),
    (
        "text-actions",
        _forged("ONE_RUNG", ((StageTrigger.DQ, "ONE_RUNG"),)),
        "the RungAction type check of a fired entry dropped",
    ),
    ("action-without-fired", _forged(PAPER, ()), "the strictness check of action dropped"),
    (
        "fired-without-action",
        _forged(None, ((StageTrigger.DQ, ONE),)),
        "the strictness check of action dropped",
    ),
    (
        "action-not-strictest",
        _forged(ONE, ((StageTrigger.PROTECTION_FAILURES, PAPER), (StageTrigger.DQ, ONE))),
        "the strictness check of action dropped",
    ),
    # Review p16 r4 MINOR: each row below is valid but for the one check its mutant drops.
    (
        "triggers-descending",
        _forged(ONE, ((StageTrigger.DQ, ONE), (StageTrigger.AAL, ONE))),
        "the StageTrigger order check dropped (a reordered result lands)",
    ),
    (
        "trigger-repeated",
        _forged(ONE, ((StageTrigger.DQ, ONE), (StageTrigger.DQ, ONE))),
        "the order check made non-strict (a repeated trigger lands)",
    ),
    (
        "hard-with-one-rung",
        _forged(ONE, ((StageTrigger.DRAWDOWN_SOFT, ONE), (StageTrigger.DRAWDOWN_HARD, ONE))),
        "the PAPER check of DRAWDOWN_HARD dropped (a hard drawdown lands one rung)",
    ),
    (
        "hard-without-soft",
        _forged(PAPER, ((StageTrigger.DRAWDOWN_HARD, PAPER),)),
        "the DRAWDOWN_SOFT check of DRAWDOWN_HARD dropped (a hard drawdown fires alone)",
    ),
)


@pytest.mark.parametrize("current", ["PAPER", "RETIRED"])
@pytest.mark.parametrize(
    ("forged", "mutant"),
    [row[1:] for row in FORGED_RESULTS],
    ids=[row[0] for row in FORGED_RESULTS],
)
def test_a_forged_result_is_refused_before_any_landing(
    current: str, forged: Any, mutant: str
) -> None:
    """Each row names its mutant; the RETIRED rows also go RED if RETIRED is answered before the
    result is checked.
    """
    with pytest.raises(DemoteError) as caught:
        stage_landing(current, forged)
    assert (caught.value.code, caught.value.field) == (DemoteRefusal.VALUE_INVALID, "result"), (
        mutant
    )


_CURRENT_BAD: Final[tuple[tuple[str, Any], ...]] = (
    ("title-case", "Paper"),
    ("lower-case", "paper"),
    ("padded", "PAPER "),
    ("empty", ""),
    ("rung-action-text", "ONE_RUNG"),
    ("rung-action-member", RungAction.PAPER),
    ("int", 1),
    ("none", None),
)


@pytest.mark.parametrize(
    "current", [row[1] for row in _CURRENT_BAD], ids=[row[0] for row in _CURRENT_BAD]
)
def test_a_stage_outside_the_closed_set_is_refused(current: Any) -> None:
    """Mutant: ``current`` parsed by case-folding, stripping or ``isinstance(str)`` (the
    ``RungAction.PAPER`` member, whose text is the stage PAPER, then lands), or not parsed at all.
    """
    nothing = StageDemotion(None, ())
    with pytest.raises(DemoteError) as caught:
        stage_landing(current, nothing)
    assert (caught.value.code, caught.value.field) == (DemoteRefusal.VALUE_INVALID, "current")


_FULL: Final = Stage.FULL_LIVE
_UNDECIDED_TARGET: Final = DemotionTarget(UNDECIDED, None)
# Reading 4 on synthetic ``demotion_target`` results from FULL_LIVE: (id, targets, landing,
# mutant). An undecided first-live landing lies at or above PAPER.
LOWEST_ROWS: Final[tuple[tuple[str, tuple[DemotionTarget, ...], DemotionTarget, str], ...]] = (
    (
        "shadow-and-undecided",
        (DemotionTarget(MOVED, Stage.SHADOW), _UNDECIDED_TARGET),
        _UNDECIDED_TARGET,
        "a decided rung above PAPER hides the undecided landing (the PAPER floor dropped)",
    ),
    (
        "controlled-live-and-undecided",
        (DemotionTarget(MOVED, Stage.CONTROLLED_LIVE), _UNDECIDED_TARGET),
        _UNDECIDED_TARGET,
        "a decided rung above PAPER hides the undecided landing (the PAPER floor dropped)",
    ),
    (
        "undecided-and-paper",
        (_UNDECIDED_TARGET, DemotionTarget(MOVED, Stage.PAPER)),
        DemotionTarget(MOVED, Stage.PAPER),
        "the undecided landing hides a decided PAPER (the floor test `>` changed to `>=`)",
    ),
    (
        "undecided-and-observe",
        (_UNDECIDED_TARGET, DemotionTarget(MOVED, Stage.OBSERVE)),
        DemotionTarget(MOVED, Stage.OBSERVE),
        "the undecided landing always wins",
    ),
    (
        "undecided-alone",
        (_UNDECIDED_TARGET,),
        _UNDECIDED_TARGET,
        "an undecided landing read as UNCHANGED",
    ),
    (
        "two-decided",
        (DemotionTarget(MOVED, Stage.SHADOW), DemotionTarget(MOVED, Stage.PAPER)),
        DemotionTarget(MOVED, Stage.PAPER),
        "the first or the highest decided rung taken",
    ),
    (
        "unchanged",
        (DemotionTarget(UNCHANGED, _FULL),),
        DemotionTarget(UNCHANGED, _FULL),
        "an UNCHANGED target reported as MOVED",
    ),
    ("no-target", (), DemotionTarget(UNCHANGED, _FULL), "no target read as undecided"),
)


@pytest.mark.parametrize(
    ("targets", "landing", "mutant"),
    [row[1:] for row in LOWEST_ROWS],
    ids=[row[0] for row in LOWEST_ROWS],
)
def test_an_undecided_first_live_landing_lies_at_or_above_paper(
    targets: tuple[DemotionTarget, ...], landing: DemotionTarget, mutant: str
) -> None:
    """Reading 4, on the private reducer: the two rows above PAPER cannot be reached through
    ``promo_stage.demotion_target`` today (PAPER is its only decided stage from FULL_LIVE).
    """
    assert promo_demote._lowest_landing(_FULL, targets) == landing, mutant


@given(
    current=st.sampled_from(RUNGS),
    level=st.sampled_from((0, 1, 2)),
    flags=st.lists(st.booleans(), min_size=6, max_size=6),
    chosen=st.lists(st.sampled_from((ONE, PAPER)), min_size=7, max_size=7),
)
def test_the_landing_is_never_above_the_landing_of_any_single_fired_action(
    current: Stage, level: int, flags: list[bool], chosen: list[RungAction]
) -> None:
    """Property. Mutant 'landing taken from result.action alone': at PAPER or OBSERVE with a
    ONE_RUNG and a PAPER row fired, the landing (UNCHANGED) lies above the ONE_RUNG landing alone.
    Also RED: the highest decided rung taken, or an UNDECIDED_FIRST_LIVE hiding a decided PAPER.
    """
    policy = _with(STAGE_POLICY, **dict(zip(ACTION_FIELDS, chosen, strict=True)))
    result = stage_demotion(_stage_facts(level, flags), policy)
    landing = stage_landing(current, result)
    fired = {action for _, action in result.fired}
    if not fired:
        assert landing == DemotionTarget(UNCHANGED, current)
    singles = [demotion_target(current, action) for action in fired]
    decided = [single.stage for single in singles if single.stage is not None]
    for stage in decided:
        if landing.stage is None:
            assert landing.outcome is UNDECIDED
            assert rung_index(stage) > rung_index(Stage.PAPER)
        else:
            assert rung_index(landing.stage) <= rung_index(stage)
    if landing.stage is not None:
        assert rung_index(landing.stage) <= rung_index(current)
        assert landing.outcome is (UNCHANGED if landing.stage is current else MOVED)
        if decided:
            assert landing.stage is min(decided, key=rung_index)


# ---- The fail-closed landing of a refusal (review p16 r4, MAJOR) ------------------------------

# Reading 6, written out by hand from LR 8.5 and promo_stage.demotion_target: the landing of a
# refused LR 8.5 answer, the lowest landing of a ONE_RUNG and a PAPER action at each stage:
# (id, current, outcome, stage).
REFUSED_LANDINGS: Final[tuple[tuple[str, str, DemotionOutcome, Stage | None], ...]] = (
    ("lab", "LAB", UNCHANGED, Stage.LAB),
    ("observe", "OBSERVE", MOVED, Stage.LAB),
    ("paper", "PAPER", MOVED, Stage.OBSERVE),
    ("shadow", "SHADOW", MOVED, Stage.PAPER),
    ("controlled-live", "CONTROLLED_LIVE", MOVED, Stage.PAPER),
    ("full-live", "FULL_LIVE", MOVED, Stage.PAPER),
    ("retired", "RETIRED", TERMINAL, None),
)
# Every set of distinct actions a healthy LR 8.5 answer can carry, fired by real facts.
FIRED_SETS: Final[tuple[tuple[str, dict[str, Any]], ...]] = (
    ("nothing", {}),
    ("one-rung", DQ_FIRED),
    ("paper", PROTECTION_FIRED),
    ("both", BOTH_FIRED),
)


@pytest.mark.parametrize(
    ("current", "outcome", "stage"),
    [row[1:] for row in REFUSED_LANDINGS],
    ids=[row[0] for row in REFUSED_LANDINGS],
)
def test_a_refused_answer_lands_on_the_lowest_landing_of_both_actions(
    current: str, outcome: DemotionOutcome, stage: Stage | None
) -> None:
    """Reading 6. Mutant 'fail-closed landing = demotion_target(current, PAPER)' (the r4b
    reading 6): ``observe`` and ``paper`` go RED (UNCHANGED at OBSERVE and PAPER). Also RED: the
    landing taken from ONE_RUNG alone (``controlled-live`` lands on SHADOW, ``full-live`` is
    undecided), or RETIRED not answered first (UNCHANGED at RETIRED).
    """
    assert refused_landing(current) == DemotionTarget(outcome, stage)
    assert refused_landing(Stage(current)) == DemotionTarget(outcome, stage)


@pytest.mark.parametrize("current", ["OBSERVE", "PAPER"])
def test_the_paper_mutant_lands_a_refusal_above_a_healthy_one_rung_trigger(current: str) -> None:
    """The mutant control of review p16 r4, run on its concrete input: at OBSERVE and PAPER the
    fail-closed landing of r4b, ``demotion_target(current, PAPER)``, is UNCHANGED, one rung above
    the landing of one healthy ONE_RUNG trigger (dq); ``refused_landing`` lies at that healthy
    landing or below. Mutant: ``refused_landing`` replaced by the r4b landing (the last assertion
    goes RED).
    """
    healthy = stage_landing(current, stage_demotion(replace(STAGE_QUIET, **DQ_FIRED), STAGE_POLICY))
    assert healthy.outcome is MOVED
    assert healthy.stage is not None
    r4b = demotion_target(current, PAPER)
    assert r4b == DemotionTarget(UNCHANGED, Stage(current))
    assert r4b.stage is not None
    assert rung_index(r4b.stage) > rung_index(healthy.stage)
    landing = refused_landing(current)
    assert landing.stage is not None
    assert rung_index(landing.stage) <= rung_index(healthy.stage)


@pytest.mark.parametrize(
    "current", [*RUNGS, Stage.RETIRED], ids=[stage.value for stage in (*RUNGS, Stage.RETIRED)]
)
@pytest.mark.parametrize(("name", "change"), FIRED_SETS, ids=[row[0] for row in FIRED_SETS])
def test_a_refusal_never_lands_above_a_healthy_answer_or_moves_up(
    current: Stage, name: str, change: dict[str, Any]
) -> None:
    """INV-05, over every stage and every set of fired actions: whatever the healthy answer would
    have been, the fail-closed landing lies at or below its landing (an undecided first-live
    landing lies at or above PAPER, reading 4) and at or below ``current``; with both actions
    fired it is that landing. Mutant 'fail-closed landing = demotion_target(current, PAPER)':
    RED at OBSERVE and PAPER with ``one-rung`` and ``both``. Also RED: the landing taken from
    ONE_RUNG alone (CONTROLLED_LIVE with ``paper``), or the highest landing of both actions taken
    (PAPER with ``one-rung``).
    """
    healthy = stage_landing(current, stage_demotion(replace(STAGE_QUIET, **change), STAGE_POLICY))
    refused = refused_landing(current)
    if name == "both":
        assert refused == healthy
    if current is Stage.RETIRED:
        assert refused == healthy == DemotionTarget(TERMINAL, None)
        return
    assert refused.stage is not None
    assert rung_index(refused.stage) <= rung_index(current)
    if healthy.stage is None:
        assert healthy.outcome is UNDECIDED
        assert rung_index(refused.stage) <= rung_index(Stage.PAPER)
    else:
        assert rung_index(refused.stage) <= rung_index(healthy.stage)


@pytest.mark.parametrize(
    "current", [row[1] for row in _CURRENT_BAD], ids=[row[0] for row in _CURRENT_BAD]
)
def test_a_refused_landing_outside_the_closed_stage_set_is_refused(current: Any) -> None:
    """No rung to land on: the desk holds every upward move, stops new entries (OFF) and alerts
    (reading 6). Mutant: ``current`` parsed by case-folding, stripping or ``isinstance(str)`` (the
    ``RungAction.PAPER`` member then lands as the stage PAPER), or not parsed at all (the
    ``promo_stage`` refusal escapes as a ``StageError``).
    """
    with pytest.raises(DemoteError) as caught:
        refused_landing(current)
    assert (caught.value.code, caught.value.field) == (DemoteRefusal.VALUE_INVALID, "current")


# ---- One promo.* mapping for both tables (review p16 r3, MINOR) -------------------------------

# The LR 8.5 keys and the template values as the promo.* mapping holds them (integral Decimal
# counts, Decimal fractions, action text), written out by hand.
LR85_VALUES: Final[dict[str, object]] = {
    "promo.demote.drawdown.soft_fraction": Decimal("0.08"),
    "promo.demote.drawdown.hard_fraction": Decimal("0.15"),
    "promo.demote.drawdown.action": "ONE_RUNG",
    "promo.demote.expectancy.action": "ONE_RUNG",
    "promo.demote.exec_incidents.max": Decimal(1),
    "promo.demote.exec_incidents.window_days": Decimal(30),
    "promo.demote.exec_incidents.action": "ONE_RUNG",
    "promo.demote.protection_failures.max": Decimal(1),
    "promo.demote.protection_failures.action": "PAPER",
    "promo.demote.aal.max_hours": Decimal(72),
    "promo.demote.aal.action": "ONE_RUNG",
    "promo.demote.dq.max_hours": Decimal(12),
    "promo.demote.dq.action": "ONE_RUNG",
    "promo.demote.slip_error": Decimal("0.50"),
    "promo.demote.slip_error.action": "ONE_RUNG",
}
TEMPLATE_VALUES: Final[dict[str, object]] = {
    **LR85_VALUES,
    "promo.demote.expectancy.arl0_trades": Decimal(200),
    "promo.cooldown_s.after_demotion": Decimal(1_209_600),
}
COUNT_KEYS: Final = (
    "promo.demote.exec_incidents.max",
    "promo.demote.exec_incidents.window_days",
    "promo.demote.protection_failures.max",
    "promo.demote.aal.max_hours",
    "promo.demote.dq.max_hours",
)
FRACTION_KEYS: Final = (
    "promo.demote.drawdown.soft_fraction",
    "promo.demote.drawdown.hard_fraction",
)
SLIP_KEY: Final = "promo.demote.slip_error"
ACTION_KEYS: Final = (
    "promo.demote.drawdown.action",
    "promo.demote.expectancy.action",
    "promo.demote.exec_incidents.action",
    "promo.demote.protection_failures.action",
    "promo.demote.aal.action",
    "promo.demote.dq.action",
    "promo.demote.slip_error.action",
)
INT64_MAX: Final = 2**63 - 1
# The largest accepted value of each whole-number key: (key, StageDemotionPolicy field, cap).
CAPS: Final = (
    ("promo.demote.exec_incidents.max", "exec_incidents_max", INT64_MAX),
    ("promo.demote.exec_incidents.window_days", "exec_incidents_window_days", INT64_MAX // DAY),
    ("promo.demote.protection_failures.max", "protection_failures_max", INT64_MAX),
    ("promo.demote.aal.max_hours", "aal_max_hours", INT64_MAX // HOUR),
    ("promo.demote.dq.max_hours", "dq_max_hours", INT64_MAX // HOUR),
)
# The nanoseconds of one unit of each whole-number key (1 for a count), written out by hand.
UNITS: Final = {
    "promo.demote.exec_incidents.max": 1,
    "promo.demote.exec_incidents.window_days": DAY,
    "promo.demote.protection_failures.max": 1,
    "promo.demote.aal.max_hours": HOUR,
    "promo.demote.dq.max_hours": HOUR,
}


class _CountingValues(Mapping[str, object]):
    """A ``promo.*`` mapping that counts every read of each key."""

    def __init__(self, values: Mapping[str, object]) -> None:
        self._values = dict(values)
        self.reads: dict[str, int] = {}

    def __getitem__(self, key: str) -> object:
        self.reads[key] = self.reads.get(key, 0) + 1
        return self._values[key]

    def __iter__(self) -> Iterator[str]:
        return iter(self._values)

    def __len__(self) -> int:
        return len(self._values)


def _refusal(values: Mapping[str, object]) -> DemoteError:
    with pytest.raises(DemoteError) as caught:
        demotion_policies_from_values(values)
    return caught.value


def test_the_template_mapping_builds_the_two_template_records() -> None:
    """Mutant: a field bound to another key, or an action text passed on as a bare ``str``."""
    demotion, stage = demotion_policies_from_values(TEMPLATE_VALUES)
    assert (demotion, stage) == (POLICY, STAGE_POLICY)
    assert type(stage.dq_action) is RungAction
    assert type(demotion.exec_incidents_window_days) is int


def test_each_promo_key_is_read_exactly_once() -> None:
    """Mutant: the four shared keys read again for ``DemotionPolicy`` (each read twice), a key
    read through ``in`` and then ``[]``, or a key outside the two tables read.
    """
    values = _CountingValues(TEMPLATE_VALUES)
    demotion_policies_from_values(values)
    assert values.reads == dict.fromkeys(LR85_VALUES, 1)


def test_the_four_shared_keys_land_equal_in_both_records() -> None:
    """Mutant: ``DemotionPolicy`` built from the template or from another key (the role quorum
    hours from ``dq.max_hours``) instead of the one value read.
    """
    values = {
        **TEMPLATE_VALUES,
        "promo.demote.exec_incidents.window_days": Decimal(7),
        "promo.demote.exec_incidents.max": Decimal(2),
        "promo.demote.aal.max_hours": Decimal(5),
        "promo.demote.dq.max_hours": Decimal(3),
    }
    demotion, stage = demotion_policies_from_values(values)
    assert (demotion.exec_incidents_window_days, stage.exec_incidents_window_days) == (7, 7)
    assert (demotion.exec_incidents_max, stage.exec_incidents_max) == (2, 2)
    assert (demotion.role_quorum_max_hours, stage.aal_max_hours) == (5, 5)
    assert (demotion.dq_max_hours, stage.dq_max_hours) == (3, 3)


@pytest.mark.parametrize("form", ["absent", "none"])
@pytest.mark.parametrize("key", tuple(LR85_VALUES))
def test_a_missing_promo_key_is_policy_incomplete_naming_it(key: str, form: str) -> None:
    """Mutant: a missing key takes its template value, or the refusal names the record field."""
    if form == "absent":
        values = {name: value for name, value in TEMPLATE_VALUES.items() if name != key}
    else:
        values = {**TEMPLATE_VALUES, key: None}
    refused = _refusal(values)
    assert (refused.code, refused.field) == (DemoteRefusal.POLICY_INCOMPLETE, key)


_MAPPING_COUNT_BAD: Final = (
    1,
    True,
    1.0,
    "1",
    Decimal("1.5"),
    Decimal(-1),
    Decimal(0),
    Decimal("NaN"),
    Decimal("Infinity"),
)
_MAPPING_FRACTION_BAD: Final = (
    0.08,
    "0.08",
    1,
    Decimal(0),
    Decimal("1.0001"),
    Decimal("NaN"),
    Decimal("Infinity"),
)
_MAPPING_SLIP_BAD: Final = (0.5, "0.50", Decimal(0), Decimal("-0.5"), Decimal("-Infinity"))
_MAPPING_ACTION_BAD: Final = ("one_rung", "Paper", "OFF", "", 1, Decimal(1))
INVALID_MAPPING_VALUES: Final = (
    *((key, bad) for key in COUNT_KEYS for bad in _MAPPING_COUNT_BAD),
    *((key, bad) for key in FRACTION_KEYS for bad in _MAPPING_FRACTION_BAD),
    *((SLIP_KEY, bad) for bad in _MAPPING_SLIP_BAD),
    *((key, bad) for key in ACTION_KEYS for bad in _MAPPING_ACTION_BAD),
)


@pytest.mark.parametrize(("key", "bad"), INVALID_MAPPING_VALUES)
def test_a_promo_value_of_another_type_or_domain_is_refused_naming_its_key(
    key: str, bad: object
) -> None:
    """Mutant: an ``int``, ``bool``, float or text count accepted (the COUNT domain is integral
    ``Decimal``), a fractional count truncated by ``int()``, a 0 count or window accepted, or a
    fraction, slippage error or action checked less strictly than its record.
    """
    values = {**TEMPLATE_VALUES, key: bad}
    refused = _refusal(values)
    assert (refused.code, refused.field) == (DemoteRefusal.POLICY_INCOMPLETE, key)


@pytest.mark.parametrize(
    ("key", "cap"), [(row[0], row[2]) for row in CAPS], ids=[row[0] for row in CAPS]
)
def test_a_huge_count_is_refused_before_int(key: str, cap: int) -> None:
    """``Decimal('1E+999999999')`` is refused naming its key, never turned into an ``int`` of a
    billion digits.

    The value just above the cap is asserted first, on ``_mapping_count`` itself, so a mutant
    that would hang on the huge value fails fast instead: under the mutant 'the pre-int cap of
    ``_mapping_count`` removed' (or its unit ignored, for the hour and day keys) it returns that
    value as an ``int`` at once instead of refusing (the first assertion goes RED). The public
    path alone cannot show that mutant: the record cap of ``_policy_int`` refuses the same value
    after ``int()`` (lesson 46). Under the mutant 'both caps removed' the public just-above row
    is accepted as well.
    """
    above = Decimal(cap + 1)
    with pytest.raises(DemoteError) as early:
        promo_demote._mapping_count(above, key, UNITS[key])
    assert (early.value.code, early.value.field) == (DemoteRefusal.POLICY_INCOMPLETE, key)
    just_above = _refusal({**TEMPLATE_VALUES, key: above})
    assert (just_above.code, just_above.field) == (DemoteRefusal.POLICY_INCOMPLETE, key)
    refused = _refusal({**TEMPLATE_VALUES, key: Decimal("1E+999999999")})
    assert (refused.code, refused.field) == (DemoteRefusal.POLICY_INCOMPLETE, key)


@pytest.mark.parametrize(("key", "field", "cap"), CAPS, ids=[row[0] for row in CAPS])
def test_a_count_is_accepted_at_the_int64_cap_and_refused_just_above(
    key: str, field: str, cap: int
) -> None:
    """The cap control through the mapping: a count, or hours or days in nanoseconds, of at most
    ``2**63 - 1``. Mutant: both caps removed (the value just above is accepted), or ``>``
    changed to ``>=`` in either cap (the cap itself is refused). A mutant of one cap alone (the
    cap removed or its unit ignored) is hidden here by the other cap (lesson 46): the
    ``_mapping_count`` row of ``test_a_huge_count_is_refused_before_int`` and the direct rows of
    ``test_a_policy_built_directly_has_the_cap_of_its_key`` show those.
    """
    at_cap = {**TEMPLATE_VALUES, key: Decimal(cap)}
    _, stage = demotion_policies_from_values(at_cap)
    assert getattr(stage, field) == cap
    above = {**TEMPLATE_VALUES, key: Decimal(cap + 1)}
    refused = _refusal(above)
    assert (refused.code, refused.field) == (DemoteRefusal.POLICY_INCOMPLETE, key)


# Review p16 r4 MINOR, one domain per key: the largest value of each whole-number field of a
# policy built directly, written out by hand (id, record, field, cap).
DIRECT_CAPS: Final[tuple[tuple[str, Any, str, int], ...]] = (
    ("plan59-window-days", POLICY, "exec_incidents_window_days", INT64_MAX // DAY),
    ("plan59-incidents-max", POLICY, "exec_incidents_max", INT64_MAX),
    ("plan59-quorum-hours", POLICY, "role_quorum_max_hours", INT64_MAX // HOUR),
    ("plan59-dq-hours", POLICY, "dq_max_hours", INT64_MAX // HOUR),
    ("lr85-incidents-max", STAGE_POLICY, "exec_incidents_max", INT64_MAX),
    ("lr85-window-days", STAGE_POLICY, "exec_incidents_window_days", INT64_MAX // DAY),
    ("lr85-protection-max", STAGE_POLICY, "protection_failures_max", INT64_MAX),
    ("lr85-aal-hours", STAGE_POLICY, "aal_max_hours", INT64_MAX // HOUR),
    ("lr85-dq-hours", STAGE_POLICY, "dq_max_hours", INT64_MAX // HOUR),
)


def _decide_quiet(policy: Any) -> object:
    """The table of ``policy`` on its quiet facts: the table reads the whole policy again."""
    if type(policy) is DemotionPolicy:
        return demotion_decision(QUIET, policy)
    return stage_demotion(STAGE_QUIET, policy)


@pytest.mark.parametrize(
    ("record", "field", "cap"),
    [row[1:] for row in DIRECT_CAPS],
    ids=[row[0] for row in DIRECT_CAPS],
)
def test_a_policy_built_directly_has_the_cap_of_its_key(record: Any, field: str, cap: int) -> None:
    """A record built directly has the domain of its key read through the mapping: the cap is
    accepted and read back by the table, the value just above it is refused at construction
    naming its field, and again by the table once forced past construction. Mutant: the record
    cap removed from ``_policy_int`` (the r4b record accepted ``exec_incidents_window_days`` of
    ``10**30``): every just-above row goes RED; ``>`` changed to ``>=`` (every cap row goes RED);
    the unit not passed or ignored (a cap of ``2**63 - 1`` for every field): the ``-days`` and
    ``-hours`` rows go RED.
    """
    at_cap = _with(record, **{field: cap})
    assert getattr(at_cap, field) == cap
    quiet = (
        DemotionDecision(DemotionAction.NONE, ())
        if type(record) is DemotionPolicy
        else StageDemotion(None, ())
    )
    assert _decide_quiet(at_cap) == quiet
    with pytest.raises(DemoteError) as built:
        _with(record, **{field: cap + 1})
    assert (built.value.code, built.value.field) == (DemoteRefusal.POLICY_INCOMPLETE, field)
    forced = _forced(record, field, cap + 1)
    with pytest.raises(DemoteError) as read:
        _decide_quiet(forced)
    assert (read.value.code, read.value.field) == (DemoteRefusal.POLICY_INCOMPLETE, field)


def test_the_retirement_and_cooldown_keys_have_their_caps() -> None:
    """One domain per key for the keys ``retire_due`` and ``repromotion_allowed`` take:
    ``max_demotions`` up to ``2**63 - 1``, ``window_days`` up to ``(2**63 - 1) // DAY`` and
    ``cooldown_s`` up to ``(2**63 - 1) // SECOND``, each cap accepted and deciding. Mutant: the
    cap removed (every just-above row is accepted), ``>`` changed to ``>=`` (every cap row is
    refused), or the unit ignored (the ``window_days`` and ``cooldown_s`` just-above rows are
    accepted).
    """
    assert retire_due((NOW - DAY,), NOW, INT64_MAX, 90) is False
    assert retire_due((NOW - DAY,), NOW, 1, INT64_MAX // DAY) is True
    assert repromotion_allowed(NOW, NOW - DAY, INT64_MAX // SECOND) is False
    beyond: tuple[tuple[dict[str, Any], str], ...] = (
        ({"max_demotions": INT64_MAX + 1, "window_days": 90}, "max_demotions"),
        ({"max_demotions": 1, "window_days": INT64_MAX // DAY + 1}, "window_days"),
    )
    for arguments, field in beyond:
        with pytest.raises(DemoteError) as caught:
            retire_due((NOW - DAY,), NOW, **arguments)
        assert (caught.value.code, caught.value.field) == (DemoteRefusal.POLICY_INCOMPLETE, field)
    with pytest.raises(DemoteError) as cooled:
        repromotion_allowed(NOW, NOW - DAY, INT64_MAX // SECOND + 1)
    assert (cooled.value.code, cooled.value.field) == (
        DemoteRefusal.POLICY_INCOMPLETE,
        "cooldown_s",
    )


def test_a_record_refusal_from_the_mapping_names_the_promo_key() -> None:
    """Reading 2 through the mapping. Mutant: the record's field name passed on unmapped (the
    refusal then names ``drawdown_hard_fraction`` instead of its ``promo.*`` key).
    """
    values = {
        **TEMPLATE_VALUES,
        "promo.demote.drawdown.soft_fraction": Decimal("0.15"),
        "promo.demote.drawdown.hard_fraction": Decimal("0.08"),
    }
    refused = _refusal(values)
    assert (refused.code, refused.field) == (
        DemoteRefusal.POLICY_INCOMPLETE,
        "promo.demote.drawdown.hard_fraction",
    )


def test_the_mapping_accepts_every_value_at_its_bound() -> None:
    """Accept rows through the mapping. Mutant: ``<= _ONE`` changed to ``< _ONE`` (a fraction of
    1 refused), a floor above 0 (1E-34 refused), or the minimum 1 raised to 2 (a 1 refused).
    """
    whole = {
        **TEMPLATE_VALUES,
        "promo.demote.drawdown.soft_fraction": Decimal(1),
        "promo.demote.drawdown.hard_fraction": Decimal(1),
    }
    _, stage = demotion_policies_from_values(whole)
    assert (stage.drawdown_soft_fraction, stage.drawdown_hard_fraction) == (Decimal(1), Decimal(1))
    tiny = {
        **TEMPLATE_VALUES,
        "promo.demote.drawdown.soft_fraction": TINY,
        "promo.demote.drawdown.hard_fraction": TINY,
        SLIP_KEY: TINY,
    }
    _, stage = demotion_policies_from_values(tiny)
    assert (stage.drawdown_soft_fraction, stage.drawdown_hard_fraction, stage.slip_error) == (
        TINY,
        TINY,
        TINY,
    )
    ones = {**TEMPLATE_VALUES, **dict.fromkeys(COUNT_KEYS, Decimal(1))}
    demotion, stage = demotion_policies_from_values(ones)
    assert demotion == DemotionPolicy(
        exec_incidents_window_days=1,
        exec_incidents_max=1,
        role_quorum_max_hours=1,
        dq_max_hours=1,
    )
    assert (stage.exec_incidents_window_days, stage.aal_max_hours, stage.dq_max_hours) == (1, 1, 1)


# ---- The refusal episode and the retirement history (rereview p16 r4, MAJOR) ------------------

TRIGGER: Final = DemotionCause.TRIGGER
REFUSAL: Final = DemotionCause.REFUSAL
# Reading 6, written out by hand: a later evaluation of a refusal episode holds the stage
# (id, current, outcome, stage).
EPISODE_HOLDS: Final[tuple[tuple[str, str, DemotionOutcome, Stage | None], ...]] = (
    ("lab", "LAB", UNCHANGED, Stage.LAB),
    ("observe", "OBSERVE", UNCHANGED, Stage.OBSERVE),
    ("paper", "PAPER", UNCHANGED, Stage.PAPER),
    ("shadow", "SHADOW", UNCHANGED, Stage.SHADOW),
    ("controlled-live", "CONTROLLED_LIVE", UNCHANGED, Stage.CONTROLLED_LIVE),
    ("full-live", "FULL_LIVE", UNCHANGED, Stage.FULL_LIVE),
    ("retired", "RETIRED", TERMINAL, None),
)


@pytest.mark.parametrize(
    ("current", "outcome", "stage"),
    [row[1:] for row in REFUSED_LANDINGS],
    ids=[row[0] for row in REFUSED_LANDINGS],
)
def test_the_first_evaluation_of_a_refusal_episode_lands_with_the_refused_landing(
    current: str, outcome: DemotionOutcome, stage: Stage | None
) -> None:
    """Reading 6, the episode rule, on the hand-written ``REFUSED_LANDINGS``. Mutant: the flag
    ignored and the stage always held (``observe`` to ``full-live`` go RED: a refused version is
    never landed), or the first evaluation landed with ``demotion_target(current, PAPER)``
    (``observe`` and ``paper`` go RED).
    """
    expected = DemotionTarget(outcome, stage)
    assert refusal_episode_landing(current, first_in_episode=True) == expected
    assert refusal_episode_landing(Stage(current), first_in_episode=True) == expected


@pytest.mark.parametrize(
    ("current", "outcome", "stage"),
    [row[1:] for row in EPISODE_HOLDS],
    ids=[row[0] for row in EPISODE_HOLDS],
)
def test_a_later_evaluation_of_a_refusal_episode_holds_the_stage(
    current: str, outcome: DemotionOutcome, stage: Stage | None
) -> None:
    """Reading 6: while the refusal persists the version is never landed again. Mutant 'always
    refused_landing' (the flag ignored, the r4b reading 6 applied at every evaluation):
    ``observe``, ``paper``, ``shadow``, ``controlled-live`` and ``full-live`` go RED (each lands
    one rung or more lower again). Also RED: RETIRED not answered first on the held path
    (``retired`` UNCHANGED at RETIRED).
    """
    expected = DemotionTarget(outcome, stage)
    assert refusal_episode_landing(current, first_in_episode=False) == expected
    assert refusal_episode_landing(Stage(current), first_in_episode=False) == expected


def test_one_persisting_refusal_lands_a_full_live_version_once() -> None:
    """The rereview p16 r4 case on its concrete input: a misspelt ``promo.demote.dq.action``
    refuses the mapping for every version, and the refusal persists over three evaluations of a
    FULL_LIVE version. The version lands on PAPER at the first evaluation and stays there, with
    one REFUSAL demotion in its history, and is not due for retirement. The history follows
    reading 6 (one demotion event, one entry): the desk writes a REFUSAL entry only where the
    landing is MOVED, never for the UNCHANGED landings of the later evaluations. Mutant 'always
    refused_landing': the stages become PAPER, OBSERVE, LAB (the stage list and the history go
    RED).
    """
    misspelt = _refusal({**TEMPLATE_VALUES, "promo.demote.dq.action": "one_rung"})
    assert (misspelt.code, misspelt.field) == (
        DemoteRefusal.POLICY_INCOMPLETE,
        "promo.demote.dq.action",
    )
    stage = Stage.FULL_LIVE
    stages: list[Stage] = []
    history: list[DemotionEntry] = []
    for evaluation, first in enumerate((True, False, False)):
        landing = refusal_episode_landing(stage, first_in_episode=first)
        assert landing.stage is not None
        if landing.outcome is MOVED:
            history.append(DemotionEntry(NOW - (3 - evaluation) * DAY, REFUSAL))
        stage = landing.stage
        stages.append(stage)
    assert stages == [Stage.PAPER, Stage.PAPER, Stage.PAPER]
    assert history == [DemotionEntry(NOW - 3 * DAY, REFUSAL)]
    assert retire_due(trigger_demotion_times(tuple(history)), NOW, 3, 90) is False


def test_three_refusal_landings_inside_ninety_days_never_retire_a_version() -> None:
    """Reading 6: retirement counts only TRIGGER demotions. A FULL_LIVE version lands on PAPER,
    OBSERVE and LAB at the first evaluations of three refusal episodes inside 90 days: three
    REFUSAL entries, and the version is not due for retirement (template 3 in 90 days). The same
    three times as TRIGGER entries retire it, so the times lie inside the window. Mutant
    'REFUSAL counted' (``trigger_demotion_times`` returns every ``at_ns``): the REFUSAL history
    retires the version (RED).
    """
    times = (NOW - 60 * DAY, NOW - 30 * DAY, NOW - DAY)
    stage = Stage.FULL_LIVE
    landed: list[Stage] = []
    for _ in times:
        landing = refusal_episode_landing(stage, first_in_episode=True)
        assert landing.outcome is MOVED
        assert landing.stage is not None
        stage = landing.stage
        landed.append(stage)
    assert landed == [Stage.PAPER, Stage.OBSERVE, Stage.LAB]
    refusals = tuple(DemotionEntry(at, REFUSAL) for at in times)
    assert trigger_demotion_times(refusals) == ()
    assert retire_due(trigger_demotion_times(refusals), NOW, 3, 90) is False
    triggers = tuple(DemotionEntry(at, TRIGGER) for at in times)
    assert trigger_demotion_times(triggers) == times
    assert retire_due(trigger_demotion_times(triggers), NOW, 3, 90) is True


def test_the_retirement_history_keeps_the_trigger_times_in_their_given_order() -> None:
    """Mutant: REFUSAL counted (the mixed history gives four times), TRIGGER dropped (no time),
    or the times sorted (the unsorted history comes back reordered).
    """
    mixed = (
        DemotionEntry(NOW - 50 * DAY, TRIGGER),
        DemotionEntry(NOW - 40 * DAY, REFUSAL),
        DemotionEntry(NOW - 20 * DAY, TRIGGER),
        DemotionEntry(NOW - DAY, REFUSAL),
    )
    assert trigger_demotion_times(mixed) == (NOW - 50 * DAY, NOW - 20 * DAY)
    assert trigger_demotion_times(()) == ()
    unsorted = (DemotionEntry(NOW - DAY, TRIGGER), DemotionEntry(NOW - 2 * DAY, TRIGGER))
    assert trigger_demotion_times(unsorted) == (NOW - DAY, NOW - 2 * DAY)


@pytest.mark.parametrize(
    ("times", "code"),
    [
        ((NOW - DAY, NOW - 2 * DAY), DemoteRefusal.TIMES_UNSORTED),
        ((NOW - DAY, NOW - DAY), DemoteRefusal.TIMES_DUPLICATE),
        ((NOW - DAY, NOW + 1), DemoteRefusal.TIME_IN_FUTURE),
    ],
    ids=["unsorted", "repeated", "future"],
)
def test_the_retirement_history_leaves_order_repeats_and_the_future_to_retire_due(
    times: tuple[int, ...], code: DemoteRefusal
) -> None:
    """``retire_due`` keeps its own checks. Mutant: ``trigger_demotion_times`` sorts, merges or
    drops times (``retire_due`` then counts a repaired history instead of refusing it).
    """
    passed = trigger_demotion_times(tuple(DemotionEntry(at, TRIGGER) for at in times))
    assert passed == times
    with pytest.raises(DemoteError) as caught:
        retire_due(passed, NOW, 3, 90)
    assert (caught.value.code, caught.value.field) == (code, "demotion_times_ns")


def test_the_demotion_causes_are_closed_and_an_entry_is_frozen() -> None:
    """Mutant: a third cause or a renamed one, a time of 0 refused (``< 0`` changed to ``<= 0``),
    a field renamed, or the record no longer frozen.
    """
    assert [cause.value for cause in DemotionCause] == ["TRIGGER", "REFUSAL"]
    entry = DemotionEntry(0, TRIGGER)
    assert (entry.at_ns, entry.cause) == (0, TRIGGER)
    assert tuple(field.name for field in fields(DemotionEntry)) == ("at_ns", "cause")
    attribute = "at_ns"
    with pytest.raises(FrozenInstanceError):
        setattr(entry, attribute, 1)


# A DemotionEntry that construction refuses: (id, at_ns, cause, field, mutant).
ENTRY_REFUSALS: Final[tuple[tuple[str, Any, Any, str, str], ...]] = (
    ("negative-time", -1, TRIGGER, "at_ns", "the range check of at_ns dropped"),
    ("bool-time", True, TRIGGER, "at_ns", "the exact int check of at_ns dropped (True read as 1)"),
    ("float-time", 1.0, TRIGGER, "at_ns", "the exact int check of at_ns dropped"),
    ("none-time", None, REFUSAL, "at_ns", "the at_ns check dropped"),
    (
        "text-cause",
        NOW,
        "TRIGGER",
        "cause",
        "the exact DemotionCause check dropped (its text 'TRIGGER' accepted)",
    ),
    ("none-cause", NOW, None, "cause", "the cause check dropped"),
    (
        "other-enum-cause",
        NOW,
        DemotionAction.OFF,
        "cause",
        "the cause checked as any StrEnum instead of exactly a DemotionCause",
    ),
)


@pytest.mark.parametrize(
    ("at_ns", "cause", "field", "mutant"),
    [row[1:] for row in ENTRY_REFUSALS],
    ids=[row[0] for row in ENTRY_REFUSALS],
)
def test_a_malformed_demotion_entry_is_refused_at_construction(
    at_ns: Any, cause: Any, field: str, mutant: str
) -> None:
    """Each row is refused with VALUE_INVALID naming its field; its mutant is in the row."""
    with pytest.raises(DemoteError) as caught:
        DemotionEntry(at_ns, cause)
    assert (caught.value.code, caught.value.field) == (DemoteRefusal.VALUE_INVALID, field), mutant


@dataclass(frozen=True, slots=True)
class _EntryLookAlike:
    """Not a ``DemotionEntry``, with the same fields and a valid content."""

    at_ns: int
    cause: DemotionCause


_TRIGGER_ENTRY: Final = DemotionEntry(NOW - DAY, TRIGGER)
_REFUSAL_ENTRY: Final = DemotionEntry(NOW - 2 * DAY, REFUSAL)
# A demotion history ``trigger_demotion_times`` refuses: (id, entries, mutant).
HISTORY_REFUSALS: Final[tuple[tuple[str, Any, str], ...]] = (
    ("list", [_TRIGGER_ENTRY], "the tuple check of entries dropped"),
    ("plain-pair", ((NOW - DAY, TRIGGER),), "the DemotionEntry type check dropped"),
    (
        "look-alike",
        (_EntryLookAlike(NOW - DAY, TRIGGER),),
        "the DemotionEntry type check dropped (a look-alike record counts)",
    ),
    (
        "forced-negative-time",
        (_forced(_TRIGGER_ENTRY, "at_ns", -1),),
        "the at_ns re-check dropped (a time changed after construction counts)",
    ),
    (
        "forced-bool-time",
        (_forced(_TRIGGER_ENTRY, "at_ns", value=True),),
        "the exact int re-check of at_ns dropped (True counts as 1)",
    ),
    (
        "forced-text-cause",
        (_forced(_TRIGGER_ENTRY, "cause", "TRIGGER"),),
        "the exact DemotionCause re-check dropped (the text equals the member and counts)",
    ),
    (
        "forced-none-cause",
        (_forced(_TRIGGER_ENTRY, "cause", None),),
        "the cause re-check dropped (None silently read as no TRIGGER)",
    ),
    (
        "forced-refusal-time",
        (_TRIGGER_ENTRY, _forced(_REFUSAL_ENTRY, "at_ns", -1)),
        "only TRIGGER entries checked (a malformed REFUSAL entry skipped)",
    ),
)


@pytest.mark.parametrize(
    ("entries", "mutant"),
    [row[1:] for row in HISTORY_REFUSALS],
    ids=[row[0] for row in HISTORY_REFUSALS],
)
def test_a_malformed_retirement_history_is_refused(entries: Any, mutant: str) -> None:
    """Each row is refused with VALUE_INVALID on ``entries``; its mutant is in the row."""
    with pytest.raises(DemoteError) as caught:
        trigger_demotion_times(entries)
    assert (caught.value.code, caught.value.field) == (
        DemoteRefusal.VALUE_INVALID,
        "entries",
    ), mutant


_FLAG_BAD: Final[tuple[tuple[str, Any], ...]] = (
    ("int-one", 1),
    ("int-zero", 0),
    ("none", None),
    ("text", "True"),
    ("empty", ""),
)


@pytest.mark.parametrize("current", ["PAPER", "RETIRED"])
@pytest.mark.parametrize("flag", [row[1] for row in _FLAG_BAD], ids=[row[0] for row in _FLAG_BAD])
def test_a_first_in_episode_flag_that_is_no_bool_is_refused(current: str, flag: Any) -> None:
    """Mutant: the flag read by truthiness (``1`` and ``"True"`` land, ``0``, ``None`` and ``""``
    hold), or RETIRED answered before the flag is checked (the RETIRED rows go RED).
    """
    with pytest.raises(DemoteError) as caught:
        refusal_episode_landing(current, first_in_episode=flag)
    assert (caught.value.code, caught.value.field) == (
        DemoteRefusal.VALUE_INVALID,
        "first_in_episode",
    )


@pytest.mark.parametrize("first", [True, False, 1], ids=["first", "later", "flag-int"])
@pytest.mark.parametrize(
    "current", [row[1] for row in _CURRENT_BAD], ids=[row[0] for row in _CURRENT_BAD]
)
def test_a_refusal_episode_outside_the_closed_stage_set_is_refused(
    current: Any, first: Any
) -> None:
    """No rung to land on (reading 6). Mutant: ``current`` parsed only when the version lands
    (the held path answers UNCHANGED at the raw value: the ``later`` rows go RED), parsed by
    case-folding, stripping or ``isinstance(str)``, or the flag checked before ``current`` (the
    ``flag-int`` rows then name ``first_in_episode``).
    """
    with pytest.raises(DemoteError) as caught:
        refusal_episode_landing(current, first_in_episode=first)
    assert (caught.value.code, caught.value.field) == (DemoteRefusal.VALUE_INVALID, "current")


def test_first_in_episode_is_keyword_only_without_a_default() -> None:
    """Mutant: a default restored on ``first_in_episode`` (a call that forgets the flag would
    then land or hold silently), or the flag made positional.
    """
    parameter = inspect.signature(refusal_episode_landing).parameters["first_in_episode"]
    assert parameter.kind is inspect.Parameter.KEYWORD_ONLY
    assert parameter.default is inspect.Parameter.empty
