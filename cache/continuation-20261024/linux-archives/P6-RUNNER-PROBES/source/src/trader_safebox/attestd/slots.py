"""SI6A authoritative in-process admission leases (AMENDMENT 6, PC2-19).

One attestd shares one pool across its listeners. Acquiring or returning a lease has no await
point and is protected by a lock; the bot runner's counters are never consulted.
"""

from dataclasses import dataclass
from threading import Lock

from trader_safebox.attestd.spawn_profile import ProfileTable


class SlotRefusedError(ValueError):
    """A profile or lease is invalid, or the pinned call capacity is occupied."""


class SlotBusyError(SlotRefusedError):
    """Only the occupied-capacity refusal (P78-2 R2: the runner gets a SLOT_BUSY reply)."""


@dataclass(frozen=True, slots=True, eq=False)
class Lease:
    """An identity-bound receipt; a constructed copy cannot return another call's capacity."""

    provider: str


@dataclass(frozen=True, slots=True)
class SlotState:
    """Read-only local counts, with no authority outside this attestd process."""

    total: int
    providers: tuple[tuple[str, int], ...]


class SlotPool:
    """The exact profile-table host/per-provider bounds, shared by all local listeners."""

    def __init__(self, profiles: ProfileTable) -> None:
        if type(profiles) is not ProfileTable:
            raise SlotRefusedError("invalid profile table")
        profiles.__post_init__()
        self._providers = frozenset(row.provider for row in profiles.profiles)
        limits = dict(profiles.limits)
        self._host_limit = limits["max_concurrent"]
        self._provider_limit = limits["per_provider"]
        self._counts = dict.fromkeys(self._providers, 0)
        self._leases: dict[Lease, str] = {}
        self._lock = Lock()

    def matches(self, profiles: ProfileTable) -> bool:
        """Prevent a listener from pairing this pool with a different admission domain."""
        if type(profiles) is not ProfileTable:
            return False
        profiles.__post_init__()
        limits = dict(profiles.limits)
        return (
            self._providers == frozenset(row.provider for row in profiles.profiles)
            and self._host_limit == limits["max_concurrent"]
            and self._provider_limit == limits["per_provider"]
        )

    def acquire(self, provider: str) -> Lease:
        """Refuse rather than queue or retry; only a table-listed provider can acquire."""
        if type(provider) is not str or provider not in self._providers:
            raise SlotRefusedError("unknown provider")
        with self._lock:
            if (
                len(self._leases) >= self._host_limit
                or self._counts[provider] >= self._provider_limit
            ):
                raise SlotBusyError("call capacity occupied")
            lease = Lease(provider)
            self._leases[lease] = provider
            self._counts[provider] += 1
            return lease

    def release(self, lease: Lease) -> None:
        """Return exactly one original receipt; wrong-owner, copied and duplicate returns refuse."""
        if type(lease) is not Lease:
            raise SlotRefusedError("foreign lease")
        with self._lock:
            if lease not in self._leases:
                raise SlotRefusedError("inactive lease")
            provider = self._leases.pop(lease)
            self._counts[provider] -= 1

    def snapshot(self) -> SlotState:
        """A consistent observation, never a mutable reference to the counters."""
        with self._lock:
            return SlotState(len(self._leases), tuple(sorted(self._counts.items())))
