"""B8 read views: the brain.status, brain.scoreboard, brain.calibration and brain.log projections.

``status_view``, ``scoreboard_view``, ``calibration_view`` and ``log_view`` are a pure kernel over
the journal's entries (no I/O, no clock, no settings, no socket): the composition replays the
journal (``BrainJournal.replay``) and hands the entries in; the private admin listener
(``brain_adminwire`` READ_VERBS) renders the result. Wiring into the listener is not here.

Every view is taken at ``as_of_ms`` in EXCHANGE time, never the host clock:

* scoreboard: per learning cell the SCORE record with the largest ``score.as_of_ms`` at or before
  ``as_of_ms``, the per (provider, role, target version, horizon) aggregate of those cells
  (counts summed, means weighted by the scored rows, the hit rate from the summed hits), and per
  pool (role, target version, horizon) the latest WEIGHT_SNAPSHOT. Weights are only what the
  journaled snapshots hold: nothing here derives a weight, and no ordering prefers a vendor
  (rows are sorted by the closed enum values).
* calibration: the latest CALIBRATION_SNAPSHOT at or before ``as_of_ms``.
* log: the PREDICTION, CANDIDATE and DECISION records, each joined to its cycle's
  CYCLE_STARTED boundary, ordered by content (cycle boundary, then PREDICTION, CANDIDATE,
  DECISION, then symbol, horizon, id and the record's own content hash), never by journal
  position. A PREDICTION is visible once its answer's ``receipt_exch_ms`` is at or before
  ``as_of_ms``. A CANDIDATE or DECISION is derived from the pool of its (cycle, symbol), which
  is built from that cycle's PREDICTIONs of that symbol: it is visible only once the largest
  ``receipt_exch_ms`` of ALL those PREDICTIONs in the journal (and the cycle boundary) is at or
  before ``as_of_ms``, so nothing derived is shown before every answer it could stand on could
  exist. The bound is conservative (a late answer of the symbol delays it too). When the
  (cycle, symbol) has no PREDICTION the time of its inputs cannot be established and the record
  is hidden, never placed at the boundary. Rows are the records themselves: structured fields
  only (``brain_records`` keeps no AI free text in these kinds).
* status: the latest provider-book transition per (provider, account) with its M§80 tile
  (``brain_status.book_display``), the as_of of the newest score, weight and calibration
  snapshot, and the cycle counts. ``cycles_started`` counts the CYCLE_STARTED boundaries at or
  before ``as_of_ms``; ``cycles_skipped`` the distinct cycles skipped whole (CYCLE_SKIPPED with
  symbol None) and ``symbols_skipped`` the distinct (cycle, symbol) skips, both at their
  boundary at or before ``as_of_ms``. PROVIDER_STATE transitions, CYCLE_FINISHED and
  CYCLE_ABORTED carry no exchange time: they are NOT filtered by ``as_of_ms``; they are taken
  from the whole journal in the authenticated hash-chain order of the entries (the entries must
  link), which is the order the journal wrote them. ``cycles_finished`` and ``cycles_aborted``
  count distinct started cycles; one naming a cycle without CYCLE_STARTED is refused
  (``READ_CYCLE_END_UNKNOWN``).

Selection is by content: any two records of one key and one ``as_of_ms`` (or one id) that
differ refuse the view (``ReadViewRefusedError``) instead of picking one; an exact repeat is the
same record. A record whose cycle has no CYCLE_STARTED is refused, never placed at a guessed
time.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import TYPE_CHECKING, Final

from trader_domain.brain_ids import MAX_INT64
from trader_domain.brain_records import (
    CalibrationSnapshotRecord,
    CandidateRecord,
    CycleAbortedRecord,
    CycleFinishedRecord,
    CycleSkippedRecord,
    CycleStartedRecord,
    CycleStartedRecordV2,
    DecisionRecord,
    JournalEntry,
    PredictionRecord,
    ProviderStateRecord,
    RecordKind,
    ScoreRecord,
    WeightSnapshotRecord,
    read_entry,
)
from trader_domain.brain_scoring import quantised
from trader_domain.brain_status import book_display
from trader_domain.canonical_json import canonical_sha256

if TYPE_CHECKING:
    from collections.abc import Callable, Hashable, Iterable, Sequence

    from trader_domain.brain_calibration import CalibrationSnapshot
    from trader_domain.brain_catalog import ProviderId, Role
    from trader_domain.brain_records import (
        DisabledReason,
        JournalRecord,
        ProviderBookState,
    )
    from trader_domain.brain_scoring import CellScore, ScoreCell
    from trader_domain.brain_status import ProviderDisplay
    from trader_domain.brain_weights import WeightSnapshot

VIEW_VERBS: Final = ("brain.status", "brain.scoreboard", "brain.calibration", "brain.log")
"""The ``brain_adminwire.READ_VERBS`` this kernel projects (stream and discussion are not here)."""
MAX_LOG_ROWS: Final = 4_096
"""Engineering bound, no document id: the newest log rows one read returns."""
DEFAULT_LOG_ROWS: Final = 512
_LOG_RANK: Final = {RecordKind.PREDICTION: 0, RecordKind.CANDIDATE: 1, RecordKind.DECISION: 2}

type _CellKey = tuple[str, str, str, int, int, int]
type _AggregateKey = tuple[str, str, int, int]
type _LogRecord = PredictionRecord | CandidateRecord | DecisionRecord


class ReadViewRefusedError(RuntimeError):
    """A view is refused; ``code`` names the reason (data-free)."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True, slots=True)
