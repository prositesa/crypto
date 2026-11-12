"""Pure judge of the release health gates G1-G8 (Phase 20 FN31), feeding ``release_model``.

"Given what was observed for this gate of this release, and how long the gate and its gate sequence
have been running, did it pass, is it still pending, or did it fail?" The caller (the activation
pipeline) reads the facts and the monotonic clock; this module reads nothing. It does no I/O, reads
no clock and holds no configuration value. It grants no activation and no resumption: a judgement
only becomes a state through ``release_model.apply_gate``, which ``step`` calls.

Every judgement is of one gate of one release target (``ReleaseTarget``): the new release, or its
parent after the switch back (ROLLING_BACK). ``judge`` takes the instant the target's gate sequence
started as ``sequence_started_mono_ns``, besides the gate's own start. That instant is exact, and
the caller (deploy/router/trader_release.py, which picks it) owes both of its bounds:

- AFTER the previous core is confirmed stopped: the old release's core for NEW, the failed new
  release's core for PARENT. Confirmed stopped means its process has exited, so none of its
  core.alive writes (it rewrites core.alive every ``runtime.heartbeat.interval_s`` until it stops)
  and none of its crashes can follow the instant.
- BEFORE the target's services are started, so none of the target's core.alive writes and none of
  its crashes can precede the instant; ``judge`` also refuses any gate, G1 included, started before
  it.

The activation itself (``begin_activation``) and the switch back itself (the step that returns
ROLLING_BACK) are NOT that instant: at both the previous core still runs, so with the sequence
started there a fresh RUNNING it writes afterwards would pass G2 for a target whose core never
wrote one. G2 and G8 read the same instant in opposite directions: an earlier one lets the previous
core's word pass G2, a later one loses target crashes from G8; the two bounds close both.

Fail-closed rules:

- One observation type per gate. ``judge`` refuses an observation of another gate's type, a value
  that is not a native bool/int, a target that is not a ``ReleaseTarget``, a ``now`` before the
  gate's start and a gate start before its sequence start; a refusal is an exception, never a
  verdict.
- Provenance (FN31 :1542, "any failure means an automatic rollback, then the same gates"): a
  judgement carries its target, and ``step`` refuses one whose target is not the progress's current
  target with ``GateRefusalCode.RELEASE_TARGET``, so a judgement of the new release never passes
  the parent's same gate. Only ``judge`` builds a ``GateJudgement`` (its construction guard is
  documented on the class); one built by hand or edited with ``replace`` is refused with
  ``GateRefusalCode.NOT_JUDGED``.
- A fact that proves the release unhealthy fails at once with its own cause: a non-zero selfcheck
  exit (G1), a fresh core.alive that says HALTED (G2), a schema newer than ``schema_to`` (G3), an
  EXCHANGE_FAULT or a DURABILITY_VIOLATION (G5), ``CRASH_ROLLBACK_LIMIT`` crashes inside any
  ``CRASH_WINDOW_S`` window (G8).
- G8 counts every crash since the sequence start, not only those since the G8 gate started: FN31
  :1540 ("3 crashes in 10 minutes means rollback") gives the crash rule no G8-only scope, so crashes
  during G1-G7 count too. This is the stricter fail-closed reading. A crash time before the sequence
  start (a crash of the previous core, never of the target) or after now is refused.
- Everything else that is not a pass is PENDING until the gate's deadline. At an elapsed time at or
  past the deadline a gate that has not passed is FAIL with ``GateFailure.DEADLINE``. The deadlines
  are ``ReleaseGate.deadline_s`` of ``release_model``; they are never retyped here.
- G8 is the stability window: it passes only once its whole deadline has elapsed since the G8 gate
  started without the crash limit, so it never fails with DEADLINE.
- A core.alive written at or before the sequence start (not the G2 gate start), or older than
  ``ALIVE_MAX_AGE_S``, is the previous process's word: it neither passes nor fails G2. The
  previous core's last write, even a fresh one, is such a word only because the sequence start
  follows its confirmed stop (above).
- G4 requires every venue row the caller gives to be healthy, the Binance row always. This is
  stricter than the FN31 row, which names Binance only, and is kept as a documented choice.

All times are nanoseconds of ONE monotonic clock (the caller's), so a wall-clock step cannot move a
deadline. Not modelled here: gate G0, the G8 refinement for SI releases (a watch with automatic
rollback, si-design :1234) and every other SI release item, deferred to SI22 (see
``release_model``). The /healthz answer during a planned activation is ``release_status``'s.
"""

