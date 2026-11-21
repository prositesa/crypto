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

from types import MemberDescriptorType

from trader.marketdata.session import MarketHub
from trader.risk.durable_repository import DurableRiskRepository, NativeFinancialStore
from trader.risk.inputs import RepositoryClock
from trader.risk.memory_store import NativeRiskRepository
from trader.store.repos.risk_publication import RiskPublicationRepository
from trader.store.runtime import (
    _NATIVE_OPERATING_STORE_HEALTH,
    _NATIVE_OPERATING_STORE_HEALTH_DEFINITION,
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
            original, code, globals_ = _NATIVE_OPERATING_STORE_HEALTH_DEFINITION
            if (
                _NATIVE_OPERATING_STORE_HEALTH is not original
                or original.__code__ is not code
                or original.__globals__ is not globals_
            ):
                raise ValueError("NATIVE_OPERATING_STORE_OWNER_CHANGED")
            snapshot = _NATIVE_OPERATING_STORE_HEALTH(store)
            if snapshot is None or snapshot[0] is not clock:
                raise ValueError("NATIVE_OPERATING_STORE_OWNER_CHANGED")
            self._store_core = snapshot[1]
            binding, binding_code, binding_globals = _NATIVE_OPERATING_STORE_BINDING_DEFINITION
            if (
                _NATIVE_OPERATING_STORE_BINDING is not binding
                or binding.__code__ is not binding_code
                or binding.__globals__ is not binding_globals
            ):
                raise ValueError("NATIVE_OPERATING_STORE_OWNER_CHANGED")
            if _NATIVE_OPERATING_STORE_BINDING(self) is None:
                raise ValueError("NATIVE_OPERATING_STORE_OWNER_CHANGED")

    def _store_health(self) -> NativeStoreHealth | None:  # noqa: PLR0911 -- All retained original owner/Code refusals precede value production.
        if self._store is None:
            return None
        original, code, globals_ = _NATIVE_OPERATING_STORE_HEALTH_DEFINITION
        if (
            _NATIVE_OPERATING_STORE_HEALTH is not original
            or original.__code__ is not code
            or original.__globals__ is not globals_
        ):
            return None
        snapshot = _NATIVE_OPERATING_STORE_HEALTH(self._store)
        repository = self.repository
        if (
            snapshot is None
            or snapshot[0] is not self.clock
            or snapshot[1] is not self._store_core
            or type(repository) is not DurableRiskRepository
        ):
            return None
        native = object.__getattribute__(repository, "__dict__").get("_store")
        if type(native) is not NativeFinancialStore:
            return None
        # This original frozen dataclass has slots, not an instance dict. An
        # original CPython member descriptor must belong to this exact class
        # and field before it is bound; a donated property is never invoked.
        slots = type.__getattribute__(NativeFinancialStore, "__dict__")
        writer_slot, source_slot = slots.get("_writer"), slots.get("_source")
        if (
            type(writer_slot) is not MemberDescriptorType
            or writer_slot.__objclass__ is not NativeFinancialStore
            or writer_slot.__name__ != "_writer"
            or type(source_slot) is not MemberDescriptorType
            or source_slot.__objclass__ is not NativeFinancialStore
            or source_slot.__name__ != "_source"
        ):
            return None
        source = source_slot.__get__(native, NativeFinancialStore)
        if (
            writer_slot.__get__(native, NativeFinancialStore) is not snapshot[1]
            or type(source) is not RiskPublicationRepository
            or object.__getattribute__(source, "__dict__").get("owner") is not snapshot[1]
        ):
            return None
        return snapshot

    def operating(self) -> OperatingFacts | None:
        """Known native Store outcomes and the AI-health producer's facts, else unknown."""
        original, code, globals_ = _NATIVE_OPERATING_STORE_BINDING_DEFINITION
        if (
            _NATIVE_OPERATING_STORE_BINDING is not original
            or original.__code__ is not code
            or original.__globals__ is not globals_
        ):
            return None
        snapshot = _NATIVE_OPERATING_STORE_BINDING(self)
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
        ("_store_health", NativeOperatingReader._store_health),  # noqa: SLF001 -- Defining-module original only.
    )
)
_NATIVE_OPERATING_STORE_BINDING = NativeOperatingReader._store_health  # noqa: SLF001
_NATIVE_OPERATING_STORE_BINDING_DEFINITION = (
    _NATIVE_OPERATING_STORE_BINDING,
    _NATIVE_OPERATING_STORE_BINDING.__code__,
    _NATIVE_OPERATING_STORE_BINDING.__globals__,
)
