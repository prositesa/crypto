"""The PUBLIC market-data READ endpoints of Bybit V5, and nothing else (multi-venue task MV7).

Owner document: the multi-venue plan of 2026-10-16 (.cache/mv-design/PLAN.md task MV7, the line
    "endpoints.py: the READ table (GET, path, signed?, rate class)": ``/v5/market/time``,
    ``instruments-info``, ``tickers``, ``orderbook``, ``kline``, ``mark-price-kline``,
    ``index-price-kline``, ``funding/history``, ``open-interest``, ``risk-limit``, ``recent-trade``
    and ``/v5/system/status``; its AMENDMENT FV of 2026-10-23: "the parsers keep refusing what they
    refuse today; FV7 and FV13-FV15 add the new segments by appending parse rules"); the Bybit V5
    pages DOC https://bybit-exchange.github.io/docs/v5/market/* and v5/system-status (the limits
    below; no saved copy exists in .cache, so the ranges are the documents' as the plan's research
    read them, and every captured request of LA-MV1, .cache/mv-design/fixtures/bybit, fits them).
Filled in: multi-venue task MV7, READ SIDE ONLY.

SCOPE LAW. This table is the complete list of requests the Bybit read client can make. Every row is
an unsigned HTTP GET of public data (``ReadEndpoint`` refuses a signed row, and the transport has no
other method). Every path is a V5 market READ of the scope rule ``VENUE_READ_GROUPS`` (``market``)
or the exact read ``system/status`` of ``VENUE_READS`` (tests/architecture/rules/scope.py): no row
needed a new grant. A row also names the query parameters it may carry; the client refuses any other
parameter before anything is sent, so a request cannot be widened by a caller.

Rate class. Every public request of one IP costs ONE request of the IP pool (600 per 5 s, both
origins; ``budget.py``), whatever the endpoint: Bybit publishes no weights for the market reads
(DOC v5/rate-limit). Every row is in lane DATA.

Category. ``BybitCategory`` is the ``category`` parameter of the V5 market reads. It has ONE member
today, ``linear`` (the USDT perpetuals of the listing segment BYBIT_LINEAR); the FV tasks append
``inverse``, ``spot`` and ``option`` with their own parse rules (seam of the AMENDMENT FV), never by
loosening a row here.
"""

import re
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import Final

from trader.adapters.bybit.budget import Lane
from trader_domain.candles import Timeframe

_API_VERSION: Final = "v5"
_MIN_PATH_PARTS: Final = 4
"""``/v5/<group>/<name>``: an empty part before the first slash, the version, at least two more."""
_SEGMENT: Final = re.compile(r"[a-z][a-z-]*")

# -- parameter names (DOC v5/market/*) -------------------------------------------------------

CATEGORY_PARAM: Final = "category"
SYMBOL_PARAM: Final = "symbol"
STATUS_PARAM: Final = "status"
LIMIT_PARAM: Final = "limit"
CURSOR_PARAM: Final = "cursor"
INTERVAL_PARAM: Final = "interval"
END_PARAM: Final = "end"
START_TIME_PARAM: Final = "startTime"
END_TIME_PARAM: Final = "endTime"
INTERVAL_TIME_PARAM: Final = "intervalTime"

# -- limits (DOC v5/market/*; LIVE 2026-10-15 where a capture shows one) ----------------------

INSTRUMENTS_PAGE_LIMIT_MAX: Final = 1_000
"""DOC v5/market/instrument: ``limit`` 1 to 1000, default 500 (FV research section 4.3: "500 per
page by default, cursor; more than 500 linear symbols exist"). LIVE 2026-10-15: ``limit=1000``
answered the 906 Trading rows in one page."""
ORDERBOOK_LIMIT_MAX: Final = 500
"""DOC v5/market/orderbook: linear ``limit`` 1 to 500, default 25 (LIVE: 50 answered 50 a side)."""
KLINE_LIMIT_MAX: Final = 1_000
"""DOC v5/market/kline (and the mark and index price klines): ``limit`` 1 to 1000, default 200."""
FUNDING_LIMIT_MAX: Final = 200
"""DOC v5/market/history-fund-rate: ``limit`` 1 to 200, default 200."""
OPEN_INTEREST_LIMIT_MAX: Final = 200
"""DOC v5/market/open-interest: ``limit`` 1 to 200, default 50."""
RECENT_TRADE_LIMIT_MAX: Final = 1_000
"""DOC v5/market/recent-trade: linear ``limit`` 1 to 1000, default 500."""


