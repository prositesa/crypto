"""Listings, reads, series and the policy for the coin-map tests (multi-venue plan, task MV2).

The LIVE rows of tests/unit/venues/data (README there) become ``CoinListing`` the way the venue
adapters of tasks MV7 and MV8 will build them; the rest are small synthetic helpers.
"""

import json
import random
from collections.abc import Iterable, Mapping
from decimal import Decimal
from functools import cache
from pathlib import Path
from typing import Any, Final

from trader_domain.coin_map import (
    ALIAS_BARS,
    MINUTE_MS,
    CoinListing,
    CoinMapPolicy,
    MarkRead,
    MinuteCloses,
    bybit_special_treatment,
    bybit_underlying,
    okx_underlying,
)
from trader_domain.contract_family import ContractFamily, ContractVenue, classify_contract
from trader_domain.venues import InstrumentKey

DATA: Final = Path(__file__).resolve().parent / "data"
POLICY: Final = CoinMapPolicy(
    max_price_dev=Decimal("0.02"),
    confirm_reads=2,
    confirm_gap_s=60,
    alias_rho=Decimal("0.95"),
)
"""The plan's defaults (map.max_price_dev 0.02, map.confirm_reads 2, map.confirm_gap_s 60,
map.alias_rho 0.95)."""
AS_OF_MS: Final = 1_792_099_620_000
"""A whole minute just after both ticker captures of tickers_mv2.json (2026-10-15 21:27 UTC)."""
READ_1_MS: Final = AS_OF_MS - MINUTE_MS
READ_2_MS: Final = AS_OF_MS
SERIES_START_MS: Final = AS_OF_MS - ALIAS_BARS * MINUTE_MS
"""The first bar of a full alias window whose last bar closes exactly at ``AS_OF_MS``."""

USD_M: Final = ContractVenue.USD_M
COIN_M: Final = ContractVenue.COIN_M
BYBIT: Final = ContractVenue.BYBIT_LINEAR
OKX: Final = ContractVenue.OKX_SWAP


def key(segment: ContractVenue, symbol: str) -> InstrumentKey:
    """The instrument key of ``symbol`` on ``segment``."""
    return InstrumentKey(segment, symbol)


def listing(
    segment: ContractVenue,
    symbol: str,
    coin_text: str,
    *,
    quote: str = "USDT",
    family: ContractFamily = ContractFamily.CRYPTO_PERPETUAL,
    trading: bool = True,
    special_treatment: bool = False,
) -> CoinListing:
    """A listing with the usual defaults: a trading USDT crypto perpetual."""
    return CoinListing(
        key=key(segment, symbol),
        coin_text=coin_text,
        quote=quote,
        family=family,
        trading=trading,
        special_treatment=special_treatment,
    )


def _rows(name: str, part: str | None = None) -> list[dict[str, Any]]:
    document = json.loads((DATA / name).read_text(encoding="utf-8"))
    rows = document["rows"] if part is None else document["rows"][part]
    return [dict(zip(document["columns"], row, strict=True)) for row in rows]


@cache
def binance_listings() -> tuple[CoinListing, ...]:
    """Every USD-M and COIN-M row of the 2026-10-15 exchangeInfo, as the Binance hub sees them."""
    found: list[CoinListing] = []
    for segment in (USD_M, COIN_M):
        for row in _rows("binance_instruments_mv2.json", segment.value):
            family = classify_contract(
                segment, row["contractType"], row["underlyingType"], row["symbol"], None
            )
            found.append(
                listing(
                    segment,
                    row["symbol"],
                    row["baseAsset"],
                    quote=row["quoteAsset"],
                    family=family,
                    trading=row["status"] == "TRADING",
                )
            )
    return tuple(found)


@cache
def bybit_listings() -> tuple[CoinListing, ...]:
    """The rows task MV7 admits (LinearPerpetual, USDT, Trading), family from ``symbolType`` and
    the gold RWA row (``baseCoin``, H-FV8)."""
    found: list[CoinListing] = []
    for row in _rows("bybit_instruments_mv2.json"):
        admitted = (row["contractType"], row["quoteCoin"], row["status"])
        if admitted != ("LinearPerpetual", "USDT", "Trading"):
            continue
        underlying = bybit_underlying(row["symbolType"], row["baseCoin"]).value
        family = classify_contract(BYBIT, "PERPETUAL", underlying, row["symbol"], row["symbol"])
        found.append(
            listing(
                BYBIT,
                row["symbol"],
                row["baseCoin"],
                family=family,
                special_treatment=bybit_special_treatment(row["tags"]),
            )
        )
    return tuple(found)


