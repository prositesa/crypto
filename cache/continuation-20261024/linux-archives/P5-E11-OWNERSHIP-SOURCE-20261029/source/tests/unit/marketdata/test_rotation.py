"""Rotation order and schedule (task T11): the old connection closes last, and only in order."""

import pytest

from trader.marketdata.rotation import (
    ROTATION_DEADLINE_NS,
    ROTATION_RETRY_NS,
    AbandonReason,
    RotationCycle,
    RotationOrderError,
    RotationSchedule,
    RotationStage,
)
from trader_domain.clock import NS_PER_S

T0 = 10_000 * NS_PER_S


def at(stage: RotationStage) -> RotationCycle:
    """A cycle advanced to ``stage`` by the legal steps."""
    cycle = RotationCycle(T0)
    steps = [
        (RotationStage.VERIFYING, cycle.replacement_live),
        (RotationStage.HANDOVER, cycle.canary_delivered),
        (RotationStage.RETIRING, cycle.handover_ready),
        (RotationStage.DONE, cycle.old_retired),
    ]
    for target, step in steps:
        if cycle.stage is stage:
            break
        step()
        assert cycle.stage is target
    return cycle


def stage_of(cycle: RotationCycle) -> RotationStage:
    return cycle.stage


def may_retire(cycle: RotationCycle) -> bool:
    return cycle.may_retire_old


def test_the_steps_follow_each_other_in_order() -> None:
    cycle = RotationCycle(T0)
    assert stage_of(cycle) is RotationStage.OPENING
    assert not may_retire(cycle)
    cycle.replacement_live()
    assert stage_of(cycle) is RotationStage.VERIFYING
    assert not may_retire(cycle)
    cycle.canary_delivered()
    assert stage_of(cycle) is RotationStage.HANDOVER
    assert not may_retire(cycle)
    cycle.handover_ready()
    assert stage_of(cycle) is RotationStage.RETIRING
    assert may_retire(cycle)  # only now may the old connection be closed
    cycle.old_retired()
    assert stage_of(cycle) is RotationStage.DONE
    assert cycle.finished
    assert not may_retire(cycle)


@pytest.mark.parametrize("stage", list(RotationStage))
def test_every_step_out_of_its_turn_is_refused_and_changes_nothing(stage: RotationStage) -> None:
    steps = {
        RotationStage.OPENING: "replacement_live",
        RotationStage.VERIFYING: "canary_delivered",
        RotationStage.HANDOVER: "handover_ready",
        RotationStage.RETIRING: "old_retired",
    }
    for turn, name in steps.items():
        if turn is stage:
            continue
        cycle = abandoned() if stage is RotationStage.ABANDONED else at(stage)
        before = cycle.stage
        with pytest.raises(RotationOrderError):
            getattr(cycle, name)()
        assert cycle.stage is before


def abandoned() -> RotationCycle:
    cycle = RotationCycle(T0)
    cycle.abandon(AbandonReason.NO_CANARY)
    return cycle


def test_the_old_connection_cannot_be_retired_before_the_replacement_has_delivered() -> None:
    for stage in (RotationStage.OPENING, RotationStage.VERIFYING, RotationStage.HANDOVER):
        cycle = at(stage)
        assert not cycle.may_retire_old
        with pytest.raises(RotationOrderError, match="taken in stage"):
            cycle.old_retired()


@pytest.mark.parametrize(
    "stage",
    [
        RotationStage.OPENING,
        RotationStage.VERIFYING,
        RotationStage.HANDOVER,
        RotationStage.RETIRING,
    ],
)
def test_a_rotation_can_be_given_up_at_any_stage_and_stays_given_up(stage: RotationStage) -> None:
    cycle = at(stage)
    cycle.abandon(AbandonReason.DEADLINE)
    assert cycle.stage is RotationStage.ABANDONED
    assert cycle.abandon_reason is AbandonReason.DEADLINE
    assert cycle.finished
    cycle.abandon(AbandonReason.STOPPED)  # idempotent: the first reason stays
    assert cycle.abandon_reason is AbandonReason.DEADLINE
    with pytest.raises(RotationOrderError):
        cycle.replacement_live()


def test_a_finished_rotation_cannot_be_given_up() -> None:
    cycle = at(RotationStage.DONE)
    with pytest.raises(RotationOrderError, match="finished"):
        cycle.abandon(AbandonReason.STOPPED)
    assert cycle.stage is RotationStage.DONE
    assert cycle.abandon_reason is None


