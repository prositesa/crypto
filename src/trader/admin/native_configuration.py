"""Original native configuration history for the consumed service startup.

No configuration verb or HUMAN/governance publisher is introduced. Historical
Settings are not current-LIVE authority. A current read requires the same Core
Writer generation and the caller's original deadline; missing observation stays
unavailable without blocking PAPER/read/protect/reduce implementations.
"""

from __future__ import annotations

# ruff: noqa: SLF001 -- Refusal-only exact native Store/financial/root identity.
import asyncio
from typing import TYPE_CHECKING

from trader.config.rows import ConfigRow
from trader.config.settings import Settings, build_settings
from trader.risk.durable_repository import DurableRiskRepository
from trader.store.repos.configuration import (
    ConfigurationUnavailableError,
    NativeConfigurationRepository,
)
from trader.store.runtime import ExecutionStoreRuntime
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_limits import RiskMethod

if TYPE_CHECKING:
    from trader.risk.memory_store import _Root
    from trader.store.connection import WriterConnection
    from trader.store.repos.configuration import ConfigurationCapture
    from trader.store.runtime import ConfigurationGeneration
    from trader.store.writer_thread import WriterThread


class ConfigurationHistoryAbsentError(ConfigurationUnavailableError):
    """No native original rows exist; no HUMAN/default approval is implied."""


class NativeConfigurationOwner:
    """One actual native history loader, bound only to its same financial owner."""

    def __init__(
        self, settings: Settings, store: ExecutionStoreRuntime, financial: DurableRiskRepository
    ) -> None:
        if (
            type(settings) is not Settings
            or type(store) is not ExecutionStoreRuntime
            or type(financial) is not DurableRiskRepository
        ):
            raise TypeError("NATIVE_CONFIGURATION_OWNERS_REQUIRED")
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            pass
        else:
            raise ConfigurationUnavailableError("CONFIGURATION_STARTUP_WORKER_REQUIRED")
        owner = store.core_writer
        if financial._store._writer is not owner or owner.clock is not store.clock:
            raise ConfigurationUnavailableError("CONFIGURATION_SAME_FINANCIAL_STORE_REQUIRED")
        source = NativeConfigurationRepository(owner)

        def capture(
            actual: WriterThread, writer: WriterConnection
        ) -> tuple[ConfigurationGeneration, ConfigurationCapture | None]:
            if actual is not owner:
                raise ConfigurationUnavailableError("CONFIGURATION_NATIVE_OWNER_CHANGED")
            before = store.configuration_generation(writer)
            current = source.capture()
            if store.configuration_generation(writer) != before:
                raise ConfigurationUnavailableError("CONFIGURATION_CAPTURE_CHANGED")
            return before, current

        generation, captured = store.startup_call(capture)
        if captured is None:
            raise ConfigurationHistoryAbsentError("CONFIGURATION_ORIGINAL_HISTORY_ABSENT")
        self._store, self._clock, self._financial = store, store.clock, financial
        self._source, self._capture, self._generation = source, captured, generation
        self._settings = build_settings(
            settings.bootstrap,
            tuple(ConfigRow.model_validate_json(raw, strict=True) for raw in captured.rows),
        )
        self._method = RiskMethod.from_values(self._settings.values)
        self._repository: DurableRiskRepository | None = None
        self._closed = False

    @property
    def historical_settings(self) -> Settings:
        """Detached original validated history; DATA, not a current permission."""
        return self._settings

    def bind(self, repository: DurableRiskRepository) -> None:
        if (
            self._closed
            or type(repository) is not DurableRiskRepository
            or repository is not self._financial
            or self._store._core is not self._capture.owner
            or self._store.clock is not self._clock
            or self._capture.owner.clock is not self._clock
        ):
            raise ConfigurationUnavailableError("CONFIGURATION_NATIVE_BINDING_CHANGED")
        if self._repository is not None:
            raise ConfigurationUnavailableError("CONFIGURATION_ALREADY_BOUND")
        self._repository = repository

    def read_for(
        self,
        repository: DurableRiskRepository,
        root: _Root,
        book: RiskBook,
        *,
        deadline_ns: int | None = None,
    ) -> tuple[RiskMethod, Settings]:
        del root  # Market/clock Root movement is not a configuration mutation.
        if book is not RiskBook.LIVE or not self._bound_current(repository):
            raise ConfigurationUnavailableError("CONFIGURATION_NATIVE_CURRENT_ROOT_CHANGED")
        if type(deadline_ns) is not int:
            raise ConfigurationUnavailableError("CONFIGURATION_CURRENT_GENERATION_UNAVAILABLE")
        observed = self._store.observe_configuration(self._generation, deadline_ns=deadline_ns)
        if (
            observed != self._generation
            or not self._bound_current(repository)
            or self._clock.monotonic_ns() >= deadline_ns
        ):
            raise ConfigurationUnavailableError("CONFIGURATION_CURRENT_GENERATION_UNAVAILABLE")
        return self._method, self._settings

    def _bound_current(self, repository: DurableRiskRepository) -> bool:
        """Recheck the borrowed owner on both sides of the bounded Writer observation."""
        return (
            not self._closed
            and repository is self._repository
            and not self._store._closed
            and self._store._core is self._capture.owner
            and self._store.clock is self._clock
        )

    def close(self) -> None:
        self._closed = True
