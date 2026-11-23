"""Native global operating facts for the risk collector: only what an actual owner reports.

The global feed verdict has a truthful owner, the bootstrap's own MarketHub. It is read on the
hub's monotonic clock and stamped on the repository's owned exchange-corrected clock, the same
projection the R12 diagnostic HubRiskInputs uses, so a stale or unpublished verdict stays the
hub's own UNKNOWN.

The optional actual Store supplies only its known integrity and committed audit-write outcomes
(P5 S1/7.8). No-store, closed and foreign owner observations remain unknown. AI availability and
the global malformed-response fact come from the one injected AI-health producer
(AI-HEALTH-PRODUCER-20261121); without one both stay unknown. Health DATA neither promises a
future write nor changes the original financial/entry checks.
"""

from trader.marketdata.session import MarketHub
from trader.risk.durable_repository import DurableRiskRepository, NativeFinancialStore
from trader.risk.inputs import RepositoryClock
from trader.risk.memory_store import NativeRiskRepository
from trader.store.repos.risk_publication import RiskPublicationRepository
from trader.store.runtime import (
    ExecutionStoreRuntime,
    NativeStoreHealth,
)
from trader_domain.ai_health import AiHealthPort, UnknownAiHealth
from trader_domain.clock import Clock
from trader_domain.risk_inputs import GlobalQuality, OperatingFacts


class NativeOperatingReader:
    """The ``OperatingReader`` of a native collector: the hub's verdict, unknown facts."""

    def __init__(
        self,
        hub: MarketHub,
        clock: Clock,
        repository: NativeRiskRepository,
        *,
        store: ExecutionStoreRuntime | None = None,
        ai: AiHealthPort | None = None,
    ) -> None:
        if type(hub) is not MarketHub:
            raise TypeError("the bootstrap's own MarketHub is required")
        if clock is not hub._clock:  # noqa: SLF001 - the hub's fixed own clock, identity only
            raise TypeError("the hub's own monotonic clock is required")
        self.hub = hub
        self.clock = clock
        self.repository = repository
        self.ai: AiHealthPort = UnknownAiHealth() if ai is None else ai
        self._owned = RepositoryClock(repository)
        self._store = store
        self._store_core: object | None = None
        if store is not None:
            if type(store) is not ExecutionStoreRuntime:
                raise TypeError("the bootstrap's actual native Store is required")
            snapshot = store.health_snapshot()
            if snapshot is None or snapshot[0] is not clock:
                raise ValueError("NATIVE_OPERATING_STORE_OWNER_CHANGED")
            self._store_core = snapshot[1]
            if self._store_health() is None:
                raise ValueError("NATIVE_OPERATING_STORE_OWNER_CHANGED")

    def _store_health(self) -> NativeStoreHealth | None:
        if self._store is None:
            return None
        snapshot = self._store.health_snapshot()
        repository = self.repository
        if (
            snapshot is None
            or snapshot[0] is not self.clock
            or snapshot[1] is not self._store_core
            or type(repository) is not DurableRiskRepository
        ):
            return None
        native = repository._store  # noqa: SLF001 -- Join the actual durable Writer.
        if type(native) is not NativeFinancialStore:
            return None
        source = native._source  # noqa: SLF001 -- Same publication owner as the Writer.
        if (
            native._writer is not snapshot[1]  # noqa: SLF001
            or type(source) is not RiskPublicationRepository
            or source.owner is not snapshot[1]
        ):
            return None
        return snapshot

    def operating(self) -> OperatingFacts | None:
        """Known native Store outcomes and the AI-health producer's facts, else unknown."""
        snapshot = self._store_health()
        if snapshot is None:
            return None
        now = self._owned.now_utc_ns()
        if now is None:
            return None
        statuses = (snapshot[2],) if snapshot[4] is None else (snapshot[2], snapshot[4])
        integrity = tuple(status[0] for status in statuses)
        audit = tuple(status[1] for status in statuses)
        ai = self.ai.facts()
        return OperatingFacts(
            as_of_utc_ns=now,
            ai_available=ai.ai_available,
            db_ok=False
            if False in integrity
            else True
            if all(value is True for value in integrity)
            else None,
            audit_ok=False
            if False in audit
            else True
            if all(value is True for value in audit)
            else None,
            malformed_ai_response=ai.malformed_ai_response,
        )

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


# SHIM-UNTIL-S17: runtime_inputs (S14) still imports these declaration shapes.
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
        ("_store_health", NativeOperatingReader._store_health),  # noqa: SLF001 -- Defining-module original only.
    )
)
_NATIVE_OPERATING_STORE_BINDING = NativeOperatingReader._store_health  # noqa: SLF001
