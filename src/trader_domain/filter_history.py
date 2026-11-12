"""P12 BT6/BT10 point-in-time history of instrument filter snapshots (pure L0).

One history holds the FilterSnapshot events of one (InstrumentKey, epoch_id), keyed by their
availability time ``available_ns`` (PLAN 4.7 "Filters: snapshot time"), never by
``exchange_ns``. A lookup at ``at_ns`` returns the latest snapshot with ``available_ns <= at_ns``
and never a later one (PLAN BT6 Must NOT "read a filter snapshot later than t").

Before the first snapshot the PLAN BT6 rule "FILTERS_CURRENT before our snapshots" applies. This
module returns the EARLIEST snapshot of the history, labelled FILTERS_CURRENT and marked not
point-in-time (the slice's choice: the known filters closest to t). PLAN 4.4 words the fallback
as "today's filters"; which snapshot stands in is flagged for the reviewer. A caller that
requires point-in-time truth passes ``strict=True`` and gets a typed BEFORE_FIRST_SNAPSHOT
refusal instead of a label. When the epoch is supplied, a query outside its
[listed_from, listed_to) interval is a typed OUT_OF_EPOCH refusal.

Pure DATA: no I/O, clock, entropy, numpy, ``hash()`` or ``id()``; the lookup is a bisection over
the sorted availability times. It is not an authenticated producer and grants no permission.
"""

from bisect import bisect_right
from dataclasses import dataclass, field
from decimal import Decimal
from enum import StrEnum
from itertools import pairwise
from typing import Self

from pydantic import StrictBool, model_validator

from trader_domain.contract_family import ContractFamily
from trader_domain.data_manifest import InstrumentEpoch
from trader_domain.exchange_models import InstrumentSpec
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
    """The snapshot in force at ``at_ns``, its S8 labels and its source reference.

    A point-in-time lookup is unlabelled and never later than ``at_ns``. The only other form is
    the before-first fallback: labelled FILTERS_CURRENT and later than ``at_ns`` by construction.
    """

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
    """PLAN 4.7 'Filters: snapshot time': the availability time, not the exchange time."""
    return event.available_ns


def _index_at(times: tuple[int, ...], at_ns: int) -> int:
    """Index of the latest time <= at_ns, or -1 before the first."""
    return bisect_right(times, at_ns) - 1


def _before_first_labels() -> tuple[LabLabel, ...]:
    return (LabLabel.FILTERS_CURRENT,)


def _exact(first: object, second: object) -> bool:
    """Exact representation: a Decimal keeps sign, digits and exponent (0.01 is not 0.010)."""
    if isinstance(first, Decimal) and isinstance(second, Decimal):
        return first.as_tuple() == second.as_tuple()
    if isinstance(first, Decimal) or isinstance(second, Decimal):
        return False
    return type(first) is type(second) and first == second


def _same_filters(first: FilterSnapshot, second: FilterSnapshot) -> bool:
    """Every InstrumentSpec field equal in exact representation, not numeric equality."""
    return all(
        _exact(getattr(first.filters, name), getattr(second.filters, name))
        for name in InstrumentSpec.model_fields
    )


def _time(value: object) -> int:
    if type(value) is not int or not 0 <= value <= INT64_MAX:
        raise FilterHistoryError(
            FilterHistoryCode.MALFORMED, "query time is a native nonnegative int64"
        )
    return value


def _scope(key: object, epoch_id: object) -> None:
    if type(key) is not InstrumentKey:
        raise FilterHistoryError(FilterHistoryCode.MALFORMED, "history key is an InstrumentKey")
    if type(epoch_id) is not str or not epoch_id:
        raise FilterHistoryError(FilterHistoryCode.MALFORMED, "history epoch id is native text")


def _checked(events: object) -> tuple[FilterSnapshot, ...]:
    """A nonempty tuple of FilterSnapshot events, each revalidated by its own validators."""
    if type(events) is not tuple:
        raise FilterHistoryError(FilterHistoryCode.MALFORMED, "events are a tuple")
    if not events:
        raise FilterHistoryError(FilterHistoryCode.EMPTY, "a history needs one snapshot")
    checked: list[FilterSnapshot] = []
    for event in events:
        if type(event) is not FilterSnapshot:
            raise FilterHistoryError(
                FilterHistoryCode.MALFORMED, "history holds FilterSnapshot events"
            )
        try:
            checked.append(FilterSnapshot.model_validate(event))
        except ValueError:
            raise FilterHistoryError(
                FilterHistoryCode.MALFORMED, "filter snapshot fails its own validators"
            ) from None
    return tuple(checked)


def _require_scope(
    events: tuple[FilterSnapshot, ...], key: InstrumentKey, epoch_id: str, family: ContractFamily
) -> None:
    for event in events:
        if event.key != key or event.epoch_id != epoch_id or event.family is not family:
            raise FilterHistoryError(
                FilterHistoryCode.FOREIGN_SCOPE, "snapshot of another key, epoch or family"
            )


def _checked_epoch(
    epoch: object, key: InstrumentKey, epoch_id: str, family: ContractFamily
) -> InstrumentEpoch:
    if type(epoch) is not InstrumentEpoch:
        raise FilterHistoryError(FilterHistoryCode.MALFORMED, "epoch is an InstrumentEpoch")
    try:
        checked = InstrumentEpoch.model_validate(epoch)
    except ValueError:
        raise FilterHistoryError(
            FilterHistoryCode.MALFORMED, "epoch fails its own validators"
        ) from None
    if checked.key != key or checked.epoch_id != epoch_id or checked.family is not family:
        raise FilterHistoryError(
            FilterHistoryCode.FOREIGN_SCOPE, "epoch of another key, id or family"
        )
    return checked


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
        snapshots = _checked(self.snapshots)
        _require_scope(snapshots, self.key, self.epoch_id, self.family)
        times = tuple(_available(event) for event in snapshots)
        if any(previous >= current for previous, current in pairwise(times)):
            raise FilterHistoryError(
                FilterHistoryCode.UNORDERED, "history times are strictly increasing"
            )
        if self.epoch is not None:
            epoch = _checked_epoch(self.epoch, self.key, self.epoch_id, self.family)
            object.__setattr__(self, "epoch", epoch)
        object.__setattr__(self, "snapshots", snapshots)
        object.__setattr__(self, "_times", times)

    def filters_at(
        self, key: InstrumentKey, epoch_id: str, at_ns: int, *, strict: bool = False
    ) -> FilterLookup:
        """The filters in force at ``at_ns``; never a snapshot with ``available_ns > at_ns``.

        Before the first snapshot: the earliest one labelled FILTERS_CURRENT, or with
        ``strict=True`` a BEFORE_FIRST_SNAPSHOT refusal.
        """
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
    events: tuple[FilterSnapshot, ...],
    *,
    epoch: InstrumentEpoch | None = None,
) -> FilterHistory:
    """Build from events ordered by (available_ns, seq), the BT1 order within one scope.

    Every event, a collapsed duplicate included, must belong to (key, epoch_id) and the family of
    the first event. Same-time events with exactly equal filters collapse to the first (lowest
    seq); same-time events with different filters are a CONFLICTING_DUPLICATE. Input order is
    never repaired.
    """
    _scope(key, epoch_id)
    checked = _checked(events)
    _require_scope(checked, key, epoch_id, checked[0].family)
    kept: list[FilterSnapshot] = [checked[0]]
    for previous, current in pairwise(checked):
        if (_available(previous), previous.seq) >= (_available(current), current.seq):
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
