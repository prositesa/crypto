"""B8 actual journal-to-pool consumer over original durable inputs.

A START/v2 captures its human pool policy. Its hash-linked prefix owns the
persisted weight/calibration snapshots; later snapshots and current settings
cannot change replay. A historical START/v1 remains HOLD. This consumer fits no
weights, manufactures no empty history, and grants no provider/trading authority.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

from trader.agent.brain.journal import BrainJournal
from trader_domain.brain_catalog import Role
from trader_domain.brain_ensemble import (
    MAX_MIN_OK,
    EnsemblePolicy,
    PoolForecast,
    PoolResult,
    PoolSubject,
    Voter,
    pool,
    weights_of,
)
from trader_domain.brain_ids import MAX_INT64
from trader_domain.brain_outputs import ForecastStatus, ForecastV1, OutputSchemaId
from trader_domain.brain_pack import EvidencePack
from trader_domain.brain_records import (
    AiCallRecord,
    AiDispatchRecord,
    CalibrationSnapshotRecord,
    CheckStatus,
    CycleFinishedRecord,
    CycleFinishState,
    CycleRequestState,
    CycleStartedRecord,
    CycleStartedRecordV2,
    ForecastCall,
    JournalEntry,
    PoolRecord,
    PredictionRecord,
    WeightSnapshotRecord,
    read_entry,
)
from trader_domain.brain_scoring import ScoreCell, probs_of_counts, probs_of_percents
from trader_domain.brain_targets import TARGET_VERSION
from trader_domain.brain_wire import CallOutcome, CallPurpose
from trader_domain.canonical_json import canonical_bytes, loads_strict

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader_domain.brain_calibration import CalibrationSnapshot
    from trader_domain.brain_weights import WeightSnapshot
    from trader_domain.clock import Clock

_VERSION = re.compile(r"(?:rust-v)?(0|[1-9][0-9]{0,8})\.[0-9]+\.[0-9]+(?:[-+][0-9A-Za-z._-]+)?")
_HOUR = 3600
_FOUR_HOURS = 14400
type _Predictions = tuple[tuple[PredictionRecord, int | None], ...]


class PoolRefusedError(RuntimeError):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True, slots=True)
class PoolRun:
    cycle_id: str
    record_hashes: tuple[str, ...]
    reason: str | None


@dataclass(frozen=True, slots=True)
class _Cycle:
    start: CycleStartedRecordV2
    finish: CycleFinishedRecord
    finish_index: int
    prefix: tuple[JournalEntry, ...]
    records: tuple[JournalEntry, ...]
    pack: EvidencePack


def _major(version: str) -> int:
    match = _VERSION.fullmatch(version)
    if match is None:
        raise PoolRefusedError("POOL_CLI_MAJOR_UNAVAILABLE")
    return int(match[1])


def _cycle(
    entries: tuple[JournalEntry, ...], cycle_id: str, load: Callable[[str], EvidencePack | None]
) -> _Cycle:
    starts = [
        (i, e)
        for i, e in enumerate(entries)
        if isinstance(e.record, (CycleStartedRecord, CycleStartedRecordV2))
        and e.record.cycle_id == cycle_id
    ]
    ends = [
        (i, e)
        for i, e in enumerate(entries)
        if isinstance(e.record, CycleFinishedRecord) and e.record.cycle_id == cycle_id
    ]
    if len(starts) != 1 or len(ends) != 1:
        raise PoolRefusedError("POOL_CLOSED_CYCLE_REQUIRED")
    start_index, start_entry = starts[0]
    end_index, end_entry = ends[0]
    start, finish = start_entry.record, end_entry.record
    if type(start) is CycleStartedRecord:
        raise PoolRefusedError("POOL_HORIZON_POLICY_UNRECORDED")
    if not isinstance(start, CycleStartedRecordV2) or not isinstance(finish, CycleFinishedRecord):
        raise PoolRefusedError("POOL_NATIVE_CYCLE_REQUIRED")
    if (
        start_index >= end_index
        or finish.started_record_hash != start_entry.record_hash
        or finish.pack_sha256 != start.pack_sha256
        or finish.state is not CycleFinishState.COMPLETE
    ):
        raise PoolRefusedError("POOL_CLOSED_CYCLE_REQUIRED")
    pack = load(start.pack_sha256)
    if type(pack) is not EvidencePack:
        raise PoolRefusedError("POOL_ORIGINAL_PACK_UNAVAILABLE")
    pack = EvidencePack.model_validate_json(canonical_bytes(pack.model_dump(mode="python")))
    if (
        pack.content_sha256() != start.pack_sha256
        or pack.pack_ref != start.pack_ref
        or tuple(sorted(row.symbol for row in pack.symbols)) != start.symbols
    ):
        raise PoolRefusedError("POOL_PACK_BINDING_REFUSED")
    return _Cycle(
        start, finish, end_index, entries[:start_index], entries[start_index + 1 : end_index], pack
    )


def _call_binding(call: AiCallRecord, debit: AiDispatchRecord, cycle: _Cycle) -> None:
    names = (
        "request_id",
        "cycle_id",
        "episode_id",
        "symbol",
        "role",
        "purpose",
        "round_no",
        "attempt",
        "output_schema_id",
        "pack_sha256",
        "pack_ref",
        "prompt_sha256",
        "deadline_utc_ns",
    )
    if (
        any(getattr(call, name) != getattr(debit, name) for name in names)
        or (call.result.provider_id, call.result.account_id, call.result.model)
        != (debit.provider_id, debit.account_id, debit.model_id)
        or call.result.received_utc_ns > call.deadline_utc_ns
        or not debit.at_utc_ns <= call.at_utc_ns
    ):
        raise PoolRefusedError("POOL_CALL_BINDING_REFUSED")
    if (call.cycle_id, call.role, call.purpose, call.pack_sha256, call.pack_ref) != (
        cycle.start.cycle_id,
        Role.FORECASTER,
        CallPurpose.DECISION,
        cycle.start.pack_sha256,
        cycle.start.pack_ref,
    ):
        raise PoolRefusedError("POOL_CALL_BINDING_REFUSED")


def _one_prediction(
    row: PredictionRecord,
    source: ForecastV1,
    call: AiCallRecord,
    debit: AiDispatchRecord,
    cycle: _Cycle,
) -> None:
    if not call.at_utc_ns <= row.at_utc_ns <= cycle.finish.at_utc_ns or (
        row.cycle_id,
        row.provider,
        row.account_id,
        row.model_id,
        row.role,
        row.pack_ref,
        row.as_of_exch_ms,
    ) != (
        cycle.start.cycle_id,
        debit.provider_id,
        debit.account_id,
        debit.model_id,
        Role.FORECASTER,
        cycle.start.pack_ref,
        cycle.pack.as_of_exch_ms,
    ):
        raise PoolRefusedError("POOL_PREDICTION_BINDING_REFUSED")
    symbol = next((answer for answer in source.forecasts if answer.symbol == row.symbol), None)
    if symbol is None:
        raise PoolRefusedError("POOL_PREDICTION_BINDING_REFUSED")
    expected = PredictionRecord.of_row(
        symbol,
        ForecastCall(
            row.cycle_id,
            row.request_id,
            row.provider,
            row.account_id,
            row.model_id,
            row.role,
            row.pack_ref,
            row.as_of_exch_ms,
            row.receipt_exch_ms,
        ),
        at_utc_ns=row.at_utc_ns,
    )
    if row != expected:
        raise PoolRefusedError("POOL_PREDICTION_BINDING_REFUSED")


def _parsed(
    call: AiCallRecord,
    debit: AiDispatchRecord,
    given: tuple[tuple[int, PredictionRecord], ...],
    call_index: int,
    cycle: _Cycle,
) -> _Predictions:
    if call.check is not CheckStatus.PARSED:
        if given:
            raise PoolRefusedError("POOL_PREDICTION_BINDING_REFUSED")
        return ()
    if (
        call.result.outcome is not CallOutcome.OK
        or call.result.output_json is None
        or call.output_schema_id != OutputSchemaId.FORECAST.value
    ):
        raise PoolRefusedError("POOL_PARSED_CALL_REQUIRED")
    answer = ForecastV1.model_validate_json(
        canonical_bytes(loads_strict(call.result.output_json.encode("utf-8")))
    )
    if (
        answer.pack_hash != cycle.start.pack_ref
        or tuple(sorted(row.symbol for row in answer.forecasts)) != cycle.start.symbols
        or len(given) != len(answer.forecasts)
    ):
        raise PoolRefusedError("POOL_ANSWER_BINDING_REFUSED")
    major = (
        _major(call.result.cli_version)
        if any(row.status is ForecastStatus.FORECAST for row in answer.forecasts)
        else None
    )
    captured = []
    for index, row in given:
        if index <= call_index:
            raise PoolRefusedError("POOL_PREDICTION_BINDING_REFUSED")
        _one_prediction(row, answer, call, debit, cycle)
        captured.append((row, major))
    return tuple(captured)


def _predictions(cycle: _Cycle) -> _Predictions:
    entries = cycle.records
    calls = {
        entry.record_hash: (index, entry.record)
        for index, entry in enumerate(entries)
        if type(entry.record) is AiCallRecord
    }
    debits = {
        entry.record.request_id: (index, entry.record)
        for index, entry in enumerate(entries)
        if type(entry.record) is AiDispatchRecord
    }
    predictions = tuple(
        (index, entry.record)
        for index, entry in enumerate(entries)
        if isinstance(entry.record, PredictionRecord)
        and entry.record.cycle_id == cycle.start.cycle_id
    )
    if tuple(
        sorted(row.prediction_id for _, row in predictions)
    ) != cycle.finish.prediction_ids or {
        row.provider_id for row in cycle.finish.requests if row.attempt == 0
    } != set(cycle.start.providers):
        raise PoolRefusedError("POOL_TERMINAL_BINDING_REFUSED")
    captured: list[tuple[PredictionRecord, int | None]] = []
    for request in cycle.finish.requests:
        given = tuple(
            (index, row) for index, row in predictions if row.request_id == request.request_id
        )
        if request.state is not CycleRequestState.RESULT_RECORDED:
            if given:
                raise PoolRefusedError("POOL_PREDICTION_BINDING_REFUSED")
            continue
        found, original = (
            calls.get(request.result_record_hash or ""),
            debits.get(request.request_id),
        )
        if found is None or original is None:
            raise PoolRefusedError("POOL_CALL_BINDING_REFUSED")
        call_index, call = found
        debit_index, debit = original
        if (
            debit_index >= call_index
            or call.request_id != request.request_id
            or call.result.provider_id is not request.provider_id
        ):
            raise PoolRefusedError("POOL_CALL_BINDING_REFUSED")
        _call_binding(call, debit, cycle)
        captured.extend(_parsed(call, debit, given, call_index, cycle))
    identities = tuple(sorted(row.prediction_id for row, _ in captured))
    if identities != cycle.finish.prediction_ids or len(set(identities)) != len(identities):
        raise PoolRefusedError("POOL_PREDICTION_BINDING_REFUSED")
    return tuple(captured)


def _snapshots(cycle: _Cycle, horizon: int) -> tuple[WeightSnapshot, CalibrationSnapshot]:
    weights = [
        entry.record
        for entry in cycle.prefix
        if isinstance(entry.record, WeightSnapshotRecord)
        and (
            entry.record.snapshot.role,
            entry.record.snapshot.target_version,
            entry.record.snapshot.horizon_s,
        )
        == (Role.FORECASTER, TARGET_VERSION, horizon)
    ]
    calibrations = [
        entry.record
        for entry in cycle.prefix
        if isinstance(entry.record, CalibrationSnapshotRecord)
    ]
    if not weights or not calibrations:
        raise PoolRefusedError("POOL_SNAPSHOT_UNAVAILABLE")
    weight, calibration = weights[-1], calibrations[-1]
    if any(
        row.at_utc_ns > cycle.start.at_utc_ns or row.snapshot.as_of_ms > cycle.pack.as_of_exch_ms
        for row in (weight, calibration)
    ):
        raise PoolRefusedError("POOL_SNAPSHOT_CUT_REFUSED")
    return weight.snapshot, calibration.snapshot


def _forecasts(
    captured: _Predictions,
    symbol: str,
    horizon: int,
    weight: WeightSnapshot,
    calibration: CalibrationSnapshot,
) -> tuple[PoolForecast, ...]:
    forecasts = []
    for prediction, major in captured:
        if prediction.symbol != symbol or prediction.status is ForecastStatus.ABSTAIN:
            continue
        if major is None:
            raise PoolRefusedError("POOL_CLI_MAJOR_UNAVAILABLE")
        member = next((row for row in weight.members if row.provider is prediction.provider), None)
        if member is None or (member.model_id, member.cli_major) != (prediction.model_id, major):
            raise PoolRefusedError("POOL_WEIGHT_CELL_UNAVAILABLE")
        cell = ScoreCell(
            provider=prediction.provider,
            model_id=prediction.model_id,
            cli_major=major,
            role=Role.FORECASTER,
            target_version=TARGET_VERSION,
            horizon_s=horizon,
        )
        maps = [row for row in calibration.cells if row.cell == cell]
        if len(maps) != 1 or maps[0].as_of_ms > calibration.as_of_ms:
            raise PoolRefusedError("POOL_CALIBRATION_CELL_UNAVAILABLE")
        triplet = prediction.h1 if horizon == _HOUR else prediction.h4
        probabilities = (
            None
            if triplet is None
            else probs_of_percents(triplet.up_pct, triplet.flat_pct, triplet.down_pct)
        )
        forecasts.append(
            PoolForecast(
                Voter(prediction.provider, prediction.account_id, prediction.model_id, maps[0].a),
                symbol,
                horizon,
                prediction.pack_ref,
                prediction.status,
                probabilities,
            )
        )
    return tuple(forecasts)


def _results(cycle: _Cycle) -> tuple[PoolResult, ...]:
    captured = _predictions(cycle)
    results = []
    for symbol in cycle.start.symbols:
        facts = cycle.pack.facts_of(symbol)
        if facts is None or facts.stats is None:
            raise PoolRefusedError("POOL_CLIMATOLOGY_UNAVAILABLE")
        for horizon in cycle.start.horizons_s:
            weight, calibration = _snapshots(cycle, horizon)
            forecasts = _forecasts(captured, symbol, horizon, weight, calibration)
            counts = facts.stats.clim_1h if horizon == _HOUR else facts.stats.clim_4h
            policy = EnsemblePolicy(
                min_ok=cycle.start.pool_min_ok, local_weight_cap=weight.local_weight_cap
            )
            results.append(
                pool(
                    forecasts,
                    weights_of(weight),
                    probs_of_counts(counts),
                    weight.w_clim,
                    subject=PoolSubject(cycle.pack.pack_ref, symbol, horizon),
                    policy=policy,
                )
            )
    return tuple(results)


def _matches(
    entries: tuple[JournalEntry, ...], cycle: _Cycle, results: tuple[PoolResult, ...]
) -> tuple[JournalEntry | None, ...]:
    existing = [
        (index, entry)
        for index, entry in enumerate(entries)
        if isinstance(entry.record, PoolRecord) and entry.record.cycle_id == cycle.start.cycle_id
    ]
    subjects = {(result.subject.symbol, result.subject.horizon_s) for result in results}
    if any(
        not isinstance(entry.record, PoolRecord)
        or (entry.record.pool.symbol, entry.record.pool.horizon_s) not in subjects
        for _, entry in existing
    ):
        raise PoolRefusedError("POOL_REPLAY_BINDING_REFUSED")
    matches: list[JournalEntry | None] = []
    for result in results:
        same = [
            (index, entry)
            for index, entry in existing
            if isinstance(entry.record, PoolRecord)
            and (entry.record.pool.symbol, entry.record.pool.horizon_s)
            == (result.subject.symbol, result.subject.horizon_s)
        ]
        if len(same) > 1:
            raise PoolRefusedError("POOL_REPLAY_BINDING_REFUSED")
        if same:
            index, entry = same[0]
            if (
                index <= cycle.finish_index
                or not isinstance(entry.record, PoolRecord)
                or entry.record.pool_sha256 != result.sha256()
            ):
                raise PoolRefusedError("POOL_REPLAY_BINDING_REFUSED")
            matches.append(entry)
        else:
            matches.append(None)
    return tuple(matches)


class ForecastPool:
    """Actual durable input/output owner, with explicitly trusted composition seams."""

    def __init__(
        self,
        journal: BrainJournal,
        clock: Clock,
        *,
        load_pack: Callable[[str], EvidencePack | None],
        minimum_ok: Callable[[], int],
    ) -> None:
        if type(journal) is not BrainJournal or not all(
            callable(port) for port in (load_pack, minimum_ok)
        ):
            raise PoolRefusedError("POOL_OWNER_REQUIRED")
        self.journal, self.clock = journal, clock
        self._load, self._minimum = load_pack, minimum_ok
        self.last_refusal: str | None = None

    def minimum_ok(self) -> int:
        value = self._minimum()
        if type(value) is not int or not 1 <= value <= MAX_MIN_OK:
            raise PoolRefusedError("POOL_NATIVE_POLICY_REQUIRED")
        return value

    def recover(self) -> tuple[PoolRun, ...]:
        entries = tuple(read_entry(entry.line()) for entry in self.journal.replay())
        ids = tuple(
            entry.record.cycle_id
            for entry in entries
            if isinstance(entry.record, CycleFinishedRecord)
        )
        return tuple(self.persist(cycle_id) for cycle_id in ids)

    def persist(self, cycle_id: str) -> PoolRun:
        try:
            entries = tuple(read_entry(entry.line()) for entry in self.journal.replay())
            cycle = _cycle(entries, cycle_id, self._load)
            results = _results(cycle)
            matches = _matches(entries, cycle, results)
            # All subjects/cells/existing rows validate BEFORE any new append.
            hashes = self._publish(cycle, results, matches)
            self.last_refusal = None
            return PoolRun(cycle_id, hashes, None)
        except (ValueError, TypeError, ArithmeticError):
            self.last_refusal = "POOL_NATIVE_DATA_REFUSED"
        except PoolRefusedError as error:
            self.last_refusal = error.code
        return PoolRun(cycle_id, (), self.last_refusal)

    def _publish(
        self,
        cycle: _Cycle,
        results: tuple[PoolResult, ...],
        matches: tuple[JournalEntry | None, ...],
    ) -> tuple[str, ...]:
        hashes = []
        for result, previous in zip(results, matches, strict=True):
            entry = previous
            if entry is None:
                now = self.clock.now_utc_ns()
                if type(now) is not int or not cycle.finish.at_utc_ns <= now <= MAX_INT64:
                    raise PoolRefusedError("POOL_CLOCK_REFUSED")
                entry = self.journal.append(
                    PoolRecord.of(result, cycle_id=cycle.start.cycle_id, at_utc_ns=now)
                )
            hashes.append(entry.record_hash)
        return tuple(hashes)
