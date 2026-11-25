"""The PUBLIC market-data READ endpoints of both Binance futures hosts, and nothing else (Phase 3).

Owner document: research/binance.md BX-RL-01 to BX-RL-03 (one weight pool for ``fapi`` and ``dapi``,
the used-weight header, 429 and 418), BX-FLT-01 (``exchangeInfo``), BX-ENV-07 (non-ASCII symbols),
BX section 4.2 (weights); the Phase 3 design of 2026-10-10 (decisions D1, D11, D20 to D23, task T8,
Appendix B and C); EXECUTION.md 12 (lane DATA).
Filled in: Phase 3 (AR-P-03), READ SIDE ONLY.

SCOPE LAW. This table lists the requests the market client can make. Every one is an unsigned HTTP
GET of public data (``ReadEndpoint.signed`` is False on every row and the transport has no other
method). Nothing here reads an account, an order, a trade tape or a user stream: the paths that
Binance offers for those are not in this module, and a test pins that none of them is.

Weights (Appendix B, DOC and LIVE 2026-10-10) are charged to the ONE pool of 2400 per minute that
``fapi`` and ``dapi`` share (``BinanceReadSettings.coin_m_origin`` has no budget of its own), always
in lane DATA:

* ``exchangeInfo`` 1 on both hosts. The ``serverTime`` in its body is a frozen stamp, 25 hours old
  on BOTH hosts (LIVE), and is never used.
* ``depth``: ``limit`` 5, 10, 20 and 50 cost 2; 100 costs 5; 500 costs 10; 1000 costs 20 (DOC and
  LIVE agree). Any other limit is refused locally. One row per weight tier, because
  ``ReadClient.get`` takes the weight from the row.
* ``klines``: the DOC table is charged, never less than the live cost (decision D1): ``limit``
  below 100 costs 1, below 500 costs 2, up to 1000 costs 5, above costs 10. LIVE clean readings
  were 99 = 1, 100 = 1, 101 = 2, 500 = 2, 501 = 5, so the two tables disagree at 100 and 500;
  every Phase 3 page asks for 499 bars, which costs 2 under both. The ``dapi`` parameter is
  ``symbol`` and never ``pair`` (LIVE: ``pair`` answers -1121 on the klines of ``dapi``).
* ``bookTicker`` without a symbol: 5 on both hosts; with a symbol 2. The used-weight header of this
  endpoint is documented as inaccurate (BX-RL-02) and LIVE the header equalled the call's own weight
  and the next reading did not include it, so the budget charges its own estimate on both hosts.
* ``premiumIndex`` without a symbol: 10 on both hosts. With a symbol it is 1 on ``fapi`` (LIVE) and
  10 flat on ``dapi`` (DOC; LIVE 1): ``dapi`` is charged 10. The ``pair`` parameter of ``dapi`` is
  ignored by the exchange (LIVE).
* ``tradingSchedule`` (``fapi`` only) 5. ``time`` 1.

Lanes. Every row built here is in lane DATA. The three rows shared with the Phase 2 table
(``server_time``, ``exchange_info`` and ``book_ticker``) are the SAME objects and keep the lane
RECON of that table. ``WeightBudget.admit`` tells only PROTECT from the other lanes today, so the
word has no effect; the day the budget gets a quota per lane, the market client needs DATA copies
of those three rows (T8 review F6).

Paths this module must NEVER name (a test asserts it): ``historicalTrades`` (a keyless call still
costs 200 weight and answers 401), ``aggTrades``, ``trades``, ``forceOrders``, ``allForceOrders``
and any ``/futures/data`` path. They are out of Phase 3 (decision D19).

USD-M rolling 24h statistics, official reference (DOC 2026-11-14):
https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/24hr-Ticker-Price-Change-Statistics
"""

from types import MappingProxyType
from typing import Final

from trader.adapters.binance.budget import Lane
from trader.adapters.binance.endpoints import (
    BOOK_TICKER,
    EXCHANGE_INFO,
    SERVER_TIME,
    SYMBOL_PARAM,
    EvidenceTag,
    HostKind,
    ReadEndpoint,
    ResponseCap,
)
from trader_domain.candles import KLINE_MAX_LIMIT, kline_weight
from trader_domain.contract_family import ContractVenue
from trader_domain.venues import require_binance_segment

