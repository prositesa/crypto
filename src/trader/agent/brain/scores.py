"""B8 ScoreBook/WeightBook: journaled labels and predictions to SCORE and snapshot records.

``score_books`` is a pure kernel over the journal's entries (no I/O, no clock, no settings): it
joins every final DIRECTION label of a FORECASTER prediction to that prediction, to the parsed
call that produced it (the CLI major version of the cell) and to the cycle's original pack (the
climatology), and gives per ``as_of_ms`` (exchange time):

* one ``ScoreRecord`` per labelled learning cell (``brain_scoring.cell_score``);
* one ``WeightSnapshotRecord`` per pool (role, target version, horizon) by
  ``brain_weights.weight_snapshot``: ``previous`` is the journaled snapshot of that pool with the
  largest ``as_of_ms`` before this one, the climatology share comes from ``w_clim_next`` over the
  pool rows (the brains' part of the journaled ``PoolRecord`` of each cycle: the pool the system
  served, with its calibration, local cap and unweighted remainder, so the choice is
  walk-forward), and a successor cell (new model or CLI major version) takes its predecessor's
  30% prior (C32);
* one ``CalibrationSnapshotRecord`` holding the map of every cell (``calibrate_cell``).

The member of a provider in a pool is the cell that FORECASTS now, not the newest labelled one:
every FORECAST journaled with ``as_of_exch_ms <= as_of_ms`` names its cell for both horizons, so
a new model, a new CLI major version or a brain's first forecasts have a member (no rows yet:
effective n 0 plus the predecessor's prior) and an identity or inherited calibration map. That
is the cell ``pool.py`` looks up for the brain it pools.

A label that became final after ``as_of_ms`` is left out entirely (mutation M54). Barrier labels,
decision labels and every trade result are never read: the kernel has no PnL input (M57). Entries
are used as a set: selection is by content (``as_of_ms``, ids), never by position, so any input
order gives the same bytes. A record already journaled for the same ``as_of_ms`` with the same
hash is not offered again; a different one of the kinds asked for, or a journaled book of a later
``as_of_ms``, is refused. An owner asks for its own kinds only: a label journaled between the two
owners' runs changes the SCORE bytes and must not block the day's weights. Policies, cadence
and half-life are injected (``ScorePolicy``); nothing is read from a configuration.
``ScoreBook`` and ``WeightBook`` are the thin journal owners.

``scored_join`` gives the same join to the read-only provider performance view (``provperf``,
AR-P-09): the rows this kernel scores at ``as_of_ms``, each with the prediction, the call and the
pack statistics it was joined to, every journaled call, and every cell this kernel knows at
``as_of_ms`` with its newest cycle (the cells of its C32 chains), so the view orders a successor
exactly as these books do. It computes no book and writes nothing.

Not produced here, by contract: FAILED rows (a failed call has no journaled label, so it has no
label status or resolve time to score with) and the CLIMATOLOGY / NAIVE MOMENTUM code baselines
(``ScoreCell.provider`` is the closed ``ProviderId`` of real service channels; no baseline
identity exists).
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from decimal import Decimal
from fractions import Fraction
from typing import TYPE_CHECKING, Final

from trader.agent.brain.daily_snapshots import (
    DailySnapshotIndex,
    DailySnapshotRefusedError,
    bootstrap_forecast_inputs,
    eligible_snapshot_entries,
    expected_weights,
    weight_identity,
)
from trader.agent.brain.pool import OrdinaryCall, PoolRefusedError, original_call_plan
from trader_domain.brain_calibration import (
    CalibrationRow,
    CellCalibration,
    calibrate_cell,
    calibration_snapshot,
    successor_calibration_prior,
)
from trader_domain.brain_catalog import ProviderId, Role
from trader_domain.brain_ids import MAX_INT64
from trader_domain.brain_outputs import ForecastStatus, OutputSchemaId
from trader_domain.brain_pack import EvidencePack
from trader_domain.brain_records import (
    GENESIS_HASH,
    AiCallRecord,
    AiCallRecordV3,
    AiDispatchRecordV3,
    CalibrationSnapshotRecord,
    CalibrationSnapshotRecordV2,
    CheckStatus,
    CycleStartedRecordV3,
    DailySnapshotPlannedRecord,
    ExchangeTimingV1,
    JournalEntry,
    LabelKind,
    NativeOutcomeLabel,
    OutcomeLabelRecord,
    OutcomeLabelRecordV2,
    PoolRecord,
    PredictionRecord,
    ScorePolicySnapshotV1,
    ScoreRecord,
    WeightSnapshotRecord,
    WeightSnapshotRecordV2,
)
from trader_domain.brain_scoring import (
    ScoreCell,
    ScoredForecast,
    ScoreKind,
    cell_score,
    probs_of_counts,
    probs_of_percents,
    skill_estimates,
    successor_prior,
)
from trader_domain.brain_targets import TARGET_VERSION, LabelStatus
from trader_domain.brain_weights import (
    DEFAULT_PARENT,
    BrainSkill,
    PoolRow,
    WeightPolicy,
    w_clim_next,
    weight_snapshot,
)
from trader_domain.brain_wire import CallOutcome, CallPurpose

if TYPE_CHECKING:
    from collections.abc import Callable, Hashable, Iterable, Sequence

    from trader.agent.brain.journal import BrainJournal
    from trader_domain.brain_pack import SymbolFacts, SymbolStats
    from trader_domain.brain_records import JournalRecord, PoolView
    from trader_domain.brain_scoring import CellScore, Probs
    from trader_domain.brain_weights import WeightSnapshot
    from trader_domain.clock import Clock
    from trader_domain.clock_service import OwnedExchangeObservation

_VERSION: Final = re.compile(
    r"(?:rust-v)?(0|[1-9][0-9]{0,8})\.[0-9]+\.[0-9]+(?:[-+][0-9A-Za-z._-]+)?"
)
"""The CLI version grammar of the pool consumer (``pool.py``), so both name the same cell."""
_HOUR: Final = 3600
_FOUR_HOURS: Final = 14400
_PREDICTION_PREFIX: Final = "prd_"

type _CellKey = tuple[str, str, str, int, int, int]
type _PoolKey = tuple[Role, int, int]
type _Identity = tuple[tuple[object, ...], int, str]
type _Book = (
    ScoreRecord
    | WeightSnapshotRecord
    | CalibrationSnapshotRecord
    | WeightSnapshotRecordV2
    | CalibrationSnapshotRecordV2
)
type _Seen = dict[_CellKey, tuple[ScoreCell, int | None]]
type _SubjectKey = tuple[str, str, int]

_KINDS: Final = (ScoreRecord, WeightSnapshotRecord, CalibrationSnapshotRecord)


class ScoreRefusedError(RuntimeError):
    """The books are refused; ``code`` names the reason."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True, slots=True)
