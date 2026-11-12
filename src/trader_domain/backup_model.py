"""Pure FN27 store-recovery and snapshot policy; no file or database I/O, no clock, no settings.

PLAN FN27 (.cache/p17-design/PLAN.md, "Store recovery and local snapshots"). Every time is an
argument and every parameter is a ``PROPOSED_*`` constant: ``runtime.backup.interval_h`` is not a
registered setting (absent from config/settings/defaults.export.toml and trader.config.keys), so
nothing here reads a key. The I/O side (src/trader/sys/recovery/store_policy.py, snapshots.py and
the root ``trader-ctl store restore`` wrapper) consumes these decisions and is not written here.

- ``retention_plan``: keep 4 x 6 h, 14 daily, 8 weekly and 5 pre-activation snapshots within a
  50 GiB cap, never the newest of a kind.
- ``snapshot_due``: which kinds are due now (RECENT_6H every interval, DAILY at 00:30 UTC,
  PRE_ACTIVATION for an explicit ACTIVATION or MIGRATION request). The answer of
  ``pre_activation_snapshot_complete`` is the input of release_model's
  ``ReleaseFacts.snapshot_complete`` (FN31 SNAPSHOT_REQUIRED); release_model is consumed, never
  edited.
- ``SnapshotAttempt``: VACUUM INTO, then quick_check, then the COMPLETE marker written last. Only
  that order reaches COMPLETE, so a kill -9 mid-snapshot is never COMPLETE, and only a COMPLETE
  attempt becomes a retention ``Snapshot``.
- ``core_start_action`` and ``market_start_decision``: the S1 quick_check outcome. core.db is
  never touched automatically (a HALTED start); market.db is renamed to
  ``market.db.corrupt-<utc>`` and rebuilt.
- ``checkpoint_action``: TRUNCATE on a graceful stop and at idle once an hour, by the writer only.
- ``restore_precondition``: SW-5, core STOPPED and a COMPLETE snapshot with quick_check ok.
- ``drill_due`` and ``drill_result``: the monthly restore drill.

Open decisions recorded here, not invented:

- WEEKLY: retention keeps 8 weekly snapshots but the PLAN gives no rule for when one is taken, so
  ``snapshot_due`` never reports WEEKLY.
- A drill FAIL is urgent, but notify_model has no drill event: mapping it to the urgent e-mail is
  a recorded Phase 17 obligation (FN12 templates), not done here.
"""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from types import MappingProxyType
from typing import Final

DEFAULT_CAP_BYTES: Final = 50 * 1024**3
KIND_LIMITS: Final = {
    "RECENT_6H": 4,
    "DAILY": 14,
    "WEEKLY": 8,
    "PRE_ACTIVATION": 5,
}
_ID: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}")

# PROPOSED parameters (PLAN FN27); none is a registered setting, the tests pin every value.
PROPOSED_SNAPSHOT_INTERVAL_H: Final = 6  # runtime.backup.interval_h, unregistered
PROPOSED_DAILY_SNAPSHOT_OFFSET_MS: Final = 30 * 60_000  # 00:30 UTC
PROPOSED_MARKET_QUICK_CHECK_BUDGET_MS: Final = 60_000  # market.db quick_check at S1
PROPOSED_IDLE_CHECKPOINT_MS: Final = 3_600_000  # checkpoint(TRUNCATE) at idle, once an hour

_MS_PER_S: Final = 1_000
_MS_PER_HOUR: Final = 3_600_000
_MS_PER_DAY: Final = 86_400_000
# 9999-12-31T23:59:59.999Z, the last instant a datetime can name.
_MAX_UTC_MS: Final = 253_402_300_799_999
_EPOCH: Final = datetime(1970, 1, 1, tzinfo=UTC)
# The one pinned UTC format of a renamed market.db: ISO 8601 basic with milliseconds.
MARKET_CORRUPT_NAME: Final = re.compile(r"market\.db\.corrupt-[0-9]{8}T[0-9]{6}\.[0-9]{3}Z")
_TABLE: Final = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,127}")