INTERVAL_PARAM: Final = "interval"
LIMIT_PARAM: Final = "limit"
END_TIME_PARAM: Final = "endTime"
START_TIME_PARAM: Final = "startTime"

DEPTH_WEIGHT_BY_LIMIT: Final = MappingProxyType(
    {5: 2, 10: 2, 20: 2, 50: 2, 100: 5, 500: 10, 1000: 20}
)
"""``limit`` of ``depth`` to its IP weight (DOC and LIVE 2026-10-10 agree). Any other ``limit`` is
refused locally: the exchange rounds it to a neighbour and the weight would be a guess."""
DEPTH_LIMITS: Final = tuple(DEPTH_WEIGHT_BY_LIMIT)
KLINE_WEIGHTS: Final = (1, 2, 5, 10)
"""The weight tiers of ``klines``."""
DEPTH_WEIGHTS: Final = (2, 5, 10, 20)
"""The weight tiers of ``depth``."""

_WEIGHT_EXCHANGE_INFO: Final = 1
_WEIGHT_BOOK_ONE_SYMBOL: Final = 2
_WEIGHT_BOOK_ALL_SYMBOLS: Final = 5
_WEIGHT_PREMIUM_ONE_SYMBOL_USD_M: Final = 1
_WEIGHT_PREMIUM_ALL_SYMBOLS: Final = 10
_WEIGHT_TRADING_SCHEDULE: Final = 5

_SOURCE_LIVE: Final = (
    "Phase 3 plan decision {decision} and Appendix B; weights DOC and LIVE 2026-10-10 "
    "(usdm-rest and coinm captures)"
)


def _row(  # noqa: PLR0913 - a table row, every column is a fact
    name: str,
    path: str,
    *,
    host: HostKind,
    weight: int,
    weight_without_symbol: int | None = None,
    cap: ResponseCap = ResponseCap.ORDINARY,
    source: str,
    weight_header_reliable: bool = True,
) -> ReadEndpoint:
    """One unsigned, lane DATA, VERIFIED row of the market table."""
    return ReadEndpoint(
        name=name,
        path=path,
        host=host,
        signed=False,
        weight_with_symbol=weight,
        weight_without_symbol=weight if weight_without_symbol is None else weight_without_symbol,
        lane=Lane.DATA,
        cap=cap,
        source=source,
        evidence=EvidenceTag.VERIFIED,
        weight_header_reliable=weight_header_reliable,
    )


# -- exchangeInfo ----------------------------------------------------------------------------

COIN_M_EXCHANGE_INFO: Final = _row(
    "coin_m_exchange_info",
    "/dapi/v1/exchangeInfo",
    host=HostKind.COIN_M,
    weight=_WEIGHT_EXCHANGE_INFO,
    cap=ResponseCap.EXCHANGE_INFO,
    source="BX-FLT-01, BX section 4.2; 30 symbols, contractStatus and contractSize (plan D22)",
)

# -- depth: one row per weight tier and host -------------------------------------------------


def _depth_row(host: HostKind, weight: int) -> ReadEndpoint:
    coin_m = host is HostKind.COIN_M
    return _row(
        f"{'coin_m_' if coin_m else ''}depth_w{weight}",
        "/dapi/v1/depth" if coin_m else "/fapi/v1/depth",
        host=host,
        weight=weight,
        source=_SOURCE_LIVE.format(
            decision="T8 (depth: 5/10/20/50 = 2, 100 = 5, 500 = 10, 1000 = 20)"
        ),
    )


DEPTH_ROWS: Final = MappingProxyType(
    {
        (host, weight): _depth_row(host, weight)
        for host in (HostKind.FUTURES, HostKind.COIN_M)
        for weight in DEPTH_WEIGHTS
    }
)
"""The depth rows by (host, weight)."""

# -- klines: one row per weight tier and host ------------------------------------------------


