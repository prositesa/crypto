"""Original pure power/restart observation DATA, shared by Core and portal reads.

These are diagnostics. They grant no receipt, readiness, protection or resume authority.
The I/O/startup modules explicitly re-export these same definitions for existing callers.
"""

from dataclasses import dataclass
from enum import StrEnum
from typing import Final

from trader_domain.outage_model import BootClass, OutageWindow


@dataclass(frozen=True, slots=True)
class RestartEvidence:
    """Boot class and outage window of this start; both ``None`` means UNKNOWN.

    A PROCESS_RESTART window is checked against the monotonic clock of the same boot. A
    HOST_REBOOT window rests on host UTC alone: only a backwards UTC is refused. A forward UTC
    step across the reboot, or a backwards one smaller than the outage, cannot be detected and
    changes the window, so a HOST_REBOOT window is never clock-verified evidence.
    """

    boot_class: BootClass | None
    window: OutageWindow | None

    def __post_init__(self) -> None:
        if self.boot_class is None and self.window is None:
            return
        if type(self.boot_class) is not BootClass or type(self.window) is not OutageWindow:
            raise ValueError("restart evidence is a native boot class with its window, or UNKNOWN")

    @property
    def known(self) -> bool:
        return self.boot_class is not None


RESTART_UNKNOWN: Final = RestartEvidence(boot_class=None, window=None)


class PowerUnknown(StrEnum):
    """Why a part of the power evidence is UNKNOWN: a closed set, one reason per failed step."""

    ALIVE_REFUSED = "ALIVE_REFUSED"
    """``alive.json`` or its directory cannot be trusted (``PowerAliveError``)."""
    ALIVE_UNREADABLE = "ALIVE_UNREADABLE"
    """Reading ``alive.json`` or its directory failed (``OSError``)."""
    CLOCK_JUMP = "CLOCK_JUMP"
    """The clocks cannot give an honest outage window (``ClockJumpError``)."""
    OUTAGE_WINDOW_REFUSED = "OUTAGE_WINDOW_REFUSED"
    """No elapsed UTC time, or less than a millisecond, since the previous heartbeat."""
    CRASH_LOG_REFUSED = "CRASH_LOG_REFUSED"
    """The stored crash log cannot be trusted, or this start breaks its order."""
    CRASH_LOG_FILE_REFUSED = "CRASH_LOG_FILE_REFUSED"
    """``crashes.json`` or its directory cannot be trusted (``PrivateRecordError``)."""
    START_NOT_RECORDED = "START_NOT_RECORDED"
    """Clean stop only: this start is not known to be in the log, so no clean stop is recorded."""


ALIVE_REASONS: Final = frozenset({PowerUnknown.ALIVE_REFUSED, PowerUnknown.ALIVE_UNREADABLE})


WINDOW_REASONS: Final = frozenset({PowerUnknown.CLOCK_JUMP, PowerUnknown.OUTAGE_WINDOW_REFUSED})


RECORD_REASONS: Final = frozenset(
    {
        PowerUnknown.CRASH_LOG_REFUSED,
        PowerUnknown.CRASH_LOG_FILE_REFUSED,
    }
)


STOP_REASONS: Final = RECORD_REASONS | {PowerUnknown.START_NOT_RECORDED}


_START_GROUPS: Final = (ALIVE_REASONS, WINDOW_REASONS, RECORD_REASONS)


_ORDER: Final = tuple(PowerUnknown)


def _start_reasons(value: object) -> frozenset[PowerUnknown]:
    if type(value) is not tuple or any(type(item) is not PowerUnknown for item in value):
        raise TypeError("unknown must be a tuple of native PowerUnknown reasons")
    reasons = frozenset(value)
    if value != tuple(item for item in _ORDER if item in reasons):
        raise ValueError("unknown reasons are distinct and in their enum order")
    if PowerUnknown.START_NOT_RECORDED in reasons:
        raise ValueError("START_NOT_RECORDED is a clean-stop reason only")
    if any(len(reasons & group) > 1 for group in _START_GROUPS):
        raise ValueError("each step gives at most one reason")
    if reasons & ALIVE_REASONS and reasons & WINDOW_REASONS:
        raise ValueError("a refused alive read leaves no window to refuse")
    return reasons


@dataclass(frozen=True, slots=True)
class PowerStartEvidence:
    """What one start learned: its restart evidence and its crash count, or why each is UNKNOWN.

    ``restart`` is ``RESTART_UNKNOWN`` when there was no previous record (no reason: absence is
    explicit UNKNOWN), when the read was refused (an ALIVE reason) or when the window was refused
    (a WINDOW reason). ``crashes_in_hour`` is ``None`` exactly when this start could not be
    recorded (a RECORD reason), never zero crashes. These are diagnostic facts, not a resume gate.
    ``unknown`` lists the
    reasons in their enum order, at most one per step.
    """

    restart: RestartEvidence
    crashes_in_hour: int | None
    unknown: tuple[PowerUnknown, ...]

    def __post_init__(self) -> None:
        if type(self.restart) is not RestartEvidence:
            raise TypeError("restart must be native RestartEvidence")
        reasons = _start_reasons(self.unknown)
        if reasons - RECORD_REASONS and self.restart.known:
            raise ValueError("a refused alive read or window leaves the restart UNKNOWN")
        if reasons & RECORD_REASONS:
            if self.crashes_in_hour is not None:
                raise ValueError("an unrecorded start has no crash count, never zero")
        elif type(self.crashes_in_hour) is not int or self.crashes_in_hour < 0:
            raise ValueError("a recorded start carries its non-negative native crash count")

    @property
    def start_recorded(self) -> bool:
        """Whether this start is known to be in the stored crash log."""
        return not frozenset(self.unknown) & RECORD_REASONS