class SnapshotKind(StrEnum):
    RECENT_6H = "RECENT_6H"
    DAILY = "DAILY"
    WEEKLY = "WEEKLY"
    PRE_ACTIVATION = "PRE_ACTIVATION"


class StoreDatabase(StrEnum):
    """The two database files; values equal trader.store.constants (pinned by a test)."""

    CORE = "core.db"
    MARKET = "market.db"


def _verified_flag(value: object) -> None:
    if type(value) is not bool:
        raise TypeError("completion and quick_check flags must be native booleans")
    if not value:
        raise ValueError("an unverified snapshot is not retention eligible")


@dataclass(frozen=True, slots=True)
class Snapshot:
    snapshot_id: str
    kind: SnapshotKind
    created_utc_ms: int
    size_bytes: int
    complete: bool
    quick_check_ok: bool

    def __post_init__(self) -> None:
        if type(self.snapshot_id) is not str or _ID.fullmatch(self.snapshot_id) is None:
            raise ValueError("snapshot id must be a bounded identifier")
        if type(self.kind) is not SnapshotKind:
            raise TypeError("a native snapshot kind is required")
        if type(self.created_utc_ms) is not int or self.created_utc_ms < 0:
            raise ValueError("created_utc_ms must be a non-negative native integer")
        if type(self.size_bytes) is not int or self.size_bytes <= 0:
            raise ValueError("size_bytes must be a positive native integer")
        _verified_flag(self.complete)
        _verified_flag(self.quick_check_ok)


@dataclass(frozen=True, slots=True)
class RetentionPlan:
    keep: tuple[Snapshot, ...]
    prune: tuple[Snapshot, ...]
    bytes_kept: int

    def __post_init__(self) -> None:
        if type(self.keep) is not tuple or type(self.prune) is not tuple:
            raise TypeError("retention rows must be tuples")
        if any(type(snapshot) is not Snapshot for snapshot in (*self.keep, *self.prune)):
            raise TypeError("every retention row must be a Snapshot")
        if type(self.bytes_kept) is not int or self.bytes_kept < 0:
            raise ValueError("bytes_kept must be a non-negative native integer")
        if self.bytes_kept != sum(snapshot.size_bytes for snapshot in self.keep):
            raise ValueError("bytes_kept does not match the retained snapshots")
        if {snapshot.snapshot_id for snapshot in self.keep} & {
            snapshot.snapshot_id for snapshot in self.prune
        }:
            raise ValueError("a snapshot cannot be both kept and pruned")


def retention_plan(
    snapshots: Sequence[Snapshot], *, cap_bytes: int = DEFAULT_CAP_BYTES
) -> RetentionPlan:
    """Choose safe deletions, always retaining the newest of every kind within the cap."""
    if type(cap_bytes) is not int or cap_bytes <= 0:
        raise ValueError("cap_bytes must be a positive native integer")
    if any(type(snapshot) is not Snapshot for snapshot in snapshots):
        raise TypeError("every snapshot must be a validated Snapshot")
    if len({snapshot.snapshot_id for snapshot in snapshots}) != len(snapshots):
        raise ValueError("duplicate snapshot id")
    kept: list[Snapshot] = []
    pruned: list[Snapshot] = []
    protected: set[str] = set()
    for kind in SnapshotKind:
        rows = sorted(
            (snapshot for snapshot in snapshots if snapshot.kind is kind),
            key=lambda snapshot: (-snapshot.created_utc_ms, snapshot.snapshot_id),
        )
        if not rows:
            continue
        protected.add(rows[0].snapshot_id)
        kept.extend(rows[: KIND_LIMITS[kind.value]])
        pruned.extend(rows[KIND_LIMITS[kind.value] :])
    total = sum(snapshot.size_bytes for snapshot in kept)
    if total > cap_bytes:
        overflow = sorted(
            kept,
            key=lambda snapshot: (snapshot.created_utc_ms, snapshot.snapshot_id),
        )
        for snapshot in overflow:
            if total <= cap_bytes:
                break
            if snapshot.snapshot_id in protected:
                continue
            kept.remove(snapshot)
            pruned.append(snapshot)
            total -= snapshot.size_bytes
    if total > cap_bytes:
        raise ValueError("newest of a kind exceeds the retention cap")
    kept.sort(
        key=lambda snapshot: (
            snapshot.kind.value,
            -snapshot.created_utc_ms,
            snapshot.snapshot_id,
        )
    )
    pruned.sort(key=lambda snapshot: (snapshot.created_utc_ms, snapshot.snapshot_id))
    return RetentionPlan(tuple(kept), tuple(pruned), total)