class CellRow:
    """The latest score of one learning cell at or before the view's ``as_of_ms``."""

    cell: ScoreCell
    score: CellScore
    score_sha256: str


@dataclass(frozen=True, slots=True)
class ScoreAggregate:
    """The cells of one (provider, role, target version, horizon), every model and CLI major.

    Counts are summed. A mean is weighted by each cell's scored rows (FORECAST plus ABSTAIN),
    the hit rate is the summed hits over the summed FORECAST rows; None when nothing stands on it.
    """

    provider: ProviderId
    role: Role
    target_version: int
    horizon_s: int
    cells: int
    as_of_ms: int
    n_forecast: int
    n_abstain: int
    n_failed: int
    n_void: int
    n_late: int
    hits: int
    hit_rate: Decimal | None
    mean_brier: Decimal | None
    mean_brier_clim: Decimal | None
    mean_log_loss: Decimal | None
    mean_log_loss_clim: Decimal | None


@dataclass(frozen=True, slots=True)
class WeightRow:
    """The latest weight snapshot of one pool at or before the view's ``as_of_ms``."""

    snapshot: WeightSnapshot
    snapshot_sha256: str


@dataclass(frozen=True, slots=True)
class ScoreboardView:
    """brain.scoreboard: cells, their aggregates and the pools' weights."""

    as_of_ms: int
    cells: tuple[CellRow, ...]
    aggregates: tuple[ScoreAggregate, ...]
    weights: tuple[WeightRow, ...]


@dataclass(frozen=True, slots=True)
class CalibrationView:
    """brain.calibration: the latest calibration snapshot (None before the first)."""

    as_of_ms: int
    snapshot: CalibrationSnapshot | None
    snapshot_sha256: str | None


@dataclass(frozen=True, slots=True)
class LogRow:
    """One log row: the structured record, its cycle boundary and its content hash."""

    cycle_ms: int
    kind: RecordKind
    record: _LogRecord
    record_sha256: str


@dataclass(frozen=True, slots=True)
class LogView:
    """brain.log: the newest ``limit`` rows in content order, and how many were visible."""

    as_of_ms: int
    rows: tuple[LogRow, ...]
    visible: int


