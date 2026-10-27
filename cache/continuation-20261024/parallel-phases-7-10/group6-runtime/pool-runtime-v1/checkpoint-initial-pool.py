"""B8 actual journal-to-pool consumer; no forecast, snapshot or authority fabrication.

Only closed Core cycles, original persisted packs and snapshots preceding their
start are eligible. Missing facts refuse. This owner does not fit weights or
calibration, infer a CLI major from a model name, or use current settings to fill
a missing historical horizon policy. PoolRecord remains the accepted v1 shape.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal
from typing import TYPE_CHECKING

from trader.agent.brain.journal import BrainJournal
from trader_domain.brain_catalog import Role
from trader_domain.brain_ensemble import EnsemblePolicy, PoolForecast, PoolSubject, Voter, pool, probs_of, weights_of
from trader_domain.brain_ids import MAX_INT64
from trader_domain.brain_outputs import ForecastV1, OutputSchemaId
from trader_domain.brain_pack import EvidencePack
from trader_domain.brain_records import (
    AiCallRecord, AiDispatchRecord, CalibrationSnapshotRecord, CheckStatus,
    CycleFinishedRecord, CycleFinishState, CycleRequestState, CycleStartedRecord,
    ForecastCall, JournalEntry, PoolRecord, PredictionRecord, WeightSnapshotRecord, read_entry,
)
from trader_domain.brain_scoring import ScoreCell
from trader_domain.brain_targets import TARGET_VERSION
from trader_domain.brain_wire import CallOutcome, CallPurpose
from trader_domain.canonical_json import canonical_bytes, loads_strict

if TYPE_CHECKING:
    from trader_domain.brain_calibration import CalibrationSnapshot
    from trader_domain.brain_weights import WeightSnapshot
    from trader_domain.clock import Clock

_VERSION = re.compile(r"(?:rust-v)?(0|[1-9][0-9]{0,8})\.[0-9]+\.[0-9]+(?:[-+][0-9A-Za-z._-]+)?")
_HORIZONS = (3600, 14400)


class PoolRefusedError(RuntimeError):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True, slots=True)
class PoolRun:
    cycle_id: str
    record_hashes: tuple[str, ...]
    reason: str | None


def _major(version: str) -> int:
    match = _VERSION.fullmatch(version)
    if match is None:
        raise PoolRefusedError("POOL_CLI_MAJOR_UNAVAILABLE")
    return int(match[1])


def _horizons(value: tuple[int, ...]) -> tuple[int, ...]:
    if type(value) is not tuple or not value or any(type(h) is not int or h not in _HORIZONS for h in value) or tuple(sorted(set(value))) != value:
        raise PoolRefusedError("POOL_NATIVE_HORIZONS_REQUIRED")
    return value


def _call_binding(call: AiCallRecord, debit: AiDispatchRecord) -> None:
    names = ("request_id", "cycle_id", "episode_id", "symbol", "role", "purpose", "round_no", "attempt", "output_schema_id", "pack_sha256", "pack_ref", "prompt_sha256", "deadline_utc_ns")
    if any(getattr(call, name) != getattr(debit, name) for name in names) or (
        call.result.provider_id, call.result.account_id, call.result.model
    ) != (debit.provider_id, debit.account_id, debit.model_id) or call.result.received_utc_ns > call.deadline_utc_ns or not debit.at_utc_ns <= call.at_utc_ns:
        raise PoolRefusedError("POOL_CALL_BINDING_REFUSED")


def _predictions(entries: tuple[JournalEntry, ...], start: CycleStartedRecord, finish: CycleFinishedRecord, pack: EvidencePack) -> tuple[tuple[PredictionRecord, int], ...]:
    calls = {entry.record_hash: (index, entry.record) for index, entry in enumerate(entries) if type(entry.record) is AiCallRecord}
    debits = {entry.record.request_id: (index, entry.record) for index, entry in enumerate(entries) if type(entry.record) is AiDispatchRecord}
    predictions = [(index, entry.record) for index, entry in enumerate(entries) if type(entry.record) is PredictionRecord and entry.record.cycle_id == start.cycle_id]
    if tuple(sorted(row.prediction_id for _, row in predictions)) != finish.prediction_ids or {row.provider_id for row in finish.requests if row.attempt == 0} != set(start.providers):
        raise PoolRefusedError("POOL_TERMINAL_BINDING_REFUSED")
    captured: list[tuple[PredictionRecord, int]] = []
    seen: set[str] = set()
    for request in finish.requests:
        if request.state is not CycleRequestState.RESULT_RECORDED:
            if any(row.request_id == request.request_id for _, row in predictions):
                raise PoolRefusedError("POOL_PREDICTION_BINDING_REFUSED")
            continue
        found = calls.get(request.result_record_hash or "")
        original = debits.get(request.request_id)
        if found is None or original is None:
            raise PoolRefusedError("POOL_CALL_BINDING_REFUSED")
        call_index, call = found
        debit_index, debit = original
        _call_binding(call, debit)
        if debit_index >= call_index or (call.cycle_id, call.role, call.purpose, call.result.provider_id, call.pack_sha256, call.pack_ref) != (start.cycle_id, Role.FORECASTER, CallPurpose.DECISION, request.provider_id, start.pack_sha256, start.pack_ref):
            raise PoolRefusedError("POOL_CALL_BINDING_REFUSED")
        given = [(index, row) for index, row in predictions if row.request_id == request.request_id]
        if call.check is not CheckStatus.PARSED:
            if given:
                raise PoolRefusedError("POOL_PREDICTION_BINDING_REFUSED")
            continue
        if call.result.outcome is not CallOutcome.OK or call.result.output_json is None or call.output_schema_id != OutputSchemaId.FORECAST.value:
            raise PoolRefusedError("POOL_PARSED_CALL_REQUIRED")
        answer = ForecastV1.model_validate_json(canonical_bytes(loads_strict(call.result.output_json)))
        if answer.pack_hash != start.pack_ref or tuple(sorted(row.symbol for row in answer.symbols)) != start.symbols:
            raise PoolRefusedError("POOL_ANSWER_BINDING_REFUSED")
        if len(given) != len(answer.symbols):
            raise PoolRefusedError("POOL_PREDICTION_BINDING_REFUSED")
        major = _major(call.result.cli_version)
        for index, row in given:
            if row.prediction_id in seen or index <= call_index or not call.at_utc_ns <= row.at_utc_ns <= finish.at_utc_ns or (row.cycle_id, row.provider, row.account_id, row.model_id, row.role, row.pack_ref, row.as_of_exch_ms) != (start.cycle_id, request.provider_id, debit.account_id, debit.model_id, Role.FORECASTER, start.pack_ref, pack.as_of_exch_ms):
                raise PoolRefusedError("POOL_PREDICTION_BINDING_REFUSED")
            source = next((symbol for symbol in answer.symbols if symbol.symbol == row.symbol), None)
            if source is None:
                raise PoolRefusedError("POOL_PREDICTION_BINDING_REFUSED")
            expected = PredictionRecord.of_row(source, ForecastCall(row.cycle_id, row.request_id, row.provider, row.account_id, row.model_id, row.role, row.pack_ref, row.as_of_exch_ms, row.receipt_exch_ms), at_utc_ns=row.at_utc_ns)
            if expected != row:
                raise PoolRefusedError("POOL_PREDICTION_BINDING_REFUSED")
            seen.add(row.prediction_id)
            captured.append((row, major))
    if seen != set(finish.prediction_ids):
        raise PoolRefusedError("POOL_PREDICTION_BINDING_REFUSED")
    return tuple(captured)


def _snapshots(prefix: tuple[JournalEntry, ...], start: CycleStartedRecord, pack: EvidencePack, horizon: int) -> tuple[WeightSnapshot, CalibrationSnapshot]:
    weights = [entry.record for entry in prefix if type(entry.record) is WeightSnapshotRecord and (entry.record.snapshot.role, entry.record.snapshot.target_version, entry.record.snapshot.horizon_s) == (Role.FORECASTER, TARGET_VERSION, horizon)]
    calibrations = [entry.record for entry in prefix if type(entry.record) is CalibrationSnapshotRecord]
    if not weights or not calibrations:
        raise PoolRefusedError("POOL_SNAPSHOT_UNAVAILABLE")
    weight, calibration = weights[-1], calibrations[-1]
    if any(row.at_utc_ns > start.at_utc_ns or row.snapshot.as_of_ms > pack.as_of_exch_ms for row in (weight, calibration)):
        raise PoolRefusedError("POOL_SNAPSHOT_CUT_REFUSED")
    return weight.snapshot, calibration.snapshot


class ForecastPool:
    """One Core journal consumer; injected loaders/policy are composition, not authority.

    persist uses the cycle's captured native horizon policy. replay validates
    existing rows; it reports an unpooled historical cycle as HOLD because v1
    CYCLE_STARTED does not retain that policy. It never guesses it from settings.
    """

    def __init__(self, journal: BrainJournal, clock: Clock, *, load_pack: Callable[[str], EvidencePack | None], minimum_ok: Callable[[], int]) -> None:
        if type(journal) is not BrainJournal or not callable(load_pack) or not callable(minimum_ok):
            raise PoolRefusedError("POOL_OWNER_REQUIRED")
        self.journal, self.clock = journal, clock
        self._load, self._minimum = load_pack, minimum_ok
        self.last_refusal: str | None = None

    def persist(self, cycle_id: str, horizons: tuple[int, ...]) -> PoolRun:
        try:
            return self._persist(cycle_id, _horizons(horizons))
        except (ValueError, TypeError, ArithmeticError):
            self.last_refusal = "POOL_NATIVE_DATA_REFUSED"
            return PoolRun(cycle_id, (), self.last_refusal)
        except PoolRefusedError as error:
            self.last_refusal = error.code
            return PoolRun(cycle_id, (), error.code)

    def _persist(self, cycle_id: str, horizons: tuple[int, ...]) -> PoolRun:
        entries = tuple(read_entry(entry.line()) for entry in self.journal.replay())
        starts = [(i, e) for i, e in enumerate(entries) if type(e.record) is CycleStartedRecord and e.record.cycle_id == cycle_id]
        ends = [(i, e) for i, e in enumerate(entries) if type(e.record) is CycleFinishedRecord and e.record.cycle_id == cycle_id]
        if len(starts) != 1 or len(ends) != 1:
            raise PoolRefusedError("POOL_CLOSED_CYCLE_REQUIRED")
        start_index, start_entry = starts[0]
        end_index, end_entry = ends[0]
        start, finish = start_entry.record, end_entry.record
        if not isinstance(start, CycleStartedRecord) or not isinstance(finish, CycleFinishedRecord):
            raise PoolRefusedError("POOL_NATIVE_CYCLE_REQUIRED")
        if start_index >= end_index or finish.started_record_hash != start_entry.record_hash or finish.pack_sha256 != start.pack_sha256 or finish.state is not CycleFinishState.COMPLETE:
            raise PoolRefusedError("POOL_CLOSED_CYCLE_REQUIRED")
        pack = self._load(start.pack_sha256)
        if type(pack) is not EvidencePack:
            raise PoolRefusedError("POOL_ORIGINAL_PACK_UNAVAILABLE")
        pack = EvidencePack.model_validate_json(canonical_bytes(pack.model_dump(mode="python")))
        if pack.content_sha256() != start.pack_sha256 or pack.pack_ref != start.pack_ref or tuple(sorted(row.symbol for row in pack.symbols)) != start.symbols:
            raise PoolRefusedError("POOL_PACK_BINDING_REFUSED")
        captured = _predictions(entries[start_index + 1:end_index], start, finish, pack)
        minimum = self._minimum()
        if type(minimum) is not int or not 1 <= minimum <= 9:
            raise PoolRefusedError("POOL_NATIVE_POLICY_REQUIRED")
        existing = [entry for entry in entries if type(entry.record) is PoolRecord and entry.record.cycle_id == cycle_id]
        results = []
        for symbol in start.symbols:
            facts = pack.facts_of(symbol)
            if facts is None or facts.stats is None:
                raise PoolRefusedError("POOL_CLIMATOLOGY_UNAVAILABLE")
            for horizon in horizons:
                weight, calibration = _snapshots(entries[:start_index], start, pack, horizon)
                forecasts = []
                for prediction, major in captured:
                    if prediction.symbol != symbol:
                        continue
                    member = next((row for row in weight.members if row.provider is prediction.provider), None)
                    if member is None or (member.model_id, member.cli_major) != (prediction.model_id, major):
                        raise PoolRefusedError("POOL_WEIGHT_CELL_UNAVAILABLE")
                    cell = ScoreCell(provider=prediction.provider, model_id=prediction.model_id, cli_major=major, role=Role.FORECASTER, target_version=TARGET_VERSION, horizon_s=horizon)
                    maps = [row for row in calibration.cells if row.cell == cell]
                    if len(maps) != 1 or maps[0].as_of_ms > calibration.as_of_ms:
                        raise PoolRefusedError("POOL_CALIBRATION_CELL_UNAVAILABLE")
                    triplet = prediction.h1 if horizon == 3600 else prediction.h4
                    probabilities = None if triplet is None else probs_of(triplet.up, triplet.flat, triplet.down)
                    forecasts.append(PoolForecast(Voter(prediction.provider, prediction.account_id, prediction.model_id, maps[0].a), symbol, horizon, pack.pack_ref, prediction.status, probabilities))
                counts = facts.stats.clim_1h if horizon == 3600 else facts.stats.clim_4h
                total = counts.up + counts.flat + counts.down
                clim = probs_of(Decimal(counts.up) / total, Decimal(counts.flat) / total, Decimal(counts.down) / total)
                result = pool(forecasts, weights_of(weight), clim, weight.w_clim, subject=PoolSubject(pack.pack_ref, symbol, horizon), policy=EnsemblePolicy(min_ok=minimum, local_weight_cap=weight.local_weight_cap))
                results.append(result)
        # Prepare all subjects before the first append: one missing cell cannot
        # quietly publish only the successful subset. I/O failure still latches
        # the existing journal and preserves any durable prefix for replay.
        matches = []
        for result in results:
            same = [entry for entry in existing if isinstance(entry.record, PoolRecord) and (entry.record.pool.symbol, entry.record.pool.horizon_s) == (result.subject.symbol, result.subject.horizon_s)]
            if len(same) > 1 or same and (same[0].seq <= end_entry.seq or not isinstance(same[0].record, PoolRecord) or same[0].record.pool_sha256 != result.sha256()):
                raise PoolRefusedError("POOL_REPLAY_BINDING_REFUSED")
            matches.append(same[0] if same else None)
        if any(not isinstance(entry.record, PoolRecord) or (entry.record.pool.symbol, entry.record.pool.horizon_s) not in {(r.subject.symbol, r.subject.horizon_s) for r in results} for entry in existing):
            raise PoolRefusedError("POOL_REPLAY_BINDING_REFUSED")
        hashes = []
        for result, previous in zip(results, matches, strict=True):
            if previous is None:
                now = self.clock.now_utc_ns()
                if type(now) is not int or not finish.at_utc_ns <= now <= MAX_INT64:
                    raise PoolRefusedError("POOL_CLOCK_REFUSED")
                previous = self.journal.append(PoolRecord.of(result, cycle_id=cycle_id, at_utc_ns=now))
            hashes.append(previous.record_hash)
        self.last_refusal = None
        return PoolRun(cycle_id, tuple(hashes), None)