# ---------------------------------------------------------------------------------------------
# shared validation
# ---------------------------------------------------------------------------------------------


def _utc_ms(value: object, what: str) -> int:
    if type(value) is not int or not 0 <= value <= _MAX_UTC_MS:
        raise ValueError(f"{what} must be a native integer UTC millisecond up to year 9999")
    return value


def _snapshot_rows(snapshots: Sequence[Snapshot]) -> tuple[Snapshot, ...]:
    if type(snapshots) not in {list, tuple}:
        raise TypeError("snapshots must be a list or tuple of validated Snapshot rows")
    rows = tuple(snapshots)
    if any(type(snapshot) is not Snapshot for snapshot in rows):
        raise TypeError("every snapshot must be a validated Snapshot")
    if len({snapshot.snapshot_id for snapshot in rows}) != len(rows):
        raise ValueError("duplicate snapshot id")
    return rows


def _utc_month(utc_ms: int) -> tuple[int, int]:
    moment = _EPOCH + timedelta(milliseconds=utc_ms)
    return moment.year, moment.month


# ---------------------------------------------------------------------------------------------
# (1) which snapshots are due
# ---------------------------------------------------------------------------------------------


class PreActivationReason(StrEnum):
    """The closed reasons for a pre-activation snapshot (PLAN FN27: before an activation or a
    migration)."""

    ACTIVATION = "ACTIVATION"
    MIGRATION = "MIGRATION"


@dataclass(frozen=True, slots=True)
class PreActivationRequest:
    """One explicit request for a pre-activation snapshot, made at ``requested_utc_ms``."""

    reason: PreActivationReason
    requested_utc_ms: int

    def __post_init__(self) -> None:
        if type(self.reason) is not PreActivationReason:
            raise TypeError("a native pre-activation reason is required")
        _utc_ms(self.requested_utc_ms, "requested_utc_ms")


def daily_slot_utc_ms(now_utc_ms: int) -> int:
    """00:30 UTC of the UTC day that holds ``now_utc_ms``."""
    now = _utc_ms(now_utc_ms, "now_utc_ms")
    return now - now % _MS_PER_DAY + PROPOSED_DAILY_SNAPSHOT_OFFSET_MS


def pre_activation_snapshot_complete(
    snapshots: Sequence[Snapshot], request: PreActivationRequest
) -> bool:
    """True when a COMPLETE pre-activation snapshot newer than ``request`` exists.

    This is the input of release_model's ``ReleaseFacts.snapshot_complete``; False there is
    SNAPSHOT_REQUIRED. Every ``Snapshot`` is COMPLETE with quick_check ok by construction.
    """
    rows = _snapshot_rows(snapshots)
    if type(request) is not PreActivationRequest:
        raise TypeError("a PreActivationRequest is required")
    return any(
        snapshot.kind is SnapshotKind.PRE_ACTIVATION
        and snapshot.created_utc_ms > request.requested_utc_ms
        for snapshot in rows
    )


