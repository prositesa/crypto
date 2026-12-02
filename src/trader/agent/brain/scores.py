"""Read the original journal-backed snapshot and scoring facts."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

from trader.agent.brain.daily_snapshots import (
    DailySnapshotRefusedError,
    eligible_snapshot_entries,
)
from trader.agent.brain.pool import OrdinaryCall, PoolRefusedError, original_call_plan
from trader_domain.brain_catalog import Role
from trader_domain.brain_ids import MAX_INT64
from trader_domain.brain_outputs import ForecastStatus, OutputSchemaId
from trader_domain.brain_pack import EvidencePack
from trader_domain.brain_records import (
    AiCallRecord,
    AiCallRecordV3,
    AiDispatchRecordV3,
    CalibrationSnapshotRecord,
    CalibrationSnapshotRecordV2,
    CheckStatus,
    CycleStartedRecordV3,
    JournalEntry,
    LabelKind,
    NativeOutcomeLabel,
    OutcomeLabelRecord,
    OutcomeLabelRecordV2,
    PoolRecord,
    PredictionRecord,
    ScoreRecord,
    WeightSnapshotRecord,
    WeightSnapshotRecordV2,
)
from trader_domain.brain_scoring import (
    ScoreCell,
    ScoredForecast,
    ScoreKind,
    probs_of_counts,
    probs_of_percents,
)
from trader_domain.brain_targets import TARGET_VERSION
from trader_domain.brain_wire import CallOutcome, CallPurpose

if TYPE_CHECKING:
    from collections.abc import Callable, Hashable, Iterable, Sequence

    from trader_domain.brain_pack import SymbolFacts, SymbolStats
    from trader_domain.brain_records import JournalRecord
    from trader_domain.brain_scoring import Probs

_VERSION: Final = re.compile(
    r"(?:rust-v)?(0|[1-9][0-9]{0,8})\.[0-9]+\.[0-9]+(?:[-+][0-9A-Za-z._-]+)?"
)

_HOUR: Final = 3600

_FOUR_HOURS: Final = 14400

_PREDICTION_PREFIX: Final = "prd_"

type _CellKey = tuple[str, str, str, int, int, int]

type _Book = (
    ScoreRecord
    | WeightSnapshotRecord
    | CalibrationSnapshotRecord
    | WeightSnapshotRecordV2
    | CalibrationSnapshotRecordV2
)

type _Seen = dict[_CellKey, tuple[ScoreCell, int]]

type _SubjectKey = tuple[str, str, int]


class ScoreRefusedError(RuntimeError):
    """The books are refused; ``code`` names the reason."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True, slots=True)
class ScoredRow:
    """One row the kernel scores: its cell and ``ScoredForecast``, and what the join bound it to
    (the FORECASTER prediction, the parsed DECISION call and the symbol's statistics frozen into
    the call's original pack)."""

    cell: ScoreCell
    cycle_id: str
    pack_ref: str
    row: ScoredForecast
    prediction: PredictionRecord
    call: OrdinaryCall
    stats: SymbolStats


@dataclass(frozen=True, slots=True)
class ScoredJoin:
    """``scored_join``: the scored rows (by cell, then label id), every journaled call (by
    request id) and, in ``seen`` (by cell), every cell the books know at ``as_of_ms`` with its
    newest cycle (exchange ms): the cells of the C32 chains, read from ``_seen`` itself."""

    rows: tuple[ScoredRow, ...]
    calls: tuple[OrdinaryCall, ...]
    seen: tuple[tuple[ScoreCell, int], ...]


@dataclass(frozen=True, slots=True)
class _Journal:
    predictions: dict[str, PredictionRecord]
    calls: dict[str, OrdinaryCall]
    by_hash: dict[str, tuple[int, JournalEntry]]
    call_positions: dict[str, int]
    pools: dict[_SubjectKey, PoolRecord]
    labels: tuple[NativeOutcomeLabel, ...]
    label_positions: dict[str, int]
    weights: tuple[WeightSnapshotRecord | WeightSnapshotRecordV2, ...]
    books: tuple[_Book, ...]


def _cell_key(cell: ScoreCell) -> _CellKey:
    return (
        cell.provider.value,
        cell.role.value,
        cell.model_id,
        cell.cli_major,
        cell.target_version,
        cell.horizon_s,
    )


def _major(version: str) -> int:
    match = _VERSION.fullmatch(version)
    if match is None:
        raise ScoreRefusedError("SCORE_CLI_MAJOR_UNAVAILABLE")
    return int(match[1])


