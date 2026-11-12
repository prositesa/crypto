"""P12 BT6/BT10 point-in-time history of instrument filter snapshots (pure L0).

One history holds the FilterSnapshot events of one (InstrumentKey, epoch_id), keyed by the
4.7 availability time of a filter snapshot (its snapshot time, ``available_ns``), never by
``exchange_ns``. A lookup at ``at_ns`` returns the latest snapshot with ``available_ns <= at_ns``
and never a later one (BT6 Must NOT). Before the first snapshot the plan's rule "FILTERS_CURRENT
before our snapshots" applies: the earliest snapshot is returned labelled FILTERS_CURRENT; a
caller that requires point-in-time truth passes ``strict=True`` and gets a typed refusal.

Pure DATA: no I/O, clock, entropy, numpy, ``hash()`` or ``id()``. It is not an authenticated
producer and grants no trading permission.
"""

from bisect import bisect_right
from collections.abc import Iterable
from dataclasses import dataclass, field
from enum import StrEnum
from itertools import pairwise
from typing import Self

from pydantic import StrictBool, model_validator

from trader_domain.contract_family import ContractFamily
from trader_domain.data_manifest import InstrumentEpoch
from trader_domain.lab_vocab import INT64_MAX, LabLabel, LabModel, Nanoseconds, Ref
from trader_domain.replay_events import FilterSnapshot
from trader_domain.venues import InstrumentKey


class FilterHistoryCode(StrEnum):
    """Closed refusal codes of a filter history build or lookup."""

    MALFORMED = "MALFORMED"
    EMPTY = "EMPTY"
    FOREIGN_SCOPE = "FOREIGN_SCOPE"
    UNORDERED = "UNORDERED"
    CONFLICTING_DUPLICATE = "CONFLICTING_DUPLICATE"
    SCOPE_MISMATCH = "SCOPE_MISMATCH"
    OUT_OF_EPOCH = "OUT_OF_EPOCH"
    BEFORE_FIRST_SNAPSHOT = "BEFORE_FIRST_SNAPSHOT"


class FilterHistoryError(ValueError):
    """A typed refusal; ``code`` names the refused condition."""

    def __init__(self, code: FilterHistoryCode, message: str) -> None:
        super().__init__(f"{code.value}: {message}")
        self.code = code


class FilterLookup(LabModel):
    """The snapshot in force at ``at_ns``, its S8 labels and its source reference."""

    at_ns: Nanoseconds
    snapshot: FilterSnapshot
    labels: tuple[LabLabel, ...]
    source_ref: Ref
    point_in_time: StrictBool

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.source_ref != self.snapshot.source_ref:
            raise ValueError("lookup source reference is the snapshot's own")
        if self.point_in_time:
            if self.labels != () or self.snapshot.available_ns > self.at_ns:
                raise ValueError("a point-in-time lookup is unlabelled and never later than t")
        elif self.labels != (LabLabel.FILTERS_CURRENT,) or self.snapshot.available_ns <= self.at_ns:
            raise ValueError("only a lookup before the first snapshot is FILTERS_CURRENT")
        return self


def _available(event: FilterSnapshot) -> int:
    """4.7 'Filters: snapshot time': the availability time, not the exchange time."""
    return event.available_ns


def _index_at(times: tuple[int, ...], at_ns: int) -> int:
    """Index of the latest time <= at_ns, or -1 before the first."""
    return bisect_right(times, at_ns) - 1


def _before_first_labels() -> tuple[LabLabel, ...]:
    return (LabLabel.FILTERS_CURRENT,)


def _same_filters(first: FilterSnapshot, second: FilterSnapshot) -> bool:
    """Exact representation comparison: Decimal text and every field, not numeric equality."""
    return first.filters.model_dump(mode="json") == second.filters.model_dump(mode="json")


def _time(value: object) -> int:
    if type(value) is not int or not 0 <= value <= INT64_MAX:
        raise FilterHistoryError(
            FilterHistoryCode.MALFORMED, "query time is a native nonnegative int64"
        )
    return value


def _snapshot(event: object) -> FilterSnapshot:
    if type(event) is not FilterSnapshot:
        raise FilterHistoryError(FilterHistoryCode.MALFORMED, "history holds FilterSnapshot events")
    try:
        return FilterSnapshot.model_validate(event)
    except ValueError:
        raise FilterHistoryError(
            FilterHistoryCode.MALFORMED, "filter snapshot fails its own validators"
        ) from None


def _scope(key: object, epoch_id: object) -> None:
    if type(key) is not InstrumentKey:
        raise FilterHistoryError(FilterHistoryCode.MALFORMED, "history key is an InstrumentKey")
    if type(epoch_id) is not str or not epoch_id:
        raise FilterHistoryError(FilterHistoryCode.MALFORMED, "history epoch id is native text")


