"""B8 read views: the brain.status, brain.scoreboard, brain.calibration and brain.log projections.

``status_view``, ``scoreboard_view``, ``calibration_view`` and ``log_view`` are a pure kernel over
the journal's entries (no I/O, no clock, no settings, no socket). The entries are the ones the
journal already verified (``BrainJournal.replay``): their records are read as they are, never
re-parsed or re-chained here. ``status_view`` takes its provider tiles from the provider book's
maintained snapshot (``ProviderBook.snapshot()``) instead of folding the provider rows again. The
private admin listener (``brain_adminwire`` READ_VERBS) renders the result. Wiring into the
listener is not here. ``BrainReadProjection`` restores once from verified entries, then takes
only the new journal tail through ``extend``. Reads select maintained histories and indexes;
they never fold the journal again. The stateless functions build that same projection for
compatibility. A service keeps one projection and supplies the provider book's current snapshot
on each status read (brain plan AMENDMENT SIMPLIFY-P9-20261126, P9-CORE/B8-READVIEWS).

The discussion list audits the actual supplied verified prefix, including UTC-only legacy
history. It reports recorded opening/decision facts and original timing when present; it does
not infer current activity, readiness or an order effect. Other views use ``as_of_ms`` in
EXCHANGE time, never the host clock:

Ordinary v3 START visibility uses its captured exchange observation. An EARLY
DECISION v3 becomes visible only after its actual opening, FINAL receipt (if
present), and publication are known, with the original plan/debit/output bound
once during tail advance. This adds no barrier-label translation for conditional
FINAL plans. Legacy timing rules below remain unchanged.

* scoreboard: per learning cell the SCORE record with the largest ``score.as_of_ms`` at or before
  ``as_of_ms``, the per (provider, role, target version, horizon) aggregate of those cells
  (counts summed, means weighted by the scored rows, the hit rate from the summed hits), and per
  pool (role, target version, horizon) the latest WEIGHT_SNAPSHOT. Weights are only what the
  journaled snapshots hold: nothing here derives a weight, and no ordering prefers a vendor
  (rows are sorted by the closed enum values).
* calibration: the latest CALIBRATION_SNAPSHOT at or before ``as_of_ms``.
* log: the PREDICTION, CANDIDATE and DECISION records, each joined to its cycle's
  CYCLE_STARTED boundary, ordered by content (cycle boundary, then PREDICTION, CANDIDATE,
  DECISION, then symbol, horizon, id and the record's own hash), never by journal position. A
  PREDICTION is visible once its answer's ``receipt_exch_ms`` is at or before ``as_of_ms``. A
  CANDIDATE and a DECISION are hidden from every ``as_of_ms`` view (this log and the status
  counts): no record holds the exchange time either was made at, and the receipts of the
  forecasts are NOT a bound of either. A CANDIDATE is the verdict of
  ``brain_ensemble.candidate_gate(result, dq, session, counters)``. Its pool exists only once
  the cycle is closed (``pool._cycle`` needs one COMPLETE CYCLE_FINISHED and a version 2
  CYCLE_STARTED), and ``BrainCycleEngine.run_boundary`` (``cycle.py``) writes that
  CYCLE_FINISHED only after every forecast request ended, a failed call included, which can end
  at the forecast deadline (up to 600 s after the cycle's due time) and leaves no exchange time.
  The gate also reads ``DebateCounters`` at its own exchange time (``now_ms``; ``started_today``
  and ``last_start_ms`` decide DEDUPED and DEBATE_CAP), while ``CandidateRecord`` holds
  ``at_utc_ns`` only. Shown at the last forecast receipt, a verdict would be shown minutes before
  its pool could exist, and a verdict the gate made at its own time is not the verdict at that
  earlier ``as_of_ms``. A DECISION stands on the discussion calls made after the gate
  (``debate.step``, then ``debate.decision_record``), whose answers carry no exchange time
  (``AiCallRecord.result`` is a ``BrainCallResult`` with ``received_utc_ns`` only, host time),
  while ``DecisionRecord`` holds ``at_utc_ns`` only. An exchange-time bound needs the gate's
  exchange time on the CANDIDATE record and a ``receipt_exch_ms`` on the DECISION record
  (``trader_domain.brain_records``, not released here; owner Root/Codex); until then neither is
  shown. Both kinds are still read and checked (id conflicts and unknown cycles refuse the view).
  Rows are the records themselves: structured fields only (``brain_records`` keeps no AI free
  text in these kinds).
* status: the provider book's last native row per (provider, account), in the book's order,
  with its M§80 tile (``brain_status.book_display``), the as_of of the newest score, weight and
  calibration snapshot, the visible PREDICTION rows of the log (no CANDIDATE or DECISION count:
  see log) and the cycle counts. ``cycles_started`` counts the CYCLE_STARTED boundaries at or before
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
  transitions carry no exchange time either and no input to bound them: the tiles are NOT
  filtered by ``as_of_ms``; they are the book's snapshot as given.

Selection is by content: any two records of one key and one ``as_of_ms`` (or one id) that
differ refuse the view (``ReadViewRefusedError``) instead of picking one. A repeat is the same
record when its content without ``at_utc_ns`` (the host write time) is the same: a log record or
a CYCLE_SKIPPED written again later is one record, and the log shows the copy with the smallest
``at_utc_ns`` (so the view does not depend on journal order). Two CYCLE_STARTED of one cycle
with different contents refuse the view (``READ_CYCLE_AMBIGUOUS``). A record whose cycle has no
CYCLE_STARTED is refused, never placed at a guessed time.
"""

from __future__ import annotations

from bisect import bisect_right, insort
from dataclasses import dataclass, field
from decimal import Decimal
from typing import TYPE_CHECKING, Final

