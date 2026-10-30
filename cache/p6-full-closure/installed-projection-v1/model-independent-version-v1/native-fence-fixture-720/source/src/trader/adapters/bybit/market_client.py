"""The Bybit public market REST port: the twelve reads of task MV7, each one unsigned GET.

Owner document: the multi-venue plan of 2026-10-16 (.cache/mv-design/PLAN.md task MV7, the line
    "market_client.py: the public REST port"; its tests line: "pagination by cursor"; section 4.2
    and section 5.1 laws 2, 12 and 13); ARCHITECTURE.md AR-D-06; the shared failure vocabulary of
    ``trader_domain.market_ports`` (``MarketRestError``, ``MarketRestFault``); the Binance market
    client, which is the model (``trader.adapters.binance.market_client``; not imported, contract
    AR-MV-INDEP).
Filled in: multi-venue task MV7, READ SIDE ONLY. The methods are named ``fetch_*`` because they
    read; the surface holds no write name (``trader.adapters.base.readonly``).

"Ask Bybit for public market data, pay for it from the one IP pool, and say exactly what went wrong
if it did not work." ``BybitMarketClient`` checks each request before it exists (a symbol that is
not a Bybit symbol, a limit outside the document's range, an interval Bybit does not know: refused
with REJECTED, nothing sent, nothing charged), sends one GET through ``BybitReadClient``, parses the
answer with ``parse_instruments`` and ``parse_market`` and maps every failure to the closed
vocabulary of ``MarketRestError``:

* HTTP 403 (the IP ban) and a request refused because the venue is DOWN are ``BANNED`` with the
  wait the ban still has (600 s at least): every Bybit REST call stops (VENUE_DOWN);
* HTTP 429, a rate-limit retCode and a running throttle are ``THROTTLED``; a request refused
  because the share or the pool of the window is spent is ``BUDGET_REFUSED``; all three carry
  ``retry_after_ns``;
* a parameter, key, time or region retCode (10001, 10002, 10009, 10024, ...) is ``REJECTED`` with
  the retCode as ``exchange_code``; a server retCode or HTTP 5XX is ``SERVER_ERROR``;
* a deadline is ``TIMEOUT``, a refused or reset connection ``UNREACHABLE``, and an answer that does
  not parse ``UNREADABLE`` (LIVE: an unknown path answers HTTP 404 with an EMPTY body).

The instrument list is read by CURSOR (``fetch_listing``): ``limit`` 1000, then ``cursor`` = the
``nextPageCursor`` of the page before, exactly as Bybit sent it, until it is empty. A cursor that
comes back twice, or more than ``MAX_LISTING_PAGES`` pages, is UNREADABLE: a walk never loops and
never stops early in silence. Every page is charged to the pool.

The venue's own clock decides which kline bar is closed (``parse_market.KLINE_SETTLE_MS`` after
the answer's ``time``): no host clock and no estimator is needed for that, and a bar that may still
move is held back. The host clock (``Clock``) only stamps when an answer was fetched.

Counters (G13): ``diagnostics()`` reports the answers that did not parse, the bulk rows left out,
the failed calls per fault and at most three printable samples. Not thread safe: one owner, the
asyncio loop of ``core``.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final

from trader.adapters.base.transport import FaultReason, TransportClosedError
from trader.adapters.bybit.budget import BudgetRefusal, RefusalReason
from trader.adapters.bybit.client import RULE_BUDGET_PREFIX, BybitReadClient
from trader.adapters.bybit.endpoints import (
    CATEGORY_PARAM,
    CURSOR_PARAM,
    END_PARAM,
    END_TIME_PARAM,
    FUNDING_HISTORY,
    INDEX_PRICE_KLINE,
    INSTRUMENTS,
    INSTRUMENTS_PAGE_LIMIT_MAX,
    INTERVAL_PARAM,
    INTERVAL_TIME_PARAM,
    KLINE,
    LIMIT_PARAM,
    MARK_PRICE_KLINE,
    OPEN_INTEREST,
    ORDERBOOK,
    RECENT_TRADE,
    RISK_LIMIT,
    SERVER_TIME,
    START_TIME_PARAM,
    SYMBOL_PARAM,
    SYSTEM_STATUS,
    TICKERS,
    BybitCategory,
    OpenInterestInterval,
    ReadEndpoint,
)
from trader.adapters.bybit.outcomes import RULE_IP_BAN
from trader.adapters.bybit.parse_instruments import (
    MAX_CURSOR_CHARS,
    BybitInstrumentsPage,
    BybitListing,
    assemble_listing,
    parse_instruments_page,
    segment_of,
)
from trader.adapters.bybit.parse_market import (
    BybitFundingPage,
    BybitKlinePage,
    BybitOpenInterestPage,
    BybitPublicTrade,
    BybitRiskLimits,
    BybitSystemStatus,
    BybitTicker,
    BybitTickerBatch,
    FundingRequest,
    KlineKind,
    KlineRequest,
    OpenInterestRequest,
    RecentTradeRequest,
    check_orderbook_limit,
    check_symbol,
    parse_funding_history,
    parse_kline_page,
    parse_open_interest,
    parse_orderbook,
    parse_recent_trades,
    parse_risk_limit,
    parse_server_time,
    parse_system_status,
    parse_tickers,
)
from trader.adapters.bybit.parsing import ParseFailure
from trader_domain.candles import Timeframe
from trader_domain.clock import NS_PER_S, Clock
from trader_domain.market_models import MAX_SAMPLES, safe_sample
from trader_domain.market_ports import MarketRestError, MarketRestFault
from trader_domain.order_book import DepthSnapshot
from trader_domain.outcomes import ExchangeReadError, OutcomeClass

MAX_LISTING_PAGES: Final = 10
"""Engineering bound, no document id: pages of one instrument walk at ``limit`` 1000 (LIVE
2026-10-15 the Trading list was one page of 906 rows, the Closed list two pages)."""
HTTP_SERVER_ERROR_FIRST: Final = 500

RULE_LOCAL_REFUSAL: Final = "local:request_not_sent"
RULE_TRANSPORT_CLOSED: Final = "transport:closed"
RULE_CURSOR_REPEATED: Final = "parse:cursor_repeated"
RULE_TOO_MANY_PAGES: Final = "parse:too_many_pages"

_TRANSPORT_PREFIX: Final = "transport:"
_RULE_PARTS_WITH_REASON: Final = 3
_FAULT_BY_RULE: Final = MappingProxyType(
    {
        RULE_IP_BAN: MarketRestFault.BANNED,
        f"{RULE_BUDGET_PREFIX}{RefusalReason.VENUE_DOWN.value}": MarketRestFault.BANNED,
        f"{RULE_BUDGET_PREFIX}{RefusalReason.THROTTLE_ACTIVE.value}": MarketRestFault.THROTTLED,
        f"{RULE_BUDGET_PREFIX}{RefusalReason.SHARE_SPENT.value}": MarketRestFault.BUDGET_REFUSED,
        f"{RULE_BUDGET_PREFIX}{RefusalReason.POOL_FULL.value}": MarketRestFault.BUDGET_REFUSED,
    }
)
"""The fault of a rule that decides it alone: the 403 ban and the budget's refusals."""
_UNREADABLE_REASONS: Final = frozenset(
    {
        FaultReason.MALFORMED_RESPONSE.value,
        FaultReason.RESPONSE_TOO_LARGE.value,
        FaultReason.UNSUPPORTED_CONTENT_ENCODING.value,
    }
)
_FAULT_BY_CLASS: Final = MappingProxyType(
    {
        OutcomeClass.RETRYABLE_FAILURE: MarketRestFault.SERVER_ERROR,
        OutcomeClass.REJECTED: MarketRestFault.REJECTED,
        OutcomeClass.AUTH_OR_CLOCK: MarketRestFault.REJECTED,
        OutcomeClass.STATE_CONFLICT: MarketRestFault.REJECTED,
        OutcomeClass.RATE_LIMITED: MarketRestFault.THROTTLED,
    }
)
_WAITING_FAULTS: Final = frozenset(
    {MarketRestFault.THROTTLED, MarketRestFault.BANNED, MarketRestFault.BUDGET_REFUSED}
)


