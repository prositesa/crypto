"""Original Core registration/ingest history, including actual reopen and UTC backstep.

The retune plans and terminal failures are synthetic research DATA. Actual Store
registration, FULL ingest and original verified cut readers are exercised; these
controls attest no successful execution, PAPER trade count or phase acceptance.
"""

from __future__ import annotations

import asyncio
from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.learn.test_retune_runtime import full_parameter_batch
from tests.unit.store.conftest import clock, data_dir
from tests.unit.store.test_lab import batch as other_batch
from tests.unit.store.test_lab import lab_owner
from trader.learn.retune import prepare_retune_batch, restore_retune_run
from trader.learn.retune_history import RetuneHistoryIncompleteError, history_for_verified_cut
from trader.store.audit_db import AuditContext, AuditLog
from trader.store.repos.lab import LabRepository
from trader.store.repos.learn_events import LearnEventsRepository
from trader.store.writer_thread import WriterThread
from trader_domain.clock import NS_PER_S
from trader_domain.lab_ledger import FailedTrial
from trader_domain.lab_retune_grid import RetuneGridPolicy
from trader_domain.lab_retune_plan import RetuneStudyPlan, plan_retune_study
from trader_domain.lab_retune_schedule import RetuneSchedulePolicy
from trader_domain.lab_spec import ExperimentSpec, TimeWindow
from trader_domain.risk_intent import RiskBook

if TYPE_CHECKING:
    from trader.store.repos.lab import RegisteredBatch
    from trader.store.repos.learn_events import LearnEventCut
    from trader_domain.clock import ManualClock

__all__ = ["clock", "data_dir", "lab_owner"]

_WAIT_NS = FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
_WINDOW_END_NS = 1_767_488_400 * NS_PER_S
_WEEK_NS = 604_800 * NS_PER_S
_DEADLINE_UTC_NS = 9_000_000_000_000_000_000


def deadline(owner: WriterThread) -> int:
    return owner.clock.monotonic_ns() + _WAIT_NS


def verified_cut(owner: WriterThread) -> LearnEventCut:
    return asyncio.run(LearnEventsRepository(owner).capture(deadline_ns=deadline(owner)))


def study_batch(
    window_end_ns: int, *, weekly: bool, lineage_id: str | None = None
) -> RegisteredBatch:
    original, baseline = full_parameter_batch(window_end_ns, _DEADLINE_UTC_NS)
    run = restore_retune_run(original)
    plan = run.plan
    if weekly:
        # Explicit synthetic L0 schedule inputs; no PAPER count is claimed here.
        due = plan_retune_study(
            lineage_id=plan.lineage_id,
            at_ns=window_end_ns,
            last_run_ns=None,
            new_trades=100,
            throttle=False,
            axes=run.grid.axes,
            design=plan.design,
            schedule_policy=RetuneSchedulePolicy(),
            grid_policy=RetuneGridPolicy(),
        )
        assert isinstance(due, RetuneStudyPlan)
        plan = due
    if lineage_id is not None:
        plan = replace(plan, lineage_id=lineage_id)
    experiment = ExperimentSpec.model_validate(
        dict(original.registration.experiment)
        | {
            "experiment_ref": plan.study_id,
            "window": TimeWindow(start_ns=plan.window_start_ns, end_ns=plan.window_end_ns),
        }
    )
    return prepare_retune_batch(
        plan=plan,
        grid=run.grid,
        experiment=experiment,
        context=original.jobs[0].context,
        shard=original.jobs[0].shard,
        statistical_policy=original.policy,
        deadline_utc_ns=original.deadline_utc_ns,
        baseline_parameters=baseline,
    )


def complete(repository: LabRepository, batch: RegisteredBatch) -> None:
    repository.ingest(
        batch.batch_id,
        tuple(
            FailedTrial(job=job, outcome="FAILED", reason="synthetic history failure")
            for job in batch.jobs
        ),
    )