def _unique[K: Hashable, T: JournalRecord](rows: Iterable[tuple[K, T]], code: str) -> dict[K, T]:
    found: dict[K, T] = {}
    for key, record in rows:
        if found.setdefault(key, record) != record:
            raise ScoreRefusedError(code)
    return found


def _journal(entries: Sequence[JournalEntry], as_of_ms: int = MAX_INT64) -> _Journal:
    if any(type(entry) is not JournalEntry for entry in entries):
        raise ScoreRefusedError("SCORE_ENTRIES_REQUIRED")
    records = [entry.record for entry in entries]
    try:
        snapshots = tuple(
            entry.record
            for entry in eligible_snapshot_entries(entries, as_of_ms=as_of_ms)
            if isinstance(
                entry.record,
                (
                    WeightSnapshotRecord,
                    CalibrationSnapshotRecord,
                    WeightSnapshotRecordV2,
                    CalibrationSnapshotRecordV2,
                ),
            )
        )
    except DailySnapshotRefusedError as error:
        raise ScoreRefusedError(error.code) from error
    labels = _unique(
        (
            (row.label_id, row)
            for row in records
            if isinstance(row, (OutcomeLabelRecord, OutcomeLabelRecordV2))
        ),
        "SCORE_LABEL_AMBIGUOUS",
    )
    return _Journal(
        predictions=_unique(
            ((row.prediction_id, row) for row in records if type(row) is PredictionRecord),
            "SCORE_PREDICTION_AMBIGUOUS",
        ),
        calls=_unique(
            (
                (row.request_id, row)
                for row in records
                if isinstance(row, (AiCallRecord, AiCallRecordV3))
            ),
            "SCORE_CALL_AMBIGUOUS",
        ),
        by_hash={entry.record_hash: (index, entry) for index, entry in enumerate(entries)},
        call_positions={
            entry.record.request_id: index
            for index, entry in enumerate(entries)
            if isinstance(entry.record, (AiCallRecord, AiCallRecordV3))
        },
        pools=_unique(
            (
                ((row.cycle_id, row.pool.symbol, row.pool.horizon_s), row)
                for row in records
                if type(row) is PoolRecord
            ),
            "SCORE_POOL_AMBIGUOUS",
        ),
        labels=tuple(labels[label_id] for label_id in sorted(labels)),
        label_positions={
            entry.record.label_id: index
            for index, entry in enumerate(entries)
            if isinstance(entry.record, (OutcomeLabelRecord, OutcomeLabelRecordV2))
        },
        weights=tuple(
            row
            for row in snapshots
            if isinstance(row, (WeightSnapshotRecord, WeightSnapshotRecordV2))
        ),
        books=tuple(row for row in records if isinstance(row, ScoreRecord)) + snapshots,
    )


class _Packs:
    """The original packs by content hash, each loaded and checked once."""

    def __init__(self, load: Callable[[str], EvidencePack | None]) -> None:
        self._load = load
        self._seen: dict[str, EvidencePack] = {}

    def clim(self, pack_sha256: str, prediction: PredictionRecord, horizon_s: int) -> Probs:
        stats = self.stats(pack_sha256, prediction)
        return probs_of_counts(stats.clim_1h if horizon_s == _HOUR else stats.clim_4h)

    def facts(self, pack_sha256: str, prediction: PredictionRecord) -> SymbolFacts:
        """The symbol facts from the prediction's original pack."""
        pack = self._seen.get(pack_sha256)
        if pack is None:
            pack = self._load(pack_sha256)
            if type(pack) is not EvidencePack or pack.content_sha256() != pack_sha256:
                raise ScoreRefusedError("SCORE_ORIGINAL_PACK_UNAVAILABLE")
            self._seen[pack_sha256] = pack
        if (pack.pack_ref, pack.as_of_exch_ms) != (prediction.pack_ref, prediction.as_of_exch_ms):
            raise ScoreRefusedError("SCORE_PACK_BINDING_REFUSED")
        facts = pack.facts_of(prediction.symbol)
        if facts is None:
            raise ScoreRefusedError("SCORE_CLIMATOLOGY_UNAVAILABLE")
        return facts

    def stats(self, pack_sha256: str, prediction: PredictionRecord) -> SymbolStats:
        """The statistics of the prediction's symbol in its original pack."""
        facts = self.facts(pack_sha256, prediction)
        if facts.stats is None:
            raise ScoreRefusedError("SCORE_CLIMATOLOGY_UNAVAILABLE")
        return facts.stats