@dataclass(frozen=True, slots=True)
class ProviderTile:
    """The latest provider-book transition of one (provider, account) and its M§80 tile."""

    provider_id: ProviderId
    account_id: str | None
    state: ProviderBookState
    display: ProviderDisplay
    until_utc_ns: int | None
    disabled_reason: DisabledReason | None
    consecutive_faults: int


@dataclass(frozen=True, slots=True)
class StatusView:
    """brain.status: provider tiles, cycle counts and the newest book of each kind."""

    as_of_ms: int
    providers: tuple[ProviderTile, ...]
    cycles_started: int
    cycles_skipped: int
    symbols_skipped: int
    cycles_aborted: int
    cycles_finished: int
    latest_cycle_ms: int | None
    predictions: int
    candidates: int
    decisions: int
    score_as_of_ms: int | None
    weights_as_of_ms: int | None
    calibration_as_of_ms: int | None


@dataclass(frozen=True, slots=True)
class _Journal:
    records: tuple[JournalRecord, ...]
    cycles: dict[str, int]
    answered: dict[tuple[str, str], int]
    """Per (cycle, symbol) the largest ``receipt_exch_ms`` of its PREDICTIONs."""


def _as_of(value: object) -> int:
    if type(value) is not int or not 0 <= value <= MAX_INT64:
        raise ReadViewRefusedError("READ_AS_OF_REQUIRED")
    return value


def _journal(entries: Sequence[JournalEntry]) -> _Journal:
    """The native records of linked entries, and each started cycle's boundary."""
    if type(entries) not in {tuple, list}:
        raise ReadViewRefusedError("READ_ENTRIES_REQUIRED")
    records: list[JournalRecord] = []
    previous: str | None = None
    for entry in entries:
        if type(entry) is not JournalEntry:
            raise ReadViewRefusedError("READ_ENTRIES_REQUIRED")
        try:
            native = read_entry(entry.line())
        except (TypeError, ValueError):
            raise ReadViewRefusedError("READ_ENTRY_REFUSED") from None
        if previous is not None and native.prev_hash != previous:
            raise ReadViewRefusedError("READ_CHAIN_BROKEN")
        previous = native.record_hash
        records.append(native.record)
    cycles = {
        row.cycle_id: row.boundary_exch_ms
        for row in records
        if type(row) in {CycleStartedRecord, CycleStartedRecordV2}
        and isinstance(row, (CycleStartedRecord, CycleStartedRecordV2))
    }
    answered: dict[tuple[str, str], int] = {}
    for row in records:
        if type(row) is PredictionRecord and isinstance(row, PredictionRecord):
            key = (row.cycle_id, row.symbol)
            answered[key] = max(answered.get(key, row.receipt_exch_ms), row.receipt_exch_ms)
    return _Journal(tuple(records), cycles, answered)


def _latest[K: Hashable, T](
    rows: Iterable[tuple[K, int, str, T]], as_of_ms: int, code: str
) -> dict[K, tuple[int, str, T]]:
    """Per key the row of the largest as_of at or before ``as_of_ms``; two different rows of one
    key and one as_of refuse the view (anywhere in the journal, visible or not)."""
    seen: dict[tuple[K, int], str] = {}
    best: dict[K, tuple[int, str, T]] = {}
    for key, at, digest, value in rows:
        if seen.setdefault((key, at), digest) != digest:
            raise ReadViewRefusedError(code)
        if at > as_of_ms:
            continue
        current = best.get(key)
        if current is None or at > current[0]:
            best[key] = (at, digest, value)
    return best


def _cell_key(cell: ScoreCell) -> _CellKey:
    return (
        cell.provider.value,
        cell.role.value,
        cell.model_id,
        cell.cli_major,
        cell.target_version,
        cell.horizon_s,
    )


def _cells(journal: _Journal, as_of_ms: int) -> tuple[CellRow, ...]:
    latest = _latest(
        (
            (_cell_key(row.score.cell), row.score.as_of_ms, row.score_sha256, row.score)
            for row in journal.records
            if type(row) is ScoreRecord
        ),
        as_of_ms,
        "READ_SCORE_AMBIGUOUS",
    )
    return tuple(
        CellRow(cell=score.cell, score=score, score_sha256=digest)
        for _, digest, score in (latest[key] for key in sorted(latest))
    )


