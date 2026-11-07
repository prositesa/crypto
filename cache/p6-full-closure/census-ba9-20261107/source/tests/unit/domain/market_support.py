"""Shared helpers of the market model tests (Phase 3, task T5): captured rows and small builders.

The captured rows are the public ``exchangeInfo`` bodies of both Binance Futures hosts, taken on
Saturday 2026-10-10 at 08:10 UTC (tests/unit/domain/data, described in its README): ``rows`` holds
the classification fields of EVERY symbol, ``full_rows`` holds the filters too for a chosen part.
This module turns a row into the domain objects and does nothing else. It is a test helper that
repeats, in a few lines, what the REST parser of task T8 does for the real listing; the tests do
not depend on that parser.
"""

import ast
import json
from decimal import Decimal
from pathlib import Path
from typing import Any, Final

from trader_domain.contract_family import (
    ContractFamily,
    ContractRecord,
    ContractVenue,
    classify_contract,
)
from trader_domain.market_models import (
    BookTop,
    DataSource,
    KlineBar,
    Listing,
    MarkPriceTick,
)

DATA_DIR: Final = Path(__file__).resolve().parent / "data"
FETCHED_UTC_NS: Final = 1_791_619_800_000_000_000
"""2026-10-10 08:10:00 UTC in nanoseconds: the moment of the captured listings."""
PERPETUAL_DELIVERY_MS: Final = 4_133_404_800_000
"""The far-future ``deliveryDate`` of a live perpetual (LIVE 2026-10-10)."""

VENUES: Final = {"fapi": ContractVenue.USD_M, "dapi": ContractVenue.COIN_M}
IO_ROOTS: Final = frozenset(
    {"asyncio", "socket", "ssl", "time", "threading", "os", "httpx", "httpx2", "websockets"}
)
"""Top-level modules that an L0 module of the market records must not import."""


def imported_modules(path: Path) -> set[str]:
    """Every module a source file imports (the dotted name as written)."""
    imported: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module is not None:
            imported.add(node.module)
    return imported


def load_capture(label: str) -> dict[str, Any]:
    """The captured file of one host: ``fapi`` or ``dapi``."""
    path = DATA_DIR / f"exchange_rows_{label}.json"
    loaded: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return loaded


def status_text(row: dict[str, Any]) -> str:
    """The status of a row: ``status`` on fapi, ``contractStatus`` on dapi (decision D22)."""
    text = row.get("status", row.get("contractStatus"))
    assert isinstance(text, str)
    return text


def family_of_row(venue: ContractVenue, row: dict[str, Any]) -> ContractFamily:
    """The family of a classification row, through ``classify_contract`` only."""
    return classify_contract(
        venue, row["contractType"], row.get("underlyingType"), row["symbol"], row.get("pair")
    )


def _filter(row: dict[str, Any], filter_type: str) -> dict[str, Any] | None:
    for item in row["filters"]:
        if item["filterType"] == filter_type:
            found: dict[str, Any] = item
            return found
    return None


def record_from_row(venue: ContractVenue, row: dict[str, Any]) -> ContractRecord:
    """A ``ContractRecord`` from a FULL captured row (one that still has its filters)."""
    price = _filter(row, "PRICE_FILTER")
    lot = _filter(row, "LOT_SIZE")
    notional = _filter(row, "MIN_NOTIONAL")
    percent = _filter(row, "PERCENT_PRICE")
    assert price is not None
    assert lot is not None
    contract_size = row.get("contractSize")
    return ContractRecord(
        symbol=row["symbol"],
        pair=row["pair"],
        venue=venue,
        contract_type_raw=row["contractType"],
        status_raw=status_text(row),
        underlying_raw=row["underlyingType"],
        base_asset=row["baseAsset"],
        quote_asset=row["quoteAsset"],
        margin_asset=row["marginAsset"],
        tick_size=price["tickSize"],
        step_size=lot["stepSize"],
        min_price=price["minPrice"],
        max_price=price["maxPrice"],
        contract_size=None if contract_size is None else Decimal(contract_size),
        delivery_ms=row.get("deliveryDate"),
        onboard_ms=row.get("onboardDate"),
        percent_price_up=None if percent is None else percent["multiplierUp"],
        percent_price_down=None if percent is None else percent["multiplierDown"],
        min_notional=None if notional is None else notional["notional"],
    )


