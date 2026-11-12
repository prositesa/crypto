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
* log: the PREDICTION and CANDIDATE records, each joined to its cycle's CYCLE_STARTED
  boundary, ordered by content (cycle boundary, then PREDICTION, CANDIDATE, then symbol,
  horizon, id and the record's own hash), never by journal position. A PREDICTION is visible
  once its answer's ``receipt_exch_ms`` is at or before ``as_of_ms``. A CANDIDATE is the gate's
  verdict on the pool of its (cycle, symbol), and the gate reads that pool only, which is built
  from that cycle's PREDICTIONs of that symbol: it is visible only once the largest
  ``receipt_exch_ms`` of ALL those PREDICTIONs in the journal (and the cycle boundary) is at or
  before ``as_of_ms``, so nothing derived is shown before every answer it could stand on could
  exist. The bound is conservative (a late answer of the symbol delays it too). When the
  (cycle, symbol) has no PREDICTION the time of its inputs cannot be established and the record
  is hidden, never placed at the boundary. A DECISION is hidden from every ``as_of_ms`` view
  (this log and the status counts): it stands on the discussion calls made after the CANDIDATE
  gate (``debate.step``, then ``debate.decision_record``), and their answers carry no exchange
  time (``AiCallRecord.result`` is a ``BrainCallResult`` with ``received_utc_ns`` only, host
  time) while the DECISION record holds ``at_utc_ns`` only. Its pool's receipts are NOT a bound
  of it: a DECISION shown at the last forecast receipt would be shown before the answers it
  stands on. An exchange-time bound needs a ``receipt_exch_ms`` on the DECISION record
  (``trader_domain.brain_records``, not released here; owner Root/Codex). DECISION records are
  still read and checked (id conflicts and unknown cycles refuse the view). Rows are the
  records themselves: structured fields only (``brain_records`` keeps no AI free text in these
  kinds).
* status: the latest provider-book transition per (provider, account) with its M§80 tile
  (``brain_status.book_display``), the as_of of the newest score, weight and calibration
  snapshot, the visible PREDICTION and CANDIDATE rows of the log (no DECISION count: see log)
  and the cycle counts. ``cycles_started`` counts the CYCLE_STARTED boundaries at or before
  ``as_of_ms``; ``cycles_skipped`` the distinct cycles skipped whole (CYCLE_SKIPPED with symbol
  None) and ``symbols_skipped`` the distinct (cycle, symbol) skips, both at their boundary at or
  before ``as_of_ms``. CYCLE_FINISHED and CYCLE_ABORTED carry no exchange time, so they count
  by the derived-record rule: a CYCLE_FINISHED once its cycle boundary and the
  ``receipt_exch_ms`` of every PREDICTION it names (``prediction_ids``) are at or before
  ``as_of_ms``, a CYCLE_ABORTED once its cycle boundary and the ``receipt_exch_ms`` of every
  PREDICTION of its cycle in the journal are. A named PREDICTION that is not in the journal, or
  is of another cycle, refuses the view (``READ_PREDICTION_UNKNOWN``): its time cannot be
  established. This is the latest exchange time the journal establishes for an end's inputs,
  not the moment the end was written: a request without a PREDICTION (a refusal, a failed call,
  an unknown delivery) and the crash before an abort carry no exchange time, so an end can be
  counted before it was written. An exact bound needs an exchange time on CYCLE_FINISHED and
  CYCLE_ABORTED (``trader_domain.brain_records``, not released here; owner Root/Codex).
  ``cycles_finished`` and ``cycles_aborted`` count distinct started cycles; an end
  naming a cycle without CYCLE_STARTED is refused (``READ_CYCLE_END_UNKNOWN``). PROVIDER_STATE
  transitions carry no exchange time either and no input to bound them: they are NOT filtered
  by ``as_of_ms``; they are taken from the whole journal in the authenticated hash-chain order
  of the entries (the entries must link), which is the order the journal wrote them.

Selection is by content: any two records of one key and one ``as_of_ms`` (or one id) that
differ refuse the view (``ReadViewRefusedError``) instead of picking one. A repeat is the same
record when its content without ``at_utc_ns`` (the host write time) is the same: a log record or
a CYCLE_SKIPPED written again later is one record, and the log shows the copy with the smallest
``at_utc_ns`` (so the view does not depend on journal order). Two CYCLE_STARTED of one cycle
with different contents refuse the view (``READ_CYCLE_AMBIGUOUS``). A record whose cycle has no
CYCLE_STARTED is refused, never placed at a guessed time.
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
_TIMED_LOG_KINDS: Final = frozenset({RecordKind.PREDICTION, RecordKind.CANDIDATE})
"""The log kinds an exchange time bounds; a DECISION has none (module docstring, log)."""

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
    """One log row: the structured record, its cycle boundary and the hash of its body."""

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
    """brain.status: provider tiles, cycle counts and the newest book of each kind.

    No DECISION count: a DECISION has no exchange time (module docstring, log).
    """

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
    score_as_of_ms: int | None
    weights_as_of_ms: int | None
    calibration_as_of_ms: int | None


@dataclass(frozen=True, slots=True)
class _Journal:
    records: tuple[JournalRecord, ...]
    cycles: dict[str, int]
    answered: dict[tuple[str, str], int]
    """Per (cycle, symbol) the largest ``receipt_exch_ms`` of its PREDICTIONs."""
    cycle_answered: dict[str, int]
    """Per cycle the largest ``receipt_exch_ms`` of its PREDICTIONs (every symbol)."""
    receipts: dict[str, tuple[str, int]]
    """Per prediction id its cycle and the largest ``receipt_exch_ms`` of that id."""


def _as_of(value: object) -> int:
    if type(value) is not int or not 0 <= value <= MAX_INT64:
        raise ReadViewRefusedError("READ_AS_OF_REQUIRED")
    return value


def _content_sha256(record: JournalRecord) -> str:
    """The record's content hash without ``at_utc_ns`` (the host write time): a repeat that
    differs only in when it was written is the same record (module docstring)."""
    return canonical_sha256(
        {name: value for name, value in record.body().items() if name != "at_utc_ns"}
    )


def _started(records: Sequence[JournalRecord]) -> dict[str, int]:
    """Each started cycle's boundary; two CYCLE_STARTED of one cycle that differ refuse."""
    cycles: dict[str, int] = {}
    started: dict[str, str] = {}
    for row in records:
        if type(row) not in {CycleStartedRecord, CycleStartedRecordV2}:
            continue
        if not isinstance(row, (CycleStartedRecord, CycleStartedRecordV2)):
            continue
        content = _content_sha256(row)
        if started.setdefault(row.cycle_id, content) != content:
            raise ReadViewRefusedError("READ_CYCLE_AMBIGUOUS")
        cycles[row.cycle_id] = row.boundary_exch_ms
    return cycles


def _journal(entries: Sequence[JournalEntry]) -> _Journal:
    """The native records of linked entries, each started cycle's boundary and the receipts."""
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
    answered: dict[tuple[str, str], int] = {}
    receipts: dict[str, tuple[str, int]] = {}
    for row in records:
        if type(row) is PredictionRecord and isinstance(row, PredictionRecord):
            key = (row.cycle_id, row.symbol)
            answered[key] = max(answered.get(key, row.receipt_exch_ms), row.receipt_exch_ms)
            _, named = receipts.get(row.prediction_id, (row.cycle_id, row.receipt_exch_ms))
            receipts[row.prediction_id] = (row.cycle_id, max(named, row.receipt_exch_ms))
    cycle_answered: dict[str, int] = {}
    for (cycle_id, _), received in answered.items():
        cycle_answered[cycle_id] = max(cycle_answered.get(cycle_id, received), received)
    return _Journal(tuple(records), _started(records), answered, cycle_answered, receipts)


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
    """A PREDICTION from its receipt; a CANDIDATE from the receipt of the last PREDICTION of its
    (cycle, symbol), hidden when there is none; a DECISION never (module docstring)."""
    if record.kind not in _TIMED_LOG_KINDS:
        return False
    if isinstance(record, PredictionRecord):
        return record.receipt_exch_ms <= as_of_ms
    symbol = record.symbol if isinstance(record, CandidateRecord) else record.outcome.symbol
    inputs = journal.answered.get((record.cycle_id, symbol))
    return inputs is not None and max(inputs, cycle_ms) <= as_of_ms


def _log_rows(journal: _Journal, as_of_ms: int) -> list[LogRow]:
    """The visible log rows; per content (without ``at_utc_ns``) the earliest written copy."""
    known: dict[tuple[str, ...], str] = {}
    rows: dict[str, LogRow] = {}
    for record in journal.records:
        if type(record) not in {PredictionRecord, CandidateRecord, DecisionRecord}:
            continue
        if not isinstance(record, (PredictionRecord, CandidateRecord, DecisionRecord)):
            continue
        content = _content_sha256(record)
        if known.setdefault(_log_identity(record), content) != content:
            raise ReadViewRefusedError("READ_LOG_AMBIGUOUS")
        cycle_ms = journal.cycles.get(record.cycle_id)
        if cycle_ms is None:
            raise ReadViewRefusedError("READ_CYCLE_UNKNOWN")
        if not _visible(record, journal, cycle_ms, as_of_ms):
            continue
        shown = rows.get(content)
        if shown is None or record.at_utc_ns < shown.record.at_utc_ns:
            rows[content] = LogRow(
                cycle_ms=cycle_ms,
                kind=record.kind,
                record=record,
                record_sha256=canonical_sha256(record.body()),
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
    cycle); two CYCLE_SKIPPED records of one key whose contents (without ``at_utc_ns``) differ
    refuse the view."""
    seen: dict[tuple[str, str | None], str] = {}
    found: list[tuple[str, str | None]] = []
    for row in journal.records:
        if type(row) is not CycleSkippedRecord or not isinstance(row, CycleSkippedRecord):
            continue
        key = (row.cycle_id, row.symbol)
        digest = _content_sha256(row)
        if seen.setdefault(key, digest) != digest:
            raise ReadViewRefusedError("READ_SKIP_AMBIGUOUS")
        if row.boundary_exch_ms <= as_of_ms:
            found.append(key)
    return set(found)


def _end_inputs_ms(
    row: CycleAbortedRecord | CycleFinishedRecord, journal: _Journal, cycle_ms: int
) -> int:
    """The exchange time a cycle end stands on (module docstring, status): a CYCLE_FINISHED its
    boundary and the receipts of the PREDICTIONs it names, each one of its cycle in the journal
    or the view is refused; a CYCLE_ABORTED its boundary and the receipts of every PREDICTION of
    its cycle."""
    if isinstance(row, CycleAbortedRecord):
        return max(cycle_ms, journal.cycle_answered.get(row.cycle_id, cycle_ms))
    inputs = [cycle_ms]
    for prediction_id in row.prediction_ids:
        named = journal.receipts.get(prediction_id)
        if named is None or named[0] != row.cycle_id:
            raise ReadViewRefusedError("READ_PREDICTION_UNKNOWN")
        inputs.append(named[1])
    return max(inputs)


def _ended(
    journal: _Journal, kind: type[CycleAbortedRecord | CycleFinishedRecord], as_of_ms: int
) -> int:
    """The distinct started cycles with a record of ``kind`` whose inputs are at or before
    ``as_of_ms`` (``_end_inputs_ms``); every such record is checked, counted or not."""
    ended: set[str] = set()
    for row in journal.records:
        if type(row) is not kind or not isinstance(row, (CycleAbortedRecord, CycleFinishedRecord)):
            continue
        cycle_ms = journal.cycles.get(row.cycle_id)
        if cycle_ms is None:
            raise ReadViewRefusedError("READ_CYCLE_END_UNKNOWN")
        if _end_inputs_ms(row, journal, cycle_ms) <= as_of_ms:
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
        cycles_aborted=_ended(journal, CycleAbortedRecord, as_of),
        cycles_finished=_ended(journal, CycleFinishedRecord, as_of),
        latest_cycle_ms=_newest(journal.cycles[cycle] for cycle in started),
        predictions=sum(1 for row in log if row.kind is RecordKind.PREDICTION),
        candidates=sum(1 for row in log if row.kind is RecordKind.CANDIDATE),
        score_as_of_ms=_newest(row.score.as_of_ms for row in cells),
        weights_as_of_ms=_newest(row.snapshot.as_of_ms for row in weights),
        calibration_as_of_ms=(
            None if calibration.snapshot is None else calibration.snapshot.as_of_ms
        ),
    )
