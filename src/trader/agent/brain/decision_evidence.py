"""Borrow original decision-time DATA; no accepted order or learning authority.

The caller still owns the accepted-entry/intent/trade-completion joins. This
reader neither normalizes P14 records nor replaces missing historical facts
with present settings, statistics, clocks or a single invented weight hash.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

from trader.agent.brain.daily_snapshots import (
    DailySnapshotRefusedError,
    eligible_snapshot_entries,
)
from trader.agent.brain.final_labels import final_subjects
from trader.agent.brain.labels import LabelRefusedError
from trader.agent.brain.pool import PoolRefusedError, original_call_plan
from trader_domain.brain_records import (
    AiCallPlannedRecord,
    AiCallRecord,
    AiCallRecordV3,
    AiCallRecordV4,
    AiDispatchRecord,
    AiDispatchRecordV3,
    AiInvocationRecordV3,
    CalibrationSnapshotRecord,
    CalibrationSnapshotRecordV2,
    CandidateRecord,
    CycleStartedRecordV3,
    DecisionRecordV3,
    EpisodeOpenedRecord,
    JournalEntry,
    WeightSnapshotRecord,
    WeightSnapshotRecordV2,
)
from trader_domain.brain_wire import CallPurpose

if TYPE_CHECKING:
    from trader.agent.brain.journal import BrainJournal
    from trader.agent.brain.labels import PackLoader
    from trader_domain.brain_outputs import DecisionV1, DecisionV2
    from trader_domain.brain_pack import EvidencePack


@dataclass(frozen=True, slots=True, repr=False)
class OriginalDecisionFactUnknown:
    request_id: str
    reason: Literal["INVOCATION_UNAVAILABLE", "COMPLETION_UNAVAILABLE"]


@dataclass(frozen=True, slots=True, repr=False)
class OriginalDecisionEvidence:
    """Immutable borrowed records and original pack, including original raw outputs.

    ``snapshots`` preserves independent roles/horizons and physical publication
    order. Legacy V1 publications still have no exchange-publication observation;
    their absent facts remain absent for the downstream normalizer.
    """

    decision: JournalEntry
    started: JournalEntry
    opening: JournalEntry
    candidate: JournalEntry
    pack: EvidencePack
    prefix: tuple[JournalEntry, ...]
    plans: tuple[JournalEntry, ...]
    dispatches: tuple[JournalEntry, ...]
    invocations: tuple[JournalEntry, ...]
    calls: tuple[JournalEntry, ...]
    unknown: tuple[OriginalDecisionFactUnknown, ...]
    snapshots: tuple[JournalEntry, ...] | None
    snapshot_cut_exch_ms: int | None
    snapshot_reason: str | None
    answer: DecisionV1 | DecisionV2
    final_call: JournalEntry


@dataclass(frozen=True, slots=True)
class _Calls:
    plans: tuple[JournalEntry, ...]
    dispatches: tuple[JournalEntry, ...]
    invocations: tuple[JournalEntry, ...]
    calls: tuple[JournalEntry, ...]
    unknown: tuple[OriginalDecisionFactUnknown, ...]


def _call_in_scope(entry: JournalEntry, opening: EpisodeOpenedRecord) -> bool:
    row = entry.record
    if isinstance(row, AiCallRecordV3):
        return row.cycle_id == opening.cycle_id and row.episode_id in (None, opening.episode_id)
    if isinstance(row, AiCallRecordV4) and isinstance(row.dispatch, AiDispatchRecordV3):
        return row.dispatch.cycle_id == opening.cycle_id and row.dispatch.episode_id in (
            None,
            opening.episode_id,
        )
    return False


def _calls(  # noqa: C901, PLR0911 -- One original physical binding join keeps refusals and explicit unknown separate.
    prefix: tuple[JournalEntry, ...], started: JournalEntry, opening: JournalEntry
) -> _Calls | None:
    opened = opening.record
    if not isinstance(opened, EpisodeOpenedRecord):
        return None
    if any(
        isinstance(entry.record, (AiCallRecord, AiDispatchRecord))
        and entry.record.purpose is CallPurpose.DECISION
        and entry.record.cycle_id == opened.cycle_id
        and entry.record.episode_id in (None, opened.episode_id)
        for entry in prefix
    ):
        return None
    plans = tuple(
        entry
        for entry in prefix
        if isinstance(entry.record, AiCallPlannedRecord)
        and entry.record.started_record_hash == started.record_hash
        and entry.record.episode_opened_record_hash in (None, opening.record_hash)
    )
    if any(
        isinstance(entry.record, AiCallPlannedRecord)
        and (
            entry.record.request.cycle_id != opened.cycle_id
            or entry.record.request.pack_sha256 != opened.pack_sha256
            or entry.record.request.pack_ref != opened.pack_ref
            or entry.record.episode_id not in (None, opened.episode_id)
        )
        for entry in plans
    ):
        return None
    planned = {entry.record_hash: entry for entry in plans}
    dispatches = tuple(
        entry
        for entry in prefix
        if isinstance(entry.record, AiDispatchRecordV3)
        and entry.record.cycle_id == opened.cycle_id
        and entry.record.episode_id in (None, opened.episode_id)
    )
    if any(
        isinstance(entry.record, AiDispatchRecordV3)
        and entry.record.planned_record_hash not in planned
        for entry in dispatches
    ):
        return None
    debited = {entry.record_hash: entry for entry in dispatches}
    invocations = tuple(
        entry
        for entry in prefix
        if isinstance(entry.record, AiInvocationRecordV3)
        and entry.record.context.dispatch_record_hash in debited
    )
    calls = tuple(entry for entry in prefix if _call_in_scope(entry, opened))
    positions = {entry.record_hash: position for position, entry in enumerate(prefix)}
    completed: set[str] = set()
    unknown: list[OriginalDecisionFactUnknown] = []
    for entry in calls:
        call = entry.record
        if not isinstance(call, (AiCallRecordV3, AiCallRecordV4)):
            return None
        debit = debited.get(call.dispatch_record_hash)
        if debit is None:
            return None
        if not isinstance(debit.record, AiDispatchRecordV3):
            return None
        plan = planned[debit.record.planned_record_hash]
        original = original_call_plan(call, debit, plan)
        if not (
            positions[plan.record_hash]
            < positions[debit.record_hash]
            < positions[entry.record_hash]
        ):
            return None
        matches = tuple(
            row
            for row in invocations
            if isinstance(row.record, AiInvocationRecordV3)
            and row.record.request_id == call.request_id
            and row.record.context.dispatch_record_hash == debit.record_hash
        )
        if len(matches) > 1 or call.request_id in completed:
            return None
        completed.add(call.request_id)
        if not matches:
            unknown.append(OriginalDecisionFactUnknown(call.request_id, "INVOCATION_UNAVAILABLE"))
            continue
        invoked = matches[0]
        invocation = invoked.record
        if not isinstance(invocation, AiInvocationRecordV3) or (
            invocation.context.request_sha256 != original.request_sha256
            or invocation.context.dispatch_record_hash != debit.record_hash
            or invocation.context.scope_record_hash
            != (
                started.record_hash if original.episode_id is None else opened.candidate_record_hash
            )
            or invocation.context.expected_charter_sha256 != debit.record.charter_sha256
            or (
                invocation.context.provider_id,
                invocation.context.episode_id,
                invocation.context.output_schema_id,
                invocation.context.deadline_utc_ns,
                invocation.context.probe_only,
            )
            != (
                original.provider_id,
                original.episode_id,
                original.request.output_schema_id,
                original.request.deadline_utc_ns,
                False,
            )
            or not positions[plan.record_hash]
            < positions[debit.record_hash]
            < positions[invoked.record_hash]
            < positions[entry.record_hash]
        ):
            return None
    # An absent result is UNKNOWN, never a zero-latency/zero-weight role row.
    unknown.extend(
        OriginalDecisionFactUnknown(entry.record.request.request_id, "COMPLETION_UNAVAILABLE")
        for entry in plans
        if isinstance(entry.record, AiCallPlannedRecord)
        and entry.record.request.request_id not in completed
    )
    return _Calls(plans, dispatches, invocations, calls, tuple(unknown))


def _snapshots(
    prefix: tuple[JournalEntry, ...], start: CycleStartedRecordV3, pack: EvidencePack
) -> tuple[tuple[JournalEntry, ...] | None, int | None, str | None]:
    cut = start.started.exchange_ms
    if cut is None:
        return None, None, "DECISION_START_EXCHANGE_TIME_UNAVAILABLE"
    selected = eligible_snapshot_entries(prefix, as_of_ms=cut)
    snapshots = tuple(
        entry
        for entry in selected
        if isinstance(
            entry.record,
            (
                WeightSnapshotRecord,
                WeightSnapshotRecordV2,
                CalibrationSnapshotRecord,
                CalibrationSnapshotRecordV2,
            ),
        )
        and entry.record.snapshot.as_of_ms <= min(cut, pack.as_of_exch_ms)
        and entry.record.at_utc_ns <= start.at_utc_ns
    )
    if not snapshots:
        reason = "DECISION_SNAPSHOTS_UNAVAILABLE"
    elif not any(
        isinstance(entry.record, (CalibrationSnapshotRecord, CalibrationSnapshotRecordV2))
        for entry in snapshots
    ):
        reason = "DECISION_CALIBRATION_UNAVAILABLE"
    elif not any(
        isinstance(entry.record, (WeightSnapshotRecord, WeightSnapshotRecordV2))
        for entry in snapshots
    ):
        reason = "DECISION_WEIGHTS_UNAVAILABLE"
    else:
        reason = None
    return snapshots, cut, reason


class OriginalDecisionEvidenceReader:
    """Read one original physical prefix through the same journal and PackStore.get."""

    def __init__(self, journal: BrainJournal, load_pack: PackLoader) -> None:
        self._journal = journal
        self._load_pack = load_pack

    def get(
        self, decision_record_hash: str, *, decision_id: str | None = None
    ) -> OriginalDecisionEvidence | None:
        """Missing/unsupported/incomplete evidence is unavailable, without backfill.

        Journal/pack I/O failures remain visible through their existing owners.
        Nothing is appended, cached, normalized, recalled or authorized here.
        """
        entries = self._journal.replay()
        matches = tuple(
            (position, entry)
            for position, entry in enumerate(entries)
            if entry.record_hash == decision_record_hash
        )
        if len(matches) != 1:
            return None
        position, decision = matches[0]
        if not isinstance(decision.record, DecisionRecordV3) or (
            decision_id is not None and decision_id != decision.record.decision_id
        ):
            return None
        prefix = entries[: position + 1]
        try:
            return self._original(prefix, decision)
        except (LabelRefusedError, PoolRefusedError, DailySnapshotRefusedError):
            return None

    def _original(
        self, prefix: tuple[JournalEntry, ...], decision: JournalEntry
    ) -> OriginalDecisionEvidence | None:
        subjects = final_subjects(prefix, self._load_pack).subjects
        matches = tuple(
            subject for subject in subjects if subject.decision_record_hash == decision.record_hash
        )
        if len(matches) != 1:
            return None
        subject = matches[0]
        by_hash = {entry.record_hash: entry for entry in prefix}
        opening = by_hash[subject.decision.episode_opened_record_hash]
        if not isinstance(opening.record, EpisodeOpenedRecord):
            return None
        started = by_hash[opening.record.started_record_hash]
        candidate = by_hash[opening.record.candidate_record_hash]
        if not isinstance(started.record, CycleStartedRecordV3) or not isinstance(
            candidate.record, CandidateRecord
        ):
            return None
        calls = _calls(prefix, started, opening)
        if calls is None:
            return None
        index = next(
            i for i, entry in enumerate(prefix) if entry.record_hash == started.record_hash
        )
        snapshots, cut, reason = _snapshots(prefix[:index], started.record, subject.pack)
        return OriginalDecisionEvidence(
            decision,
            started,
            opening,
            candidate,
            subject.pack,
            prefix,
            calls.plans,
            calls.dispatches,
            calls.invocations,
            calls.calls,
            calls.unknown,
            snapshots,
            cut,
            reason,
            subject.answer,
            by_hash[subject.final_call_record_hash],
        )
