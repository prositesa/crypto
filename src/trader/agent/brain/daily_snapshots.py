"""Read the original journal-backed snapshot and scoring facts."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from trader_domain.brain_records import (
    DAILY_DUE_UTC_NS,
    DAILY_UTC_DAY_NS,
    GENESIS_HASH,
    CalibrationSnapshotRecord,
    CalibrationSnapshotRecordV2,
    DailySnapshotPlannedRecord,
    ExchangeTimingV1,
    ExpectedWeightSnapshotV1,
    JournalEntry,
    WeightSnapshotRecord,
    WeightSnapshotRecordV2,
)

if TYPE_CHECKING:
    from collections.abc import (
        Callable,
        Sequence,
    )

    from trader.agent.brain.journal import BrainJournal
    from trader.agent.brain.scores import WeightBook
    from trader_domain.clock import Clock
    from trader_domain.clock_service import OwnedExchangeObservation


type WeightIdentity = tuple[str, int, int]


class DailySnapshotRefusedError(RuntimeError):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def weight_identity(row: WeightSnapshotRecord | WeightSnapshotRecordV2) -> WeightIdentity:
    value = row.snapshot
    return value.role.value, value.target_version, value.horizon_s


def expected_weights(rows: Sequence[WeightSnapshotRecord]) -> tuple[ExpectedWeightSnapshotV1, ...]:
    return tuple(
        ExpectedWeightSnapshotV1(
            role=row.snapshot.role,
            target_version=row.snapshot.target_version,
            horizon_s=row.snapshot.horizon_s,
            snapshot_sha256=row.snapshot_sha256,
        )
        for row in sorted(rows, key=weight_identity)
    )


@dataclass(frozen=True, slots=True)
class DailyBatch:
    entry: JournalEntry
    plan: DailySnapshotPlannedRecord
    source_count: int
    previous_weights: tuple[JournalEntry, ...]
    outputs: tuple[JournalEntry, ...]
    complete: bool
    visible_ms: int | None
    reason: str | None


def _batch(
    position: int,
    planned: JournalEntry,
    source_count: int,
    previous_weights: tuple[JournalEntry, ...],
    given: Sequence[tuple[int, JournalEntry]],
) -> DailyBatch:
    plan = planned.record
    if not isinstance(plan, DailySnapshotPlannedRecord):
        raise DailySnapshotRefusedError("DAILY_PLAN_REQUIRED")
    expected = {
        (row.role.value, row.target_version, row.horizon_s): row.snapshot_sha256
        for row in plan.expected_weights
    }
    weights: dict[WeightIdentity, str] = {}
    calibration: str | None = None
    outputs: list[JournalEntry] = []
    times: list[int | None] = []
    for index, entry in given:
        row = entry.record
        if (
            not isinstance(row, (WeightSnapshotRecordV2, CalibrationSnapshotRecordV2))
            or row.daily_plan_record_hash != planned.record_hash
        ):
            continue
        if index <= position or row.snapshot.as_of_ms != plan.as_of_ms:
            raise DailySnapshotRefusedError("DAILY_BATCH_BINDING_REFUSED")
        if isinstance(row, WeightSnapshotRecordV2):
            key = weight_identity(row)
            if key in weights or expected.get(key) != row.snapshot_sha256:
                raise DailySnapshotRefusedError("DAILY_WEIGHT_ROSTER_REFUSED")
            weights[key] = row.snapshot_sha256
        else:
            if calibration is not None or plan.calibration_sha256 != row.snapshot_sha256:
                raise DailySnapshotRefusedError("DAILY_CALIBRATION_ROSTER_REFUSED")
            calibration = row.snapshot_sha256
        outputs.append(entry)
        times.append(row.published.exchange_ms)
    complete = weights == expected and calibration == plan.calibration_sha256
    visible = None
    if not complete:
        reason = "DAILY_BATCH_PARTIAL"
    elif any(value is None for value in times):
        reason = "DAILY_PUBLICATION_UNKNOWN"
    else:
        visible = max((value for value in times if value is not None), default=plan.as_of_ms)
        reason = None
    return DailyBatch(
        planned, plan, source_count, previous_weights, tuple(outputs), complete, visible, reason
    )


class DailySnapshotIndex:
    """The same pure join maintained over verified tails, never replayed by a read."""

    def __init__(self, entries: Sequence[JournalEntry] = ()) -> None:
        self._positions: dict[str, int] = {}
        self._days: dict[int, str] = {}
        self._pending: dict[str, None] = {}
        self._plans: dict[str, tuple[int, JournalEntry, int]] = {}
        self._outputs: dict[str, list[tuple[int, JournalEntry]]] = {}
        self._legacy_snapshots: list[tuple[int, JournalEntry]] = []
        self._previous: dict[str, tuple[JournalEntry, ...]] = {}
        self._batches: dict[str, DailyBatch] = {}
        self._error: str | None = None
        self._count = 0
        self.extend(entries)

    def _fold(self, entry: JournalEntry, position: int) -> None:
        row = entry.record
        plan_hash: str | None = None
        if isinstance(row, (WeightSnapshotRecord, CalibrationSnapshotRecord)):
            self._legacy_snapshots.append((position, entry))
        elif isinstance(row, DailySnapshotPlannedRecord):
            if row.utc_day in self._days:
                raise DailySnapshotRefusedError("DAILY_DAY_CONFLICT")
            source_end = (
                -1
                if row.source_tip_hash == GENESIS_HASH
                else self._positions.get(row.source_tip_hash)
            )
            if source_end is None or source_end >= position:
                raise DailySnapshotRefusedError("DAILY_SOURCE_PREFIX_REQUIRED")
            self._days[row.utc_day] = entry.record_hash
            plan_hash = entry.record_hash
            self._previous[plan_hash] = self._previous_weights(source_end + 1, row.as_of_ms)
            self._plans[plan_hash] = position, entry, source_end + 1
            self._outputs[plan_hash] = []
        elif isinstance(row, (WeightSnapshotRecordV2, CalibrationSnapshotRecordV2)):
            plan_hash = row.daily_plan_record_hash
            if plan_hash not in self._plans:
                raise DailySnapshotRefusedError("DAILY_PLAN_REQUIRED")
            self._outputs[plan_hash].append((position, entry))
        if plan_hash is not None:
            planned_position, planned, count = self._plans[plan_hash]
            batch = _batch(
                planned_position,
                planned,
                count,
                self._previous[plan_hash],
                self._outputs[plan_hash],
            )
            self._batches[plan_hash] = batch
            if batch.complete:
                self._pending.pop(plan_hash, None)
            else:
                self._pending[plan_hash] = None

    def extend(self, entries: Sequence[JournalEntry]) -> None:
        for entry in entries:
            try:
                if self._error is None:
                    self._fold(entry, self._count)
            except DailySnapshotRefusedError as error:
                self._error = error.code
            self._positions[entry.record_hash] = self._count
            self._count += 1

    def incomplete_batch(self) -> DailyBatch | None:
        if self._error is not None:
            raise DailySnapshotRefusedError(self._error)
        first = next(iter(self._pending), None)
        return None if first is None else self._batches[first]

    def day_batch(self, utc_day: int) -> DailyBatch | None:
        if self._error is not None:
            raise DailySnapshotRefusedError(self._error)
        plan_hash = self._days.get(utc_day)
        return None if plan_hash is None else self._batches[plan_hash]

    def planned_batch(self, plan_hash: str) -> DailyBatch | None:
        if self._error is not None:
            raise DailySnapshotRefusedError(self._error)
        return self._batches.get(plan_hash)

    def published_batch(self, plan_hash: str) -> DailyBatch:
        """Read this original owner's actual published plan; unknown hashes stay errors."""
        if self._error is not None:
            raise DailySnapshotRefusedError(self._error)
        return self._batches[plan_hash]

    def batches(self) -> tuple[DailyBatch, ...]:
        if self._error is not None:
            raise DailySnapshotRefusedError(self._error)
        return tuple(self._batches.values())

    def snapshot_entries(
        self, *, as_of_ms: int, prefix_count: int | None = None
    ) -> tuple[JournalEntry, ...]:
        """Select the same complete publications within an actual verified prefix."""
        end = self._count if prefix_count is None else prefix_count
        selected = [
            (position, entry) for position, entry in self._legacy_snapshots if position < end
        ]
        for batch in self.batches():
            positions = self._outputs[batch.entry.record_hash]
            if (
                batch.reason is None
                and batch.visible_ms is not None
                and max(batch.plan.as_of_ms, batch.visible_ms) <= as_of_ms
                and self._plans[batch.entry.record_hash][0] < end
                and all(position < end for position, _ in positions)
            ):
                selected.extend(positions)
        return tuple(entry for _, entry in sorted(selected, key=lambda item: item[0]))

    def _previous_weights(self, source_count: int, as_of_ms: int) -> tuple[JournalEntry, ...]:
        previous: dict[WeightIdentity, tuple[int, str, JournalEntry]] = {}
        for entry in self.snapshot_entries(as_of_ms=as_of_ms, prefix_count=source_count):
            row = entry.record
            if (
                not isinstance(row, (WeightSnapshotRecord, WeightSnapshotRecordV2))
                or row.snapshot.as_of_ms >= as_of_ms
            ):
                continue
            key = weight_identity(row)
            before = previous.get(key)
            if before is None or before[0] < row.snapshot.as_of_ms:
                previous[key] = row.snapshot.as_of_ms, row.snapshot_sha256, entry
            elif before[0] == row.snapshot.as_of_ms and before[1] != row.snapshot_sha256:
                raise DailySnapshotRefusedError("DAILY_PREVIOUS_WEIGHT_CONFLICT")
        return tuple(previous[key][2] for key in sorted(previous))


