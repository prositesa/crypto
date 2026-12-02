"""B8 outcome labels: journal PREDICTION rows to final OUTCOME_LABEL direction records.

``plan_labels`` is a PURE kernel over the original durable inputs: the journal entries, the
frozen pack of each closed START/v2 cycle (its ``theta_h``), closed 1m ``TRADE`` candles and the
exchange time. It reads no host clock and imports no journal owner, so it runs on any host.
``at_utc_ns`` is only the envelope stamp of the new records; it never enters a label.

What is labelled: every PREDICTION (FORECAST and ABSTAIN) listed in the ``prediction_ids`` of a
cycle that has exactly one START/v2 and one FINISHED record bound to it, at every horizon of that
START. A historical START/v1 has no recorded horizon policy and stays unlabelled, as does an open,
repeated or mis-bound cycle and a symbol whose pack froze no statistics (no ``theta_h``). A cycle
that finished INCOMPLETE still has its recorded predictions labelled: the label is a market fact
of the row, not a statement about the cycle.

Only a final status (RESOLVED, VOID, EXCLUDED_LATE) becomes a record; PENDING is never recorded.
A label already in the journal is final and is never recomputed (the first durable label wins,
and the candles are never re-read for it): it is skipped when it is the DIRECTION label of this
row's reference and horizon end, and a different record under the same ``label_id`` is a typed
refusal. Any refusal gives no partial result.

``OutcomeLabeller`` is the thin durable owner: replay, plan, then append. It grants no provider,
trading or readiness authority, starts no timer and reads no setting (the policy is injected).

Owner document: .cache/brain-design/PLAN.md task B8 (labels by code after horizon + embargo;
    deterministic ids mean no duplicates; a host-clock jump never changes a label), task B3
    (targets and labels), section 5.4 (``ai.label.*``) and section 6 (determinism).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from trader.agent.brain.pool import PoolRefusedError, _predictions
from trader.agent.brain.pool import _Cycle as _PoolCycle
from trader_domain.brain_ids import MAX_INT64, label_id_of
from trader_domain.brain_pack import EvidencePack
from trader_domain.brain_records import (
    CycleFinishedRecord,
    CycleStartedRecord,
    CycleStartedRecordV2,
    CycleStartedRecordV3,
    JournalEntry,
    LabelKind,
    NativeOutcomeLabel,
    OutcomeLabelRecord,
    OutcomeLabelRecordV2,
    PredictionRecord,
)
from trader_domain.brain_targets import (
    DEFAULT_LABEL_POLICY,
    SECOND_MS,
    TARGET_VERSION,
    DirectionTarget,
    LabelPolicy,
    LabelStatus,
    SessionSpan,
    direction_label,
    reference_open_ms,
)
from trader_domain.candles import Candle
from trader_domain.canonical_json import canonical_bytes

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence
    from decimal import Decimal

    from trader.agent.brain.journal import BrainJournal
    from trader_domain.brain_pack import SymbolFacts, SymbolStats
    from trader_domain.clock import Clock

type PackLoader = Callable[[str], EvidencePack | None]
"""The original pack of a START's ``pack_sha256`` (the ``load_pack`` seam of ``ForecastPool``)."""
type CandlePort = Callable[[str, int, int], Sequence[Candle]]
"""Closed 1m ``TRADE`` bars of ``symbol`` opening in ``[start_ms, end_ms)``, ascending."""
type SessionPort = Callable[[str, int, int], Sequence[SessionSpan]]
"""The session spans of ``symbol`` that overlap ``[start_ms, end_ms)`` (exchange time)."""

_HOUR = 3600
_FOUR_HOURS = 14400
_FINAL = frozenset({LabelStatus.RESOLVED, LabelStatus.VOID, LabelStatus.EXCLUDED_LATE})
type _PolicyStart = CycleStartedRecordV2 | CycleStartedRecordV3


