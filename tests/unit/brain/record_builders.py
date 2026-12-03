"""One valid journal record of every kind (brain plan task B4); not a test module.

Every value is SYNTHETIC: the cycle, pack and answers of ``pack_builders`` and
``discussion_builders``, at fixed times. ``sample_records`` returns the records in a fixed order;
tests chain them, read them back, and change one field at a time.
"""

import hashlib
import json
from dataclasses import asdict, replace
from decimal import Decimal
from typing import Final

from tests.unit.brain.baseline_builders import baseline_records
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
from tests.unit.brain.management_builders import management_review_record
from tests.unit.brain.pack_builders import ACCOUNT, AS_OF_MS, CYCLE, forecast_answer
from trader.agent.brain.debate import Episode, RoleCall
from trader.agent.brain.discussion import round_material
from trader.agent.brain.prompts import compile_discussion_call, compile_work_call
from trader.agent.brain.routing import ForecastRoute
from trader_domain.brain_catalog import UID_OF, Role, TermsStatus
from trader_domain.brain_ensemble import (
    DEFAULT_ENSEMBLE_POLICY,
    DEFAULT_ROUTING,
    Candidate,
    PoolResult,
    candidate_gate,
    discussion_outcome,
    pool,
)
from trader_domain.brain_ids import (
    CurrentStatusOperationData,
    current_status_operation_id_of,
    decision_id_of,
    episode_id_of,
    request_id_of,
)
from trader_domain.brain_invocation import (
    InvocationKind,
    InvocationPublication,
    OriginalCallWindowV1,
    call_export_bytes,
    invocation_id_of,
)
from trader_domain.brain_outputs import DEFAULT_GROUNDING, AdvisorV1, DecisionV1, SchemaMode
from trader_domain.brain_pack import OutcomeClass, PackSession, pack_bytes, pack_sha256
from trader_domain.brain_records import (
    DAILY_DUE_UTC_NS,
    DAILY_UTC_DAY_NS,
    GENESIS_HASH,
    AbortReason,
    AccountOperationRecordV1,
    AdminVerb,
    AiCallPlannedRecord,
    AiCallPlannedRecordV2,
    AiCallRecord,
    AiCallRecordV3,
    AiCallRecordV5,
    AiDispatchRecord,
    AiDispatchRecordV3,
    AiDispatchRecordV4,
    AiInvocationRecord,
    AiInvocationRecordV4,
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
    CyclePolicySnapshotV1,
    CycleSkippedRecord,
    CycleStartedRecord,
    CycleStartedRecordV3,
    DailySnapshotPlannedRecord,
    DayAnchorRecord,
    DecisionRecord,
    DecisionRecordV3,
    EnsemblePolicySnapshotV1,
    EpisodeOpenedRecord,
    ExchangeTimingV1,
    ForecastCall,
    InstallationObservationRecordV1,
    JournalEntry,
    JournalRecord,
    KindCount,
    ManagementCompletionReceiptV1,
    OriginalDeadlineV1,
    OutcomeLabelRecord,
    PoolRecord,
    PredictionRecord,
    ProviderBookState,
    ProviderStateRecord,
    RecordKind,
    RiskRefRecordV1,
    RoutingSnapshotV1,
    ScorePolicySnapshotV1,
    ScoreRecord,
    SecurityEventKind,
    SecurityEventRecord,
    VersionStatusConsumptionRecordV1,
    VersionTransitionData,
    WeightSnapshotRecord,
    WorkCheckedCompletionV1,
    WorkDeclaredRecordV1,
)
from trader_domain.brain_targets import DirectionLabel, LabelStatus
from trader_domain.brain_weights import WeightPolicy
from trader_domain.brain_wire import (
    BrainCallRequest,
    BrainCallResult,
    CallOutcome,
    CallPurpose,
    CallUsage,
    InvocationMetadataV1,
    InvocationMetadataV2,
    WorkCallResultV2,
    WorkInvocationV2,
    raw_call_bytes,
    request_sha256,
)
from trader_domain.brain_work import (
    WorkDefinitionV1,
    WorkGraphV1,
    WorkItemV1,
    WorkScopeV1,
    work_graph_sha256,
    work_id_of,
)
from trader_domain.canonical_json import canonical_bytes, canonical_sha256
from trader_domain.clock import (
    NS_PER_S,
    ClockBracketRead,
    ClockOffsetPolicy,
    ClockOffsetSnapshot,
    OffsetSample,
)
from trader_domain.clock_service import OwnedExchangeObservation
from trader_domain.contract_family import ContractVenue
from trader_domain.market_quality import VerdictStatus
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_verdict import AiRiskView, VerdictDecision
from trader_domain.venues import VenueId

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
    records.extend((installation_observation(), version_consumption()))
    records.append(management_review_record())
    started = next(row for row in records if isinstance(row, CycleStartedRecord))
    records.extend(ordinary_plan_samples(started))
    records.append(daily_snapshot_plan())
    records.extend(baseline_records(at=AT_NS).values())
    records.append(work_record_samples()[0])
    records.append(risk_reference_sample())
    return {record.kind: record for record in records}