def _klines_row(host: HostKind, weight: int) -> ReadEndpoint:
    coin_m = host is HostKind.COIN_M
    return _row(
        f"{'coin_m_' if coin_m else ''}klines_w{weight}",
        "/dapi/v1/klines" if coin_m else "/fapi/v1/klines",
        host=host,
        weight=weight,
        source=_SOURCE_LIVE.format(decision="D1 (the DOC table is charged; every page asks 499)"),
    )


KLINES_ROWS: Final = MappingProxyType(
    {
        (host, weight): _klines_row(host, weight)
        for host in (HostKind.FUTURES, HostKind.COIN_M)
        for weight in KLINE_WEIGHTS
    }
)
"""The klines rows by (host, weight)."""


# P5 E15 public mark history, official fapi/dapi docs checked 2026-10-29.
# Same documented LIMIT weight tiers as contract klines; no key or trade tape.
def _mark_price_klines_row(host: HostKind, weight: int) -> ReadEndpoint:
    coin_m = host is HostKind.COIN_M
    return _row(
        f"{'coin_m_' if coin_m else ''}mark_price_klines_w{weight}",
        "/dapi/v1/markPriceKlines" if coin_m else "/fapi/v1/markPriceKlines",
        host=host,
        weight=weight,
        source="P5 E15/section8; Binance official Mark Price Kline docs, DOC 2026-10-29",
    )


MARK_PRICE_KLINES_ROWS: Final = MappingProxyType(
    {
        (host, weight): _mark_price_klines_row(host, weight)
        for host in (HostKind.FUTURES, HostKind.COIN_M)
        for weight in KLINE_WEIGHTS
    }
)

# -- the all-symbol and single reads ---------------------------------------------------------

COIN_M_BOOK_TICKER: Final = _row(
    "coin_m_book_ticker",
    "/dapi/v1/ticker/bookTicker",
    host=HostKind.COIN_M,
    weight=_WEIGHT_BOOK_ONE_SYMBOL,
    weight_without_symbol=_WEIGHT_BOOK_ALL_SYMBOLS,
    source=(
        "BX-RL-02 and plan D11 (header inaccurate: the budget charges its own estimate); weights "
        "DOC 2026-10-10, answer is an array with a pair and a lastUpdateId (plan D22)"
    ),
    weight_header_reliable=False,
)
PREMIUM_INDEX: Final = _row(
    "premium_index",
    "/fapi/v1/premiumIndex",
    host=HostKind.FUTURES,
    weight=_WEIGHT_PREMIUM_ONE_SYMBOL_USD_M,
    weight_without_symbol=_WEIGHT_PREMIUM_ALL_SYMBOLS,
    source=(
        "Phase 3 plan Appendix B: 10 without a symbol (927 rows with 3 ghost symbols, plan D23), "
        "1 with one (LIVE 2026-10-10, an object and not an array, plan D22)"
    ),
)
COIN_M_PREMIUM_INDEX: Final = _row(
    "coin_m_premium_index",
    "/dapi/v1/premiumIndex",
    host=HostKind.COIN_M,
    weight=_WEIGHT_PREMIUM_ALL_SYMBOLS,
    source=(
        "Phase 3 plan Appendix B: 10 flat on dapi (DOC; LIVE with a symbol it was 1, the DOC cost "
        "is charged); the pair parameter is ignored by the exchange (LIVE); an array answer"
    ),
)
TRADING_SCHEDULE: Final = _row(
    "trading_schedule",
    "/fapi/v1/tradingSchedule",
    host=HostKind.FUTURES,
    weight=_WEIGHT_TRADING_SCHEDULE,
    source=(
        "Phase 3 plan T8 and decision D18: the sessions of the six TradFi market groups, a week "
        "back and a week forward (LIVE 2026-10-10 usdm-rest 43_tradingSchedule)"
    ),
)

COIN_M_FUNDING_HISTORY: Final = _row(
    "coin_m_funding_history",
    "/dapi/v1/fundingRate",
    host=HostKind.COIN_M,
    weight=1,
    source=(
        "Binance COIN-M Market Data / Funding Rate History, official docs 2026-10-22; "
        "root funding-official-docs-boundary 8fb7c1e9: weight 1, limit 1000, inclusive window"
    ),
)