from dataclasses import InitVar, dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import Final

from trader_domain.contract_family import ContractFamily
from trader_domain.release_model import (
    CRASH_ROLLBACK_LIMIT,
    ReleaseGate,
    ReleaseProgress,
    ReleaseRefusalCode,
    ReleaseRefusalError,
    ReleaseState,
    apply_gate,
)
from trader_domain.venues import VenueId

NS_PER_S: Final = 1_000_000_000
ALIVE_MAX_AGE_S: Final = 60
"""G2: core.alive is fresh when it is at most this old (FN31 gates table)."""
CLOCK_OFFSET_LIMIT_MS: Final = 1000
"""G4: the venue clock offset must be strictly inside this bound (FN31: |offset| < 1000 ms)."""
CRASH_WINDOW_S: Final = 600
"""G8: the window of the crash limit (FN31: 3 crashes in 10 minutes means rollback)."""
HEALTHZ_OK: Final = 200
_HTTP_STATUS_MIN: Final = 100
_HTTP_STATUS_MAX: Final = 599

USER_GROUPS: Final[frozenset[str]] = frozenset(
    family.user_group for family in ContractFamily if family.is_known
)
"""G6: the four contract groups the user sees (``ContractFamily.user_group``, UNKNOWN excluded)."""

_JUDGE_SEAL: Final = object()
"""The module-private construction token of ``GateJudgement``; only ``judge`` passes it."""


class GateVerdict(StrEnum):
    PASS = "PASS"  # noqa: S105 - a verdict name, not a credential
    PENDING = "PENDING"
    FAIL = "FAIL"


class GateFailure(StrEnum):
    """Why a gate failed; a closed set, one member per cause."""

    DEADLINE = "DEADLINE"
    SELFCHECK_FAILED = "SELFCHECK_FAILED"
    CORE_HALTED = "CORE_HALTED"
    SCHEMA_AHEAD = "SCHEMA_AHEAD"
    EXCHANGE_FAULT = "EXCHANGE_FAULT"
    DURABILITY_VIOLATION = "DURABILITY_VIOLATION"
    CRASH_LIMIT = "CRASH_LIMIT"


class ReleaseTarget(StrEnum):
    """Whose gates a judgement is of: the release being activated, or its parent after the switch
    back (``ReleaseState.ROLLING_BACK``)."""

    NEW = "NEW"
    PARENT = "PARENT"


class GateRefusalCode(StrEnum):
    """Why a judgement was refused; a closed set, one member per cause."""

    NOT_JUDGED = "NOT_JUDGED"
    RELEASE_TARGET = "RELEASE_TARGET"


class GateRefusalError(ValueError):
    """A fixed refusal code; no caller text is copied into the error."""

    def __init__(self, code: GateRefusalCode) -> None:
        self.code = code
        super().__init__(code.value)


class CoreStartState(StrEnum):
    """The start state core.alive reports. A mirror of ``trader.recon.recovery.StartState`` (L0
    cannot import it); tests/unit/domain/test_release_gates.py pins the parity."""

    WAITING = "WAITING"
    RUNNING = "RUNNING"
    DEGRADED = "DEGRADED"
    HALTED = "HALTED"


_HEALTHY_START: Final = frozenset({CoreStartState.RUNNING, CoreStartState.DEGRADED})


