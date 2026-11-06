"""Pure release activation, health-gate and rollback state machine (Phase 20 FN31).

This model grants no activation and no resumption. It is fail-closed:

- Every precondition fact is a required keyword; a fact the caller does not supply cannot be
  built, so missing evidence never starts G1.
- LIVE enters UPDATE_HOLD first (C9). UPDATE_HOLD never voids the lva_: ``lva_at_start`` is the
  lva_ as read when activation started and no gate, rollback or terminal state clears it. It is a
  snapshot; the resume predicate (FN25) must still re-read the durable lva_.
- A HALT, a HUMAN-only stop or an lva_-voiding event (STOP LIVE, a key or account change, an
  apiRestrictions flip) refuses activation, and one that happens during G1-G8 is recorded with
  ``record_human_stop``. After that ``lva_kept`` is false while UPDATE_HOLD stays on, and only his
  act can resume (HX3: UPDATE_HOLD is never a way to resume after a HUMAN-only stop).
- Any gate failure of the new release, the G8 crash limit included, switches back to the parent
  release, which then passes the same gates (ROLLING_BACK). Its success is ROLLED_BACK. Its failure,
  or a previous release that does not support the current schema, is STUCK_SAFE, never a fabricated
  healthy release.
- ``resume_path`` says how entries may come back: ACTIVE and ROLLED_BACK only through the resume
  predicate, STUCK_SAFE or a recorded HUMAN-only stop only through him (C9: STUCK_SAFE means human).
  The FN25 wiring must count STUCK_SAFE as a HUMAN-only trip.

Brain-target releases need disarm instead of UPDATE_HOLD.

Deferred to SI22 (P17 AMENDMENT 3; si-design SI11 and SI22), not modelled here: gate G0 "safe box
READY" (the safe box exists from SI9 and no G0 deadline is defined yet), the stage from the sbgk
token, the G8 refinement for SI releases, the si peer, staged activation at his START, the
pending/tries rule for /data/releases/current and the SI release transitions. SI11 adds names
only; ReleaseProgress refuses those names until SI22 owns their transitions. Gate arithmetic uses
``GATE_ORDER`` positions, never enum values, so G0 can be put first without changing it.
"""

from dataclasses import dataclass, replace
from enum import StrEnum
from types import MappingProxyType
from typing import Final

DISK_FREE_MIN_GIB: Final = 10
CRASH_ROLLBACK_LIMIT: Final = 3


class ReleaseState(StrEnum):
    INSTALLED = "INSTALLED"
    ACTIVATING = "ACTIVATING"
    HEALTH_WAIT = "HEALTH_WAIT"
    ACTIVE = "ACTIVE"
    ROLLING_BACK = "ROLLING_BACK"
    ROLLED_BACK = "ROLLED_BACK"
    STUCK_SAFE = "STUCK_SAFE"

    CANDIDATE = "CANDIDATE"
    """Built from a job and being judged (J1-J4, review)."""
    JUDGED = "JUDGED"
    """The judge and the review passed (4.10 F6, F7)."""
    SHADOW = "SHADOW"
    """In the shadow window (4.12)."""
    WAITING_LIVE = "WAITING_LIVE"
    """A CORE candidate after SHADOW PASS, before the first GO LIVE (4.10 F10, CA-07)."""
    STAGED = "STAGED"
    """Certified, held while HALT, a HUMAN-only stop or a freeze is active, or while the canary
    venue is latched or stopped (4.13, 4.16 ADV-06)."""
    CANARY = "CANARY"
    """Active under G16 on the evidence venue (4.13, CORE only)."""
    WATCH = "WATCH"
    """Active in its watch window (4.13: CORE 7 days, CORE_PROCESS 48 h, SERVICE and LIGHT 24 h)."""
    PROBATION = "PROBATION"
    """CORE after its watch: 14 days or the pre-registered n (4.13)."""
    LKG = "LKG"
    """The last known good release (kept by the prune: "keep 10 plus LKG")."""
    SUPERSEDED = "SUPERSEDED"
    """Replaced by a later release before it became LKG (kept from the release model)."""


