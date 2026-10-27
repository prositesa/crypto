"""Core software phase lock for P5 AMENDMENT 5 E8.

This is only the existing phase_gate predicate over a composition-owned producer.
It authenticates no peer/HUMAN and supplies no SafeBox consent or trading authority.
A missing producer is closed; the producer is read again for every proposed call.
"""

from dataclasses import dataclass
from typing import Protocol

from trader.config import keys
from trader.config.phase_gate import live_lock_open


class SoftwareLockRefusedError(RuntimeError):
    """The software admission precondition is not established; no RPC may be requested."""


class PassedPhaseSource(Protocol):
    async def passed_phases(self, *, deadline_ns: int) -> tuple[int, ...] | None:
        """Actual recorded passed phases, bounded by the caller's deadline; None is unknown."""
        ...


class SoftwareAdmission(Protocol):
    async def require_open(self, *, deadline_ns: int) -> bool:
        """Composition-owned producer checks its native software licence internally.

        True is software admission DATA only. This port is no runtime authority proof;
        actual service binding and the independent peer checks remain mandatory.
        """
        ...


@dataclass(frozen=True, slots=True)
class SoftwarePhaseCheck:
    """A software-lock checker, not evidence that any product phase actually passed."""

    source: PassedPhaseSource
    live_requires: int

    def __post_init__(self) -> None:
        if (
            type(self.live_requires) is not int
            or not keys.LIVE_LOCK_PHASE <= self.live_requires <= keys.PHASE_COUNT
        ):
            raise SoftwareLockRefusedError("SOFTWARE_LOCK_REQUIREMENTS_REFUSED")
        if self.source is None:
            raise SoftwareLockRefusedError("SOFTWARE_LOCK_SOURCE_MISSING")

    async def require_open(self, *, deadline_ns: int) -> tuple[int, ...]:
        self.__post_init__()
        if type(deadline_ns) is not int or deadline_ns <= 0:
            raise SoftwareLockRefusedError("SOFTWARE_LOCK_DEADLINE_REFUSED")
        phases: object = None
        try:
            phases = await self.source.passed_phases(deadline_ns=deadline_ns)
        except Exception:  # noqa: BLE001 - a producer failure is closed, never an asserted pass
            phases = None
        if type(phases) is not tuple or any(type(phase) is not int for phase in phases):
            raise SoftwareLockRefusedError("SOFTWARE_LOCK_SOURCE_UNKNOWN")
        if len(set(phases)) != len(phases) or any(
            not 1 <= phase <= keys.PHASE_COUNT for phase in phases
        ):
            raise SoftwareLockRefusedError("SOFTWARE_LOCK_PHASES_REFUSED")
        if not live_lock_open(phases, self.live_requires):
            raise SoftwareLockRefusedError("SOFTWARE_LOCK_CLOSED")
        return phases


def software_phase_check(
    source: PassedPhaseSource | None, *, live_requires: int
) -> SoftwarePhaseCheck | None:
    """Construct only the data checker. It never mints a LiveLockOpen capability."""
    if source is None:
        return None
    return SoftwarePhaseCheck(source, live_requires)