def _bool(value: object, what: str) -> bool:
    if type(value) is not bool:
        raise TypeError(f"{what} must be a native bool")
    return value


def _int(value: object, what: str) -> int:
    if type(value) is not int:
        raise TypeError(f"{what} must be a native integer")
    return value


def _nonnegative(value: object, what: str) -> int:
    if type(value) is not int or value < 0:
        raise ValueError(f"{what} must be a non-negative native integer")
    return value


@dataclass(frozen=True, slots=True)
class _Raw:
    """A gate's own reading before the deadline rule."""

    verdict: GateVerdict
    failure: GateFailure | None = None
    crashes: int = 0


_PASSED: Final = _Raw(GateVerdict.PASS)
_PENDING: Final = _Raw(GateVerdict.PENDING)


def _failed(failure: GateFailure, *, crashes: int = 0) -> _Raw:
    return _Raw(GateVerdict.FAIL, failure, crashes)


@dataclass(frozen=True, slots=True, kw_only=True)
class _Instants:
    """The instants one judgement reads, already checked by ``judge``: sequence start <= gate start
    <= now, all nanoseconds of the caller's one monotonic clock."""

    sequence_start_ns: int
    gate_start_ns: int
    now_ns: int


@dataclass(frozen=True, slots=True, kw_only=True)
class G1Observation:
    """G1: services started, selfcheck 0. ``selfcheck_exit`` is None while it has not exited."""

    services_started: bool
    selfcheck_exit: int | None

    def __post_init__(self) -> None:
        _bool(self.services_started, "services_started")
        if self.selfcheck_exit is not None:
            _int(self.selfcheck_exit, "selfcheck_exit")

    def assess(self, at: _Instants) -> _Raw:
        del at
        if self.selfcheck_exit is not None and self.selfcheck_exit != 0:
            return _failed(GateFailure.SELFCHECK_FAILED)
        if self.services_started and self.selfcheck_exit == 0:
            return _PASSED
        return _PENDING


@dataclass(frozen=True, slots=True, kw_only=True)
class G2Observation:
    """G2: core.alive fresh, RUNNING or DEGRADED.

    ``alive_written_mono_ns`` is when core.alive was last written and ``start_state`` the state it
    carries; both are None while no core.alive was read, and neither is given without the other.
    A core.alive written at or before the sequence start is the previous process's word, also when
    it is still fresh; one written by this target after the sequence start counts even if it was
    written before the G2 gate started, so a HALTED written during G1 fails G2 at once. This holds
    only with the exact sequence start of the module docstring, after the previous core's confirmed
    stop: at the activation or the switch back that core still rewrites core.alive, so an anchor
    there would let its fresh RUNNING pass G2.
    """

    alive_written_mono_ns: int | None
    start_state: CoreStartState | None

    def __post_init__(self) -> None:
        if self.alive_written_mono_ns is not None:
            _nonnegative(self.alive_written_mono_ns, "alive_written_mono_ns")
        if self.start_state is not None and type(self.start_state) is not CoreStartState:
            raise TypeError("start_state must be a CoreStartState or None")
        if (self.alive_written_mono_ns is None) != (self.start_state is None):
            raise ValueError("core.alive carries its write time and its state together")

    def assess(self, at: _Instants) -> _Raw:
        written = self.alive_written_mono_ns
        if written is None:
            return _PENDING
        if written > at.now_ns:
            raise ValueError("core.alive cannot be written after now")
        if written <= at.sequence_start_ns:
            return _PENDING
        if at.now_ns - written > ALIVE_MAX_AGE_S * NS_PER_S:
            return _PENDING
        if self.start_state is CoreStartState.HALTED:
            return _failed(GateFailure.CORE_HALTED)
        if self.start_state in _HEALTHY_START:
            return _PASSED
        return _PENDING


