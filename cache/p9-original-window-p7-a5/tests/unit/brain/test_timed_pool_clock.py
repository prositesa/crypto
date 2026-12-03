"""Clock-step controls for the original journal-backed timed forecast pool."""

from __future__ import annotations

import hashlib
import json
from typing import TYPE_CHECKING, Literal

import pytest

from tests.unit.brain import pack_builders as packs
from tests.unit.brain import record_builders as old
from tests.unit.brain.test_pool_runtime import snapshots
from tests.unit.service.canary_status_fixture import MODEL as CODEX_MODEL
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.pool import ForecastPool, _cycle, _predictions
from trader.agent.brain.prompts import compile_forecast_call
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.routing import ForecastRoute
from trader.agent.brain.timing import deadline_at_exchange
from trader_domain.brain_catalog import ProviderId, Role
from trader_domain.brain_outputs import ForecastV1
from trader_domain.brain_records import (
    AiCallRecordV3,
    AiDispatchRecordV3,
    CalibrationSnapshotRecord,
    CheckStatus,
    CycleFinishedRecord,
    CycleFinishState,
    CyclePolicySnapshotV1,
    CycleRequestFinish,
    CycleRequestState,
    CycleStartedRecordV3,
    ExchangeTimingV1,
    ForecastCall,
    PoolRecord,
    PredictionRecord,
    WeightSnapshotRecord,
)
from trader_domain.brain_wire import CallPurpose
from trader_domain.clock import (
    NS_PER_MS,
    NS_PER_S,
    ClockOffsetPolicy,
    ClockOffsetSnapshot,
    ManualClock,
    OffsetSample,
)
from trader_domain.clock_service import OwnedExchangeObservation
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    from pathlib import Path

    from trader_domain.brain_pack import EvidencePack
    from trader_domain.brain_records import JournalEntry


_PROVIDER = ProviderId.CLAUDE_CLI
_OPEN_DELAY_S = 30
_FORECAST_WINDOW_S = 150
_HORIZONS_S = (3600, 14400)
_DISPATCH_DELAY_S = 2
_ROLLBACK_RECEIPT_MS = 50
_FORWARD_MARGIN_MS = 100
_DEADLINE_EXCH_MS = packs.AS_OF_MS + (_OPEN_DELAY_S + _FORECAST_WINDOW_S) * 1000


