"""Native PAPER clock resource operations without process-wide registration."""

from collections.abc import Callable, Mapping
from typing import Any, Protocol, TypeGuard, runtime_checkable

from trader.adapters.base.transport import HttpTransport
from trader.adapters.binance.budget import WeightBudget
from trader.adapters.binance.client import ReadClient
from trader.adapters.binance.endpoints import HostKind
from trader.adapters.binance.market_client import BinanceMarketClient
from trader.adapters.binance.settings import BinanceReadSettings
from trader.admin.ctl.clock_service import _OwnedExchangeTime
from trader.marketdata.restmeter import MeteredRest
from trader.risk.native_paper import NativePaperRiskRepository
from trader_domain.clock import Clock
from trader_domain.clock_service import OwnedClockService, OwnedExchangeTime
from trader_domain.market_quality import RestRttWindow


@runtime_checkable
class NativePaperMarketBundle(Protocol):
    """Ordinary native/legacy routing port; resource operations enforce their lifetime."""

    _clock: Clock
    _raw_client: ReadClient
    _market: BinanceMarketClient
    _transport: HttpTransport
    _repository: NativePaperRiskRepository
    _settings: BinanceReadSettings
    _budgets: Mapping[HostKind, WeightBudget]
    _window: RestRttWindow

    @property
    def _reader(self) -> OwnedExchangeTime: ...

    @property
    def _handler(self) -> Callable[[], None]: ...

    @property
    def repository(self) -> NativePaperRiskRepository: ...

    @property
    def service(self) -> OwnedClockService: ...

    @property
    def exchange_time(self) -> OwnedExchangeTime: ...

    @property
    def market(self) -> BinanceMarketClient: ...

    @property
    def metered_rest(self) -> MeteredRest: ...

    def native_paper_market_bundle_values(self) -> dict[str, Any]: ...

    def native_paper_market_owned_reader(self) -> _OwnedExchangeTime: ...


def is_native_paper_market_bundle(value: object) -> TypeGuard[NativePaperMarketBundle]:
    return isinstance(value, NativePaperMarketBundle)


def native_paper_market_bundle_values(value: object) -> dict[str, Any]:
    if not is_native_paper_market_bundle(value):
        raise RuntimeError("PAPER_CLOCK_ORIGINAL_CONSTRUCTION_REQUIRED")
    return value.native_paper_market_bundle_values()


def native_paper_market_owned_reader(value: object) -> _OwnedExchangeTime:
    if not is_native_paper_market_bundle(value):
        raise RuntimeError("PAPER_CLOCK_ORIGINAL_CONSTRUCTION_REQUIRED")
    return value.native_paper_market_owned_reader()