@dataclass(frozen=True, slots=True, kw_only=True)
class G3Observation:
    """G3: store writer, schema at schema_to. ``schema_version`` is None while it was not read."""

    writer_open: bool
    schema_version: int | None
    schema_to: int

    def __post_init__(self) -> None:
        _bool(self.writer_open, "writer_open")
        if self.schema_version is not None:
            _nonnegative(self.schema_version, "schema_version")
        _nonnegative(self.schema_to, "schema_to")

    def assess(self, at: _Instants) -> _Raw:
        del at
        if self.schema_version is not None and self.schema_version > self.schema_to:
            return _failed(GateFailure.SCHEMA_AHEAD)
        if self.writer_open and self.schema_version == self.schema_to:
            return _PASSED
        return _PENDING


@dataclass(frozen=True, slots=True, kw_only=True)
class VenueClockRow:
    """One venue's row of G4: its server time read, the clock offset and the account read.

    ``offset_ms`` is given exactly when the time was read. ``account_read`` is only possible with
    a key; a venue without a key needs no account read.
    """

    venue: VenueId
    time_read: bool
    offset_ms: int | None
    key_exists: bool
    account_read: bool

    def __post_init__(self) -> None:
        if type(self.venue) is not VenueId:
            raise TypeError("venue must be a VenueId")
        _bool(self.time_read, "time_read")
        if self.offset_ms is not None:
            _int(self.offset_ms, "offset_ms")
        _bool(self.key_exists, "key_exists")
        _bool(self.account_read, "account_read")
        if self.time_read != (self.offset_ms is not None):
            raise ValueError("offset_ms is given exactly when the venue time was read")
        if self.account_read and not self.key_exists:
            raise ValueError("an account read requires a key")

    @property
    def healthy(self) -> bool:
        if self.offset_ms is None or abs(self.offset_ms) >= CLOCK_OFFSET_LIMIT_MS:
            return False
        return self.account_read or not self.key_exists


@dataclass(frozen=True, slots=True, kw_only=True)
class G4Observation:
    """G4: venue time read, |offset| < 1000 ms, account read if the key exists.

    One row per venue, Binance always; every row given must be healthy for the gate to pass. The
    FN31 row names Binance only; requiring every given venue is a documented stricter choice.
    """

    venues: tuple[VenueClockRow, ...]

    def __post_init__(self) -> None:
        if type(self.venues) is not tuple:
            raise TypeError("venues must be a tuple")
        if any(type(row) is not VenueClockRow for row in self.venues):
            raise TypeError("venues must contain only VenueClockRow rows")
        seen = [row.venue for row in self.venues]
        if len(set(seen)) != len(seen):
            raise ValueError("venues must hold one row per venue")
        if VenueId.BINANCE not in seen:
            raise ValueError("the Binance row is required")

    def assess(self, at: _Instants) -> _Raw:
        del at
        if all(row.healthy for row in self.venues):
            return _PASSED
        return _PENDING


@dataclass(frozen=True, slots=True, kw_only=True)
class G5Observation:
    """G5: M§65 sequence complete, protection verified, no exchange or durability fault."""

    sequence_complete: bool
    protection_verified: bool
    exchange_fault: bool
    durability_violation: bool

    def __post_init__(self) -> None:
        _bool(self.sequence_complete, "sequence_complete")
        _bool(self.protection_verified, "protection_verified")
        _bool(self.exchange_fault, "exchange_fault")
        _bool(self.durability_violation, "durability_violation")

    def assess(self, at: _Instants) -> _Raw:
        del at
        if self.exchange_fault:
            return _failed(GateFailure.EXCHANGE_FAULT)
        if self.durability_violation:
            return _failed(GateFailure.DURABILITY_VIOLATION)
        if self.sequence_complete and self.protection_verified:
            return _PASSED
        return _PENDING