from trader.agent.brain.daily_snapshots import (
    DailyBatch,
    DailySnapshotIndex,
    DailySnapshotRefusedError,
    weight_identity,
)
from trader.agent.brain.pool import PoolRefusedError, original_call_plan
from trader_domain.brain_catalog import Role
from trader_domain.brain_ensemble import DecisionSource, OutcomeKind
from trader_domain.brain_ids import MAX_INT64, request_id_of
from trader_domain.brain_outputs import (
    DecisionV1,
    DecisionV2,
    Parsed,
    parse_recorded_output,
    structured_view,
)
from trader_domain.brain_records import (
    GENESIS_HASH,
    AiCallPlannedRecord,
    AiCallRecordV3,
    AiCallRecordV4,
    AiDispatchRecordV3,
    BaselineScoreRecord,
    CalibrationSnapshotRecord,
    CalibrationSnapshotRecordV2,
    CandidateRecord,
    CheckStatus,
    CycleAbortedRecord,
    CycleFinishedRecord,
    CycleSkippedRecord,
    CycleStartedRecord,
    CycleStartedRecordV2,
    CycleStartedRecordV3,
    DecisionRecord,
    DecisionRecordV2,
    DecisionRecordV3,
    EpisodeOpenedRecord,
    JournalEntry,
    PredictionRecord,
    ProviderStateRecord,
    RecordKind,
    ScoreRecord,
    WeightSnapshotRecord,
    WeightSnapshotRecordV2,
)
from trader_domain.brain_scoring import quantised
from trader_domain.brain_status import book_display
from trader_domain.canonical_json import canonical_sha256

if TYPE_CHECKING:
    from collections.abc import Callable, Hashable, Iterable, Sequence
    from typing import Literal

    from trader_domain.brain_baseline_state import BaselineScoreV1
    from trader_domain.brain_baselines import BaselineId
    from trader_domain.brain_calibration import CalibrationSnapshot
    from trader_domain.brain_catalog import ProviderId
    from trader_domain.brain_records import (
        DecisionMode,
        DisabledReason,
        ExchangeTimingV1,
        JournalRecord,
        OriginalDeadlineV1,
        OutcomeView,
        ProviderBookState,
    )
    from trader_domain.brain_scoring import CellScore, ScoreCell
    from trader_domain.brain_status import ProviderDisplay
    from trader_domain.brain_weights import WeightSnapshot

VIEW_VERBS: Final = (
    "brain.status",
    "brain.scoreboard",
    "brain.calibration",
    "brain.log",
    "brain.discussion",
)
"""The read verbs this kernel projects; private wire admission remains its owner's job."""
MAX_LOG_ROWS: Final = 4_096
"""Engineering bound, no document id: the newest log rows one read returns."""
DEFAULT_LOG_ROWS: Final = 512
_LOG_RANK: Final = {RecordKind.PREDICTION: 0, RecordKind.CANDIDATE: 1, RecordKind.DECISION: 2}

type _CellKey = tuple[str, str, str, int, int, int]
type _AggregateKey = tuple[str, str, int, int]
type _LogRecord = PredictionRecord | CandidateRecord | DecisionRecord | DecisionRecordV3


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
class WeightChange:
    """Immutable notice DATA from two actual eligible weights; no delivery claim."""

    notice_id: str
    previous_record_hash: str
    current_record_hash: str
    previous_snapshot_sha256: str
    current_snapshot_sha256: str
    role: Role
    target_version: int
    horizon_s: int
    provider_id: ProviderId
    before: Decimal
    after: Decimal
    published_exch_ms: int


@dataclass(frozen=True, slots=True)
class BaselineScoreRow:
    baseline: BaselineId
    symbol: str | None
    horizon_s: int
    as_of_ms: int
    published_exch_ms: int
    record_hash: str
    source_tip_hash: str
    input_sha256: str
    score_sha256: str
    score: BaselineScoreV1


@dataclass(frozen=True, slots=True)
class ScoreboardView:
    """brain.scoreboard: cells, their aggregates and the pools' weights."""

    as_of_ms: int
    cells: tuple[CellRow, ...]
    aggregates: tuple[ScoreAggregate, ...]
    weights: tuple[WeightRow, ...]
    weight_changes: tuple[WeightChange, ...] = ()
    baselines: tuple[BaselineScoreRow, ...] = ()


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
class DiscussionOpeningFact:
    """An actual opening source and its original timing DATA, without activity inference."""

    source_record_hash: str
    at_utc_ns: int
    opened: ExchangeTimingV1
    deadline: OriginalDeadlineV1
    started_record_hash: str
    candidate_record_hash: str


@dataclass(frozen=True, slots=True)
class DiscussionDecisionFact:
    """Safe structured terminal history; a recorded decision grants no effect authority."""

    source_record_hash: str
    at_utc_ns: int
    version: Literal[1, 2, 3]
    decision_id: str
    mode: DecisionMode | None
    book: Literal["PAPER", "SIMULATION"] | None
    outcome: OutcomeView
    published: ExchangeTimingV1 | None
    episode_opened_record_hash: str | None
    final_call_record_hash: str | None


@dataclass(frozen=True, slots=True)
class DiscussionRow:
    """Only recorded facts of an episode; absent legacy opening/deadline stays UNKNOWN."""

    episode_id: str
    cycle_id: str
    symbol: str
    pack_ref: str
    opening: DiscussionOpeningFact | None
    decision: DiscussionDecisionFact | None


@dataclass(frozen=True, slots=True)
class DiscussionView:
    """A bounded history from one supplied verified prefix, not an exchange-time view."""

    source_entry_count: int
    source_tip_hash: str
    rows: tuple[DiscussionRow, ...]
    total: int


