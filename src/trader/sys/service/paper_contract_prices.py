"""Borrowed original raw1m PRICE publications, never bars or an ENTRY grant.

The existing stream's close-so-far is only a scalar input to PaperMarket. No
forming Candle enters a decision history, and no lookup renews its receipt.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, cast

from trader.admin.ctl.market_source import _CONTRACT_SOURCE_CONTEXT, BinanceMarketSource
from trader.admin.ctl.paper_clock_binding import native_paper_market_bundle_values
from trader.risk.market_source import _market_blocked
from trader_domain.candles import Timeframe
from trader_domain.clock import SystemClock
from trader_domain.market_quality import LinkPhase
from trader_domain.market_source import MarketSeriesSource, _SourceFamily
from trader_domain.paper_ports import PaperContractPrint
from trader_domain.venues import InstrumentKey

if TYPE_CHECKING:
    from trader.admin.ctl.market_source import _ContractSourceContext
    from trader.risk.market_source import _OwnedMarket
    from trader.sys.service.paper_clock import NativePaperClockBundle
    from trader_domain.market_source import OwnedContractPrice


class PaperContractPriceUnavailableError(ValueError):
    """The bound native price source is absent, foreign or closed."""


@dataclass(frozen=True, slots=True)
class _Origin:
    source: BinanceMarketSource
    bundle: NativePaperClockBundle
    clock: SystemClock


def _context(source: BinanceMarketSource) -> _ContractSourceContext:
    context = _CONTRACT_SOURCE_CONTEXT(source)
    if context is None:
        raise PaperContractPriceUnavailableError("PAPER_CONTRACT_ORIGINAL_SOURCE_REQUIRED")
    return context


def _price_scope(
    market: _OwnedMarket | None, key: InstrumentKey, price: OwnedContractPrice
) -> bool:
    """The price is the one the current Root installed, on a live serving connection.

    Its candle binding, price scope, instrument and connection are not closed.
    """
    if (
        market is None
        or market.observations.series_source is not MarketSeriesSource.NATIVE
        or price.key != key
        or price.connection is None
        or price.generation is None
    ):
        return False
    row = market.observations.series.get((key, Timeframe.M1))
    connection = market.observations.connections.get(price.connection)
    if (
        row is None
        or row.contract_price is not price
        or key not in market.observations.instruments
        or connection is None
        or connection.generation != price.generation
        or connection.facts.phase is not LinkPhase.LIVE
    ):
        return False
    scopes = (
        (_SourceFamily.CANDLE_BINDING, ("SOURCE",)),
        (_SourceFamily.CANDLE_BINDING, ("HANDLER",)),
        (_SourceFamily.SERIES, (key.symbol, "CONTRACT_PRICE")),
        (_SourceFamily.INSTRUMENT, (key.symbol,)),
        (_SourceFamily.CONNECTION, (price.connection,)),
    )
    return not any(_market_blocked(market, family, scope) for family, scope in scopes)


class NativePaperContractPrices:
    """One reader of the bound PAPER Source's issued raw 1m prices; close() ends it."""

    __slots__ = ("__weakref__", "_origin")  # The financial source borrows it weakly.

    def __init__(
        self, source: BinanceMarketSource, *, clock_bundle: NativePaperClockBundle
    ) -> None:
        context = _context(source)
        values = native_paper_market_bundle_values(clock_bundle)
        clock = values["_clock"]
        if (
            context.source.get("_bundle") is not clock_bundle
            or context.repository_owner is not values["_repository"]
            or type(clock) is not SystemClock
            or context.hub.get("_clock") is not clock
        ):
            raise PaperContractPriceUnavailableError("PAPER_CONTRACT_ONE_NATIVE_CLOCK_REQUIRED")
        self._origin: _Origin | None = _Origin(source, clock_bundle, cast("SystemClock", clock))

    def _require(self) -> _Origin:
        origin = self._origin
        if origin is None:
            raise PaperContractPriceUnavailableError("PAPER_CONTRACT_ORIGINAL_OWNER_REQUIRED")
        return origin

    def latest(self, key: InstrumentKey) -> PaperContractPrint | None:
        origin = self._require()
        if type(key) is not InstrumentKey:
            raise PaperContractPriceUnavailableError("PAPER_CONTRACT_EXACT_KEY_REQUIRED")
        context = _context(origin.source)
        witness = context.candles._contract_published(key.symbol)  # noqa: SLF001 - fixed native producer/controller private protocol
        if witness is None or context.binding_stamp != witness[2]:
            print("DIAG-CP latest None witness_none=", witness is None, "stamp_ne=", witness is not None and context.binding_stamp != witness[2], "binding_stamp=", repr(context.binding_stamp)[:80], "witness_stamp=", None if witness is None else repr(witness[2])[:80], flush=True)  # DIAG
            return None
        price = witness[0]
        if not _price_scope(context.repository["_root"].market, key, price):
            _dm = context.repository["_root"].market  # DIAG
            _drow = None if _dm is None else _dm.observations.series.get((key, Timeframe.M1))
            _dconn = None if _dm is None or price.connection is None else _dm.observations.connections.get(price.connection)
            print("DIAG-CP latest None scope market_none=", _dm is None, "native=", None if _dm is None else _dm.observations.series_source, "key_ne=", price.key != key, "conn_none=", price.connection is None, "gen_none=", price.generation is None, "row_none=", _drow is None, "row_price_is=", None if _drow is None else _drow.contract_price is price, "row_cp_none=", None if _drow is None else _drow.contract_price is None, "row_cp=", None if _drow is None or _drow.contract_price is None else (_drow.contract_price.open_time_ms, _drow.contract_price.event_ms, _drow.contract_price.closed, str(_drow.contract_price.price)), "witness=", (price.open_time_ms, price.event_ms, price.closed, str(price.price)), "row_price_eq=", None if _drow is None else _drow.contract_price == price, "instrument_in=", None if _dm is None else key in _dm.observations.instruments, "conn_found=", _dconn is not None, "gen_eq=", None if _dconn is None else _dconn.generation == price.generation, "phase=", None if _dconn is None else _dconn.facts.phase, "blocked=", None if _dm is None else [str(f) + ":" + repr(sc) for f, sc in ((_SourceFamily.CANDLE_BINDING, ("SOURCE",)), (_SourceFamily.CANDLE_BINDING, ("HANDLER",)), (_SourceFamily.SERIES, (key.symbol, "CONTRACT_PRICE")), (_SourceFamily.INSTRUMENT, (key.symbol,)), (_SourceFamily.CONNECTION, (price.connection,))) if _market_blocked(_dm, f, sc)], flush=True)  # DIAG
            return None
        return PaperContractPrint(
            key=key,
            price=price.price,
            event_ms=price.event_ms,
            received_mono_ns=price.received_mono_ns,
        )

    def require_source(
        self, source: BinanceMarketSource, *, clock_bundle: NativePaperClockBundle
    ) -> None:
        origin = self._require()
        if origin.source is not source or origin.bundle is not clock_bundle:
            raise PaperContractPriceUnavailableError("PAPER_CONTRACT_EXPECTED_SOURCE_REQUIRED")
        _context(origin.source)

    def close(self) -> None:
        self._require()
        self._origin = None