_ACTIVATION_STATES: Final = frozenset(
    {
        ReleaseState.INSTALLED,
        ReleaseState.ACTIVATING,
        ReleaseState.HEALTH_WAIT,
        ReleaseState.ACTIVE,
        ReleaseState.ROLLING_BACK,
        ReleaseState.ROLLED_BACK,
        ReleaseState.STUCK_SAFE,
    }
)


_GATED_STATES: Final = frozenset(
    {ReleaseState.ACTIVATING, ReleaseState.HEALTH_WAIT, ReleaseState.ROLLING_BACK}
)
_ROLLBACK_STATES: Final = frozenset(
    {ReleaseState.ROLLING_BACK, ReleaseState.ROLLED_BACK, ReleaseState.STUCK_SAFE}
)


class ReleaseGate(StrEnum):
    G1 = "G1"
    G2 = "G2"
    G3 = "G3"
    G4 = "G4"
    G5 = "G5"
    G6 = "G6"
    G7 = "G7"
    G8 = "G8"

    @property
    def deadline_s(self) -> int:
        return _DEADLINES[self]


GATE_ORDER: Final[tuple[ReleaseGate, ...]] = (
    ReleaseGate.G1,
    ReleaseGate.G2,
    ReleaseGate.G3,
    ReleaseGate.G4,
    ReleaseGate.G5,
    ReleaseGate.G6,
    ReleaseGate.G7,
    ReleaseGate.G8,
)

_DEADLINES: Final = MappingProxyType(
    {
        ReleaseGate.G1: 30,
        ReleaseGate.G2: 60,
        ReleaseGate.G3: 60,
        ReleaseGate.G4: 60,
        ReleaseGate.G5: 120,
        ReleaseGate.G6: 120,
        ReleaseGate.G7: 30,
        ReleaseGate.G8: 600,
    }
)


class ReleaseRefusalCode(StrEnum):
    HALT_ACTIVE = "HALT_ACTIVE"
    HUMAN_STOP_ACTIVE = "HUMAN_STOP_ACTIVE"
    LVA_VOIDED = "LVA_VOIDED"
    UPDATE_HOLD_REQUIRED = "UPDATE_HOLD_REQUIRED"
    BRAIN_ARMED = "BRAIN_ARMED"
    ORDER_IN_FLIGHT = "ORDER_IN_FLIGHT"
    UNPROTECTED = "UNPROTECTED"
    SNAPSHOT_REQUIRED = "SNAPSHOT_REQUIRED"
    DISK_LOW = "DISK_LOW"
    SELFCHECK_FAILED = "SELFCHECK_FAILED"
    GATE_ORDER = "GATE_ORDER"
    ACTIVATION_STATE = "ACTIVATION_STATE"


class ReleaseRefusalError(ValueError):
    def __init__(self, code: ReleaseRefusalCode) -> None:
        self.code = code
        super().__init__(code.value)


class ResumePath(StrEnum):
    """How entries may come back after this activation; no member resumes by itself."""

    WAIT = "WAIT"
    PREDICATE = "PREDICATE"
    HUMAN = "HUMAN"


def _bool(value: object, what: str) -> bool:
    if type(value) is not bool:
        raise TypeError(f"{what} must be a native bool")
    return value


def _nonnegative(value: object, what: str) -> int:
    if type(value) is not int or value < 0:
        raise ValueError(f"{what} must be a non-negative native integer")
    return value


def _gate_prefix(gates: tuple[ReleaseGate, ...], what: str) -> None:
    if any(type(gate) is not ReleaseGate for gate in gates):
        raise TypeError(f"{what} must contain only ReleaseGate rows")
    if gates != GATE_ORDER[: len(gates)]:
        raise ValueError(f"{what} must be an ordered gate prefix")


def _before(gate: ReleaseGate) -> tuple[ReleaseGate, ...]:
    return GATE_ORDER[: GATE_ORDER.index(gate)]


_BOOL_FACTS: Final = (
    "live_authorized",
    "update_hold",
    "brain_release",
    "brain_disarmed",
    "halt_active",
    "human_stop_active",
    "order_in_flight",
    "positions_verified",
    "snapshot_complete",
    "selfcheck_passed",
)