@dataclass(slots=True)
class _DiscussionState:
    episode_id: str
    cycle_id: str
    symbol: str
    pack_ref: str
    last_position: int
    opening: DiscussionOpeningFact | None = None
    decision: DiscussionDecisionFact | None = None
    opening_content: str | None = None
    decision_content: str | None = None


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

    No CANDIDATE or DECISION count: neither record holds the exchange time it was made at
    (module docstring, log).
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
    score_as_of_ms: int | None
    weights_as_of_ms: int | None
    calibration_as_of_ms: int | None


def _replacement_digest(
    replacement: tuple[DailyBatch, DailyBatch], key: Hashable, at: int, digest: str
) -> str | None:
    parent, child = replacement
    link = child.plan.bootstrap
    if (
        link is None
        or link.previous_plan_record_hash != parent.entry.record_hash
        or parent.reason is not None
        or child.reason is not None
        or parent.visible_ms is None
        or child.visible_ms is None
        or parent.plan.source_tip_hash != child.plan.source_tip_hash
        or parent.plan.as_of_ms != child.plan.as_of_ms
        or parent.plan.policy != child.plan.policy
    ):
        return None
    for entry in child.outputs:
        row = entry.record
        if not isinstance(row, (WeightSnapshotRecordV2, CalibrationSnapshotRecordV2)):
            continue
        scope = weight_identity(row) if isinstance(row, WeightSnapshotRecordV2) else ()
        if scope != key or row.snapshot.as_of_ms != at or row.snapshot_sha256 != digest:
            continue
        for previous in parent.outputs:
            original = previous.record
            if isinstance(original, (WeightSnapshotRecordV2, CalibrationSnapshotRecordV2)):
                old_scope = (
                    weight_identity(original)
                    if isinstance(original, WeightSnapshotRecordV2)
                    else ()
                )
                if old_scope == key and original.snapshot.as_of_ms == at:
                    return original.snapshot_sha256
    return None


class _History[K: Hashable, T]:
    """One content per key/time; indexed history permits both old and backdated reads."""

    def __init__(self, code: str) -> None:
        self._code = code
        self._times: dict[K, list[int]] = {}
        self._values: dict[tuple[K, int], T] = {}
        self._digests: dict[tuple[K, int], str] = {}
        self._visible: dict[tuple[K, int], int] = {}
        self._legacy: set[tuple[K, int]] = set()
        self._conflicts: list[int] = []
        self._ambiguous = False
        self._versions: dict[tuple[K, int], list[tuple[int, str, T]]] = {}

    def add(
        self,
        key: K,
        at: int,
        digest: str,
        value: T,
        *,
        visible_ms: int | None = None,
        replacement: tuple[DailyBatch, DailyBatch] | None = None,
    ) -> None:
        seen = self._digests
        identity = (key, at)
        visible = at if visible_ms is None else max(at, visible_ms)
        if seen.setdefault(identity, digest) != digest:
            parent_digest = (
                None if replacement is None else _replacement_digest(replacement, key, at, digest)
            )
            if parent_digest == seen[identity] and visible_ms is not None:
                versions = self._versions.setdefault(
                    identity,
                    [(self._visible[identity], seen[identity], self._values[identity])],
                )
                versions.append((visible, digest, value))
                seen[identity] = digest
                self._values[identity] = value
                self._visible[identity] = visible
                return
            if visible_ms is None and identity in self._legacy:
                self._ambiguous = True
            else:
                self._conflicts.append(max(visible, self._visible[identity]))
        if identity not in self._values:
            insort(self._times.setdefault(key, []), at)
            self._values[identity] = value
            self._visible[identity] = visible
            if visible_ms is None:
                self._legacy.add(identity)
        elif seen[identity] == digest:
            self._visible[identity] = min(self._visible[identity], visible)

    def latest(self, as_of_ms: int) -> dict[K, tuple[int, str, T]]:
        if self._ambiguous or any(at <= as_of_ms for at in self._conflicts):
            raise ReadViewRefusedError(self._code)
        best: dict[K, tuple[int, str, T]] = {}
        for key, history in self._times.items():
            position = bisect_right(history, as_of_ms)
            while position:
                at = history[position - 1]
                versions = self._versions.get((key, at))
                if versions is not None:
                    known = next((row for row in reversed(versions) if row[0] <= as_of_ms), None)
                    if known is not None:
                        best[key] = (at, known[1], known[2])
                        break
                elif self._visible[key, at] <= as_of_ms:
                    best[key] = (at, self._digests[key, at], self._values[key, at])
                    break
                position -= 1
        return best