class ScorePolicy:
    """The injected scoring settings: the cycle cadence, the weight rule and the pool parent.

    Raises:
        ValueError: a value is out of its range.
    """

    cadence_s: int
    weights: WeightPolicy
    parent: Decimal = DEFAULT_PARENT

    def __post_init__(self) -> None:
        if type(self.cadence_s) is not int or not 1 <= self.cadence_s <= MAX_INT64:
            raise ValueError("cadence_s is a positive integer")
        if type(self.weights) is not WeightPolicy:
            raise ValueError("weights is a WeightPolicy")
        if type(self.parent) is not Decimal or not self.parent.is_finite():
            raise ValueError("parent is a finite Decimal")


@dataclass(frozen=True, slots=True)
class ScoreBooks:
    """Every record of one ``as_of_ms`` and, in ``pending``, those of the kinds asked for that
    the journal does not hold yet (scores, then weights, then the calibration)."""

    as_of_ms: int
    scores: tuple[ScoreRecord, ...]
    weights: tuple[WeightSnapshotRecord, ...]
    calibration: CalibrationSnapshotRecord | None
    pending: tuple[JournalRecord, ...]


@dataclass(frozen=True, slots=True)
class BookRun:
    """One owner run: the hashes of the entries it appended, or the refusal."""

    as_of_ms: int
    record_hashes: tuple[str, ...]
    reason: str | None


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


def _pool_key(cell: ScoreCell) -> _PoolKey:
    return cell.role, cell.target_version, cell.horizon_s


def _pool_order(key: _PoolKey) -> tuple[str, int, int]:
    return key[0].value, key[1], key[2]


def _major(version: str) -> int:
    match = _VERSION.fullmatch(version)
    if match is None:
        raise ScoreRefusedError("SCORE_CLI_MAJOR_UNAVAILABLE")
    return int(match[1])


