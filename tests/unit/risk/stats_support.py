"""Builders and oracles of the statistics tests (Phase 4 plan, task R5).

The captured klines of ``tests/unit/risk/data`` (README there) become ``Candle`` series judged by
the exchange clock of their capture: the techniques investigator fetched them during the 05:00 UTC
hour of 2026-10-15, so the newest row of every file is the forming bar. ``NOW_MS`` is a moment in
that hour; with an uncertainty of 0 the newest closed 1h bar opens at 04:00 and the newest closed
1d bar is 2026-10-14.

The fixtures hold 499 rows (498 closed 1h bars), fewer than the 720 bars ``risk.inv.min_1h_bars``
and fewer than the 500 aligned 1h returns ``risk.inv.corr_1h_min_bars`` ask for. ``stats_method``
therefore lowers both to 480 (plan R5, VT-09: "these tests build RiskMethod with min_1h_bars 480
and say why"); every other constant is the registry default.

The oracles (``oracle_*``) are written from the plan text alone with plain floats and
``fractions.Fraction`` and never call ``trader_domain.risk_stats``.
"""

import gzip
import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from typing import Any, Final

from tests.unit.risk.support import make_method
from trader_domain.candles import Candle, CandleKind, CandleSource, Timeframe
from trader_domain.contract_family import ContractFamily, ContractVenue, UnderlyingKind
from trader_domain.risk_inputs import SeriesCompleteness
from trader_domain.risk_limits import RiskMethod
from trader_domain.risk_stats import BarClock, CoinSeries
from trader_domain.venues import InstrumentKey

DATA: Final = Path(__file__).resolve().parent / "data"
DOMAIN_DATA: Final = Path(__file__).resolve().parents[1] / "domain" / "data"
NOW_MS: Final = 1_792_040_430_000
"""2026-10-15 05:00:30 UTC, inside the hour the fixtures were fetched."""
CLOCK: Final = BarClock(exchange_now_ms=NOW_MS, uncertainty_ms=0)
AS_OF_NS: Final = NOW_MS * 1_000_000
LOWERED_BARS: Final = 480
"""The fixtures' 498 closed 1h bars are below 720 and 500 (module docstring)."""
SYMBOLS: Final = (
    "BTCUSDT",
    "ETHUSDT",
    "SOLUSDT",
    "AVAXUSDT",
    "XAUUSDT",
    "TSLAUSDT",
    "BTCUSD_PERP",
)
_ZERO: Final = Decimal(0)


@dataclass(frozen=True)
class Listing:
    """What the engine knows of a fixture symbol: its coin and its instrument."""

    coin: str
    segment: ContractVenue
    family: ContractFamily
    underlying: UnderlyingKind


LISTINGS: Final = {
    "BTCUSDT": Listing("BTC", ContractVenue.USD_M, ContractFamily.CRYPTO_PERPETUAL, UnderlyingKind.COIN),
    "ETHUSDT": Listing("ETH", ContractVenue.USD_M, ContractFamily.CRYPTO_PERPETUAL, UnderlyingKind.COIN),
    "SOLUSDT": Listing("SOL", ContractVenue.USD_M, ContractFamily.CRYPTO_PERPETUAL, UnderlyingKind.COIN),
    "AVAXUSDT": Listing("AVAX", ContractVenue.USD_M, ContractFamily.CRYPTO_PERPETUAL, UnderlyingKind.COIN),
    "XAUUSDT": Listing(
        "XAU", ContractVenue.USD_M, ContractFamily.TRADIFI_PERPETUAL, UnderlyingKind.COMMODITY
    ),
    "TSLAUSDT": Listing(
        "TSLA", ContractVenue.USD_M, ContractFamily.TRADIFI_PERPETUAL, UnderlyingKind.EQUITY
    ),
    "BTCUSD_PERP": Listing(
        "BTC", ContractVenue.COIN_M, ContractFamily.COIN_M_PERPETUAL, UnderlyingKind.COIN
    ),
}  # fmt: skip


def stats_method(overrides: Mapping[str, object] | None = None) -> RiskMethod:
    """The registry method with the two 1h minimums lowered to 480 (module docstring)."""
    lowered = {"risk.inv.min_1h_bars": LOWERED_BARS, "risk.inv.corr_1h_min_bars": LOWERED_BARS}
    return make_method({**lowered, **(overrides or {})})


def _load(name: str) -> dict[str, Any]:
    with gzip.open(DATA / name, "rt", encoding="utf-8") as handle:
        document: dict[str, Any] = json.load(handle)
    return document