def _recent_due(rows: tuple[Snapshot, ...], now_utc_ms: int, interval_h: int) -> bool:
    recent = [
        snapshot.created_utc_ms for snapshot in rows if snapshot.kind is SnapshotKind.RECENT_6H
    ]
    if not recent:
        return True
    return now_utc_ms - max(recent) >= interval_h * _MS_PER_HOUR


def _daily_due(rows: tuple[Snapshot, ...], now_utc_ms: int) -> bool:
    slot = daily_slot_utc_ms(now_utc_ms)
    if now_utc_ms < slot:
        return False
    return not any(
        snapshot.kind is SnapshotKind.DAILY and snapshot.created_utc_ms >= slot for snapshot in rows
    )


def snapshot_due(
    snapshots: Sequence[Snapshot],
    *,
    now_utc_ms: int,
    interval_h: int = PROPOSED_SNAPSHOT_INTERVAL_H,
    pre_activation: PreActivationRequest | None = None,
) -> tuple[SnapshotKind, ...]:
    """The snapshot kinds due at ``now_utc_ms``, in SnapshotKind order.

    ``snapshots`` are the COMPLETE snapshots on disk (a ``Snapshot`` cannot be anything else).

    - RECENT_6H: none exists, or at least ``interval_h`` hours passed since the newest one.
    - DAILY: 00:30 UTC of the current UTC day has passed and no DAILY was taken at or after it.
    - PRE_ACTIVATION: only for an explicit ``pre_activation`` request, until a COMPLETE
      pre-activation snapshot newer than the request exists.
    - WEEKLY: never reported. Retention keeps 8 weekly snapshots, but the PLAN gives no due rule
      and none is invented here; the rule is an open decision.

    A ``now_utc_ms`` before any snapshot (or before the request) is a clock step: it is refused,
    never read as "not due".
    """
    rows = _snapshot_rows(snapshots)
    now = _utc_ms(now_utc_ms, "now_utc_ms")
    if type(interval_h) is not int or interval_h <= 0:
        raise ValueError("interval_h must be a positive native integer")
    if pre_activation is not None and type(pre_activation) is not PreActivationRequest:
        raise TypeError("pre_activation must be a PreActivationRequest or None")
    if any(snapshot.created_utc_ms > now for snapshot in rows):
        raise ValueError("now_utc_ms is before the last snapshot; refused, never 'not due'")
    if pre_activation is not None and pre_activation.requested_utc_ms > now:
        raise ValueError("now_utc_ms is before the pre-activation request")
    due: list[SnapshotKind] = []
    if _recent_due(rows, now, interval_h):
        due.append(SnapshotKind.RECENT_6H)
    if _daily_due(rows, now):
        due.append(SnapshotKind.DAILY)
    if pre_activation is not None and not pre_activation_snapshot_complete(rows, pre_activation):
        due.append(SnapshotKind.PRE_ACTIVATION)
    return tuple(due)


# ---------------------------------------------------------------------------------------------
# (2) one snapshot attempt: VACUUM INTO, quick_check, the COMPLETE marker last
# ---------------------------------------------------------------------------------------------


class AttemptStep(StrEnum):
    """The durable steps of a snapshot attempt, as they are written."""

    VACUUM_INTO = "VACUUM_INTO"
    QUICK_CHECK_OK = "QUICK_CHECK_OK"
    QUICK_CHECK_FAILED = "QUICK_CHECK_FAILED"
    COMPLETE_MARKER = "COMPLETE_MARKER"


class AttemptState(StrEnum):
    STARTED = "STARTED"
    COPIED = "COPIED"
    CHECKED = "CHECKED"
    CHECK_FAILED = "CHECK_FAILED"
    COMPLETE = "COMPLETE"


class AttemptRefusal(StrEnum):
    STEP_ORDER = "STEP_ORDER"
    NOT_COMPLETE = "NOT_COMPLETE"


class SnapshotAttemptError(ValueError):
    def __init__(self, code: AttemptRefusal) -> None:
        self.code = code
        super().__init__(code.value)