class BybitCategory(StrEnum):
    """The ``category`` of a V5 market read. One member today (see the module docstring)."""

    LINEAR = "linear"


class OpenInterestInterval(StrEnum):
    """The ``intervalTime`` values of ``open-interest`` (DOC; LIVE 2026-10-15 ``5min``)."""

    MIN5 = "5min"
    MIN15 = "15min"
    MIN30 = "30min"
    H1 = "1h"
    H4 = "4h"
    D1 = "1d"


KLINE_INTERVALS: Final = MappingProxyType(
    {
        Timeframe.M1: "1",
        Timeframe.M3: "3",
        Timeframe.M5: "5",
        Timeframe.M15: "15",
        Timeframe.M30: "30",
        Timeframe.H1: "60",
        Timeframe.H4: "240",
        Timeframe.D1: "D",
    }
)
"""The Bybit ``interval`` text of each timeframe of M§13 (DOC v5/market/kline: 1, 3, 5, 15, 30, 60,
120, 240, 360, 720, D, W, M; LIVE 2026-10-15 ``1`` and ``D``). A TOTAL table over ``Timeframe``:
the client sends nothing else, because an interval Bybit does not know is NOT an error there
(LIVE: ``interval=7`` answered retCode 0 with an EMPTY list)."""
TIMEFRAME_OF_INTERVAL: Final = MappingProxyType(
    {text: frame for frame, text in KLINE_INTERVALS.items()}
)
"""The inverse of ``KLINE_INTERVALS``: the timeframe of a Bybit interval text."""


class ResponseCap(StrEnum):
    """Which size cap an answer gets (``BybitReadSettings``)."""

    TIME = "TIME"
    ORDINARY = "ORDINARY"
    BULK = "BULK"
    """The answers of every symbol: instruments (849,838 bytes for 906 rows LIVE) and tickers
    (678,155 bytes for 912 rows LIVE)."""


class RateClass(StrEnum):
    """What a request costs (DOC v5/rate-limit)."""

    IP_POOL = "IP_POOL"
    """One request of the IP pool of 600 per 5 s; no per-UID limit (public, unsigned)."""


@dataclass(frozen=True, slots=True)
class ReadEndpoint:
    """One row of the read table: an unsigned GET of public data.

    ``params`` are the query parameters the row may carry and ``required`` those it must carry;
    ``source`` cites the document and the capture.

    Raises (on construction):
        ValueError: the row is signed, a required parameter is not a parameter of the row, or the
            path is not a V5 path.
    """

    name: str
    path: str
    params: frozenset[str]
    required: frozenset[str]
    cap: ResponseCap
    source: str
    signed: bool = False
    rate_class: RateClass = RateClass.IP_POOL
    lane: Lane = Lane.DATA

    def __post_init__(self) -> None:
        """Refuse a row that the public read table may not hold."""
        if self.signed:
            raise ValueError("the Bybit public read table has no signed row (task MV7)")
        if not self.required <= self.params:
            raise ValueError("a required parameter is not a parameter of the row")
        parts = self.path.split("/")
        if (
            len(parts) < _MIN_PATH_PARTS
            or parts[0]
            or parts[1] != _API_VERSION
            or not all(_SEGMENT.fullmatch(part) for part in parts[2:])
        ):
            raise ValueError("a row's path is a plain V5 path")


_SYMBOL_PAGE: Final = frozenset({CATEGORY_PARAM, SYMBOL_PARAM})
_KLINE_PARAMS: Final = frozenset(
    {CATEGORY_PARAM, SYMBOL_PARAM, INTERVAL_PARAM, END_PARAM, LIMIT_PARAM}
)
_KLINE_REQUIRED: Final = frozenset({CATEGORY_PARAM, SYMBOL_PARAM, INTERVAL_PARAM, LIMIT_PARAM})

