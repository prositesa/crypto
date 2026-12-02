"""Plan a forced re-tune from an original audited STATE -> THROTTLED effect.

The effect timestamp is ChangeRecord.effect_ns: apply_change also records it as
AdaptationSet.created_utc_ns. Publication and observation timestamps are not inputs
to the study window. This positive path supplies no calendar or trade-count facts.

Registration membership is bounded by the original source audit cut and the initial
recovery boundary. Returned BatchProgress contains current stages/results for resume,
not historical completion facts. A NewPlanCandidate is neither registration nor an
atomic reservation: the actual scheduler/registration owner still serializes start.
No state publication, dispatcher, ledger, current-manifest inference or writer lives here.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from trader.learn.retune import restore_retune_run
from trader_domain.lab_ledger import MAX_GRID_POINTS
from trader_domain.lab_retune_design import check_design_consistency
from trader_domain.lab_retune_grid import retune_grid
from trader_domain.lab_retune_plan import RetuneStudyPlan
from trader_domain.lab_retune_schedule import RetuneReason
from trader_domain.lab_vocab import INT64_MAX
from trader_domain.learn_adapt import RuleState

if TYPE_CHECKING:
    from collections.abc import Iterable

    from trader.store.repos.lab import BatchCursor, BatchProgress, LabRepository
    from trader.store.repos.learn_events import LearnEvent, LearnEventCut
    from trader_domain.lab_retune_design import RetuneStudyDesign
    from trader_domain.lab_retune_grid import RetuneAxis, RetuneGrid, RetuneGridPolicy
    from trader_domain.lab_retune_schedule import RetuneSchedulePolicy


class RetuneHistoryIncompleteError(RuntimeError):
    """The original registration prefix did not fit the admitted read allocation."""


@dataclass(frozen=True, slots=True, kw_only=True)
class NewPlanCandidate:
    event: LearnEvent
    cut: LearnEventCut
    registration_boundary: BatchCursor | None
    plan: RetuneStudyPlan
    grid: RetuneGrid


def _deadline(repository: LabRepository, deadline_ns: int) -> None:
    if type(deadline_ns) is not int or not 0 <= deadline_ns <= INT64_MAX:
        raise ValueError("RETUNE_TRIGGER_MONOTONIC_DEADLINE_REQUIRED")
    if repository.owner.clock.monotonic_ns() >= deadline_ns:
        raise TimeoutError("RETUNE_TRIGGER_DEADLINE_EXPIRED")


def _registered_event(
    event_id: str,
    cut: LearnEventCut,
    repository: LabRepository,
    max_history_batches: int,
    deadline_ns: int,
) -> tuple[BatchProgress | None, BatchCursor | None]:
    _deadline(repository, deadline_ns)
    boundary = repository.recovery_boundary()
    _deadline(repository, deadline_ns)
    if boundary is None:
        return None, None
    after = None
    remaining = max_history_batches
    while remaining:
        _deadline(repository, deadline_ns)
        page = repository.progress(
            limit=min(remaining, MAX_GRID_POINTS),
            pending_only=False,
            after=after,
            through=boundary,
        )
        _deadline(repository, deadline_ns)
        for progress in page:
            if progress.cursor.audit_sequence > cut.audit.sequence:
                return None, boundary
            source = progress.batch.source
            if source is not None and source.kind == "RETUNE_STUDY":
                run = restore_retune_run(progress.batch, progress.result)
                _deadline(repository, deadline_ns)
                if run.plan.source_event_ref == event_id:
                    return progress, boundary
        remaining -= len(page)
        if not page or page[-1].cursor == boundary:
            return None, boundary
        after = page[-1].cursor
    raise RetuneHistoryIncompleteError("RETUNE_REGISTRATION_HISTORY_ALLOCATION_EXHAUSTED")


# Original event/cut, study policies and independent read budgets remain explicit.
def produce_forced_retune(  # noqa: PLR0913
    event: LearnEvent,
    *,
    cut: LearnEventCut,
    repository: LabRepository,
    axes: Iterable[RetuneAxis],
    design: RetuneStudyDesign,
    grid_policy: RetuneGridPolicy,
    schedule_policy: RetuneSchedulePolicy,
    max_history_batches: int,
    deadline_ns: int,
) -> NewPlanCandidate | BatchProgress | None:
    """Return a new forced plan or the original registered batch to resume.

    The caller supplies the original audited event/cut and admitted parameters and
    policies. Legacy registrations without source_event_ref establish no association.
    The required monotonic deadline is a work budget, never the event's effect time.
    """
    _deadline(repository, deadline_ns)
    if type(max_history_batches) is not int or not 0 < max_history_batches <= INT64_MAX:
        raise ValueError("RETUNE_REGISTRATION_HISTORY_ALLOCATION_REQUIRED")
    cell, change = event.cell_change, event.change
    if (
        cell is None
        or change is None
        or cell.field != "STATE"
        or cell.new_state is not RuleState.THROTTLED
    ):
        return None
    registered, boundary = _registered_event(
        event.event_id, cut, repository, max_history_batches, deadline_ns
    )
    if registered is not None:
        return registered
    check_design_consistency(design, grid_policy=grid_policy, schedule_policy=schedule_policy)
    _deadline(repository, deadline_ns)
    grid = retune_grid(axes, grid_policy)
    _deadline(repository, deadline_ns)
    # The forced event carries no calendar-slot fact; THROTTLE accepts an absent slot.
    plan = RetuneStudyPlan(
        lineage_id=cell.cell.lineage_id,
        reason=RetuneReason.THROTTLE,
        slot_start_ns=None,
        window_end_ns=change.effect_ns,
        design=design,
        candidate_ids=tuple(candidate.candidate_id for candidate in grid.candidates),
        status_quo_id=grid.status_quo.candidate_id,
        source_event_ref=event.event_id,
    )
    _deadline(repository, deadline_ns)
    return NewPlanCandidate(
        event=event, cut=cut, registration_boundary=boundary, plan=plan, grid=grid
    )