def _weighted(
    rows: Sequence[CellRow], value: Callable[[CellScore], Decimal | None]
) -> Decimal | None:
    total = Decimal(0)
    weight = 0
    for row in rows:
        mean = value(row.score)
        scored = row.score.n_forecast + row.score.n_abstain
        if mean is None or scored == 0:
            continue
        total += mean * scored
        weight += scored
    return None if weight == 0 else quantised(total / weight)


def _aggregate(rows: Sequence[CellRow]) -> ScoreAggregate:
    first = rows[0].cell
    scores = [row.score for row in rows]
    n_forecast = sum(score.n_forecast for score in scores)
    hits = sum(score.hits for score in scores)
    return ScoreAggregate(
        provider=first.provider,
        role=first.role,
        target_version=first.target_version,
        horizon_s=first.horizon_s,
        cells=len(rows),
        as_of_ms=max(score.as_of_ms for score in scores),
        n_forecast=n_forecast,
        n_abstain=sum(score.n_abstain for score in scores),
        n_failed=sum(score.n_failed for score in scores),
        n_void=sum(score.n_void for score in scores),
        n_late=sum(score.n_late for score in scores),
        hits=hits,
        hit_rate=None if n_forecast == 0 else quantised(Decimal(hits) / n_forecast),
        mean_brier=_weighted(rows, lambda score: score.mean_brier),
        mean_brier_clim=_weighted(rows, lambda score: score.mean_brier_clim),
        mean_log_loss=_weighted(rows, lambda score: score.mean_log_loss),
        mean_log_loss_clim=_weighted(rows, lambda score: score.mean_log_loss_clim),
    )


def _aggregates(cells: Sequence[CellRow]) -> tuple[ScoreAggregate, ...]:
    groups: dict[_AggregateKey, list[CellRow]] = {}
    for row in cells:
        key = (row.cell.provider.value, row.cell.role.value, row.cell.target_version)
        groups.setdefault((*key, row.cell.horizon_s), []).append(row)
    return tuple(_aggregate(groups[key]) for key in sorted(groups))


def _weights(journal: _Journal, as_of_ms: int) -> tuple[WeightRow, ...]:
    latest = _latest(
        (
            (
                (row.snapshot.role.value, row.snapshot.target_version, row.snapshot.horizon_s),
                row.snapshot.as_of_ms,
                row.snapshot_sha256,
                row.snapshot,
            )
            for row in journal.records
            if type(row) is WeightSnapshotRecord
        ),
        as_of_ms,
        "READ_WEIGHTS_AMBIGUOUS",
    )
    return tuple(
        WeightRow(snapshot=snapshot, snapshot_sha256=digest)
        for _, digest, snapshot in (latest[key] for key in sorted(latest))
    )


def scoreboard_view(entries: Sequence[JournalEntry], *, as_of_ms: int) -> ScoreboardView:
    """brain.scoreboard at ``as_of_ms`` (exchange time).

    Raises:
        ReadViewRefusedError: an input is missing or refused, or two records contradict.
    """
    as_of = _as_of(as_of_ms)
    journal = _journal(entries)
    cells = _cells(journal, as_of)
    return ScoreboardView(
        as_of_ms=as_of,
        cells=cells,
        aggregates=_aggregates(cells),
        weights=_weights(journal, as_of),
    )


def _calibration(journal: _Journal, as_of_ms: int) -> CalibrationView:
    latest = _latest(
        (
            ((), row.snapshot.as_of_ms, row.snapshot_sha256, row.snapshot)
            for row in journal.records
            if type(row) is CalibrationSnapshotRecord
        ),
        as_of_ms,
        "READ_CALIBRATION_AMBIGUOUS",
    )
    found = latest.get(())
    if found is None:
        return CalibrationView(as_of_ms=as_of_ms, snapshot=None, snapshot_sha256=None)
    _, digest, snapshot = found
    return CalibrationView(as_of_ms=as_of_ms, snapshot=snapshot, snapshot_sha256=digest)