def forecast_roster_cells(
    provider: ProviderId, model_id: str, cli_version: str
) -> tuple[ScoreCell, ...]:
    """Describe the two actual FORECASTER cells, without inventing observations.

    Production supplies its current original route and completed native CLI
    version. This DATA constructor neither attests readiness nor scores advice.
    """
    major = _major(cli_version)
    return tuple(
        ScoreCell(
            provider=provider,
            model_id=model_id,
            cli_major=major,
            role=Role.FORECASTER,
            target_version=TARGET_VERSION,
            horizon_s=horizon,
        )
        for horizon in (_HOUR, _FOUR_HOURS)
    )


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


@dataclass(frozen=True, slots=True)
class ForecastCells:
    """Frozen current routes and actual previous publication cells, never readiness."""

    current: tuple[ScoreCell, ...] = ()
    known: tuple[ScoreCell, ...] = ()
    retained: tuple[ScoreCell, ...] = ()


def _seen(
    journal: _Journal,
    by_cell: dict[_CellKey, list[ScoredRow]],
    as_of_ms: int,
    roster: Sequence[ScoreCell] = (),
    known_cells: Sequence[ScoreCell] = (),
) -> _Seen:
    """Every cell known at ``as_of_ms`` with its newest cycle: the labelled cells, and for both
    horizons the cell of every FORECAST journaled by then (the pool looks up the member and the
    map of the brain that forecasts now, labelled or not). A retained publication
    or current route proves membership, not a forecast time: its age stays unknown
    until an original scored row or received FORECAST supplies it."""
    seen: _Seen = {}

    def note(cell: ScoreCell, cycle_ms: int) -> None:
        key = _cell_key(cell)
        previous = seen.get(key)
        newest = None if previous is None else previous[1]
        seen[key] = (cell, cycle_ms if newest is None else max(cycle_ms, newest))

    for cell in known_cells:
        if cell.role is not Role.FORECASTER or cell.target_version != TARGET_VERSION:
            raise ScoreRefusedError("SCORE_FORECAST_ROSTER_REFUSED")
        seen.setdefault(_cell_key(cell), (cell, None))

    roster_keys: set[_CellKey] = set()
    roster_slots: set[tuple[str, int, int]] = set()
    for cell in roster:
        if (
            cell.role is not Role.FORECASTER
            or cell.target_version != TARGET_VERSION
            or cell.horizon_s not in (_HOUR, _FOUR_HOURS)
        ):
            raise ScoreRefusedError("SCORE_FORECAST_ROSTER_REFUSED")
        key = _cell_key(cell)
        slot = cell.provider.value, cell.target_version, cell.horizon_s
        if key in roster_keys or slot in roster_slots:
            raise ScoreRefusedError("SCORE_FORECAST_ROSTER_AMBIGUOUS")
        roster_keys.add(key)
        roster_slots.add(slot)
        seen.setdefault(_cell_key(cell), (cell, None))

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


def _chains(
    seen: _Seen, roster: Sequence[ScoreCell] = (), retained_roster: Sequence[ScoreCell] = ()
) -> list[list[_CellKey]]:
    """The cells of each (provider, pool) from the oldest to the current one (C32)."""
    slots: dict[tuple[str, _PoolKey], list[_CellKey]] = {}
    for key, (cell, _) in seen.items():
        slots.setdefault((cell.provider.value, _pool_key(cell)), []).append(key)

    selected = {
        (cell.provider.value, _pool_key(cell)): _cell_key(cell)
        for cell in (*retained_roster, *roster)
    }

    def age(key: _CellKey) -> tuple[bool, bool, int, int, str]:
        cell, newest = seen[key]
        current = selected.get((cell.provider.value, _pool_key(cell)))
        # Unobserved retained cells have no own rows and remain neutral before
        # observed generations. Their canonical order never supplies a timestamp
        # or displaces a real predecessor. Equal observed times keep the original
        # CLI/model tie convention; the actual captured current route remains last.
        return key == current, newest is not None, 0 if newest is None else newest, key[3], key[2]

    return [
        sorted(slots[slot], key=age)
        for slot in sorted(slots, key=lambda slot: (slot[0], _pool_order(slot[1])))
    ]


def _served(view: PoolView) -> Probs | None:
    """The brains' part of a journaled pool (``brain_ensemble.pool`` without ``w_clim``): each
    member's recorded share of its calibrated forecast, and the unweighted remainder as the
    recorded climatology. None when no brain carried weight."""
    if view.unweighted == 1:
        return None
    leftover = Fraction(view.unweighted)
    up, flat, down = (
        sum(
            (Fraction(member.weight) * Fraction(member.probs[index]) for member in view.members),
            leftover * Fraction(view.clim[index]),
        )
        for index in range(3)
    )
    return up, flat, down