class LabelRefusedError(RuntimeError):
    """A typed refusal of the whole labelling pass; ``code`` names the cause."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True, slots=True)
class LabelRun:
    """What one ``OutcomeLabeller.run`` appended; ``reason`` is the refusal code, if any."""

    label_ids: tuple[str, ...]
    record_hashes: tuple[str, ...]
    reason: str | None


@dataclass(frozen=True, slots=True)
class LabelSubject:
    """A mature original prediction/target, before any market evidence is read."""

    prediction: PredictionRecord
    prediction_record_hash: str
    facts: SymbolFacts
    target: DirectionTarget


@dataclass(frozen=True, slots=True)
class _Cycle:
    start: _PolicyStart
    predictions: tuple[PredictionRecord, ...]


def _whole(value: object, code: str) -> int:
    if type(value) is not int or not 0 <= value <= MAX_INT64:
        raise LabelRefusedError(code)
    return value


def _listed(
    recorded: list[PredictionRecord], start: _PolicyStart, finish: CycleFinishedRecord
) -> tuple[PredictionRecord, ...]:
    """The cycle's PREDICTION rows that its FINISHED record lists, by prediction id."""
    rows = [row for row in recorded if row.prediction_id in finish.prediction_ids]
    if tuple(sorted(row.prediction_id for row in rows)) != finish.prediction_ids or any(
        row.pack_ref != start.pack_ref or row.symbol not in start.symbols for row in rows
    ):
        raise LabelRefusedError("LABEL_PREDICTION_BINDING_REFUSED")
    return tuple(sorted(rows, key=lambda row: row.prediction_id))


def _cycles(  # noqa: C901 -- Preserve legacy selection and add one explicit recorded v3 path.
    entries: tuple[JournalEntry, ...], load_pack: PackLoader
) -> tuple[_Cycle, ...]:
    """Closed policy cycles; v3 predictions retain their actual plan/debit/receipt binding."""
    starts: dict[str, list[tuple[int, JournalEntry]]] = {}
    ends: dict[str, list[tuple[int, JournalEntry]]] = {}
    rows: dict[str, list[PredictionRecord]] = {}
    for index, entry in enumerate(entries):
        record = entry.record
        if type(record) is PredictionRecord:
            rows.setdefault(record.cycle_id, []).append(record)
        elif isinstance(record, (CycleStartedRecord, CycleStartedRecordV2, CycleStartedRecordV3)):
            starts.setdefault(record.cycle_id, []).append((index, entry))
        elif isinstance(record, CycleFinishedRecord):
            ends.setdefault(record.cycle_id, []).append((index, entry))
    cycles = []
    for cycle_id, finished in ends.items():
        started = starts.get(cycle_id, [])
        if len(started) != 1 or len(finished) != 1:
            continue
        (start_index, start_entry), (end_index, end_entry) = started[0], finished[0]
        start, finish = start_entry.record, end_entry.record
        if type(start) is not CycleStartedRecordV3:
            if type(start) is not CycleStartedRecordV2 or type(finish) is not CycleFinishedRecord:
                continue
        elif type(finish) is not CycleFinishedRecord:
            continue
        if (
            start_index >= end_index
            or finish.started_record_hash != start_entry.record_hash
            or finish.pack_sha256 != start.pack_sha256
        ):
            continue
        listed = _listed(rows.get(cycle_id, []), start, finish)
        if isinstance(start, CycleStartedRecordV3):
            # Share the ordinary source/plan/parser kernel, including its actual
            # exchange receipt cut. INCOMPLETE is still eligible: only the listed
            # predictions are labelled, with no pool or trading authority.
            source = _PoolCycle(
                start,
                finish,
                end_index,
                entries[:start_index],
                entries[start_index + 1 : end_index],
                _pack(start, load_pack),
            )
            try:
                captured = _predictions(source)
            except (PoolRefusedError, ValueError, TypeError):
                raise LabelRefusedError("LABEL_PREDICTION_BINDING_REFUSED") from None
            listed = tuple(row for row, _ in captured)
        cycles.append(_Cycle(start, listed))
    return tuple(cycles)