@dataclass(frozen=True, slots=True)
class BybitReadDiagnostics:
    """What the market reads noticed since the client was built (G13): counters and samples."""

    unreadable_answers: int
    rejected_rows: int
    faults: Mapping[MarketRestFault, int]
    samples: tuple[str, ...]


def _transport_fault(rule: str) -> MarketRestFault:
    """The fault of a rule ``transport:<phase>:<reason>`` (``client.fault_outcome``)."""
    parts = rule.split(":")
    reason = parts[2] if len(parts) >= _RULE_PARTS_WITH_REASON else ""
    if reason == FaultReason.DEADLINE_EXPIRED.value:
        return MarketRestFault.TIMEOUT
    if reason in _UNREADABLE_REASONS:
        return MarketRestFault.UNREADABLE
    return MarketRestFault.UNREACHABLE


def fault_of(outcome_class: OutcomeClass, rule: str, http_status: int | None) -> MarketRestFault:
    """The fault vocabulary of the port for a classified outcome of the read pipeline."""
    by_rule = _FAULT_BY_RULE.get(rule)
    if by_rule is not None:
        return by_rule
    if rule.startswith(_TRANSPORT_PREFIX):
        return _transport_fault(rule)
    by_class = _FAULT_BY_CLASS.get(outcome_class)
    if by_class is not None:
        return by_class
    if http_status is not None and http_status >= HTTP_SERVER_ERROR_FIRST:
        return MarketRestFault.SERVER_ERROR
    return MarketRestFault.UNREADABLE