def daily_batches(entries: Sequence[JournalEntry]) -> tuple[DailyBatch, ...]:
    """Validate original references and whole output rosters in this exact prefix."""
    return DailySnapshotIndex(entries).batches()


def eligible_snapshot_entries(
    entries: Sequence[JournalEntry], *, as_of_ms: int
) -> tuple[JournalEntry, ...]:
    """V1 eligibility is unchanged; V2 requires a complete, known, on-time batch."""
    return DailySnapshotIndex(entries).snapshot_entries(as_of_ms=as_of_ms)


@dataclass(frozen=True, slots=True)
class DailySnapshotRun:
    state: str
    utc_day: int | None
    as_of_ms: int | None
    plan_record_hash: str | None
    record_hashes: tuple[str, ...]
    observed: ExchangeTimingV1
    reason: str | None


class DailySnapshots:
    """Synchronous composition tick over WeightBook and its one authoritative journal."""

    def __init__(
        self,
        journal: BrainJournal,
        clock: Clock,
        *,
        books: WeightBook,
        observe: Callable[[], OwnedExchangeObservation],
    ) -> None:
        if books.journal is not journal or books.clock is not clock or not callable(observe):
            raise DailySnapshotRefusedError("DAILY_OWNER_REQUIRED")
        self.journal, self.clock, self.books, self._observe = journal, clock, books, observe
        self.last_refusal: DailySnapshotRefusedError | None = None

    @staticmethod
    def _result(batch: DailyBatch, observed: ExchangeTimingV1) -> DailySnapshotRun:
        return DailySnapshotRun(
            "COMPLETE" if batch.reason is None else "HOLD",
            batch.plan.utc_day,
            batch.plan.as_of_ms,
            batch.entry.record_hash,
            tuple(entry.record_hash for entry in batch.outputs),
            observed,
            batch.reason,
        )

    def tick(self) -> DailySnapshotRun:
        captured = self._observe()
        observed = ExchangeTimingV1.from_owned(captured)
        host = captured.point.host_utc_ns
        day = host // DAILY_UTC_DAY_NS
        try:
            self.last_refusal = None
            entries, index = self.books.daily_source()
            existing = index.incomplete_batch()
            if existing is None:
                existing = index.day_batch(day)
            if existing is not None and existing.complete:
                return self._result(existing, observed)
            if observed.exchange_ms is None:
                return DailySnapshotRun(
                    "HOLD", day, None, None, (), observed, "DAILY_EXCHANGE_TIME_UNAVAILABLE"
                )
            if existing is None:
                if host % DAILY_UTC_DAY_NS < DAILY_DUE_UTC_NS:
                    return DailySnapshotRun("NOT_DUE", day, None, None, (), observed, None)
                prepared = self.books.prepare_daily(entries, observed.exchange_ms)
                plan = DailySnapshotPlannedRecord(
                    at_utc_ns=self.clock.now_utc_ns(),
                    utc_day=day,
                    observed=observed,
                    as_of_ms=observed.exchange_ms,
                    source_tip_hash=entries[-1].record_hash if entries else GENESIS_HASH,
                    policy=prepared.policy,
                    expected_weights=expected_weights(prepared.weights),
                    calibration_sha256=None
                    if prepared.calibration is None
                    else prepared.calibration.snapshot_sha256,
                )
                planned = self.journal.append(plan)
            else:
                planned = existing.entry
            self.books.publish_daily(planned, observe=self._observe)
            _, index = self.books.daily_source()
            actual = index.published_batch(planned.record_hash)
            return self._result(actual, observed)
        except DailySnapshotRefusedError as error:
            self.last_refusal = error
            return DailySnapshotRun(
                "HOLD", day, observed.exchange_ms, None, (), observed, error.code
            )