@dataclass(frozen=True, slots=True, kw_only=True)
class G6Observation:
    """G6: hub READY, four families. ``ready_groups`` are the ``USER_GROUPS`` the hub serves."""

    hub_ready: bool
    ready_groups: frozenset[str]

    def __post_init__(self) -> None:
        _bool(self.hub_ready, "hub_ready")
        if type(self.ready_groups) is not frozenset:
            raise TypeError("ready_groups must be a frozenset")
        if any(type(group) is not str for group in self.ready_groups):
            raise TypeError("ready_groups must contain only native str names")
        if not self.ready_groups <= USER_GROUPS:
            raise ValueError("ready_groups must name only the user contract groups")

    def assess(self, at: _Instants) -> _Raw:
        del at
        if self.hub_ready and self.ready_groups == USER_GROUPS:
            return _PASSED
        return _PENDING


@dataclass(frozen=True, slots=True, kw_only=True)
class G7Observation:
    """G7: portal /healthz 200. ``healthz_status`` is None while the portal did not answer."""

    healthz_status: int | None

    def __post_init__(self) -> None:
        status = self.healthz_status
        if status is None:
            return
        if type(status) is not int or not _HTTP_STATUS_MIN <= status <= _HTTP_STATUS_MAX:
            raise ValueError("healthz_status must be a native HTTP status code or None")

    def assess(self, at: _Instants) -> _Raw:
        del at
        if self.healthz_status == HEALTHZ_OK:
            return _PASSED
        return _PENDING


@dataclass(frozen=True, slots=True, kw_only=True)
class G8Observation:
    """G8: 10-minute stability; 3 crashes in 10 minutes means rollback.

    ``crash_mono_ns`` are the crash times seen since the target's gate sequence started (after the
    previous core was confirmed stopped and before the target's services were started; see the
    module docstring), oldest first, so crashes during G1-G7 count as well as those during G8: the
    stricter fail-closed reading of FN31 :1540, whose crash rule has no G8-only scope. The G8
    refinement for SI releases (si-design :1234) is deferred to SI22.
    """

    crash_mono_ns: tuple[int, ...]

    def __post_init__(self) -> None:
        if type(self.crash_mono_ns) is not tuple:
            raise TypeError("crash_mono_ns must be a tuple")
        _crash_times(self.crash_mono_ns)

    def assess(self, at: _Instants) -> _Raw:
        crashes = self.crash_mono_ns
        if crashes and (crashes[0] < at.sequence_start_ns or crashes[-1] > at.now_ns):
            raise ValueError("crash times must lie between the sequence start and now")
        count = crashes_in_window(crashes)
        if count >= CRASH_ROLLBACK_LIMIT:
            return _failed(GateFailure.CRASH_LIMIT, crashes=count)
        if at.now_ns - at.gate_start_ns >= ReleaseGate.G8.deadline_s * NS_PER_S:
            return _Raw(GateVerdict.PASS, crashes=count)
        return _Raw(GateVerdict.PENDING, crashes=count)


type GateObservation = (
    G1Observation
    | G2Observation
    | G3Observation
    | G4Observation
    | G5Observation
    | G6Observation
    | G7Observation
    | G8Observation
)

_OBSERVATIONS: Final = MappingProxyType(
    {
        ReleaseGate.G1: G1Observation,
        ReleaseGate.G2: G2Observation,
        ReleaseGate.G3: G3Observation,
        ReleaseGate.G4: G4Observation,
        ReleaseGate.G5: G5Observation,
        ReleaseGate.G6: G6Observation,
        ReleaseGate.G7: G7Observation,
        ReleaseGate.G8: G8Observation,
    }
)


def _crash_times(crashes: tuple[int, ...]) -> None:
    previous = 0
    for crash in crashes:
        _nonnegative(crash, "a crash time")
        if crash < previous:
            raise ValueError("crash times must be ordered, oldest first")
        previous = crash