def _journaled(entries: tuple[JournalEntry, ...]) -> dict[str, NativeOutcomeLabel]:
    """The labels already in the journal by id; two different ones under one id are refused."""
    labels: dict[str, NativeOutcomeLabel] = {}
    for entry in entries:
        record = entry.record
        if not isinstance(record, (OutcomeLabelRecord, OutcomeLabelRecordV2)):
            continue
        first = labels.setdefault(record.label_id, record)
        if first.model_copy(update={"at_utc_ns": record.at_utc_ns}) != record:
            raise LabelRefusedError("LABEL_CONFLICT_REFUSED")
    return labels


def _is_this_label(existing: NativeOutcomeLabel, row: PredictionRecord, horizon_s: int) -> bool:
    """Whether the journaled label is the DIRECTION label of this row's reference and end."""
    ref_open = reference_open_ms(row.receipt_exch_ms)
    part = existing.direction
    return (
        existing.label_kind is LabelKind.DIRECTION
        and part is not None
        and (existing.subject_id, existing.horizon_s, existing.target_version)
        == (row.prediction_id, horizon_s, TARGET_VERSION)
        and (part.ref_open_ms, part.end_ms) == (ref_open, ref_open + horizon_s * SECOND_MS)
    )


def _pack(start: _PolicyStart, load_pack: PackLoader) -> EvidencePack:
    """The START's original pack, revalidated and bound to it (as ``pool._cycle`` binds it)."""
    pack = load_pack(start.pack_sha256)
    if type(pack) is not EvidencePack:
        raise LabelRefusedError("LABEL_ORIGINAL_PACK_UNAVAILABLE")
    try:
        pack = EvidencePack.model_validate_json(canonical_bytes(pack.model_dump(mode="python")))
    except ValueError:
        raise LabelRefusedError("LABEL_PACK_BINDING_REFUSED") from None
    if (
        pack.content_sha256() != start.pack_sha256
        or pack.pack_ref != start.pack_ref
        or tuple(sorted(row.symbol for row in pack.symbols)) != start.symbols
    ):
        raise LabelRefusedError("LABEL_PACK_BINDING_REFUSED")
    return pack


def _theta(stats: SymbolStats, horizon_s: int) -> Decimal:
    if horizon_s == _HOUR:
        return stats.theta_1h
    if horizon_s == _FOUR_HOURS:
        return stats.theta_4h
    raise LabelRefusedError("LABEL_HORIZON_REFUSED")


def _bars(port: CandlePort, symbol: str, start_ms: int, end_ms: int) -> tuple[Candle, ...]:
    bars = tuple(port(symbol, start_ms, end_ms))
    if any(type(bar) is not Candle or bar.symbol != symbol for bar in bars):
        raise LabelRefusedError("LABEL_CANDLES_REFUSED")
    return bars


