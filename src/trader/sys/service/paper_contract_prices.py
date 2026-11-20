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


_DIAG_N = [0]  # DIAG


def _diag_latest(context, key, reason, price=None):  # DIAG
    try:
        _diag_latest2(context, key, reason, price)
    except Exception as exc:  # noqa
        print("DIAG-A diag failed", repr(exc), flush=True)


def _diag_latest2(context, key, reason, price=None):  # DIAG
    if _DIAG_N[0] >= 6:
        return
    _DIAG_N[0] += 1
    import time as _t  # noqa
    from trader.marketdata import candle_store as _cs  # noqa
    store = context.candles
    sym = store._symbols.get(key.symbol)
    frame = None if sym is None else sym.frames[Timeframe.M1]
    held = None if frame is None else frame.contract_price
    forming = None if frame is None else frame.forming
    last = store.latest(key.symbol, Timeframe.M1) if sym is not None else None
    now_ms = _t.time_ns() // 1_000_000
    puts = {k: v for k, v in _cs._DIAG_PUT.items() if k[0] == key.symbol}
    stages = {k: v for k, v in _cs._DIAG_STAGE.items() if k[0] == key.symbol}
    print("DIAG-A latest None reason=", reason, "key=", key.symbol, "tracked=", sym is not None,
          "held=", None if held is None else (held[0].open_time_ms, held[0].closed, held[0].event_ms),
          "forming=", None if forming is None else forming.open_time_ms,
          "last_closed_open=", None if last is None else last.open_time_ms,
          "now_ms=", now_ms, "now_minute_open=", now_ms // 60000 * 60000,
          "puts(sym,kind,open)->n=", sorted(puts.items())[-6:], "stages=", stages,
          "price=", None if price is None else (price.connection, price.generation, price.open_time_ms), flush=True)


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
            _diag_latest(context, key, "witness_none" if witness is None else "stamp_mismatch")  # DIAG
            return None
        price = witness[0]
        if not _price_scope(context.repository["_root"].market, key, price):
            _diag_latest(context, key, "price_scope", price)  # DIAG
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
