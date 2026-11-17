"""One valid journal record of every kind (brain plan task B4); not a test module.

Every value is SYNTHETIC: the cycle, pack and answers of ``pack_builders`` and
``discussion_builders``, at fixed times. ``sample_records`` returns the records in a fixed order;
tests chain them, read them back, and change one field at a time.
"""

import hashlib
import json
from decimal import Decimal
from typing import Final

from tests.unit.brain.discussion_builders import (
    CLIM,
    NO_COUNTERS,
    PACK,
    PACK_REF,
    SUBJECT,
    SYMBOL,
    W_CLIM,
    P,
    calibration,
    forecast,
    forecast_model,
    full_quorum,
    probs,
    score_snapshot,
    weights,
)
from tests.unit.brain.pack_builders import ACCOUNT, AS_OF_MS, CYCLE, forecast_answer
from trader_domain.brain_catalog import Role, TermsStatus
from trader_domain.brain_ensemble import PoolResult, candidate_gate, discussion_outcome, pool
from trader_domain.brain_ids import request_id_of
from trader_domain.brain_invocation import InvocationKind, invocation_id_of
from trader_domain.brain_pack import OutcomeClass, PackSession, pack_sha256
from trader_domain.brain_records import (
    AbortReason,
    AccountOperationRecordV1,
    AdminVerb,
    AiCallRecord,
    AiDispatchRecord,
    AiInvocationRecord,
    BrainAdminRecord,
    CalibrationSnapshotRecord,
    CanaryVerdict,
    CanaryVerdictRecordV1,
    CandidateRecord,
    CheckpointRecord,
    CheckStatus,
    CycleAbortedRecord,
    CycleFinishedRecord,
    CycleFinishState,
    CycleSkippedRecord,
    CycleStartedRecord,
    DayAnchorRecord,
    DecisionRecord,
    ForecastCall,
    JournalRecord,
    KindCount,
    OutcomeLabelRecord,
    PoolRecord,
    PredictionRecord,
    ProviderBookState,
    ProviderStateRecord,
    RecordKind,
    ScoreRecord,
    SecurityEventKind,
    SecurityEventRecord,
    WeightSnapshotRecord,
)
from trader_domain.brain_targets import DirectionLabel, LabelStatus
from trader_domain.brain_wire import (
    BrainCallResult,
    CallOutcome,
    CallPurpose,
    CallUsage,
    InvocationMetadataV1,
)
from trader_domain.market_quality import VerdictStatus

AT_NS: Final = AS_OF_MS * 1_000_000 + 400_000_000_000
"""When the records are written: 400 s after the cycle's boundary (UTC nanoseconds)."""
PACK_SHA: Final = pack_sha256(PACK)
FORECAST_REQUEST: Final = request_id_of(CYCLE, Role.FORECASTER, P.CLAUDE_CLI, 0)
ANSWER_TEXT: Final = json.dumps(forecast_answer(PACK))
EMPTY_SHA: Final = hashlib.sha256(b"").hexdigest()
OTHER_SHA: Final = hashlib.sha256(b"after").hexdigest()
MODEL: Final = "claude-sonnet-4-5"


def call_result(**changes: object) -> BrainCallResult:
    """The runner's OK result of the cycle's forecast call to Claude."""
    fields: dict[str, object] = {
        "request_id": FORECAST_REQUEST,
        "outcome": CallOutcome.OK,
        "reason": None,
        "detail_code": None,
        "provider_id": P.CLAUDE_CLI,
        "account_id": ACCOUNT,
        "model": MODEL,
        "model_reported": None,
        "cli_version": "2.1.292",
        "output_json": ANSWER_TEXT,
        "output_sha256": hashlib.sha256(ANSWER_TEXT.encode("utf-8")).hexdigest(),
        "started_utc_ns": AT_NS - 5_000_000_000,
        "received_utc_ns": AT_NS - 1_000_000_000,
        "latency_ms": 4_000,
        "usage": CallUsage(
            input_tokens=10_000,
            cached_input_tokens=None,
            output_tokens=900,
            reasoning_tokens=None,
            cost_usd_estimate=Decimal("0.01"),
        ),
        "exit_code": 0,
        "signal": None,
        "stderr_sha256": EMPTY_SHA,
        "quota_until_utc_ns": None,
        "lockdown_ok": True,
    }
    fields.update(changes)
    return BrainCallResult.model_validate(fields)


