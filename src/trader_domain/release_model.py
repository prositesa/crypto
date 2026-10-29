"""Pure release activation, health-gate and rollback state machine (Phase 20 FN31).

This model grants no activation or resumption. LIVE enters UPDATE_HOLD first and keeps lva_
(live_authorized) through every outcome, ACTIVE, ROLLED_BACK and STUCK_SAFE alike, so resuming
stays with the resume predicate; brain-target releases instead require disarm. Any gate failure
rolls back, and an unsupported previous schema is STUCK_SAFE, never a fabricated healthy release.
"""

from dataclasses import dataclass, replace
from enum import IntEnum, StrEnum
from types import MappingProxyType
from typing import Final

DISK_FREE_MIN_GIB: Final = 10
CRASH_ROLLBACK_LIMIT: Final = 3


class ReleaseState(StrEnum):
    INSTALLED = "INSTALLED"
    ACTIVATING = "ACTIVATING"
    HEALTH_WAIT = "HEALTH_WAIT"
    ACTIVE = "ACTIVE"
    ROLLED_BACK = "ROLLED_BACK"
    STUCK_SAFE = "STUCK_SAFE"


class ReleaseGate(IntEnum):
    G1 = 1
    G2 = 2
    G3 = 3
    G4 = 4
    G5 = 5
    G6 = 6
    G7 = 7
    G8 = 8

    @property
    def deadline_s(self) -> int:
        return _DEADLINES[self]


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


def _bool(value: object, what: str) -> bool:
    if type(value) is not bool:
        raise TypeError(f"{what} must be a native bool")
    return value


def _nonnegative(value: object, what: str) -> int:
    if type(value) is not int or value < 0:
        raise ValueError(f"{what} must be a non-negative native integer")
    return value


@dataclass(frozen=True, slots=True)
class ReleaseFacts:
    live_authorized: bool = False
    update_hold: bool = False
    brain_release: bool = False
    brain_disarmed: bool = False
    order_unknown: bool = False
    positions_verified: bool = True
    snapshot_complete: bool = True
    disk_free_gib: int = DISK_FREE_MIN_GIB
    selfcheck_passed: bool = True
    crashes_in_10m: int = 0

    def __post_init__(self) -> None:
        for name in (
            "live_authorized",
            "update_hold",
            "brain_release",
            "brain_disarmed",
            "order_unknown",
            "positions_verified",
            "snapshot_complete",
            "selfcheck_passed",
        ):
            _bool(getattr(self, name), name)
        _nonnegative(self.disk_free_gib, "disk_free_gib")
        _nonnegative(self.crashes_in_10m, "crashes_in_10m")
        _validate_hold(live_authorized=self.live_authorized, update_hold=self.update_hold)


def _validate_hold(*, live_authorized: bool, update_hold: bool) -> None:
    """UPDATE_HOLD is a LIVE state: a hold without the lva_ means the lva_ was voided (C9)."""
    if update_hold and not live_authorized:
        raise ValueError("update_hold requires live_authorized: UPDATE_HOLD keeps the lva_")


@dataclass(frozen=True, slots=True)
class ReleaseProgress:
    state: ReleaseState
    next_gate: ReleaseGate | None
    live_authorized: bool
    update_hold: bool
    brain_release: bool
    brain_disarmed: bool
    history: tuple[ReleaseGate, ...] = ()

    def __post_init__(self) -> None:
        if type(self.state) is not ReleaseState:
            raise TypeError("state must be a ReleaseState")
        if self.next_gate is not None and type(self.next_gate) is not ReleaseGate:
            raise TypeError("next_gate must be a ReleaseGate or None")
        for name in ("live_authorized", "update_hold", "brain_release", "brain_disarmed"):
            _bool(getattr(self, name), name)
        if any(type(gate) is not ReleaseGate for gate in self.history):
            raise TypeError("history must contain only ReleaseGate rows")
        self._validate_history()
        self._validate_brain_disarm()
        self._validate_live_hold()

    def _validate_history(self) -> None:
        if (
            self.state not in (ReleaseState.ACTIVATING, ReleaseState.HEALTH_WAIT)
            and self.next_gate is not None
        ):
            raise ValueError("terminal states have no next gate")
        if self.history != tuple(ReleaseGate)[: len(self.history)]:
            raise ValueError("history must be an ordered gate prefix")
        if self.state is ReleaseState.INSTALLED and self.history:
            raise ValueError("INSTALLED cannot have gate history")
        if self.state is ReleaseState.ACTIVE and self.history != tuple(ReleaseGate):
            raise ValueError("ACTIVE requires complete gate history")
        if self.state in (ReleaseState.ACTIVATING, ReleaseState.HEALTH_WAIT):
            if self.next_gate is None:
                raise ValueError("activation requires a next gate")
            if self.state is ReleaseState.HEALTH_WAIT and not self.history:
                raise ValueError("HEALTH_WAIT requires completed gate history")
            if self.next_gate.value != len(self.history) + 1:
                raise ValueError("next_gate must follow gate history")

    def _validate_brain_disarm(self) -> None:
        if (
            self.state is not ReleaseState.INSTALLED
            and self.brain_release
            and not self.brain_disarmed
        ):
            raise ValueError("brain_disarmed is required after activation starts")

    def _validate_live_hold(self) -> None:
        _validate_hold(live_authorized=self.live_authorized, update_hold=self.update_hold)
        if (
            self.state is not ReleaseState.INSTALLED
            and self.live_authorized
            and not self.brain_release
            and not self.update_hold
        ):
            raise ValueError("LIVE requires UPDATE_HOLD after activation starts")


def begin_activation(facts: ReleaseFacts) -> ReleaseProgress:
    """Validate all preconditions and start G1, never LIVE RUNNING activation."""
    if facts.brain_release and not facts.brain_disarmed:
        raise ReleaseRefusalError(ReleaseRefusalCode.BRAIN_ARMED)
    if not facts.brain_release and facts.live_authorized and not facts.update_hold:
        raise ReleaseRefusalError(ReleaseRefusalCode.UPDATE_HOLD_REQUIRED)
    if facts.order_unknown:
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
        next_gate=ReleaseGate.G1,
        live_authorized=facts.live_authorized,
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
    """Apply one ordered gate; every failure rolls back to its own terminal state."""
    if progress.state not in (ReleaseState.ACTIVATING, ReleaseState.HEALTH_WAIT):
        raise ReleaseRefusalError(ReleaseRefusalCode.ACTIVATION_STATE)
    if type(gate) is not ReleaseGate or progress.next_gate is not gate:
        raise ReleaseRefusalError(ReleaseRefusalCode.GATE_ORDER)
    _bool(passed, "passed")
    _bool(previous_schema_supported, "previous_schema_supported")
    _nonnegative(crashes_in_10m, "crashes_in_10m")
    if not passed or (gate is ReleaseGate.G8 and crashes_in_10m >= CRASH_ROLLBACK_LIMIT):
        state = ReleaseState.ROLLED_BACK if previous_schema_supported else ReleaseState.STUCK_SAFE
        return replace(progress, state=state, next_gate=None)
    history = (*progress.history, gate)
    if gate is ReleaseGate.G8:
        return replace(progress, state=ReleaseState.ACTIVE, next_gate=None, history=history)
    return replace(
        progress,
        state=ReleaseState.HEALTH_WAIT,
        next_gate=ReleaseGate(gate.value + 1),
        history=history,
    )
