"""Service lifetime around the lower original native configuration owner."""

from __future__ import annotations

from typing import TYPE_CHECKING

from trader.admin.native_configuration import NativeConfigurationOwner
from trader.store.repos.configuration import ConfigurationUnavailableError
from trader.sys.service.risk_wiring import DurableRiskPublication

if TYPE_CHECKING:
    from trader.config.settings import Settings
    from trader.risk.durable_repository import DurableRiskRepository
    from trader.risk.memory_store import _Root
    from trader.store.runtime import ExecutionStoreRuntime
    from trader_domain.risk_intent import RiskBook
    from trader_domain.risk_limits import RiskMethod


class NativeRuntimeConfiguration:
    """The service constructs and owns its actual lower native loader, once."""

    def __init__(
        self, settings: Settings, store: ExecutionStoreRuntime, financial: DurableRiskPublication
    ) -> None:
        if type(financial) is not DurableRiskPublication:
            raise ConfigurationUnavailableError("CONFIGURATION_NATIVE_FINANCIAL_OWNER_REQUIRED")
        self.native = NativeConfigurationOwner(settings, store, financial.repository)

    @property
    def historical_settings(self) -> Settings:
        return self.native.historical_settings

    def bind(self, repository: DurableRiskRepository) -> None:
        self.native.bind(repository)

    def read_for(
        self,
        repository: DurableRiskRepository,
        root: _Root,
        book: RiskBook,
        *,
        deadline_ns: int | None = None,
    ) -> tuple[RiskMethod, Settings]:
        return self.native.read_for(repository, root, book, deadline_ns=deadline_ns)

    def close(self) -> None:
        self.native.close()
