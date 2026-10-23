"""The complete unsigned OKX V5 GET table (MV8, .cache/mv-design/PLAN.md).

DOC: saved okx-v5/okx-docs-v5-en.txt, public/market/status sections, 2026-10-15.
Each row owns its permitted query names and an IP rate window. Instrument-specific
vendor pools are deliberately combined per endpoint: stricter, never extra capacity.
The status endpoint has a five-second window, unlike the two-second market windows.
FV adds segments through new rules; this table exposes SWAP public reads only.
"""

from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import Final

from trader_domain.candles import Timeframe


class OkxInstrumentType(StrEnum):
    """The one instrument type granted to the MV8 adapter."""

    SWAP = "SWAP"


class ResponseCap(StrEnum):
    """The answer-size class."""

    TIME = "TIME"
    ORDINARY = "ORDINARY"
    BULK = "BULK"


@dataclass(frozen=True, slots=True)
class ReadEndpoint:
    """One immutable public GET, with a bounded query and documented rate."""

    name: str
    path: str
    params: frozenset[str]
    required: frozenset[str]
    requests_per_window: int
    window_s: int = 2
    cap: ResponseCap = ResponseCap.ORDINARY
    signed: bool = False

    def __post_init__(self) -> None:
        """Refuse a signed or structurally invalid table row."""
        if self.signed or not self.required <= self.params:
            raise ValueError("a public row is unsigned with required names inside params")
        if self.requests_per_window < 1 or self.window_s < 1:
            raise ValueError("a rate window is positive")
        parts = self.path.split("/")
        if (
            parts[:3] != ["", "api", "v5"]
            or len(parts) != _PATH_PARTS
            or parts[3] not in {"public", "market", "system"}
            or not parts[4]
            or any(char not in "abcdefghijklmnopqrstuvwxyz-" for char in parts[4])
        ):
            raise ValueError("a public row has a plain V5 public/market/system path")


_PATH_PARTS: Final = 5
_TYPE: Final = frozenset({"instType"})
_ID: Final = frozenset({"instId"})
_TYPE_ID: Final = _TYPE | _ID
_HISTORY: Final = frozenset({"instId", "before", "after", "limit"})
_CANDLES: Final = _HISTORY | frozenset({"bar"})

SERVER_TIME: Final = ReadEndpoint("server_time", "/api/v5/public/time", frozenset(), frozenset(),
                                  10, cap=ResponseCap.TIME)
INSTRUMENTS: Final = ReadEndpoint("instruments", "/api/v5/public/instruments", _TYPE_ID, _TYPE,
                                 20, cap=ResponseCap.BULK)
FUNDING_RATE: Final = ReadEndpoint("funding_rate", "/api/v5/public/funding-rate", _ID, _ID, 10,
                                 cap=ResponseCap.BULK)
FUNDING_HISTORY: Final = ReadEndpoint("funding_history", "/api/v5/public/funding-rate-history",
                                    _HISTORY, _ID, 10)
OPEN_INTEREST: Final = ReadEndpoint("open_interest", "/api/v5/public/open-interest", _TYPE_ID,
                                  _TYPE, 20, cap=ResponseCap.BULK)
MARK_PRICE: Final = ReadEndpoint("mark_price", "/api/v5/public/mark-price", _TYPE_ID, _TYPE, 10,
                               cap=ResponseCap.BULK)
PRICE_LIMIT: Final = ReadEndpoint("price_limit", "/api/v5/public/price-limit", _ID, _ID, 20)
POSITION_TIERS: Final = ReadEndpoint("position_tiers", "/api/v5/public/position-tiers",
                                   frozenset({"instType", "tdMode", "instFamily"}),
                                   frozenset({"instType", "tdMode", "instFamily"}), 10)
TICKERS: Final = ReadEndpoint("tickers", "/api/v5/market/tickers", _TYPE, _TYPE, 20,
                            cap=ResponseCap.BULK)
ORDERBOOK: Final = ReadEndpoint("orderbook", "/api/v5/market/books", _ID | {"sz"}, _ID, 40)
CANDLES: Final = ReadEndpoint("candles", "/api/v5/market/candles", _CANDLES, _ID | {"bar"}, 40)
HISTORY_CANDLES: Final = ReadEndpoint("history_candles", "/api/v5/market/history-candles",
                                    _CANDLES, _ID | {"bar"}, 20)
TRADES: Final = ReadEndpoint("trades", "/api/v5/market/trades", _ID | {"limit"}, _ID, 100)
SYSTEM_STATUS: Final = ReadEndpoint("system_status", "/api/v5/system/status", frozenset(),
                                   frozenset(), 1, window_s=5)
READ_ENDPOINTS: Final = MappingProxyType({row.name: row for row in (
    SERVER_TIME, INSTRUMENTS, FUNDING_RATE, FUNDING_HISTORY, OPEN_INTEREST, MARK_PRICE,
    PRICE_LIMIT, POSITION_TIERS, TICKERS, ORDERBOOK, CANDLES, HISTORY_CANDLES, TRADES, SYSTEM_STATUS,
)})
READ_PATHS: Final = frozenset(row.path for row in READ_ENDPOINTS.values())
KLINE_INTERVALS: Final = MappingProxyType({
    Timeframe.M1: "1m", Timeframe.M3: "3m", Timeframe.M5: "5m", Timeframe.M15: "15m",
    Timeframe.M30: "30m", Timeframe.H1: "1H", Timeframe.H4: "4H", Timeframe.D1: "1Dutc",
})
TIMEFRAME_OF_INTERVAL: Final = MappingProxyType({value: key for key, value in KLINE_INTERVALS.items()})
ORDERBOOK_LIMIT_MAX: Final = 400
CANDLE_LIMIT_MAX: Final = 300
TRADE_LIMIT_MAX: Final = 500
FUNDING_LIMIT_MAX: Final = 400


def is_listed(endpoint: object) -> bool:
    """Identity membership prevents a forged path, even in an otherwise equal row."""
    return any(endpoint is row for row in READ_ENDPOINTS.values())