def label_subjects(
    entries: tuple[JournalEntry, ...],
    *,
    load_pack: PackLoader,
    now_ms: int,
    policy: LabelPolicy,
) -> tuple[LabelSubject, ...]:
    """Select original mature work through the same cycle/pack/target kernel.

    Existing V1 labels remain final; their missing publication is never backfilled.
    This selection reads no market port and does not publish a label.
    """
    now = _whole(now_ms, "LABEL_CLOCK_REFUSED")
    journaled = _journaled(entries)
    hashes: dict[str, str] = {}
    for entry in entries:
        row = entry.record
        if (
            isinstance(row, PredictionRecord)
            and hashes.setdefault(row.prediction_id, entry.record_hash) != entry.record_hash
        ):
            raise LabelRefusedError("LABEL_PREDICTION_BINDING_REFUSED")
    subjects = []
    for cycle in _cycles(entries, load_pack):
        pack = _pack(cycle.start, load_pack)
        for row in cycle.predictions:
            if row.as_of_exch_ms != pack.as_of_exch_ms:
                raise LabelRefusedError("LABEL_PREDICTION_BINDING_REFUSED")
            facts = pack.facts_of(row.symbol)
            if facts is None or facts.stats is None:
                continue
            for horizon_s in cycle.start.horizons_s:
                existing = journaled.get(label_id_of(row.prediction_id, horizon_s, TARGET_VERSION))
                if existing is not None:
                    if not _is_this_label(existing, row, horizon_s):
                        raise LabelRefusedError("LABEL_CONFLICT_REFUSED")
                    continue
                target = DirectionTarget(
                    as_of_ms=row.as_of_exch_ms,
                    receipt_ms=row.receipt_exch_ms,
                    recorded_ms=row.receipt_exch_ms,
                    horizon_s=horizon_s,
                    theta=_theta(facts.stats, horizon_s),
                )
                timing = direction_label(target, (), now, policy=policy)
                if now >= timing.ready_ms:
                    subjects.append(LabelSubject(row, hashes[row.prediction_id], facts, target))
    return tuple(
        sorted(subjects, key=lambda item: (item.prediction.prediction_id, item.target.horizon_s))
    )


def label_already_published(entries: tuple[JournalEntry, ...], subject: LabelSubject) -> bool:
    """Recheck the original label id immediately before a synchronous append."""
    existing = _journaled(entries).get(
        label_id_of(subject.prediction.prediction_id, subject.target.horizon_s, TARGET_VERSION)
    )
    if existing is None:
        return False
    if not _is_this_label(existing, subject.prediction, subject.target.horizon_s):
        raise LabelRefusedError("LABEL_CONFLICT_REFUSED")
    return True


def _label(
    row: PredictionRecord,
    target: DirectionTarget,
    candles: CandlePort,
    sessions: SessionPort | None,
    now_ms: int,
    policy: LabelPolicy,
    at_utc_ns: int,
) -> OutcomeLabelRecord | None:
    """The final label of ``row`` at the target's horizon, or None while it is PENDING."""
    timing = direction_label(target, (), now_ms, policy=policy)
    if timing.status is LabelStatus.PENDING and now_ms < timing.ready_ms:
        return None
    label = timing
    if timing.status is not LabelStatus.EXCLUDED_LATE:
        start = timing.ref_open_ms
        end = min(now_ms, timing.end_ms + policy.void_after_s * SECOND_MS)
        try:
            spans = () if sessions is None else tuple(sessions(row.symbol, start, timing.end_ms))
            label = direction_label(
                target,
                _bars(candles, row.symbol, start, end),
                now_ms,
                policy=policy,
                sessions=spans,
            )
        except (ValueError, TypeError):
            raise LabelRefusedError("LABEL_CANDLES_REFUSED") from None
    if label.status not in _FINAL:
        return None
    return OutcomeLabelRecord.of_direction(
        label, subject_id=row.prediction_id, horizon_s=target.horizon_s, at_utc_ns=at_utc_ns
    )


