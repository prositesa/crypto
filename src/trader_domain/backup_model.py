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
  attempt becomes a retention ``Snapshot``. DAILY also requires the integrity/schema/row-count
  check before COMPLETE (FN27-f skeptic correction).
- ``core_start_action`` and ``market_start_decision``: the S1 quick_check outcome. core.db is
  never touched automatically (a HALTED start); market.db is renamed to
  ``market.db.corrupt-<utc>`` and rebuilt.
- ``checkpoint_action``: TRUNCATE on a graceful stop, by the writer only; idle remains disabled
  until router WAL-growth measurements justify a separate change.
- ``restore_precondition``: SW-5, core STOPPED and a COMPLETE snapshot with quick_check ok.
- ``daily_snapshot_check``: integrity, schema and row-count validation within the daily snapshot
  job, before COMPLETE; there is no separate monthly job.
- Snapshot files: ``snapshot/<kind dir>/core-<kind dir>-<YYYYMMDDTHHMMSS.mmmZ>.db`` (the UTC
  form of ``market_corrupt_name``) and its COMPLETE marker ``<name>.complete`` in strict
  canonical JSON (``encode_marker`` and ``decode_marker``); ``snapshot_census`` classifies a
  directory listing given as DATA, and ``prune_paths`` deletes the marker first. This binds the
  naming debt that FN32's ``snapshot/daily/<name>`` entry records (claude/p20-lane
  src/trader_domain/restore_plan.py, read only, never imported).

Open decisions recorded here, not invented:

- WEEKLY: retention keeps 8 weekly snapshots but the PLAN gives no rule for when one is taken, so
  ``snapshot_due`` never reports WEEKLY.
- A daily snapshot check FAIL is urgent; the runtime outbox maps it to the existing safe-box
  mail boundary. Router time for the full daily check must be measured before activation.

Readings recorded here:

- Only core.db is snapshotted: market.db is renamed and rebuilt at S1, and FN32 restores exactly
  one daily snapshot entry, so a ``market-*`` name in a kind directory is foreign.
- A marker cut by kill -9 while it is written and a damaged marker look the same: both are
  MARKER_INVALID, never COMPLETE, and the census keeps the marker and its file for the operator.
- FN32 restore stages its database outside the snapshot directories until checks recreate a
  COMPLETE marker; an unmarked restored database must not enter this census as a snapshot.
- The one snapshot owner runs census/pruning only with no attempt in flight. Refused files and
  their held bytes must be reported by that owner; they are never an automatic delete list.
"""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from types import MappingProxyType
from typing import Final

from trader_domain.canonical_json import CanonicalJsonError, canonical_bytes, loads_strict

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

    This timestamp-only DATA predicate does not associate a snapshot job with an activation
    identity. The runtime must bind the completed job to the current request; an old snapshot
    with a later wall timestamp is not evidence that the current request's job completed.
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

    Backwards wall time is not a refusal: each ordinary schedule uses its stored timestamps
    unchanged. A request whose wall timestamp is still ahead is not due yet; no after-request
    completion is inferred and no timestamp is restamped to manufacture that proof.
    """
    rows = _snapshot_rows(snapshots)
    now = _utc_ms(now_utc_ms, "now_utc_ms")
    if type(interval_h) is not int or interval_h <= 0:
        raise ValueError("interval_h must be a positive native integer")
    if pre_activation is not None and type(pre_activation) is not PreActivationRequest:
        raise TypeError("pre_activation must be a PreActivationRequest or None")
    due: list[SnapshotKind] = []
    if _recent_due(rows, now, interval_h):
        due.append(SnapshotKind.RECENT_6H)
    if _daily_due(rows, now):
        due.append(SnapshotKind.DAILY)
    if (
        pre_activation is not None
        and now >= pre_activation.requested_utc_ms
        and not pre_activation_snapshot_complete(rows, pre_activation)
    ):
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
    DAILY_CHECK_OK = "DAILY_CHECK_OK"
    DAILY_CHECK_FAILED = "DAILY_CHECK_FAILED"
    COMPLETE_MARKER = "COMPLETE_MARKER"


