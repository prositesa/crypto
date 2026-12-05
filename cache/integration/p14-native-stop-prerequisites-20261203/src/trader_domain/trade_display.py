"""Read-only Trade display values from the existing public market owner.

External number/type validation belongs to the Binance decoders. These values grant
no execution authority. Receipts are original ingress reads, never projection time.
"""

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from typing import Protocol

from trader_domain.candles import Candle
from trader_domain.contract_family import ContractRecord, ContractVenue
from trader_domain.market_models import DataSource, SymbolSnapshot
from trader_domain.market_quality import SymbolVerdict
from trader_domain.order_book import BookState, Level


class TradeVolumeUnit(StrEnum):
    """Meaning of Binance's v and q fields for this contract segment."""

    BASE_QUOTE = "BASE_QUOTE"
    CONTRACT_BASE = "CONTRACT_BASE"


@dataclass(frozen=True, slots=True, kw_only=True)
class Ticker24hTick:
    """Decoded rolling 24h fields; optional st is resolved against actual listing."""

    symbol: str
    event_ms: int | None
    price_change: Decimal
    price_change_percent: Decimal
    weighted_average_price: Decimal
    last_price: Decimal
    last_quantity: Decimal
    open_price: Decimal
    high_price: Decimal
    low_price: Decimal
    volume: Decimal
    counter_volume: Decimal
    open_time_ms: int
    close_time_ms: int
    first_trade_id: int
    last_trade_id: int
    trade_count: int
    pair: str | None = None
    venue_tag: int | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class TradeTicker24h(Ticker24hTick):
    """Listed rolling 24h observation, not a UTC-day statistic.

    volume/counter_volume preserve Binance v/q. USD-M uses base/quote;
    COIN-M uses contracts/base. No invented USD conversion occurs here.
    """

    venue: ContractVenue
    volume_unit: TradeVolumeUnit


@dataclass(frozen=True, slots=True, kw_only=True)
class AggregateTrade:
    """An aggregate execution print; quantity is contracts for COIN-M.

    buyer_maker=True means the aggressor sold. Aggregate ids are not individual
    execution ids; gaps in them do not prove an exact lost-print count.
    """

    symbol: str
    event_ms: int
    trade_ms: int
    aggregate_id: int
    price: Decimal
    quantity: Decimal
    first_trade_id: int
    last_trade_id: int
    buyer_maker: bool
    normal_quantity: Decimal | None = None
    venue_tag: int | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class TradeOpenInterest:
    """Current exchange open interest, in base units (UM) or contracts (CM)."""

    symbol: str
    venue: ContractVenue
    exchange_ms: int
    quantity: Decimal


@dataclass(frozen=True, slots=True, kw_only=True)
class ObservedTicker24h:
    ticker: TradeTicker24h
    received_mono_ns: int
    source: DataSource
    connection: str | None
    generation: int | None


@dataclass(frozen=True, slots=True, kw_only=True)
class ObservedAggregateTrade:
    trade: AggregateTrade
    venue: ContractVenue
    received_mono_ns: int
    connection: str
    generation: int


@dataclass(frozen=True, slots=True, kw_only=True)
class ObservedOpenInterest:
    interest: TradeOpenInterest
    received_mono_ns: int


@dataclass(frozen=True, slots=True, kw_only=True)
class Ticker24hEvents:
    stream: str
    ticks: tuple[Ticker24hTick, ...]
    rejected: int = 0
    samples: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class AggregateTradeEvent:
    stream: str
    trade: AggregateTrade


@dataclass(frozen=True, slots=True, kw_only=True)
class TradeUniverseRow:
    record: ContractRecord
    snapshot: SymbolSnapshot
    verdict: SymbolVerdict
    ticker24h: ObservedTicker24h | None


@dataclass(frozen=True, slots=True, kw_only=True)
class TradeUniversePage:
    as_of_mono_ns: int
    revision: int
    rows: tuple[TradeUniverseRow, ...]
    next_after: str | None


class TradeSelectionState(StrEnum):
    SELECTED = "SELECTED"
    CAPACITY = "CAPACITY"
    NOT_SELECTED = "NOT_SELECTED"


@dataclass(frozen=True, slots=True, kw_only=True)
class TradeBookView:
    """Actual bounded book levels and completeness, using exact JSON-safe price/quantity values."""

    symbol: str
    version: int
    last_update_id: int
    state: BookState
    bids: tuple[Level, ...]
    asks: tuple[Level, ...]
    bid_frontier: Decimal | None
    ask_frontier: Decimal | None
    complete_bid: bool
    complete_ask: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class TradeSymbolDetail:
    as_of_mono_ns: int
    selection: TradeSelectionState
    record: ContractRecord
    snapshot: SymbolSnapshot
    verdict: SymbolVerdict
    ticker24h: ObservedTicker24h | None
    open_interest: ObservedOpenInterest | None
    book: TradeBookView | None
    book_verified_mono_ns: int | None
    closed_candles: tuple[Candle, ...]
    forming_candle: Candle | None
    candle_observed_mono_ns: int | None
    forming_received_mono_ns: int | None
    recent_trades: tuple[ObservedAggregateTrade, ...]


class TradeDisplayKind(StrEnum):
    TICKER24H = "TICKER24H"
    AGGREGATE_TRADE = "AGGREGATE_TRADE"
    OPEN_INTEREST = "OPEN_INTEREST"
    BOOK = "BOOK"
    CANDLE = "CANDLE"
    SNAPSHOT = "SNAPSHOT"
    UNAVAILABLE = "UNAVAILABLE"


@dataclass(frozen=True, slots=True, kw_only=True)
class TradeDisplayChange:
    symbol: str
    kind: TradeDisplayKind
    ticker24h: ObservedTicker24h | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class Ticker24hPageRead:
    venue: ContractVenue
    ticks: tuple[TradeTicker24h, ...]
    body_available_mono_ns: int


@dataclass(frozen=True, slots=True, kw_only=True)
class OpenInterestRead:
    interest: TradeOpenInterest
    body_available_mono_ns: int


class TradeDisplayRest(Protocol):
    """Two unsigned reads made by the Hub through its existing shared-budget client."""

    async def fetch_trade_tickers_24h(self, *, venue: ContractVenue) -> Ticker24hPageRead: ...

    async def fetch_trade_open_interest(
        self, *, venue: ContractVenue, symbol: str
    ) -> OpenInterestRead: ...
