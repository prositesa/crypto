"""Original ordinary timing DATA, without charter, native or ENTRY authority."""

import hashlib
from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest

from tests.unit.brain.pack_builders import ACCOUNT, AS_OF_MS, CYCLE, evidence_pack
from tests.unit.brain.record_builders import EMPTY_SHA, OTHER_SHA, call_result
from tests.unit.brain.test_candidates import MODEL, POLICY, UP, Spec, answer_of, open_chain
from tests.unit.brain.test_labels import Cycle, Market, Packs, bars, sealed
from trader.agent.brain.candidates import candidate_plan, debate_history
from trader.agent.brain.labels import LabelRefusedError, plan_labels
from trader.agent.brain.pool import PoolRefusedError, _cycle, _results
from trader.agent.brain.prompts import compile_forecast_call
from trader.agent.brain.routing import ForecastRoute
from trader_domain.brain_catalog import ProviderId, Role
from trader_domain.brain_outputs import ForecastV1
from trader_domain.brain_pack import EvidencePack
from trader_domain.brain_records import (
    AiCallRecordV3,
    AiDispatchRecordV3,
    CheckStatus,
    CycleFinishedRecord,
    CycleFinishState,
    CyclePolicySnapshotV1,
    CycleRequestFinish,
    CycleRequestState,
    CycleStartedRecord,
    CycleStartedRecordV3,
    ExchangeTimingV1,
    ForecastCall,
    GateVerdict,
    JournalEntry,
    OriginalDeadlineV1,
    OutcomeLabelRecord,
    PoolRecord,
    PredictionRecord,
)
from trader_domain.brain_targets import LabelStatus
from trader_domain.brain_wire import CallPurpose
from trader_domain.clock import NS_PER_S, ClockOffsetPolicy, ClockOffsetSnapshot, OffsetSample
from trader_domain.clock_service import OwnedExchangeObservation
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    from trader.agent.brain.journal import BrainJournal

_PROVIDER = ProviderId.CLAUDE_CLI
_NS_PER_MS = 1_000_000
_DEADLINE_MS = AS_OF_MS + 180_000


@dataclass(frozen=True, slots=True)
class TimedForecastChain:
    entries: tuple[JournalEntry, ...]
    pack: EvidencePack
    start: JournalEntry
    plan: JournalEntry
    dispatch: JournalEntry
    call: JournalEntry
    finish: JournalEntry
    predictions: tuple[PredictionRecord, ...]