def _timed_call_holds(
    prediction: PredictionRecord, call: AiCallRecordV3, journal: _Journal
) -> None:
    dispatch = journal.by_hash.get(call.dispatch_record_hash)
    planned = (
        journal.by_hash.get(dispatch[1].record.planned_record_hash)
        if dispatch is not None and isinstance(dispatch[1].record, AiDispatchRecordV3)
        else None
    )
    if (
        dispatch is None
        or planned is None
        or planned[0] >= dispatch[0]
        or dispatch[0] >= journal.call_positions[call.request_id]
    ):
        raise ScoreRefusedError("SCORE_CALL_BINDING_REFUSED")
    try:
        plan = original_call_plan(call, dispatch[1], planned[1])
    except PoolRefusedError:
        raise ScoreRefusedError("SCORE_CALL_BINDING_REFUSED") from None
    started = journal.by_hash.get(plan.started_record_hash)
    if (
        started is None
        or not isinstance(started[1].record, CycleStartedRecordV3)
        or started[0] >= planned[0]
        or plan.original_deadline != started[1].record.forecast_deadline
        or (
            started[1].record.cycle_id,
            started[1].record.pack_sha256,
            started[1].record.pack_ref,
        )
        != (call.cycle_id, call.pack_sha256, call.pack_ref)
    ):
        raise ScoreRefusedError("SCORE_CALL_BINDING_REFUSED")
    received = call.received.exchange_ms
    if (
        received is None
        or received != prediction.receipt_exch_ms
        or received > plan.original_deadline.deadline_exch_ms
        or call.result.received_utc_ns > call.deadline_utc_ns
    ):
        raise ScoreRefusedError("SCORE_CALL_BINDING_REFUSED")


def _call_of(prediction: PredictionRecord, journal: _Journal) -> OrdinaryCall:
    call = journal.calls.get(prediction.request_id)
    if call is None:
        raise ScoreRefusedError("SCORE_CALL_UNAVAILABLE")
    if (
        (
            call.cycle_id,
            call.role,
            call.result.provider_id,
            call.result.account_id,
            call.result.model,
            call.pack_ref,
        )
        != (
            prediction.cycle_id,
            prediction.role,
            prediction.provider,
            prediction.account_id,
            prediction.model_id,
            prediction.pack_ref,
        )
        or call.purpose is not CallPurpose.DECISION
        or call.check is not CheckStatus.PARSED
        or call.result.outcome is not CallOutcome.OK
        or call.output_schema_id != OutputSchemaId.FORECAST.value
    ):
        raise ScoreRefusedError("SCORE_CALL_BINDING_REFUSED")
    if isinstance(call, AiCallRecordV3):
        _timed_call_holds(prediction, call, journal)
    return call


def _scored(label: OutcomeLabelRecordV2, journal: _Journal, packs: _Packs) -> ScoredRow | None:
    """The scored row of a final DIRECTION label of a FORECASTER prediction (else None)."""
    prediction = journal.predictions.get(label.subject_id)
    if prediction is None:
        raise ScoreRefusedError("SCORE_PREDICTION_UNAVAILABLE")
    if prediction.role is not Role.FORECASTER:
        return None
    if label.horizon_s not in (_HOUR, _FOUR_HOURS) or label.direction is None:
        raise ScoreRefusedError("SCORE_HORIZON_UNSUPPORTED")
    call = _call_of(prediction, journal)
    if call.pack_sha256 is None:
        raise ScoreRefusedError("SCORE_CALL_BINDING_REFUSED")
    original = journal.by_hash.get(label.prediction_record_hash)
    facts = packs.facts(call.pack_sha256, prediction)
    if (
        original is None
        or original[1].record != prediction
        or original[0] >= journal.label_positions[label.label_id]
        or (label.evidence.page.symbol, label.evidence.page.venue)
        != (prediction.symbol, facts.venue)
    ):
        raise ScoreRefusedError("SCORE_LABEL_BINDING_REFUSED")
    available_ms = label.available.exchange_ms
    if available_ms is None:
        raise ScoreRefusedError("SCORE_LABEL_AVAILABILITY_UNAVAILABLE")
    cell = ScoreCell(
        provider=prediction.provider,
        model_id=prediction.model_id,
        cli_major=_major(call.result.cli_version),
        role=prediction.role,
        target_version=label.target_version,
        horizon_s=label.horizon_s,
    )
    forecast = prediction.status is ForecastStatus.FORECAST
    triplet = prediction.h1 if label.horizon_s == _HOUR else prediction.h4
    row = ScoredForecast(
        cycle_ms=prediction.as_of_exch_ms,
        symbol=prediction.symbol,
        kind=ScoreKind.FORECAST if forecast else ScoreKind.ABSTAIN,
        label=label.status,
        resolved_ms=available_ms,
        probs=(
            None
            if triplet is None
            else probs_of_percents(triplet.up_pct, triplet.flat_pct, triplet.down_pct)
        ),
        clim=packs.clim(call.pack_sha256, prediction, label.horizon_s),
        outcome=label.direction.outcome,
        confidence_pct=prediction.confidence_pct,
    )
    stats = packs.stats(call.pack_sha256, prediction)
    return ScoredRow(cell, prediction.cycle_id, prediction.pack_ref, row, prediction, call, stats)


