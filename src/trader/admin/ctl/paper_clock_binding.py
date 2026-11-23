"""Native PAPER clock adapters registered by the service without an admin import cycle."""

from collections.abc import Callable, Mapping
from typing import Any, Protocol, TypeGuard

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


class NativePaperMarketBundle(Protocol):
    """Read-only composition contract; structural equality grants nothing."""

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


_clock_kind: type[object] | None = None
_clock_values: Callable[[object], dict[str, Any]] | None = None
_clock_reader: Callable[[Any], _OwnedExchangeTime] | None = None


def register_native_paper_clock(
    kind: type[object],
    values: Callable[[object], dict[str, Any]],
    reader: Callable[[Any], _OwnedExchangeTime],
) -> None:
    """Publish the service's clock adapters without an admin-to-service import."""
    global _clock_kind, _clock_values, _clock_reader
    _clock_kind, _clock_values, _clock_reader = kind, values, reader


def is_native_paper_market_bundle(value: object) -> TypeGuard[NativePaperMarketBundle]:
    return _clock_kind is not None and isinstance(value, _clock_kind)


def native_paper_market_bundle_values(value: object) -> dict[str, Any]:
    if not is_native_paper_market_bundle(value) or _clock_values is None:
        raise RuntimeError("PAPER_CLOCK_ORIGINAL_CONSTRUCTION_REQUIRED")
    return _clock_values(value)


def native_paper_market_owned_reader(value: object) -> _OwnedExchangeTime:
    if not is_native_paper_market_bundle(value) or _clock_reader is None:
        raise RuntimeError("PAPER_CLOCK_ORIGINAL_CONSTRUCTION_REQUIRED")
    return _clock_reader(value)


# SHIM-UNTIL-S17: older public-source consumers still import these forwarding names.
_original_is_native_paper_market_bundle = is_native_paper_market_bundle
_original_native_paper_market_bundle_values = native_paper_market_bundle_values
_original_native_paper_market_owned_reader = native_paper_market_owned_reader