def test_a_rotation_expires_only_after_its_deadline_and_only_while_unfinished() -> None:
    cycle = RotationCycle(T0)
    assert cycle.started_mono_ns == T0
    assert not cycle.expired(T0 + ROTATION_DEADLINE_NS)
    assert cycle.expired(T0 + ROTATION_DEADLINE_NS + 1)
    cycle.abandon(AbandonReason.DEADLINE)
    assert not cycle.expired(T0 + 10 * ROTATION_DEADLINE_NS)
    assert not at(RotationStage.DONE).expired(T0 + 10 * ROTATION_DEADLINE_NS)


def test_the_rotation_deadline_is_120_seconds_and_the_retry_is_300() -> None:
    """Review B-04 (T11-44): the test above builds its edge from the constant, not from the plan."""
    assert ROTATION_DEADLINE_NS == 120 * NS_PER_S
    assert ROTATION_RETRY_NS == 300 * NS_PER_S
    cycle = RotationCycle(T0)
    assert not cycle.expired(T0 + 120 * NS_PER_S)
    assert cycle.expired(T0 + 120 * NS_PER_S + 1)


# --- the schedule ------------------------------------------------------------------------------


def test_a_rotation_may_start_at_once_and_not_while_another_runs() -> None:
    schedule = RotationSchedule()
    assert schedule.may_start(T0)
    cycle = schedule.start(T0)
    assert schedule.active is cycle
    assert not schedule.may_start(T0 + 1)
    with pytest.raises(RotationOrderError, match="may not start"):
        schedule.start(T0 + 1)
    assert schedule.counters.started == 1


def test_a_finished_rotation_is_recorded_and_the_schedule_is_free_again() -> None:
    schedule = RotationSchedule()
    cycle = schedule.start(T0)
    for step in (
        cycle.replacement_live,
        cycle.canary_delivered,
        cycle.handover_ready,
        cycle.old_retired,
    ):
        step()
    schedule.finished(cycle, T0 + 5 * NS_PER_S)
    assert schedule.active is None
    assert schedule.may_start(T0 + 5 * NS_PER_S)  # a success has no waiting period
    assert (schedule.counters.started, schedule.counters.switched, schedule.counters.abandoned) == (
        1,
        1,
        0,
    )


def test_after_an_abandoned_rotation_the_link_waits_before_it_tries_again() -> None:
    schedule = RotationSchedule()
    cycle = schedule.start(T0)
    cycle.abandon(AbandonReason.CONNECT_FAILED)
    finished_at = T0 + 30 * NS_PER_S
    schedule.finished(cycle, finished_at)
    assert not schedule.may_start(finished_at)
    assert not schedule.may_start(finished_at + ROTATION_RETRY_NS - 1)
    assert schedule.may_start(finished_at + ROTATION_RETRY_NS)
    with pytest.raises(RotationOrderError):
        schedule.start(finished_at + 1)
    assert schedule.counters.abandoned == 1
    assert schedule.counters.switched == 0


@pytest.mark.parametrize(
    ("retry_after_s", "wait_s"),
    [(7200, 7200), (301, 301), (300, 300), (299, 300), (0, 300)],
)
def test_the_wait_after_an_abandoned_rotation_is_the_longer_of_five_minutes_and_its_retry_after(
    retry_after_s: int, wait_s: int
) -> None:
    """Hardening finding H3-F1: a ban answered to the replacement must hold the next try off."""
    schedule = RotationSchedule()
    cycle = schedule.start(T0)
    cycle.abandon(AbandonReason.CONNECT_FAILED)
    schedule.finished(cycle, T0, retry_after_s * NS_PER_S)
    assert not schedule.may_start(T0 + wait_s * NS_PER_S - 1)
    assert schedule.may_start(T0 + wait_s * NS_PER_S)


def test_a_switched_rotation_ignores_a_retry_wait_and_a_negative_one_is_refused() -> None:
    schedule = RotationSchedule()
    cycle = schedule.start(T0)
    for step in (
        cycle.replacement_live,
        cycle.canary_delivered,
        cycle.handover_ready,
        cycle.old_retired,
    ):
        step()
    schedule.finished(cycle, T0, 7200 * NS_PER_S)
    assert schedule.may_start(T0)
    cycle = schedule.start(T0)
    cycle.abandon(AbandonReason.STOPPED)
    with pytest.raises(ValueError, match="negative"):
        schedule.finished(cycle, T0, -1)


def test_only_the_active_finished_rotation_can_be_recorded() -> None:
    schedule = RotationSchedule()
    cycle = schedule.start(T0)
    with pytest.raises(RotationOrderError, match="finished"):
        schedule.finished(cycle, T0 + 1)  # still running
    cycle.abandon(AbandonReason.STOPPED)
    with pytest.raises(RotationOrderError):
        schedule.finished(RotationCycle(T0), T0 + 1)  # not the active one
    schedule.finished(cycle, T0 + 1)
    with pytest.raises(RotationOrderError):
        schedule.finished(cycle, T0 + 2)  # recorded once
