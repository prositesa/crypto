"""E8 software licence mint at its E0-mandated home; never runtime trading authority.

The base checker validates producer data. Only this module constructs LiveLockOpen,
from the existing native phase_gate predicate and the actual Settings key. Missing
phase/settings producers remain closed. Native SI5/PA admission is separate.
"""

from dataclasses import dataclass
from typing import Protocol

from trader.adapters.base.license import SoftwareLockRefusedError, SoftwarePhaseCheck
from trader.config import keys, phase_gate
from trader.config.settings import Settings


class SettingsSource(Protocol):
    async def current_settings(self, *, deadline_ns: int) -> Settings | None:
        """Actual composition-owned native Settings, or None when unknown."""
        ...


def _native_open(value: object) -> bool:
    return type(value) is bool and value is True


@dataclass(frozen=True, slots=True)
class LiveLockOpen:
    """A native software predicate result, not peer/HUMAN/live authority or a passed-phase proof."""

    open: bool

    def __post_init__(self) -> None:
        if not _native_open(self.open):
            raise SoftwareLockRefusedError("SOFTWARE_LOCK_CLOSED")


@dataclass(frozen=True, slots=True)
class SoftwareLiveLock:
    """Reread required producers and mint only through the original E0 guarded expression."""

    phase_check: SoftwarePhaseCheck
    settings_source: SettingsSource

    async def mint(self, *, deadline_ns: int) -> LiveLockOpen:
        if type(self.phase_check) is not SoftwarePhaseCheck or self.settings_source is None:
            raise SoftwareLockRefusedError("SOFTWARE_LOCK_PRODUCER_MISSING")
        passed = await self.phase_check.require_open(deadline_ns=deadline_ns)
        settings: Settings | None = None
        try:
            candidate = await self.settings_source.current_settings(deadline_ns=deadline_ns)
            if type(candidate) is Settings:
                required = candidate.get(keys.PHASE_LIVE_REQUIRES)
                if type(required) is int and required == self.phase_check.live_requires:
                    settings = candidate
        except Exception:  # noqa: BLE001 - unavailable/malformed producer cannot assert software admission
            settings = None
        if settings is None:
            raise SoftwareLockRefusedError("SOFTWARE_LOCK_SETTINGS_UNKNOWN")
        result: LiveLockOpen | None = None
        try:
            result = LiveLockOpen(
                phase_gate.live_lock_open(passed, settings.get(keys.PHASE_LIVE_REQUIRES))
            )
        except Exception:  # noqa: BLE001 - no private Settings/producer detail crosses this boundary
            result = None
        if result is None:
            raise SoftwareLockRefusedError("SOFTWARE_LOCK_CLOSED")
        return result

    async def require_open(self, *, deadline_ns: int) -> bool:
        """Base-layer port; native capability stays inside its owning producer module."""
        capability = await self.mint(deadline_ns=deadline_ns)
        return type(capability) is LiveLockOpen and _native_open(capability.open)


def software_live_lock(
    phase_check: SoftwarePhaseCheck | None, settings_source: SettingsSource | None
) -> SoftwareLiveLock | None:
    """Missing actual producers yield no admission checker; there is no default Settings."""
    if phase_check is None or settings_source is None:
        return None
    return SoftwareLiveLock(phase_check, settings_source)
