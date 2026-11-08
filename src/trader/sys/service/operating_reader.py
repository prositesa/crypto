"""Native global operating facts for the risk collector: only what an actual owner reports.

The global feed verdict has a truthful owner, the bootstrap's own MarketHub. It is read on the
hub's monotonic clock and stamped on the repository's owned exchange-corrected clock, the same
projection the R12 diagnostic HubRiskInputs uses, so a stale or unpublished verdict stays the
hub's own UNKNOWN.

The four OperatingFacts (AI availability, database health, audit writability, malformed AI
response) have NO truthful producer yet: the AI availability level is Phase 9 (HO9-05), the
Store integrity and Audit append latches are Phase 5 (plan 7.8), and no plan owns a global
malformed-response fact. ``operating()`` therefore answers None, which the collector stamps as
all-unknown facts at its pinned moment and every gate refuses. It never reports a favourable
default, keeps no stored health flag and takes no caller readiness.
"""

from trader.marketdata.session import MarketHub
from trader.risk.inputs import RepositoryClock
from trader.risk.memory_store import NativeRiskRepository
from trader_domain.clock import Clock
from trader_domain.risk_inputs import GlobalQuality, OperatingFacts


class NativeOperatingReader:
    """The ``OperatingReader`` of a native collector: the hub's verdict, unknown facts."""

    def __init__(self, hub: MarketHub, clock: Clock, repository: NativeRiskRepository) -> None:
        if type(hub) is not MarketHub:
            raise TypeError("the bootstrap's own MarketHub is required")
        if clock is not hub._clock:  # noqa: SLF001 - the hub's fixed own clock, identity only
            raise TypeError("the hub's own monotonic clock is required")
        self.hub = hub
        self.clock = clock
        self.repository = repository
        self._owned = RepositoryClock(repository)

    def operating(self) -> OperatingFacts | None:
        """None: no AI, database, audit or malformed-response owner reports a fact yet."""
        return None

    def global_quality(self) -> GlobalQuality | None:
        """The hub's global verdict at its observed moment, or None when that moment is unknown."""
        now = self._owned.now_utc_ns()
        if now is None:
            return None
        verdict = self.hub.view.global_verdict()
        age = self.clock.monotonic_ns() - verdict.as_of_mono_ns
        if age < 0 or age > now:
            return None
        return GlobalQuality.of(verdict, as_of_utc_ns=now - age)


# Defining-module metadata only; these references confer no health or admission.
_NATIVE_OPERATING_CLASS = NativeOperatingReader
_NATIVE_OPERATING_LAYOUT = tuple(
    (base, tuple(vars(base).items())) for base in NativeOperatingReader.__mro__
)
_NATIVE_OPERATING_METHODS = tuple(
    (name, method, method.__code__, method.__globals__)
    for name, method in (
        ("__init__", NativeOperatingReader.__init__),
        ("operating", NativeOperatingReader.operating),
        ("global_quality", NativeOperatingReader.global_quality),
    )
)