def _pool_row(members: Sequence[ScoredRow], served: PoolRecord) -> PoolRow | None:
    """The pool row of one (cycle, symbol): the brains' part of the pool that cycle journaled,
    bound to the cycle's labels. None when no brain carried weight or the labels do not give
    one outcome."""
    view = served.pool
    if any(item.pack_ref != view.pack_ref for item in members):
        raise ScoreRefusedError("SCORE_POOL_BINDING_REFUSED")
    brains = _served(view)
    resolved = [item.row for item in members if item.row.label is LabelStatus.RESOLVED]
    outcomes = {row.outcome for row in resolved}
    if brains is None or len(outcomes) != 1:
        return None
    outcome = next(iter(outcomes))
    if outcome is None:
        return None
    first = members[0].row
    clim_up, clim_flat, clim_down = (Fraction(value) for value in view.clim)
    return PoolRow(
        cycle_ms=first.cycle_ms,
        symbol=first.symbol,
        resolved_ms=max(row.resolved_ms for row in resolved),
        brains=brains,
        clim=(clim_up, clim_flat, clim_down),
        outcome=outcome,
    )


def _pool_rows(journal: _Journal, pool_key: _PoolKey, scored: Sequence[ScoredRow]) -> list[PoolRow]:
    """The walk-forward rows of a pool: one per labelled (cycle, symbol) whose pool is journaled.
    A cycle without a ``PoolRecord`` (the pool was refused) gives no row."""
    if pool_key[1] != TARGET_VERSION:
        return []
    groups: dict[tuple[int, str, str], list[ScoredRow]] = {}
    for item in scored:
        groups.setdefault((item.row.cycle_ms, item.row.symbol, item.cycle_id), []).append(item)
    rows: list[PoolRow] = []
    for (_, symbol, cycle_id), members in sorted(groups.items()):
        served = journal.pools.get((cycle_id, symbol, pool_key[2]))
        row = None if served is None else _pool_row(members, served)
        if row is not None:
            rows.append(row)
    return rows


def _previous(journal: _Journal, pool_key: _PoolKey, as_of_ms: int) -> WeightSnapshot | None:
    known = [
        row
        for row in journal.weights
        if (row.snapshot.role, row.snapshot.target_version, row.snapshot.horizon_s) == pool_key
        and row.snapshot.as_of_ms < as_of_ms
    ]
    if not known:
        return None
    latest = max(known, key=lambda row: row.snapshot.as_of_ms)
    if any(
        row.snapshot.as_of_ms == latest.snapshot.as_of_ms
        and row.snapshot_sha256 != latest.snapshot_sha256
        for row in known
    ):
        raise ScoreRefusedError("SCORE_PREVIOUS_SNAPSHOT_AMBIGUOUS")
    return latest.snapshot


def _with_published_forecast_cells(
    journal: _Journal, as_of_ms: int, captured: ForecastCells
) -> ForecastCells:
    """Membership already published by this same eligible history survives unready routes."""
    known = {
        _cell_key(item.cell): item.cell
        for row in journal.books
        if isinstance(row, (CalibrationSnapshotRecord, CalibrationSnapshotRecordV2))
        for item in row.snapshot.cells
        if item.cell.role is Role.FORECASTER and item.cell.target_version == TARGET_VERSION
    }
    retained: dict[tuple[str, _PoolKey], ScoreCell] = {}
    pools = {
        (row.snapshot.role, row.snapshot.target_version, row.snapshot.horizon_s)
        for row in journal.weights
        if row.snapshot.role is Role.FORECASTER and row.snapshot.target_version == TARGET_VERSION
    }
    for pool in sorted(pools, key=_pool_order):
        previous = _previous(journal, pool, as_of_ms)
        if previous is None:
            continue
        for member in previous.members:
            cell = ScoreCell(
                provider=member.provider,
                model_id=member.model_id,
                cli_major=member.cli_major,
                role=previous.role,
                target_version=previous.target_version,
                horizon_s=previous.horizon_s,
            )
            known[_cell_key(cell)] = cell
            retained[cell.provider.value, _pool_key(cell)] = cell
    known.update((_cell_key(cell), cell) for cell in captured.known)
    retained.update(((cell.provider.value, _pool_key(cell)), cell) for cell in captured.retained)
    return ForecastCells(captured.current, tuple(known.values()), tuple(retained.values()))