SERVER_TIME: Final = ReadEndpoint(
    name="server_time",
    path="/v5/market/time",
    params=frozenset(),
    required=frozenset(),
    cap=ResponseCap.TIME,
    source="DOC v5/market/time; LIVE 2026-10-15 time.json and time_bytick.json (both origins)",
)
INSTRUMENTS: Final = ReadEndpoint(
    name="instruments_info",
    path="/v5/market/instruments-info",
    params=frozenset({CATEGORY_PARAM, STATUS_PARAM, LIMIT_PARAM, CURSOR_PARAM}),
    required=frozenset({CATEGORY_PARAM, LIMIT_PARAM}),
    cap=ResponseCap.BULK,
    source=(
        "DOC v5/market/instrument (cursor pagination); LIVE 2026-10-15 instruments_linear_* "
        "(906 Trading rows at limit 1000, two cursor pages of the Closed list)"
    ),
)
TICKERS: Final = ReadEndpoint(
    name="tickers",
    path="/v5/market/tickers",
    params=_SYMBOL_PAGE,
    required=frozenset({CATEGORY_PARAM}),
    cap=ResponseCap.BULK,
    source="DOC v5/market/tickers; LIVE 2026-10-15 tickers_linear_* (912 rows of 32 keys)",
)
ORDERBOOK: Final = ReadEndpoint(
    name="orderbook",
    path="/v5/market/orderbook",
    params=frozenset({CATEGORY_PARAM, SYMBOL_PARAM, LIMIT_PARAM}),
    required=frozenset({CATEGORY_PARAM, SYMBOL_PARAM, LIMIT_PARAM}),
    cap=ResponseCap.ORDINARY,
    source="DOC v5/market/orderbook; LIVE 2026-10-15 orderbook_*_l50.json",
)
KLINE: Final = ReadEndpoint(
    name="kline",
    path="/v5/market/kline",
    params=_KLINE_PARAMS,
    required=_KLINE_REQUIRED,
    cap=ResponseCap.ORDINARY,
    source="DOC v5/market/kline; LIVE 2026-10-15 kline_btcusdt_*.json (newest row first)",
)
MARK_PRICE_KLINE: Final = ReadEndpoint(
    name="mark_price_kline",
    path="/v5/market/mark-price-kline",
    params=_KLINE_PARAMS,
    required=_KLINE_REQUIRED,
    cap=ResponseCap.ORDINARY,
    source="DOC v5/market/mark-kline; LIVE 2026-10-15 mark_price_kline_btcusdt_1m_l5.json",
)
INDEX_PRICE_KLINE: Final = ReadEndpoint(
    name="index_price_kline",
    path="/v5/market/index-price-kline",
    params=_KLINE_PARAMS,
    required=_KLINE_REQUIRED,
    cap=ResponseCap.ORDINARY,
    source="DOC v5/market/index-kline; LIVE 2026-10-15 index_price_kline_btcusdt_1m_l5.json",
)
FUNDING_HISTORY: Final = ReadEndpoint(
    name="funding_history",
    path="/v5/market/funding/history",
    params=frozenset(
        {CATEGORY_PARAM, SYMBOL_PARAM, START_TIME_PARAM, END_TIME_PARAM, LIMIT_PARAM}
    ),
    required=frozenset({CATEGORY_PARAM, SYMBOL_PARAM, LIMIT_PARAM}),
    cap=ResponseCap.ORDINARY,
    source="DOC v5/market/history-fund-rate; LIVE 2026-10-15 funding_history_*_l10.json",
)
OPEN_INTEREST: Final = ReadEndpoint(
    name="open_interest",
    path="/v5/market/open-interest",
    params=frozenset(
        {CATEGORY_PARAM, SYMBOL_PARAM, INTERVAL_TIME_PARAM, LIMIT_PARAM, CURSOR_PARAM}
    ),
    required=frozenset({CATEGORY_PARAM, SYMBOL_PARAM, INTERVAL_TIME_PARAM, LIMIT_PARAM}),
    cap=ResponseCap.ORDINARY,
    source="DOC v5/market/open-interest; LIVE 2026-10-15 open_interest_btcusdt_5min_l5.json",
)
RISK_LIMIT: Final = ReadEndpoint(
    name="risk_limit",
    path="/v5/market/risk-limit",
    params=_SYMBOL_PAGE,
    required=_SYMBOL_PAGE,
    cap=ResponseCap.ORDINARY,
    source="DOC v5/market/risk-limit; LIVE 2026-10-15 risk_limit_*.json (35 and 30 tiers)",
)
RECENT_TRADE: Final = ReadEndpoint(
    name="recent_trade",
    path="/v5/market/recent-trade",
    params=frozenset({CATEGORY_PARAM, SYMBOL_PARAM, LIMIT_PARAM}),
    required=frozenset({CATEGORY_PARAM, SYMBOL_PARAM, LIMIT_PARAM}),
    cap=ResponseCap.ORDINARY,
    source="DOC v5/market/recent-trade; LIVE 2026-10-15 recent_trade_btcusdt_l20.json",
)
SYSTEM_STATUS: Final = ReadEndpoint(
    name="system_status",
    path="/v5/system/status",
    params=frozenset(),
    required=frozenset(),
    cap=ResponseCap.ORDINARY,
    source="DOC v5/system-status (keyless); LIVE 2026-10-15 system_status.json (empty list)",
)