@dataclass(frozen=True, slots=True, kw_only=True)
class ReleaseFacts:
    """Observed facts before activation; every one is required, none has a passing default."""

    live_authorized: bool
    update_hold: bool
    brain_release: bool
    brain_disarmed: bool
    halt_active: bool
    human_stop_active: bool
    order_in_flight: bool
    positions_verified: bool
    snapshot_complete: bool
    disk_free_gib: int
    selfcheck_passed: bool

    def __post_init__(self) -> None:
        for name in _BOOL_FACTS:
            _bool(getattr(self, name), name)
        _nonnegative(self.disk_free_gib, "disk_free_gib")


@dataclass(frozen=True, slots=True, kw_only=True)
class ReleaseProgress:
    """One activation: the new release's gates, then, after a failure, the parent's gates.

    ``history`` holds the gates the new release passed and ``failed_gate`` the one it failed.
    ``rollback_history`` holds the gates the parent passed after the switch back and
    ``rollback_failed_gate`` the one it failed. A STUCK_SAFE with no rollback gate is the schema
    refusal: the parent was never started.
    """

    state: ReleaseState
    next_gate: ReleaseGate | None
    lva_at_start: bool
    update_hold: bool
    brain_release: bool
    brain_disarmed: bool
    human_stop: bool = False
    history: tuple[ReleaseGate, ...] = ()
    failed_gate: ReleaseGate | None = None
    rollback_history: tuple[ReleaseGate, ...] = ()
    rollback_failed_gate: ReleaseGate | None = None

    def __post_init__(self) -> None:
        if type(self.state) is not ReleaseState:
            raise TypeError("state must be a ReleaseState")
        if self.state not in _ACTIVATION_STATES:
            raise ValueError("SI release states require the SI22 transition producer")
        for name in ("next_gate", "failed_gate", "rollback_failed_gate"):
            value = getattr(self, name)
            if value is not None and type(value) is not ReleaseGate:
                raise TypeError(f"{name} must be a ReleaseGate or None")
        for name in (
            "lva_at_start",
            "update_hold",
            "brain_release",
            "brain_disarmed",
            "human_stop",
        ):
            _bool(getattr(self, name), name)
        if type(self.history) is not tuple or type(self.rollback_history) is not tuple:
            raise TypeError("history and rollback_history must be tuples")
        _gate_prefix(self.history, "history")
        _gate_prefix(self.rollback_history, "rollback_history")
        self._validate_next_gate()
        self._validate_forward()
        self._validate_rollback()
        self._validate_brain_disarm()
        self._validate_live_hold()

    @property
    def lva_kept(self) -> bool:
        """The lva_ read at activation start and not voided by a recorded HUMAN-only event."""
        return self.lva_at_start and not self.human_stop

    def _validate_next_gate(self) -> None:
        if self.state not in _GATED_STATES:
            if self.next_gate is not None:
                raise ValueError("terminal states have no next gate")
            return
        passed = self.rollback_history if self.state is ReleaseState.ROLLING_BACK else self.history
        if len(passed) >= len(GATE_ORDER) or self.next_gate is not GATE_ORDER[len(passed)]:
            raise ValueError("next_gate must follow the passed gates")

    def _validate_forward(self) -> None:
        if self.state in _ROLLBACK_STATES:
            if self.failed_gate is None:
                raise ValueError("a rollback requires the failed gate")
            if self.history != _before(self.failed_gate):
                raise ValueError("history must end just before the failed gate")
            return
        if self.failed_gate is not None:
            raise ValueError("failed_gate is only set after a gate failure")
        if self.state is ReleaseState.INSTALLED and self.history:
            raise ValueError("INSTALLED cannot have gate history")
        if self.state is ReleaseState.ACTIVATING and self.history:
            raise ValueError("ACTIVATING cannot have gate history")
        if self.state is ReleaseState.HEALTH_WAIT and not self.history:
            raise ValueError("HEALTH_WAIT requires a passed gate")
        if self.state is ReleaseState.ACTIVE and self.history != GATE_ORDER:
            raise ValueError("ACTIVE requires every gate passed")

    def _validate_rollback(self) -> None:
        if self.state not in _ROLLBACK_STATES:
            if self.rollback_history or self.rollback_failed_gate is not None:
                raise ValueError("rollback gates exist only after a gate failure")
            return
        if self.state is ReleaseState.ROLLED_BACK and self.rollback_history != GATE_ORDER:
            raise ValueError("ROLLED_BACK requires every rollback gate passed")
        if self.state is ReleaseState.STUCK_SAFE and self.rollback_failed_gate is not None:
            if self.rollback_history != _before(self.rollback_failed_gate):
                raise ValueError("rollback_history must end just before the failed rollback gate")
            return
        if self.rollback_failed_gate is not None:
            raise ValueError("only STUCK_SAFE has a failed rollback gate")
        if self.state is ReleaseState.STUCK_SAFE and self.rollback_history:
            raise ValueError("a schema refusal never starts the rollback gates")

    def _validate_brain_disarm(self) -> None:
        if (
            self.state is not ReleaseState.INSTALLED
            and self.brain_release
            and not self.brain_disarmed
        ):
            raise ValueError("brain_disarmed is required after activation starts")

    def _validate_live_hold(self) -> None:
        if self.update_hold and not self.lva_at_start:
            raise ValueError("update_hold requires lva_at_start: UPDATE_HOLD is entered from LIVE")
        if (
            self.state is not ReleaseState.INSTALLED
            and self.lva_at_start
            and not self.brain_release
            and not self.update_hold
        ):
            raise ValueError("LIVE requires UPDATE_HOLD after activation starts")