_KLINES: Final = {interval: _load(f"klines_{interval}.json.gz") for interval in ("1h", "1d")}


def raw_rows(symbol: str, interval: str) -> list[list[Any]]:
    """The captured rows ``[open_ms, open, high, low, close]`` of a fixture symbol."""
    rows: list[list[Any]] = _KLINES[interval]["symbols"][symbol]["rows"]
    return rows


def make_bar(  # noqa: PLR0913 - one bar is its prices and where it sits
    symbol: str,
    timeframe: Timeframe,
    open_ms: int,
    prices: Sequence[str | Decimal],
    *,
    closed: bool = True,
    kind: CandleKind = CandleKind.TRADE,
) -> Candle:
    """A bar with the four prices (open, high, low, close) and no volume."""
    first, high, low, close = (Decimal(value) for value in prices)
    return Candle(
        symbol=symbol,
        timeframe=timeframe,
        kind=kind,
        source=CandleSource.REST,
        open_time_ms=open_ms,
        close_time_ms=open_ms + timeframe.milliseconds - 1,
        open=first,
        high=high,
        low=low,
        close=close,
        volume=_ZERO,
        quote_volume=_ZERO,
        trades=0,
        taker_buy_volume=_ZERO,
        taker_buy_quote_volume=_ZERO,
        closed=closed,
    )


def fixture_bars(symbol: str, interval: str, *, forming: bool = False) -> tuple[Candle, ...]:
    """The captured bars, closed by ``NOW_MS``; with ``forming`` the forming bar is kept too,
    marked not closed (what a store must never hand out)."""
    timeframe = Timeframe(interval)
    bars = []
    for row in raw_rows(symbol, interval):
        open_ms = int(row[0])
        closed = open_ms + timeframe.milliseconds - 1 <= NOW_MS
        if closed or forming:
            bars.append(make_bar(symbol, timeframe, open_ms, row[1:5], closed=closed))
    return tuple(bars)


def completeness_of(bars: Sequence[Candle], *, incomplete: bool = False) -> SeriesCompleteness:
    """The store's view of exactly these bars (no gap)."""
    return SeriesCompleteness(
        symbol=bars[0].symbol,
        timeframe=bars[0].timeframe,
        bar_count=len(bars),
        first_open_ms=bars[0].open_time_ms,
        last_open_ms=bars[-1].open_time_ms,
        gap_count=0,
        incomplete=incomplete,
        as_of_utc_ns=AS_OF_NS,
    )


def series_of(
    symbol: str,
    *,
    bars_1h: tuple[Candle, ...] | None = None,
    bars_1d: tuple[Candle, ...] | None = None,
    completeness: SeriesCompleteness | None = None,
    coin: str | None = None,
) -> CoinSeries:
    """The ``CoinSeries`` of a fixture symbol (its captured bars unless given)."""
    listing = LISTINGS[symbol]
    hourly = fixture_bars(symbol, "1h") if bars_1h is None else bars_1h
    daily = fixture_bars(symbol, "1d") if bars_1d is None else bars_1d
    return CoinSeries(
        coin=listing.coin if coin is None else coin,
        key=InstrumentKey(listing.segment, symbol),
        family=listing.family,
        underlying=listing.underlying,
        bars_1h=hourly,
        bars_1d=daily,
        completeness_1h=completeness_of(hourly) if completeness is None and hourly else completeness,
    )


def synthetic_bars(
    symbol: str, timeframe: Timeframe, closes: Sequence[Decimal], *, last_open_ms: int
) -> tuple[Candle, ...]:
    """Contiguous closed bars ending at ``last_open_ms``: each opens at the previous close and
    its high and low are the larger and smaller of open and close (a flat bar has no range)."""
    step = timeframe.milliseconds
    first_open = last_open_ms - (len(closes) - 1) * step
    bars = []
    previous = closes[0]
    for index, close in enumerate(closes):
        prices = (previous, max(previous, close), min(previous, close), close)
        bars.append(make_bar(symbol, timeframe, first_open + index * step, prices))
        previous = close
    return tuple(bars)


LAST_1H_OPEN: Final = NOW_MS - NOW_MS % 3_600_000 - 3_600_000
LAST_1D_OPEN: Final = NOW_MS - NOW_MS % 86_400_000 - 86_400_000


# ---------------------------------------------------------------------------------------------
# Oracles (the plan's text in plain floats and Fractions; never the engine)
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class OracleVol:
    """The plan's volatility of one coin, unrounded."""

    sigma_1h: float
    sigma_1d: float
    sigma_ref: float
    readings: int