READ_ENDPOINTS: Final = MappingProxyType(
    {
        endpoint.name: endpoint
        for endpoint in (
            SERVER_TIME,
            INSTRUMENTS,
            TICKERS,
            ORDERBOOK,
            KLINE,
            MARK_PRICE_KLINE,
            INDEX_PRICE_KLINE,
            FUNDING_HISTORY,
            OPEN_INTEREST,
            RISK_LIMIT,
            RECENT_TRADE,
            SYSTEM_STATUS,
        )
    }
)
"""Every request the Bybit read client can make, by name: the plan's twelve reads, public GETs."""

READ_PATHS: Final = frozenset(endpoint.path for endpoint in READ_ENDPOINTS.values())
"""The distinct paths of the read table."""


def is_listed(endpoint: object) -> bool:
    """True when ``endpoint`` is, by IDENTITY, a row of ``READ_ENDPOINTS`` (a copy is not)."""
    return any(endpoint is row for row in READ_ENDPOINTS.values())


__all__ = [
    "CATEGORY_PARAM",
    "CURSOR_PARAM",
    "END_PARAM",
    "END_TIME_PARAM",
    "FUNDING_HISTORY",
    "FUNDING_LIMIT_MAX",
    "INDEX_PRICE_KLINE",
    "INSTRUMENTS",
    "INSTRUMENTS_PAGE_LIMIT_MAX",
    "INTERVAL_PARAM",
    "INTERVAL_TIME_PARAM",
    "KLINE",
    "KLINE_INTERVALS",
    "KLINE_LIMIT_MAX",
    "LIMIT_PARAM",
    "MARK_PRICE_KLINE",
    "OPEN_INTEREST",
    "OPEN_INTEREST_LIMIT_MAX",
    "ORDERBOOK",
    "ORDERBOOK_LIMIT_MAX",
    "READ_ENDPOINTS",
    "READ_PATHS",
    "RECENT_TRADE",
    "RECENT_TRADE_LIMIT_MAX",
    "RISK_LIMIT",
    "SERVER_TIME",
    "START_TIME_PARAM",
    "STATUS_PARAM",
    "SYMBOL_PARAM",
    "SYSTEM_STATUS",
    "TICKERS",
    "TIMEFRAME_OF_INTERVAL",
    "BybitCategory",
    "OpenInterestInterval",
    "RateClass",
    "ReadEndpoint",
    "ResponseCap",
    "is_listed",
]