@dataclass(slots=True)
class _Journal:
    """Maintained facts of verified entries; no second journal or provider-state owner."""

    cycles: dict[str, int] = field(default_factory=dict)
    started: dict[str, str] = field(default_factory=dict)
    start_visible: dict[str, int | None] = field(default_factory=dict)
    cycle_answered: dict[str, int] = field(default_factory=dict)
    receipts: dict[str, tuple[str, int]] = field(default_factory=dict)
    scores: _History[_CellKey, CellScore] = field(
        default_factory=lambda: _History("READ_SCORE_AMBIGUOUS")
    )
    baselines: _History[tuple[str, str, int], tuple[str, BaselineScoreRecord]] = field(
        default_factory=lambda: _History("READ_BASELINE_SCORE_AMBIGUOUS")
    )
    weights: _History[tuple[str, int, int], WeightSnapshot] = field(
        default_factory=lambda: _History("READ_WEIGHTS_AMBIGUOUS")
    )
    calibration: _History[tuple[()], CalibrationSnapshot] = field(
        default_factory=lambda: _History("READ_CALIBRATION_AMBIGUOUS")
    )
    logs: dict[str, _LogRecord] = field(default_factory=dict)
    log_hashes: dict[str, str] = field(default_factory=dict)
    log_ids: dict[tuple[str, ...], str] = field(default_factory=dict)
    skips: dict[tuple[str, str | None], CycleSkippedRecord] = field(default_factory=dict)
    skip_hashes: dict[tuple[str, str | None], str] = field(default_factory=dict)
    ends: dict[
        type[CycleAbortedRecord | CycleFinishedRecord],
        dict[str, CycleAbortedRecord | CycleFinishedRecord],
    ] = field(default_factory=dict)
    errors: dict[str, str] = field(default_factory=dict)
    timing_entries: dict[str, tuple[int, JournalEntry]] = field(default_factory=dict)
    pending_decisions: dict[str, tuple[int, DecisionRecordV3]] = field(default_factory=dict)
    decision_visible: dict[str, int | None] = field(default_factory=dict)
    decision_errors: dict[str, str] = field(default_factory=dict)
    daily: DailySnapshotIndex = field(default_factory=DailySnapshotIndex)
    daily_installed: set[str] = field(default_factory=set)
    weight_changes: dict[str, WeightChange] = field(default_factory=dict)
    discussions: dict[str, _DiscussionState] = field(default_factory=dict)
    source_tip_hash: str = GENESIS_HASH

    def check(self, area: str = "cycles") -> None:
        if code := self.errors.get(area):
            raise ReadViewRefusedError(code)

    def fold(self, entry: JournalEntry, position: int) -> None:  # noqa: C901 -- Preserve the separate accepted record branches in this single maintained projection.
        row = entry.record
        self.daily.extend((entry,))
        self.source_tip_hash = entry.record_hash
        if isinstance(
            row,
            (
                CycleStartedRecordV3,
                CandidateRecord,
                EpisodeOpenedRecord,
                AiCallPlannedRecord,
                AiDispatchRecordV3,
                AiCallRecordV3,
                AiCallRecordV4,
            ),
        ):
            self.timing_entries[entry.record_hash] = (position, entry)
        if isinstance(
            row, (EpisodeOpenedRecord, DecisionRecord, DecisionRecordV2, DecisionRecordV3)
        ):
            self._discussion(entry, position)
        if isinstance(row, (CycleStartedRecord, CycleStartedRecordV2, CycleStartedRecordV3)):
            self._start(row)
        elif isinstance(row, BaselineScoreRecord):
            if row.published.exchange_ms is not None:
                self.baselines.add(
                    (row.baseline.value, row.symbol or "", row.horizon_s),
                    row.as_of_ms,
                    row.score_sha256,
                    (entry.record_hash, row),
                    visible_ms=row.published.exchange_ms,
                )
        elif isinstance(row, ScoreRecord):
            self.scores.add(
                _cell_key(row.score.cell), row.score.as_of_ms, row.score_sha256, row.score
            )
        elif isinstance(row, WeightSnapshotRecord):
            pool = (row.snapshot.role.value, row.snapshot.target_version, row.snapshot.horizon_s)
            self.weights.add(pool, row.snapshot.as_of_ms, row.snapshot_sha256, row.snapshot)
        elif isinstance(row, CalibrationSnapshotRecord):
            self.calibration.add((), row.snapshot.as_of_ms, row.snapshot_sha256, row.snapshot)
        elif isinstance(row, (PredictionRecord, CandidateRecord, DecisionRecord, DecisionRecordV3)):
            self._log(row)
            if isinstance(row, DecisionRecordV3):
                self.pending_decisions[_content_sha256(row)] = (position, row)
        elif isinstance(row, CycleSkippedRecord):
            self._skip(row)
        elif isinstance(row, (CycleAbortedRecord, CycleFinishedRecord)):
            self.ends.setdefault(type(row), {})[_content_sha256(row)] = row

    def _discussion(self, entry: JournalEntry, position: int) -> None:
        row = entry.record
        if not isinstance(
            row, (EpisodeOpenedRecord, DecisionRecord, DecisionRecordV2, DecisionRecordV3)
        ):
            return
        symbol = row.symbol if isinstance(row, EpisodeOpenedRecord) else row.outcome.symbol
        pack_ref = row.pack_ref if isinstance(row, EpisodeOpenedRecord) else row.outcome.pack_ref
        state = self.discussions.setdefault(
            row.episode_id,
            _DiscussionState(row.episode_id, row.cycle_id, symbol, pack_ref, position),
        )
        if (state.cycle_id, state.symbol, state.pack_ref) != (row.cycle_id, symbol, pack_ref):
            self.errors["discussion"] = "READ_DISCUSSION_AMBIGUOUS"
            return
        content = _content_sha256(row)
        if isinstance(row, EpisodeOpenedRecord):
            try:
                self._opening_scope(entry.record_hash, position + 1)
            except (KeyError, ValueError):
                self.errors["discussion"] = "READ_DISCUSSION_BINDING_REFUSED"
            if state.opening_content is not None:
                if state.opening_content != content:
                    self.errors["discussion"] = "READ_DISCUSSION_AMBIGUOUS"
                return
            state.opening_content = content
            state.opening = DiscussionOpeningFact(
                entry.record_hash,
                row.at_utc_ns,
                row.opened,
                row.deadline,
                row.started_record_hash,
                row.candidate_record_hash,
            )
        else:
            if state.decision_content is not None:
                if state.decision_content != content:
                    self.errors["discussion"] = "READ_DISCUSSION_AMBIGUOUS"
                return
            state.decision_content = content
            state.decision = DiscussionDecisionFact(
                entry.record_hash,
                row.at_utc_ns,
                row.v,
                row.decision_id,
                None if isinstance(row, DecisionRecordV2) else row.mode,
                row.book if isinstance(row, DecisionRecordV2) else None,
                row.outcome,
                row.published if isinstance(row, DecisionRecordV3) else None,
                row.episode_opened_record_hash if isinstance(row, DecisionRecordV3) else None,
                row.final_call_record_hash if isinstance(row, DecisionRecordV3) else None,
            )
        state.last_position = position

    def _start(self, row: CycleStartedRecord | CycleStartedRecordV2 | CycleStartedRecordV3) -> None:
        content = _content_sha256(row)
        started = self.started
        if started.setdefault(row.cycle_id, content) != content:
            self.errors["cycles"] = "READ_CYCLE_AMBIGUOUS"
        self.cycles[row.cycle_id] = row.boundary_exch_ms
        self.start_visible[row.cycle_id] = (
            row.started.exchange_ms
            if isinstance(row, CycleStartedRecordV3)
            else row.boundary_exch_ms
        )

    def _daily_weight(
        self,
        entry: JournalEntry,
        visible_ms: int,
        before: tuple[JournalEntry, WeightSnapshotRecord | WeightSnapshotRecordV2] | None,
        replacement: tuple[DailyBatch, DailyBatch] | None = None,
    ) -> None:
        row = entry.record
        if not isinstance(row, WeightSnapshotRecordV2):
            return
        snapshot = row.snapshot
        pool = snapshot.role.value, snapshot.target_version, snapshot.horizon_s
        self.weights.add(
            pool,
            snapshot.as_of_ms,
            row.snapshot_sha256,
            snapshot,
            visible_ms=visible_ms,
            replacement=replacement,
        )
        if before is None:
            return
        previous_entry, previous_row = before
        previous, previous_sha = previous_row.snapshot, previous_row.snapshot_sha256
        previous_hash = previous_entry.record_hash
        members = {member.provider: member for member in previous.members}
        for member in snapshot.members:
            old = members.get(member.provider)
            if old is None or abs(member.weight - old.weight) <= Decimal("0.05"):
                continue
            identity = canonical_sha256(
                {
                    "previous_record_hash": previous_hash,
                    "current_record_hash": entry.record_hash,
                    "scope": pool,
                    "provider": member.provider.value,
                    "before": old.weight,
                    "after": member.weight,
                }
            )
            self.weight_changes[identity] = WeightChange(
                identity,
                previous_hash,
                entry.record_hash,
                previous_sha,
                row.snapshot_sha256,
                snapshot.role,
                snapshot.target_version,
                snapshot.horizon_s,
                member.provider,
                old.weight,
                member.weight,
                visible_ms,
            )

    def resolve_daily(self) -> None:
        """Install only newly complete known batches from the maintained tail join."""
        try:
            for batch in self.daily.batches():
                identity = batch.entry.record_hash
                if (
                    identity in self.daily_installed
                    or batch.reason is not None
                    or batch.visible_ms is None
                ):
                    continue
                visible = max(batch.visible_ms, batch.plan.as_of_ms)
                parent = self.daily.bootstrap_parent(identity)
                replacement = None if parent is None else (parent, batch)
                previous = {
                    weight_identity(entry.record): (entry, entry.record)
                    for entry in (batch.previous_weights if parent is None else parent.outputs)
                    if isinstance(entry.record, (WeightSnapshotRecord, WeightSnapshotRecordV2))
                }
                for entry in batch.outputs:
                    row = entry.record
                    if isinstance(row, WeightSnapshotRecordV2):
                        self._daily_weight(
                            entry, visible, previous.get(weight_identity(row)), replacement
                        )
                    elif isinstance(row, CalibrationSnapshotRecordV2):
                        self.calibration.add(
                            (),
                            row.snapshot.as_of_ms,
                            row.snapshot_sha256,
                            row.snapshot,
                            visible_ms=visible,
                            replacement=replacement,
                        )
                self.daily_installed.add(identity)
        except DailySnapshotRefusedError as error:
            self.errors["snapshots"] = error.code
        except ReadViewRefusedError as error:
            self.errors["snapshots"] = error.code

    def resolve_decisions(self) -> None:
        """Resolve only new/incomplete timed log facts on advance, never on a read."""
        for content, (position, decision) in tuple(self.pending_decisions.items()):
            try:
                visible = self._decision_time(decision, position)
            except KeyError:
                self.decision_errors[content] = "READ_DECISION_BINDING_REFUSED"
                continue
            except (ValueError, PoolRefusedError):
                self.decision_errors[content] = "READ_DECISION_BINDING_REFUSED"
            else:
                self.decision_visible[content] = visible
                self.decision_errors.pop(content, None)
            del self.pending_decisions[content]

    def _opening_scope(
        self, record_hash: str, before_position: int
    ) -> tuple[int, EpisodeOpenedRecord, CycleStartedRecordV3]:
        """One actual opening/start/candidate join, shared by history and timed decisions."""
        opened_index, opened_entry = self.timing_entries[record_hash]
        opened = opened_entry.record
        if not isinstance(opened, EpisodeOpenedRecord) or not opened_index < before_position:
            raise ValueError("decision opening differs")
        start_index, start_entry = self.timing_entries[opened.started_record_hash]
        start = start_entry.record
        candidate_index, candidate_entry = self.timing_entries[opened.candidate_record_hash]
        candidate = candidate_entry.record
        if (
            not isinstance(start, CycleStartedRecordV3)
            or not isinstance(candidate, CandidateRecord)
            or not start_index < candidate_index < opened_index
            or (candidate.cycle_id, candidate.episode_id, candidate.symbol, candidate.pack_ref)
            != (opened.cycle_id, opened.episode_id, opened.symbol, opened.pack_ref)
            or (start.cycle_id, start.pack_ref, start.pack_sha256)
            != (opened.cycle_id, opened.pack_ref, opened.pack_sha256)
        ):
            raise ValueError("decision original scope differs")
        return opened_index, opened, start

    def _decision_time(self, decision: DecisionRecordV3, position: int) -> int | None:
        opened_index, opened, start = self._opening_scope(
            decision.episode_opened_record_hash, position
        )
        if (opened.cycle_id, opened.episode_id, opened.symbol, opened.pack_ref) != (
            decision.cycle_id,
            decision.episode_id,
            decision.outcome.symbol,
            decision.outcome.pack_ref,
        ):
            raise ValueError("decision original scope differs")
        times = [
            start.started.exchange_ms,
            opened.opened.exchange_ms,
            decision.published.exchange_ms,
        ]
        if decision.final_call_record_hash is not None:
            call_index, call_entry = self.timing_entries[decision.final_call_record_hash]
            call = call_entry.record
            if not isinstance(call, (AiCallRecordV3, AiCallRecordV4)) or not (
                opened_index < call_index < position
            ):
                raise ValueError("decision FINAL differs")
            dispatch_index, dispatch = self.timing_entries[call.dispatch_record_hash]
            if not isinstance(dispatch.record, AiDispatchRecordV3):
                raise ValueError("decision debit differs")
            plan_index, planned = self.timing_entries[dispatch.record.planned_record_hash]
            plan = original_call_plan(call, dispatch, planned)
            facts = call.dispatch if isinstance(call, AiCallRecordV4) else call
            if (
                not opened_index < plan_index < dispatch_index < call_index
                or plan.episode_opened_record_hash != decision.episode_opened_record_hash
                or plan.started_record_hash != opened.started_record_hash
                or facts.pack_sha256 != opened.pack_sha256
                or (facts.cycle_id, facts.episode_id, facts.symbol, facts.pack_ref, facts.role)
                != (
                    decision.cycle_id,
                    decision.episode_id,
                    opened.symbol,
                    opened.pack_ref,
                    Role.FINAL,
                )
                or plan.original_deadline.deadline_exch_ms > opened.deadline.deadline_exch_ms
                or plan.original_deadline.deadline_utc_ns > opened.deadline.deadline_utc_ns
            ):
                raise ValueError("decision original FINAL plan differs")
            times.append(call.received.exchange_ms)
            final = decision.outcome.final
            if isinstance(call, AiCallRecordV4):
                # A real Core refusal has timing/provenance, never a parsed FINAL vote.
                if final is not None or decision.outcome.kind is not OutcomeKind.NO_DECISION:
                    raise ValueError("decision FINAL refusal cannot grant a vote")
            elif final is not None:
                # The board keeps the logical attempt-0 vote. The exact actual
                # attempt remains bound above by its call hash, plan and debit.
                logical_request_id = request_id_of(
                    decision.episode_id,
                    Role.FINAL,
                    call.result.provider_id,
                    0,
                    round_no=call.round_no,
                )
                if call.result.output_json is None:
                    raise ValueError("decision FINAL output missing")
                answer = parse_recorded_output(
                    call.result.output_json, call.output_schema_id, mode=plan.schema_mode
                )
                if (
                    call.check is not CheckStatus.PARSED
                    or not isinstance(answer, Parsed)
                    or not isinstance(answer.answer, DecisionV1 | DecisionV2)
                    or (
                        isinstance(answer.answer, DecisionV2)
                        and answer.answer.book is not opened.original_final_book
                    )
                    or (final.request_id, final.provider, final.account_id, final.structured_sha256)
                    != (
                        logical_request_id,
                        call.result.provider_id,
                        call.result.account_id,
                        canonical_sha256(structured_view(answer.answer)),
                    )
                    or answer.answer.pack_hash != opened.pack_ref
                    or answer.answer.symbol != opened.symbol
                    or (
                        decision.outcome.source is DecisionSource.FINAL
                        and decision.outcome.action is not answer.answer.action
                    )
                    or (
                        call.received.exchange_ms is not None
                        and call.received.exchange_ms > plan.original_deadline.deadline_exch_ms
                    )
                    or call.result.received_utc_ns > call.deadline_utc_ns
                ):
                    raise ValueError("decision FINAL vote differs")
        return (
            None if any(at is None for at in times) else max(at for at in times if at is not None)
        )

    def _log(self, record: _LogRecord) -> None:
        content = _content_sha256(record)
        if self.log_ids.setdefault(_log_identity(record), content) != content:
            self.errors["log"] = "READ_LOG_AMBIGUOUS"
        shown = self.logs.get(content)
        if shown is None or record.at_utc_ns < shown.at_utc_ns:
            self.logs[content] = record
            self.log_hashes[content] = canonical_sha256(record.body())
        if isinstance(record, PredictionRecord):
            received, cycle_id = record.receipt_exch_ms, record.cycle_id
            cycle_answered = self.cycle_answered
            cycle_answered[cycle_id] = max(cycle_answered.get(cycle_id, received), received)
            _, named = self.receipts.get(record.prediction_id, (cycle_id, received))
            self.receipts[record.prediction_id] = (cycle_id, max(named, received))

    def _skip(self, row: CycleSkippedRecord) -> None:
        key = (row.cycle_id, row.symbol)
        digest = _content_sha256(row)
        seen = self.skip_hashes
        if seen.setdefault(key, digest) != digest:
            self.errors["skips"] = "READ_SKIP_AMBIGUOUS"
        self.skips[key] = row