def _observe(clock: ManualClock, offset_ns: int, *, available: bool = True) -> ExchangeTimingV1:
    monotonic, host = clock.monotonic_ns(), clock.now_utc_ns()
    sample = OffsetSample(offset_ns, 0, 0, host, monotonic, (host + offset_ns) // NS_PER_MS)
    owner_point = ClockOffsetSnapshot(
        policy=ClockOffsetPolicy(),
        samples=(sample,) if available else (),
        invalidated=not available,
    ).project(host_utc_ns=host, monotonic_ns=monotonic)
    return ExchangeTimingV1.from_owned(OwnedExchangeObservation(VenueId.BINANCE, owner_point))


def _start(
    journal: BrainJournal,
    clock: ManualClock,
    pack: EvidencePack,
    providers: tuple[ProviderId, ...],
) -> JournalEntry:
    original = _observe(clock, 0)
    deadline = deadline_at_exchange(original, _DEADLINE_EXCH_MS)
    return journal.append(
        CycleStartedRecordV3(
            at_utc_ns=clock.now_utc_ns(),
            cycle_id=packs.CYCLE,
            boundary_exch_ms=packs.AS_OF_MS,
            pack_sha256=pack.content_sha256(),
            pack_ref=pack.pack_ref,
            symbols=pack.symbol_names(),
            providers=tuple(sorted(providers)),
            horizons_s=_HORIZONS_S,
            pool_min_ok=1,
            started=original,
            forecast_deadline=deadline,
            original_cycle_policy=CyclePolicySnapshotV1(
                enabled=True,
                symbols=pack.symbol_names(),
                cycle_offset_s=_OPEN_DELAY_S,
                forecast_deadline_s=_FORECAST_WINDOW_S,
                horizons_s=_HORIZONS_S,
                max_repair=1,
            ),
        )
    )


def _dispatch(
    journal: BrainJournal,
    clock: ManualClock,
    pack: EvidencePack,
    start: JournalEntry,
    route: ForecastRoute,
    *,
    timing_available: bool = True,
) -> JournalEntry:
    original = start.record
    assert isinstance(original, CycleStartedRecordV3)
    deadline = original.forecast_deadline
    clock.advance_ns(NS_PER_S)
    compiled = compile_forecast_call(
        route,
        packs.CYCLE,
        pack,
        deadline.deadline_utc_ns,
        0,
        None,
    )
    plan = compiled.plan(
        provider_id=route.provider_id,
        episode_id=None,
        symbol=None,
        round_no=0,
        attempt=0,
        started_record_hash=start.record_hash,
        episode_opened_record_hash=None,
        original_deadline=deadline,
        at_utc_ns=clock.now_utc_ns(),
    )
    planned = journal.append(plan)
    clock.advance_ns(NS_PER_S)
    return journal.append(
        AiDispatchRecordV3(
            at_utc_ns=clock.now_utc_ns(),
            request_id=plan.request.request_id,
            cycle_id=packs.CYCLE,
            episode_id=None,
            symbol=None,
            provider_id=route.provider_id,
            account_id=route.account_id,
            model_id=route.model_id,
            role=Role.FORECASTER,
            purpose=CallPurpose.DECISION,
            round_no=0,
            attempt=0,
            output_schema_id=plan.request.output_schema_id,
            pack_sha256=pack.content_sha256(),
            pack_ref=pack.pack_ref,
            prompt_sha256=plan.prompt_sha256,
            charter_sha256=old.EMPTY_SHA,
            context_ref="pool-clock-unit",
            context_generation=1,
            context_sha256=old.OTHER_SHA,
            deadline_utc_ns=deadline.deadline_utc_ns,
            planned_record_hash=planned.record_hash,
            dispatched=_observe(clock, 0, available=timing_available),
        )
    )


def _append_result(
    journal: BrainJournal,
    clock: ManualClock,
    pack: EvidencePack,
    dispatch: JournalEntry,
    wall_step_ms: int,
    elapsed_ms: int,
) -> JournalEntry:
    debit = dispatch.record
    assert isinstance(debit, AiDispatchRecordV3)
    before = clock.monotonic_ns()
    step_ns = wall_step_ms * NS_PER_MS
    clock.step_utc_ns(step_ns)
    assert clock.monotonic_ns() == before
    runner_started = clock.now_utc_ns()
    clock.advance_ns(elapsed_ms * NS_PER_MS)
    captured = _observe(clock, 0)
    raw = json.dumps(packs.forecast_answer(pack))
    native = old.call_result(
        request_id=debit.request_id,
        provider_id=debit.provider_id,
        account_id=debit.account_id,
        model=debit.model_id,
        output_json=raw,
        output_sha256=hashlib.sha256(raw.encode("utf-8")).hexdigest(),
        started_utc_ns=runner_started,
        received_utc_ns=clock.now_utc_ns(),
        latency_ms=elapsed_ms,
    )
    return journal.append(
        AiCallRecordV3(
            at_utc_ns=clock.now_utc_ns(),
            request_id=debit.request_id,
            cycle_id=debit.cycle_id,
            episode_id=None,
            symbol=None,
            role=debit.role,
            purpose=debit.purpose,
            round_no=debit.round_no,
            attempt=debit.attempt,
            output_schema_id=debit.output_schema_id,
            pack_sha256=debit.pack_sha256,
            pack_ref=debit.pack_ref,
            prompt_sha256=debit.prompt_sha256,
            deadline_utc_ns=debit.deadline_utc_ns,
            result=native,
            check=CheckStatus.PARSED,
            check_reason=None,
            check_message=None,
            dispatch_record_hash=dispatch.record_hash,
            received=captured,
        )
    )


def _append_predictions(
    journal: BrainJournal,
    clock: ManualClock,
    pack: EvidencePack,
    call: JournalEntry,
) -> tuple[str, ...]:
    record = call.record
    assert isinstance(record, AiCallRecordV3)
    assert record.result.output_json is not None
    assert record.received.exchange_ms is not None
    answer = ForecastV1.model_validate_json(record.result.output_json)
    input_call = ForecastCall(
        record.cycle_id,
        record.request_id,
        record.result.provider_id,
        record.result.account_id,
        record.result.model,
        record.role,
        record.pack_ref,
        pack.as_of_exch_ms,
        record.received.exchange_ms,
    )
    predictions = tuple(
        PredictionRecord.of_row(row, input_call, at_utc_ns=clock.now_utc_ns())
        for row in answer.forecasts
    )
    for row in predictions:
        journal.append(row)
    return tuple(row.prediction_id for row in predictions)


def _finish(
    journal: BrainJournal,
    clock: ManualClock,
    pack: EvidencePack,
    start: JournalEntry,
    calls: tuple[JournalEntry, ...],
) -> None:
    requests = []
    predictions: list[str] = []
    for call in calls:
        record = call.record
        assert isinstance(record, AiCallRecordV3)
        predictions.extend(_append_predictions(journal, clock, pack, call))
        requests.append(
            CycleRequestFinish(
                provider_id=record.result.provider_id,
                request_id=record.request_id,
                attempt=record.attempt,
                state=CycleRequestState.RESULT_RECORDED,
                result_record_hash=call.record_hash,
                reason_code=None,
            )
        )
    journal.append(
        CycleFinishedRecord(
            at_utc_ns=clock.now_utc_ns(),
            cycle_id=packs.CYCLE,
            started_record_hash=start.record_hash,
            pack_sha256=pack.content_sha256(),
            state=CycleFinishState.COMPLETE,
            requests=tuple(sorted(requests, key=lambda request: request.request_id)),
            prediction_ids=tuple(sorted(predictions)),
        )
    )


@pytest.mark.parametrize("wall_step_ms", [-200, 200], ids=["wall-rollback", "wall-forward"])
def test_owned_in_window_receipt_reaches_pool_after_wall_step(
    tmp_path: Path, wall_step_ms: int
) -> None:
    """A fresh selected sample retains actual corrected exchange and the original mono cap."""
    pack = packs.evidence_pack()
    clock = ManualClock(packs.AS_OF_MS * NS_PER_MS + _OPEN_DELAY_S * NS_PER_S)
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        snapshots(journal, clock, pack, old.MODEL)
        start = _start(journal, clock, pack, (_PROVIDER,))
        route = ForecastRoute(_PROVIDER, packs.ACCOUNT, old.MODEL, old.EMPTY_SHA, 1, 900)
        dispatch = _dispatch(journal, clock, pack, start, route)
        elapsed_ms = (
            _ROLLBACK_RECEIPT_MS
            if wall_step_ms < 0
            else (_FORECAST_WINDOW_S - _DISPATCH_DELAY_S) * 1000 - _FORWARD_MARGIN_MS
        )
        call = _append_result(journal, clock, pack, dispatch, wall_step_ms, elapsed_ms)
        debit, result = dispatch.record, call.record
        assert isinstance(debit, AiDispatchRecordV3)
        assert isinstance(result, AiCallRecordV3)
        received = result.received
        assert received.exchange_ms == (
            packs.AS_OF_MS + (_OPEN_DELAY_S + _DISPATCH_DELAY_S) * 1000 + elapsed_ms + wall_step_ms
        )
        if wall_step_ms < 0:
            assert result.at_utc_ns < debit.at_utc_ns
            # The persisted receipt stays intact if wall time steps again before publication.
            clock.step_utc_ns(-NS_PER_MS)
            assert clock.now_utc_ns() < result.at_utc_ns
        else:
            assert result.result.received_utc_ns > debit.deadline_utc_ns
            assert received.exchange_ms is not None
            assert received.exchange_ms > _DEADLINE_EXCH_MS
            original = start.record
            assert isinstance(original, CycleStartedRecordV3)
            origin = original.forecast_deadline.origin.observation
            point = received.observation
            assert origin is not None
            assert point is not None
            assert (
                point.monotonic_ns - origin.monotonic_ns
                == (_FORECAST_WINDOW_S * 1000 - _FORWARD_MARGIN_MS) * NS_PER_MS
            )
        _finish(journal, clock, pack, start, (call,))
        pool = ForecastPool(
            journal, clock, load_pack={pack.content_sha256(): pack}.get, minimum_ok=lambda: 1
        )
        run = pool.persist(packs.CYCLE)
        assert run.reason is None
        records = {entry.record_hash: entry.record for entry in journal.replay()}
        results = tuple(records[digest] for digest in run.record_hashes)
        assert len(results) == len(pack.symbol_names()) * len(_HORIZONS_S)
        for record in results:
            assert isinstance(record, PoolRecord)
            assert record.pool.ok_voters == 1
            assert record.pool.quorum_met


def test_recovered_receipt_keeps_predictions_but_excludes_only_unproved_voter(
    tmp_path: Path,
) -> None:
    pack = packs.evidence_pack()
    clock = ManualClock(packs.AS_OF_MS * NS_PER_MS + _OPEN_DELAY_S * NS_PER_S)
    other = ProviderId.CODEX_CLI
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        snapshots(journal, clock, pack, old.MODEL)
        start = _start(journal, clock, pack, (_PROVIDER, other))
        healthy_route = ForecastRoute(_PROVIDER, packs.ACCOUNT, old.MODEL, old.EMPTY_SHA, 1, 900)
        recovering_route = ForecastRoute(other, packs.ACCOUNT, CODEX_MODEL, old.OTHER_SHA, 1, 900)
        healthy = _dispatch(journal, clock, pack, start, healthy_route)
        missing = _dispatch(journal, clock, pack, start, recovering_route, timing_available=False)
        debit = missing.record
        assert isinstance(debit, AiDispatchRecordV3)
        assert debit.dispatched.exchange_ms is None
        good = _append_result(journal, clock, pack, healthy, 0, _ROLLBACK_RECEIPT_MS)
        recovered = _append_result(journal, clock, pack, missing, 0, _ROLLBACK_RECEIPT_MS)
        call = recovered.record
        assert isinstance(call, AiCallRecordV3)
        assert call.received.exchange_ms is not None

        _finish(journal, clock, pack, start, (good, recovered))
        prefix = journal.replay()
        load_pack = {pack.content_sha256(): pack}.get
        kept = _predictions(_cycle(prefix, packs.CYCLE, load_pack))
        assert {row.provider for row, _ in kept} == {_PROVIDER}
        original_ids = {
            entry.record.prediction_id
            for entry in prefix
            if isinstance(entry.record, PredictionRecord) and entry.record.provider is other
        }
        assert len(original_ids) == len(pack.symbol_names())

        pool = ForecastPool(journal, clock, load_pack=load_pack, minimum_ok=lambda: 1)
        result = pool.persist(packs.CYCLE)
        assert result.reason is None
        assert len(result.record_hashes) == len(pack.symbol_names()) * len(_HORIZONS_S)
        assert journal.replay()[: len(prefix)] == prefix
        for entry in journal.replay()[len(prefix) :]:
            row = entry.record
            assert isinstance(row, PoolRecord)
            assert row.pool.ok_voters == 1
            assert row.pool.quorum_met


@pytest.mark.parametrize("rollback_at", ["before-start", "after-finish"])
def test_public_pool_keeps_physical_prefix_after_utc_rollback(
    tmp_path: Path, rollback_at: Literal["before-start", "after-finish"]
) -> None:
    pack = packs.evidence_pack()
    due_ms = packs.AS_OF_MS + _OPEN_DELAY_S * 1000
    snapshot_wall_ms = due_ms + 1 if rollback_at == "before-start" else due_ms
    clock = ManualClock(snapshot_wall_ms * NS_PER_MS)
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        snapshots(journal, clock, pack, old.MODEL)
        if rollback_at == "before-start":
            mono = clock.monotonic_ns()
            clock.step_utc_ns(-NS_PER_MS)
            assert clock.monotonic_ns() == mono

        start = _start(journal, clock, pack, (_PROVIDER,))
        route = ForecastRoute(_PROVIDER, packs.ACCOUNT, old.MODEL, old.EMPTY_SHA, 1, 900)
        dispatch = _dispatch(journal, clock, pack, start, route)
        call = _append_result(journal, clock, pack, dispatch, 0, _ROLLBACK_RECEIPT_MS)
        _finish(journal, clock, pack, start, (call,))
        prefix = journal.replay()
        finish = prefix[-1].record
        assert isinstance(finish, CycleFinishedRecord)
        assert finish.started_record_hash == start.record_hash

        if rollback_at == "before-start":
            original = start.record
            assert isinstance(original, CycleStartedRecordV3)
            assert original.forecast_deadline.origin.exchange_ms == due_ms
            snapshot_records = [
                row.record
                for row in prefix[: prefix.index(start)]
                if isinstance(row.record, (WeightSnapshotRecord, CalibrationSnapshotRecord))
            ]
            assert snapshot_records
            assert all(row.snapshot.as_of_ms <= pack.as_of_exch_ms for row in snapshot_records)
            assert all(row.at_utc_ns > start.record.at_utc_ns for row in snapshot_records)
        else:
            mono = clock.monotonic_ns()
            clock.step_utc_ns(-NS_PER_MS)
            assert clock.monotonic_ns() == mono
            assert clock.now_utc_ns() < finish.at_utc_ns

        pool = ForecastPool(
            journal, clock, load_pack={pack.content_sha256(): pack}.get, minimum_ok=lambda: 1
        )
        run = pool.persist(packs.CYCLE)
        assert run.reason is None
        published = journal.replay()
        assert published[: len(prefix)] == prefix
        by_hash = {row.record_hash: row.record for row in published[len(prefix) :]}
        assert set(run.record_hashes) == set(by_hash)
        assert len(by_hash) == len(pack.symbol_names()) * len(_HORIZONS_S)
        for row in by_hash.values():
            assert isinstance(row, PoolRecord)
            assert row.at_utc_ns == clock.now_utc_ns()
            assert row.pool.quorum_met
        assert pool.persist(packs.CYCLE) == run
        assert journal.replay() == published