def crashes_in_window(
    crash_mono_ns: tuple[int, ...], *, window_ns: int = CRASH_WINDOW_S * NS_PER_S
) -> int:
    """The largest number of crashes inside any one window of ``window_ns`` (both ends included).

    Every window that trails a crash is counted, the one ending at the newest crash included, so
    the result is never less than the count of the window ending now. Two crashes exactly
    ``window_ns`` apart are in one window: "3 crashes in 10 minutes" counts a crash at minute 0 and
    one at minute 10 together, the stricter reading.
    """
    if type(crash_mono_ns) is not tuple:
        raise TypeError("crash_mono_ns must be a tuple")
    _crash_times(crash_mono_ns)
    if type(window_ns) is not int or window_ns <= 0:
        raise ValueError("window_ns must be a positive native integer")
    most = 0
    oldest = 0
    for newest, crash in enumerate(crash_mono_ns):
        while crash - crash_mono_ns[oldest] > window_ns:
            oldest += 1
        most = max(most, newest - oldest + 1)
    return most


@dataclass(frozen=True, slots=True, kw_only=True)
class GateJudgement:
    """The verdict of one gate of one release target at one instant; only ``judge`` builds one.

    ``target`` is the release whose gate was judged; ``step`` feeds the judgement only to a
    progress that runs that target's gates. ``failure`` is set exactly when it is FAIL.
    ``crashes_in_10m`` is the G8 crash count ``release_model.apply_gate`` takes; it is 0 for every
    other gate.

    Construction guard: the init-only ``seal`` must be the module-private token ``_JUDGE_SEAL``,
    which only ``judge`` passes. ``GateJudgement(...)`` without it and ``dataclasses.replace`` or
    ``copy.replace`` of a judgement (which fall back to the ``None`` default) are refused with
    ``GateRefusalCode.NOT_JUDGED`` before any other check. Python has no true privacy: code that
    passes ``_JUDGE_SEAL`` itself, calls ``object.__setattr__`` or forges pickle state still gets
    through. The guard stops a judgement built by hand or edited with ``replace``, not a deliberate
    forgery inside the process.
    """

    gate: ReleaseGate
    target: ReleaseTarget
    verdict: GateVerdict
    failure: GateFailure | None
    crashes_in_10m: int = 0
    seal: InitVar[object] = None

    def __post_init__(self, seal: object) -> None:
        if seal is not _JUDGE_SEAL:
            raise GateRefusalError(GateRefusalCode.NOT_JUDGED)
        if type(self.gate) is not ReleaseGate:
            raise TypeError("gate must be a ReleaseGate")
        if type(self.target) is not ReleaseTarget:
            raise TypeError("target must be a ReleaseTarget")
        if type(self.verdict) is not GateVerdict:
            raise TypeError("verdict must be a GateVerdict")
        if self.failure is not None and type(self.failure) is not GateFailure:
            raise TypeError("failure must be a GateFailure or None")
        _nonnegative(self.crashes_in_10m, "crashes_in_10m")
        if (self.verdict is GateVerdict.FAIL) != (self.failure is not None):
            raise ValueError("failure is set exactly when the verdict is FAIL")
        if self.crashes_in_10m and self.gate is not ReleaseGate.G8:
            raise ValueError("only G8 counts crashes")
        crash_limit = self.crashes_in_10m >= CRASH_ROLLBACK_LIMIT
        if crash_limit != (self.failure is GateFailure.CRASH_LIMIT):
            raise ValueError("CRASH_LIMIT is the failure of a crash count at the limit")


