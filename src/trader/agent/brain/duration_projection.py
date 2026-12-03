"""Duration bounds over the original journal; no clock, ledger or authority owner.

Unknown history is never stamped with the current kernel. A later original
observation can prove only a conservative lower bound on an earlier event's age.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from trader_domain.brain_ids import MAX_INT64
from trader_domain.brain_records import (
    GENESIS_HASH,
    AiCallRecord,
    AiCallRecordV2,
    AiCallRecordV3,
    AiDispatchRecord,
    AiDispatchRecordV2,
    AiDispatchRecordV3,
    AiDispatchRecordV4,
    BrainAdminRecord,
    BrainAdminRecordV2,
    ProviderBookState,
    ProviderStateRecord,
)

if TYPE_CHECKING:
    from trader_domain.brain_records import JournalEntry, JournalRecord, RecordedClockObservationV1

type ObservedRecord = (
    AiCallRecord
    | AiCallRecordV2
    | AiCallRecordV3
    | AiDispatchRecord
    | AiDispatchRecordV2
    | AiDispatchRecordV3
    | AiDispatchRecordV4
    | BrainAdminRecord
    | BrainAdminRecordV2
    | ProviderStateRecord
)


class DurationProjectionError(ValueError):
    """The actual original observation/prefix cannot support a duration verdict."""


def observation_of(record: JournalRecord) -> RecordedClockObservationV1 | None:
    if isinstance(
        record,
        (
            AiCallRecord,
            AiCallRecordV2,
            AiCallRecordV3,
            AiDispatchRecord,
            AiDispatchRecordV2,
            AiDispatchRecordV3,
            AiDispatchRecordV4,
            BrainAdminRecord,
            BrainAdminRecordV2,
            ProviderStateRecord,
        ),
    ):
        return record.clock_observation
    return None


class DurationProjection:
    """One read of the same prefix, preserving every original debit/charge."""

    def __init__(
        self, entries: tuple[JournalEntry, ...], current: RecordedClockObservationV1
    ) -> None:
        self.current = current
        self._entries = entries
        self._positions = {entry.record_hash: index for index, entry in enumerate(entries)}
        self._positions[GENESIS_HASH] = -1
        if current.prefix_hash != (entries[-1].record_hash if entries else GENESIS_HASH):
            raise DurationProjectionError("BUDGET_PREFIX_CHANGED")
        # An observation of prefix j bounds only events at positions <= j.
        # Suffix minima choose the earliest proved upper bound, never a new age.
        bounds: list[int | None] = [None] * len(entries)
        self._own: dict[str, int] = {}
        self._before: dict[str, int] = {}
        for index, entry in enumerate(entries):
            point = observation_of(entry.record)
            if point is None:
                continue
            prefix = self._positions.get(point.prefix_hash)
            if prefix is None or prefix >= index:
                raise DurationProjectionError("CLOCK_PREFIX_UNAVAILABLE")
            if (point.boot_id, point.time_namespace) != (current.boot_id, current.time_namespace):
                continue
            if point.monotonic_after_ns > current.monotonic_before_ns:
                raise DurationProjectionError("MONOTONIC_OBSERVATION_REGRESSED")
            self._own[entry.record_hash] = point.monotonic_after_ns
            self._before[entry.record_hash] = point.monotonic_before_ns
            if prefix >= 0:
                previous = bounds[prefix]
                if previous is None or point.monotonic_after_ns < previous:
                    bounds[prefix] = point.monotonic_after_ns
        best: int | None = None
        for index in range(len(bounds) - 1, -1, -1):
            candidate = bounds[index]
            if candidate is not None and (best is None or candidate < best):
                best = candidate
            bounds[index] = best
        self._bounds = tuple(bounds)

    def upper_bound(self, entry: JournalEntry) -> int | None:
        """Upper MONO bound, not an assigned timestamp or boot for old history."""
        own = self._own.get(entry.record_hash)
        index = self._positions.get(entry.record_hash)
        if index is None or index < 0:
            raise DurationProjectionError("CLOCK_EVENT_UNAVAILABLE")
        later = self._bounds[index]
        if own is None:
            return later
        return own if later is None else min(own, later)

    def lower_bound(self, entry: JournalEntry) -> int | None:
        """Only an original event bracket proves its earliest MONO observation."""
        return self._before.get(entry.record_hash)

    def age_lower(self, entry: JournalEntry) -> int | None:
        bound = self.upper_bound(entry)
        if bound is None:
            return None
        elapsed = self.current.monotonic_before_ns - bound
        if elapsed < 0:
            raise DurationProjectionError("MONOTONIC_OBSERVATION_REGRESSED")
        return elapsed

    def ready_mono(self, entry: JournalEntry, duration_ns: int) -> int | None:
        if duration_ns < 0:
            raise DurationProjectionError("NEGATIVE_ORIGINAL_DURATION")
        bound = self.upper_bound(entry)
        if bound is None:
            return None
        ready = bound + duration_ns
        if ready > MAX_INT64:
            raise DurationProjectionError("ORIGINAL_DURATION_OVERFLOW")
        return ready

    def parked(self, row: ProviderStateRecord) -> bool:
        """Vendor UTC reset labels do not establish an original reset axis."""
        if row.state is ProviderBookState.QUOTA:
            return True
        if row.state is not ProviderBookState.ERROR:
            return False
        point = row.clock_observation
        if point is None or row.until_utc_ns is None:
            return True
        if (point.boot_id, point.time_namespace) != (
            self.current.boot_id,
            self.current.time_namespace,
        ):
            return True
        # ERROR is produced by Core's original relative cooldown equation with
        # this same received point. No arbitrary vendor QUOTA reset is converted.
        duration = row.until_utc_ns - point.host_utc_ns
        if duration < 0:
            raise DurationProjectionError("NEGATIVE_ORIGINAL_DURATION")
        ready = point.monotonic_after_ns + duration
        if ready > MAX_INT64:
            raise DurationProjectionError("ORIGINAL_DURATION_OVERFLOW")
        return self.current.monotonic_before_ns < ready