# The only transitions. COMPLETE needs a passed quick_check of the copy; a failed check is
# terminal and never COMPLETE.
_ATTEMPT_STEPS: Final = MappingProxyType(
    {
        (AttemptState.STARTED, AttemptStep.VACUUM_INTO): AttemptState.COPIED,
        (AttemptState.COPIED, AttemptStep.QUICK_CHECK_OK): AttemptState.CHECKED,
        (AttemptState.COPIED, AttemptStep.QUICK_CHECK_FAILED): AttemptState.CHECK_FAILED,
        (AttemptState.CHECKED, AttemptStep.COMPLETE_MARKER): AttemptState.COMPLETE,
    }
)


def advance_attempt(state: AttemptState, step: AttemptStep) -> AttemptState:
    """One step of an attempt; every step out of order is refused with STEP_ORDER."""
    if type(state) is not AttemptState or type(step) is not AttemptStep:
        raise TypeError("a native attempt state and step are required")
    following = _ATTEMPT_STEPS.get((state, step))
    if following is None:
        raise SnapshotAttemptError(AttemptRefusal.STEP_ORDER)
    return following


def attempt_state(steps: tuple[AttemptStep, ...]) -> AttemptState:
    """Replay the recorded steps from STARTED; an attempt cut off by kill -9 stops short."""
    if type(steps) is not tuple:
        raise TypeError("steps must be a tuple of AttemptStep rows")
    state = AttemptState.STARTED
    for step in steps:
        state = advance_attempt(state, step)
    return state


@dataclass(frozen=True, slots=True)
class SnapshotAttempt:
    """The recorded steps of one snapshot attempt, in the order they were written."""

    snapshot_id: str
    kind: SnapshotKind
    created_utc_ms: int
    steps: tuple[AttemptStep, ...] = ()

    def __post_init__(self) -> None:
        if type(self.snapshot_id) is not str or _ID.fullmatch(self.snapshot_id) is None:
            raise ValueError("snapshot id must be a bounded identifier")
        if type(self.kind) is not SnapshotKind:
            raise TypeError("a native snapshot kind is required")
        if type(self.created_utc_ms) is not int or self.created_utc_ms < 0:
            raise ValueError("created_utc_ms must be a non-negative native integer")
        attempt_state(self.steps)

    @property
    def state(self) -> AttemptState:
        return attempt_state(self.steps)

    @property
    def eligible(self) -> bool:
        """Retention- and restore-eligible only when COMPLETE, after a passed quick_check."""
        return self.state is AttemptState.COMPLETE


def snapshot_from_attempt(attempt: SnapshotAttempt, *, size_bytes: int) -> Snapshot:
    """The retention row of a COMPLETE attempt; the Snapshot validators run unchanged."""
    if type(attempt) is not SnapshotAttempt:
        raise TypeError("a SnapshotAttempt is required")
    state = attempt.state
    if state is not AttemptState.COMPLETE:
        raise SnapshotAttemptError(AttemptRefusal.NOT_COMPLETE)
    return Snapshot(
        attempt.snapshot_id,
        attempt.kind,
        attempt.created_utc_ms,
        size_bytes,
        complete=state is AttemptState.COMPLETE,
        quick_check_ok=AttemptStep.QUICK_CHECK_OK in attempt.steps,
    )


# ---------------------------------------------------------------------------------------------
# (3) the quick_check outcome at S1
# ---------------------------------------------------------------------------------------------


class CheckStatus(StrEnum):
    """The outcome of a SQLite quick_check or integrity_check; anything but OK is not OK."""

    OK = "OK"
    FAILED = "FAILED"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True, slots=True)