def judge(
    gate: ReleaseGate,
    observation: GateObservation,
    *,
    target: ReleaseTarget,
    sequence_started_mono_ns: int,
    started_mono_ns: int,
    now_mono_ns: int,
) -> GateJudgement:
    """Judge one gate of one release target from its observation.

    ``target`` is the release that produced ``observation``. ``sequence_started_mono_ns`` is when
    that target's gate sequence started: an instant after the previous core (the old release's for
    NEW, the failed new release's for PARENT) is confirmed stopped and before the target's services
    are started, never the activation or the switch back themselves (module docstring).
    ``started_mono_ns`` is when this gate started and ``now_mono_ns`` now; sequence start <= gate
    start <= now. An immediate failure keeps its own cause, also past the deadline. Otherwise a
    gate that has not passed when ``now - started`` reaches its deadline is FAIL DEADLINE.
    """
    if type(gate) is not ReleaseGate:
        raise TypeError("gate must be a ReleaseGate")
    if type(observation) is not _OBSERVATIONS[gate]:
        raise TypeError(f"gate {gate.value} takes a {_OBSERVATIONS[gate].__name__}")
    _nonnegative(sequence_started_mono_ns, "sequence_started_mono_ns")
    _nonnegative(started_mono_ns, "started_mono_ns")
    _nonnegative(now_mono_ns, "now_mono_ns")
    if now_mono_ns < started_mono_ns:
        raise ValueError("now_mono_ns cannot be before started_mono_ns")
    if started_mono_ns < sequence_started_mono_ns:
        raise ValueError("started_mono_ns cannot be before sequence_started_mono_ns")
    raw = observation.assess(
        _Instants(
            sequence_start_ns=sequence_started_mono_ns,
            gate_start_ns=started_mono_ns,
            now_ns=now_mono_ns,
        )
    )
    elapsed_ns = now_mono_ns - started_mono_ns
    if raw.verdict is GateVerdict.PENDING and elapsed_ns >= gate.deadline_s * NS_PER_S:
        raw = _failed(GateFailure.DEADLINE, crashes=raw.crashes)
    return GateJudgement(
        gate=gate,
        target=target,
        verdict=raw.verdict,
        failure=raw.failure,
        crashes_in_10m=raw.crashes,
        seal=_JUDGE_SEAL,
    )


def _target_of(progress: ReleaseProgress) -> ReleaseTarget:
    """The release whose gates ``progress`` runs now: the parent while ROLLING_BACK, else the new
    release."""
    if progress.state is ReleaseState.ROLLING_BACK:
        return ReleaseTarget.PARENT
    return ReleaseTarget.NEW


def step(
    progress: ReleaseProgress,
    gate: ReleaseGate,
    judgement: GateJudgement,
    *,
    previous_schema_supported: bool,
) -> ReleaseProgress:
    """Feed one judgement to the release state machine.

    PENDING leaves ``progress`` exactly as it is; PASS and FAIL go through
    ``release_model.apply_gate``, which alone decides the next state. Before anything else, a
    judgement of another gate, or of a gate that is not the next one, is refused with
    ``ReleaseRefusalCode.GATE_ORDER``, and a judgement of another release target (a judgement of
    the new release fed to the parent's same gate during ROLLING_BACK, or the reverse) with
    ``GateRefusalCode.RELEASE_TARGET``.
    """
    if type(progress) is not ReleaseProgress:
        raise TypeError("progress must be ReleaseProgress")
    if type(judgement) is not GateJudgement:
        raise TypeError("judgement must be a GateJudgement")
    _bool(previous_schema_supported, "previous_schema_supported")
    if progress.next_gate is None:
        raise ReleaseRefusalError(ReleaseRefusalCode.ACTIVATION_STATE)
    if (
        type(gate) is not ReleaseGate
        or progress.next_gate is not gate
        or judgement.gate is not gate
    ):
        raise ReleaseRefusalError(ReleaseRefusalCode.GATE_ORDER)
    if judgement.target is not _target_of(progress):
        raise GateRefusalError(GateRefusalCode.RELEASE_TARGET)
    if judgement.verdict is GateVerdict.PENDING:
        return progress
    return apply_gate(
        progress,
        gate,
        passed=judgement.verdict is GateVerdict.PASS,
        previous_schema_supported=previous_schema_supported,
        crashes_in_10m=judgement.crashes_in_10m,
    )
