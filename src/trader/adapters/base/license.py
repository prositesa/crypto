"""Core software phase lock for P5 AMENDMENT 5 E8.

This is only the existing phase_gate predicate over a composition-owned producer.
It authenticates no peer/HUMAN and supplies no SafeBox consent or trading authority.
A missing producer is closed; the producer is read again for every proposed call.

The multi-venue VenueLicence(v) is minted here too (.cache/mv-design/PLAN.md section 4.6): the
software lock AND that venue's verifier row; without it every write of v is NOT_SENT.
"""

from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Final, Protocol

from trader.config import keys
from trader.config.phase_gate import live_lock_open
from trader_domain.venues import VenueId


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


# --- the venue licence (.cache/mv-design/PLAN.md section 4.6, tasks MV17, MV18, MV29) -------------

VENUE_VERIFIER_ROWS: Final = MappingProxyType(
    {VenueId.BINANCE: "MV-V-BN", VenueId.BYBIT: "MV-V-BY", VenueId.OKX: "MV-V-OK"}
)
"""The phase_gate verifier row of each venue (MV29 writes them after the venue's drill DR-9-V).
No row, no licence: Kraken has no row in the multi-venue plan, so it is never licensed here."""
_LICENCE_SEAL: Final = object()


class VenueLockedError(SoftwareLockRefusedError):
    """VenueLicence(v) cannot be minted: every write of that venue is NOT_SENT (VENUE_LOCKED)."""


class VerifierRowSource(Protocol):
    async def verifier_rows(self, *, deadline_ns: int) -> tuple[str, ...] | None:
        """The actual recorded verifier rows (MV-V-*), bounded by the deadline; None is unknown."""
        ...


@dataclass(frozen=True, slots=True)
class VenueLicence:
    """DATA that the software lock was open AND the venue's verifier row was recorded at mint.

    Constructed only by ``VenueLicensing.mint`` (the private seal); it is re-minted for every
    write, so a licence never outlives the producers that justified it. It is no peer, HUMAN,
    SafeBox consent or trading authority: the gate's own checks stay mandatory.
    """

    venue: VenueId
    seal: object = field(repr=False, compare=False)

    def __post_init__(self) -> None:
        if self.seal is not _LICENCE_SEAL or type(self.venue) is not VenueId:
            raise VenueLockedError("VENUE_LOCKED")


@dataclass(frozen=True, slots=True)
class VenueLicensing:
    """Mint VenueLicence(v) from the software live lock (phase_gate.live_lock_open over phases
    1-19, the licence's ``SoftwareLiveLock``) AND v's verifier row (MV 4.6). A missing producer,
    an exception, a non-True answer or an absent row is VENUE_LOCKED."""

    software: SoftwareAdmission | None
    rows: VerifierRowSource | None

    async def mint(self, venue: VenueId, *, deadline_ns: int) -> VenueLicence:
        required = VENUE_VERIFIER_ROWS.get(venue) if type(venue) is VenueId else None
        if required is None or self.software is None or self.rows is None:
            raise VenueLockedError("VENUE_LOCKED")
        if type(deadline_ns) is not int or deadline_ns <= 0:
            raise VenueLockedError("VENUE_LOCKED")
        opened: object = False
        recorded: object = None
        try:
            opened = await self.software.require_open(deadline_ns=deadline_ns)
            if opened is True:
                recorded = await self.rows.verifier_rows(deadline_ns=deadline_ns)
        except Exception:  # noqa: BLE001 - a producer failure is closed, never an asserted licence
            opened = False
        if (
            opened is not True
            or type(recorded) is not tuple
            or any(type(row) is not str for row in recorded)
            or required not in recorded
        ):
            raise VenueLockedError("VENUE_LOCKED")
        return VenueLicence(venue, _LICENCE_SEAL)
