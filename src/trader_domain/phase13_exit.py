"""BT22a: the pure L0 evaluator of the Phase 13 exit keys (plan BT22).

One frozen record of MEASURED facts goes in; an ordered tuple of per-key results (PASS, FAIL or
UNKNOWN, each with a reason) and one overall verdict come out, following the ``paper_readiness``
pattern and reusing its ``ReadinessStatus``. The overall verdict is PASS only when EVERY key is
PASS: a fact that was not measured (``None``) makes its key UNKNOWN and UNKNOWN never passes.

The keys, in their fixed order (plan BT22):

* ``paper_non_get_requests`` = 0;
* ``shadow_order_creating_requests`` = 0;
* ``paper_to_account_paths`` = 0;
* ``twin_collisions`` = 0 (``paper_twin.count_twin_collisions``);
* gap_replay goldens green;
* calibration labels present on every paper row;
* readiness computed;
* the void soak absent.

A positive count FAILS. The calibration-label key FAILS on any unlabelled row; with no paper row
at all it is UNKNOWN (nothing was measured to carry a label), never a vacuous PASS.

This module reads no clock, does no I/O and unlocks nothing: a PASS is DATA for the phase
acceptance record, not a permission.
"""

from dataclasses import dataclass
from enum import StrEnum
from typing import Final

from trader_domain.paper_readiness import ReadinessStatus

MAX_COUNT: Final = 10**12


class ExitKey(StrEnum):
    """The Phase 13 exit keys, in their fixed order."""

    PAPER_NON_GET_REQUESTS = "paper_non_get_requests"
    SHADOW_ORDER_CREATING_REQUESTS = "shadow_order_creating_requests"
    PAPER_TO_ACCOUNT_PATHS = "paper_to_account_paths"
    TWIN_COLLISIONS = "twin_collisions"
    GAP_REPLAY_GOLDENS_GREEN = "gap_replay_goldens_green"
    CALIBRATION_LABELS_PRESENT = "calibration_labels_present"
    READINESS_COMPUTED = "readiness_computed"
    VOID_SOAK_ABSENT = "void_soak_absent"


EXIT_KEYS: Final = tuple(ExitKey)


class ExitReason(StrEnum):
    """Why a key has its status."""

    MET = "MET"
    NOT_MET = "NOT_MET"
    NOT_MEASURED = "NOT_MEASURED"
    NO_PAPER_ROWS = "NO_PAPER_ROWS"


_ALLOWED_REASONS: Final = {
    ReadinessStatus.PASS: frozenset({ExitReason.MET}),
    ReadinessStatus.FAIL: frozenset({ExitReason.NOT_MET}),
    ReadinessStatus.UNKNOWN: frozenset({ExitReason.NOT_MEASURED, ExitReason.NO_PAPER_ROWS}),
}

_COUNT_FIELDS: Final = (
    "paper_non_get_requests",
    "shadow_order_creating_requests",
    "paper_to_account_paths",
    "twin_collisions",
    "paper_rows_total",
    "paper_rows_unlabelled",
)
_BOOL_FIELDS: Final = ("gap_replay_goldens_green", "readiness_computed", "void_soak_absent")


def _count(value: object, name: str) -> None:
    if value is None:
        return
    if type(value) is not int or not 0 <= value <= MAX_COUNT:
        raise ValueError(f"{name} must be an int from 0 to {MAX_COUNT}")


def _flag(value: object, name: str) -> None:
    if value is not None and type(value) is not bool:
        raise ValueError(f"{name} must be a bool")


@dataclass(frozen=True, slots=True)
class Phase13ExitFacts:
    """The measured facts. ``None`` means "not measured" and makes the key UNKNOWN."""

    paper_non_get_requests: int | None
    shadow_order_creating_requests: int | None
    paper_to_account_paths: int | None
    twin_collisions: int | None
    gap_replay_goldens_green: bool | None
    readiness_computed: bool | None
    void_soak_absent: bool | None
    paper_rows_total: int | None
    paper_rows_unlabelled: int | None
    """Paper rows without a calibration label; at most ``paper_rows_total``."""

    def __post_init__(self) -> None:
        for name in _COUNT_FIELDS:
            _count(getattr(self, name), name)
        for name in _BOOL_FIELDS:
            _flag(getattr(self, name), name)
        total, unlabelled = self.paper_rows_total, self.paper_rows_unlabelled
        if total is not None and unlabelled is not None and unlabelled > total:
            raise ValueError("paper_rows_unlabelled must not exceed paper_rows_total")


