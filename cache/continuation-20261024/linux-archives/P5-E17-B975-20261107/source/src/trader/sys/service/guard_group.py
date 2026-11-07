"""Finite original Guard owners; scheduling and work metadata, never authority.

The native publisher independently authenticates the complete actual scope set
and original Engine/desk/writer custody. Empty pending work is not readiness.
"""

# ruff: noqa: SLF001 -- Pin the exact original Guard/desk/Clock owner references.
from typing import TYPE_CHECKING, Final

from trader.execution.guard import Guard, GuardBatchCoordinator
from trader.execution.protection import ProtectionError
from trader_domain.venue_models import VenueScope

if TYPE_CHECKING:
    from trader.execution.guard import GuardJob, GuardResult, GuardWorkSnapshot
    from trader_domain.clock import Clock

_CHILD_FIELDS: Final = 2


class GuardGroup:
    """Borrow every original full-scope Guard; no queue, retry or clear API."""

    def __init__(self, clock: "Clock", children: tuple[tuple[VenueScope, Guard], ...]) -> None:
        if type(children) is not tuple or not children or clock is None:
            raise ProtectionError("GUARD_GROUP_BINDING_REFUSED")
        captured: list[tuple[VenueScope, Guard]] = []
        for row in children:
            if type(row) is not tuple or len(row) != _CHILD_FIELDS:
                raise ProtectionError("GUARD_GROUP_BINDING_REFUSED")
            scope, guard = row
            if (
                type(scope) is not VenueScope
                or type(guard) is not Guard
                or guard._clock is not clock
                or any(scope == prior or guard is owner for prior, owner in captured)
            ):
                raise ProtectionError("GUARD_GROUP_BINDING_REFUSED")
            captured.append((scope, guard))
        self._clock, self._children = clock, tuple(captured)
        self._coordinator = GuardBatchCoordinator(tuple(guard for _, guard in captured), clock)

    @property
    def clock(self) -> "Clock":
        return self._clock

    @property
    def children(self) -> tuple[tuple[VenueScope, Guard], ...]:
        return self._children

    def pending(self) -> tuple["GuardJob", ...]:
        """Only the original queued occurrences; no active/uncertain flat claim."""
        self._coordinator.check()
        return tuple(job for _, guard in self._children for job in guard.pending())

    def work_snapshots(self) -> tuple[tuple[VenueScope, "GuardWorkSnapshot"], ...]:
        self._coordinator.check()
        return tuple((scope, guard.work_snapshot()) for scope, guard in self._children)

    async def run_due(self) -> tuple[tuple[VenueScope, "GuardResult"], ...]:
        self._coordinator.check()
        results = await self._coordinator.run_due()
        self._coordinator.check()
        scopes = {guard: scope for scope, guard in self._children}
        return tuple((scopes[guard], result) for guard, result in results)

    async def poll(self) -> tuple[tuple[VenueScope, str], ...]:
        result: list[tuple[VenueScope, str]] = []
        for scope, guard in self._children:
            self._coordinator.check()
            result.extend((scope, trade) for trade in await guard.poll())
        self._coordinator.check()
        return tuple(result)


__all__ = ("GuardGroup",)