class AttemptState(StrEnum):
    STARTED = "STARTED"
    COPIED = "COPIED"
    CHECKED = "CHECKED"
    DAILY_CHECKED = "DAILY_CHECKED"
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


_DAILY_ATTEMPT_STEPS: Final = MappingProxyType(
    {
        (AttemptState.STARTED, AttemptStep.VACUUM_INTO): AttemptState.COPIED,
        (AttemptState.COPIED, AttemptStep.QUICK_CHECK_OK): AttemptState.CHECKED,
        (AttemptState.COPIED, AttemptStep.QUICK_CHECK_FAILED): AttemptState.CHECK_FAILED,
        (AttemptState.CHECKED, AttemptStep.DAILY_CHECK_OK): AttemptState.DAILY_CHECKED,
        (AttemptState.CHECKED, AttemptStep.DAILY_CHECK_FAILED): AttemptState.CHECK_FAILED,
        (AttemptState.DAILY_CHECKED, AttemptStep.COMPLETE_MARKER): AttemptState.COMPLETE,
    }
)


def advance_attempt(state: AttemptState, step: AttemptStep, *, kind: SnapshotKind) -> AttemptState:
    """Every copy needs quick_check; DAILY also needs its full check before COMPLETE."""
    if type(state) is not AttemptState or type(step) is not AttemptStep:
        raise TypeError("a native attempt state and step are required")
    if type(kind) is not SnapshotKind:
        raise TypeError("a native snapshot kind is required")
    transitions = _DAILY_ATTEMPT_STEPS if kind is SnapshotKind.DAILY else _ATTEMPT_STEPS
    following = transitions.get((state, step))
    if following is None:
        raise SnapshotAttemptError(AttemptRefusal.STEP_ORDER)
    return following


def attempt_state(steps: tuple[AttemptStep, ...], *, kind: SnapshotKind) -> AttemptState:
    """Replay the recorded steps from STARTED; an attempt cut off by kill -9 stops short."""
    if type(steps) is not tuple:
        raise TypeError("steps must be a tuple of AttemptStep rows")
    if type(kind) is not SnapshotKind:
        raise TypeError("a native snapshot kind is required")
    state = AttemptState.STARTED
    for step in steps:
        state = advance_attempt(state, step, kind=kind)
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
        attempt_state(self.steps, kind=self.kind)

    @property
    def state(self) -> AttemptState:
        return attempt_state(self.steps, kind=self.kind)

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
    """TRUNCATE on graceful stop only; idle has no measured router WAL-growth justification.

    Any role but the writer is refused. Times remain validated for the existing caller contract.
    """
    if type(role) is not StoreRole:
        raise TypeError("a native StoreRole is required")
    if role is not StoreRole.WRITER:
        raise CheckpointRoleError(f"the {role.value} role may not checkpoint")
    if type(trigger) is not CheckpointTrigger:
        raise TypeError("a native CheckpointTrigger is required")
    _utc_ms(now_utc_ms, "now_utc_ms")
    if last_checkpoint_utc_ms is not None:
        _utc_ms(last_checkpoint_utc_ms, "last_checkpoint_utc_ms")
    if trigger is CheckpointTrigger.GRACEFUL_STOP:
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
# (6) validation inside the daily snapshot job (no monthly job)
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


