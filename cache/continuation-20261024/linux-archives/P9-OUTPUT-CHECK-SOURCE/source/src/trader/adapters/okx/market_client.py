"""The public OKX REST port over the closed GET table (MV8, before MV12 wiring).

No credentials, retries, hidden clock reads or write paths. Native market faults
preserve failure class and waits; parse failures and skipped bulk rows are counted.
Single-instrument responses are checked against the request before being returned.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from decimal import Decimal
from types import MappingProxyType

from trader.adapters.base.transport import RequestRefusedError, TransportClosedError
from trader.adapters.okx import endpoints as ep
from trader.adapters.okx.client import OkxReadClient
from trader.adapters.okx.parse_instruments import OkxListing, check_symbol, parse_instruments
from trader.adapters.okx.parse_market import (
    OkxCandle,
    OkxFunding,
    OkxFundingHistoryRow,
    OkxMarkPrice,
    OkxOpenInterest,
    OkxPositionTiers,
    OkxPriceLimit,
    OkxTicker,
    OkxTrade,
    check_limit,
    parse_candles,
    parse_funding,
    parse_funding_history,
    parse_marks,
    parse_open_interest,
    parse_orderbook,
    parse_position_tiers,
    parse_price_limit,
    parse_server_time,
    parse_system_status,
    parse_tickers,
    parse_trades,
)
from trader.adapters.okx.parsing import Parsed, ParseFailure
from trader_domain.candles import Timeframe
from trader_domain.clock import NS_PER_S, Clock
from trader_domain.market_models import MAX_SAMPLES, safe_sample
from trader_domain.market_ports import MarketRestError, MarketRestFault
from trader_domain.order_book import DepthSnapshot
from trader_domain.outcomes import ExchangeReadError, OutcomeClass


def _transport_fault(rule: str) -> MarketRestFault:
    if "deadline_expired" in rule:
        return MarketRestFault.TIMEOUT
    if any(
        reason in rule
        for reason in (
            "malformed_response",
            "response_too_large",
            "unsupported_content_encoding",
        )
    ):
        return MarketRestFault.UNREADABLE
    return MarketRestFault.UNREACHABLE


@dataclass(frozen=True, slots=True)
class OkxReadDiagnostics:
    """Visible read/parse debt, bounded samples and immutable fault counts."""

    unreadable_answers: int
    rejected_rows: int
    samples: tuple[str, ...]
    faults: Mapping[MarketRestFault, int]


class OkxMarketClient:
    """All public MV8 methods, sharing the read client's budget."""

    def __init__(self, read_client: OkxReadClient, *, clock: Clock) -> None:
        """Start with no I/O and no mutable settings."""
        self._client = read_client
        self._clock = clock
        self._unreadable = 0
        self._rejected = 0
        self._samples: list[str] = []
        self._faults: dict[MarketRestFault, int] = {}

    async def fetch_server_time(self) -> int:
        """The public system clock, in milliseconds."""
        return await self._read(ep.SERVER_TIME, (), parse_server_time)

    async def fetch_listing(self) -> OkxListing:
        """OKX instruments has no cursor: one complete fixed-SWAP snapshot."""
        result = await self._read(
            ep.INSTRUMENTS,
            self._type(),
            lambda payload: parse_instruments(payload, as_of_utc_ns=self._clock.now_utc_ns()),
        )
        self._rows(result.rejected, result.samples)
        return result

    async def fetch_tickers(self) -> tuple[OkxTicker, ...]:
        """The whole SWAP ticker list, with per-row parse debt counted."""
        return self._batch(await self._read(ep.TICKERS, self._type(), parse_tickers))

    async def fetch_funding(self, *, symbol: str | None = None) -> tuple[OkxFunding, ...]:
        """ANY is explicit when no instrument is requested; nonSWAP rows are counted."""
        name = "ANY" if symbol is None else self._symbol(symbol)
        result = await self._read(ep.FUNDING_RATE, (("instId", name),), parse_funding)
        return self._requested(self._batch(result), symbol)

    async def fetch_marks(self, *, symbol: str | None = None) -> tuple[OkxMarkPrice, ...]:
        """One or every SWAP mark, preserving the venue timestamp."""
        result = await self._read(ep.MARK_PRICE, self._type_id(symbol), parse_marks)
        return self._requested(self._batch(result), symbol)

    async def fetch_open_interest(
        self, *, symbol: str | None = None
    ) -> tuple[OkxOpenInterest, ...]:
        """Contracts, coin and USD interest remain separate values."""
        result = await self._read(ep.OPEN_INTEREST, self._type_id(symbol), parse_open_interest)
        return self._requested(self._batch(result), symbol)

    async def fetch_price_limit(self, symbol: str) -> OkxPriceLimit:
        """The enabled flag and absolute price band of one instrument."""
        symbol = self._symbol(symbol)
        return await self._read(
            ep.PRICE_LIMIT,
            (("instId", symbol),),
            lambda payload: parse_price_limit(payload, symbol=symbol),
        )

    async def fetch_orderbook(self, symbol: str, *, limit: int = 50) -> DepthSnapshot:
        """A REST snapshot of CONTRACT sizes; MV6 starts WS from its own snapshot."""
        symbol = self._symbol(symbol)
        limit = self._limit(limit, ep.ORDERBOOK_LIMIT_MAX)
        return await self._read(
            ep.ORDERBOOK,
            (("instId", symbol), ("sz", str(limit))),
            lambda payload: parse_orderbook(payload, requested_limit=limit),
        )

    async def fetch_candles(
        self,
        symbol: str,
        *,
        timeframe: Timeframe,
        limit: int = 100,
        before_ms: int | None = None,
        after_ms: int | None = None,
        history: bool = False,
    ) -> tuple[OkxCandle, ...]:
        """UTC-aligned trade candles, oldest first, with explicit forming confirmation."""
        symbol = self._symbol(symbol)
        limit = self._limit(limit, ep.CANDLE_LIMIT_MAX)
        if type(timeframe) is not Timeframe or type(history) is not bool:
            raise self._fail(MarketRestFault.REJECTED, "candles", "local:timeframe")
        params = [("instId", symbol), ("bar", ep.KLINE_INTERVALS[timeframe]), ("limit", str(limit))]
        params.extend(self._times(before_ms, after_ms))
        endpoint = ep.HISTORY_CANDLES if history else ep.CANDLES
        return await self._read(
            endpoint,
            tuple(params),
            lambda payload: parse_candles(payload, timeframe=timeframe, requested_limit=limit),
        )

    async def fetch_trades(self, symbol: str, *, limit: int = 100) -> tuple[OkxTrade, ...]:
        """Recent trades; one malformed row invalidates the ordered page."""
        symbol = self._symbol(symbol)
        limit = self._limit(limit, ep.TRADE_LIMIT_MAX)
        result = await self._read(
            ep.TRADES,
            (("instId", symbol), ("limit", str(limit))),
            lambda payload: parse_trades(payload, symbol=symbol),
        )
        if len(result) > limit:
            raise self._fail(MarketRestFault.UNREADABLE, "trades", "parse:too_many_rows")
        return result

    async def fetch_funding_history(
        self,
        symbol: str,
        *,
        limit: int = 100,
        before_ms: int | None = None,
        after_ms: int | None = None,
    ) -> tuple[OkxFundingHistoryRow, ...]:
        """An ordered funding page; its intervals are taken from actual settlement times."""
        symbol = self._symbol(symbol)
        limit = self._limit(limit, ep.FUNDING_LIMIT_MAX)
        params = (("instId", symbol), ("limit", str(limit)), *self._times(before_ms, after_ms))
        result = await self._read(
            ep.FUNDING_HISTORY,
            params,
            lambda payload: parse_funding_history(payload, symbol=symbol),
        )
        if len(result) > limit:
            raise self._fail(MarketRestFault.UNREADABLE, "funding_history", "parse:too_many_rows")
        return result

    async def fetch_position_tiers(
        self, symbol: str, *, inst_family: str, quantity_step: Decimal, isolated: bool = True
    ) -> OkxPositionTiers:
        """Complete family tiers with public-read provenance and contract QUANTITY basis."""
        symbol = self._symbol(symbol)
        family = self._symbol(inst_family)
        if symbol != f"{family}-SWAP" or type(isolated) is not bool:
            raise self._fail(MarketRestFault.REJECTED, "position_tiers", "local:family")
        if (
            type(quantity_step) is not Decimal
            or not quantity_step.is_finite()
            or quantity_step <= 0
        ):
            raise self._fail(MarketRestFault.REJECTED, "position_tiers", "local:quantity_step")
        params = (
            *self._type(),
            ("tdMode", "isolated" if isolated else "cross"),
            ("instFamily", family),
        )
        return await self._read(
            ep.POSITION_TIERS,
            params,
            lambda payload: parse_position_tiers(
                payload,
                symbol=symbol,
                inst_family=family,
                quantity_step=quantity_step,
                as_of_utc_ns=self._clock.now_utc_ns(),
            ),
        )

    async def fetch_system_status(self) -> tuple[object, ...]:
        """Maintenance facts; rate-limited to the documented one request per five seconds."""
        return self._batch(await self._read(ep.SYSTEM_STATUS, (), parse_system_status))

    def diagnostics(self) -> OkxReadDiagnostics:
        """A snapshot requiring no request."""
        return OkxReadDiagnostics(
            self._unreadable,
            self._rejected,
            tuple(self._samples),
            MappingProxyType(dict(self._faults)),
        )

    def _type(self) -> tuple[tuple[str, str], ...]:
        return (("instType", self._client.settings.inst_type.value),)

    def _type_id(self, symbol: str | None) -> tuple[tuple[str, str], ...]:
        return self._type() if symbol is None else (*self._type(), ("instId", self._symbol(symbol)))

    def _symbol(self, symbol: str) -> str:
        try:
            return check_symbol(symbol)
        except ValueError:
            raise self._fail(MarketRestFault.REJECTED, "public_read", "local:symbol") from None

    def _limit(self, value: int, maximum: int) -> int:
        try:
            return check_limit(value, maximum)
        except ValueError:
            raise self._fail(MarketRestFault.REJECTED, "public_read", "local:limit") from None

    def _times(self, before: int | None, after: int | None) -> tuple[tuple[str, str], ...]:
        values: list[tuple[str, str]] = []
        for key, value in (("before", before), ("after", after)):
            if value is not None:
                if type(value) is not int or not 0 <= value <= 2**63 - 1:
                    raise self._fail(MarketRestFault.REJECTED, "public_read", "local:time")
                values.append((key, str(value)))
        return tuple(values)

    def _requested[T](self, rows: tuple[T, ...], symbol: str | None) -> tuple[T, ...]:
        if symbol is not None and (len(rows) != 1 or getattr(rows[0], "symbol", None) != symbol):
            raise self._fail(MarketRestFault.UNREADABLE, "public_read", "parse:wrong_instrument")
        return rows

    def _batch[T](self, result: Parsed[tuple[T, ...]]) -> tuple[T, ...]:
        self._rows(result.rejected, result.samples)
        return result.value

    def _rows(self, rejected: int, samples: tuple[str, ...]) -> None:
        self._rejected += rejected
        for sample in samples:
            if len(self._samples) < MAX_SAMPLES:
                self._samples.append(safe_sample(sample))

    def _fail(self, fault: MarketRestFault, operation: str, rule: str) -> MarketRestError:
        self._faults[fault] = self._faults.get(fault, 0) + 1
        return MarketRestError(fault, safe_sample(f"{operation}:{rule}"))

    async def _read[T](
        self,
        endpoint: ep.ReadEndpoint,
        params: tuple[tuple[str, str], ...],
        parser: Callable[[object], T],
    ) -> T:
        try:
            payload = await self._client.get(endpoint, params)
        except ExchangeReadError as failure:
            outcome = failure.outcome
            if outcome.rule.startswith("transport:"):
                fault = _transport_fault(outcome.rule)
            elif outcome.rule == "local:pool_full":
                fault = MarketRestFault.BUDGET_REFUSED
            elif outcome.outcome_class is OutcomeClass.RATE_LIMITED:
                fault = MarketRestFault.THROTTLED
            elif outcome.outcome_class in {OutcomeClass.REJECTED, OutcomeClass.AUTH_OR_CLOCK}:
                fault = MarketRestFault.REJECTED
            elif outcome.outcome_class is OutcomeClass.RETRYABLE_FAILURE:
                fault = MarketRestFault.SERVER_ERROR
            else:
                fault = MarketRestFault.UNREADABLE
            error = self._fail(fault, endpoint.name, outcome.rule)
            error.http_status = outcome.http_status
            error.exchange_code = outcome.exchange_code
            error.asked_wait_s = outcome.retry_after_s
            error.retry_after_ns = (
                None if outcome.retry_after_s is None else outcome.retry_after_s * NS_PER_S
            )
            raise error from None
        except RequestRefusedError:
            raise self._fail(
                MarketRestFault.REJECTED, endpoint.name, "local:transport_refused"
            ) from None
        except TransportClosedError:
            raise self._fail(
                MarketRestFault.UNREACHABLE, endpoint.name, "transport:closed_or_refused"
            ) from None
        try:
            return parser(payload)
        except (ParseFailure, ValueError):
            self._unreadable += 1
            raise self._fail(
                MarketRestFault.UNREADABLE, endpoint.name, "parse:invalid_answer"
            ) from None