class QuickCheckResult:
    database: StoreDatabase
    status: CheckStatus
    elapsed_ms: int

    def __post_init__(self) -> None:
        if type(self.database) is not StoreDatabase:
            raise TypeError("a native StoreDatabase is required")
        if type(self.status) is not CheckStatus:
            raise TypeError("a native CheckStatus is required")
        if type(self.elapsed_ms) is not int or self.elapsed_ms < 0:
            raise ValueError("elapsed_ms must be a non-negative native integer")


class CoreStartAction(StrEnum):
    PROCEED = "PROCEED"
    HALTED = "HALTED"


class MarketStartAction(StrEnum):
    PROCEED = "PROCEED"
    RENAME_AND_REBUILD = "RENAME_AND_REBUILD"


def _result_for(result: QuickCheckResult | None, database: StoreDatabase) -> None:
    if result is None:
        return
    if type(result) is not QuickCheckResult:
        raise TypeError("a QuickCheckResult or None is required")
    if result.database is not database:
        raise ValueError(f"a quick_check result of {database.value} is required")


def core_start_action(result: QuickCheckResult | None) -> CoreStartAction:
    """core.db: PROCEED only on an OK result; failed, unknown or absent is a HALTED start.

    core.db is never touched automatically, whatever the outcome.
    """
    _result_for(result, StoreDatabase.CORE)
    if result is not None and result.status is CheckStatus.OK:
        return CoreStartAction.PROCEED
    return CoreStartAction.HALTED


def market_corrupt_name(now_utc_ms: int) -> str:
    """``market.db.corrupt-<utc>`` in the one pinned format, e.g. 20261112T003000.123Z."""
    now = _utc_ms(now_utc_ms, "now_utc_ms")
    moment = _EPOCH + timedelta(milliseconds=now)
    return f"{StoreDatabase.MARKET.value}.corrupt-{moment:%Y%m%dT%H%M%S}.{now % _MS_PER_S:03d}Z"


@dataclass(frozen=True, slots=True)
class MarketStartDecision:
    action: MarketStartAction
    rename_to: str | None

    def __post_init__(self) -> None:
        if type(self.action) is not MarketStartAction:
            raise TypeError("a native MarketStartAction is required")
        if self.action is MarketStartAction.PROCEED:
            if self.rename_to is not None:
                raise ValueError("PROCEED renames nothing")
            return
        if type(self.rename_to) is not str or MARKET_CORRUPT_NAME.fullmatch(self.rename_to) is None:
            raise ValueError("RENAME_AND_REBUILD needs the pinned market.db.corrupt-<utc> name")


def market_start_decision(
    result: QuickCheckResult | None, *, now_utc_ms: int
) -> MarketStartDecision:
    """market.db: PROCEED only on an OK result within its 60 s budget.

    Failed, unknown, absent or over budget renames market.db to ``market.db.corrupt-<utc>`` and
    rebuilds it; an absent result is never OK.
    """
    _result_for(result, StoreDatabase.MARKET)
    name = market_corrupt_name(now_utc_ms)
    if (
        result is not None
        and result.status is CheckStatus.OK
        and result.elapsed_ms <= PROPOSED_MARKET_QUICK_CHECK_BUDGET_MS
    ):
        return MarketStartDecision(MarketStartAction.PROCEED, None)
    return MarketStartDecision(MarketStartAction.RENAME_AND_REBUILD, name)


# ---------------------------------------------------------------------------------------------
# (4) checkpoints
# ---------------------------------------------------------------------------------------------


class StoreRole(StrEnum):
    """The closed connection roles (SW-1, SW-2): one writer, read-only readers."""

    WRITER = "WRITER"
    READER = "READER"


class CheckpointTrigger(StrEnum):
    GRACEFUL_STOP = "GRACEFUL_STOP"
    IDLE = "IDLE"


class CheckpointAction(StrEnum):
    TRUNCATE = "TRUNCATE"
    NOT_DUE = "NOT_DUE"


class CheckpointRoleError(ValueError):
    """Only the writer role may checkpoint."""