USD_M_FUNDING_HISTORY: Final = _row(
    "usdm_funding_history",
    "/fapi/v1/fundingRate",
    host=HostKind.FUTURES,
    weight=1,
    source=(
        "Binance USD-M fundingRate official docs 2026-11-08: shared500/5min/IP with fundingInfo; "
        "explicit limit1000/inclusive window. Public counter observation9a28b3f3 shows increment0. "
        "The original budget minimum1 is charged conservatively as engineering overhead, "
        "NOT a claim that the API documents weight1; separate shared request quota is required."
    ),
)


USD_M_QUOTE_STATISTICS_24H: Final = _row(
    "usdm_quote_statistics_24h",
    "/fapi/v1/ticker/24hr",
    host=HostKind.FUTURES,
    weight=1,
    weight_without_symbol=40,
    source=(
        "Binance USD-M 24hr Ticker Price Change Statistics, official DOC 2026-11-14; "
        "single symbol1/all symbols40 (official reference in module documentation)"
    ),
)


COIN_M_TRADE_TICKERS_24H: Final = _row(
    "coin_m_trade_tickers_24h",
    "/dapi/v1/ticker/24hr",
    host=HostKind.COIN_M,
    weight=1,
    weight_without_symbol=40,
    source="Official Binance COIN-M rolling 24h statistics DOC 2026-11-24; single1/all40",
)

USD_M_TRADE_OPEN_INTEREST: Final = _row(
    "usdm_trade_open_interest",
    "/fapi/v1/openInterest",
    host=HostKind.FUTURES,
    weight=1,
    source="Official Binance USD-M present open interest DOC 2026-11-24; public IPweight1",
)

COIN_M_TRADE_OPEN_INTEREST: Final = _row(
    "coin_m_trade_open_interest",
    "/dapi/v1/openInterest",
    host=HostKind.COIN_M,
    weight=1,
    source="Official Binance COIN-M present open interest DOC 2026-11-24; public IPweight1",
)


MARKET_ENDPOINTS: Final = MappingProxyType(
    {
        endpoint.name: endpoint
        for endpoint in (
            SERVER_TIME,
            EXCHANGE_INFO,
            COIN_M_EXCHANGE_INFO,
            *DEPTH_ROWS.values(),
            *KLINES_ROWS.values(),
            *MARK_PRICE_KLINES_ROWS.values(),
            BOOK_TICKER,
            COIN_M_BOOK_TICKER,
            PREMIUM_INDEX,
            COIN_M_PREMIUM_INDEX,
            TRADING_SCHEDULE,
            COIN_M_FUNDING_HISTORY,
            USD_M_FUNDING_HISTORY,
            USD_M_QUOTE_STATISTICS_24H,
            COIN_M_TRADE_TICKERS_24H,
            USD_M_TRADE_OPEN_INTEREST,
            COIN_M_TRADE_OPEN_INTEREST,
        )
    }
)
"""Every request the market client can make, by name. Public GETs only, by construction. Three rows
(``server_time``, ``exchange_info`` and ``book_ticker``) are the rows of the Phase 2 table
(``endpoints.READ_ENDPOINTS``), shared on purpose."""

MARKET_PATHS: Final = frozenset(endpoint.path for endpoint in MARKET_ENDPOINTS.values())
"""The distinct paths of the market table."""


# -- choosing a row ----------------------------------------------------------------------------


def _host_of(venue: ContractVenue) -> HostKind:
    require_binance_segment(venue)  # a Bybit or OKX segment never reaches the COIN-M arm
    return HostKind.FUTURES if venue is ContractVenue.USD_M else HostKind.COIN_M


def depth_weight(limit: int) -> int:
    """The IP weight of a ``depth`` request of ``limit`` levels (5, 10, 20, 50, 100, 500, 1000).

    Raises:
        ValueError: ``limit`` is not one of the allowed values (a bool is not one).
    """
    if type(limit) is not int or limit not in DEPTH_WEIGHT_BY_LIMIT:
        raise ValueError("depth limit must be one of " + ", ".join(map(str, DEPTH_LIMITS)))
    return DEPTH_WEIGHT_BY_LIMIT[limit]


