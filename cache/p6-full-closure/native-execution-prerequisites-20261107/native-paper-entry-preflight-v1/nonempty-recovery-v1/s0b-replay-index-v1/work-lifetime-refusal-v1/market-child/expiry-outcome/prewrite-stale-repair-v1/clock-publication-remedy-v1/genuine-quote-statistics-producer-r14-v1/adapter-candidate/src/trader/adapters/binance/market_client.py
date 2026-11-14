"""The market REST client: the seven public reads of ``MarketRest`` for both Binance futures hosts.

Phase 4 (AR-P-04, task R3) adds ONE read beside the port, ``fetch_instrument_risk``: the same
``exchangeInfo`` row, budget and error mapping, parsed into the instrument filters of the risk
engine (``parse_instrument_risk``). No row, no endpoint and no signed read is added.

"Ask the exchange for public market data, pay for it from the one shared pool, and say exactly what
went wrong if it did not work." ``BinanceMarketClient`` implements the L0 port
``trader_domain.market_ports.MarketRest`` over the read pipeline of Phase 2 (``ReadClient``): it
chooses the endpoint row from ``market_endpoints`` (the weight follows the ``limit``), sends one
unsigned GET, parses the answer with ``parse_market_rest`` and maps every failure to the closed
vocabulary of ``MarketRestError``. It sends nothing but public GETs, never signs, never retries and
never sleeps: whether and when to ask again is the decision of the hub, under the budget.

Owner document: ARCHITECTURE.md AR-D-06 (a request in, a response or a fault out), EXECUTION.md 12
(the rate-limit budget, lane DATA), research/binance.md BX-RL-01 to BX-RL-03 (one pool, 429, 418),
BX-ERR-01 to BX-ERR-08 (the outcome classes); the Phase 3 design of 2026-10-10 (decisions D1, D11,
D13, D20 to D23, task T8 and the review hand-off H2-F6).
Filled in: Phase 3 (AR-P-03), READ SIDE ONLY. The methods are named ``fetch_*`` because they read.

One pool. USD-M (``fapi``) and COIN-M (``dapi``) share ONE IP weight pool of 2400 per minute
(binance.md fact 9, LIVE: one counter across hosts). The composition root builds the budgets once
(``adapter.default_budgets``) and hands the SAME objects to ``BinanceAdapter`` and to the
``ReadClient`` of this client, so that an admission on one lowers the headroom of the other and a
429 or a ban seen by one is seen by both. A call that FAILED is still charged and is never
refunded: a keyless ``historicalTrades`` cost 200 weight although it answered 401, and a 400 costs
1. The only refund that exists is the one of the read pipeline for a request that never left the
machine (a CONNECT fault, a local refusal).

Failures (``MarketRestFault``): HTTP 418 is ``BANNED`` and HTTP 429 or 403 (the WAF limit, which
the pipeline treats like a 429) is ``THROTTLED``, both with ``retry_after_ns`` read from the budget
that the pipeline told (a 429 without ``Retry-After`` still has the default wait); a refusal by the
budget is ``BANNED``, ``THROTTLED`` or ``BUDGET_REFUSED`` with the budget's own wait, and nothing
was sent;
a code such as ``-1121`` (invalid symbol) on an HTTP 4XX is ``REJECTED``; a deadline is ``TIMEOUT``,
a refused or reset connection ``UNREACHABLE``; HTTP 5XX and the retryable codes are
``SERVER_ERROR``; an answer that does not parse is ``UNREADABLE``, and so is an HTML page: a removed
path answers 404 with a CloudFront HTML body (LIVE), which is an unreadable answer and never a crash
or a success. A request that is wrong before it is sent (a ``limit`` that is not one of the allowed
values, a symbol with odd characters, an interval that is not one of the eight) is ``REJECTED`` with
nothing sent and nothing charged. The message is short, printable and carries only fixed rule codes.

Klines and the forming bar. The last row of an unbounded ``klines`` answer is the FORMING bar (LIVE:
its close time is in the future). The client cuts it with ``candles.drop_forming_bar``, using the
exchange time read BEFORE the request was sent (a bar that closed after that moment may have been
formed when the exchange built the answer, so it is held back; the caller asks again), and the
uncertainty of that estimate. The exchange time comes from an injected source
(``ExchangeNowSource``; ``exchange_now_from_owned`` builds one from the clock estimator). A
source that cannot tell makes the call fail BEFORE anything is sent (``BUDGET_REFUSED``, the closest
word of the vocabulary: nothing was sent, retry later).

The closed set is a runtime fact (T8 review F2): ``_get`` sends only a row that is, by IDENTITY,
a member of ``MARKET_ENDPOINTS``, and refuses any other (``RULE_NOT_IN_TABLE``) before the budget is
touched. A static scan for the paths of ``historicalTrades``, ``aggTrades`` and the like can be
dodged by a split string or an f-string; a row that is not in the table cannot be dodged.

Counters (G13): ``diagnostics()`` reports how many answers could not be parsed, how many bulk rows
were left out, how many calls failed per fault, and at most three printable samples.

Not thread safe: one owner, the asyncio loop of ``core``.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from types import FunctionType, MappingProxyType, MemberDescriptorType, MethodType, ModuleType
from typing import Any, Final

from pydantic import TypeAdapter, ValidationError

from trader.adapters.base.transport import FaultReason, TransportClosedError
from trader.adapters.binance.adapter import SYMBOL_EXTRA_CHARS
from trader.adapters.binance.budget import BudgetRefusal, RefusalReason, WeightBudget
from trader.adapters.binance.client import RULE_BUDGET_PREFIX, ReadClient, _ObservedJson
from trader.adapters.binance.endpoints import SERVER_TIME, HostKind, ReadEndpoint
from trader.adapters.binance.funding_budget import reserve_funding_request
from trader.adapters.binance.market_endpoints import (
    COIN_M_FUNDING_HISTORY,
    END_TIME_PARAM,
    INTERVAL_PARAM,
    LIMIT_PARAM,
    MARKET_ENDPOINTS,
    START_TIME_PARAM,
    SYMBOL_PARAM,
    TRADING_SCHEDULE,
    USD_M_FUNDING_HISTORY,
    USD_M_QUOTE_STATISTICS_24H,
    book_ticker_endpoint,
    depth_endpoint,
    exchange_info_endpoint,
    klines_endpoint,
    mark_price_klines_endpoint,
    premium_index_endpoint,
)
from trader.adapters.binance.parse_instrument_risk import parse_instrument_risk
from trader.adapters.binance.parse_mark_price_klines import parse_mark_price_klines
from trader.adapters.binance.parse_market import parse_server_time
from trader.adapters.binance.parse_market_rest import (
    Parsed,
    parse_book_tickers_all,
    parse_coin_m_funding_history,
    parse_depth_snapshot,
    parse_klines,
    parse_listing,
    parse_mark_prices,
    parse_trading_schedule,
    parse_usdm_funding_history,
    parse_usdm_quote_statistics_24h,
)
from trader.adapters.binance.parsing import ParseFailure
from trader_domain.candles import drop_forming_bar, is_bar_closed, parse_timeframe
from trader_domain.clock import (
    NS_PER_MS,
    NS_PER_S,
    Clock,
    ClockOffsetUnavailableError,
)
from trader_domain.clock_service import OwnedExchangeTime
from trader_domain.contract_family import ContractVenue
from trader_domain.exchange_models import Symbol
from trader_domain.funding_history import (
    FundingHistoryObservation,
    FundingHistoryPage,
    FundingHistoryRequest,
)
from trader_domain.mark_price_klines import MarkPriceKlinePage
from trader_domain.market_models import (
    MAX_INT64,
    MAX_SAMPLES,
    BookTopBatch,
    KlinePage,
    Listing,
    MarkPriceBatch,
    QuoteStatistics24hObservation,
    TradingSchedule,
    UsdMQuoteStatistics24h,
    safe_sample,
)
from trader_domain.market_ports import MarketRestError, MarketRestFault
from trader_domain.market_source import (
    MarketControlKind,
    _ProducerInvocation,
    _SourceFamily,
    _SourceOperations,
)
from trader_domain.order_book import DepthSnapshot
from trader_domain.outcomes import HTTP_TEAPOT_BAN, ExchangeReadError, OutcomeClass
from trader_domain.risk_inputs import InstrumentRiskListing
from trader_domain.usdm_funding_history import (
    UsdFundingHistoryObservation,
    UsdFundingHistoryPage,
    UsdFundingHistoryRequest,
)

HTTP_SERVER_ERROR_FIRST: Final = 500
"""The first HTTP status that is a server error (5XX)."""
HTTP_WAF_LIMIT: Final = 403
"""BX-ERR-01: the WAF limit. The read pipeline starts a back-off for it like for a 429."""

RULE_NO_EXCHANGE_CLOCK: Final = "local:exchange_clock_unusable"
RULE_LOCAL_REFUSAL: Final = "local:request_not_sent"
RULE_TRANSPORT_CLOSED: Final = "transport:closed"
RULE_NOT_IN_TABLE: Final = "local:endpoint_not_in_table"
CLOCK_RETRY_NS: Final = NS_PER_S
"""Engineering bound, no document id: the wait suggested when the exchange clock cannot be told.
The estimator needs a measuring round (``/fapi/v1/time``); one second is a lower bound."""

_RISK_TERMINAL_ARITY: Final = 2  # Native terminal: invocation and parsed listing.
_RULE_PARTS_WITH_REASON: Final = 3
_TRANSPORT_PREFIX: Final = "transport:"
_RULE_BAN: Final = f"{RULE_BUDGET_PREFIX}{RefusalReason.BAN_ACTIVE.value}"
_RULE_THROTTLE: Final = f"{RULE_BUDGET_PREFIX}{RefusalReason.THROTTLE_ACTIVE.value}"
_RULE_CAP: Final = f"{RULE_BUDGET_PREFIX}{RefusalReason.WEIGHT_CAP.value}"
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
    }
)
"""The fault of a class that decides it alone (the rest depends on the status or the rule)."""
_WAITING_FAULTS: Final = frozenset(
    {MarketRestFault.THROTTLED, MarketRestFault.BANNED, MarketRestFault.BUDGET_REFUSED}
)
"""The faults that carry a ``retry_after_ns``."""
_SYMBOL: Final = TypeAdapter(Symbol)


@dataclass(frozen=True, slots=True)
class ExchangeNow:
    """The best estimate of the exchange clock at one instant, with its half-width.

    ``now_ms`` is host UTC plus the estimated offset (``OffsetEstimate.offset_ns``, exchange minus
    host); ``uncertainty_ms`` is the estimator's uncertainty rounded UP to whole milliseconds (LIVE
    2026-10-10 about 147 ms on the user's link).
    """

    now_ms: int
    uncertainty_ms: int

    def __post_init__(self) -> None:
        """Refuse a reading that is not two non-negative integers."""
        for value in (self.now_ms, self.uncertainty_ms):
            if type(value) is not int or not 0 <= value <= MAX_INT64:
                raise ValueError("an exchange time reading is two non-negative integers")


type ExchangeNowSource = Callable[[], ExchangeNow]
"""Reads the exchange clock now; raises ``ClockOffsetUnavailableError`` when it cannot be told."""


def exchange_now_from_owned(clock: Clock, reader: OwnedExchangeTime) -> ExchangeNowSource:
    """An ``ExchangeNowSource`` over the owned clock reader (the one the rest of the program uses).

    The returned function raises ``ClockOffsetUnavailableError`` when the estimator has no usable
    sample (never measured, invalidated, stale, or the uncertainty is at its cap).
    """

    def read() -> ExchangeNow:
        estimate = reader.estimate()
        if (
            not estimate.usable_for_signing
            or estimate.offset_ns is None
            or estimate.uncertainty_ns is None
        ):
            raise ClockOffsetUnavailableError(
                "no usable clock offset: " + ", ".join(reason.value for reason in estimate.reasons)
            )
        now_ns = clock.now_utc_ns() + estimate.offset_ns
        uncertainty_ms = (estimate.uncertainty_ns + NS_PER_MS - 1) // NS_PER_MS
        return ExchangeNow(now_ms=now_ns // NS_PER_MS, uncertainty_ms=uncertainty_ms)

    return read


@dataclass(frozen=True, slots=True)
class MarketReadDiagnostics:
    """What the market reads noticed since the client was built (G13): counters and samples.

    ``unreadable_answers`` counts answers that arrived and did not parse; ``rejected_rows`` the rows
    of bulk answers that were left out; ``faults`` the failed calls per ``MarketRestFault`` (only
    the faults that happened); ``samples`` at most three printable, shortened notes of the first
    things that went wrong.
    """

    unreadable_answers: int
    rejected_rows: int
    faults: Mapping[MarketRestFault, int]
    samples: tuple[str, ...]


def _checked_symbol(symbol: object) -> str:
    """``symbol`` if it is a valid exchange symbol to send; nothing is sent for another.

    Letters, digits (also non-ASCII ones, BX-ENV-07), ``_`` or ``-``, so that no character with a
    meaning in a query string ever travels.

    Raises:
        ValueError: it is not such a symbol.
    """
    try:
        checked = _SYMBOL.validate_python(symbol, strict=True)
    except ValidationError:
        raise ValueError("not a valid exchange symbol") from None
    if not all(char.isalnum() or char in SYMBOL_EXTRA_CHARS for char in checked):
        raise ValueError("not a valid exchange symbol")
    return checked


def _venue(venue: object) -> ContractVenue:
    if not isinstance(venue, ContractVenue):
        raise TypeError("venue is not a contract venue")
    return venue


def _end_time(end_ms: object) -> int | None:
    if end_ms is None:
        return None
    if type(end_ms) is not int or not 0 < end_ms <= MAX_INT64:
        raise ValueError("end_ms is not a positive integer")
    return end_ms


def _interval(timeframe: object) -> str:
    frame = parse_timeframe(timeframe)
    if frame is None:
        raise ValueError("interval is not one of the eight kline intervals")
    return frame.value


def _transport_fault(rule: str) -> MarketRestFault:
    """The fault of a rule ``transport:<phase>[:<reason>]`` (see ``client.fault_outcome``)."""
    parts = rule.split(":")
    reason = parts[2] if len(parts) >= _RULE_PARTS_WITH_REASON else ""
    if reason == FaultReason.DEADLINE_EXPIRED.value:
        return MarketRestFault.TIMEOUT
    if reason in _UNREADABLE_REASONS:
        return MarketRestFault.UNREADABLE
    return MarketRestFault.UNREACHABLE


def _budget_fault(rule: str, http_status: int | None) -> MarketRestFault | None:
    """The fault of a ban, a throttle or a cap, from the rule or the HTTP status; else None."""
    if rule == _RULE_BAN or http_status == HTTP_TEAPOT_BAN:
        return MarketRestFault.BANNED
    if rule == _RULE_THROTTLE or http_status == HTTP_WAF_LIMIT:
        return MarketRestFault.THROTTLED
    if rule == _RULE_CAP:
        return MarketRestFault.BUDGET_REFUSED
    return None


def _fault_of(outcome_class: OutcomeClass, rule: str, http_status: int | None) -> MarketRestFault:
    """The fault vocabulary of the port for a classified outcome of the read pipeline."""
    budget_fault = _budget_fault(rule, http_status)
    if budget_fault is not None:
        return budget_fault
    if outcome_class is OutcomeClass.RATE_LIMITED:
        return MarketRestFault.THROTTLED
    if rule.startswith(_TRANSPORT_PREFIX):
        return _transport_fault(rule)
    by_class = _FAULT_BY_CLASS.get(outcome_class)
    if by_class is not None:
        return by_class
    if http_status is not None and http_status >= HTTP_SERVER_ERROR_FIRST:
        return MarketRestFault.SERVER_ERROR
    return MarketRestFault.UNREADABLE


class BinanceMarketClient:
    """``MarketRest`` for Binance: the public reads of both futures hosts. See the module docstring.

    ``read_client`` is a ``ReadClient`` built with the SHARED budgets and without a signer (these
    reads are unsigned); ``budgets`` is the very mapping the read client and the adapter use, so
    that the wait of a refusal can be told; ``clock`` stamps the answers; ``exchange_now`` tells the
    exchange time for the klines (``exchange_now_from_owned``).
    """

    def __init__(
        self,
        read_client: ReadClient,
        *,
        budgets: Mapping[HostKind, WeightBudget],
        clock: Clock,
        exchange_now: ExchangeNowSource,
    ) -> None:
        """Create the client. It makes no request until a method is called.

        Raises:
            ValueError: ``budgets`` are not the very budget objects of ``read_client`` (T8 review
                F5): with different objects a 429 would be seen by one and not by the other, and a
                ban that follows a local refusal would be reported as a throttle.
        """
        previous_operations = vars(self).get("_source_operations")
        if type(previous_operations) is _SourceOperations and previous_operations._sink is not None:  # noqa: SLF001 - fixed native producer/controller private protocol
            raise RuntimeError("a bound native market client cannot be reinitialized")
        if set(budgets) != set(read_client.budgets) or any(
            budgets[host] is not read_client.budgets[host] for host in budgets
        ):
            raise ValueError("budgets must be the budget objects of the read client")
        self._client = read_client
        self._budgets = budgets
        self._clock = clock
        self._exchange_now = exchange_now
        self._unreadable_answers = 0
        self._rejected_rows = 0
        self._faults: dict[MarketRestFault, int] = {}
        self._samples: list[str] = []
        self._source_operations = _SourceOperations(self)
        self._risk_source_terminal: tuple[_ProducerInvocation, InstrumentRiskListing] | None = None

    # -- the port ----------------------------------------------------------------------------

    async def fetch_listing(self, venue: ContractVenue) -> Listing:
        """``exchangeInfo`` of one host as a ``Listing`` (weight 1, cap ``EXCHANGE_INFO``)."""
        endpoint = self._local("exchange_info", lambda: exchange_info_endpoint(_venue(venue)))
        payload = await self._get(endpoint)
        fetched_utc_ns = self._clock.now_utc_ns()
        return self._rows(endpoint, lambda: parse_listing(venue, payload, fetched_utc_ns))

    async def fetch_depth(self, venue: ContractVenue, symbol: str, limit: int) -> DepthSnapshot:
        """A depth snapshot; ``limit`` is one of 5, 10, 20, 50, 100, 500, 1000 (weight 2 to 20).

        The snapshot remembers ``limit`` (hand-off H2-F6), so a book with fewer levels than that is
        complete. An expired contract answers with empty sides: a valid empty snapshot.
        """
        endpoint = self._local("depth", lambda: depth_endpoint(_venue(venue), limit))
        name = self._local(endpoint.name, lambda: _checked_symbol(symbol))
        payload = await self._get(endpoint, ((SYMBOL_PARAM, name), (LIMIT_PARAM, str(limit))))
        return self._whole(
            endpoint, lambda: parse_depth_snapshot(payload, symbol=name, requested_limit=limit)
        )

    async def fetch_klines(
        self, venue: ContractVenue, symbol: str, timeframe: str, limit: int, end_ms: int | None
    ) -> KlinePage:
        """Closed bars of one frame, oldest first; ``end_ms`` pages backwards (decision D1).

        The forming bar is cut with the exchange time read before the request (see the module
        docstring); ``KlinePage.forming_dropped`` says whether one was. The weight follows the DOC
        table (``candles.kline_weight``): every Phase 3 page asks for 499 bars and costs 2.
        """
        endpoint = self._local("klines", lambda: klines_endpoint(_venue(venue), limit))
        name = self._local(endpoint.name, lambda: _checked_symbol(symbol))
        frame = self._local(endpoint.name, lambda: _interval(timeframe))
        until = self._local(endpoint.name, lambda: _end_time(end_ms))
        now = self._exchange_time(endpoint.name)
        params = [(SYMBOL_PARAM, name), (INTERVAL_PARAM, frame), (LIMIT_PARAM, str(limit))]
        if until is not None:
            params.append((END_TIME_PARAM, str(until)))
        payload = await self._get(endpoint, tuple(params))
        fetched_utc_ns = self._clock.now_utc_ns()

        def build() -> KlinePage:
            split = drop_forming_bar(parse_klines(payload), now.now_ms, now.uncertainty_ms)
            return KlinePage(
                venue=venue,
                symbol=name,
                interval=frame,
                bars=split.closed,
                forming_dropped=split.forming_dropped,
                requested_limit=limit,
                end_ms=until,
                fetched_utc_ns=fetched_utc_ns,
            )

        return self._whole(endpoint, build)

    async def fetch_mark_price_klines(
        self, venue: ContractVenue, symbol: str, timeframe: str, limit: int, end_ms: int | None
    ) -> MarkPriceKlinePage:
        """Closed price-only mark bars through the original public read pipeline (P5 E15)."""
        endpoint = self._local(
            "mark_price_klines", lambda: mark_price_klines_endpoint(_venue(venue), limit)
        )
        name = self._local(endpoint.name, lambda: _checked_symbol(symbol))
        frame = self._local(endpoint.name, lambda: _interval(timeframe))
        until = self._local(endpoint.name, lambda: _end_time(end_ms))
        now = self._exchange_time(endpoint.name)
        params = [(SYMBOL_PARAM, name), (INTERVAL_PARAM, frame), (LIMIT_PARAM, str(limit))]
        if until is not None:
            params.append((END_TIME_PARAM, str(until)))
        payload = await self._get(endpoint, tuple(params))
        fetched_utc_ns = self._clock.now_utc_ns()

        def build() -> MarkPriceKlinePage:
            bars = parse_mark_price_klines(payload, interval=frame)
            if until is not None and any(bar.open_time_ms > until for bar in bars):
                raise ValueError("mark history exceeds requested endTime")
            cut = next(
                (
                    index
                    for index, bar in enumerate(bars)
                    if not is_bar_closed(bar.close_time_ms, now.now_ms, now.uncertainty_ms)
                ),
                len(bars),
            )
            return MarkPriceKlinePage(
                venue=venue,
                symbol=name,
                interval=frame,
                bars=bars[:cut],
                forming_dropped=cut != len(bars),
                requested_limit=limit,
                end_ms=until,
                fetched_utc_ns=fetched_utc_ns,
                exchange_now_ms=now.now_ms,
                uncertainty_ms=now.uncertainty_ms,
            )

        return self._whole(endpoint, build)

    async def fetch_book_tickers(self, venue: ContractVenue) -> BookTopBatch:
        """The best bid and ask of every symbol of a host in one call (weight 5, decision D11)."""
        endpoint = self._local("book_ticker", lambda: book_ticker_endpoint(_venue(venue)))
        payload = await self._get(endpoint)
        fetched_utc_ns = self._clock.now_utc_ns()
        return self._rows(endpoint, lambda: parse_book_tickers_all(venue, payload, fetched_utc_ns))

    async def fetch_mark_prices(self, venue: ContractVenue) -> MarkPriceBatch:
        """The mark price of every symbol of a host in one call (weight 10 on both hosts)."""
        endpoint = self._local("premium_index", lambda: premium_index_endpoint(_venue(venue)))
        payload = await self._get(endpoint)
        fetched_utc_ns = self._clock.now_utc_ns()
        return self._rows(endpoint, lambda: parse_mark_prices(venue, payload, fetched_utc_ns))

    async def fetch_trading_schedule(self) -> TradingSchedule:
        """``tradingSchedule``: the sessions of the six TradFi market groups (weight 5)."""
        payload = await self._get(TRADING_SCHEDULE)
        fetched_utc_ns = self._clock.now_utc_ns()
        return self._rows(TRADING_SCHEDULE, lambda: parse_trading_schedule(payload, fetched_utc_ns))

    async def fetch_server_time(self) -> int:
        """The exchange clock in milliseconds (``GET /fapi/v1/time``, weight 1)."""
        payload = await self._get(SERVER_TIME)
        return self._whole(SERVER_TIME, lambda: parse_server_time(payload))

    async def fetch_usdm_quote_statistics_24h_observed(
        self, *, symbol: str
    ) -> QuoteStatistics24hObservation:
        """One public symbol read with original exchange-window/body/page facts only."""
        endpoint = USD_M_QUOTE_STATISTICS_24H
        name = self._local(endpoint.name, lambda: _checked_symbol(symbol))
        parser = parse_usdm_quote_statistics_24h
        observation_kind = QuoteStatistics24hObservation
        verify, mono, whole, refusal = _quote_statistics_boundary(self, self._clock, self._whole)
        code, namespace, closure = verify.__code__, verify.__globals__, verify.__closure__
        cells = tuple(cell.cell_contents for cell in closure or ())
        defaults, keywords, any_true, paired = verify.__defaults__, verify.__kwdefaults__, any, zip
        observed = await self._get_observed(endpoint, ((SYMBOL_PARAM, name),))
        results: list[Any] = []
        operations = (
            lambda: whole(endpoint, lambda: parser(observed.payload, symbol=name)),
            mono,
            lambda: whole(
                endpoint,
                lambda: observation_kind(
                    statistics=results[0],
                    body_available_mono_ns=observed.body_available_mono_ns,
                    page_accepted_mono_ns=results[1],
                    body_sha256=observed.body_sha256,
                ),
            ),
        )
        for operation in operations:
            if (
                verify.__code__ is not code
                or verify.__globals__ is not namespace
                or verify.__closure__ is not closure
                or verify.__defaults__ is not defaults
                or verify.__kwdefaults__ is not keywords
                or any_true(
                    cell.cell_contents is not original
                    for cell, original in paired(closure or (), cells, strict=True)
                )
            ):
                raise refusal
            verify()
            results.append(operation())
        result: QuoteStatistics24hObservation = results[2]
        return result

    # -- the risk engine's read (Phase 4, not part of the MarketRest port) --------------------

    async def fetch_instrument_risk(self, venue: ContractVenue) -> InstrumentRiskListing:
        """``exchangeInfo`` of one host as the instrument filters of the risk engine (weight 1).

        The same row, budget and error mapping as ``fetch_listing`` (Phase 4 plan, task R3,
        decision D-12): only the parser differs (``parse_instrument_risk``, both hosts, the
        quantity limits included). A row that cannot be read is named in ``skipped_symbols`` and
        counted in the diagnostics.
        """
        endpoint = self._local("exchange_info", lambda: exchange_info_endpoint(_venue(venue)))
        operations = self._source_operations
        invocation = operations._begin(  # noqa: SLF001 - fixed native producer/controller private protocol
            _SourceFamily.RISK_LISTING,
            (venue.value,),
            "BinanceMarketClient.fetch_instrument_risk",
            MarketControlKind.RISK_LISTING_REFRESH,
        )
        previous_terminal = self._risk_source_terminal
        terminal = None
        try:
            payload = await self._get(endpoint)
            fetched_utc_ns = self._clock.now_utc_ns()
            listing = self._rows(
                endpoint, lambda: parse_instrument_risk(venue, payload, fetched_utc_ns)
            )
            terminal = (invocation, listing)
            self._risk_source_terminal = terminal
            operations._complete(invocation)  # noqa: SLF001 - fixed native producer/controller private protocol
        except BaseException:
            operations._abort(invocation)  # noqa: SLF001 - fixed native producer/controller private protocol
            raise
        else:
            return listing
        finally:
            current_terminal = self._risk_source_terminal
            if (
                current_terminal is terminal
                or not self._live_risk_terminal(current_terminal)
                or (current_terminal is not None and current_terminal[0] is invocation)
            ):
                self._risk_source_terminal = (
                    previous_terminal
                    if previous_terminal is not None
                    and previous_terminal[0] is not invocation
                    and self._live_risk_terminal(previous_terminal)
                    else None
                )
            operations._end(invocation)  # noqa: SLF001 - fixed native producer/controller private protocol

    async def fetch_coin_m_funding_history(
        self,
        *,
        symbol: str,
        limit: int,
        start_ms: int | None = None,
        end_ms: int | None = None,
    ) -> FundingHistoryPage:
        """Read one explicit COIN-M history page without current/prediction or time authority.

        Uses the original ordinary cap and shared weight-1 admission. No paging, retry, sorting,
        settlement classification or observation/exchange clock read is performed.
        """
        endpoint = COIN_M_FUNDING_HISTORY
        request = self._local(
            endpoint.name,
            lambda: FundingHistoryRequest(
                venue=ContractVenue.COIN_M,
                symbol=symbol,
                limit=limit,
                start_ms=start_ms,
                end_ms=end_ms,
            ),
        )
        name = self._local(endpoint.name, lambda: _checked_symbol(request.symbol))
        params = [(SYMBOL_PARAM, name), (LIMIT_PARAM, str(request.limit))]
        if request.start_ms is not None:
            params.append((START_TIME_PARAM, str(request.start_ms)))
        if request.end_ms is not None:
            params.append((END_TIME_PARAM, str(request.end_ms)))
        payload = await self._get(endpoint, tuple(params))
        return self._whole(endpoint, lambda: parse_coin_m_funding_history(payload, request=request))

    async def fetch_coin_m_funding_history_observed(
        self,
        *,
        symbol: str,
        limit: int,
        start_ms: int | None = None,
        end_ms: int | None = None,
    ) -> FundingHistoryObservation:
        """Read historical facts with supplied, unqualified body/page monotonic samples.

        Numeric order does not prove shared Clock coordinates or original transport execution.
        Neither sample is UTC, currentness, prediction or native source/risk authority.
        """
        endpoint = COIN_M_FUNDING_HISTORY
        request = self._local(
            endpoint.name,
            lambda: FundingHistoryRequest(
                venue=ContractVenue.COIN_M,
                symbol=symbol,
                limit=limit,
                start_ms=start_ms,
                end_ms=end_ms,
            ),
        )
        name = self._local(endpoint.name, lambda: _checked_symbol(request.symbol))
        params = [(SYMBOL_PARAM, name), (LIMIT_PARAM, str(request.limit))]
        if request.start_ms is not None:
            params.append((START_TIME_PARAM, str(request.start_ms)))
        if request.end_ms is not None:
            params.append((END_TIME_PARAM, str(request.end_ms)))
        observed = await self._get_observed(endpoint, tuple(params))
        page = self._whole(
            endpoint, lambda: parse_coin_m_funding_history(observed.payload, request=request)
        )
        page_mono = self._clock.monotonic_ns()
        return self._whole(
            endpoint,
            lambda: FundingHistoryObservation(
                page=page,
                body_available_mono_ns=observed.body_available_mono_ns,
                page_accepted_mono_ns=page_mono,
                body_sha256=observed.body_sha256,
            ),
        )

    def _usdm_funding_request(
        self,
        symbol: str,
        limit: int,
        start_ms: int | None,
        end_ms: int | None,
    ) -> tuple[UsdFundingHistoryRequest, tuple[tuple[str, str], ...]]:
        endpoint = USD_M_FUNDING_HISTORY
        request = self._local(
            endpoint.name,
            lambda: UsdFundingHistoryRequest(
                venue=ContractVenue.USD_M,
                symbol=symbol,
                limit=limit,
                start_ms=start_ms,
                end_ms=end_ms,
            ),
        )
        name = self._local(endpoint.name, lambda: _checked_symbol(request.symbol))
        params = [(SYMBOL_PARAM, name), (LIMIT_PARAM, str(request.limit))]
        if request.start_ms is not None:
            params.append((START_TIME_PARAM, str(request.start_ms)))
        if request.end_ms is not None:
            params.append((END_TIME_PARAM, str(request.end_ms)))
        try:
            self._local(
                endpoint.name,
                lambda: reserve_funding_request(self._budgets[endpoint.host], self._clock),
            )
        except BudgetRefusal as refusal:
            raise self._fail(
                MarketRestFault.BUDGET_REFUSED,
                endpoint.name,
                "usdm_funding_shared_request_quota",
                retry_after_ns=refusal.retry_after_ns,
            ) from None
        return request, tuple(params)

    async def fetch_usdm_funding_history(
        self,
        *,
        symbol: str,
        limit: int,
        start_ms: int | None = None,
        end_ms: int | None = None,
    ) -> UsdFundingHistoryPage:
        """One explicit USD-M history page through the original unsigned pipeline."""
        request, params = self._usdm_funding_request(symbol, limit, start_ms, end_ms)
        payload = await self._get(USD_M_FUNDING_HISTORY, params)
        return self._whole(
            USD_M_FUNDING_HISTORY,
            lambda: parse_usdm_funding_history(payload, request=request),
        )

    async def fetch_usdm_funding_history_observed(
        self,
        *,
        symbol: str,
        limit: int,
        start_ms: int | None = None,
        end_ms: int | None = None,
    ) -> UsdFundingHistoryObservation:
        """Original body/page samples, still DATA without native or UTC authority."""
        request, params = self._usdm_funding_request(symbol, limit, start_ms, end_ms)
        observed = await self._get_observed(USD_M_FUNDING_HISTORY, params)
        page = self._whole(
            USD_M_FUNDING_HISTORY,
            lambda: parse_usdm_funding_history(observed.payload, request=request),
        )
        accepted = self._clock.monotonic_ns()
        return self._whole(
            USD_M_FUNDING_HISTORY,
            lambda: UsdFundingHistoryObservation(
                page=page,
                body_available_mono_ns=observed.body_available_mono_ns,
                page_accepted_mono_ns=accepted,
                body_sha256=observed.body_sha256,
            ),
        )

    async def _get_observed(
        self, endpoint: ReadEndpoint, params: tuple[tuple[str, str], ...]
    ) -> _ObservedJson:
        """Map original pipeline failures without another request or interpretation."""
        if not any(endpoint is row for row in MARKET_ENDPOINTS.values()):
            raise self._fail(
                MarketRestFault.REJECTED, "unlisted_endpoint", RULE_NOT_IN_TABLE
            ) from None
        symbol_given = any(name == SYMBOL_PARAM for name, _ in params)
        try:
            return await self._client.get_observed(endpoint, params)
        except ExchangeReadError as error:
            raise self._translate(endpoint, error, symbol_given=symbol_given) from None
        except TransportClosedError:
            raise self._fail(
                MarketRestFault.UNREACHABLE, endpoint.name, RULE_TRANSPORT_CLOSED
            ) from None

    def _live_risk_terminal(self, terminal: object) -> bool:
        """Keep only another actual live same-client invocation during unwind."""
        if type(terminal) is not tuple or len(terminal) != _RISK_TERMINAL_ARITY:
            return False
        invocation = terminal[0]
        return (
            type(invocation) is _ProducerInvocation
            and invocation.owner is self
            and type(invocation.operations) is _SourceOperations
            and invocation.operations._current(invocation)  # noqa: SLF001 - fixed native producer/controller private protocol
        )

    # -- what the reads noticed ----------------------------------------------------------------

    def diagnostics(self) -> MarketReadDiagnostics:
        """The counters and samples since the client was built. No request."""
        return MarketReadDiagnostics(
            unreadable_answers=self._unreadable_answers,
            rejected_rows=self._rejected_rows,
            faults=MappingProxyType(dict(self._faults)),
            samples=tuple(self._samples),
        )

    # -- internals ---------------------------------------------------------------------------

    def _note_sample(self, text: str) -> None:
        if len(self._samples) < MAX_SAMPLES:
            self._samples.append(safe_sample(text))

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

    def _local[T](self, operation: str, check: Callable[[], T]) -> T:
        """``check()``, or a REJECTED error when it raises ``ValueError`` or ``TypeError``.

        Nothing was sent and nothing is charged.

        Used for everything that is wrong before a request exists: a venue that is not one, a
        ``limit`` that is not allowed, a symbol with odd characters, an interval that is not one of
        the eight. The weight is not charged.
        """
        try:
            return check()
        except (ValueError, TypeError) as error:
            raise self._fail(
                MarketRestFault.REJECTED, operation, f"{RULE_LOCAL_REFUSAL}: {error}"
            ) from None

    def _exchange_time(self, operation: str) -> ExchangeNow:
        try:
            return self._exchange_now()
        except ClockOffsetUnavailableError:
            raise self._fail(
                MarketRestFault.BUDGET_REFUSED,
                operation,
                RULE_NO_EXCHANGE_CLOCK,
                retry_after_ns=CLOCK_RETRY_NS,
            ) from None

    async def _get(
        self, endpoint: ReadEndpoint, params: tuple[tuple[str, str], ...] = ()
    ) -> object:
        if not any(endpoint is row for row in MARKET_ENDPOINTS.values()):
            raise self._fail(
                MarketRestFault.REJECTED, "unlisted_endpoint", RULE_NOT_IN_TABLE
            ) from None
        symbol_given = any(name == SYMBOL_PARAM for name, _ in params)
        try:
            return await self._client.get(endpoint, params)
        except ExchangeReadError as error:
            raise self._translate(endpoint, error, symbol_given=symbol_given) from None
        except TransportClosedError:
            raise self._fail(
                MarketRestFault.UNREACHABLE, endpoint.name, RULE_TRANSPORT_CLOSED
            ) from None

    def _translate(
        self, endpoint: ReadEndpoint, error: ExchangeReadError, *, symbol_given: bool
    ) -> MarketRestError:
        outcome = error.outcome
        fault = _fault_of(outcome.outcome_class, outcome.rule, outcome.http_status)
        waiting = fault in _WAITING_FAULTS
        wait_ns = (
            self._wait_ns(endpoint, outcome.retry_after_s, symbol_given=symbol_given)
            if waiting
            else None
        )
        return self._fail(
            fault,
            endpoint.name,
            outcome.rule,
            http_status=outcome.http_status,
            retry_after_ns=wait_ns,
            asked_wait_s=outcome.retry_after_s if waiting else None,
            exchange_code=outcome.exchange_code,
        )

    def _wait_ns(
        self, endpoint: ReadEndpoint, retry_after_s: int | None, *, symbol_given: bool
    ) -> int | None:
        """How long the budget of the endpoint's host would still refuse a request like this one.

        The read pipeline turns a refusal into a rule code and loses the wait, so it is asked again
        here: a trial admission either raises the refusal with its wait (a ban, a throttle that the
        pipeline just started for a 429 or a 418, or the weight cap) or succeeds and is given back
        at once (no await between the two, so nothing else can see it). If the budget would admit
        the request after all, the ``Retry-After`` the exchange sent is the only hint left.
        """
        budget = self._budgets[endpoint.host]
        try:
            ticket = budget.admit(endpoint.lane, endpoint.weight(symbol_given=symbol_given))
        except BudgetRefusal as refusal:
            return refusal.retry_after_ns
        budget.refund(ticket)
        return None if retry_after_s is None else retry_after_s * NS_PER_S

    def _whole[T](self, endpoint: ReadEndpoint, build: Callable[[], T]) -> T:
        """The value ``build`` makes from an answer, or an UNREADABLE error when it cannot."""
        try:
            return build()
        except (ParseFailure, ValueError) as failure:
            self._unreadable_answers += 1
            detail = (
                f"{failure.location}:{failure.reason}"
                if isinstance(failure, ParseFailure)
                else "invalid_value"
            )
            raise self._fail(MarketRestFault.UNREADABLE, endpoint.name, f"parse:{detail}") from None

    def _rows[T](self, endpoint: ReadEndpoint, build: Callable[[], Parsed[T]]) -> T:
        """Like ``_whole`` for a parser that skips bad rows: count them and keep the samples."""
        parsed = self._whole(endpoint, build)
        self._rejected_rows += parsed.rejected
        for sample in parsed.samples:
            self._note_sample(f"{endpoint.name}: {sample}")
        return parsed.value


__all__ = [
    "CLOCK_RETRY_NS",
    "BinanceMarketClient",
    "ExchangeNow",
    "ExchangeNowSource",
    "MarketReadDiagnostics",
    "exchange_now_from_owned",
]


def _quote_statistics_callback_functions(values: tuple[object, ...]) -> tuple[FunctionType, ...]:
    """Definition metadata DATA only; it never registers a producer or publication."""
    functions: list[FunctionType] = []
    for original_value in values:
        value = original_value
        if type(value) is MethodType or type(value) is staticmethod or type(value) is classmethod:
            value = value.__func__
        if type(value) is FunctionType:
            functions.append(value)
        elif type(value) is property:
            functions.extend(
                fn for fn in (value.fget, value.fset, value.fdel) if type(fn) is FunctionType
            )
        else:
            for base in type.__getattribute__(type(value), "__mro__"):
                namespace = type.__getattribute__(base, "__dict__")
                functions.extend(
                    fn
                    for name in ("__call__", "__get__")
                    if type(fn := namespace.get(name)) is FunctionType
                )
    pending = list(functions)
    seen: set[FunctionType] = set()
    ordered: list[FunctionType] = []
    while pending:
        operation = pending.pop()
        if operation in seen:
            continue
        seen.add(operation)
        ordered.append(operation)
        candidates = tuple(operation.__globals__.get(name) for name in operation.__code__.co_names)
        candidates += tuple(cell.cell_contents for cell in operation.__closure__ or ())
        pending.extend(value for value in candidates if type(value) is FunctionType)
    return tuple(ordered)


def _capture_quote_statistics_callbacks(value: object, names: tuple[str, ...]) -> tuple[Any, ...]:
    """Capture fixed injected callback lookup; ordinary mutable clock DATA stays free.

    This tuple has no issuance authority. It is retained only for one existing
    read and never issues a producer, native origin or publication.
    """
    kind = type(value)
    mro = (
        type.__getattribute__(kind, "__mro__"),
        type.__getattribute__(value, "__mro__") if isinstance(value, type) else None,
    )
    lookup = (*names, "__getattribute__", "__getattr__", "__dict__")
    roots = tuple(
        (base, tuple((name, name in scope, scope.get(name)) for name in lookup))
        for base in (*mro[0], *(mro[1] or ()))
        for scope in (type.__getattribute__(base, "__dict__"),)
    )
    descriptor = next(
        (
            entry
            for _base, entries in roots
            for name, present, entry in entries
            if name == "__dict__" and present
        ),
        None,
    )
    storage = None if descriptor is None else descriptor.__get__(value, kind)
    if storage is not None and (
        type(storage) not in (dict, MappingProxyType)
        or any(type(key) is not str for key in storage)
    ):
        raise ValueError("quote statistics exact supplier storage required")
    own = tuple(
        (
            name,
            storage is not None and name in storage,
            None if storage is None else storage.get(name),
        )
        for name in names
    )
    slots = tuple(
        (name, entry, entry.__get__(value, kind))
        for _base, entries in roots
        for name, present, entry in entries
        if name in names and present and type(entry) is MemberDescriptorType
    )
    callbacks = (
        ((value,) if type(value) in (FunctionType, MethodType) else ())
        + tuple(original for _name, present, original in own if present)
        + tuple(original for _name, _slot, original in slots)
    )
    declarations = tuple(
        entry for _base, entries in roots for _name, present, entry in entries if present
    )
    functions = _quote_statistics_callback_functions((*callbacks, *declarations))
    roles = tuple(
        (
            fn,
            fn.__code__,
            fn.__globals__,
            fn.__closure__,
            tuple(cell.cell_contents for cell in fn.__closure__ or ()),
            fn.__defaults__,
            fn.__kwdefaults__,
        )
        for fn in functions
    )
    operands = tuple(
        (
            fn.__globals__,
            object.__getattribute__(fn, "__builtins__"),
            name,
            name in fn.__globals__,
            fn.__globals__.get(name)
            if name in fn.__globals__
            else object.__getattribute__(fn, "__builtins__").get(name),
        )
        for fn in functions
        for name in fn.__code__.co_names
    )
    modules = tuple(
        (
            module,
            type(module),
            vars(module),
            tuple(
                (name, name in vars(module), vars(module).get(name))
                for name in fn.__code__.co_names
            ),
        )
        for fn in functions
        for name in fn.__code__.co_names
        for module in (fn.__globals__.get(name),)
        if type(module) is ModuleType
    )
    return value, kind, mro, roots, descriptor, storage, own, slots, roles, operands, modules


def _require_quote_statistics_callbacks(snapshot: tuple[Any, ...]) -> None:
    """Read callback metadata only; no getter is invoked before its definition fence."""
    value, kind, mro, roots, descriptor, storage, own, slots, roles, operands, modules = snapshot
    if (
        type(value) is not kind
        or type.__getattribute__(kind, "__mro__") is not mro[0]
        or (mro[1] is not None and type.__getattribute__(value, "__mro__") is not mro[1])
        or any(
            (name in scope) is not present or scope.get(name) is not original
            for base, entries in roots
            for scope in (type.__getattribute__(base, "__dict__"),)
            for name, present, original in entries
        )
        or any(
            fn.__code__ is not code
            or fn.__globals__ is not namespace
            or fn.__closure__ is not closure
            or fn.__defaults__ is not defaults
            or fn.__kwdefaults__ is not keywords
            or any(
                cell.cell_contents is not original
                for cell, original in zip(closure or (), cells, strict=True)
            )
            for fn, code, namespace, closure, cells, defaults, keywords in roles
        )
        or any(
            (name in namespace) is not present
            or (
                namespace.get(name) is not original
                if present
                else builtin.get(name) is not original
            )
            for namespace, builtin, name, present, original in operands
        )
        or any(
            type(module) is not expected
            or vars(module) is not namespace
            or any(
                (name in namespace) is not present or namespace.get(name) is not original
                for name, present, original in entries
            )
            for module, expected, namespace, entries in modules
        )
    ):
        raise ValueError("quote statistics original supplier callbacks required")
    current = None if descriptor is None else descriptor.__get__(value, kind)
    if type(current) is not type(storage) or (type(storage) is dict and current is not storage):
        raise ValueError("quote statistics original supplier storage changed")
    storage = current
    if (
        (storage is not None and any(type(key) is not str for key in storage))
        or any(
            (storage is not None and name in storage) is not present
            or (storage is not None and storage.get(name) is not original)
            for name, present, original in own
        )
        or any(slot.__get__(value, kind) is not original for _name, slot, original in slots)
    ):
        raise ValueError("quote statistics original supplier operation shadowed")


def _build_quote_statistics_verify(
    snapshots: tuple[tuple[Any, ...], ...], refusal: MarketRestError
) -> FunctionType:
    require = _require_quote_statistics_callbacks
    shape = (
        require.__code__,
        require.__globals__,
        require.__closure__,
        tuple(cell.cell_contents for cell in require.__closure__ or ()),
        require.__defaults__,
        require.__kwdefaults__,
    )
    scope, builtins_scope = require.__globals__, object.__getattribute__(require, "__builtins__")
    operands = tuple(
        (name, name in scope, scope.get(name) if name in scope else builtins_scope.get(name))
        for name in require.__code__.co_names
    )
    any_true, paired, value_error = any, zip, ValueError

    def verify() -> None:
        if (
            require.__code__ is not shape[0]
            or require.__globals__ is not shape[1]
            or require.__closure__ is not shape[2]
            or require.__defaults__ is not shape[4]
            or require.__kwdefaults__ is not shape[5]
            or any_true(
                cell.cell_contents is not value
                for cell, value in paired(require.__closure__ or (), shape[3], strict=True)
            )
            or any_true(
                (name in scope) is not present
                or (scope.get(name) if present else builtins_scope.get(name)) is not value
                for name, present, value in operands
            )
        ):
            raise refusal
        try:
            for snapshot in snapshots:
                require(snapshot)
        except value_error:
            raise refusal from None

    if not isinstance(verify, FunctionType):
        raise TypeError("quote statistics definition metadata required")
    return verify


def _quote_statistics_boundary(
    client: BinanceMarketClient, clock: Clock, whole: Callable[..., Any]
) -> tuple[FunctionType, Callable[[], int], Callable[..., Any], MarketRestError]:
    """One transient callback witness, never Clock/Source/financial authority."""
    capture = _capture_quote_statistics_callbacks
    venue = ContractVenue.USD_M
    clock_snapshot = capture(clock, ("monotonic_ns",))
    mono = clock.monotonic_ns
    snapshots = (
        capture(
            client,
            (
                "_clock",
                "_client",
                "fetch_usdm_quote_statistics_24h_observed",
                "_get_observed",
                "_whole",
                "_fail",
                "_note_sample",
            ),
        ),
        clock_snapshot,
        capture(mono, ("__call__",)),
        capture(UsdMQuoteStatistics24h, ("__init__", "__post_init__")),
        capture(QuoteStatistics24hObservation, ("__init__", "__post_init__")),
        capture(ParseFailure, ("__init__", "__str__", "location", "reason")),
        capture(MarketRestError, ("__init__", "__str__")),
        capture(MarketRestFault, ("UNREADABLE",)),
        capture(MarketRestFault.UNREADABLE, ("_value_", "_name_", "__objclass__")),
        capture(ContractVenue, ("USD_M",)),
        capture(venue, ("_value_", "_name_", "__objclass__")),
    )
    refusal = MarketRestError(
        MarketRestFault.UNREADABLE,
        "usdm_quote_statistics_24h: original callback metadata changed",
    )
    verify = _build_quote_statistics_verify(snapshots, refusal)
    return verify, mono, whole, refusal


# Defining-module originals for the concrete native funding owner. A later
# consumer never authenticates a replacement against its current class slot.
_USDM_FUNDING_NATIVE_METHODS = (
    ("_usdm_funding_request", BinanceMarketClient._usdm_funding_request),  # noqa: SLF001
    ("fetch_usdm_funding_history", BinanceMarketClient.fetch_usdm_funding_history),
    (
        "fetch_usdm_funding_history_observed",
        BinanceMarketClient.fetch_usdm_funding_history_observed,
    ),
    ("_get_observed", BinanceMarketClient._get_observed),  # noqa: SLF001
    ("_local", BinanceMarketClient._local),  # noqa: SLF001
    ("_whole", BinanceMarketClient._whole),  # noqa: SLF001
)