def _w_clim(
    rows: Sequence[PoolRow],
    previous: WeightSnapshot | None,
    pool_key: _PoolKey,
    as_of_ms: int,
    policy: ScorePolicy,
) -> Decimal:
    observed = [
        ScoredForecast(
            cycle_ms=row.cycle_ms,
            symbol=row.symbol,
            kind=ScoreKind.FORECAST,
            label=LabelStatus.RESOLVED,
            resolved_ms=row.resolved_ms,
            probs=row.brains,
            clim=row.clim,
            outcome=row.outcome,
        )
        for row in rows
    ]
    pool_skill = skill_estimates(
        observed,
        horizon_s=pool_key[2],
        cadence_s=policy.cadence_s,
        as_of_ms=as_of_ms,
        half_life_days=policy.weights.half_life_days,
    )[0]
    return w_clim_next(
        policy.weights.w_clim_initial if previous is None else previous.w_clim,
        pool_n_eff=pool_skill.n_eff,
        rows=rows,
        as_of_ms=as_of_ms,
        policy=policy.weights,
    )


def _weights(
    journal: _Journal,
    by_cell: dict[_CellKey, list[ScoredRow]],
    seen: _Seen,
    scores: dict[_CellKey, CellScore],
    as_of_ms: int,
    policy: ScorePolicy,
    forecasts: ForecastCells,
) -> list[WeightSnapshot]:
    pools: dict[_PoolKey, list[BrainSkill]] = {}
    for chain in _chains(seen, forecasts.current, forecasts.retained):
        current = scores[chain[-1]]
        prior = None if len(chain) == 1 else successor_prior(scores[chain[-2]].skill_all)
        pools.setdefault(_pool_key(current.cell), []).append(
            BrainSkill(
                cell=current.cell,
                all_time=current.skill_all,
                recent=current.skill_recent,
                prior=prior,
            )
        )
    snapshots: list[WeightSnapshot] = []
    for pool_key in sorted(pools, key=_pool_order):
        previous = _previous(journal, pool_key, as_of_ms)
        scored = [
            item for rows in by_cell.values() for item in rows if _pool_key(item.cell) == pool_key
        ]
        snapshots.append(
            weight_snapshot(
                pools[pool_key],
                previous=previous,
                w_clim=_w_clim(
                    _pool_rows(journal, pool_key, scored), previous, pool_key, as_of_ms, policy
                ),
                as_of_ms=as_of_ms,
                policy=policy.weights,
                parent=policy.parent,
            )
        )
    return snapshots


def _calibrations(
    by_cell: dict[_CellKey, list[ScoredRow]],
    seen: _Seen,
    scores: dict[_CellKey, CellScore],
    as_of_ms: int,
    policy: ScorePolicy,
    forecasts: ForecastCells,
) -> list[CellCalibration]:
    maps: list[CellCalibration] = []
    current = {_cell_key(cell) for cell in forecasts.current}
    for chain in _chains(seen, forecasts.current, forecasts.retained):
        before: CellCalibration | None = None
        for key in chain:
            rows = [
                CalibrationRow(
                    cycle_ms=item.row.cycle_ms,
                    symbol=item.row.symbol,
                    resolved_ms=item.row.resolved_ms,
                    probs=item.row.probs,
                    outcome=item.row.outcome,
                )
                for item in by_cell.get(key, ())
                if item.row.probs is not None and item.row.outcome is not None
            ]
            observed = seen[key][1] is not None
            # Membership alone has no predecessor evidence. The actual selected
            # current cell may inherit from the real observed chain before its
            # first FORECAST, but cannot itself advance that chain without one.
            inherit = observed or key in current
            computed = calibrate_cell(
                scores[key].cell,
                rows,
                n_eff=scores[key].skill_all.n_eff,
                as_of_ms=as_of_ms,
                prior=(
                    None if before is None or not inherit else successor_calibration_prior(before)
                ),
                min_n_eff=policy.weights.min_n_eff,
            )
            maps.append(computed)
            if observed:
                before = computed
    return maps


def _identity(record: _Book) -> _Identity:
    if isinstance(record, ScoreRecord):
        key = ("SCORE", *_cell_key(record.score.cell))
        return key, record.score.as_of_ms, record.score_sha256
    if isinstance(record, (WeightSnapshotRecord, WeightSnapshotRecordV2)):
        weights = record.snapshot
        pool = _pool_order((weights.role, weights.target_version, weights.horizon_s))
        return ("WEIGHT", *pool), weights.as_of_ms, record.snapshot_sha256
    return ("CALIBRATION",), record.snapshot.as_of_ms, record.snapshot_sha256


