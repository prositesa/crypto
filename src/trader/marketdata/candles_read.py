"""FN1 chart reads over the original CandleStore and DATA-lane MarketRest.

Construct one service for the Core lifetime, shared by every portal peer/venue.
Bindings come from the original Universe: a reference symbol is not converted
into a venue symbol here. Stores remain owned by their original market loop;
this service reads them and never appends chart REST results to their series.

The global sub-cap is charged before the first await, without a lock across I/O.
The global LRU is namespaced by actual InstrumentKey; the existing pure policy
sees the selected instrument's keys within that shared bounded index. Closed
historical pages alone are cached. A failed or cancelled fetch keeps its charge.
The injected monotonic deadline is never restarted, and completed valid pages
are retained even when the caller has become too late to receive them.
"""

import asyncio
from collections import OrderedDict
from collections.abc import Sequence
from dataclasses import dataclass
from itertools import pairwise
from typing import cast

from pydantic import TypeAdapter

from trader.marketdata.candle_store import CandleStore, ExchangeClock, ExchangeNow
from trader_domain.admin_wire import MarketCandlesRequest
from trader_domain.candles import (
    Candle,
    CandleKind,
    CandleSource,
    Timeframe,
    bar_close_ms,
    bucket_open_ms,
    is_bar_closed,
    last_closed_open_ms,
)
from trader_domain.clock import NS_PER_MS, NS_PER_S, Clock
from trader_domain.contract_family import ContractVenue
from trader_domain.market_models import KlinePage
from trader_domain.market_ports import MarketRest
from trader_domain.portal_candle_reads import (
    DEFAULT_CHART_POLICY,
    EMPTY_CAP_STATE,
    CandlePageKey,
    ChartReadPolicy,
    PageCache,
    RateCapped,
    ServeCache,
    ServeStore,
    insert,
    plan_candle_read,
)
from trader_domain.portal_market_wire import MarketCandlesRequestV2
from trader_domain.risk_intent import ReferenceSymbol
from trader_domain.venues import InstrumentKey

_REFERENCE = TypeAdapter(ReferenceSymbol)
_MAX_NATIVE_NS = 2**63 - 1


class CandleReadUnavailableError(RuntimeError):
    """The original source, exchange clock or a coherent page is unavailable."""


@dataclass(frozen=True, slots=True)
class CandleReadBinding:
    """Actual Universe mapping and original owners, supplied once by composition.

    A missing normalized MarketRest stays None. In particular the native Bybit,
    OKX and Kraken adapters are not silently treated as Binance's KlinePage port.
    """

    instrument: InstrumentKey
    reference_symbol: str
    store: CandleStore | None
    rest: MarketRest | None
    exchange: ExchangeClock

    def __post_init__(self) -> None:
        if not isinstance(self.instrument, InstrumentKey):
            raise TypeError("the source binding needs an actual InstrumentKey")
        if self.instrument.segment is ContractVenue.COIN_M:
            raise ValueError("inverse products are outside the current portal scope")
        _REFERENCE.validate_python(self.reference_symbol, strict=True)
        if not callable(self.exchange):
            raise TypeError("the source binding needs its exchange clock")


@dataclass(frozen=True, slots=True)
class CandleReadPage:
    """An actual closed-bar read; no readiness, account or trading authority."""

    candles: tuple[Candle, ...]
    as_of_utc_ns: int


type _CacheKey = tuple[InstrumentKey, CandlePageKey]


def _remaining(clock: Clock, deadline_ns: int) -> int:
    if type(deadline_ns) is not int or deadline_ns < 1:
        raise ValueError("deadline_ns must be a positive monotonic nanosecond deadline")
    now = clock.monotonic_ns()
    if type(now) is not int or now < 0:
        raise ValueError("the monotonic clock must return nonnegative integer nanoseconds")
    remaining = deadline_ns - now
    if remaining <= 0:
        raise TimeoutError("the candle-read deadline has expired")
    return remaining


def _expected_open(page: CandlePageKey, exchange: ExchangeNow) -> int | None:
    if page.before_ms is None:
        return last_closed_open_ms(exchange.now_ms, page.tf, exchange.uncertainty_ms)
    return None if page.before_ms == 0 else bucket_open_ms(page.before_ms - 1, page.tf)


def _contiguous(candles: tuple[Candle, ...], timeframe: Timeframe) -> bool:
    return all(
        later.open_time_ms - earlier.open_time_ms == timeframe.milliseconds
        for earlier, later in pairwise(candles)
    )