def _as_of(value: object) -> int:
    if type(value) is not int or not 0 <= value <= MAX_INT64:
        raise ReadViewRefusedError("READ_AS_OF_REQUIRED")
    return value


def _discussions(journal: _Journal, source_entry_count: int, limit: int) -> DiscussionView:
    if type(limit) is not int or not 1 <= limit <= MAX_LOG_ROWS:
        raise ReadViewRefusedError("READ_LIMIT_REFUSED")
    journal.check()
    journal.check("discussion")
    for state in journal.discussions.values():
        if (
            state.decision is not None
            and state.decision.published is not None
            and (
                state.decision_content in journal.decision_errors
                or state.decision_content not in journal.decision_visible
            )
        ):
            # This is the maintained result of the original plan/debit/receipt
            # join. UNKNOWN exchange time is permitted, a broken binding is not.
            raise ReadViewRefusedError("READ_DISCUSSION_BINDING_REFUSED")
    ordered = sorted(
        journal.discussions.values(), key=lambda row: (row.last_position, row.episode_id)
    )
    return DiscussionView(
        source_entry_count,
        journal.source_tip_hash,
        tuple(
            DiscussionRow(
                row.episode_id, row.cycle_id, row.symbol, row.pack_ref, row.opening, row.decision
            )
            for row in ordered[-limit:]
        ),
        len(ordered),
    )