def ai_call(**changes: object) -> AiCallRecord:
    fields: dict[str, object] = {
        "at_utc_ns": AT_NS,
        "request_id": FORECAST_REQUEST,
        "cycle_id": CYCLE,
        "episode_id": None,
        "symbol": None,
        "role": Role.FORECASTER,
        "purpose": CallPurpose.DECISION,
        "round_no": 0,
        "attempt": 0,
        "output_schema_id": "brain.forecast.v1",
        "pack_sha256": PACK_SHA,
        "pack_ref": PACK_REF,
        "prompt_sha256": OTHER_SHA,
        "deadline_utc_ns": AT_NS + 100_000_000_000,
        "result": call_result(),
        "check": CheckStatus.PARSED,
        "check_reason": None,
        "check_message": None,
    }
    fields.update(changes)
    return AiCallRecord.model_validate(fields)


def pooled() -> PoolResult:
    """The pool of Claude (0.6 up) and an abstaining Gemini on the default subject."""
    entries = [forecast(P.CLAUDE_CLI, probs(6, 2, 2)), forecast(P.AGY_CLI, None)]
    weights_ = {P.CLAUDE_CLI: Decimal("0.5"), P.AGY_CLI: Decimal("0.5")}
    return pool(entries, weights_, CLIM, W_CLIM, subject=SUBJECT)


def forecast_call(**changes: object) -> ForecastCall:
    fields: dict[str, object] = {
        "cycle_id": CYCLE,
        "request_id": FORECAST_REQUEST,
        "provider": P.CLAUDE_CLI,
        "account_id": ACCOUNT,
        "model_id": MODEL,
        "role": Role.FORECASTER,
        "pack_ref": PACK_REF,
        "as_of_exch_ms": AS_OF_MS,
        "receipt_exch_ms": AS_OF_MS + 4_000,
    }
    fields.update(changes)
    return ForecastCall(**fields)  # type: ignore[arg-type]


def prediction() -> PredictionRecord:
    row = forecast_model().forecasts[0]
    return PredictionRecord.of_row(row, forecast_call(), at_utc_ns=AT_NS)


def direction_label(status: LabelStatus = LabelStatus.RESOLVED) -> DirectionLabel:
    resolved = status is LabelStatus.RESOLVED
    return DirectionLabel(
        status=status,
        void_reason=None,
        outcome=OutcomeClass.UP if resolved else None,
        log_return=Decimal("0.004987542") if resolved else None,
        p_ref=Decimal(67000) if resolved else None,
        p_end=Decimal(67335) if resolved else None,
        ref_open_ms=AS_OF_MS + 60_000,
        end_ms=AS_OF_MS + 3_660_000,
        ready_ms=AS_OF_MS + 3_780_000,
    )


