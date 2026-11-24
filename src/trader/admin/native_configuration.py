"""Original native configuration history for the consumed service startup.

No configuration verb or HUMAN/governance publisher is introduced. Historical
Settings are not current-LIVE authority. The actual connection-owned generation
observer is a separate required producer; missing observation stays unavailable
without blocking existing PAPER/read/protect/reduce implementations.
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
        captured = source.capture()
        if captured is None:
            raise ConfigurationHistoryAbsentError("CONFIGURATION_ORIGINAL_HISTORY_ABSENT")
        self._store, self._clock, self._financial = store, store.clock, financial
        self._source, self._capture = source, captured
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
        self, repository: DurableRiskRepository, root: _Root, book: RiskBook
    ) -> tuple[RiskMethod, Settings]:
        if (
            self._closed
            or book is not RiskBook.LIVE
            or repository is not self._repository
            or repository._capture_root() is not root
            or self._store._closed
            or self._store._core is not self._capture.owner
            or self._store.clock is not self._clock
        ):
            raise ConfigurationUnavailableError("CONFIGURATION_NATIVE_CURRENT_ROOT_CHANGED")
        # Baseline hashes/stat equality alone cannot prove that no accepted own
        # config mutation or external commit occurred. Do not publish a guessed
        # current view while the native generation observer is absent.
        raise ConfigurationUnavailableError("CONFIGURATION_CURRENT_GENERATION_UNAVAILABLE")

    def close(self) -> None:
        self._closed = True