def checkpoint_action(
    *,
    role: StoreRole,
    trigger: CheckpointTrigger,
    now_utc_ms: int,
    last_checkpoint_utc_ms: int | None,
) -> CheckpointAction:
    """checkpoint(TRUNCATE) on a graceful stop, and at idle once at least 1 h passed since the
    last checkpoint (or none is recorded). Any role but the writer is refused; at idle a
    ``now_utc_ms`` before the last checkpoint is a clock step and refused."""
    if type(role) is not StoreRole:
        raise TypeError("a native StoreRole is required")
    if role is not StoreRole.WRITER:
        raise CheckpointRoleError(f"the {role.value} role may not checkpoint")
    if type(trigger) is not CheckpointTrigger:
        raise TypeError("a native CheckpointTrigger is required")
    now = _utc_ms(now_utc_ms, "now_utc_ms")
    last = (
        None
        if last_checkpoint_utc_ms is None
        else _utc_ms(last_checkpoint_utc_ms, "last_checkpoint_utc_ms")
    )
    if trigger is CheckpointTrigger.GRACEFUL_STOP:
        return CheckpointAction.TRUNCATE
    if last is None:
        return CheckpointAction.TRUNCATE
    if last > now:
        raise ValueError("now_utc_ms is before the last checkpoint")
    if now - last >= PROPOSED_IDLE_CHECKPOINT_MS:
        return CheckpointAction.TRUNCATE
    return CheckpointAction.NOT_DUE


# ---------------------------------------------------------------------------------------------
# (5) restore precondition (SW-5)
# ---------------------------------------------------------------------------------------------


class CoreRunState(StrEnum):
    STOPPED = "STOPPED"
    STARTING = "STARTING"
    RUNNING = "RUNNING"
    STOPPING = "STOPPING"
    UNKNOWN = "UNKNOWN"


class RestoreRefusal(StrEnum):
    CORE_NOT_STOPPED = "CORE_NOT_STOPPED"
    SNAPSHOT_NOT_COMPLETE = "SNAPSHOT_NOT_COMPLETE"
    QUICK_CHECK_NOT_OK = "QUICK_CHECK_NOT_OK"


@dataclass(frozen=True, slots=True)
class RestoreDecision:
    allowed: bool
    refusals: tuple[RestoreRefusal, ...]

    def __post_init__(self) -> None:
        if type(self.allowed) is not bool:
            raise TypeError("allowed must be a native bool")
        if type(self.refusals) is not tuple or any(
            type(code) is not RestoreRefusal for code in self.refusals
        ):
            raise TypeError("refusals must be a tuple of RestoreRefusal codes")
        if self.refusals != tuple(code for code in RestoreRefusal if code in self.refusals):
            raise ValueError("refusals must be unique and in RestoreRefusal order")
        if self.allowed == bool(self.refusals):
            raise ValueError("a restore is allowed exactly when nothing refuses it")


def restore_precondition(*, core_state: CoreRunState, attempt: SnapshotAttempt) -> RestoreDecision:
    """SW-5: a restore only while core is STOPPED, from a COMPLETE snapshot with quick_check ok.

    Every refusal is reported. STARTING, RUNNING, STOPPING and UNKNOWN are all "not stopped".
    """
    if type(core_state) is not CoreRunState:
        raise TypeError("a native CoreRunState is required")
    if type(attempt) is not SnapshotAttempt:
        raise TypeError("a SnapshotAttempt is required")
    refusals: list[RestoreRefusal] = []
    if core_state is not CoreRunState.STOPPED:
        refusals.append(RestoreRefusal.CORE_NOT_STOPPED)
    if attempt.state is not AttemptState.COMPLETE:
        refusals.append(RestoreRefusal.SNAPSHOT_NOT_COMPLETE)
    if AttemptStep.QUICK_CHECK_OK not in attempt.steps:
        refusals.append(RestoreRefusal.QUICK_CHECK_NOT_OK)
    return RestoreDecision(allowed=not refusals, refusals=tuple(refusals))