def sample_records() -> dict[RecordKind, JournalRecord]:
    """One valid record of every kind, in the order of ``RecordKind``."""
    result = pooled()
    verdict = candidate_gate(result, VerdictStatus.PASS, PackSession.CONTINUOUS, NO_COUNTERS)
    outcome = discussion_outcome(full_quorum(), pack_ref=PACK_REF, symbol=SYMBOL)
    label = OutcomeLabelRecord.of_direction(
        direction_label(),
        subject_id=prediction().prediction_id,
        horizon_s=3_600,
        at_utc_ns=AT_NS,
    )
    records: list[JournalRecord] = [
        CycleStartedRecord(
            at_utc_ns=AT_NS,
            cycle_id=CYCLE,
            boundary_exch_ms=AS_OF_MS,
            pack_sha256=PACK_SHA,
            pack_ref=PACK_REF,
            symbols=("BTCUSDT", "ETHUSDT"),
            providers=(P.AGY_CLI, P.CLAUDE_CLI),
        ),
        CycleSkippedRecord(
            at_utc_ns=AT_NS,
            cycle_id=CYCLE,
            boundary_exch_ms=AS_OF_MS,
            symbol="XAUUSDT",
            reason_codes=("NTC.STALE_MARKET_DATA",),
        ),
        CycleAbortedRecord(at_utc_ns=AT_NS, cycle_id=CYCLE, reason=AbortReason.CRASH),
        ai_call(),
        PoolRecord.of(result, cycle_id=CYCLE, at_utc_ns=AT_NS),
        CandidateRecord.of(result, verdict, cycle_id=CYCLE, at_utc_ns=AT_NS),
        DecisionRecord.of(outcome, cycle_id=CYCLE, at_utc_ns=AT_NS),
        prediction(),
        label,
        ScoreRecord(
            at_utc_ns=AT_NS, score=score_snapshot(), score_sha256=score_snapshot().sha256()
        ),
        WeightSnapshotRecord(
            at_utc_ns=AT_NS, snapshot=weights(), snapshot_sha256=weights().sha256()
        ),
        CalibrationSnapshotRecord(
            at_utc_ns=AT_NS, snapshot=calibration(), snapshot_sha256=calibration().sha256()
        ),
        ProviderStateRecord(
            at_utc_ns=AT_NS,
            provider_id=P.CLAUDE_CLI,
            account_id=ACCOUNT,
            previous=ProviderBookState.OK,
            state=ProviderBookState.QUOTA,
            until_utc_ns=AT_NS + 3_600_000_000_000,
            disabled_reason=None,
            cause=None,
            consecutive_faults=0,
        ),
        BrainAdminRecord(
            at_utc_ns=AT_NS,
            verb=AdminVerb.PROVIDER_ENABLE,
            actor="HUMAN",
            device_id="phone-1",
            provider_id=P.AGY_CLI,
            account_id=None,
            before_sha256=EMPTY_SHA,
            after_sha256=OTHER_SHA,
            terms_status=TermsStatus.UNCLEAR,
            switch_reason=None,
            code_chars=None,
        ),
        SecurityEventRecord(
            at_utc_ns=AT_NS,
            event=SecurityEventKind.PEER_REFUSED,
            provider_id=None,
            peer_uid=1002,
            request_id=None,
            detail_code="uid.1002",
        ),
        DayAnchorRecord(
            at_utc_ns=AT_NS,
            utc_day=AS_OF_MS // 86_400_000,
            previous_last_hash=OTHER_SHA,
            previous_records=1_234,
        ),
        CheckpointRecord(
            at_utc_ns=AT_NS,
            utc_day=AS_OF_MS // 86_400_000,
            records=5,
            kind_counts=(
                KindCount(kind=RecordKind.AI_CALL, count=3),
                KindCount(kind=RecordKind.POOL, count=2),
            ),
            state_sha256=OTHER_SHA,
        ),
    ]
    records.append(
        AiDispatchRecord(
            at_utc_ns=AT_NS,
            request_id=FORECAST_REQUEST,
            cycle_id=CYCLE,
            episode_id=None,
            symbol=None,
            provider_id=P.CLAUDE_CLI,
            account_id=ACCOUNT,
            model_id=MODEL,
            role=Role.FORECASTER,
            purpose=CallPurpose.DECISION,
            round_no=0,
            attempt=0,
            output_schema_id="brain.forecast.v1",
            pack_sha256=PACK_SHA,
            pack_ref=PACK_REF,
            prompt_sha256=OTHER_SHA,
            charter_sha256=EMPTY_SHA,
            context_ref="core:fixture",
            context_generation=1,
            context_sha256=OTHER_SHA,
            deadline_utc_ns=AT_NS + 100_000_000_000,
        )
    )
    records.append(
        CycleFinishedRecord(
            at_utc_ns=AT_NS,
            cycle_id=CYCLE,
            started_record_hash=OTHER_SHA,
            pack_sha256=PACK_SHA,
            state=CycleFinishState.INCOMPLETE,
            requests=(),
            prediction_ids=(),
        )
    )
    records.append(
        AiInvocationRecord(
            at_utc_ns=AT_NS,
            request_id=FORECAST_REQUEST,
            context=InvocationMetadataV1(
                v=1,
                provider_id=P.CLAUDE_CLI,
                runner_uid=1131,
                start_nonce="0" * 32,
                call_id=invocation_id_of(EMPTY_SHA, OTHER_SHA, InvocationKind.FORECASTER),
                episode_id=None,
                kind=InvocationKind.FORECASTER,
                probe_only=False,
                request_sha256=OTHER_SHA,
                dispatch_record_hash=EMPTY_SHA,
                scope_record_hash=OTHER_SHA,
                issued_utc_ns=AT_NS,
                deadline_utc_ns=AT_NS + 100_000_000_000,
                output_schema_id="brain.forecast.v1",
                schema_sha256=OTHER_SHA,
            ),
        )
    )
    records.append(
        AccountOperationRecordV1(
            at_utc_ns=AT_NS,
            stage="INTENT",
            provider_id=P.CLAUDE_CLI,
            account_id=ACCOUNT,
            purpose="LOGOUT",
            request_id="synthetic-record-operation",
            operation_id=OTHER_SHA,
            admin_record_hash=OTHER_SHA,
            account_add_record_hash=EMPTY_SHA,
            previous_operation_record_hash=None,
            context_sha256=None,
            start_nonce=None,
            request=None,
            result=None,
        )
    )
    records.append(
        CanaryVerdictRecordV1(
            at_utc_ns=AT_NS,
            request_id=FORECAST_REQUEST,
            dispatch_record_hash=EMPTY_SHA,
            call_record_hash=OTHER_SHA,
            verdict=CanaryVerdict.REJECTED,
        )
    )
    return {record.kind: record for record in records}