def _pending(
    journal: _Journal,
    computed: Sequence[_Book],
    as_of_ms: int,
    kinds: tuple[type[JournalRecord], ...],
) -> tuple[_Book, ...]:
    """The computed records of ``kinds`` the journal does not hold. Refused: a journaled book of
    a later ``as_of_ms`` (the pool reads the last snapshot), or one of ``kinds`` and of this
    ``as_of_ms`` that differs. The other kinds of this ``as_of_ms`` are another owner's: they
    are not compared."""
    known: dict[tuple[object, ...], str] = {}
    for record in journal.books:
        key, as_of, digest = _identity(record)
        if as_of > as_of_ms:
            raise ScoreRefusedError("SCORE_AS_OF_REGRESSION_REFUSED")
        mine = any(record.kind is kind.model_fields["kind"].default for kind in kinds)
        if mine and as_of == as_of_ms and known.setdefault(key, digest) != digest:
            raise ScoreRefusedError("SCORE_REPLAY_BINDING_REFUSED")
    pending: list[_Book] = []
    for record in computed:
        if not isinstance(record, kinds):
            continue
        key, _, digest = _identity(record)
        journaled = known.pop(key, None)
        if journaled is None:
            pending.append(record)
        elif journaled != digest:
            raise ScoreRefusedError("SCORE_REPLAY_BINDING_REFUSED")
    if known:
        raise ScoreRefusedError("SCORE_REPLAY_BINDING_REFUSED")
    return tuple(pending)


def score_books(
    entries: Sequence[JournalEntry],
    *,
    load_pack: Callable[[str], EvidencePack | None],
    as_of_ms: int,
    at_utc_ns: int,
    policy: ScorePolicy,
    kinds: tuple[type[JournalRecord], ...] = _KINDS,
    forecasts: ForecastCells | None = None,
) -> ScoreBooks:
    """The SCORE, WEIGHT_SNAPSHOT and CALIBRATION_SNAPSHOT records of ``as_of_ms`` (exchange
    time) from the journal's ``entries``; ``at_utc_ns`` is only the envelope time of the records.
    ``pending`` and the comparison with the journaled books are limited to ``kinds``.

    Raises:
        ScoreRefusedError: an input is missing, ambiguous or bound to another call or pack, or a
            journaled book contradicts this one.
        ValueError: a domain rule refuses a row (for example a (cycle, symbol) twice in a cell).
    """
    if type(as_of_ms) is not int or not 0 <= as_of_ms <= MAX_INT64:
        raise ScoreRefusedError("SCORE_AS_OF_REQUIRED")
    if type(at_utc_ns) is not int or not 0 <= at_utc_ns <= MAX_INT64:
        raise ScoreRefusedError("SCORE_CLOCK_REFUSED")
    if type(policy) is not ScorePolicy:
        raise ScoreRefusedError("SCORE_POLICY_REQUIRED")
    if (
        type(kinds) is not tuple
        or not kinds
        or len(set(kinds)) != len(kinds)
        or any(kind not in _KINDS for kind in kinds)
    ):
        raise ScoreRefusedError("SCORE_KINDS_REQUIRED")
    from trader.agent.brain.final_labels import final_score_cells  # noqa: PLC0415 -- FINAL sibling reuses the established score helpers after module initialization.

    journal = _journal(entries, as_of_ms)
    by_cell = _rows(journal, _Packs(load_pack), as_of_ms)
    forecast_cells = (
        ForecastCells()
        if forecasts is None
        else _with_published_forecast_cells(journal, as_of_ms, forecasts)
    )
    seen = _seen(journal, by_cell, as_of_ms, forecast_cells.current, forecast_cells.known)
    scores = {
        key: cell_score(
            seen[key][0],
            [item.row for item in by_cell.get(key, ())],
            as_of_ms=as_of_ms,
            cadence_s=policy.cadence_s,
            half_life_days=policy.weights.half_life_days,
        )
        for key in sorted(seen)
    }
    score_records = tuple(
        ScoreRecord(at_utc_ns=at_utc_ns, score=score, score_sha256=score.sha256())
        for key, score in scores.items()
        if key in by_cell
    )
    final = final_score_cells(
        tuple(entries),
        load_pack,
        as_of_ms=as_of_ms,
        half_life_days=policy.weights.half_life_days,
        min_n_eff=policy.weights.min_n_eff,
    )
    score_records += tuple(
        ScoreRecord(at_utc_ns=at_utc_ns, score=score, score_sha256=score.sha256())
        for score in final.scores
    )
    weight_records = tuple(
        WeightSnapshotRecord(
            at_utc_ns=at_utc_ns, snapshot=snapshot, snapshot_sha256=snapshot.sha256()
        )
        for snapshot in _weights(journal, by_cell, seen, scores, as_of_ms, policy, forecast_cells)
    )
    calibration = None
    if scores or final.scores:
        maps = calibration_snapshot(
            [
                *_calibrations(by_cell, seen, scores, as_of_ms, policy, forecast_cells),
                *final.maps,
            ],
            as_of_ms,
        )
        calibration = CalibrationSnapshotRecord(
            at_utc_ns=at_utc_ns, snapshot=maps, snapshot_sha256=maps.sha256()
        )
    computed: list[_Book] = [*score_records, *weight_records]
    if calibration is not None:
        computed.append(calibration)
    return ScoreBooks(
        as_of_ms=as_of_ms,
        scores=score_records,
        weights=weight_records,
        calibration=calibration,
        pending=_pending(journal, computed, as_of_ms, kinds),
    )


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
        seen=tuple(
            (cell, newest)
            for cell, newest in (known[key] for key in sorted(known))
            if newest is not None
        ),
    )