class BybitMarketClient:
    """The public market reads of one Bybit category. See the module docstring.

    ``read_client`` carries the settings (the category and the origin) and THE budget of the
    process; ``clock`` stamps when an answer was fetched (it decides nothing).
    """

    def __init__(self, read_client: BybitReadClient, *, clock: Clock) -> None:
        """Create the client. It makes no request until a method is called."""
        self._client = read_client
        self._clock = clock
        self._category = read_client.settings.category
        self._unreadable_answers = 0
        self._rejected_rows = 0
        self._faults: dict[MarketRestFault, int] = {}
        self._samples: list[str] = []

    @property
    def category(self) -> BybitCategory:
        """The category every read of this client asks for."""
        return self._category

    # -- the reads ---------------------------------------------------------------------------

    async def fetch_server_time(self) -> int:
        """The venue clock in milliseconds (``/v5/market/time``)."""
        payload = await self._get(SERVER_TIME)
        return self._whole(SERVER_TIME, lambda: parse_server_time(payload))

    async def fetch_system_status(self) -> BybitSystemStatus:
        """The maintenance entries Bybit announces (``/v5/system/status``)."""
        payload = await self._get(SYSTEM_STATUS)
        status = self._whole(SYSTEM_STATUS, lambda: parse_system_status(payload))
        self._count_rows(SYSTEM_STATUS, status.rejected, status.samples)
        return status

    async def fetch_instruments_page(
        self, *, cursor: str | None = None, limit: int = INSTRUMENTS_PAGE_LIMIT_MAX
    ) -> BybitInstrumentsPage:
        """One page of the instrument list; ``cursor`` is a ``nextPageCursor`` as Bybit sent it."""
        page_limit = self._local(INSTRUMENTS, lambda: _check_page_limit(limit))
        params = [(CATEGORY_PARAM, self._category.value), (LIMIT_PARAM, str(page_limit))]
        if cursor is not None:
            params.append((CURSOR_PARAM, self._local(INSTRUMENTS, lambda: _check_cursor(cursor))))
        payload = await self._get(INSTRUMENTS, tuple(params))
        as_of = self._clock.now_utc_ns()
        page = self._whole(
            INSTRUMENTS,
            lambda: parse_instruments_page(payload, category=self._category, as_of_utc_ns=as_of),
        )
        self._count_rows(INSTRUMENTS, page.rejected, page.samples)
        return page

    async def fetch_listing(self) -> BybitListing:
        """The whole instrument list of the category's segment, walked by cursor (``limit`` 1000).

        The walk ends at an empty ``nextPageCursor``. A cursor seen twice, or a walk of more than
        ``MAX_LISTING_PAGES`` pages, is UNREADABLE (the pages read so far are not returned).
        """
        segment = self._local(INSTRUMENTS, lambda: segment_of(self._category))
        pages = [await self.fetch_instruments_page()]
        seen: set[str] = set()
        while (cursor := pages[-1].next_cursor) is not None:
            if cursor in seen:
                raise self._fail(MarketRestFault.UNREADABLE, INSTRUMENTS.name, RULE_CURSOR_REPEATED)
            if len(pages) >= MAX_LISTING_PAGES:
                raise self._fail(MarketRestFault.UNREADABLE, INSTRUMENTS.name, RULE_TOO_MANY_PAGES)
            seen.add(cursor)
            pages.append(await self.fetch_instruments_page(cursor=cursor))
        as_of = self._clock.now_utc_ns()
        return self._whole(
            INSTRUMENTS, lambda: assemble_listing(pages, segment=segment, as_of_utc_ns=as_of)
        )

    async def fetch_tickers(self) -> BybitTickerBatch:
        """The tickers of every symbol of the category in ONE call (LIVE: 912 rows, 678 KB)."""
        payload = await self._get(TICKERS, ((CATEGORY_PARAM, self._category.value),))
        fetched = self._clock.now_utc_ns()
        batch = self._whole(
            TICKERS,
            lambda: parse_tickers(payload, category=self._category, fetched_utc_ns=fetched),
        )
        self._count_rows(TICKERS, batch.rejected, batch.samples)
        return batch

    async def fetch_ticker(self, symbol: str) -> BybitTicker:
        """The ticker of one symbol; the answer must hold exactly that symbol."""
        name = self._local(TICKERS, lambda: check_symbol(symbol))
        payload = await self._get(
            TICKERS, ((CATEGORY_PARAM, self._category.value), (SYMBOL_PARAM, name))
        )
        fetched = self._clock.now_utc_ns()
        batch = self._whole(
            TICKERS,
            lambda: parse_tickers(payload, category=self._category, fetched_utc_ns=fetched),
        )
        ticker = batch.get(name)
        if ticker is None or len(batch.tickers) != 1:
            raise self._unreadable(TICKERS, ParseFailure("list", "not_the_symbol_asked_for"))
        return ticker

    async def fetch_orderbook(self, symbol: str, limit: int) -> DepthSnapshot:
        """A book snapshot of ``limit`` levels a side (1 to 500); it remembers ``limit``."""
        name = self._local(ORDERBOOK, lambda: check_symbol(symbol))
        depth = self._local(ORDERBOOK, lambda: check_orderbook_limit(limit))
        payload = await self._get(
            ORDERBOOK,
            (
                (CATEGORY_PARAM, self._category.value),
                (SYMBOL_PARAM, name),
                (LIMIT_PARAM, str(depth)),
            ),
        )
        return self._whole(
            ORDERBOOK, lambda: parse_orderbook(payload, symbol=name, requested_limit=depth)
        )

    async def fetch_klines(
        self,
        symbol: str,
        timeframe: Timeframe,
        limit: int,
        end_ms: int | None = None,
        *,
        kind: KlineKind = KlineKind.TRADE,
    ) -> BybitKlinePage:
        """Closed bars of one timeframe, oldest first; ``end_ms`` pages backwards.

        ``kind`` is the trade, mark price or index price kline. The forming bar (and any bar the
        venue's answer time does not yet show as settled) is held back (``forming_dropped``).
        """
        endpoint = _KLINE_ENDPOINTS.get(kind, KLINE)
        request = self._local(
            endpoint,
            lambda: KlineRequest(
                kind=kind,
                category=self._category,
                symbol=symbol,
                timeframe=timeframe,
                limit=limit,
                end_ms=end_ms,
            ),
        )
        params = [
            (CATEGORY_PARAM, request.category.value),
            (SYMBOL_PARAM, request.symbol),
            (INTERVAL_PARAM, request.interval),
            (LIMIT_PARAM, str(request.limit)),
        ]
        if request.end_ms is not None:
            params.append((END_PARAM, str(request.end_ms)))
        payload = await self._get(endpoint, tuple(params))
        fetched = self._clock.now_utc_ns()
        return self._whole(
            endpoint,
            lambda: parse_kline_page(payload, request=request, fetched_utc_ns=fetched),
        )

    async def fetch_funding_history(
        self,
        symbol: str,
        limit: int,
        *,
        start_ms: int | None = None,
        end_ms: int | None = None,
    ) -> BybitFundingPage:
        """Funding settlements of one symbol, oldest first (limit 1 to 200)."""
        request = self._local(
            FUNDING_HISTORY,
            lambda: FundingRequest(
                category=self._category,
                symbol=symbol,
                limit=limit,
                start_ms=start_ms,
                end_ms=end_ms,
            ),
        )
        params = [
            (CATEGORY_PARAM, request.category.value),
            (SYMBOL_PARAM, request.symbol),
            (LIMIT_PARAM, str(request.limit)),
        ]
        if request.start_ms is not None:
            params.append((START_TIME_PARAM, str(request.start_ms)))
        if request.end_ms is not None:
            params.append((END_TIME_PARAM, str(request.end_ms)))
        payload = await self._get(FUNDING_HISTORY, tuple(params))
        return self._whole(FUNDING_HISTORY, lambda: parse_funding_history(payload, request=request))

    async def fetch_open_interest(
        self,
        symbol: str,
        interval: OpenInterestInterval,
        limit: int,
        *,
        cursor: str | None = None,
    ) -> BybitOpenInterestPage:
        """Open interest of one symbol, oldest first; ``cursor`` reads the next (older) page."""
        request = self._local(
            OPEN_INTEREST,
            lambda: OpenInterestRequest(
                category=self._category,
                symbol=symbol,
                interval=interval,
                limit=limit,
                cursor=cursor,
            ),
        )
        params = [
            (CATEGORY_PARAM, request.category.value),
            (SYMBOL_PARAM, request.symbol),
            (INTERVAL_TIME_PARAM, request.interval.value),
            (LIMIT_PARAM, str(request.limit)),
        ]
        if request.cursor is not None:
            params.append((CURSOR_PARAM, request.cursor))
        payload = await self._get(OPEN_INTEREST, tuple(params))
        return self._whole(OPEN_INTEREST, lambda: parse_open_interest(payload, request=request))

    async def fetch_risk_limit(self, symbol: str) -> BybitRiskLimits:
        """The risk-limit tiers of one symbol and their ``BracketTable`` (NOTIONAL basis)."""
        name = self._local(RISK_LIMIT, lambda: check_symbol(symbol))
        segment = self._local(RISK_LIMIT, lambda: segment_of(self._category))
        payload = await self._get(
            RISK_LIMIT, ((CATEGORY_PARAM, self._category.value), (SYMBOL_PARAM, name))
        )
        as_of = self._clock.now_utc_ns()
        return self._whole(
            RISK_LIMIT,
            lambda: parse_risk_limit(
                payload,
                category=self._category,
                symbol=name,
                segment=segment,
                as_of_utc_ns=as_of,
            ),
        )

    async def fetch_recent_trades(self, symbol: str, limit: int) -> tuple[BybitPublicTrade, ...]:
        """The latest public trades of one symbol, oldest first (limit 1 to 1000)."""
        request = self._local(
            RECENT_TRADE,
            lambda: RecentTradeRequest(category=self._category, symbol=symbol, limit=limit),
        )
        payload = await self._get(
            RECENT_TRADE,
            (
                (CATEGORY_PARAM, request.category.value),
                (SYMBOL_PARAM, request.symbol),
                (LIMIT_PARAM, str(request.limit)),
            ),
        )
        return self._whole(RECENT_TRADE, lambda: parse_recent_trades(payload, request=request))

    # -- what the reads noticed ----------------------------------------------------------------

    def diagnostics(self) -> BybitReadDiagnostics:
        """The counters and samples since the client was built. No request."""
        return BybitReadDiagnostics(
            unreadable_answers=self._unreadable_answers,
            rejected_rows=self._rejected_rows,
            faults=MappingProxyType(dict(self._faults)),
            samples=tuple(self._samples),
        )

    # -- internals ---------------------------------------------------------------------------

    def _note_sample(self, text: str) -> None:
        if len(self._samples) < MAX_SAMPLES:
            self._samples.append(safe_sample(text))

    def _count_rows(self, endpoint: ReadEndpoint, rejected: int, samples: tuple[str, ...]) -> None:
        self._rejected_rows += rejected
        for sample in samples:
            self._note_sample(f"{endpoint.name}: {sample}")

    def _fail(
        self,
        fault: MarketRestFault,
        operation: str,
        rule: str,
        *,
        http_status: int | None = None,
        retry_after_ns: int | None = None,
        asked_wait_s: int | None = None,
        exchange_code: int | None = None,
    ) -> MarketRestError:
        """Count one failed call and build its error (short, printable, no body, no URL)."""
        self._faults[fault] = self._faults.get(fault, 0) + 1
        message = safe_sample(f"{operation}: {fault.value} ({rule})")
        self._note_sample(message)
        return MarketRestError(
            fault,
            message,
            http_status=http_status,
            retry_after_ns=retry_after_ns,
            asked_wait_s=asked_wait_s,
            exchange_code=exchange_code,
        )

    def _local[T](self, endpoint: ReadEndpoint, check: Callable[[], T]) -> T:
        """``check()``, or a REJECTED error when it raises: nothing is sent, nothing charged."""
        try:
            return check()
        except (ValueError, TypeError) as error:
            raise self._fail(
                MarketRestFault.REJECTED, endpoint.name, f"{RULE_LOCAL_REFUSAL}: {error}"
            ) from None

    async def _get(
        self, endpoint: ReadEndpoint, params: tuple[tuple[str, str], ...] = ()
    ) -> object:
        try:
            return await self._client.get(endpoint, params)
        except ExchangeReadError as error:
            raise self._translate(endpoint, error) from None
        except TransportClosedError:
            raise self._fail(
                MarketRestFault.UNREACHABLE, endpoint.name, RULE_TRANSPORT_CLOSED
            ) from None

    def _translate(self, endpoint: ReadEndpoint, error: ExchangeReadError) -> MarketRestError:
        outcome = error.outcome
        fault = fault_of(outcome.outcome_class, outcome.rule, outcome.http_status)
        waiting = fault in _WAITING_FAULTS
        return self._fail(
            fault,
            endpoint.name,
            outcome.rule,
            http_status=outcome.http_status,
            retry_after_ns=self._wait_ns(endpoint, outcome.retry_after_s) if waiting else None,
            asked_wait_s=outcome.retry_after_s if waiting else None,
            exchange_code=outcome.exchange_code,
        )

    def _wait_ns(self, endpoint: ReadEndpoint, retry_after_s: int | None) -> int | None:
        """How long the budget would still refuse a request like this one.

        A trial admission either raises the refusal with its wait (a ban, a throttle the pipeline
        just started, a spent share) or succeeds and is given back at once (no await between the
        two, so nothing else can see it); then the ``Retry-After`` of the venue is the only hint.
        """
        budget = self._client.budget
        try:
            ticket = budget.admit(endpoint.lane)
        except BudgetRefusal as refusal:
            return refusal.retry_after_ns
        budget.refund(ticket)
        return None if retry_after_s is None else retry_after_s * NS_PER_S

    def _unreadable(self, endpoint: ReadEndpoint, failure: ParseFailure) -> MarketRestError:
        self._unreadable_answers += 1
        return self._fail(
            MarketRestFault.UNREADABLE,
            endpoint.name,
            f"parse:{failure.location}:{failure.reason}",
        )

    def _whole[T](self, endpoint: ReadEndpoint, build: Callable[[], T]) -> T:
        """The value ``build`` makes from an answer, or an UNREADABLE error when it cannot."""
        try:
            return build()
        except ParseFailure as failure:
            raise self._unreadable(endpoint, failure) from None
        except ValueError:
            raise self._unreadable(endpoint, ParseFailure("answer", "invalid_value")) from None