@dataclass(frozen=True, slots=True)
class FilterHistory:
    """Snapshots of one (key, epoch_id) in strictly increasing ``available_ns``."""

    key: InstrumentKey
    epoch_id: str
    family: ContractFamily
    snapshots: tuple[FilterSnapshot, ...]
    epoch: InstrumentEpoch | None = None
    _times: tuple[int, ...] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        _scope(self.key, self.epoch_id)
        if type(self.family) is not ContractFamily:
            raise FilterHistoryError(FilterHistoryCode.MALFORMED, "family is a ContractFamily")
        if type(self.snapshots) is not tuple:
            raise FilterHistoryError(FilterHistoryCode.MALFORMED, "snapshots are a tuple")
        if not self.snapshots:
            raise FilterHistoryError(FilterHistoryCode.EMPTY, "a history needs one snapshot")
        checked = tuple(_snapshot(event) for event in self.snapshots)
        for event in checked:
            if (
                event.key != self.key
                or event.epoch_id != self.epoch_id
                or event.family is not self.family
            ):
                raise FilterHistoryError(
                    FilterHistoryCode.FOREIGN_SCOPE, "snapshot of another key, epoch or family"
                )
        times = tuple(_available(event) for event in checked)
        if any(previous >= current for previous, current in pairwise(times)):
            raise FilterHistoryError(
                FilterHistoryCode.UNORDERED, "history times are strictly increasing"
            )
        if self.epoch is not None:
            if type(self.epoch) is not InstrumentEpoch:
                raise FilterHistoryError(FilterHistoryCode.MALFORMED, "epoch is an InstrumentEpoch")
            epoch = InstrumentEpoch.model_validate(self.epoch)
            if (
                epoch.key != self.key
                or epoch.epoch_id != self.epoch_id
                or epoch.family is not self.family
            ):
                raise FilterHistoryError(
                    FilterHistoryCode.FOREIGN_SCOPE, "epoch of another key, id or family"
                )
            object.__setattr__(self, "epoch", epoch)
        object.__setattr__(self, "snapshots", checked)
        object.__setattr__(self, "_times", times)

    def filters_at(
        self, key: InstrumentKey, epoch_id: str, at_ns: int, *, strict: bool = False
    ) -> FilterLookup:
        """The filters in force at ``at_ns``; never a snapshot with ``available_ns > at_ns``."""
        _scope(key, epoch_id)
        if type(strict) is not bool:
            raise FilterHistoryError(FilterHistoryCode.MALFORMED, "strict is a native bool")
        if key != self.key or epoch_id != self.epoch_id:
            raise FilterHistoryError(
                FilterHistoryCode.SCOPE_MISMATCH, "query names another key or epoch"
            )
        at = _time(at_ns)
        if self.epoch is not None and not self.epoch.listed_at(at):
            raise FilterHistoryError(
                FilterHistoryCode.OUT_OF_EPOCH, "query time is outside [listed_from, listed_to)"
            )
        index = _index_at(self._times, at)
        if index >= 0:
            snapshot = self.snapshots[index]
            return FilterLookup(
                at_ns=at,
                snapshot=snapshot,
                labels=(),
                source_ref=snapshot.source_ref,
                point_in_time=True,
            )
        if strict:
            raise FilterHistoryError(
                FilterHistoryCode.BEFORE_FIRST_SNAPSHOT,
                "no point-in-time snapshot is available at the query time",
            )
        earliest = self.snapshots[0]
        return FilterLookup(
            at_ns=at,
            snapshot=earliest,
            labels=_before_first_labels(),
            source_ref=earliest.source_ref,
            point_in_time=False,
        )


def build_filter_history(
    key: InstrumentKey,
    epoch_id: str,
    events: Iterable[FilterSnapshot],
    *,
    epoch: InstrumentEpoch | None = None,
) -> FilterHistory:
    """Build from events ordered by (available_ns, seq), the BT1 order within one scope.

    Same-time events with exactly equal filters collapse to the first (lowest seq); same-time
    events with different filters are a CONFLICTING_DUPLICATE. Input order is never repaired.
    """
    _scope(key, epoch_id)
    checked = tuple(_snapshot(event) for event in events)
    if not checked:
        raise FilterHistoryError(FilterHistoryCode.EMPTY, "a history needs one snapshot")
    for event in checked:
        if event.key != key or event.epoch_id != epoch_id:
            raise FilterHistoryError(
                FilterHistoryCode.FOREIGN_SCOPE, "snapshot of another key or epoch"
            )
    kept: list[FilterSnapshot] = [checked[0]]
    for previous, current in pairwise(checked):
        order_previous = (_available(previous), previous.seq)
        order_current = (_available(current), current.seq)
        if order_previous >= order_current:
            raise FilterHistoryError(
                FilterHistoryCode.UNORDERED, "events are not strictly ordered by (available, seq)"
            )
        if _available(current) == _available(kept[-1]):
            if not _same_filters(kept[-1], current):
                raise FilterHistoryError(
                    FilterHistoryCode.CONFLICTING_DUPLICATE,
                    "different filters at the same availability time",
                )
            continue
        kept.append(current)
    return FilterHistory(
        key=key, epoch_id=epoch_id, family=checked[0].family, snapshots=tuple(kept), epoch=epoch
    )