class _JournalBook:
    """Durable owner of some kinds of the books: it replays the journal, runs the kernel for
    its kinds and appends their pending records. The other owner's records are never compared,
    so a label journaled between the two runs cannot block this one."""

    _kinds: tuple[type[JournalRecord], ...] = ()

    def __init__(
        self,
        journal: BrainJournal,
        clock: Clock,
        *,
        load_pack: Callable[[str], EvidencePack | None],
        policy: Callable[[], ScorePolicy],
    ) -> None:
        if not all(callable(port) for port in (load_pack, policy)):
            raise ScoreRefusedError("SCORE_OWNER_REQUIRED")
        self.journal, self.clock = journal, clock
        self._load, self._policy = load_pack, policy
        self.last_refusal: str | None = None

    def publish(self, as_of_ms: int) -> BookRun:
        """Append this owner's pending records of ``as_of_ms`` (exchange time)."""
        try:
            entries = self.journal.replay()
            books = score_books(
                entries,
                load_pack=self._load,
                as_of_ms=as_of_ms,
                at_utc_ns=self.clock.now_utc_ns(),
                policy=self._policy(),
                kinds=self._kinds,
            )
            # Every record of the run validates BEFORE the first append.
            hashes = tuple(self.journal.append(record).record_hash for record in books.pending)
            self.last_refusal = None
            return BookRun(as_of_ms, hashes, None)
        except (ValueError, TypeError, ArithmeticError):
            self.last_refusal = "SCORE_NATIVE_DATA_REFUSED"
        except ScoreRefusedError as error:
            self.last_refusal = error.code
        return BookRun(as_of_ms, (), self.last_refusal)


class ScoreBook(_JournalBook):
    """The journal owner of the SCORE records."""

    _kinds = (ScoreRecord,)