def discussion_view(
    entries: Sequence[JournalEntry], *, limit: int = DEFAULT_LOG_ROWS
) -> DiscussionView:
    """Compatibility constructor; an owner reuses its existing maintained projection."""
    return BrainReadProjection(entries).discussion_view(limit=limit)


def _content_sha256(record: JournalRecord) -> str:
    """The record's content hash without ``at_utc_ns`` (the host write time): a repeat that
    differs only in when it was written is the same record (module docstring)."""
    return canonical_sha256(
        {name: value for name, value in record.body().items() if name != "at_utc_ns"}
    )


def _entries(entries: Sequence[JournalEntry]) -> tuple[JournalEntry, ...]:
    """Snapshot and validate a supplied tail before changing any maintained facts."""
    if type(entries) not in {tuple, list}:
        raise ReadViewRefusedError("READ_ENTRIES_REQUIRED")
    tail = tuple(entries)
    if any(type(entry) is not JournalEntry for entry in tail):
        raise ReadViewRefusedError("READ_ENTRIES_REQUIRED")
    return tail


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
    latest = journal.scores.latest(as_of_ms)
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
    journal.check("snapshots")
    latest = journal.weights.latest(as_of_ms)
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
    return BrainReadProjection(entries).scoreboard_view(as_of_ms=as_of)