def _store_page(
    binding: CandleReadBinding,
    page: CandlePageKey,
    expected: int | None,
    exchange: ExchangeNow,
) -> tuple[Candle, ...] | None:
    store, instrument = binding.store, binding.instrument
    if (
        store is None
        or expected is None
        or store.venue_of(instrument.symbol) is not instrument.segment
    ):
        return None
    if not is_bar_closed(bar_close_ms(expected, page.tf), exchange.now_ms, exchange.uncertainty_ms):
        return None
    # A short local window is not proof of the start of exchange history.
    candidates = tuple(
        bar for bar in store.closed(instrument.symbol, page.tf) if bar.open_time_ms <= expected
    )[-page.limit :]
    if len(candidates) != page.limit or candidates[-1].open_time_ms != expected:
        return None
    if not _contiguous(candidates, page.tf):
        return None
    if any(
        bar.symbol != instrument.symbol
        or bar.timeframe is not page.tf
        or bar.kind is not CandleKind.TRADE
        or not bar.closed
        or not is_bar_closed(bar.close_time_ms, exchange.now_ms, exchange.uncertainty_ms)
        for bar in candidates
    ):
        return None
    return candidates


def _rest_page(
    answer: KlinePage,
    binding: CandleReadBinding,
    page: CandlePageKey,
    exchange: ExchangeNow,
) -> CandleReadPage:
    end_ms = None if page.before_ms is None else page.before_ms - 1
    if (
        answer.venue is not binding.instrument.segment
        or answer.symbol != binding.instrument.symbol
        or answer.interval != page.tf.value
        or answer.requested_limit != page.limit
        or answer.end_ms != end_ms
    ):
        raise CandleReadUnavailableError("the REST answer does not identify the requested page")
    try:
        candles = tuple(
            Candle.from_bar(
                symbol=binding.instrument.symbol,
                timeframe=page.tf,
                kind=CandleKind.TRADE,
                source=CandleSource.REST,
                bar=bar,
                closed=True,
            )
            for bar in answer.bars
        )
    except ValueError as error:
        raise CandleReadUnavailableError("the REST bar is malformed") from error
    if not _contiguous(candles, page.tf) or any(
        (end_ms is not None and bar.open_time_ms > end_ms)
        or not is_bar_closed(bar.close_time_ms, exchange.now_ms, exchange.uncertainty_ms)
        for bar in candles
    ):
        raise CandleReadUnavailableError(
            "the REST page is incomplete, beyond its end or not closed"
        )
    return CandleReadPage(candles, answer.fetched_utc_ns)