@cache
def okx_listings() -> tuple[CoinListing, ...]:
    """The rows task MV8 admits (USDT, linear, live, normal), family from ``instCategory`` and the
    gold RWA row (``ctValCcy``, C-FV22)."""
    found: list[CoinListing] = []
    for row in _rows("okx_instruments_mv2.json"):
        admitted = (row["settleCcy"], row["ctType"], row["state"], row["ruleType"])
        if admitted != ("USDT", "linear", "live", "normal"):
            continue
        underlying = okx_underlying(row["instCategory"], row["ctValCcy"]).value
        family = classify_contract(OKX, "PERPETUAL", underlying, row["instId"], row["instId"])
        found.append(listing(OKX, row["instId"], row["ctValCcy"], family=family))
    return tuple(found)


def live_listings() -> tuple[CoinListing, ...]:
    """The three venues' admitted rows of 2026-10-15."""
    return (*binance_listings(), *bybit_listings(), *okx_listings())


def live_listing(segment: ContractVenue, symbol: str) -> CoinListing:
    """One LIVE row by its key."""
    wanted = key(segment, symbol)
    return next(item for item in live_listings() if item.key == wanted)


@cache
def _tickers() -> Mapping[str, Any]:
    loaded: dict[str, Any] = json.loads((DATA / "tickers_mv2.json").read_text(encoding="utf-8"))
    return loaded


def bybit_mark(symbol: str) -> Decimal:
    """The LIVE Bybit mark of ``symbol`` (2026-10-15)."""
    return Decimal(_tickers()["bybit_mark"][symbol])


def okx_last(inst_id: str) -> Decimal:
    """The LIVE OKX last price of ``inst_id`` (2026-10-15; the tickers carry no mark)."""
    return Decimal(_tickers()["okx_last"][inst_id])


def read(at_ms: int, marks: Mapping[InstrumentKey, Decimal | str]) -> MarkRead:
    """A read of ``marks`` (text is turned into Decimal)."""
    return MarkRead(at_ms, {k: Decimal(v) if isinstance(v, str) else v for k, v in marks.items()})


def two_reads(marks: Mapping[InstrumentKey, Decimal | str]) -> tuple[MarkRead, MarkRead]:
    """The same marks read twice, exactly the confirmation gap apart."""
    return read(READ_1_MS, marks), read(READ_2_MS, marks)


def walk(seed: int, start: str, count: int = ALIAS_BARS) -> tuple[Decimal, ...]:
    """A deterministic random walk of ``count`` closes (moves of at most 0.2% a minute)."""
    rng = random.Random(seed)  # noqa: S311 - deterministic synthetic test data
    price = Decimal(start)
    closes: list[Decimal] = []
    quantum = Decimal(start).scaleb(-12)
    for _ in range(count):
        step = Decimal(rng.randint(-2000, 2000)).scaleb(-6)
        price = (price * (1 + step)).quantize(quantum)
        closes.append(price)
    return tuple(closes)


def shadow(closes: Iterable[Decimal], seed: int, ratio: str) -> tuple[Decimal, ...]:
    """``closes`` times ``ratio`` with a tiny independent noise (at most 0.01%): the same token
    under another ticker, the way an alias trades."""
    rng = random.Random(seed)  # noqa: S311 - deterministic synthetic test data
    factor = Decimal(ratio)
    found: list[Decimal] = []
    for close in closes:
        noise = Decimal(rng.randint(-100, 100)).scaleb(-6)
        found.append((close * factor * (1 + noise)).quantize(close.scaleb(-10)))
    return tuple(found)


def series(
    instrument: InstrumentKey, closes: tuple[Decimal, ...], start_ms: int = SERIES_START_MS
) -> MinuteCloses:
    """The 1-minute closes of ``instrument`` from ``start_ms``."""
    return MinuteCloses(instrument, start_ms, closes)