def calibration_view(entries: Sequence[JournalEntry], *, as_of_ms: int) -> CalibrationView:
    """brain.calibration at ``as_of_ms`` (exchange time).

    Raises:
        ReadViewRefusedError: an input is missing or refused, or two snapshots contradict.
    """
    as_of = _as_of(as_of_ms)
    return _calibration(_journal(entries), as_of)


def _log_identity(record: _LogRecord) -> tuple[str, ...]:
    if isinstance(record, PredictionRecord):
        return ("PREDICTION", record.prediction_id)
    if isinstance(record, CandidateRecord):
        return ("CANDIDATE", record.cycle_id, record.symbol, str(record.horizon_s))
    return ("DECISION", record.decision_id)


def _log_key(row: LogRow) -> tuple[int, int, str, int, str, str]:
    record = row.record
    if isinstance(record, PredictionRecord):
        subject, horizon = record.prediction_id, 0
        symbol = record.symbol
    elif isinstance(record, CandidateRecord):
        subject, horizon = record.episode_id or "", record.horizon_s
        symbol = record.symbol
    else:
        subject, horizon = record.decision_id, 0
        symbol = record.outcome.symbol
    return (row.cycle_ms, _LOG_RANK[row.kind], symbol, horizon, subject, row.record_sha256)


def _visible(record: _LogRecord, journal: _Journal, cycle_ms: int, as_of_ms: int) -> bool:
    """A PREDICTION from its receipt; a CANDIDATE or DECISION from the receipt of the last
    PREDICTION of its (cycle, symbol), hidden when there is none (module docstring)."""
    if isinstance(record, PredictionRecord):
        return record.receipt_exch_ms <= as_of_ms
    symbol = record.symbol if isinstance(record, CandidateRecord) else record.outcome.symbol
    inputs = journal.answered.get((record.cycle_id, symbol))
    return inputs is not None and max(inputs, cycle_ms) <= as_of_ms


def _log_rows(journal: _Journal, as_of_ms: int) -> list[LogRow]:
    known: dict[tuple[str, ...], str] = {}
    rows: dict[str, LogRow] = {}
    for record in journal.records:
        if type(record) not in {PredictionRecord, CandidateRecord, DecisionRecord}:
            continue
        if not isinstance(record, (PredictionRecord, CandidateRecord, DecisionRecord)):
            continue
        digest = canonical_sha256(record.body())
        if known.setdefault(_log_identity(record), digest) != digest:
            raise ReadViewRefusedError("READ_LOG_AMBIGUOUS")
        cycle_ms = journal.cycles.get(record.cycle_id)
        if cycle_ms is None:
            raise ReadViewRefusedError("READ_CYCLE_UNKNOWN")
        if _visible(record, journal, cycle_ms, as_of_ms):
            rows[digest] = LogRow(
                cycle_ms=cycle_ms, kind=record.kind, record=record, record_sha256=digest
            )
    return sorted(rows.values(), key=_log_key)


def log_view(
    entries: Sequence[JournalEntry], *, as_of_ms: int, limit: int = DEFAULT_LOG_ROWS
) -> LogView:
    """brain.log at ``as_of_ms`` (exchange time): the newest ``limit`` rows in content order.

    Raises:
        ReadViewRefusedError: an input is missing or refused, a record has no started cycle, or
            two records of one id differ.
    """
    as_of = _as_of(as_of_ms)
    if type(limit) is not int or not 1 <= limit <= MAX_LOG_ROWS:
        raise ReadViewRefusedError("READ_LIMIT_REFUSED")
    rows = _log_rows(_journal(entries), as_of)
    return LogView(as_of_ms=as_of, rows=tuple(rows[-limit:]), visible=len(rows))