def _scoreboard(journal: _Journal, as_of: int) -> ScoreboardView:
    cells = _cells(journal, as_of)
    return ScoreboardView(
        as_of_ms=as_of,
        cells=cells,
        aggregates=_aggregates(cells),
        weights=_weights(journal, as_of),
        baselines=tuple(
            BaselineScoreRow(
                baseline=row.baseline,
                symbol=row.symbol,
                horizon_s=row.horizon_s,
                as_of_ms=row.as_of_ms,
                published_exch_ms=visible,
                record_hash=record_hash,
                source_tip_hash=row.source_tip_hash,
                input_sha256=row.input_sha256,
                score_sha256=row.score_sha256,
                score=row.score,
            )
            for _, (_, _, (record_hash, row)) in sorted(journal.baselines.latest(as_of).items())
            if (visible := row.published.exchange_ms) is not None
        ),
        weight_changes=tuple(
            row
            for _, row in sorted(journal.weight_changes.items())
            if row.published_exch_ms <= as_of
        ),
    )


def _calibration(journal: _Journal, as_of_ms: int) -> CalibrationView:
    journal.check("snapshots")
    latest = journal.calibration.latest(as_of_ms)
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
    return BrainReadProjection(entries).calibration_view(as_of_ms=as_of)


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


def _visible(record: _LogRecord, as_of_ms: int) -> bool:
    """A PREDICTION from its receipt; a CANDIDATE or a DECISION never: no record holds the
    exchange time either was made at (module docstring, log)."""
    return isinstance(record, PredictionRecord) and record.receipt_exch_ms <= as_of_ms


def _log_rows(journal: _Journal, as_of_ms: int) -> list[LogRow]:
    """The visible log rows; per content (without ``at_utc_ns``) the earliest written copy."""
    journal.check("log")
    if journal.decision_errors:
        raise ReadViewRefusedError("READ_DECISION_BINDING_REFUSED")
    rows: dict[str, LogRow] = {}
    for content, record in journal.logs.items():
        cycle_ms = journal.cycles.get(record.cycle_id)
        if cycle_ms is None:
            raise ReadViewRefusedError("READ_CYCLE_UNKNOWN")
        if isinstance(record, DecisionRecordV3):
            visible_at = journal.decision_visible.get(content)
            visible = visible_at is not None and visible_at <= as_of_ms
        else:
            visible = _visible(record, as_of_ms)
        if not visible:
            continue
        rows[content] = LogRow(
            cycle_ms=cycle_ms,
            kind=record.kind,
            record=record,
            record_sha256=journal.log_hashes[content],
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
    return BrainReadProjection(entries).log_view(as_of_ms=as_of, limit=limit)


def _providers(snapshot: Sequence[ProviderStateRecord]) -> tuple[ProviderTile, ...]:
    """One tile per row of the provider book's snapshot (``ProviderBook.snapshot()``), in its
    order."""
    if type(snapshot) not in {tuple, list}:
        raise ReadViewRefusedError("READ_PROVIDERS_REQUIRED")
    if any(type(record) is not ProviderStateRecord for record in snapshot):
        raise ReadViewRefusedError("READ_PROVIDERS_REQUIRED")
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
        for record in snapshot
    )


def _newest(values: Iterable[int]) -> int | None:
    found = list(values)
    return max(found) if found else None