def _observed(exchange_ms: int) -> ExchangeTimingV1:
    """One actual supplied zero-offset snapshot, not a production clock owner."""
    at = (AS_OF_MS + 30_000) * _NS_PER_MS
    elapsed = (exchange_ms - AS_OF_MS - 30_000) * _NS_PER_MS
    snapshot = ClockOffsetSnapshot(
        policy=ClockOffsetPolicy(),
        samples=(OffsetSample(0, 2_000_000, 2_000_000, at, NS_PER_S, at // _NS_PER_MS),),
        invalidated=False,
    )
    return ExchangeTimingV1.from_owned(
        OwnedExchangeObservation(
            VenueId.BINANCE,
            snapshot.project(host_utc_ns=at + elapsed, monotonic_ns=NS_PER_S + elapsed),
        )
    )


def timed_forecast_chain(
    *,
    received_ms: int | None = AS_OF_MS + 45_000,
    include_predictions: bool | None = None,
    prediction_receipt_ms: int | None = None,
    complete: bool = True,
    journal: "BrainJournal | None" = None,
) -> TimedForecastChain:
    """A real compiler→plan→debit→answer→prediction chain of typed unit DATA.

    Missing timing never gets a substitute exchange receipt. A deliberately
    inconsistent prediction requires its own explicit supplied receipt value.
    """
    chain = open_chain(AS_OF_MS, journal)
    pack = evidence_pack()
    chain.packs[pack.content_sha256()] = pack
    policy = CyclePolicySnapshotV1(
        enabled=True,
        symbols=pack.symbol_names(),
        cycle_offset_s=30,
        forecast_deadline_s=150,
        horizons_s=(3600, 14400),
        max_repair=1,
    )
    deadline = OriginalDeadlineV1(
        deadline_utc_ns=_DEADLINE_MS * _NS_PER_MS,
        deadline_exch_ms=_DEADLINE_MS,
        origin=_observed(AS_OF_MS + 30_000),
    )
    start = chain.add(
        CycleStartedRecordV3(
            at_utc_ns=(AS_OF_MS + 30_000) * _NS_PER_MS,
            cycle_id=CYCLE,
            boundary_exch_ms=AS_OF_MS,
            pack_sha256=pack.content_sha256(),
            pack_ref=pack.pack_ref,
            symbols=pack.symbol_names(),
            providers=(_PROVIDER,),
            horizons_s=policy.horizons_s,
            pool_min_ok=1,
            started=deadline.origin,
            forecast_deadline=deadline,
            original_cycle_policy=policy,
        )
    )
    compiled = compile_forecast_call(
        ForecastRoute(_PROVIDER, ACCOUNT, MODEL, EMPTY_SHA, 1, 900),
        CYCLE,
        pack,
        deadline.deadline_utc_ns,
        0,
        None,
    )
    planned = compiled.plan(
        provider_id=_PROVIDER,
        episode_id=None,
        symbol=None,
        round_no=0,
        attempt=0,
        started_record_hash=start.record_hash,
        episode_opened_record_hash=None,
        original_deadline=deadline,
        at_utc_ns=(AS_OF_MS + 31_000) * _NS_PER_MS,
    )
    plan = chain.add(planned)
    request = planned.request
    dispatch = chain.add(
        AiDispatchRecordV3(
            at_utc_ns=(AS_OF_MS + 32_000) * _NS_PER_MS,
            request_id=request.request_id,
            cycle_id=CYCLE,
            episode_id=None,
            symbol=None,
            provider_id=_PROVIDER,
            account_id=ACCOUNT,
            model_id=MODEL,
            role=Role.FORECASTER,
            purpose=CallPurpose.DECISION,
            round_no=0,
            attempt=0,
            output_schema_id=request.output_schema_id,
            pack_sha256=pack.content_sha256(),
            pack_ref=pack.pack_ref,
            prompt_sha256=planned.prompt_sha256,
            charter_sha256=EMPTY_SHA,
            context_ref="core:original-timing-unit-data",
            context_generation=1,
            context_sha256=OTHER_SHA,
            deadline_utc_ns=deadline.deadline_utc_ns,
            planned_record_hash=plan.record_hash,
            dispatched=_observed(AS_OF_MS + 32_000),
        )
    )
    raw = answer_of(pack, Spec(AS_OF_MS, btc=(UP, UP), eth=(UP, UP)))
    result_ms = AS_OF_MS + 45_000 if received_ms is None else received_ms
    result = call_result(
        request_id=request.request_id,
        model=MODEL,
        output_json=raw,
        output_sha256=hashlib.sha256(raw.encode("utf-8")).hexdigest(),
        started_utc_ns=(AS_OF_MS + 32_000) * _NS_PER_MS,
        received_utc_ns=result_ms * _NS_PER_MS,
        latency_ms=result_ms - AS_OF_MS - 32_000,
    )
    call = chain.add(
        AiCallRecordV3(
            at_utc_ns=result_ms * _NS_PER_MS,
            request_id=request.request_id,
            cycle_id=CYCLE,
            episode_id=None,
            symbol=None,
            role=Role.FORECASTER,
            purpose=CallPurpose.DECISION,
            round_no=0,
            attempt=0,
            output_schema_id=request.output_schema_id,
            pack_sha256=pack.content_sha256(),
            pack_ref=pack.pack_ref,
            prompt_sha256=planned.prompt_sha256,
            deadline_utc_ns=deadline.deadline_utc_ns,
            result=result,
            check=CheckStatus.PARSED,
            check_reason=None,
            check_message=None,
            dispatch_record_hash=dispatch.record_hash,
            received=(
                ExchangeTimingV1.unavailable("SOURCE_UNAVAILABLE")
                if received_ms is None
                else _observed(received_ms)
            ),
        )
    )
    wanted = (
        received_ms is not None and received_ms <= _DEADLINE_MS
        if include_predictions is None
        else include_predictions
    )
    predictions: list[PredictionRecord] = []
    if wanted:
        receipt = received_ms if prediction_receipt_ms is None else prediction_receipt_ms
        if receipt is None:
            raise ValueError("an explicit prediction receipt is required")
        forecast_call = ForecastCall(
            CYCLE,
            request.request_id,
            _PROVIDER,
            ACCOUNT,
            MODEL,
            Role.FORECASTER,
            pack.pack_ref,
            pack.as_of_exch_ms,
            receipt,
        )
        answer = ForecastV1.model_validate_json(raw)
        for row in answer.forecasts:
            prediction = PredictionRecord.of_row(
                row, forecast_call, at_utc_ns=(result_ms + 1) * _NS_PER_MS
            )
            predictions.append(prediction)
            chain.add(prediction)
    finish = chain.add(
        CycleFinishedRecord(
            at_utc_ns=(result_ms + 2) * _NS_PER_MS,
            cycle_id=CYCLE,
            started_record_hash=start.record_hash,
            pack_sha256=pack.content_sha256(),
            state=CycleFinishState.COMPLETE if complete else CycleFinishState.INCOMPLETE,
            requests=(
                CycleRequestFinish(
                    provider_id=_PROVIDER,
                    request_id=request.request_id,
                    attempt=0,
                    state=CycleRequestState.RESULT_RECORDED,
                    result_record_hash=call.record_hash,
                    reason_code=None,
                ),
            ),
            prediction_ids=tuple(sorted(row.prediction_id for row in predictions)),
        )
    )
    return TimedForecastChain(
        chain.entries, pack, start, plan, dispatch, call, finish, tuple(predictions)
    )


def _labels(chain: TimedForecastChain) -> tuple[OutcomeLabelRecord, ...]:
    return plan_labels(
        chain.entries,
        load_pack=Packs({chain.pack.content_sha256(): chain.pack}),
        candles=Market({symbol: bars(symbol) for symbol in chain.pack.symbol_names()}),
        now_ms=AS_OF_MS + 60_000 + 14_400_000 + 120_000,
        at_utc_ns=(AS_OF_MS + 15_000_000) * _NS_PER_MS,
    )


@pytest.mark.parametrize("complete", [True, False])
def test_v3_actual_receipt_direction_labels_include_incomplete(complete: bool) -> None:
    chain = timed_forecast_chain(complete=complete)
    labels = _labels(chain)
    assert len(labels) == 4
    assert all(row.status is LabelStatus.RESOLVED for row in labels)
    assert {row.subject_id for row in labels} == {row.prediction_id for row in chain.predictions}
    assert all(
        row.direction is not None and row.direction.ref_open_ms == AS_OF_MS + 60_000
        for row in labels
    )


@pytest.mark.parametrize("received", [None, _DEADLINE_MS + 1])
def test_unknown_or_late_actual_receipt_remains_data_without_labels(received: int | None) -> None:
    chain = timed_forecast_chain(received_ms=received)
    assert chain.predictions == ()
    assert _labels(chain) == ()
    assert isinstance(chain.call.record, AiCallRecordV3)
    assert chain.call.record.received.exchange_ms == received


@pytest.mark.parametrize("received", [None, _DEADLINE_MS + 1, AS_OF_MS + 45_000])
def test_unproven_or_different_prediction_receipt_is_not_labelled(received: int | None) -> None:
    chain = timed_forecast_chain(
        received_ms=received, include_predictions=True, prediction_receipt_ms=AS_OF_MS + 46_000
    )
    with pytest.raises(LabelRefusedError, match="LABEL_PREDICTION_BINDING_REFUSED"):
        _labels(chain)


@pytest.mark.parametrize(
    "field", ["dispatch_record_hash", "planned_record_hash", "started_record_hash"]
)
def test_original_plan_debit_and_start_hashes_are_required(field: str) -> None:
    chain = timed_forecast_chain()
    target = {
        "dispatch_record_hash": chain.call,
        "planned_record_hash": chain.dispatch,
        "started_record_hash": chain.plan,
    }[field]
    changed = type(target.record).model_validate(
        {**target.record.body(), field: OTHER_SHA}, strict=True
    )
    entries = sealed([changed if entry is target else entry.record for entry in chain.entries])
    broken = TimedForecastChain(
        entries,
        chain.pack,
        chain.start,
        chain.plan,
        chain.dispatch,
        chain.call,
        chain.finish,
        chain.predictions,
    )
    with pytest.raises(LabelRefusedError, match="LABEL_PREDICTION_BINDING_REFUSED"):
        _labels(broken)


def test_v3_candidate_uses_original_prefix_and_history_cut() -> None:
    chain = timed_forecast_chain()
    load = Packs({chain.pack.content_sha256(): chain.pack})
    cycle = _cycle(chain.entries, CYCLE, load)
    results = _results(cycle)
    pooled = sealed(
        [
            PoolRecord.of(result, cycle_id=CYCLE, at_utc_ns=chain.finish.record.at_utc_ns + 1)
            for result in results
        ],
        chain.entries,
    )
    plan = candidate_plan(pooled, CYCLE, load_pack=load, policy=POLICY)
    pending = plan.pending(at_utc_ns=plan.finish_utc_ns + 2)
    assert pending
    assert any(row.verdict is GateVerdict.CANDIDATE for row in pending)
    gated = sealed(pending, pooled)
    history = debate_history(gated, before_ms=AS_OF_MS + 900_000)
    assert {row.symbol for row in history} == set(chain.pack.symbol_names())
    assert debate_history(gated, before_ms=AS_OF_MS) == ()
    assert candidate_plan(gated, CYCLE, load_pack=load, policy=POLICY).complete
    # Snapshot changes after START cannot rewrite this cycle's frozen pool/gate.
    later = open_chain(AS_OF_MS + 900_000).entries
    extended = sealed([entry.record for entry in later], gated)
    assert candidate_plan(extended, CYCLE, load_pack=load, policy=POLICY).complete


def test_legacy_start_has_no_invented_policy_or_labels() -> None:
    old = Cycle()
    start = old.start_v1()
    row = old.prediction()
    prefix = sealed([start, row])
    entries = sealed([old.finish(prefix[0].record_hash, (row.prediction_id,))], prefix)
    assert isinstance(entries[0].record, CycleStartedRecord)
    assert (
        plan_labels(
            entries,
            load_pack=Packs(),
            candles=Market(),
            now_ms=AS_OF_MS + 20_000_000,
            at_utc_ns=(AS_OF_MS + 20_000_000) * _NS_PER_MS,
        )
        == ()
    )
    with pytest.raises(PoolRefusedError, match="POOL_HORIZON_POLICY_UNRECORDED"):
        _cycle(entries, CYCLE, Packs())