def test_actual_verified_empty_core_history_is_distinct_from_allocation_failure(
    lab_owner: WriterThread,
) -> None:
    cut = verified_cut(lab_owner)

    result = history_for_verified_cut(
        LabRepository(lab_owner),
        "crp3_channel_breakout",
        cut=cut,
        max_history_batches=1,
        deadline_ns=deadline(lab_owner),
    )

    assert result.cut == cut
    assert result.registration_boundary is None
    assert result.registrations == ()
    assert result.latest_completed is None
    assert result.reserved_slots == ()
    assert result.consumed_slots == ()


def test_later_current_ingest_and_registration_do_not_change_original_cut_facts(
    lab_owner: WriterThread,
) -> None:
    repository = LabRepository(lab_owner)
    first = repository.register(study_batch(_WINDOW_END_NS, weekly=True))
    original = restore_retune_run(first)
    cut = verified_cut(lab_owner)
    complete(repository, first)
    second = repository.register(study_batch(_WINDOW_END_NS + _WEEK_NS, weekly=True))
    assert repository.get(first.batch_id).result is not None

    result = history_for_verified_cut(
        repository,
        original.plan.lineage_id,
        cut=cut,
        max_history_batches=8,
        deadline_ns=deadline(lab_owner),
    )

    assert tuple(item.run.batch for item in result.registrations) == (first,)
    assert result.registrations[0].ingest is None
    assert result.registrations[0].run.committed is None
    assert result.registrations[0].run.baseline_parameters == original.baseline_parameters
    assert result.latest_completed is None
    assert result.reserved_slots == (original.plan.slot_start_ns,)
    assert result.consumed_slots == ()
    current = history_for_verified_cut(
        repository,
        original.plan.lineage_id,
        cut=verified_cut(lab_owner),
        max_history_batches=8,
        deadline_ns=deadline(lab_owner),
    )
    assert tuple(item.run.batch for item in current.registrations) == (first, second)
    assert current.latest_completed is not None
    assert current.latest_completed.run.batch == first
    assert current.consumed_slots == (original.plan.slot_start_ns,)
    assert len(current.reserved_slots) == 2