@dataclass(frozen=True, slots=True)
class ExitItemResult:
    """The verdict of one exit key.

    ``key``, ``status`` and ``reason`` are the exact enum members: a raw string such as
    ``"PASS"`` compares equal to its member but is refused, never coerced. The reason must belong
    to the status (a PASS is only MET; an UNKNOWN is never MET).
    """

    key: ExitKey
    status: ReadinessStatus
    reason: ExitReason

    def __post_init__(self) -> None:
        if type(self.key) is not ExitKey:
            raise ValueError("key must be an ExitKey")
        if type(self.status) is not ReadinessStatus:
            raise ValueError("status must be a ReadinessStatus")
        if type(self.reason) is not ExitReason:
            raise ValueError("reason must be an ExitReason")
        allowed = _ALLOWED_REASONS.get(self.status)
        if allowed is None or self.reason not in allowed:
            raise ValueError("an item reason does not belong to its status")


def overall_exit_status(items: tuple[ExitItemResult, ...]) -> ReadinessStatus:
    """PASS only when every key is PASS; else FAIL when any failed; else UNKNOWN."""
    statuses = [result.status for result in items]
    if statuses and all(status is ReadinessStatus.PASS for status in statuses):
        return ReadinessStatus.PASS
    if ReadinessStatus.FAIL in statuses:
        return ReadinessStatus.FAIL
    return ReadinessStatus.UNKNOWN


@dataclass(frozen=True, slots=True)
class Phase13ExitVerdict:
    """Every exit key once, in order, and the overall verdict derived from them.

    A record that omits or reorders a key, holds an item with a raw string or a foreign reason
    (one forged outside its constructor included), or carries an overall verdict other than the
    one its items give cannot be constructed.
    """

    items: tuple[ExitItemResult, ...]
    overall: ReadinessStatus

    def __post_init__(self) -> None:
        if type(self.items) is not tuple or any(
            type(result) is not ExitItemResult for result in self.items
        ):
            raise ValueError("items must be a tuple of ExitItemResult")
        for result in self.items:
            # Revalidate each item, including one forged outside its constructor.
            ExitItemResult.__post_init__(result)
        if tuple(result.key for result in self.items) != EXIT_KEYS:
            raise ValueError("a verdict holds every exit key once, in order")
        if self.overall is not overall_exit_status(self.items):
            raise ValueError("the overall verdict must be the one the items give")


_Outcome = tuple[ReadinessStatus, ExitReason]
_MET: Final[_Outcome] = (ReadinessStatus.PASS, ExitReason.MET)
_NOT_MET: Final[_Outcome] = (ReadinessStatus.FAIL, ExitReason.NOT_MET)
_NOT_MEASURED: Final[_Outcome] = (ReadinessStatus.UNKNOWN, ExitReason.NOT_MEASURED)
_NO_ROWS: Final[_Outcome] = (ReadinessStatus.UNKNOWN, ExitReason.NO_PAPER_ROWS)


def _zero(count: int | None) -> _Outcome:
    if count is None:
        return _NOT_MEASURED
    return _MET if count == 0 else _NOT_MET


def _true(*, flag: bool | None) -> _Outcome:
    if flag is None:
        return _NOT_MEASURED
    return _MET if flag else _NOT_MET


def _labels(facts: Phase13ExitFacts) -> _Outcome:
    total, unlabelled = facts.paper_rows_total, facts.paper_rows_unlabelled
    if unlabelled is not None and unlabelled > 0:
        return _NOT_MET
    if total is None or unlabelled is None:
        return _NOT_MEASURED
    if total == 0:
        return _NO_ROWS
    return _MET


def evaluate_exit(facts: Phase13ExitFacts) -> Phase13ExitVerdict:
    """Judge every Phase 13 exit key on the measured facts; pure, no clock, no I/O.

    Raises:
        TypeError: when ``facts`` is not a ``Phase13ExitFacts``.
    """
    if type(facts) is not Phase13ExitFacts:
        raise TypeError("facts must be a Phase13ExitFacts")
    # Revalidate at the call boundary, including a record forged outside its constructor.
    Phase13ExitFacts.__post_init__(facts)
    outcomes: dict[ExitKey, _Outcome] = {
        ExitKey.PAPER_NON_GET_REQUESTS: _zero(facts.paper_non_get_requests),
        ExitKey.SHADOW_ORDER_CREATING_REQUESTS: _zero(facts.shadow_order_creating_requests),
        ExitKey.PAPER_TO_ACCOUNT_PATHS: _zero(facts.paper_to_account_paths),
        ExitKey.TWIN_COLLISIONS: _zero(facts.twin_collisions),
        ExitKey.GAP_REPLAY_GOLDENS_GREEN: _true(flag=facts.gap_replay_goldens_green),
        ExitKey.CALIBRATION_LABELS_PRESENT: _labels(facts),
        ExitKey.READINESS_COMPUTED: _true(flag=facts.readiness_computed),
        ExitKey.VOID_SOAK_ABSENT: _true(flag=facts.void_soak_absent),
    }
    items = tuple(
        ExitItemResult(key=key, status=outcomes[key][0], reason=outcomes[key][1])
        for key in EXIT_KEYS
    )
    return Phase13ExitVerdict(items=items, overall=overall_exit_status(items))