def daily_snapshot_check(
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


@dataclass(frozen=True, slots=True)
class DailySnapshotCheck:
    """The daily copy's observed checks, before its COMPLETE marker is published.

    Quick-check remains required on every copy. Only DAILY runs this extra validation;
    the full integrity check's router cost is measured before enabling the daily job.
    """

    integrity_check: CheckStatus
    schema_version: int
    expected_schema_version: int
    row_counts: Mapping[str, int]

    def __post_init__(self) -> None:
        result = daily_snapshot_check(
            integrity_check=self.integrity_check,
            schema_version=self.schema_version,
            expected_schema_version=self.expected_schema_version,
            row_counts=self.row_counts,
        )
        if result.verdict is not DrillVerdict.PASS:
            raise ValueError("daily snapshot checks must pass before COMPLETE")
        object.__setattr__(self, "row_counts", MappingProxyType(dict(self.row_counts)))

    def as_record(self) -> dict[str, object]:
        return {
            "integrity_check": self.integrity_check.value,
            "schema_version": self.schema_version,
            "expected_schema_version": self.expected_schema_version,
            "row_counts": dict(self.row_counts),
        }


def _daily_check_from(value: object) -> DailySnapshotCheck | None:
    if value is None:
        return None
    if type(value) is not dict or set(value) != {
        "integrity_check",
        "schema_version",
        "expected_schema_version",
        "row_counts",
    }:
        raise ValueError("daily_check must have the closed check fields")
    return DailySnapshotCheck(
        integrity_check=CheckStatus(value["integrity_check"]),
        schema_version=value["schema_version"],
        expected_schema_version=value["expected_schema_version"],
        row_counts=value["row_counts"],
    )


# ---------------------------------------------------------------------------------------------
# (7) snapshot files: names, the COMPLETE marker and the directory census
# ---------------------------------------------------------------------------------------------

# FN32 names the daily snapshot of a backup snapshot/daily/<name>: the root and the kind
# directories keep that layout, and every path below starts at that root.
SNAPSHOT_ROOT: Final = "snapshot"
KIND_DIRECTORIES: Final = MappingProxyType(
    {
        SnapshotKind.RECENT_6H: "recent_6h",
        SnapshotKind.DAILY: "daily",
        SnapshotKind.WEEKLY: "weekly",
        SnapshotKind.PRE_ACTIVATION: "pre_activation",
    }
)
_DIRECTORY_KINDS: Final = MappingProxyType(
    {directory: kind for kind, directory in KIND_DIRECTORIES.items()}
)
# VACUUM main INTO copies core.db; market.db is rebuilt at S1 and never snapshotted.
SNAPSHOT_DATABASE: Final = StoreDatabase.CORE
# A snapshot name is its snapshot id, so the id bound of _ID bounds the name.
SNAPSHOT_NAME_MAX: Final = 128
_SNAPSHOT_NAME: Final = re.compile(
    r"core-(?P<kind>recent_6h|daily|weekly|pre_activation)-"
    r"(?P<year>[0-9]{4})(?P<month>[0-9]{2})(?P<day>[0-9]{2})"
    r"T(?P<hour>[0-9]{2})(?P<minute>[0-9]{2})(?P<second>[0-9]{2})"
    r"\.(?P<milli>[0-9]{3})Z\.db"
)
MARKER_SUFFIX: Final = ".complete"
MARKER_FORMAT: Final = "trader-snapshot-complete-v2"
# Bounded metadata read, including the daily table-count census.
MARKER_MAX_BYTES: Final = 65_536
_MARKER_KEYS: Final = frozenset(
    {
        "format",
        "name",
        "kind",
        "created_utc_ms",
        "size_bytes",
        "sha256",
        "quick_check",
        "daily_check",
    }
)
_SHA256_HEX: Final = re.compile(r"[0-9a-f]{64}")


class SnapshotNameError(ValueError):
    """A name that is not a snapshot file name of the expected kind."""


class SnapshotMarkerError(ValueError):
    """Bytes that are not one canonical COMPLETE marker."""


def _sha256_hex(value: object, what: str) -> None:
    if type(value) is not str or _SHA256_HEX.fullmatch(value) is None:
        raise ValueError(f"{what} must be 64 lower-case hex digits")


def _basic_utc(utc_ms: int) -> str:
    """The pinned ISO 8601 basic UTC form with milliseconds of ``market_corrupt_name``."""
    moment = _EPOCH + timedelta(milliseconds=utc_ms)
    return f"{moment:%Y%m%dT%H%M%S}.{utc_ms % _MS_PER_S:03d}Z"


def snapshot_name(kind: SnapshotKind, created_utc_ms: int) -> str:
    """``core-<kind dir>-<utc>.db``, e.g. core-daily-20261112T003000.123Z.db.

    The name carries its kind because it is the snapshot id: RECENT_6H and DAILY are both due at
    00:30 with none yet, and two snapshots of one millisecond must not share an id, which
    ``retention_plan`` refuses.
    """
    if type(kind) is not SnapshotKind:
        raise TypeError("a native snapshot kind is required")
    created = _utc_ms(created_utc_ms, "created_utc_ms")
    return f"core-{KIND_DIRECTORIES[kind]}-{_basic_utc(created)}.db"


def _parse_snapshot_name(name: object) -> tuple[SnapshotKind, int]:
    if type(name) is not str:
        raise TypeError("a snapshot name must be native text")
    if len(name) > SNAPSHOT_NAME_MAX:
        raise SnapshotNameError("over-long snapshot name")
    match = _SNAPSHOT_NAME.fullmatch(name)
    if match is None:
        raise SnapshotNameError("not a snapshot file name")
    try:
        moment = datetime(
            int(match["year"]),
            int(match["month"]),
            int(match["day"]),
            int(match["hour"]),
            int(match["minute"]),
            int(match["second"]),
            tzinfo=UTC,
        )
    except ValueError:
        raise SnapshotNameError("the snapshot name is not a UTC instant") from None
    created = (moment - _EPOCH) // timedelta(milliseconds=1) + int(match["milli"])
    if created < 0:
        raise SnapshotNameError("the snapshot name is before 1970")
    return _DIRECTORY_KINDS[match["kind"]], created


def parse_snapshot_name(name: str, *, kind: SnapshotKind) -> int:
    """The created_utc_ms of a snapshot file name of ``kind``; anything else is refused.

    A name of another kind (a file in the wrong kind directory), a leap second or another
    instant that does not exist, a non-ASCII digit, a time before 1970 and an over-long name
    raise ``SnapshotNameError``.
    """
    if type(kind) is not SnapshotKind:
        raise TypeError("a native snapshot kind is required")
    named, created = _parse_snapshot_name(name)
    if named is not kind:
        raise SnapshotNameError("a snapshot name of another kind (a wrong kind directory)")
    return created


def _entry_path(directory: str, name: str) -> str:
    return f"{SNAPSHOT_ROOT}/{directory}/{name}"


def snapshot_path(kind: SnapshotKind, created_utc_ms: int) -> str:
    """``snapshot/<kind dir>/<name>``; for DAILY it is FN32's ``snapshot/daily/<name>`` entry."""
    name = snapshot_name(kind, created_utc_ms)
    return _entry_path(KIND_DIRECTORIES[kind], name)


def marker_name(name: str) -> str:
    """The COMPLETE marker of the snapshot file ``name``: ``<name>.complete`` beside it."""
    _parse_snapshot_name(name)
    return name + MARKER_SUFFIX


@dataclass(frozen=True, slots=True)
class SnapshotMarker:
    """The COMPLETE marker of one snapshot file, written last (after VACUUM INTO and a passed
    quick_check of the copy). It binds the file's name, and through it the kind and the created
    time, the file's byte size and its SHA-256. DAILY additionally binds its passed full checks;
    the other kinds require quick_check only (FN27-f skeptic correction)."""

    name: str
    kind: SnapshotKind
    created_utc_ms: int
    size_bytes: int
    sha256: str
    quick_check: CheckStatus
    daily_check: DailySnapshotCheck | None = None

    def __post_init__(self) -> None:
        if type(self.kind) is not SnapshotKind:
            raise TypeError("a native snapshot kind is required")
        created = _utc_ms(self.created_utc_ms, "created_utc_ms")
        if parse_snapshot_name(self.name, kind=self.kind) != created:
            raise ValueError("the marker name does not name its created time")
        if type(self.size_bytes) is not int or not 0 < self.size_bytes <= 2**63 - 1:
            raise ValueError("size_bytes must be a positive native integer")
        _sha256_hex(self.sha256, "sha256")
        if self.quick_check is not CheckStatus.OK:
            raise ValueError("a COMPLETE marker needs a passed quick_check")
        if self.kind is SnapshotKind.DAILY:
            if type(self.daily_check) is not DailySnapshotCheck:
                raise ValueError(
                    "a DAILY marker needs passed integrity, schema and row-count checks"
                )
        elif self.daily_check is not None:
            raise ValueError("the full snapshot check is daily only")


def encode_marker(marker: SnapshotMarker) -> bytes:
    """The canonical JSON bytes of ``marker`` (trader_domain.canonical_json)."""
    if type(marker) is not SnapshotMarker:
        raise TypeError("a SnapshotMarker is required")
    data = canonical_bytes(
        {
            "format": MARKER_FORMAT,
            "name": marker.name,
            "kind": marker.kind.value,
            "created_utc_ms": marker.created_utc_ms,
            "size_bytes": marker.size_bytes,
            "sha256": marker.sha256,
            "quick_check": marker.quick_check.value,
            "daily_check": None if marker.daily_check is None else marker.daily_check.as_record(),
        }
    )
    if len(data) > MARKER_MAX_BYTES:
        raise SnapshotMarkerError("over-long marker")
    return data


def _marker_from(value: object) -> SnapshotMarker:
    if type(value) is not dict or set(value) != _MARKER_KEYS:
        raise SnapshotMarkerError("the marker is not one object with the closed keys")
    if value["format"] != MARKER_FORMAT:
        raise SnapshotMarkerError("unknown marker format")
    try:
        return SnapshotMarker(
            name=value["name"],
            kind=SnapshotKind(value["kind"]),
            created_utc_ms=value["created_utc_ms"],
            size_bytes=value["size_bytes"],
            sha256=value["sha256"],
            quick_check=CheckStatus(value["quick_check"]),
            daily_check=_daily_check_from(value["daily_check"]),
        )
    except (TypeError, ValueError) as error:
        raise SnapshotMarkerError(f"invalid marker fields: {error}") from None


def decode_marker(data: bytes) -> SnapshotMarker:
    """The marker of ``data``, or ``SnapshotMarkerError``.

    Only the exact canonical bytes of one valid marker are accepted: a cut write (any strict
    prefix), white space, another key order, a missing or extra key, another format, a failed
    or unknown quick_check, a name that does not name the kind and the created time, and more
    than ``MARKER_MAX_BYTES`` bytes are refused.
    """
    if type(data) is not bytes:
        raise TypeError("marker contents must be native bytes")
    if len(data) > MARKER_MAX_BYTES:
        raise SnapshotMarkerError("over-long marker")
    try:
        value = loads_strict(data)
    except CanonicalJsonError:
        raise SnapshotMarkerError("the marker is not strict JSON") from None
    marker = _marker_from(value)
    if encode_marker(marker) != data:
        raise SnapshotMarkerError("the marker bytes are not canonical")
    return marker


def _entry_name(name: object, what: str) -> str:
    if type(name) is not str:
        raise TypeError(f"{what} must be native text")
    if name in {"", ".", ".."} or "/" in name or "\x00" in name:
        raise ValueError(f"{what} must be one directory entry name")
    return name


def _entry_map(value: object, what: str) -> dict[object, object]:
    if not isinstance(value, Mapping):
        raise TypeError(f"{what} must be a mapping of entry names")
    return dict(value)


@dataclass(frozen=True, slots=True)
class ListedFile:
    """One file of a kind directory as the I/O side observed it: its byte size and SHA-256."""

    size_bytes: int
    sha256: str

    def __post_init__(self) -> None:
        if type(self.size_bytes) is not int or not 0 <= self.size_bytes <= 2**63 - 1:
            raise ValueError("size_bytes must be a non-negative native integer")
        _sha256_hex(self.sha256, "sha256")


@dataclass(frozen=True, slots=True)
class DirectoryListing:
    """Every entry of one directory under ``snapshot/``, as DATA.

    Classify names and filesystem metadata before opening anything. Only owned regular snapshot
    files and markers need ``files``/``markers`` content observations. All other entries,
    including foreign directories and protected-looking names, go in ``foreign`` by name only:
    they need no content read, size or digest. Marker reads are bounded by MARKER_MAX_BYTES + 1.
    The content mappings are copied and read-only.
    """

    files: Mapping[str, ListedFile]
    markers: Mapping[str, bytes]
    foreign: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        files = _entry_map(self.files, "files")
        markers = _entry_map(self.markers, "markers")
        _tuple_of(self.foreign, str, "foreign entry")
        for foreign_name in self.foreign:
            _entry_name(foreign_name, "a foreign entry name")
        if len(set(self.foreign)) != len(self.foreign) or set(self.foreign) & (
            files.keys() | markers
        ):
            raise ValueError("a foreign entry is listed exactly once and has no content row")
        for name, facts in files.items():
            if _entry_name(name, "a file name").endswith(MARKER_SUFFIX):
                raise ValueError("a marker is listed with its bytes, not as a file")
            if type(facts) is not ListedFile:
                raise TypeError("every file needs its ListedFile size and digest")
        for name, data in markers.items():
            if not _entry_name(name, "a marker name").endswith(MARKER_SUFFIX):
                raise ValueError("only a marker is listed with its bytes")
            if type(data) is not bytes:
                raise TypeError("marker contents must be native bytes")
        object.__setattr__(self, "files", MappingProxyType(files))
        object.__setattr__(self, "markers", MappingProxyType(markers))


class CensusRefusal(StrEnum):
    """A marker that completes nothing: never COMPLETE, and neither file is deleted."""

    MARKER_ORPHAN = "MARKER_ORPHAN"
    MARKER_INVALID = "MARKER_INVALID"
    MARKER_MISMATCH = "MARKER_MISMATCH"


@dataclass(frozen=True, slots=True)
class CensusRefusalRow:
    """A refused marker and the snapshot file it holds (none for an orphan)."""

    marker_path: str
    snapshot_path: str | None
    code: CensusRefusal

    def __post_init__(self) -> None:
        if type(self.code) is not CensusRefusal:
            raise TypeError("a native CensusRefusal is required")
        if type(self.marker_path) is not str or not self.marker_path.endswith(MARKER_SUFFIX):
            raise ValueError("marker_path must name a COMPLETE marker")
        if self.code is CensusRefusal.MARKER_ORPHAN:
            if self.snapshot_path is not None:
                raise ValueError("an orphan marker holds no snapshot file")
        elif (
            type(self.snapshot_path) is not str
            or self.snapshot_path + MARKER_SUFFIX != self.marker_path
        ):
            raise ValueError("a refused marker holds exactly its own snapshot file")


def _tuple_of(rows: object, row_type: type, what: str) -> None:
    if type(rows) is not tuple:
        raise TypeError(f"{what} rows must be a tuple")
    if any(type(row) is not row_type for row in rows):
        raise TypeError(f"every {what} row must be a {row_type.__name__}")


@dataclass(frozen=True, slots=True)
class SnapshotCensus:
    """The closed census of the snapshot directories; every listed path is in one class.

    Run only under the one snapshot owner's serialized lifecycle, with no attempt in flight.
    No lock is held across file/database I/O.

    - ``complete``: COMPLETE snapshots as retention ``Snapshot`` rows (the id is the name).
    - ``incomplete``: snapshot files without a marker, the leftovers of killed attempts: the
      only paths the census lets the I/O side delete.
    - ``refused``: markers that complete nothing; the marker and its file are kept and reported.
    - ``foreign``: every other name, and every unknown directory as ``snapshot/<dir>/``: never
      deleted, reported.
    """

    complete: tuple[Snapshot, ...]
    incomplete: tuple[str, ...]
    refused: tuple[CensusRefusalRow, ...]
    foreign: tuple[str, ...]

    def __post_init__(self) -> None:
        _tuple_of(self.complete, Snapshot, "complete")
        _tuple_of(self.incomplete, str, "incomplete")
        _tuple_of(self.refused, CensusRefusalRow, "refused")
        _tuple_of(self.foreign, str, "foreign")
        if len({row.snapshot_id for row in self.complete}) != len(self.complete):
            raise ValueError("duplicate snapshot id")
        held = [
            path
            for row in self.refused
            for path in (row.marker_path, row.snapshot_path)
            if path is not None
        ]
        completed = [path for row in self.complete for path in prune_paths(row)]
        for path in self.incomplete:
            parts = path.split("/")
            if (
                len(parts) != 3  # noqa: PLR2004 - snapshot/<kind directory>/<file name>
                or parts[0] != SNAPSHOT_ROOT
                or parts[1] not in _DIRECTORY_KINDS
            ):
                raise ValueError("an incomplete path must name a snapshot in its kind directory")
            parse_snapshot_name(parts[2], kind=_DIRECTORY_KINDS[parts[1]])
        paths = [*completed, *self.incomplete, *held, *self.foreign]
        if len(set(paths)) != len(paths):
            raise ValueError("every path belongs to exactly one census class")


class _FileVerdict(StrEnum):
    COMPLETE = "COMPLETE"
    INCOMPLETE = "INCOMPLETE"
    MARKER_INVALID = "MARKER_INVALID"
    MARKER_MISMATCH = "MARKER_MISMATCH"


@dataclass(slots=True)
class _Tally:
    complete: list[Snapshot] = field(default_factory=list)
    incomplete: list[str] = field(default_factory=list)
    refused: list[CensusRefusalRow] = field(default_factory=list)
    foreign: list[str] = field(default_factory=list)


def _created_in(name: str, kind: SnapshotKind) -> int | None:
    """The created time of a snapshot name of ``kind``, or None for any other name."""
    try:
        return parse_snapshot_name(name, kind=kind)
    except SnapshotNameError:
        return None


class SnapshotEntryKind(StrEnum):
    SNAPSHOT = "SNAPSHOT"
    MARKER = "MARKER"
    FOREIGN = "FOREIGN"


def classify_snapshot_entry(name: str, *, kind: SnapshotKind) -> SnapshotEntryKind:
    """Classify an entry name before I/O; callers still require an owned regular file.

    A directory, symlink or other foreign filesystem object stays metadata-only regardless of
    its name. No classification grants ownership or permission to open/delete an object.
    """
    _entry_name(name, "an entry name")
    if type(kind) is not SnapshotKind:
        raise TypeError("a native snapshot kind is required")
    if _created_in(name, kind) is not None:
        return SnapshotEntryKind.SNAPSHOT
    if (
        name.endswith(MARKER_SUFFIX)
        and _created_in(name.removesuffix(MARKER_SUFFIX), kind) is not None
    ):
        return SnapshotEntryKind.MARKER
    return SnapshotEntryKind.FOREIGN


def _file_verdict(
    data: bytes | None, name: str, kind: SnapshotKind, facts: ListedFile
) -> _FileVerdict:
    """A snapshot file is COMPLETE only beside a marker that binds its name, kind, size and
    digest; the marker's quick_check is OK by construction."""
    if data is None:
        return _FileVerdict.INCOMPLETE
    try:
        marker = decode_marker(data)
    except SnapshotMarkerError:
        return _FileVerdict.MARKER_INVALID
    observed = (marker.name, marker.kind, marker.size_bytes, marker.sha256)
    expected = (name, kind, facts.size_bytes, facts.sha256)
    if observed != expected:
        return _FileVerdict.MARKER_MISMATCH
    return _FileVerdict.COMPLETE


def _census_files(
    directory: str, kind: SnapshotKind, entries: DirectoryListing, tally: _Tally
) -> None:
    for name in sorted(entries.files):
        path = _entry_path(directory, name)
        created = _created_in(name, kind)
        if created is None:
            tally.foreign.append(path)
            continue
        facts = entries.files[name]
        verdict = _file_verdict(entries.markers.get(name + MARKER_SUFFIX), name, kind, facts)
        if verdict is _FileVerdict.COMPLETE:
            tally.complete.append(
                Snapshot(name, kind, created, facts.size_bytes, complete=True, quick_check_ok=True)
            )
        elif verdict is _FileVerdict.INCOMPLETE:
            tally.incomplete.append(path)
        else:
            code = CensusRefusal(verdict.value)
            tally.refused.append(CensusRefusalRow(path + MARKER_SUFFIX, path, code))


def _census_markers(
    directory: str, kind: SnapshotKind, entries: DirectoryListing, tally: _Tally
) -> None:
    for marker in sorted(entries.markers):
        marker_path = _entry_path(directory, marker)
        stem = marker.removesuffix(MARKER_SUFFIX)
        if _created_in(stem, kind) is None:
            tally.foreign.append(marker_path)
        elif stem not in entries.files:
            orphan = CensusRefusalRow(marker_path, None, CensusRefusal.MARKER_ORPHAN)
            tally.refused.append(orphan)


def _listing_rows(listing: object) -> dict[str, DirectoryListing | None]:
    if not isinstance(listing, Mapping):
        raise TypeError("the listing must map directory names to DirectoryListing rows")
    rows = dict(listing)
    for directory, entries in rows.items():
        _entry_name(directory, "a directory name")
        if entries is None and directory not in _DIRECTORY_KINDS:
            continue
        if type(entries) is not DirectoryListing:
            raise TypeError("every directory needs a DirectoryListing")
    return rows


def snapshot_census(
    listing: Mapping[str, DirectoryListing | None], *, foreign_root: tuple[str, ...] = ()
) -> SnapshotCensus:
    """Classify every entry under ``snapshot/``; ``listing`` maps each directory name to DATA.

    The one owner serializes census/pruning against snapshot attempts; no attempt is in flight.
    In a kind directory a snapshot file of that kind is COMPLETE only beside its marker, and
    that marker decodes to the same name, kind, size and SHA-256 with quick_check OK; without
    a marker it is INCOMPLETE (a killed attempt, deletable). A marker that is cut, damaged or
    of another file is refused (MARKER_INVALID or MARKER_MISMATCH) and holds its file; a marker
    without its file is MARKER_ORPHAN. Every other name, a snapshot name of another kind (a
    wrong kind directory) included, is foreign, and an unknown directory is foreign as a whole.
    Unknown directories are represented by None without opening/listing them. Root-level foreign
    files or filesystem objects are names in ``foreign_root`` and need no content observations.
    """
    rows = _listing_rows(listing)
    tally = _Tally()
    _tuple_of(foreign_root, str, "foreign root")
    for name in foreign_root:
        _entry_name(name, "a foreign root entry name")
        tally.foreign.append(f"{SNAPSHOT_ROOT}/{name}")
    for directory in sorted(rows):
        kind = _DIRECTORY_KINDS.get(directory)
        if kind is None:
            tally.foreign.append(f"{SNAPSHOT_ROOT}/{directory}/")
            continue
        entries = rows[directory]
        if entries is None:
            raise TypeError("a known snapshot directory needs a DirectoryListing")
        tally.foreign.extend(_entry_path(directory, name) for name in entries.foreign)
        _census_files(directory, kind, entries, tally)
        _census_markers(directory, kind, entries, tally)
    return SnapshotCensus(
        complete=tuple(tally.complete),
        incomplete=tuple(sorted(tally.incomplete)),
        refused=tuple(sorted(tally.refused, key=lambda row: row.marker_path)),
        foreign=tuple(sorted(tally.foreign)),
    )


def prune_paths(snapshot: Snapshot) -> tuple[str, str]:
    """The two files of a COMPLETE snapshot, in the order a prune deletes them: marker first.

    A kill -9 between the two deletions leaves a snapshot file without a marker, which the next
    census reports INCOMPLETE (deletable), never a marker without its file (MARKER_ORPHAN).
    """
    if type(snapshot) is not Snapshot:
        raise TypeError("a Snapshot is required")
    if parse_snapshot_name(snapshot.snapshot_id, kind=snapshot.kind) != snapshot.created_utc_ms:
        raise ValueError("the snapshot id does not name its created time")
    file_path = _entry_path(KIND_DIRECTORIES[snapshot.kind], snapshot.snapshot_id)
    return file_path + MARKER_SUFFIX, file_path
