"""One daily snapshot plan and its existing journal publications; no second store.

The shared pure join is used by every PIT consumer. A complete batch exists only
when every planned payload is actually present in that consumer's prefix.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import TYPE_CHECKING

from trader_domain.brain_catalog import Role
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
    ScorePolicySnapshotV1,
    SnapshotBootstrapV1,
    WeightSnapshotRecord,
    WeightSnapshotRecordV2,
)
from trader_domain.canonical_json import canonical_bytes

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from trader.agent.brain.journal import BrainJournal
    from trader.agent.brain.scores import WeightBook
    from trader_domain.brain_scoring import ScoreCell
    from trader_domain.clock import Clock
    from trader_domain.clock_service import OwnedExchangeObservation

type DailyOutput = WeightSnapshotRecordV2 | CalibrationSnapshotRecordV2
type SnapshotRecord = WeightSnapshotRecord | CalibrationSnapshotRecord | DailyOutput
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


def bootstrap_forecast_inputs(
    batch: DailyBatch | None,
) -> tuple[tuple[ScoreCell, ...], tuple[ScoreCell, ...]]:
    """Retain actual parent cells and chosen members; current readiness is separate."""
    if batch is None:
        return (), ()
    cells = {
        (
            item.cell.provider,
            item.cell.model_id,
            item.cell.cli_major,
            item.cell.horizon_s,
        ): item.cell
        for entry in batch.outputs
        if isinstance((row := entry.record), CalibrationSnapshotRecordV2)
        for item in row.snapshot.cells
        if item.cell.role is Role.FORECASTER
    }
    retained: list[ScoreCell] = []
    for entry in batch.outputs:
        row = entry.record
        if not isinstance(row, WeightSnapshotRecordV2) or row.snapshot.role is not Role.FORECASTER:
            continue
        for member in row.snapshot.members:
            cell = cells.get(
                (member.provider, member.model_id, member.cli_major, row.snapshot.horizon_s)
            )
            if cell is None:
                raise DailySnapshotRefusedError("DAILY_BOOTSTRAP_PARENT_CELL_REQUIRED")
            retained.append(cell)
    return tuple(cells.values()), tuple(retained)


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


def bootstrap_identity(plan: DailySnapshotPlannedRecord) -> str:
    """A repeat of the same knowledge/roster transition has one derived identity."""
    return hashlib.sha256(
        canonical_bytes(
            {
                "utc_day": plan.utc_day,
                "source_tip_hash": plan.source_tip_hash,
                "as_of_ms": plan.as_of_ms,
                "policy": plan.policy.model_dump(mode="python"),
                "forecast_cells": None
                if plan.forecast_cells is None
                else [cell.model_dump(mode="python") for cell in plan.forecast_cells],
                "bootstrap": None
                if plan.bootstrap is None
                else plan.bootstrap.model_dump(mode="python"),
            }
        )
    ).hexdigest()


class DailySnapshotIndex:
    """The same pure join maintained over verified tails, never replayed by a read."""

    def __init__(self, entries: Sequence[JournalEntry] = ()) -> None:
        self._positions: dict[str, int] = {}
        self._days: dict[int, str] = {}
        self._pending: dict[str, None] = {}
        self._latest: str | None = None
        self._latest_daily: str | None = None
        self._bootstrap_ids: set[str] = set()
        self._knowledge_heads: dict[tuple[str, int, bytes], str] = {}
        self._plans: dict[str, tuple[int, JournalEntry, int]] = {}
        self._outputs: dict[str, list[tuple[int, JournalEntry]]] = {}
        self._legacy_snapshots: list[tuple[int, JournalEntry]] = []
        self._previous: dict[str, tuple[JournalEntry, ...]] = {}
        self._batches: dict[str, DailyBatch] = {}
        self._error: str | None = None
        self._count = 0
        self.extend(entries)

    @staticmethod
    def _knowledge_key(row: DailySnapshotPlannedRecord) -> tuple[str, int, bytes]:
        return (
            row.source_tip_hash,
            row.as_of_ms,
            canonical_bytes(row.policy.model_dump(mode="python")),
        )

    def _check_bootstrap(self, row: DailySnapshotPlannedRecord) -> None:
        if row.bootstrap is None:
            return
        identity = bootstrap_identity(row)
        if identity in self._bootstrap_ids:
            raise DailySnapshotRefusedError("DAILY_BOOTSTRAP_CONFLICT")
        knowledge = row.bootstrap.knowledge_plan_record_hash
        previous = row.bootstrap.previous_plan_record_hash
        if previous != self._knowledge_heads.get(self._knowledge_key(row)):
            raise DailySnapshotRefusedError("DAILY_BOOTSTRAP_PARENT_REFUSED")
        if previous is not None and self._batches[previous].reason is not None:
            raise DailySnapshotRefusedError("DAILY_BOOTSTRAP_PARENT_UNAVAILABLE")
        for ref in (knowledge, previous):
            if ref is not None and ref not in self._plans:
                raise DailySnapshotRefusedError("DAILY_BOOTSTRAP_SOURCE_REQUIRED")
        if knowledge is not None:
            original = self._batches[knowledge].plan
            if (
                row.source_tip_hash != original.source_tip_hash
                or row.as_of_ms != original.as_of_ms
                or row.policy != original.policy
            ):
                raise DailySnapshotRefusedError("DAILY_BOOTSTRAP_KNOWLEDGE_REFUSED")
        self._bootstrap_ids.add(identity)

    def _fold(self, entry: JournalEntry, position: int) -> None:
        row = entry.record
        plan_hash: str | None = None
        if isinstance(row, (WeightSnapshotRecord, CalibrationSnapshotRecord)):
            self._legacy_snapshots.append((position, entry))
        elif isinstance(row, DailySnapshotPlannedRecord):
            if row.bootstrap is None and row.utc_day in self._days:
                raise DailySnapshotRefusedError("DAILY_DAY_CONFLICT")
            self._check_bootstrap(row)
            source_end = (
                -1
                if row.source_tip_hash == GENESIS_HASH
                else self._positions.get(row.source_tip_hash)
            )
            if source_end is None or source_end >= position:
                raise DailySnapshotRefusedError("DAILY_SOURCE_PREFIX_REQUIRED")
            if row.bootstrap is None:
                self._days[row.utc_day] = entry.record_hash
                self._latest_daily = entry.record_hash
            self._latest = entry.record_hash
            plan_hash = entry.record_hash
            self._previous[plan_hash] = self._previous_weights(source_end + 1, row.as_of_ms)
            self._plans[plan_hash] = position, entry, source_end + 1
            self._knowledge_heads[self._knowledge_key(row)] = plan_hash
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

    def latest_batch(self) -> DailyBatch | None:
        if self._error is not None:
            raise DailySnapshotRefusedError(self._error)
        return None if self._latest is None else self._batches[self._latest]

    def latest_daily_batch(self) -> DailyBatch | None:
        if self._error is not None:
            raise DailySnapshotRefusedError(self._error)
        return None if self._latest_daily is None else self._batches[self._latest_daily]

    def bootstrap_parent(self, child_hash: str) -> DailyBatch | None:
        """The actual complete visible parent in this same verified prefix."""
        child = self._batches.get(child_hash)
        if child is None or child.reason is not None or child.plan.bootstrap is None:
            return None
        parent = self._batches.get(child.plan.bootstrap.previous_plan_record_hash or "")
        if parent is None or parent.reason is not None:
            return None
        if (
            child.plan.source_tip_hash != parent.plan.source_tip_hash
            or child.plan.as_of_ms != parent.plan.as_of_ms
            or child.plan.policy != parent.plan.policy
        ):
            raise DailySnapshotRefusedError("DAILY_BOOTSTRAP_PARENT_REFUSED")
        return parent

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
        eligible: list[DailyBatch] = []
        for batch in self.batches():
            positions = self._outputs[batch.entry.record_hash]
            if (
                batch.reason is None
                and batch.visible_ms is not None
                and max(batch.plan.as_of_ms, batch.visible_ms) <= as_of_ms
                and self._plans[batch.entry.record_hash][0] < end
                and all(position < end for position, _ in positions)
            ):
                eligible.append(batch)
        superseded = {
            batch.plan.bootstrap.previous_plan_record_hash
            for batch in eligible
            if batch.plan.bootstrap is not None
        }
        for batch in eligible:
            if batch.entry.record_hash not in superseded:
                selected.extend(self._outputs[batch.entry.record_hash])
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


@dataclass(frozen=True, slots=True)
class _KnowledgeCut:
    entries: Sequence[JournalEntry]
    as_of_ms: int
    source_tip_hash: str
    policy: ScorePolicySnapshotV1 | None
    plan_record_hash: str | None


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

    @staticmethod
    def _covers(batch: DailyBatch, cells: tuple[ScoreCell, ...]) -> bool:
        weights = {
            (member.provider, member.model_id, member.cli_major, row.snapshot.horizon_s)
            for entry in batch.outputs
            if isinstance((row := entry.record), WeightSnapshotRecordV2)
            for member in row.snapshot.members
        }
        maps = {
            (item.cell.provider, item.cell.model_id, item.cell.cli_major, item.cell.horizon_s)
            for entry in batch.outputs
            if isinstance((row := entry.record), CalibrationSnapshotRecordV2)
            for item in row.snapshot.cells
        }
        return all(
            (cell.provider, cell.model_id, cell.cli_major, cell.horizon_s) in weights & maps
            for cell in cells
        )

    @staticmethod
    def _cut(
        entries: Sequence[JournalEntry], as_of_ms: int, base: DailyBatch | None = None
    ) -> _KnowledgeCut:
        if base is None:
            return _KnowledgeCut(
                entries, as_of_ms, entries[-1].record_hash if entries else GENESIS_HASH, None, None
            )
        return _KnowledgeCut(
            entries[: base.source_count],
            base.plan.as_of_ms,
            base.plan.source_tip_hash,
            base.plan.policy,
            base.entry.record_hash,
        )

    def _finish(self, planned: JournalEntry, observed: ExchangeTimingV1) -> DailySnapshotRun:
        self.books.publish_daily(planned, observe=self._observe)
        _, index = self.books.daily_source()
        actual = index.published_batch(planned.record_hash)
        return self._result(actual, observed)

    def _publish(
        self,
        source: _KnowledgeCut,
        observed: ExchangeTimingV1,
        cells: tuple[ScoreCell, ...] | None,
        bootstrap: SnapshotBootstrapV1 | None = None,
        previous: DailyBatch | None = None,
    ) -> DailySnapshotRun:
        if observed.observation is None:
            raise DailySnapshotRefusedError("DAILY_EXCHANGE_TIME_UNAVAILABLE")
        known_cells, retained_roster = bootstrap_forecast_inputs(previous)
        prepared = self.books.prepare_daily(
            source.entries,
            source.as_of_ms,
            policy=source.policy,
            forecast_cells=cells,
            known_cells=known_cells,
            retained_roster=retained_roster,
        )
        plan = DailySnapshotPlannedRecord(
            at_utc_ns=self.clock.now_utc_ns(),
            utc_day=observed.observation.host_utc_ns // DAILY_UTC_DAY_NS,
            observed=observed,
            as_of_ms=source.as_of_ms,
            source_tip_hash=source.source_tip_hash,
            policy=prepared.policy,
            expected_weights=expected_weights(prepared.weights),
            calibration_sha256=None
            if prepared.calibration is None
            else prepared.calibration.snapshot_sha256,
            forecast_cells=prepared.forecast_cells,
            bootstrap=bootstrap,
        )
        return self._finish(self.journal.append(plan), observed)

    def _run_tick(
        self,
        entries: Sequence[JournalEntry],
        index: DailySnapshotIndex,
        observed: ExchangeTimingV1,
        host: int,
    ) -> DailySnapshotRun:
        day = host // DAILY_UTC_DAY_NS
        partial = index.incomplete_batch()
        if partial is not None:
            if observed.exchange_ms is None:
                raise DailySnapshotRefusedError("DAILY_EXCHANGE_TIME_UNAVAILABLE")
            return self._finish(partial.entry, observed)
        latest = index.latest_batch()
        if observed.exchange_ms is None:
            raise DailySnapshotRefusedError("DAILY_EXCHANGE_TIME_UNAVAILABLE")
        cells = self.books.forecast_roster()
        existing = index.day_batch(day)
        if cells is None:
            # Historical callers retain the exact original once-daily behavior.
            existing = index.day_batch(day)
            if existing is None and latest is not None and latest.plan.utc_day == day:
                existing = latest
            if existing is not None:
                return self._result(existing, observed)
        if observed.exchange_ms is None:
            raise DailySnapshotRefusedError("DAILY_EXCHANGE_TIME_UNAVAILABLE")
        if existing is None and host % DAILY_UTC_DAY_NS >= DAILY_DUE_UTC_NS:
            return self._publish(self._cut(entries, observed.exchange_ms), observed, cells)
        if not cells:
            if latest is not None:
                return self._result(latest, observed)
            return DailySnapshotRun("NOT_DUE", day, None, None, (), observed, None)
        return self._bootstrap_tick(entries, index, observed, cells, latest)

    def _bootstrap_tick(
        self,
        entries: Sequence[JournalEntry],
        index: DailySnapshotIndex,
        observed: ExchangeTimingV1,
        cells: tuple[ScoreCell, ...],
        latest: DailyBatch | None,
    ) -> DailySnapshotRun:
        if observed.exchange_ms is None:
            raise DailySnapshotRefusedError("DAILY_EXCHANGE_TIME_UNAVAILABLE")
        if latest is not None and self._covers(latest, cells):
            return self._result(latest, observed)
        # Keep the last original DAILY knowledge prefix. Before the first
        # DAILY, retain the initial bootstrap's own captured knowledge cut.
        base = index.latest_daily_batch()
        if base is None and latest is not None:
            origin = latest.plan.bootstrap
            original_hash = None if origin is None else origin.knowledge_plan_record_hash
            base = None if original_hash is None else index.planned_batch(original_hash)
            if base is None:
                base = latest
        source = self._cut(entries, observed.exchange_ms, base)
        return self._publish(
            source,
            observed,
            cells,
            SnapshotBootstrapV1(
                knowledge_plan_record_hash=source.plan_record_hash,
                previous_plan_record_hash=None if latest is None else latest.entry.record_hash,
            ),
            latest,
        )

    def tick(self) -> DailySnapshotRun:
        captured = self._observe()
        observed = ExchangeTimingV1.from_owned(captured)
        host = captured.point.host_utc_ns
        day = host // DAILY_UTC_DAY_NS
        latest: DailyBatch | None = None
        try:
            self.last_refusal = None
            entries, index = self.books.daily_source()
            latest = index.latest_batch()
            return self._run_tick(entries, index, observed, host)
        except DailySnapshotRefusedError as error:
            self.last_refusal = error
            return DailySnapshotRun(
                "HOLD",
                day,
                observed.exchange_ms if latest is None else latest.plan.as_of_ms,
                None if latest is None else latest.entry.record_hash,
                () if latest is None else tuple(entry.record_hash for entry in latest.outputs),
                observed,
                error.code,
            )
