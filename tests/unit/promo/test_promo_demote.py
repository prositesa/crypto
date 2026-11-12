"""The demotion tables, retirement and the re-promotion cooldown (plan 5.9, LR 8.5, LE13d).

Every control runs the product on a concrete input; its docstring names one mutant of the product
that turns it RED. The expected actions, keys, boundaries and stages are written out here from
plan 5.9 and LR 8.5, never read back from the product's own tables.
"""

import inspect
import operator
from dataclasses import fields, replace
from decimal import Context, Decimal
from itertools import combinations
from typing import Any, Final

import pytest
from hypothesis import given
from hypothesis import strategies as st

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
    DemotionDecision,
    DemotionFacts,
    DemotionPolicy,
    DemotionTrigger,
    StageDemotion,
    StageDemotionFacts,
    StageDemotionPolicy,
    StageTrigger,
    action_rank,
    demotion_decision,
    evidence_rows_after,
    repromotion_allowed,
    retire_due,
    stage_demotion,
    strictest,
    strictest_rung,
)
from trader_domain.promo_stage import (
    DemotionOutcome,
    DemotionTarget,
    RungAction,
    Stage,
    demotion_target,
)

SECOND: Final = 10**9
HOUR: Final = 3600 * SECOND
DAY: Final = 24 * HOUR
NOW: Final = 400 * DAY
POLICY: Final = DemotionPolicy(
    exec_incident_window_days=30,
    exec_incidents_max=1,
    role_quorum_max_hours=72,
    dq_max_hours=12,
)
POLICY_FIELDS: Final = (
    "exec_incident_window_days",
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
    slip_error=None,
    now_ns=NOW,
)
# The LR 8.5 facts, written out by hand: no family fact (reading 3, every row on every version).
STAGE_FACT_FIELDS: Final = (
    "drawdown_fraction",
    "expectancy_cusum_alarm",
    "exec_incident_times_ns",
    "protection_failure_count",
    "aal_below_full_since_ns",
    "dq_failing_since_ns",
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
    (StageTrigger.SLIP_ERROR, {"slip_error": Decimal("0.60")}, "slip_error_action"),
)
ONE: Final = RungAction.ONE_RUNG
PAPER: Final = RungAction.PAPER
RUNG_RANK: Final[dict[RungAction | None, int]] = {None: 0, ONE: 1, PAPER: 2}
STEP: Final = Context(prec=34)
"""One step beyond a Decimal threshold: ``next_plus`` / ``next_minus`` at 34 digits."""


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
        exec_incident_window_days=2,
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
        (DemotionPolicy, "exec_incident_window_days"),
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
    """
    with pytest.raises(DemoteError) as caught:
        demotion_decision(replace(QUIET, **change), POLICY)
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
    """Mutant: a key misspelt (``exec_incident.max``), a field renamed, or a row reordered.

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
        "exec_incident_window_days": "promo.demote.exec_incidents.window_days",
        "exec_incidents_max": "promo.demote.exec_incidents.max",
        "role_quorum_max_hours": "promo.demote.aal.max_hours",
        "dq_max_hours": "promo.demote.dq.max_hours",
    }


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
    ("slip-short", {"slip_error": OTHER_SLIP.next_minus(STEP)}, ()),
    ("slip-at", {"slip_error": OTHER_SLIP}, (_SLIP_ROW,)),
    ("slip-beyond", {"slip_error": OTHER_SLIP.next_plus(STEP)}, (_SLIP_ROW,)),
    ("slip-none", {"slip_error": None}, ()),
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
    LR 8.5 template value, or the ``None`` slippage error read as a measured value.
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
        ({"slip_error": 0.5}, "slip_error"),
        ({"slip_error": Decimal("-0.1")}, "slip_error"),
        ({"slip_error": Decimal("Infinity")}, "slip_error"),
        ({"now_ns": -1}, "now_ns"),
        ({"now_ns": True}, "now_ns"),
    ],
)
def test_a_malformed_stage_fact_is_refused(change: dict[str, Any], field: str) -> None:
    """Mutant: an exact-type or range check dropped (a float drawdown, a truthy 1, a negative
    count, or a ``True`` or negative AAL time read as long ago: the AAL row then fires on it).
    """
    with pytest.raises(DemoteError) as caught:
        stage_demotion(replace(STAGE_QUIET, **change), STAGE_POLICY)
    assert (caught.value.code, caught.value.field) == (DemoteRefusal.VALUE_INVALID, field)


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


# LR 8.5 then promo_stage.demotion_target, written out by hand: (current, facts, outcome, stage).
LANDINGS: Final[tuple[tuple[str, dict[str, Any], DemotionOutcome, Stage | None], ...]] = (
    ("CONTROLLED_LIVE", {"protection_failure_count": 1}, DemotionOutcome.MOVED, Stage.PAPER),
    ("SHADOW", {"dq_failing_since_ns": NOW - 13 * HOUR}, DemotionOutcome.MOVED, Stage.PAPER),
    ("PAPER", {"slip_error": Decimal("0.60")}, DemotionOutcome.MOVED, Stage.OBSERVE),
    (
        "FULL_LIVE",
        {"dq_failing_since_ns": NOW - 13 * HOUR},
        DemotionOutcome.UNDECIDED_FIRST_LIVE,
        None,
    ),
    ("FULL_LIVE", {"drawdown_fraction": Decimal("0.15")}, DemotionOutcome.MOVED, Stage.PAPER),
    ("OBSERVE", {"protection_failure_count": 1}, DemotionOutcome.UNCHANGED, Stage.OBSERVE),
)


@pytest.mark.parametrize(("current", "change", "outcome", "stage"), LANDINGS)
def test_the_rung_action_is_the_input_of_demotion_target(
    current: str, change: dict[str, Any], outcome: DemotionOutcome, stage: Stage | None
) -> None:
    """The producer of ``promo_stage.demotion_target``. Mutant: the result passes on the first
    fired action instead of the strictest (a hard drawdown at FULL_LIVE then lands on the
    undecided first-live rung instead of PAPER), or the protection row takes ONE_RUNG.
    """
    result = stage_demotion(replace(STAGE_QUIET, **change), STAGE_POLICY)
    assert result.action is not None
    assert demotion_target(current, result.action) == DemotionTarget(outcome, stage)