class CandleReadService:
    """One event-loop owner, global browsing cap and global namespaced page LRU."""

    def __init__(
        self,
        clock: Clock,
        bindings: Sequence[CandleReadBinding],
        *,
        policy: ChartReadPolicy = DEFAULT_CHART_POLICY,
    ) -> None:
        if not isinstance(policy, ChartReadPolicy):
            raise TypeError("the chart service needs its validated ChartReadPolicy")
        sources = {binding.instrument: binding for binding in bindings}
        if len(sources) != len(bindings):
            raise ValueError("an instrument has exactly one original chart-source binding")
        self._clock, self._bindings, self._policy = clock, sources, policy
        self._cap = EMPTY_CAP_STATE
        self._cache: OrderedDict[_CacheKey, CandleReadPage] = OrderedDict()
        self._loop: asyncio.AbstractEventLoop | None = None

    @property
    def cached_pages(self) -> int:
        """The global retained page count; not a completeness or readiness signal."""
        return len(self._cache)

    def _own_loop(self) -> None:
        current = asyncio.get_running_loop()
        if self._loop is None:
            self._loop = current
        elif self._loop is not current:
            raise RuntimeError("the candle read service belongs to another event loop")

    def _index(self, instrument: InstrumentKey) -> PageCache:
        return PageCache(
            self._policy.page_cache,
            tuple(page for key, page in self._cache if key == instrument),
        )

    def _retain(self, cache_key: _CacheKey, result: CandleReadPage, *, page_closed: bool) -> None:
        instrument, page = cache_key
        # Reuse the original closed-page admission/LRU policy within this namespace.
        index, _ = insert(self._index(instrument), page, page_closed=page_closed)
        if page not in index.pages:
            return
        self._cache[cache_key] = result
        self._cache.move_to_end(cache_key)
        if len(self._cache) > self._policy.page_cache:
            self._cache.popitem(last=False)

    def deadline_after(self, wait_ns: int) -> int:
        """One admission deadline in this service's original monotonic domain.

        The server owner supplies its bounded request budget. This never reads
        host UTC/exchange time or accepts a deadline originating in browser JSON.
        """
        if type(wait_ns) is not int or not 0 < wait_ns <= _MAX_NATIVE_NS:
            raise ValueError("the owner request budget must be positive integer nanoseconds")
        now = self._clock.monotonic_ns()
        if type(now) is not int or not 0 <= now <= _MAX_NATIVE_NS - wait_ns:
            raise ValueError("the admission deadline must fit native monotonic nanoseconds")
        return now + wait_ns

    def completion_current(self, admitted_ns: int, deadline_ns: int) -> bool:
        """Recheck the original interval after projection and encoding, without renewing it."""
        if (
            type(admitted_ns) is not int
            or type(deadline_ns) is not int
            or not 0 <= admitted_ns < deadline_ns <= _MAX_NATIVE_NS
        ):
            return False
        finished_ns = self._clock.monotonic_ns()
        return type(finished_ns) is int and admitted_ns <= finished_ns < deadline_ns

    async def read_explicit(
        self, request: MarketCandlesRequestV2, *, deadline_ns: int
    ) -> CandleReadPage | RateCapped:
        """Resolve the wire's exact native key against the original Universe binding.

        Only composition supplies reference_symbol. The existing policy receives
        that bound reference, without asking the client to translate native symbols.
        """
        binding = self._bindings.get(request.instrument)
        if binding is None:
            raise CandleReadUnavailableError("the original chart source is not bound")
        policy_request = MarketCandlesRequest(
            v=1,
            request_id=request.request_id,
            verb="market.candles",
            symbol=binding.reference_symbol,
            tf=request.tf,
            before_ms=request.before_ms,
            limit=request.limit,
        )
        return await self.read(request.instrument, policy_request, deadline_ns=deadline_ns)

    async def read(
        self,
        instrument: InstrumentKey,
        request: MarketCandlesRequest,
        *,
        deadline_ns: int,
    ) -> CandleReadPage | RateCapped:
        """Read one validated portal request under the caller's immutable deadline.

        before_ms excludes that opening instant: the original REST end_ms is
        before_ms - 1. Before epoch zero the requested window is mathematically
        empty; no negative endpoint or invented history-completeness flag is used.
        """
        self._own_loop()
        _remaining(self._clock, deadline_ns)
        binding = self._bindings.get(instrument)
        if binding is None:
            raise CandleReadUnavailableError("the original chart source is not bound")
        if request.symbol != binding.reference_symbol:
            raise ValueError("the selected instrument does not match the reference symbol")
        page = CandlePageKey.from_request(request)
        if page.before_ms == 0:
            return CandleReadPage((), self._clock.now_utc_ns())
        exchange = binding.exchange()
        if exchange is None:
            raise CandleReadUnavailableError("the exchange clock is unavailable")
        expected = _expected_open(page, exchange)
        closed = (
            page.before_ms is not None
            and expected is not None
            and is_bar_closed(
                bar_close_ms(expected, page.tf), exchange.now_ms, exchange.uncertainty_ms
            )
        )
        stored = _store_page(binding, page, expected, exchange)
        cache_key = instrument, page
        plan = plan_candle_read(
            page,
            store_covers=stored is not None,
            page_closed=closed,
            cache=self._index(instrument),
            cap=self._cap,
            now_ms=self._clock.monotonic_ns() // NS_PER_MS,
            policy=self._policy,
        )
        if isinstance(plan, ServeStore):
            _remaining(self._clock, deadline_ns)
            return CandleReadPage(cast("tuple[Candle, ...]", stored), self._clock.now_utc_ns())
        if isinstance(plan, ServeCache):
            self._cache.move_to_end(cache_key)
            _remaining(self._clock, deadline_ns)
            return self._cache[cache_key]
        if isinstance(plan, RateCapped):
            _remaining(self._clock, deadline_ns)
            return plan
        if binding.rest is None:
            raise CandleReadUnavailableError("the normalized DATA-lane REST source is unavailable")
        remaining = _remaining(self._clock, deadline_ns)
        self._cap = plan.cap
        end_ms = None if page.before_ms is None else page.before_ms - 1
        async with asyncio.timeout(remaining / NS_PER_S):
            answer = await binding.rest.fetch_klines(
                instrument.segment, instrument.symbol, page.tf.value, page.limit, end_ms
            )
        # Recheck closure against the original clock; loss of it cannot create closed bars.
        current_exchange = binding.exchange()
        if current_exchange is None:
            raise CandleReadUnavailableError("the exchange clock is unavailable after the read")
        result = _rest_page(answer, binding, page, current_exchange)
        # Keep completed results, but never cache a page originally admitted as open/newest.
        self._retain(cache_key, result, page_closed=closed)
        _remaining(self._clock, deadline_ns)
        return result