def _skips(journal: _Journal, as_of_ms: int) -> set[tuple[str, str | None]]:
    """The distinct (cycle, symbol) skips at or before ``as_of_ms`` (symbol None: the whole
    cycle); two CYCLE_SKIPPED records of one key whose contents (without ``at_utc_ns``) differ
    refuse the view."""
    journal.check("skips")
    return {key for key, row in journal.skips.items() if row.boundary_exch_ms <= as_of_ms}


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
    for row in journal.ends.get(kind, {}).values():
        cycle_ms = journal.cycles.get(row.cycle_id)
        if cycle_ms is None:
            raise ReadViewRefusedError("READ_CYCLE_END_UNKNOWN")
        visible = journal.start_visible[row.cycle_id]
        if visible is not None and max(_end_inputs_ms(row, journal, cycle_ms), visible) <= as_of_ms:
            ended.add(row.cycle_id)
    return len(ended)


def status_view(
    entries: Sequence[JournalEntry],
    *,
    as_of_ms: int,
    providers: Sequence[ProviderStateRecord],
) -> StatusView:
    """brain.status at ``as_of_ms`` (exchange time); ``providers`` is the provider book's
    maintained snapshot (``ProviderBook.snapshot()``), one tile per row in its order.

    Raises:
        ReadViewRefusedError: an input is missing or refused, or two records contradict.
    """
    as_of = _as_of(as_of_ms)
    _providers(providers)
    return BrainReadProjection(entries).status_view(as_of_ms=as_of, providers=providers)


def _status(journal: _Journal, as_of: int, tiles: tuple[ProviderTile, ...]) -> StatusView:
    started = {
        cycle for cycle, at in journal.start_visible.items() if at is not None and at <= as_of
    }
    cells = _cells(journal, as_of)
    weights = _weights(journal, as_of)
    calibration = _calibration(journal, as_of)
    log = _log_rows(journal, as_of)
    skips = _skips(journal, as_of)
    return StatusView(
        as_of_ms=as_of,
        providers=tiles,
        cycles_started=len(started),
        cycles_skipped=sum(1 for _, symbol in skips if symbol is None),
        symbols_skipped=sum(1 for _, symbol in skips if symbol is not None),
        cycles_aborted=_ended(journal, CycleAbortedRecord, as_of),
        cycles_finished=_ended(journal, CycleFinishedRecord, as_of),
        latest_cycle_ms=_newest(journal.cycles[cycle] for cycle in started),
        predictions=sum(1 for row in log if row.kind is RecordKind.PREDICTION),
        score_as_of_ms=_newest(row.score.as_of_ms for row in cells),
        weights_as_of_ms=_newest(row.snapshot.as_of_ms for row in weights),
        calibration_as_of_ms=(
            None if calibration.snapshot is None else calibration.snapshot.as_of_ms
        ),
    )


class BrainReadProjection:
    """Read-only materialization owned alongside the Core journal, with no I/O or locks.

    Seed once with the journal's verified restored entries. ``extend`` accepts only new
    verified entries; the caller retains the journal cursor and its single-writer ownership.
    Reads do not call back into the journal or inspect an old entry. Histories retain earlier
    snapshots so a backdated append or an earlier ``as_of_ms`` is reflected correctly.

    An ambiguity stays visible to every read of its affected view, including reads before the
    conflicting record's exchange time. Other view areas remain independently readable. A
    restart creates a fresh projection from the journal; no second durable state is written.
    Provider state always comes from the ProviderBook snapshot supplied to ``status_view``.
    """

    def __init__(self, entries: Sequence[JournalEntry] = ()) -> None:
        self._journal = _Journal()
        self._entry_count = 0
        self.extend(entries)

    @property
    def entry_count(self) -> int:
        """The number of verified entries supplied, including kinds this view does not retain."""
        return self._entry_count

    def extend(self, entries: Sequence[JournalEntry]) -> None:
        """Fold a validated tail once; a malformed batch changes no projection or cursor."""
        tail = _entries(entries)
        for position, entry in enumerate(tail, start=self._entry_count):
            self._journal.fold(entry, position)
        self._journal.resolve_decisions()
        self._journal.resolve_daily()
        self._entry_count += len(tail)

    def _as_of(self, as_of_ms: int) -> int:
        as_of = _as_of(as_of_ms)
        self._journal.check()
        return as_of

    def scoreboard_view(self, *, as_of_ms: int) -> ScoreboardView:
        """Select each cell and pool's latest snapshot at the requested exchange time."""
        return _scoreboard(self._journal, self._as_of(as_of_ms))

    def calibration_view(self, *, as_of_ms: int) -> CalibrationView:
        """Select the latest calibration snapshot at the requested exchange time."""
        return _calibration(self._journal, self._as_of(as_of_ms))

    def log_view(self, *, as_of_ms: int, limit: int = DEFAULT_LOG_ROWS) -> LogView:
        """Read the newest visible rows from the maintained log, in content order."""
        as_of = _as_of(as_of_ms)
        if type(limit) is not int or not 1 <= limit <= MAX_LOG_ROWS:
            raise ReadViewRefusedError("READ_LIMIT_REFUSED")
        self._journal.check()
        rows = _log_rows(self._journal, as_of)
        return LogView(as_of_ms=as_of, rows=tuple(rows[-limit:]), visible=len(rows))

    def status_view(self, *, as_of_ms: int, providers: Sequence[ProviderStateRecord]) -> StatusView:
        """Combine maintained counts and snapshots with the provider book's current tiles."""
        as_of = _as_of(as_of_ms)
        tiles = _providers(providers)
        self._journal.check()
        return _status(self._journal, as_of, tiles)

    def discussion_view(self, *, limit: int = DEFAULT_LOG_ROWS) -> DiscussionView:
        """Recorded episode facts from this exact prefix; no clock or query-side ingestion."""
        return _discussions(self._journal, self._entry_count, limit)