def risk_reference_sample() -> RiskRefRecordV1:
    """Codec DATA only; these sample refs claim no actual Risk or FINAL admission."""
    return RiskRefRecordV1(
        at_utc_ns=AT_NS,
        decision_id=decision_id_of(episode_id_of(CYCLE, SYMBOL)),
        decision_record_hash=OTHER_SHA,
        final_call_record_hash=EMPTY_SHA,
        intent_id="ti_00000000000000000000000000",
        book=RiskBook.PAPER,
        venue=ContractVenue.USD_M,
        verdict_hash=OTHER_SHA,
        limit_set_hash=None,
        inputs_hash=EMPTY_SHA,
        engine_version="p4-r10",
        dry_run=True,
        view=AiRiskView(
            decision=VerdictDecision.REJECTED,
            reason_codes=(RiskCode.NO_BRAIN_AUTHORITY,),
            binding_constraint=None,
            approved_risk_fraction=None,
            approved_notional_fraction=None,
            worst_case_loss_r=None,
            effective_leverage=None,
            liq_distance_fraction=None,
            headroom=(),
        ),
    )


def ordinary_plan_samples(
    started: CycleStartedRecord,
) -> tuple[EpisodeOpenedRecord, AiCallPlannedRecord]:
    """Three typed prefix records and a forecast plan are codec DATA, not producer proof.

    The original sample START and a kernel-built Candidate are sealed in order.
    This independently supplied unit observation is not a recovered clock fact,
    a deadline backfill, a debit, a native call or ENTRY permission.
    """
    sample = OffsetSample(0, 0, 0, AT_NS, NS_PER_S, AT_NS // 1_000_000)
    observed = ExchangeTimingV1.from_owned(
        OwnedExchangeObservation(
            VenueId.BINANCE,
            ClockOffsetSnapshot(
                policy=ClockOffsetPolicy(), samples=(sample,), invalidated=False
            ).project(host_utc_ns=AT_NS, monotonic_ns=NS_PER_S),
        )
    )
    deadline = OriginalDeadlineV1(
        deadline_utc_ns=AT_NS + 100 * NS_PER_S,
        deadline_exch_ms=(AT_NS + 100 * NS_PER_S) // 1_000_000,
        origin=observed,
    )
    start_entry = JournalEntry.seal(GENESIS_HASH, started)
    result = pool(
        [forecast(P.CLAUDE_CLI, probs(6, 2, 2)), forecast(P.AGY_CLI, probs(6, 2, 2))],
        {P.CLAUDE_CLI: Decimal("0.5"), P.AGY_CLI: Decimal("0.5")},
        CLIM,
        W_CLIM,
        subject=SUBJECT,
    )
    verdict = candidate_gate(result, VerdictStatus.PASS, PackSession.CONTINUOUS, NO_COUNTERS)
    assert isinstance(verdict, Candidate)
    candidate = CandidateRecord.of(result, verdict, cycle_id=CYCLE, at_utc_ns=AT_NS)
    candidate_entry = JournalEntry.seal(start_entry.record_hash, candidate)
    opening = EpisodeOpenedRecord(
        at_utc_ns=AT_NS,
        cycle_id=CYCLE,
        episode_id=episode_id_of(CYCLE, SYMBOL),
        symbol=SYMBOL,
        pack_sha256=PACK_SHA,
        pack_ref=PACK_REF,
        started_record_hash=start_entry.record_hash,
        candidate_record_hash=candidate_entry.record_hash,
        t0_next_ms=AS_OF_MS + 900_000,
        deadline=deadline,
        opened=observed,
        original_ensemble_policy=EnsemblePolicySnapshotV1.from_policy(DEFAULT_ENSEMBLE_POLICY),
        original_routing=RoutingSnapshotV1.from_routing(DEFAULT_ROUTING),
    )
    document = pack_bytes(PACK)
    request = BrainCallRequest(
        request_id=FORECAST_REQUEST,
        cycle_id=CYCLE,
        role=Role.FORECASTER,
        purpose=CallPurpose.DECISION,
        output_schema_id="brain.forecast.v1",
        pack_sha256=PACK_SHA,
        pack_ref=PACK_REF,
        system_text=f"Forecast supplied unit DATA {PACK_REF}.",
        user_text=document.decode("ascii"),
        model_id=MODEL,
        account_id=ACCOUNT,
        deadline_utc_ns=deadline.deadline_utc_ns,
    )
    planned = AiCallPlannedRecord(
        at_utc_ns=AT_NS,
        provider_id=P.CLAUDE_CLI,
        request=request,
        request_sha256=request_sha256(request),
        prompt_sha256=canonical_sha256((request.system_text, request.user_text)),
        episode_id=None,
        symbol=None,
        round_no=0,
        attempt=0,
        started_record_hash=start_entry.record_hash,
        episode_opened_record_hash=None,
        original_deadline=deadline,
        pack_document=document.decode("ascii"),
        pack_document_sha256=hashlib.sha256(document).hexdigest(),
        material_document=None,
        material_sha256=None,
        schema_mode=SchemaMode.NATIVE,
        max_entry_deviation=DEFAULT_GROUNDING.max_entry_deviation,
    )
    return opening, planned


def daily_snapshot_plan() -> DailySnapshotPlannedRecord:
    """A declared empty daily codec roster, never a real owner publication."""
    day = AT_NS // DAILY_UTC_DAY_NS
    at = day * DAILY_UTC_DAY_NS + DAILY_DUE_UTC_NS
    sample = OffsetSample(0, 0, 0, at, NS_PER_S, at // 1_000_000)
    observation = OwnedExchangeObservation(
        VenueId.BINANCE,
        ClockOffsetSnapshot(
            policy=ClockOffsetPolicy(), samples=(sample,), invalidated=False
        ).project(host_utc_ns=at, monotonic_ns=NS_PER_S),
    )
    return DailySnapshotPlannedRecord(
        at_utc_ns=at,
        utc_day=day,
        observed=ExchangeTimingV1.from_owned(observation),
        as_of_ms=at // 1_000_000,
        source_tip_hash=GENESIS_HASH,
        policy=ScorePolicySnapshotV1.model_validate(
            {"cadence_s": 900, "parent": Decimal(0), "weights": asdict(WeightPolicy())}, strict=True
        ),
        expected_weights=(),
        calibration_sha256=None,
    )


def timing_records(*, peer_thesis: str | None = None) -> dict[RecordKind, JournalRecord]:
    """Actual typed synthetic inputs, not a charter, native call or ENTRY permission.

    The two new-kind samples follow a sealed START/Candidate prefix. The compiler
    supplies the actual canonical documents and request; no queue or clock owner
    is replaced. These fixed observations are only unit DATA.
    """
    at = AS_OF_MS * 1_000_000 + 30 * NS_PER_S
    snapshot = ClockOffsetSnapshot(
        policy=ClockOffsetPolicy(),
        samples=(OffsetSample(0, 2_000_000, 2_000_000, at, NS_PER_S, at // 1_000_000),),
        invalidated=False,
    )

    def observed(after_s: int) -> ExchangeTimingV1:
        elapsed = after_s * NS_PER_S
        return ExchangeTimingV1.from_owned(
            OwnedExchangeObservation(
                VenueId.BINANCE,
                snapshot.project(host_utc_ns=at + elapsed, monotonic_ns=NS_PER_S + elapsed),
            )
        )

    cycle_policy = CyclePolicySnapshotV1(
        enabled=True,
        symbols=PACK.symbol_names(),
        cycle_offset_s=30,
        forecast_deadline_s=150,
        horizons_s=(3600, 14400),
        max_repair=1,
    )
    forecast_cut_ms = (
        AS_OF_MS + (cycle_policy.cycle_offset_s + cycle_policy.forecast_deadline_s) * 1000
    )
    start = CycleStartedRecordV3(
        at_utc_ns=at,
        cycle_id=CYCLE,
        boundary_exch_ms=AS_OF_MS,
        pack_sha256=PACK_SHA,
        pack_ref=PACK_REF,
        symbols=PACK.symbol_names(),
        providers=(P.AGY_CLI, P.CLAUDE_CLI),
        horizons_s=(3600, 14400),
        pool_min_ok=DEFAULT_ENSEMBLE_POLICY.min_ok,
        started=observed(0),
        forecast_deadline=OriginalDeadlineV1(
            deadline_utc_ns=forecast_cut_ms * 1_000_000,
            deadline_exch_ms=forecast_cut_ms,
            origin=observed(0),
        ),
        original_cycle_policy=cycle_policy,
    )
    start_entry = JournalEntry.seal(GENESIS_HASH, start)
    pooled_result = pool(
        [forecast(P.CLAUDE_CLI, probs(6, 2, 2)), forecast(P.AGY_CLI, probs(6, 2, 2))],
        {P.CLAUDE_CLI: Decimal("0.5"), P.AGY_CLI: Decimal("0.5")},
        CLIM,
        W_CLIM,
        subject=SUBJECT,
    )
    verdict = candidate_gate(pooled_result, VerdictStatus.PASS, PackSession.CONTINUOUS, NO_COUNTERS)
    assert isinstance(verdict, Candidate)
    candidate = CandidateRecord.of(pooled_result, verdict, cycle_id=CYCLE, at_utc_ns=at + NS_PER_S)
    candidate_entry = JournalEntry.seal(start_entry.record_hash, candidate)
    episode = Episode(CYCLE, verdict, pooled_result, None, AS_OF_MS + 900_000)
    opened = EpisodeOpenedRecord(
        at_utc_ns=at + NS_PER_S,
        cycle_id=CYCLE,
        episode_id=episode.episode_id,
        symbol=SYMBOL,
        pack_sha256=PACK_SHA,
        pack_ref=PACK_REF,
        started_record_hash=start_entry.record_hash,
        candidate_record_hash=candidate_entry.record_hash,
        t0_next_ms=episode.t0_next_ms,
        deadline=OriginalDeadlineV1(
            deadline_utc_ns=episode.late_ms * 1_000_000,
            deadline_exch_ms=episode.late_ms,
            origin=observed(1),
        ),
        opened=observed(1),
        original_ensemble_policy=EnsemblePolicySnapshotV1.from_policy(episode.policy),
        original_routing=RoutingSnapshotV1.from_routing(DEFAULT_ROUTING),
    )
    opened_entry = JournalEntry.seal(candidate_entry.record_hash, opened)
    answers = full_quorum()
    if peer_thesis is not None:
        advisor = answers[0].answer
        assert isinstance(advisor, AdvisorV1)
        revised = AdvisorV1.model_validate(
            {**advisor.model_dump(mode="python"), "thesis": peer_thesis}, strict=True
        )
        answers[0] = replace(answers[0], answer=revised)
    material = round_material(
        round_no=3,
        role=Role.FINAL,
        episode_id=episode.episode_id,
        candidate=verdict,
        answers=answers,
        pool=pooled_result,
    )
    deadline = OriginalDeadlineV1(
        deadline_utc_ns=at + 210 * NS_PER_S,
        deadline_exch_ms=at // 1_000_000 + 210_000,
        origin=observed(2),
    )
    call = RoleCall(
        3,
        Role.FINAL,
        P.CLAUDE_CLI,
        request_id_of(episode.episode_id, Role.FINAL, P.CLAUDE_CLI, 0, round_no=3),
        deadline.deadline_exch_ms,
    )
    compiled = compile_discussion_call(
        ForecastRoute(P.CLAUDE_CLI, ACCOUNT, MODEL, EMPTY_SHA, 1, 900),
        episode,
        call,
        material,
        PACK,
        deadline.deadline_utc_ns,
        0,
        None,
    )
    request = compiled.prepared.outbound_request()
    assert compiled.original_material_document is not None
    assert compiled.original_material_sha256 is not None
    prompt_hash = canonical_sha256((request.system_text, request.user_text))
    planned = AiCallPlannedRecord(
        at_utc_ns=at + 2 * NS_PER_S,
        provider_id=P.CLAUDE_CLI,
        request=request,
        request_sha256=request_sha256(request),
        prompt_sha256=prompt_hash,
        episode_id=episode.episode_id,
        symbol=SYMBOL,
        round_no=3,
        attempt=0,
        started_record_hash=start_entry.record_hash,
        episode_opened_record_hash=opened_entry.record_hash,
        original_deadline=deadline,
        pack_document=compiled.original_pack_document.decode("ascii"),
        pack_document_sha256=hashlib.sha256(compiled.original_pack_document).hexdigest(),
        material_document=compiled.original_material_document.decode("ascii"),
        material_sha256=compiled.original_material_sha256,
        schema_mode=SchemaMode.NATIVE,
        max_entry_deviation=DEFAULT_GROUNDING.max_entry_deviation,
    )
    planned_entry = JournalEntry.seal(opened_entry.record_hash, planned)
    dispatched = AiDispatchRecordV3(
        at_utc_ns=at + 3 * NS_PER_S,
        request_id=request.request_id,
        cycle_id=CYCLE,
        episode_id=episode.episode_id,
        symbol=SYMBOL,
        provider_id=P.CLAUDE_CLI,
        account_id=ACCOUNT,
        model_id=MODEL,
        role=Role.FINAL,
        purpose=CallPurpose.DECISION,
        round_no=3,
        attempt=0,
        output_schema_id=request.output_schema_id,
        pack_sha256=PACK_SHA,
        pack_ref=PACK_REF,
        prompt_sha256=prompt_hash,
        charter_sha256=EMPTY_SHA,
        context_ref="core:timing-unit",
        context_generation=1,
        context_sha256=OTHER_SHA,
        deadline_utc_ns=deadline.deadline_utc_ns,
        planned_record_hash=planned_entry.record_hash,
        dispatched=observed(3),
    )
    dispatch_entry = JournalEntry.seal(planned_entry.record_hash, dispatched)
    final_answer = answers[-1].answer
    assert isinstance(final_answer, DecisionV1)
    output = canonical_bytes(final_answer.model_dump(mode="python")).decode("ascii")
    completed = AiCallRecordV3(
        at_utc_ns=at + 4 * NS_PER_S,
        request_id=request.request_id,
        cycle_id=CYCLE,
        episode_id=episode.episode_id,
        symbol=SYMBOL,
        role=Role.FINAL,
        purpose=CallPurpose.DECISION,
        round_no=3,
        attempt=0,
        output_schema_id=request.output_schema_id,
        pack_sha256=PACK_SHA,
        pack_ref=PACK_REF,
        prompt_sha256=prompt_hash,
        deadline_utc_ns=deadline.deadline_utc_ns,
        result=call_result(
            request_id=request.request_id,
            output_json=output,
            output_sha256=hashlib.sha256(output.encode("ascii")).hexdigest(),
            started_utc_ns=at + 3 * NS_PER_S,
            received_utc_ns=at + 4 * NS_PER_S,
            latency_ms=1000,
        ),
        check=CheckStatus.PARSED,
        check_reason=None,
        check_message=None,
        dispatch_record_hash=dispatch_entry.record_hash,
        received=observed(4),
    )
    completed_entry = JournalEntry.seal(dispatch_entry.record_hash, completed)
    old_decision = DecisionRecord.of(
        discussion_outcome(answers, pack_ref=PACK_REF, symbol=SYMBOL),
        cycle_id=CYCLE,
        at_utc_ns=at + 5 * NS_PER_S,
    )
    decision = DecisionRecordV3.model_validate(
        {
            **old_decision.body(),
            "v": 3,
            "episode_opened_record_hash": opened_entry.record_hash,
            "final_call_record_hash": completed_entry.record_hash,
            "published": observed(5),
        },
        strict=True,
    )
    return {row.kind: row for row in (start, opened, planned, dispatched, completed, decision)}


def work_record_samples() -> tuple[JournalRecord, ...]:
    """Closed WORK codec DATA over a sealed declared prefix; no native or producer proof."""
    source = timing_records()[RecordKind.CYCLE_STARTED]
    assert isinstance(source, CycleStartedRecordV3)
    source_entry = JournalEntry.seal(GENESIS_HASH, source)
    at = source.at_utc_ns
    scope = WorkScopeV1(
        v=1,
        provider_id=P.CLAUDE_CLI,
        account_id=ACCOUNT,
        context_ref="core:work-codec",
        context_generation=1,
        context_sha256=OTHER_SHA,
        cycle_id=CYCLE,
        episode_id=None,
        symbol=None,
        pack_sha256=PACK_SHA,
        pack_ref=PACK_REF,
        purpose=CallPurpose.DECISION,
        deadline_utc_ns=source.forecast_deadline.deadline_utc_ns,
    )
    root_definition = WorkDefinitionV1(
        v=1, scope=scope, parent_work_id=None, role=Role.FORECASTER, specialty="coordinator"
    )
    root = WorkItemV1(v=1, definition=root_definition, work_id=work_id_of(root_definition))
    child_definition = WorkDefinitionV1(
        v=1, scope=scope, parent_work_id=root.work_id, role=Role.SCREENER, specialty="liquidity"
    )
    child = WorkItemV1(v=1, definition=child_definition, work_id=work_id_of(child_definition))
    graph = WorkGraphV1(v=1, coordinator_work_id=root.work_id, items=(root, child))
    window = OriginalCallWindowV1(
        issued_mono_ns=NS_PER_S,
        expires_mono_ns=151 * NS_PER_S,
        boot_id="01234567-0123-4567-89ab-0123456789ab",
        time_namespace="kernel-global",
    )
    declared = WorkDeclaredRecordV1(
        at_utc_ns=at,
        graph=graph,
        graph_sha256=work_graph_sha256(graph),
        source_record_hash=source_entry.record_hash,
        operation_window=window,
    )
    declared_entry = JournalEntry.seal(source_entry.record_hash, declared)
    request = compile_work_call(
        child,
        declared_entry.record_hash,
        PACK,
        model_id=MODEL,
        output_schema_id="brain.forecast.v1",
    )
    document = pack_bytes(PACK)
    plan = AiCallPlannedRecordV2(
        at_utc_ns=at,
        request=request,
        request_sha256=request_sha256(request),
        prompt_sha256=request.binding.definition.prompt_sha256,
        pack_document=document.decode("ascii"),
        pack_document_sha256=hashlib.sha256(document).hexdigest(),
        schema_mode=SchemaMode.NATIVE,
        max_entry_deviation=DEFAULT_GROUNDING.max_entry_deviation,
    )
    planned = JournalEntry.seal(declared_entry.record_hash, plan)
    debit = AiDispatchRecordV4(
        at_utc_ns=at,
        binding=request.binding,
        declaration_record_hash=declared_entry.record_hash,
        planned_record_hash=planned.record_hash,
        charter_sha256=EMPTY_SHA,
        context_ref=scope.context_ref,
        context_generation=scope.context_generation,
        context_sha256=scope.context_sha256,
        call_window=window,
    )
    dispatched = JournalEntry.seal(planned.record_hash, debit)
    from trader_domain.brain_outputs import schema_bytes  # noqa: PLC0415 -- This new codec fixture does not alter old sample imports/values.

    schema = schema_bytes(request.output_schema_id)
    context = InvocationMetadataV2(
        v=2,
        provider_id=P.CLAUDE_CLI,
        runner_uid=1131,
        start_nonce="0" * 32,
        call_id=invocation_id_of(
            dispatched.record_hash, request_sha256(request), InvocationKind.FORECASTER
        ),
        episode_id=None,
        kind=InvocationKind.FORECASTER,
        probe_only=False,
        request_sha256=request_sha256(request),
        dispatch_record_hash=dispatched.record_hash,
        scope_record_hash=declared_entry.record_hash,
        issued_utc_ns=at,
        deadline_utc_ns=request.deadline_utc_ns,
        output_schema_id=request.output_schema_id,
        schema_sha256=hashlib.sha256(schema).hexdigest(),
        expected_charter_sha256=EMPTY_SHA,
        work_declared_record_hash=declared_entry.record_hash,
    )
    frame = WorkInvocationV2(
        context=context,
        request=request,
        call_window=window,
        output_schema_json=schema.decode("ascii"),
    )
    payload_sha = hashlib.sha256(raw_call_bytes(frame)).hexdigest()
    invocation = AiInvocationRecordV4(
        at_utc_ns=at,
        request_id=request.request_id,
        context=context,
        declaration_record_hash=declared_entry.record_hash,
        planned_record_hash=planned.record_hash,
        call_window=window,
        call_payload_sha256=payload_sha,
    )
    invoked = JournalEntry.seal(dispatched.record_hash, invocation)
    export = {
        "format": "brain.account-work-call-context.v1",
        "call_id": context.call_id,
        "call_payload_sha256": payload_sha,
        "provider_id": P.CLAUDE_CLI.value,
        "runner_uid": context.runner_uid,
        "account_id": ACCOUNT,
        "kind": context.kind.value,
        "model": MODEL,
        "episode_id": None,
        "boot_id": window.boot_id,
        "time_namespace": window.time_namespace,
        "issued_mono_ns": window.issued_mono_ns,
        "expires_mono_ns": window.expires_mono_ns,
        "start_nonce": context.start_nonce,
        "request_sha256": context.request_sha256,
        "dispatch_record_hash": dispatched.record_hash,
        "invocation_record_hash": invoked.record_hash,
        "request_id": request.request_id,
        "work_declared_record_hash": declared_entry.record_hash,
        "work_id": child.work_id,
        "dispatch_binding_sha256": canonical_sha256(request.binding.model_dump(mode="python")),
        "planned_record_hash": planned.record_hash,
    }
    publication = InvocationPublication(
        f"calls/{context.call_id}.{payload_sha}.json",
        hashlib.sha256(call_export_bytes(export)).hexdigest(),
        payload_sha,
        dispatched.record_hash,
        invoked.record_hash,
        window.issued_mono_ns,
        window.expires_mono_ns,
        window.boot_id,
        window.time_namespace,
    )
    old_result = call_result(started_utc_ns=at, received_utc_ns=at + NS_PER_S)
    native = WorkCallResultV2.model_validate(
        {
            **old_result.model_dump(mode="python"),
            "request_id": request.request_id,
            "scope_kind": "WORK",
            "context": context,
        },
        strict=True,
    )
    receipt = ManagementCompletionReceiptV1(
        publication=publication,
        received=ClockBracketRead(
            monotonic_before_ns=2 * NS_PER_S,
            host_utc_ns=at + NS_PER_S,
            monotonic_after_ns=2 * NS_PER_S,
        ),
        boot_id=window.boot_id,
        time_namespace=window.time_namespace,
        native_result_sha256=canonical_sha256(native.model_dump(mode="python")),
    )
    completed = AiCallRecordV5(
        at_utc_ns=at + NS_PER_S,
        request_id=request.request_id,
        dispatch_record_hash=dispatched.record_hash,
        dispatch=debit,
        invocation_record_hash=invoked.record_hash,
        completion_receipt=receipt,
        completion=WorkCheckedCompletionV1(
            result=native, check=CheckStatus.PARSED, check_reason=None, check_message=None
        ),
    )
    return declared, plan, debit, invocation, completed


def installation_source() -> dict[str, object]:
    """Synthetic public observation, never an approved installation or live owner."""
    release: dict[str, object] = {
        "sv": "1.2.3",
        "seq": 7,
        "bundle_sha256": "a" * 64,
        "table_sha256": "b" * 64,
        "receipt_sha256": "c" * 64,
    }
    return {
        "format": "brain.installation.v1",
        "boot_id": "01234567-89ab-cdef-0123-456789abcdef",
        "time_namespace": "kernel-global",
        "published_mono_ns": 1000,
        "observation_max_age_ms": 300000,
        "release": release,
        "observations": [
            {
                "format": "brain.startup.v1",
                "provider_id": P.CODEX_CLI.value,
                "runner_uid": UID_OF[P.CODEX_CLI] + 30,
                "cli_uid": UID_OF[P.CODEX_CLI],
                **release,
                "tree_pin_sha256": "d" * 64,
                "tree_sha256": "d" * 64,
                "cli_version": "0.162.1",
                "stdout_sha256": "e" * 64,
                "stderr_sha256": "f" * 64,
                "measured_mono_ns": 999,
            }
        ],
    }


def installation_observation(*, at: int = AT_NS) -> InstallationObservationRecordV1:
    """Original closed model from exact synthetic bytes; no native admission."""
    source = (canonical_bytes(installation_source()) + b"\n").decode("ascii")
    return InstallationObservationRecordV1(
        at_utc_ns=at,
        provider_id=P.CODEX_CLI,
        stage="ACCEPTED",
        source_json=source,
        source_sha256=hashlib.sha256(source.encode("ascii")).hexdigest(),
        previous_accepted_record_hash=None,
        accepted_record_hash=None,
    )


def version_context_data() -> dict[str, object]:
    """Exact returned Root16 DATA, not a permit, authenticated session or source."""
    operation = CurrentStatusOperationData(
        purpose="VERIFIED_VERSION",
        provider=P.CODEX_CLI,
        account_id=ACCOUNT,
        account_add_record_hash="a" * 64,
        activation_record_hash="b" * 64,
        context_generation=1,
        start_nonce="c" * 32,
        boot_id="01234567-89ab-cdef-0123-456789abcdef",
        time_namespace="kernel-global",
        stable_installation_sha256="d" * 64,
    )
    return {
        "format": "brain.account-current-status-context.v1",
        "provider_id": P.CODEX_CLI.value,
        "runner_uid": UID_OF[P.CODEX_CLI] + 30,
        "purpose": operation.purpose,
        "account_id": operation.account_id,
        "account_add_record_hash": operation.account_add_record_hash,
        "activation_record_hash": operation.activation_record_hash,
        "context_generation": operation.context_generation,
        "start_nonce": operation.start_nonce,
        "boot_id": operation.boot_id,
        "time_namespace": operation.time_namespace,
        "issued_mono_ns": 1000,
        "expires_mono_ns": 3000,
        "stable_installation_sha256": operation.stable_installation_sha256,
        "observed_installation_sha256": "e" * 64,
        "operation_id": current_status_operation_id_of(operation),
    }


def version_consumption(*, at: int = AT_NS) -> VersionStatusConsumptionRecordV1:
    """Permanent consumption DATA with a genuine original model and Root16 hash."""
    transition = VersionTransitionData(
        P.CODEX_CLI, "4" * 64, "d" * 64, "1" * 64, "2" * 64, "3" * 64
    )
    document = version_context_data()
    return VersionStatusConsumptionRecordV1.model_validate(
        {
            **{
                key: value for key, value in document.items() if key not in {"format", "runner_uid"}
            },
            "provider_id": P.CODEX_CLI,
            "at_utc_ns": at,
            "source_event_id": transition.event_id(),
            "previous_installation_sha256": transition.previous_installation_sha256,
            "old_accepted_record_hash": transition.old_accepted_record_hash,
            "old_retired_record_hash": transition.old_retired_record_hash,
            "new_accepted_record_hash": transition.new_accepted_record_hash,
            "context_ref": "status/codex_cli.json",
            "context_sha256": hashlib.sha256(canonical_bytes(document) + b"\n").hexdigest(),
        },
        strict=True,
    )