def _ewma(squares: Sequence[float], lam: float, seed: int) -> list[float | None]:
    out: list[float | None] = [None] * len(squares)
    if len(squares) < seed:
        return out
    level = math.fsum(squares[:seed]) / seed
    out[seed - 1] = level
    for index in range(seed, len(squares)):
        level = lam * level + (1 - lam) * squares[index]
        out[index] = level
    return out


def oracle_profile(returns: Sequence[float], hours: Sequence[int], n0: int) -> list[float]:
    """Mean squared return per hour over the overall mean square, shrunk toward 1 by ``n0``,
    scaled to average 1."""
    overall = math.fsum(r * r for r in returns) / len(returns)
    if overall == 0:
        return [1.0] * 24
    raw = []
    for hour in range(24):
        own = [r for r, h in zip(returns, hours, strict=True) if h == hour]
        ratio = (math.fsum(r * r for r in own) / len(own)) / overall if own else 1.0
        raw.append((len(own) * ratio + n0) / (len(own) + n0))
    scale = math.fsum(raw) / 24
    return [value / scale for value in raw]


def oracle_vol(  # noqa: PLR0913 - the plan's inputs, each spelled out
    bars_1h: Sequence[Candle],
    bars_1d: Sequence[Candle],
    *,
    lam_h: float,
    lam_d: float,
    floor: float,
    reference_days: int,
) -> OracleVol:
    """Seed 24, warm-up 168, shrinkage 30 (plan R5); the 1d EWMA seeded on 20 returns."""
    closes = [float(bar.close) for bar in bars_1h]
    returns = [closes[i] / closes[i - 1] - 1 for i in range(1, len(closes))]
    hours = [(bar.open_time_ms // 3_600_000) % 24 for bar in bars_1h[1:]]
    profile = oracle_profile(returns, hours, 30)
    path = _ewma([r * r / profile[h] for r, h in zip(returns, hours, strict=True)], lam_h, 24)
    dcloses = [float(bar.close) for bar in bars_1d]
    dreturns = [dcloses[i] / dcloses[i - 1] - 1 for i in range(1, len(dcloses))]
    dpath = [None, *_ewma([r * r for r in dreturns], lam_d, 20)]
    daily = {
        bar.open_time_ms: math.sqrt(level)
        for bar, level in zip(bars_1d, dpath, strict=True)
        if level is not None
    }
    readings = []
    sigma = 0.0
    for index in range(24 + 168 - 1, len(returns)):
        level = path[index]
        assert level is not None
        total = math.fsum(profile[(hours[index] + k) % 24] for k in range(1, 25))
        sigma = math.sqrt(level * total)
        if hours[index] == 23:
            day = bars_1h[index + 1].open_time_ms - 23 * 3_600_000
            if day in daily:
                readings.append(max(sigma, daily[day], floor))
    kept = sorted(readings[-reference_days:])
    middle = len(kept) // 2
    ref = kept[middle] if len(kept) % 2 else (kept[middle - 1] + kept[middle]) / 2
    return OracleVol(
        sigma_1h=sigma,
        sigma_1d=daily[bars_1d[-1].open_time_ms],
        sigma_ref=ref,
        readings=len(kept),
    )


def oracle_cvar(losses: Sequence[Fraction], days: Sequence[int], alpha: Fraction) -> Fraction:
    """The mean of the ``ceil(W (1 - alpha))`` largest losses, ties by the earlier day."""
    k = math.ceil(len(losses) * (1 - alpha))
    order = sorted(range(len(losses)), key=lambda t: (-losses[t], days[t]))
    return sum((losses[t] for t in order[:k]), Fraction(0)) / k


def oracle_components(edges: Mapping[tuple[str, str], bool], coins: Sequence[str]) -> set[frozenset[str]]:
    """The connected components of a graph (breadth first)."""
    seen: set[str] = set()
    parts: set[frozenset[str]] = set()
    for start in coins:
        if start in seen:
            continue
        queue, part = [start], {start}
        while queue:
            node = queue.pop()
            for other in coins:
                key = (min(node, other), max(node, other))
                if other not in part and edges.get(key, False):
                    part.add(other)
                    queue.append(other)
        seen |= part
        parts.add(frozenset(part))
    return parts


def ceil_quantum(value: Fraction, quantum: Decimal) -> Fraction:
    """``value`` rounded up to a whole number of ``quantum``."""
    step = Fraction(quantum)
    return math.ceil(value / step) * step