def _providers(journal: _Journal) -> tuple[ProviderTile, ...]:
    latest: dict[tuple[str, str], ProviderStateRecord] = {}
    for record in journal.records:
        if type(record) is ProviderStateRecord:
            latest[(record.provider_id.value, record.account_id or "")] = record
    return tuple(
        ProviderTile(
            provider_id=record.provider_id,
            account_id=record.account_id,
            state=record.state,
            display=book_display(record.state),
            until_utc_ns=record.until_utc_ns,
            disabled_reason=record.disabled_reason,
            consecutive_faults=record.consecutive_faults,
        )
        for record in (latest[key] for key in sorted(latest))
    )


def _newest(values: Iterable[int]) -> int | None:
    found = list(values)
    return max(found) if found else None


def _skips(journal: _Journal, as_of_ms: int) -> set[tuple[str, str | None]]:
    """The distinct (cycle, symbol) skips at or before ``as_of_ms`` (symbol None: the whole
    cycle); two different CYCLE_SKIPPED records of one key refuse the view."""
    seen: dict[tuple[str, str | None], str] = {}
    found: list[tuple[str, str | None]] = []
    for row in journal.records:
        if type(row) is not CycleSkippedRecord or not isinstance(row, CycleSkippedRecord):
            continue
        key = (row.cycle_id, row.symbol)
        digest = canonical_sha256(row.body())
        if seen.setdefault(key, digest) != digest:
            raise ReadViewRefusedError("READ_SKIP_AMBIGUOUS")
        if row.boundary_exch_ms <= as_of_ms:
            found.append(key)
    return set(found)


def _ended(journal: _Journal, kind: type[CycleAbortedRecord | CycleFinishedRecord]) -> int:
    """The distinct started cycles with a record of ``kind`` (no exchange time: not by as_of)."""
    ended: set[str] = set()
    for row in journal.records:
        if type(row) is kind and isinstance(row, (CycleAbortedRecord, CycleFinishedRecord)):
            if row.cycle_id not in journal.cycles:
                raise ReadViewRefusedError("READ_CYCLE_END_UNKNOWN")
            ended.add(row.cycle_id)
    return len(ended)


def status_view(entries: Sequence[JournalEntry], *, as_of_ms: int) -> StatusView:
    """brain.status at ``as_of_ms`` (exchange time); provider tiles in chain order.

    Raises:
        ReadViewRefusedError: an input is missing or refused, or two records contradict.
    """
    as_of = _as_of(as_of_ms)
    journal = _journal(entries)
    started = {cycle for cycle, boundary in journal.cycles.items() if boundary <= as_of}
    cells = _cells(journal, as_of)
    weights = _weights(journal, as_of)
    calibration = _calibration(journal, as_of)
    log = _log_rows(journal, as_of)
    skips = _skips(journal, as_of)
    return StatusView(
        as_of_ms=as_of,
        providers=_providers(journal),
        cycles_started=len(started),
        cycles_skipped=sum(1 for _, symbol in skips if symbol is None),
        symbols_skipped=sum(1 for _, symbol in skips if symbol is not None),
        cycles_aborted=_ended(journal, CycleAbortedRecord),
        cycles_finished=_ended(journal, CycleFinishedRecord),
        latest_cycle_ms=_newest(journal.cycles[cycle] for cycle in started),
        predictions=sum(1 for row in log if row.kind is RecordKind.PREDICTION),
        candidates=sum(1 for row in log if row.kind is RecordKind.CANDIDATE),
        decisions=sum(1 for row in log if row.kind is RecordKind.DECISION),
        score_as_of_ms=_newest(row.score.as_of_ms for row in cells),
        weights_as_of_ms=_newest(row.snapshot.as_of_ms for row in weights),
        calibration_as_of_ms=(
            None if calibration.snapshot is None else calibration.snapshot.as_of_ms
        ),
    )
