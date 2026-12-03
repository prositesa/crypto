"""Positive weekly retune candidates from original bounded PAPER observations.

The caller supplies original verified-cut history and its scheduling UTC. A
threshold witness is a lower bound of distinct eligible trades, not complete
PAPER history. Exhausting stored training rows below that bound is INCOMPLETE.
This leaf reserves, registers, dispatches and publishes nothing; the original
scheduler owns concurrent start and recovery of returned registrations.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from trader_domain.lab_retune_design import check_design_consistency
from trader_domain.lab_retune_grid import retune_grid
from trader_domain.lab_retune_plan import RetuneNotDue, RetuneStudyPlan
from trader_domain.lab_retune_schedule import RetuneReason, latest_slot_ns, retune_due
from trader_domain.lab_vocab import INT64_MAX
from trader_domain.risk_intent import RiskBook

if TYPE_CHECKING:
    from collections.abc import Iterable

    from trader.learn.record.observations import PaperObservationReader
    from trader.learn.retune import RetuneRun
    from trader.learn.retune_history import RetuneHistory
    from trader_domain.lab_retune_design import RetuneStudyDesign
    from trader_domain.lab_retune_grid import RetuneAxis, RetuneGrid, RetuneGridPolicy
    from trader_domain.lab_retune_schedule import RetuneSchedulePolicy
    from trader_domain.learn_observations import AuditedPaperObservation


@dataclass(frozen=True, slots=True, kw_only=True)
class PeriodicTradeWitness:
    closed_after_utc_ns: int | None
    trades: tuple[AuditedPaperObservation, ...]
    scanned_rows: int
    training_cut_exhausted: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class NativeNewPlanCandidate:
    history: RetuneHistory
    at_ns: int
    plan: RetuneStudyPlan
    grid: RetuneGrid
    witness: PeriodicTradeWitness


@dataclass(frozen=True, slots=True, kw_only=True)
class PeriodicRetuneResume:
    history: RetuneHistory
    at_ns: int
    slot_start_ns: int
    runs: tuple[RetuneRun, ...]
    reason: RetuneReason | None
    """None is an existing pending reservation; already-run is an original receipt fact."""


@dataclass(frozen=True, slots=True, kw_only=True)
class PeriodicRetuneIncomplete:
    history: RetuneHistory
    at_ns: int
    slot_start_ns: int
    witness: PeriodicTradeWitness
    allocation_exhausted: bool


def _deadline(reader: PaperObservationReader, deadline_ns: int) -> None:
    if type(deadline_ns) is not int or not 0 <= deadline_ns <= INT64_MAX:
        raise ValueError("RETUNE_PERIODIC_ORIGINAL_DEADLINE_REQUIRED")
    if reader.clock.monotonic_ns() >= deadline_ns:
        raise TimeoutError("RETUNE_PERIODIC_ORIGINAL_DEADLINE_ENDED")


def _witness(  # noqa: PLR0913 -- Original cut, closed-time interval and independent scan/deadline inputs.
    reader: PaperObservationReader,
    history: RetuneHistory,
    *,
    lineage_id: str,
    slot: int,
    last_run_ns: int | None,
    threshold: int,
    max_scanned_rows: int,
    page_size: int,
    deadline_ns: int,
) -> PeriodicTradeWitness:
    trades: list[AuditedPaperObservation] = []
    identities: set[tuple[RiskBook, str]] = set()
    scanned, cursor, exhausted = 0, "", False
    while scanned < max_scanned_rows:
        _deadline(reader, deadline_ns)
        page = reader.paper_observations_page_at_audit_cut(
            book=RiskBook.PAPER,
            through_audit=history.cut.audit,
            deadline_ns=deadline_ns,
            after_id=cursor,
            limit=min(page_size, max_scanned_rows - scanned),
        )
        _deadline(reader, deadline_ns)
        scanned += page.scanned_count
        exhausted = not page.has_more
        for original in page.observations:
            _deadline(reader, deadline_ns)
            row = original.observation
            identity = row.book, row.trade_id
            if (
                row.lineage_id == lineage_id
                and (last_run_ns is None or row.closed_utc_ns > last_run_ns)
                and row.closed_utc_ns <= slot
                and identity not in identities
            ):
                identities.add(identity)
                trades.append(original)
                if len(trades) >= threshold:
                    return PeriodicTradeWitness(
                        closed_after_utc_ns=last_run_ns,
                        trades=tuple(trades),
                        scanned_rows=scanned,
                        training_cut_exhausted=exhausted,
                    )
        if exhausted or page.scanned_count == 0:
            break
        cursor = page.next_cursor
    return PeriodicTradeWitness(
        closed_after_utc_ns=last_run_ns,
        trades=tuple(trades),
        scanned_rows=scanned,
        training_cut_exhausted=exhausted,
    )


def produce_periodic_retune(  # noqa: PLR0913 -- Original history, policies and independent read allocations.
    history: RetuneHistory,
    observations: PaperObservationReader,
    *,
    lineage_id: str,
    at_ns: int,
    axes: Iterable[RetuneAxis],
    design: RetuneStudyDesign,
    grid_policy: RetuneGridPolicy,
    schedule_policy: RetuneSchedulePolicy,
    max_scanned_rows: int,
    page_size: int,
    deadline_ns: int,
) -> NativeNewPlanCandidate | PeriodicRetuneResume | PeriodicRetuneIncomplete | RetuneNotDue | None:
    """Read a threshold witness at the original Core cut, without a quiet-path claim.

    History must come from history_for_verified_cut for this original lineage.
    Native missing lineage stays unknown; no strategy/version spelling supplies
    it. UTC close filtering follows the original schedule contract verbatim;
    Core and PAPER audit sequences are never compared to one another.
    """
    _deadline(observations, deadline_ns)
    for count in (max_scanned_rows, page_size):
        if type(count) is not int or not 0 < count <= INT64_MAX:
            raise ValueError("RETUNE_PERIODIC_ORIGINAL_SCAN_ALLOCATION_REQUIRED")
    try:
        slot = latest_slot_ns(at_ns, schedule_policy)
    except ValueError:
        if 0 <= at_ns < schedule_policy.first_slot_ns:
            return None
        raise
    completed = history.latest_completed
    receipt = None if completed is None else completed.ingest
    last_run_ns = None if receipt is None else receipt.ingested_utc_ns
    current = tuple(item for item in history.registrations if item.run.plan.slot_start_ns == slot)
    already_run = last_run_ns is not None and last_run_ns >= slot
    if current:
        return PeriodicRetuneResume(
            history=history,
            at_ns=at_ns,
            slot_start_ns=slot,
            runs=tuple(item.run for item in current),
            reason=RetuneReason.SLOT_ALREADY_RUN
            if already_run or any(item.ingest is not None for item in current)
            else None,
        )
    if already_run and completed is not None:
        return PeriodicRetuneResume(
            history=history,
            at_ns=at_ns,
            slot_start_ns=slot,
            runs=(completed.run,),
            reason=RetuneReason.SLOT_ALREADY_RUN,
        )
    check_design_consistency(design, grid_policy=grid_policy, schedule_policy=schedule_policy)
    witness = _witness(
        observations,
        history,
        lineage_id=lineage_id,
        slot=slot,
        last_run_ns=last_run_ns,
        threshold=schedule_policy.min_new_trades,
        max_scanned_rows=max_scanned_rows,
        page_size=page_size,
        deadline_ns=deadline_ns,
    )
    _deadline(observations, deadline_ns)
    if len(witness.trades) < schedule_policy.min_new_trades:
        return PeriodicRetuneIncomplete(
            history=history,
            at_ns=at_ns,
            slot_start_ns=slot,
            witness=witness,
            allocation_exhausted=witness.scanned_rows >= max_scanned_rows
            and not witness.training_cut_exhausted,
        )
    due = retune_due(
        at_ns=at_ns,
        last_run_ns=last_run_ns,
        new_trades=len(witness.trades),
        throttle=False,
        policy=schedule_policy,
    )
    if not due.due:
        return RetuneNotDue(reason=due.reason, slot_start_ns=due.slot_start_ns)
    grid = retune_grid(axes, grid_policy)
    _deadline(observations, deadline_ns)
    plan = RetuneStudyPlan(
        lineage_id=lineage_id,
        reason=due.reason,
        slot_start_ns=slot,
        window_end_ns=slot,
        design=design,
        candidate_ids=tuple(candidate.candidate_id for candidate in grid.candidates),
        status_quo_id=grid.status_quo.candidate_id,
    )
    _deadline(observations, deadline_ns)
    return NativeNewPlanCandidate(
        history=history, at_ns=at_ns, plan=plan, grid=grid, witness=witness
    )
