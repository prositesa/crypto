"""The metered REST port: the same seven reads, with the round trip of the small ones timed.

"Is the REST path to the exchange healthy, and how long does a small public read take?" The model
needs the median round trip of the last eight SMALL reads of each host (rule MD-07, the keys
``data.rest_rtt_warn_ms`` and ``data.rest_rtt_fail_ms``): a large answer (the listing, the
all-symbol mark prices, a page of klines) takes a download time that is not the round trip.
``MeteredRest`` wraps any ``MarketRest`` and records the elapsed time of the reads that are small
by construction into a ``RestRttWindow``, per host (``fapi`` for USD-M, ``dapi`` for COIN-M; the
two differ by a factor of about 1.8, LIVE 2026-10-10, so the model keeps one median per host). A
failed read records nothing: a REST path that has gone quiet turns UNKNOWN by the age of its
samples.

Owner document: MARKET_INTELLIGENCE.md section 11 (MD-07); research/binance.md BX-RL (the shared
    weight pool and the sizes of the answers); the Phase 3 design of 2026-10-10 (rule MD-07,
    decision D20 on the sizes of the bodies and task T13).
Filled in: Phase 3 (AR-P-03), READ SIDE ONLY. The multi-venue task MV0 (2026-10-16) makes every
    read refuse a Bybit or OKX segment before it starts (``venues.require_binance_segment``): this
    wrapper knows the two Binance hosts only.

Which reads are small (LIVE 2026-10-10, raw body sizes, D20): ``fetch_server_time`` (a few bytes),
``fetch_depth`` (at most about 42 KB at 1000 levels), ``fetch_trading_schedule`` (a few KB), and the
bulk reads of COIN-M (30 symbols, a few KB). Not small: any listing (1.15 MB for USD-M), the bulk
reads of USD-M (119 KB and 206 KB), klines (about 66 KB per page of 499 bars: over the 64 KiB
bound). Every call is passed through unchanged; the wrapper adds no retry, no cache and no wait.
"""

from typing import Final

from trader_domain.clock import NS_PER_MS, Clock
from trader_domain.contract_family import ContractVenue
from trader_domain.market_models import (
    BookTopBatch,
    KlinePage,
    Listing,
    MarkPriceBatch,
    TradingSchedule,
)
from trader_domain.market_ports import MarketRest
from trader_domain.market_quality import RestRttWindow
from trader_domain.order_book import DepthSnapshot
from trader_domain.venues import require_binance_segment

HOST_FAPI: Final = "fapi"
"""The name of the USD-M REST host in the round trip window."""
HOST_DAPI: Final = "dapi"
"""The name of the COIN-M REST host in the round trip window."""

_HOSTS: Final = {ContractVenue.USD_M: HOST_FAPI, ContractVenue.COIN_M: HOST_DAPI}


def host_name(venue: ContractVenue) -> str:
    """The name of the REST host that serves ``venue``.

    Raises:
        ValueError: ``venue`` is not a Binance segment (``venues.require_binance_segment``).
    """
    return _HOSTS[require_binance_segment(venue)]


class MeteredRest:
    """A ``MarketRest`` that times the small reads (see the module docstring)."""

    def __init__(self, inner: MarketRest, clock: Clock, window: RestRttWindow) -> None:
        """Wrap ``inner``; samples go to ``window`` with the time of ``clock``."""
        self._inner = inner
        self._clock = clock
        self._window = window
        self._samples = 0

    @property
    def samples(self) -> int:
        """How many round trips were recorded."""
        return self._samples

    @property
    def window(self) -> RestRttWindow:
        """The actual window fed by this wrapper; consumers must not wrap it again."""
        return self._window

    def _note(self, host: str, began_mono_ns: int) -> None:
        """Record the elapsed time since ``began_mono_ns`` as a round trip of ``host``."""
        now = self._clock.monotonic_ns()
        if self._window.add(host, now, max(0, now - began_mono_ns) / NS_PER_MS):
            self._samples += 1

    async def fetch_listing(self, venue: ContractVenue) -> Listing:
        """``exchangeInfo`` of one host (large: not timed)."""
        return await self._inner.fetch_listing(require_binance_segment(venue))

    async def fetch_depth(self, venue: ContractVenue, symbol: str, limit: int) -> DepthSnapshot:
        """A depth snapshot (small: timed)."""
        require_binance_segment(venue)
        began = self._clock.monotonic_ns()
        snapshot = await self._inner.fetch_depth(venue, symbol, limit)
        self._note(host_name(venue), began)
        return snapshot

    async def fetch_klines(
        self, venue: ContractVenue, symbol: str, timeframe: str, limit: int, end_ms: int | None
    ) -> KlinePage:
        """One page of klines (over the bound: not timed)."""
        return await self._inner.fetch_klines(
            require_binance_segment(venue), symbol, timeframe, limit, end_ms
        )

    async def fetch_book_tickers(self, venue: ContractVenue) -> BookTopBatch:
        """The best bid and ask of every symbol of a host (timed for COIN-M only)."""
        require_binance_segment(venue)  # before the read; a third segment is not COIN-M
        began = self._clock.monotonic_ns()
        batch = await self._inner.fetch_book_tickers(venue)
        if venue is ContractVenue.COIN_M:
            self._note(HOST_DAPI, began)
        return batch

    async def fetch_mark_prices(self, venue: ContractVenue) -> MarkPriceBatch:
        """The mark price of every symbol of a host (timed for COIN-M only)."""
        require_binance_segment(venue)  # before the read; a third segment is not COIN-M
        began = self._clock.monotonic_ns()
        batch = await self._inner.fetch_mark_prices(venue)
        if venue is ContractVenue.COIN_M:
            self._note(HOST_DAPI, began)
        return batch

    async def fetch_trading_schedule(self) -> TradingSchedule:
        """The sessions of the six TradFi market groups (small: timed, host ``fapi``)."""
        began = self._clock.monotonic_ns()
        schedule = await self._inner.fetch_trading_schedule()
        self._note(HOST_FAPI, began)
        return schedule

    async def fetch_server_time(self) -> int:
        """The exchange clock in milliseconds (tiny: timed, host ``fapi``)."""
        began = self._clock.monotonic_ns()
        moment = await self._inner.fetch_server_time()
        self._note(HOST_FAPI, began)
        return moment