def test_one_batch_old_cut_keeps_its_original_boundary_after_unrelated_commit_and_registration(
    lab_owner: WriterThread, clock: ManualClock
) -> None:
    repository = LabRepository(lab_owner)
    first = repository.register(study_batch(_WINDOW_END_NS, weekly=True))
    complete(repository, first)
    lab_owner.call(
        lambda writer: AuditLog(writer, clock).append(
            "SYNTHETIC_UNRELATED_RETUNE_HISTORY_COMMIT",
            {"synthetic": True},
            AuditContext("SYSTEM", "test.retune-history-cut", RiskBook.BACKTEST),
        ),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    cut = verified_cut(lab_owner)
    boundary = repository.recovery_boundary_at_cut(through_audit=cut.audit)
    assert boundary is not None
    assert boundary.batch_id == first.batch_id
    assert boundary.audit_sequence < cut.audit.sequence
    lineage = restore_retune_run(first).plan.lineage_id
    before = history_for_verified_cut(
        repository, lineage, cut=cut, max_history_batches=1, deadline_ns=deadline(lab_owner)
    )
    assert before.registration_boundary == boundary
    assert tuple(item.run.batch for item in before.registrations) == (first,)
    assert before.latest_completed is not None
    assert before.latest_completed.run.batch == first
    later = repository.register(study_batch(_WINDOW_END_NS + _WEEK_NS, weekly=True))
    current = repository.recovery_boundary()
    assert current is not None
    assert current.batch_id == later.batch_id
    assert current.audit_sequence > cut.audit.sequence
    assert repository.recovery_boundary_at_cut(through_audit=cut.audit) == boundary
    after = history_for_verified_cut(
        repository, lineage, cut=cut, max_history_batches=1, deadline_ns=deadline(lab_owner)
    )
    assert after == before
    assert after.registration_boundary == boundary


def test_latest_original_ingest_uses_audit_order_and_preserves_backstep_through_reopen(
    lab_owner: WriterThread, clock: ManualClock
) -> None:
    repository = LabRepository(lab_owner)
    first = repository.register(study_batch(_WINDOW_END_NS, weekly=True))
    second = repository.register(study_batch(_WINDOW_END_NS + _WEEK_NS, weekly=True))
    lineage = restore_retune_run(first).plan.lineage_id
    started = clock.now_utc_ns()
    clock.advance_ns(100)
    complete(repository, second)
    clock.step_utc_ns(-50)
    complete(repository, first)
    cut = verified_cut(lab_owner)

    before = history_for_verified_cut(
        repository, lineage, cut=cut, max_history_batches=8, deadline_ns=deadline(lab_owner)
    )

    first_item, second_item = before.registrations
    assert first_item.ingest is not None
    assert second_item.ingest is not None
    assert first_item.ingest.ingested_utc_ns == started + 50
    assert second_item.ingest.ingested_utc_ns == started + 100
    assert first_item.ingest.ingest_audit.sequence > second_item.ingest.ingest_audit.sequence
    assert before.latest_completed == first_item
    assert before.latest_completed is not None
    assert before.latest_completed.run.batch == first
    assert len(before.consumed_slots) == 2
    settings = lab_owner.settings
    lab_owner.close()
    reopened = WriterThread(settings, clock)
    try:
        after = history_for_verified_cut(
            LabRepository(reopened),
            lineage,
            cut=cut,
            max_history_batches=8,
            deadline_ns=deadline(reopened),
        )
        assert after == before
    finally:
        reopened.close()


def test_all_scanned_registrations_consume_the_actual_history_budget(
    lab_owner: WriterThread,
) -> None:
    repository = LabRepository(lab_owner)
    repository.register(other_batch())
    wanted = repository.register(study_batch(_WINDOW_END_NS, weekly=True))
    lineage = restore_retune_run(wanted).plan.lineage_id
    cut = verified_cut(lab_owner)

    with pytest.raises(RetuneHistoryIncompleteError, match="ALLOCATION_EXHAUSTED"):
        history_for_verified_cut(
            repository, lineage, cut=cut, max_history_batches=1, deadline_ns=deadline(lab_owner)
        )

    result = history_for_verified_cut(
        repository, lineage, cut=cut, max_history_batches=2, deadline_ns=deadline(lab_owner)
    )
    assert tuple(item.run.batch for item in result.registrations) == (wanted,)


def test_other_lineage_and_forced_plan_supply_no_invented_calendar_slot(
    lab_owner: WriterThread,
) -> None:
    repository = LabRepository(lab_owner)
    forced = repository.register(study_batch(_WINDOW_END_NS, weekly=False))
    repository.register(
        study_batch(
            _WINDOW_END_NS + _WEEK_NS,
            weekly=True,
            lineage_id="other_original_lineage",
        )
    )
    complete(repository, forced)
    lineage = restore_retune_run(forced).plan.lineage_id

    result = history_for_verified_cut(
        repository,
        lineage,
        cut=verified_cut(lab_owner),
        max_history_batches=8,
        deadline_ns=deadline(lab_owner),
    )

    assert tuple(item.run.batch for item in result.registrations) == (forced,)
    assert result.latest_completed is not None
    assert result.latest_completed.run.batch == forced
    assert result.latest_completed.ingest is not None
    assert result.reserved_slots == ()
    assert result.consumed_slots == ()


def test_history_keeps_the_original_monotonic_deadline_even_for_empty_history(
    lab_owner: WriterThread,
) -> None:
    cut = verified_cut(lab_owner)

    with pytest.raises(TimeoutError, match="RETUNE_HISTORY_DEADLINE_EXPIRED"):
        history_for_verified_cut(
            LabRepository(lab_owner),
            "crp3_channel_breakout",
            cut=cut,
            max_history_batches=1,
            deadline_ns=lab_owner.clock.monotonic_ns(),
        )