def plan_labels(
    entries: tuple[JournalEntry, ...],
    *,
    load_pack: PackLoader,
    candles: CandlePort,
    now_ms: int,
    at_utc_ns: int,
    policy: LabelPolicy = DEFAULT_LABEL_POLICY,
    sessions: SessionPort | None = None,
) -> tuple[OutcomeLabelRecord, ...]:
    """The final direction labels to append, ordered by prediction id then horizon.

    ``now_ms`` is EXCHANGE time and the only time a label is judged by; ``at_utc_ns`` stamps the
    new records' envelope and nothing else.

    Raises:
        LabelRefusedError: an input is not native, a listed prediction is not bound to its cycle,
            the original pack is missing or is not the START's, a journaled label under one of
            these ids is a different record, or the candles are not this symbol's closed 1m
            ``TRADE`` bars. Nothing is returned in part.
    """
    given: object = entries
    rule: object = policy
    if (
        type(given) is not tuple
        or any(type(entry) is not JournalEntry for entry in given)
        or type(rule) is not LabelPolicy
        or not all(callable(port) for port in (load_pack, candles))
        or not (sessions is None or callable(sessions))
    ):
        raise LabelRefusedError("LABEL_INPUT_REFUSED")
    now = _whole(now_ms, "LABEL_CLOCK_REFUSED")
    stamp = _whole(at_utc_ns, "LABEL_CLOCK_REFUSED")
    journaled = _journaled(entries)
    planned: list[tuple[str, int, OutcomeLabelRecord]] = []
    for cycle in _cycles(entries, load_pack):
        todo: list[tuple[PredictionRecord, int]] = []
        for row in cycle.predictions:
            for horizon_s in cycle.start.horizons_s:
                existing = journaled.get(label_id_of(row.prediction_id, horizon_s, TARGET_VERSION))
                if existing is None:
                    todo.append((row, horizon_s))
                elif not _is_this_label(existing, row, horizon_s):
                    raise LabelRefusedError("LABEL_CONFLICT_REFUSED")
        if not todo:
            continue
        pack = _pack(cycle.start, load_pack)
        for row, horizon_s in todo:
            if row.as_of_exch_ms != pack.as_of_exch_ms:
                raise LabelRefusedError("LABEL_PREDICTION_BINDING_REFUSED")
            facts = pack.facts_of(row.symbol)
            if facts is None or facts.stats is None:
                continue
            target = DirectionTarget(
                as_of_ms=row.as_of_exch_ms,
                receipt_ms=row.receipt_exch_ms,
                recorded_ms=row.receipt_exch_ms,
                horizon_s=horizon_s,
                theta=_theta(facts.stats, horizon_s),
            )
            record = _label(row, target, candles, sessions, now, policy, stamp)
            if record is not None:
                planned.append((row.prediction_id, horizon_s, record))
    planned.sort(key=lambda item: item[:2])
    return tuple(record for _, _, record in planned)


class OutcomeLabeller:
    """The durable label owner: replay the journal, plan with the kernel, then append.

    Every seam is trusted composition: the original pack loader, the candle and session readers,
    the exchange clock and the injected ``ai.label.*`` policy. There is no timer here; the
    composition owner decides when ``run`` is called.
    """

    def __init__(
        self,
        journal: BrainJournal,
        clock: Clock,
        *,
        load_pack: PackLoader,
        candles: CandlePort,
        exchange_ms: Callable[[], int],
        policy: Callable[[], LabelPolicy],
        sessions: SessionPort | None = None,
    ) -> None:
        if not all(callable(port) for port in (load_pack, candles, exchange_ms, policy)):
            raise LabelRefusedError("LABEL_OWNER_REQUIRED")
        if not (sessions is None or callable(sessions)):
            raise LabelRefusedError("LABEL_OWNER_REQUIRED")
        self.journal, self.clock = journal, clock
        self._load, self._candles, self._sessions = load_pack, candles, sessions
        self._exchange, self._policy = exchange_ms, policy
        self.last_refusal: str | None = None

    def run(self) -> LabelRun:
        """Append every label that is final now; a refusal appends nothing new after it."""
        ids: list[str] = []
        hashes: list[str] = []
        try:
            entries = self.journal.replay()
            records = plan_labels(
                entries,
                load_pack=self._load,
                candles=self._candles,
                now_ms=self._exchange(),
                at_utc_ns=self.clock.now_utc_ns(),
                policy=self._policy(),
                sessions=self._sessions,
            )
            # Every label of this pass validated BEFORE the first append.
            for record in records:
                entry = self.journal.append(record)
                ids.append(record.label_id)
                hashes.append(entry.record_hash)
            self.last_refusal = None
        except LabelRefusedError as error:
            self.last_refusal = error.code
        except (ValueError, TypeError, ArithmeticError):
            self.last_refusal = "LABEL_NATIVE_DATA_REFUSED"
        return LabelRun(tuple(ids), tuple(hashes), self.last_refusal)