def depth_endpoint(venue: ContractVenue, limit: int) -> ReadEndpoint:
    """The depth row of ``venue`` whose weight is the cost of ``limit``.

    Raises:
        ValueError: ``venue`` is not a Binance segment, or ``limit`` is not an allowed depth limit.
    """
    return DEPTH_ROWS[(_host_of(venue), depth_weight(limit))]


def klines_endpoint(venue: ContractVenue, limit: int) -> ReadEndpoint:
    """The klines row of ``venue`` whose weight is the DOC cost of ``limit`` (1 to 1500).

    Raises:
        ValueError: ``venue`` is not a Binance segment, or ``limit`` is not an int from 1 to
            ``KLINE_MAX_LIMIT``.
    """
    return KLINES_ROWS[(_host_of(venue), kline_weight(limit))]


def mark_price_klines_endpoint(venue: ContractVenue, limit: int) -> ReadEndpoint:
    """The unsigned P5 mark history row; original kline weight/limit policy."""
    return MARK_PRICE_KLINES_ROWS[(_host_of(venue), kline_weight(limit))]


def exchange_info_endpoint(venue: ContractVenue) -> ReadEndpoint:
    """The ``exchangeInfo`` row of ``venue``.

    Raises:
        ValueError: ``venue`` is not a Binance segment (``require_binance_segment``).
    """
    require_binance_segment(venue)
    return EXCHANGE_INFO if venue is ContractVenue.USD_M else COIN_M_EXCHANGE_INFO


def book_ticker_endpoint(venue: ContractVenue) -> ReadEndpoint:
    """The ``bookTicker`` row of ``venue``.

    Raises:
        ValueError: ``venue`` is not a Binance segment (``require_binance_segment``).
    """
    require_binance_segment(venue)
    return BOOK_TICKER if venue is ContractVenue.USD_M else COIN_M_BOOK_TICKER


def premium_index_endpoint(venue: ContractVenue) -> ReadEndpoint:
    """The ``premiumIndex`` row of ``venue``.

    Raises:
        ValueError: ``venue`` is not a Binance segment (``require_binance_segment``).
    """
    require_binance_segment(venue)
    return PREMIUM_INDEX if venue is ContractVenue.USD_M else COIN_M_PREMIUM_INDEX


__all__ = [
    "COIN_M_BOOK_TICKER",
    "COIN_M_EXCHANGE_INFO",
    "COIN_M_FUNDING_HISTORY",
    "COIN_M_PREMIUM_INDEX",
    "DEPTH_LIMITS",
    "DEPTH_ROWS",
    "DEPTH_WEIGHTS",
    "DEPTH_WEIGHT_BY_LIMIT",
    "END_TIME_PARAM",
    "INTERVAL_PARAM",
    "KLINES_ROWS",
    "KLINE_MAX_LIMIT",
    "KLINE_WEIGHTS",
    "LIMIT_PARAM",
    "MARKET_ENDPOINTS",
    "MARKET_PATHS",
    "MARK_PRICE_KLINES_ROWS",
    "PREMIUM_INDEX",
    "START_TIME_PARAM",
    "SYMBOL_PARAM",
    "TRADING_SCHEDULE",
    "USD_M_FUNDING_HISTORY",
    "USD_M_QUOTE_STATISTICS_24H",
    "book_ticker_endpoint",
    "depth_endpoint",
    "depth_weight",
    "exchange_info_endpoint",
    "klines_endpoint",
    "mark_price_klines_endpoint",
    "premium_index_endpoint",
]


def trade_ticker24h_endpoint(venue: ContractVenue) -> ReadEndpoint:
    """The actual segment's rolling statistics row; omitting symbol charges40."""
    host = _host_of(venue)
    return USD_M_QUOTE_STATISTICS_24H if host is HostKind.FUTURES else COIN_M_TRADE_TICKERS_24H


def trade_open_interest_endpoint(venue: ContractVenue) -> ReadEndpoint:
    """The actual segment's present open-interest row, public weight1."""
    host = _host_of(venue)
    return USD_M_TRADE_OPEN_INTEREST if host is HostKind.FUTURES else COIN_M_TRADE_OPEN_INTEREST