def begin_activation(facts: ReleaseFacts) -> ReleaseProgress:
    """Validate all preconditions and start the first gate, never LIVE RUNNING activation."""
    if type(facts) is not ReleaseFacts:
        raise TypeError("facts must be ReleaseFacts")
    if facts.halt_active:
        raise ReleaseRefusalError(ReleaseRefusalCode.HALT_ACTIVE)
    if facts.human_stop_active:
        raise ReleaseRefusalError(ReleaseRefusalCode.HUMAN_STOP_ACTIVE)
    if facts.update_hold and not facts.live_authorized:
        raise ReleaseRefusalError(ReleaseRefusalCode.LVA_VOIDED)
    if facts.brain_release and not facts.brain_disarmed:
        raise ReleaseRefusalError(ReleaseRefusalCode.BRAIN_ARMED)
    if not facts.brain_release and facts.live_authorized and not facts.update_hold:
        raise ReleaseRefusalError(ReleaseRefusalCode.UPDATE_HOLD_REQUIRED)
    if facts.order_in_flight:
        raise ReleaseRefusalError(ReleaseRefusalCode.ORDER_IN_FLIGHT)
    if not facts.positions_verified:
        raise ReleaseRefusalError(ReleaseRefusalCode.UNPROTECTED)
    if not facts.snapshot_complete:
        raise ReleaseRefusalError(ReleaseRefusalCode.SNAPSHOT_REQUIRED)
    if facts.disk_free_gib < DISK_FREE_MIN_GIB:
        raise ReleaseRefusalError(ReleaseRefusalCode.DISK_LOW)
    if not facts.selfcheck_passed:
        raise ReleaseRefusalError(ReleaseRefusalCode.SELFCHECK_FAILED)
    return ReleaseProgress(
        state=ReleaseState.ACTIVATING,
        next_gate=GATE_ORDER[0],
        lva_at_start=facts.live_authorized,
        update_hold=facts.update_hold,
        brain_release=facts.brain_release,
        brain_disarmed=facts.brain_disarmed,
    )