class WeightBook(_JournalBook):
    """The journal owner of the WEIGHT_SNAPSHOT and CALIBRATION_SNAPSHOT records."""

    _kinds = (WeightSnapshotRecord, CalibrationSnapshotRecord)

    def __init__(
        self,
        journal: BrainJournal,
        clock: Clock,
        *,
        load_pack: Callable[[str], EvidencePack | None],
        policy: Callable[[], ScorePolicy],
        roster: Callable[[], tuple[ScoreCell, ...]] | None = None,
    ) -> None:
        super().__init__(journal, clock, load_pack=load_pack, policy=policy)
        self._roster = roster
        self._daily_entries: list[JournalEntry] = []
        self._daily_index = DailySnapshotIndex()

    def daily_source(self) -> tuple[Sequence[JournalEntry], DailySnapshotIndex]:
        """Extend this same owner's verified prefix; never replay a held prefix."""
        tip = self._daily_entries[-1].record_hash if self._daily_entries else GENESIS_HASH
        tail, _count, _current_tip = self.journal.tail_from(len(self._daily_entries), tip)
        self._daily_entries.extend(tail)
        self._daily_index.extend(tail)
        return self._daily_entries, self._daily_index

    def forecast_roster(self) -> tuple[ScoreCell, ...] | None:
        """Capture actual current routes once, before the immutable plan append."""
        if self._roster is None:
            return None
        try:
            cells = tuple(self._roster())
        except ScoreRefusedError as error:
            raise DailySnapshotRefusedError(error.code) from error
        except (ValueError, TypeError, ArithmeticError) as error:
            raise DailySnapshotRefusedError("DAILY_FORECAST_ROSTER_REFUSED") from error
        return tuple(sorted(cells, key=_cell_key))

    def prepare_daily(
        self,
        entries: Sequence[JournalEntry],
        as_of_ms: int,
        *,
        policy: ScorePolicySnapshotV1 | None = None,
        forecast_cells: tuple[ScoreCell, ...] | None = None,
        known_cells: tuple[ScoreCell, ...] = (),
        retained_roster: tuple[ScoreCell, ...] = (),
    ) -> PreparedDailySnapshots:
        """Compute one frozen prefix/policy without publishing or consulting later facts."""
        try:
            original = (
                self._policy()
                if policy is None
                else ScorePolicy(
                    cadence_s=policy.cadence_s,
                    weights=policy.weights.to_policy(),
                    parent=policy.parent,
                )
            )
            captured = ScorePolicySnapshotV1.model_validate(asdict(original), strict=True)
            computed = score_books(
                entries,
                load_pack=self._load,
                as_of_ms=as_of_ms,
                at_utc_ns=self.clock.now_utc_ns(),
                policy=original,
                kinds=self._kinds,
                forecasts=ForecastCells(
                    () if forecast_cells is None else forecast_cells, known_cells, retained_roster
                ),
            )
            return PreparedDailySnapshots(
                captured, computed.weights, computed.calibration, forecast_cells
            )
        except ScoreRefusedError as error:
            raise DailySnapshotRefusedError(error.code) from error
        except (ValueError, TypeError, ArithmeticError) as error:
            raise DailySnapshotRefusedError("DAILY_NATIVE_DATA_REFUSED") from error

    def publish_daily(
        self, planned: JournalEntry, *, observe: Callable[[], OwnedExchangeObservation]
    ) -> BookRun:
        """Recompute only the original plan, verify its hashes, append only missing outputs."""
        entries, index = self.daily_source()
        selected = index.planned_batch(planned.record_hash)
        if (
            selected is None
            or selected.entry != planned
            or not isinstance(planned.record, DailySnapshotPlannedRecord)
        ):
            raise DailySnapshotRefusedError("DAILY_PLAN_REQUIRED")
        plan = planned.record
        parent = (
            None
            if plan.bootstrap is None or plan.bootstrap.previous_plan_record_hash is None
            else index.planned_batch(plan.bootstrap.previous_plan_record_hash)
        )
        known_cells, retained_roster = bootstrap_forecast_inputs(parent)
        computed = self.prepare_daily(
            entries[: selected.source_count],
            plan.as_of_ms,
            policy=plan.policy,
            forecast_cells=plan.forecast_cells,
            known_cells=known_cells,
            retained_roster=retained_roster,
        )
        calibration_hash = (
            None if computed.calibration is None else computed.calibration.snapshot_sha256
        )
        if (
            expected_weights(computed.weights) != plan.expected_weights
            or calibration_hash != plan.calibration_sha256
        ):
            raise DailySnapshotRefusedError("DAILY_PLAN_RECOMPUTE_REFUSED")
        known = {
            weight_identity(entry.record)
            for entry in selected.outputs
            if isinstance(entry.record, WeightSnapshotRecordV2)
        }
        have_calibration = any(
            isinstance(entry.record, CalibrationSnapshotRecordV2) for entry in selected.outputs
        )
        missing: list[WeightSnapshotRecord | CalibrationSnapshotRecord] = [
            row for row in computed.weights if weight_identity(row) not in known
        ]
        if computed.calibration is not None and not have_calibration:
            missing.append(computed.calibration)
        hashes = []
        for row in missing:
            published = ExchangeTimingV1.from_owned(observe())
            common = {
                "at_utc_ns": self.clock.now_utc_ns(),
                "snapshot": row.snapshot,
                "snapshot_sha256": row.snapshot_sha256,
                "daily_plan_record_hash": planned.record_hash,
                "published": published,
            }
            model = (
                WeightSnapshotRecordV2
                if isinstance(row, WeightSnapshotRecord)
                else CalibrationSnapshotRecordV2
            )
            hashes.append(
                self.journal.append(model.model_validate(common, strict=True)).record_hash
            )
        return BookRun(plan.as_of_ms, tuple(hashes), None)


@dataclass(frozen=True, slots=True)
class PreparedDailySnapshots:
    policy: ScorePolicySnapshotV1
    weights: tuple[WeightSnapshotRecord, ...]
    calibration: CalibrationSnapshotRecord | None
    forecast_cells: tuple[ScoreCell, ...] | None = None