def captured_listing(label: str) -> Listing:
    """The full captured rows of one host as a ``Listing`` (35 USD-M rows, 30 COIN-M rows)."""
    venue = VENUES[label]
    capture = load_capture(label)
    records = tuple(record_from_row(venue, row) for row in capture["full_rows"])
    return Listing(venue=venue, records=records, fetched_utc_ns=FETCHED_UTC_NS)


def captured_record(label: str, symbol: str) -> ContractRecord:
    """The record of one symbol among the full captured rows."""
    record = captured_listing(label).get(symbol)
    assert record is not None, symbol
    return record


def make_record(**overrides: Any) -> ContractRecord:
    """A BTCUSDT-like USD-M perpetual record; any field can be overridden by keyword."""
    fields: dict[str, Any] = {
        "symbol": "BTCUSDT",
        "pair": "BTCUSDT",
        "venue": ContractVenue.USD_M,
        "contract_type_raw": "PERPETUAL",
        "status_raw": "TRADING",
        "underlying_raw": "COIN",
        "base_asset": "BTC",
        "quote_asset": "USDT",
        "margin_asset": "USDT",
        "tick_size": Decimal("0.10"),
        "step_size": Decimal("0.001"),
        "min_price": Decimal("556.80"),
        "max_price": Decimal(4529764),
        "delivery_ms": PERPETUAL_DELIVERY_MS,
        "onboard_ms": 1_567_965_300_000,
        "percent_price_up": Decimal("1.0500"),
        "percent_price_down": Decimal("0.9500"),
        "min_notional": Decimal(50),
    }
    fields.update(overrides)
    return ContractRecord(**fields)


def make_coin_m_record(**overrides: Any) -> ContractRecord:
    """A BTCUSD_PERP-like COIN-M perpetual record (contract size 100, margin in BTC)."""
    fields: dict[str, Any] = {
        "symbol": "BTCUSD_PERP",
        "pair": "BTCUSD",
        "venue": ContractVenue.COIN_M,
        "quote_asset": "USD",
        "margin_asset": "BTC",
        "tick_size": Decimal("0.1"),
        "step_size": Decimal(1),
        "min_price": Decimal(1000),
        "max_price": Decimal(4520958),
        "contract_size": Decimal(100),
        "onboard_ms": 1_597_042_800_000,
        "min_notional": None,
    }
    fields.update(overrides)
    return make_record(**fields)


def book_top(**overrides: Any) -> BookTop:
    """The captured BTCUSDT ``bookTicker`` frame of 2026-10-10 08:08:01 (plan Appendix C)."""
    fields: dict[str, Any] = {
        "symbol": "BTCUSDT",
        "bid": Decimal("82784.30"),
        "bid_qty": Decimal("6.401"),
        "ask": Decimal("82784.40"),
        "ask_qty": Decimal("5.654"),
        "update_id": 11_781_078_308_680,
        "event_ms": 1_791_619_681_137,
        "tx_ms": 1_791_619_681_137,
        "source": DataSource.STREAM,
        "venue_tag": 1,
    }
    fields.update(overrides)
    return BookTop(**fields)


def mark_tick(**overrides: Any) -> MarkPriceTick:
    """The captured BTCUSDT ``markPriceUpdate`` frame of 2026-10-10 08:05:57 (live-shapes c1)."""
    fields: dict[str, Any] = {
        "symbol": "BTCUSDT",
        "mark": Decimal("82786.24767391"),
        "index": Decimal("82830.84630435"),
        "funding_rate": Decimal("-0.00000500"),
        "next_funding_ms": 1_791_648_000_000,
        "event_ms": 1_791_619_557_000,
        "source": DataSource.STREAM,
        "venue_tag": 1,
    }
    fields.update(overrides)
    return MarkPriceTick(**fields)


def kline_bar(**overrides: Any) -> KlineBar:
    """The first row of the captured REST klines of BTCUSDT 1m (architect-module-plan, 08:10)."""
    fields: dict[str, Any] = {
        "open_time_ms": 1_791_619_740_000,
        "close_time_ms": 1_791_619_799_999,
        "open": Decimal("82784.50"),
        "high": Decimal("82784.50"),
        "low": Decimal("82780.90"),
        "close": Decimal("82781.90"),
        "volume": Decimal("23.197"),
        "quote_volume": Decimal("1920348.78580"),
        "trades": 716,
        "taker_buy_volume": Decimal("5.101"),
        "taker_buy_quote_volume": Decimal("422283.55180"),
    }
    fields.update(overrides)
    return KlineBar(**fields)
