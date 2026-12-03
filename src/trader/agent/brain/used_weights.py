"""Capture original used weights before ENTRY; no financial or learning authority.

The artifact is new DATA produced from one original decision prefix. Its hash
identifies these bytes; it never substitutes for accepted-entry/native custody.
The ENTRY owner must retain the bytes and hash in the same durable FULL before
allowing a later close-to-example reader to use them.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from trader_domain.brain_catalog import Role
from trader_domain.brain_records import (
    AiCallPlannedRecord,
    AiCallRecordV3,
    AiCallRecordV4,
    AiDispatchRecordV3,
    AiInvocationRecordV3,
    CalibrationSnapshotRecord,
    CalibrationSnapshotRecordV2,
    CandidateRecord,
    CycleStartedRecordV3,
    DecisionRecordV3,
    JournalEntry,
    PoolRecord,
    WeightSnapshotRecord,
    WeightSnapshotRecordV2,
)
from trader_domain.brain_targets import TARGET_VERSION
from trader_domain.brain_used_weights import (
    ForecastUsedWeightsV1,
    UsedRecordRefV1,
    UsedRoleEvidenceV1,
    UsedWeightsBundleV1,
)

if TYPE_CHECKING:
    from trader.agent.brain.decision_evidence import (
        OriginalDecisionEvidence,
        OriginalDecisionEvidenceReader,
        OriginalDecisionFactUnknown,
    )


@dataclass(frozen=True, slots=True)
class UsedWeightsCapture:
    bundle: UsedWeightsBundleV1 | None
    reason: str | None
    unknown: tuple[OriginalDecisionFactUnknown, ...] = ()


class _UnavailableError(Exception):
    pass


def _ref(evidence: OriginalDecisionEvidence, entry: JournalEntry) -> UsedRecordRefV1:
    # The reader owns replay, chain validation, parsing and the immutable cut.
    index = next(
        (i for i, row in enumerate(evidence.prefix) if row.record_hash == entry.record_hash), None
    )
    if index is None:
        raise _UnavailableError("USED_WEIGHTS_ORIGINAL_REFERENCE_UNAVAILABLE")
    return UsedRecordRefV1(position=index, prev_hash=entry.prev_hash, record_hash=entry.record_hash)


def _snapshot_as_of(entry: JournalEntry) -> int:
    row = entry.record
    if not isinstance(
        row,
        (
            WeightSnapshotRecord,
            WeightSnapshotRecordV2,
            CalibrationSnapshotRecord,
            CalibrationSnapshotRecordV2,
        ),
    ):
        raise _UnavailableError("USED_WEIGHTS_SNAPSHOT_UNAVAILABLE")
    return row.snapshot.as_of_ms


def _snapshot(
    evidence: OriginalDecisionEvidence, horizon: int
) -> tuple[JournalEntry, JournalEntry]:
    snapshots = evidence.snapshots
    if snapshots is None or evidence.snapshot_reason is not None:
        raise _UnavailableError(evidence.snapshot_reason or "USED_WEIGHTS_SNAPSHOTS_UNAVAILABLE")
    weights = tuple(
        entry
        for entry in snapshots
        if isinstance(entry.record, (WeightSnapshotRecord, WeightSnapshotRecordV2))
        and (
            entry.record.snapshot.role,
            entry.record.snapshot.target_version,
            entry.record.snapshot.horizon_s,
        )
        == (Role.FORECASTER, TARGET_VERSION, horizon)
    )
    calibrations = tuple(
        entry
        for entry in snapshots
        if isinstance(entry.record, (CalibrationSnapshotRecord, CalibrationSnapshotRecordV2))
    )
    if not weights or not calibrations:
        raise _UnavailableError("USED_WEIGHTS_HORIZON_SNAPSHOT_UNAVAILABLE")
    # Exactly the existing pool owner's selection rule: latest payload as-of,
    # then latest physical eligible publication on ties. Never present settings.
    weight = max(reversed(weights), key=_snapshot_as_of)
    calibration = max(reversed(calibrations), key=_snapshot_as_of)
    return weight, calibration


def _horizons(evidence: OriginalDecisionEvidence) -> tuple[ForecastUsedWeightsV1, ...]:
    start, candidate = evidence.started.record, evidence.candidate.record
    if not isinstance(start, CycleStartedRecordV3) or not isinstance(candidate, CandidateRecord):
        raise _UnavailableError("USED_WEIGHTS_ORIGINAL_SCOPE_UNAVAILABLE")
    result: list[ForecastUsedWeightsV1] = []
    for horizon in start.horizons_s:
        matches = tuple(
            entry
            for entry in evidence.prefix
            if isinstance(entry.record, PoolRecord)
            and (
                entry.record.cycle_id,
                entry.record.pool.pack_ref,
                entry.record.pool.symbol,
                entry.record.pool.horizon_s,
            )
            == (start.cycle_id, evidence.pack.pack_ref, candidate.symbol, horizon)
        )
        if len(matches) != 1:
            raise _UnavailableError("USED_WEIGHTS_ORIGINAL_POOL_UNAVAILABLE")
        pooled = matches[0]
        if not isinstance(pooled.record, PoolRecord):
            raise _UnavailableError("USED_WEIGHTS_ORIGINAL_POOL_UNAVAILABLE")
        weight, calibration = _snapshot(evidence, horizon)
        if not (
            _ref(evidence, weight).position
            < _ref(evidence, evidence.started).position
            < _ref(evidence, pooled).position
            < _ref(evidence, evidence.candidate).position
        ):
            raise _UnavailableError("USED_WEIGHTS_ORIGINAL_POOL_ORDER_UNAVAILABLE")
        weights, calibrated = weight.record, calibration.record
        if not isinstance(
            weights, (WeightSnapshotRecord, WeightSnapshotRecordV2)
        ) or not isinstance(calibrated, (CalibrationSnapshotRecord, CalibrationSnapshotRecordV2)):
            raise _UnavailableError("USED_WEIGHTS_SNAPSHOT_UNAVAILABLE")
        result.append(
            ForecastUsedWeightsV1(
                horizon_s=horizon,
                candidate_pool=pooled.record.pool_sha256 == candidate.pool_sha256,
                weight_record=_ref(evidence, weight),
                weight_snapshot_sha256=weights.snapshot_sha256,
                weight_snapshot=weights.snapshot,
                calibration_record=_ref(evidence, calibration),
                calibration_snapshot_sha256=calibrated.snapshot_sha256,
                pool_record=_ref(evidence, pooled),
                pool_sha256=pooled.record.pool_sha256,
                recorded_pool=pooled.record.pool,
            )
        )
    return tuple(result)


def _roles(evidence: OriginalDecisionEvidence) -> tuple[UsedRoleEvidenceV1, ...]:
    result: list[UsedRoleEvidenceV1] = []
    for entry in evidence.calls:
        call = entry.record
        if not isinstance(call, (AiCallRecordV3, AiCallRecordV4)):
            raise _UnavailableError("USED_WEIGHTS_ORIGINAL_CALL_UNAVAILABLE")
        dispatch = next(
            (row for row in evidence.dispatches if row.record_hash == call.dispatch_record_hash),
            None,
        )
        if dispatch is None or not isinstance(dispatch.record, AiDispatchRecordV3):
            raise _UnavailableError("USED_WEIGHTS_ORIGINAL_DISPATCH_UNAVAILABLE")
        plan = next(
            (
                row
                for row in evidence.plans
                if row.record_hash == dispatch.record.planned_record_hash
            ),
            None,
        )
        invoked = next(
            (
                row
                for row in evidence.invocations
                if isinstance(row.record, AiInvocationRecordV3)
                and row.record.context.dispatch_record_hash == dispatch.record_hash
                and row.record.request_id == call.request_id
            ),
            None,
        )
        if plan is None or not isinstance(plan.record, AiCallPlannedRecord) or invoked is None:
            raise _UnavailableError("USED_WEIGHTS_ORIGINAL_INVOCATION_UNAVAILABLE")
        request = plan.record.request
        outcome = evidence.decision.record
        if not isinstance(outcome, DecisionRecordV3):
            raise _UnavailableError("USED_WEIGHTS_ORIGINAL_DECISION_UNAVAILABLE")
        votes = (*outcome.outcome.votes, outcome.outcome.final)
        result.append(
            UsedRoleEvidenceV1(
                role=request.role,
                provider=plan.record.provider_id,
                account_id=request.account_id,
                model_id=request.model_id,
                request_id=call.request_id,
                numeric_weight_semantics=(
                    "PER_HORIZON_FORECAST_POOL"
                    if request.role is Role.FORECASTER
                    else "NOT_APPLICABLE"
                ),
                selected_in_outcome=any(
                    vote is not None and vote.request_id == call.request_id for vote in votes
                ),
                plan=_ref(evidence, plan),
                dispatch=_ref(evidence, dispatch),
                invocation=_ref(evidence, invoked),
                call=_ref(evidence, entry),
            )
        )
    return tuple(result)


def capture_used_weights(evidence: OriginalDecisionEvidence) -> UsedWeightsCapture:
    """Produce bytes from original evidence, before ENTRY and without appending.

    An incomplete original native call/context cannot become a completed USED
    artifact. The caller must first obtain accepted_entry from its existing
    financial owner, and retain this artifact in that same ENTRY's FULL. No
    standalone hash or this return value authorizes an order or a training row.
    """
    if evidence.unknown:
        return UsedWeightsCapture(None, "USED_WEIGHTS_NATIVE_FACTS_UNAVAILABLE", evidence.unknown)
    if not isinstance(evidence.decision.record, DecisionRecordV3):
        return UsedWeightsCapture(None, "USED_WEIGHTS_ORIGINAL_DECISION_UNAVAILABLE")
    start, decision = evidence.started.record, evidence.decision.record
    if not isinstance(start, CycleStartedRecordV3) or evidence.snapshot_cut_exch_ms is None:
        return UsedWeightsCapture(None, "USED_WEIGHTS_ORIGINAL_CUT_UNAVAILABLE")
    try:
        horizons, roles = _horizons(evidence), _roles(evidence)
        bundle = UsedWeightsBundleV1(
            decision_id=decision.decision_id,
            cycle_id=decision.cycle_id,
            episode_id=decision.episode_id,
            original_book=start.original_final_book,
            journal_cut=_ref(evidence, evidence.decision),
            decision=_ref(evidence, evidence.decision),
            final_call=_ref(evidence, evidence.final_call),
            started=_ref(evidence, evidence.started),
            opening=_ref(evidence, evidence.opening),
            candidate=_ref(evidence, evidence.candidate),
            pack_ref=evidence.pack.pack_ref,
            pack_sha256=evidence.pack.content_sha256(),
            snapshot_cut_exch_ms=evidence.snapshot_cut_exch_ms,
            horizons=horizons,
            roles=roles,
        )
    except _UnavailableError as error:
        return UsedWeightsCapture(None, str(error))
    return UsedWeightsCapture(bundle, None)


class OriginalUsedWeightsProducer:
    """Borrow the existing original-evidence reader; no parser/store/queue.

    capture() performs the reader's original journal/PackStore reads. Its caller
    invokes it on the retained pre-entry path outside all financial locks.
    capture_used_weights() is the pure projection if that read already exists.
    """

    def __init__(self, reader: OriginalDecisionEvidenceReader) -> None:
        self._reader = reader

    def capture(
        self, decision_record_hash: str, *, decision_id: str | None = None
    ) -> UsedWeightsCapture:
        evidence = self._reader.get(decision_record_hash, decision_id=decision_id)
        if evidence is None:
            return UsedWeightsCapture(None, "USED_WEIGHTS_ORIGINAL_EVIDENCE_UNAVAILABLE")
        return capture_used_weights(evidence)