# ---------------------------------------------------------------------------------------------
# (6) the monthly restore drill
# ---------------------------------------------------------------------------------------------


class DrillVerdict(StrEnum):
    PASS = "PASS"  # noqa: S105 - a verdict name, not a secret
    FAIL = "FAIL"


class DrillFailure(StrEnum):
    INTEGRITY_NOT_OK = "INTEGRITY_NOT_OK"
    SCHEMA_MISMATCH = "SCHEMA_MISMATCH"
    ROW_COUNTS_INVALID = "ROW_COUNTS_INVALID"


@dataclass(frozen=True, slots=True)
class DrillResult:
    """PASS only with no failure; FAIL is urgent (its e-mail mapping is a Phase 17 obligation)."""

    verdict: DrillVerdict
    urgent: bool
    failures: tuple[DrillFailure, ...]

    def __post_init__(self) -> None:
        if type(self.verdict) is not DrillVerdict:
            raise TypeError("a native DrillVerdict is required")
        if type(self.urgent) is not bool:
            raise TypeError("urgent must be a native bool")
        if type(self.failures) is not tuple or any(
            type(code) is not DrillFailure for code in self.failures
        ):
            raise TypeError("failures must be a tuple of DrillFailure codes")
        if self.failures != tuple(code for code in DrillFailure if code in self.failures):
            raise ValueError("failures must be unique and in DrillFailure order")
        if (self.verdict is DrillVerdict.PASS) == bool(self.failures):
            raise ValueError("PASS exactly when nothing failed")
        if self.urgent != (self.verdict is DrillVerdict.FAIL):
            raise ValueError("a FAIL is urgent and a PASS is not")


def drill_due(*, last_drill_utc_ms: int | None, now_utc_ms: int) -> bool:
    """Due once per UTC calendar month: no drill ran yet in the month that holds ``now_utc_ms``.

    ``last_drill_utc_ms`` is the last drill that ran, PASS or FAIL: a FAIL is answered by its
    urgent notice, not by a second automatic drill in the same month. A ``now_utc_ms`` before the
    last drill is a clock step and refused.
    """
    now = _utc_ms(now_utc_ms, "now_utc_ms")
    if last_drill_utc_ms is None:
        return True
    last = _utc_ms(last_drill_utc_ms, "last_drill_utc_ms")
    if last > now:
        raise ValueError("now_utc_ms is before the last drill")
    return _utc_month(last) != _utc_month(now)


def _row_counts_valid(row_counts: object) -> bool:
    if not isinstance(row_counts, Mapping) or not row_counts:
        return False
    return all(
        type(table) is str
        and _TABLE.fullmatch(table) is not None
        and type(count) is int
        and count >= 0
        for table, count in row_counts.items()
    )


def drill_result(
    *,
    integrity_check: CheckStatus | None,
    schema_version: int | None,
    expected_schema_version: int,
    row_counts: Mapping[str, int] | None,
) -> DrillResult:
    """PASS only when integrity_check is OK, the schema equals the expected version and every
    row count is a non-negative native integer.

    Absent observations fail. An empty census counted no table, so it is not a row count.
    """
    if type(expected_schema_version) is not int or expected_schema_version < 0:
        raise ValueError("expected_schema_version must be a non-negative native integer")
    failures: list[DrillFailure] = []
    if integrity_check is not CheckStatus.OK:
        failures.append(DrillFailure.INTEGRITY_NOT_OK)
    if type(schema_version) is not int or schema_version != expected_schema_version:
        failures.append(DrillFailure.SCHEMA_MISMATCH)
    if not _row_counts_valid(row_counts):
        failures.append(DrillFailure.ROW_COUNTS_INVALID)
    verdict = DrillVerdict.FAIL if failures else DrillVerdict.PASS
    return DrillResult(
        verdict=verdict, urgent=verdict is DrillVerdict.FAIL, failures=tuple(failures)
    )