_KLINE_ENDPOINTS: Final = MappingProxyType(
    {
        KlineKind.TRADE: KLINE,
        KlineKind.MARK: MARK_PRICE_KLINE,
        KlineKind.INDEX: INDEX_PRICE_KLINE,
    }
)
"""The read of each kline kind."""


def _check_page_limit(limit: object) -> int:
    if type(limit) is not int or not 1 <= limit <= INSTRUMENTS_PAGE_LIMIT_MAX:
        raise ValueError(f"limit must be an int from 1 to {INSTRUMENTS_PAGE_LIMIT_MAX}")
    return limit


def _check_cursor(cursor: object) -> str:
    if (
        not isinstance(cursor, str)
        or not 0 < len(cursor) <= MAX_CURSOR_CHARS
        or not cursor.isascii()
        or not cursor.isprintable()
        or " " in cursor
    ):
        raise ValueError("a cursor is printable ASCII without white space")
    return cursor


__all__ = [
    "MAX_LISTING_PAGES",
    "RULE_CURSOR_REPEATED",
    "RULE_LOCAL_REFUSAL",
    "RULE_TOO_MANY_PAGES",
    "RULE_TRANSPORT_CLOSED",
    "BybitMarketClient",
    "BybitReadDiagnostics",
    "fault_of",
]