def _rows(journal: _Journal, packs: _Packs, as_of_ms: int) -> dict[_CellKey, list[ScoredRow]]:
    by_cell: dict[_CellKey, list[ScoredRow]] = {}
    for label in journal.labels:
        # V1 remains readable historical DATA. Its ready_ms is theoretical,
        # not evidence of when this owner learned the outcome; never backfill.
        if (
            not isinstance(label, OutcomeLabelRecordV2)
            or label.label_kind is not LabelKind.DIRECTION
            or not label.subject_id.startswith(_PREDICTION_PREFIX)
            or label.available.exchange_ms is None
            or label.available.exchange_ms > as_of_ms
        ):
            continue
        scored = _scored(label, journal, packs)
        if scored is not None:
            by_cell.setdefault(_cell_key(scored.cell), []).append(scored)
    return by_cell


def _seen(journal: _Journal, by_cell: dict[_CellKey, list[ScoredRow]], as_of_ms: int) -> _Seen:
    """Every cell known at ``as_of_ms`` with its newest cycle: the labelled cells, and for both
    horizons the cell of every FORECAST journaled by then (the pool looks up the member and the
    map of the brain that forecasts now, labelled or not)."""
    seen: _Seen = {}

    def note(cell: ScoreCell, cycle_ms: int) -> None:
        key = _cell_key(cell)
        seen[key] = (cell, max(cycle_ms, seen.get(key, (cell, cycle_ms))[1]))

    for rows in by_cell.values():
        for item in rows:
            note(item.cell, item.row.cycle_ms)
    for prediction in journal.predictions.values():
        if (
            prediction.role is not Role.FORECASTER
            or prediction.status is not ForecastStatus.FORECAST
            or prediction.receipt_exch_ms > as_of_ms
        ):
            continue
        major = _major(_call_of(prediction, journal).result.cli_version)
        for horizon_s in (_HOUR, _FOUR_HOURS):
            note(
                ScoreCell(
                    provider=prediction.provider,
                    model_id=prediction.model_id,
                    cli_major=major,
                    role=prediction.role,
                    target_version=TARGET_VERSION,
                    horizon_s=horizon_s,
                ),
                prediction.as_of_exch_ms,
            )
    return seen


def scored_join(
    entries: Sequence[JournalEntry],
    *,
    load_pack: Callable[[str], EvidencePack | None],
    as_of_ms: int,
) -> ScoredJoin:
    """The rows ``score_books`` scores at ``as_of_ms`` (exchange time): the same join, the same
    cut and the same refusals; every journaled call; and the cells ``score_books`` chains with
    their newest cycle. Read only: no book, no record.

    Raises:
        ScoreRefusedError: as ``score_books`` refuses the entries, a pack or a binding.
        ValueError: a domain rule refuses a row.
    """
    if type(as_of_ms) is not int or not 0 <= as_of_ms <= MAX_INT64:
        raise ScoreRefusedError("SCORE_AS_OF_REQUIRED")
    journal = _journal(entries, as_of_ms)
    by_cell = _rows(journal, _Packs(load_pack), as_of_ms)
    known = _seen(journal, by_cell, as_of_ms)
    return ScoredJoin(
        rows=tuple(item for key in sorted(by_cell) for item in by_cell[key]),
        calls=tuple(journal.calls[request_id] for request_id in sorted(journal.calls)),
        seen=tuple(known[key] for key in sorted(known)),
    )
