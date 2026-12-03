"""Original retune registrations and ingest receipts at an already verified Core cut.

The caller supplies the LearnEventsRepository cut for this Core store. Empty
history is meaningful under that precondition; no dummy batch or unrelated
event read is used to authenticate immutable cut DATA again. This reader starts
no study and derives no trade counts, PAPER cuts or calendar facts from clocks.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from trader.learn.retune import restore_retune_run
from trader.learn.retune_trigger import RetuneHistoryIncompleteError
from trader_domain.lab_ledger import MAX_GRID_POINTS
from trader_domain.lab_vocab import INT64_MAX

if TYPE_CHECKING:
    from trader.learn.retune import RetuneRun
    from trader.store.repos.lab import BatchCursor, LabIngestReceipt, LabRepository
    from trader.store.repos.learn_events import LearnEventCut


__all__ = [
    "RetuneHistory",
    "RetuneHistoryIncompleteError",
    "RetuneHistoryItem",
    "history_for_verified_cut",
]


@dataclass(frozen=True, slots=True, kw_only=True)
class RetuneHistoryItem:
    run: RetuneRun
    registration_cursor: BatchCursor
    ingest: LabIngestReceipt | None


@dataclass(frozen=True, slots=True, kw_only=True)
class RetuneHistory:
    cut: LearnEventCut
    registration_boundary: BatchCursor | None
    registrations: tuple[RetuneHistoryItem, ...]
    latest_completed: RetuneHistoryItem | None
    reserved_slots: tuple[int, ...]
    consumed_slots: tuple[int, ...]


def _deadline(repository: LabRepository, deadline_ns: int) -> None:
    if type(deadline_ns) is not int or not 0 <= deadline_ns <= INT64_MAX:
        raise ValueError("RETUNE_HISTORY_MONOTONIC_DEADLINE_REQUIRED")
    if repository.owner.clock.monotonic_ns() >= deadline_ns:
        raise TimeoutError("RETUNE_HISTORY_DEADLINE_EXPIRED")


def _snapshot(
    repository: LabRepository,
    cut: LearnEventCut,
    boundary: BatchCursor | None,
    items: list[RetuneHistoryItem],
    deadline_ns: int,
) -> RetuneHistory:
    latest: RetuneHistoryItem | None = None
    reserved: set[int] = set()
    consumed: set[int] = set()
    for item in items:
        slot = item.run.plan.slot_start_ns
        if slot is not None:
            reserved.add(slot)
        if item.ingest is not None:
            if slot is not None:
                consumed.add(slot)
            if latest is None or (
                latest.ingest is not None
                and item.ingest.ingest_audit.sequence > latest.ingest.ingest_audit.sequence
            ):
                latest = item
    result = RetuneHistory(
        cut=cut,
        registration_boundary=boundary,
        registrations=tuple(items),
        latest_completed=latest,
        reserved_slots=tuple(sorted(reserved)),
        consumed_slots=tuple(sorted(consumed)),
    )
    _deadline(repository, deadline_ns)
    return result


def history_for_verified_cut(
    repository: LabRepository,
    lineage_id: str,
    *,
    cut: LearnEventCut,
    max_history_batches: int,
    deadline_ns: int,
) -> RetuneHistory:
    """Read one complete bounded registration prefix and its original as-cut ingests.

    Every scanned registration consumes allocation, including other lineages and
    non-retune batches. A pending registration reserves only its recorded slot;
    consumption requires its own original LAB_INGESTED receipt at this cut.
    latest_completed uses Core ingest audit order, preserving every original UTC.
    """
    _deadline(repository, deadline_ns)
    if type(lineage_id) is not str or not lineage_id:
        raise ValueError("RETUNE_HISTORY_LINEAGE_REQUIRED")
    if type(max_history_batches) is not int or not 0 < max_history_batches <= INT64_MAX:
        raise ValueError("RETUNE_HISTORY_ALLOCATION_REQUIRED")
    if cut.audit.database_name != "core.db":
        raise ValueError("RETUNE_HISTORY_CORE_AUDIT_CUT_REQUIRED")
    boundary = repository.recovery_boundary()
    _deadline(repository, deadline_ns)
    items: list[RetuneHistoryItem] = []
    if boundary is None:
        return _snapshot(repository, cut, boundary, items, deadline_ns)
    after = None
    remaining = max_history_batches
    while remaining:
        limit = min(remaining, MAX_GRID_POINTS)
        _deadline(repository, deadline_ns)
        page = repository.progress(limit=limit, pending_only=False, after=after, through=boundary)
        _deadline(repository, deadline_ns)
        remaining -= len(page)
        for progress in page:
            if progress.cursor.audit_sequence > cut.audit.sequence:
                return _snapshot(repository, cut, boundary, items, deadline_ns)
            source = progress.batch.source
            if source is None or source.kind != "RETUNE_STUDY":
                continue
            _deadline(repository, deadline_ns)
            receipt = repository.ingest_at_cut(progress.batch.batch_id, through_audit=cut.audit)
            _deadline(repository, deadline_ns)
            run = restore_retune_run(progress.batch, None if receipt is None else receipt.result)
            _deadline(repository, deadline_ns)
            if run.plan.lineage_id == lineage_id:
                items.append(
                    RetuneHistoryItem(run=run, registration_cursor=progress.cursor, ingest=receipt)
                )
        if (
            not page
            or len(page) < limit
            or page[-1].cursor == boundary
            or page[-1].cursor.audit_sequence == cut.audit.sequence
        ):
            return _snapshot(repository, cut, boundary, items, deadline_ns)
        after = page[-1].cursor
    raise RetuneHistoryIncompleteError("RETUNE_REGISTRATION_HISTORY_ALLOCATION_EXHAUSTED")