def apply_gate(
    progress: ReleaseProgress,
    gate: ReleaseGate,
    *,
    passed: bool,
    previous_schema_supported: bool,
    crashes_in_10m: int,
) -> ReleaseProgress:
    """Apply one ordered gate of the new release or, while ROLLING_BACK, of the parent.

    A failure of the new release rolls back to the parent, or is STUCK_SAFE when the parent
    does not support the current schema. A failure of the parent is STUCK_SAFE; the schema fact
    is then not consulted, since the parent's own G3 checks its schema.
    """
    if type(progress) is not ReleaseProgress:
        raise TypeError("progress must be ReleaseProgress")
    if progress.state not in _GATED_STATES:
        raise ReleaseRefusalError(ReleaseRefusalCode.ACTIVATION_STATE)
    if type(gate) is not ReleaseGate or progress.next_gate is not gate:
        raise ReleaseRefusalError(ReleaseRefusalCode.GATE_ORDER)
    _bool(passed, "passed")
    _bool(previous_schema_supported, "previous_schema_supported")
    _nonnegative(crashes_in_10m, "crashes_in_10m")
    failed = not passed or (gate is ReleaseGate.G8 and crashes_in_10m >= CRASH_ROLLBACK_LIMIT)
    if progress.state is ReleaseState.ROLLING_BACK:
        return _rollback_gate(progress, gate, failed=failed)
    if failed:
        if not previous_schema_supported:
            return replace(
                progress, state=ReleaseState.STUCK_SAFE, next_gate=None, failed_gate=gate
            )
        return replace(
            progress,
            state=ReleaseState.ROLLING_BACK,
            next_gate=GATE_ORDER[0],
            failed_gate=gate,
        )
    history = (*progress.history, gate)
    if len(history) == len(GATE_ORDER):
        return replace(progress, state=ReleaseState.ACTIVE, next_gate=None, history=history)
    return replace(
        progress,
        state=ReleaseState.HEALTH_WAIT,
        next_gate=GATE_ORDER[len(history)],
        history=history,
    )


def _rollback_gate(
    progress: ReleaseProgress, gate: ReleaseGate, *, failed: bool
) -> ReleaseProgress:
    """A gate of the parent after the switch back: its failure is STUCK_SAFE, never a retry."""
    if failed:
        return replace(
            progress,
            state=ReleaseState.STUCK_SAFE,
            next_gate=None,
            rollback_failed_gate=gate,
        )
    rollback_history = (*progress.rollback_history, gate)
    if len(rollback_history) == len(GATE_ORDER):
        return replace(
            progress,
            state=ReleaseState.ROLLED_BACK,
            next_gate=None,
            rollback_history=rollback_history,
        )
    return replace(
        progress,
        next_gate=GATE_ORDER[len(rollback_history)],
        rollback_history=rollback_history,
    )


def record_human_stop(progress: ReleaseProgress) -> ReleaseProgress:
    """Record a HALT, HUMAN-only stop or lva_-voiding event seen after activation started.

    The gates go on (the release must still prove healthy or roll back) and UPDATE_HOLD stays
    on, but the lva_ is no longer kept and only his act can resume.
    """
    if type(progress) is not ReleaseProgress:
        raise TypeError("progress must be ReleaseProgress")
    if progress.state is ReleaseState.INSTALLED:
        raise ReleaseRefusalError(ReleaseRefusalCode.ACTIVATION_STATE)
    return replace(progress, human_stop=True)


def resume_path(progress: ReleaseProgress) -> ResumePath:
    """Map an activation to the only way entries may resume; nothing here resumes by itself."""
    if type(progress) is not ReleaseProgress:
        raise TypeError("progress must be ReleaseProgress")
    if progress.human_stop or progress.state is ReleaseState.STUCK_SAFE:
        return ResumePath.HUMAN
    if progress.state in (ReleaseState.ACTIVE, ReleaseState.ROLLED_BACK):
        return ResumePath.PREDICATE
    return ResumePath.WAIT


SI_STATES: Final = frozenset(
    {
        ReleaseState.CANDIDATE,
        ReleaseState.JUDGED,
        ReleaseState.SHADOW,
        ReleaseState.WAITING_LIVE,
        ReleaseState.STAGED,
        ReleaseState.CANARY,
        ReleaseState.WATCH,
        ReleaseState.PROBATION,
        ReleaseState.LKG,
    }
)
"""The states task SI11 adds."""
KEPT_STATES: Final = frozenset(
    {ReleaseState.ROLLED_BACK, ReleaseState.SUPERSEDED, ReleaseState.STUCK_SAFE}
)
"""The states SI11 keeps from the release model."""
WINDOW_STATES: Final = frozenset(
    {ReleaseState.SHADOW, ReleaseState.CANARY, ReleaseState.WATCH, ReleaseState.PROBATION}
)
"""4.12 retention: a CIJ day covered by an open window of one of these states is never
dropped."""
