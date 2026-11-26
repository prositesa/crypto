"""Fixtures of the scanner tests: the captured FX-1 and FX-4 extracts, the FX-6 hourly bars and
the FX-3 pump shapes expanded into kline pushes.

* ``data/fx1_scan.json.gz`` (CAPTURED): trimmed from the lane P0-5 FX-1 capture (README in data/).
* ``data/fx4_crash.json.gz`` (CAPTURED): the trade klines of the FX-4 crash days.
* FX-6 (CAPTURED): ``tests/unit/risk/data/klines_1h.json.gz``, the Phase 4 raw 1h klines (the plan
  names them for the BtcState and regime goldens; tests never read .cache).
* FX-3 (SYNTHETIC): ``PUMP_SHAPES`` below is the segment table of
  .cache/p10-design/fixtures/fx3/pump_shapes.py (lane P0-5), the same rows, and ``shape_pushes``
  expands one shape into scan-grade kline pushes of ALTUSDT: the trades of the DSL (evenly spaced,
  half-even on the tick, quantity on the step, a Bresenham taker side; no random number), summed
  into a push every 250 ms that had a trade and a closing push (x = true) at each minute end.
  ``calm_bars`` is the warm-up the shapes need (the DSL itself starts at its own minute 0): closed
  1m bars alternating +-``CALM_ZIGZAG_BPS`` around the base with the calm segment's volume.
"""

import gzip
import json
from dataclasses import dataclass
from decimal import Context, Decimal, localcontext
from fractions import Fraction
from functools import cache
from pathlib import Path
from typing import Final

from trader_domain.candles import Candle, CandleKind, CandleSource, Timeframe
from trader_domain.scan_features import KlinePush

DATA: Final = Path(__file__).resolve().parent / "data"
FX6_1H: Final = Path(__file__).resolve().parents[1] / "risk" / "data" / "klines_1h.json.gz"
MINUTE_MS: Final = 60_000
HOUR_MS: Final = 3_600_000
PUSH_STEP_MS: Final = 250
EPOCH: Final = 1_792_000_020_000
"""The FX-3 time axis: a whole minute (2026-10-14 20:27:00 UTC), SYNTHETIC."""
CALM_ZIGZAG_BPS: Final = 2
CALM_BARS: Final = 780
"""Thirteen hours of calm bars: sigma's 720-bar warm-up plus the 60-bar volume baseline."""

Segment = tuple[int, int, int, int, int, int, int, int]
"""(t0_ms, t1_ms, bps0, bps1, trades_per_s, quote_usd_per_trade, taker_buy_pct, spread_bps)."""


@dataclass(frozen=True)
class PumpShape:
    """One FX-3 shape: its symbol's base, tick and step, and the segment table."""

    base: str
    tick: str
    step: str
    segments: tuple[Segment, ...]


_STEP_TAIL: Final = ((40_800, 80_000, 700, 700, 40, 300, 60, 6),)
PUMP_SHAPES: Final = {
    "STEP": PumpShape(
        "1.0000", "0.0001", "1",
        ((0, 40_000, 0, 0, 5, 200, 50, 4), (40_000, 40_800, 0, 700, 400, 400, 90, 6), *_STEP_TAIL),
    ),
    "RAMP": PumpShape(
        "1.0000", "0.0001", "1",
        (
            (0, 40_000, 0, 0, 5, 200, 50, 4),
            (40_000, 80_000, 0, 800, 60, 300, 70, 5),
            (80_000, 90_000, 800, 800, 20, 300, 55, 5),
        ),
    ),
    "SPIKE_REVERT_2S": PumpShape(
        "1.0000", "0.0001", "1",
        (
            (0, 40_000, 0, 0, 5, 200, 50, 4),
            (40_000, 40_200, 0, 300, 300, 400, 95, 8),
            (40_200, 41_500, 300, 0, 200, 400, 10, 8),
            (41_500, 60_000, 0, 0, 10, 200, 50, 4),
        ),
    ),
    "THIN_BOOK_PUMP": PumpShape(
        "1.0000", "0.0001", "1",
        (
            (0, 40_000, 0, 0, 2, 50, 50, 8),
            (40_000, 40_800, 0, 700, 100, 80, 90, 8),
            (40_800, 80_000, 700, 700, 5, 50, 60, 8),
        ),
    ),
    "STEP_IN_WARMUP": PumpShape(
        "1.0000", "0.0001", "1",
        (
            (0, 20_000, 0, 0, 5, 200, 50, 4),
            (20_000, 20_800, 0, 700, 400, 400, 90, 6),
            (20_800, 60_000, 700, 700, 40, 300, 60, 6),
        ),
    ),
}  # fmt: skip
"""The FX-3 tables (pump_shapes.py SHAPES; SPIKE_REVERT_2S_HOT, THIN_BOOK_WIDE and BTC_SHOCK have
the same ALTUSDT segments as SPIKE_REVERT_2S, THIN_BOOK_PUMP and STEP)."""
BTC_SHOCK_SEGMENTS: Final = (
    (0, 10_000, 0, 0, 20, 5_000, 50, 1),
    (10_000, 70_000, 0, -250, 80, 20_000, 20, 1),
    (70_000, 90_000, -250, -250, 20, 5_000, 50, 1),
)  # fmt: skip
"""The BTC segments of the FX-3 BTC_SHOCK shape (base 100000, tick 0.1, step 0.001)."""


# ---------------------------------------------------------------------------------------------
# Captured extracts
# ---------------------------------------------------------------------------------------------


@cache
def fx1() -> dict[str, object]:
    """The FX-1 extract (k40 windows, kline pushes, arrays, forceOrder, aggTrade, tops)."""
    with gzip.open(DATA / "fx1_scan.json.gz", "rt", encoding="utf-8") as handle:
        document: dict[str, object] = json.load(handle)
    return document


@cache
def fx4() -> dict[str, object]:
    """The FX-4 extract (trade klines of the three crash days)."""
    with gzip.open(DATA / "fx4_crash.json.gz", "rt", encoding="utf-8") as handle:
        document: dict[str, object] = json.load(handle)
    return document


@cache
def fx6_hourly() -> dict[str, list[list[object]]]:
    """FX-6: symbol -> closed 1h rows [open_ms, open, high, low, close] (the forming row cut)."""
    with gzip.open(FX6_1H, "rt", encoding="utf-8") as handle:
        document = json.load(handle)
    return {symbol: entry["rows"][:-1] for symbol, entry in document["symbols"].items()}


def candle(
    symbol: str, timeframe: Timeframe, open_ms: int, prices: tuple[str, str, str, str]
) -> Candle:
    """A closed REST TRADE candle from (open, high, low, close) texts."""
    open_, high, low, close = (Decimal(text) for text in prices)
    return Candle(
        symbol=symbol,
        timeframe=timeframe,
        kind=CandleKind.TRADE,
        source=CandleSource.REST,
        open_time_ms=open_ms,
        close_time_ms=open_ms + timeframe.milliseconds - 1,
        open=open_,
        high=high,
        low=low,
        close=close,
        volume=Decimal(0),
        quote_volume=Decimal(0),
        trades=0,
        taker_buy_volume=Decimal(0),
        taker_buy_quote_volume=Decimal(0),
        closed=True,
    )


def minute_candle(symbol: str, open_ms: int, close: str) -> Candle:
    """A closed 1m TRADE candle whose four prices are the close (BtcState reads closes only)."""
    return candle(symbol, Timeframe.M1, open_ms, (close, close, close, close))


def fx6_candles(symbol: str) -> list[Candle]:
    """The FX-6 1h candles of ``symbol``."""
    return [
        candle(
            symbol,
            Timeframe.H1,
            int(str(row[0])),
            (str(row[1]), str(row[2]), str(row[3]), str(row[4])),
        )
        for row in fx6_hourly()[symbol]
    ]


def decimal_fraction(value: Fraction) -> Decimal:
    """An exact terminating price/amount of the fixed FX-3 tick/step fixture."""
    with localcontext(Context(prec=50)):
        return Decimal(value.numerator) / Decimal(value.denominator)


def bar_pushes(symbol: str, rows: list[list[object]]) -> list[KlinePush]:
    """One closing push per bar row ``[open_ms, c, q, ...]``, at ``E = open + 60 s``."""
    return [
        KlinePush(
            symbol=symbol,
            event_ms=int(str(row[0])) + MINUTE_MS,
            open_ms=int(str(row[0])),
            close=Decimal(str(row[1])),
            quote_volume=Decimal(str(row[2])),
            taker_buy_quote=Decimal(str(row[4])) if len(row) > 4 else Decimal(0),
            trades=int(str(row[3])) if len(row) > 3 else 0,
            closed=True,
        )
        for row in rows
    ]


# ---------------------------------------------------------------------------------------------
# FX-3 expansion
# ---------------------------------------------------------------------------------------------


def _round(value: Fraction, unit: Fraction) -> Fraction:
    return round(value / unit) * unit


def _mid_bps(segments: tuple[Segment, ...], moment: int) -> Fraction:
    for t0, t1, b0, b1, *_ in segments:
        if t0 <= moment < t1:
            return Fraction(b0) + Fraction(b1 - b0) * Fraction(moment - t0, t1 - t0)
    raise ValueError("moment outside the shape")


@dataclass(frozen=True)
class Trade:
    """One scripted trade: offset from EPOCH, price, quantity, taker side BUY."""

    at_ms: int
    price: Fraction
    qty: Fraction
    taker_buy: bool


def shape_trades(segments: tuple[Segment, ...], base: str, tick: str, step: str) -> list[Trade]:
    """The DSL's trades (pump_shapes._trades), in time order."""
    base_value, tick_value, step_value = Fraction(base), Fraction(tick), Fraction(step)
    trades: list[Trade] = []
    for t0, t1, _b0, _b1, rate, usd, buy_pct, _spread in segments:
        duration = t1 - t0
        count = round(Fraction(rate * duration, 1000))
        acc = 0
        for k in range(count):
            moment = t0 + int(Fraction(duration) * (2 * k + 1) / (2 * count))
            mid = base_value * (1 + _mid_bps(segments, moment) / 10_000)
            price = _round(mid, tick_value)
            qty = max(step_value, _round(Fraction(usd) / price, step_value))
            acc += buy_pct
            buy = acc >= 100
            if buy:
                acc -= 100
            trades.append(Trade(moment, price, qty, buy))
    return sorted(trades, key=lambda trade: trade.at_ms)


def shape_pushes(name: str, symbol: str = "ALTUSDT") -> list[KlinePush]:
    """The kline pushes of one FX-3 shape: every 250 ms that had a trade, plus each minute's
    closing push (x = true, at the minute end), starting at ``EPOCH``."""
    shape = PUMP_SHAPES[name]
    trades = shape_trades(shape.segments, shape.base, shape.tick, shape.step)
    end = max(segment[1] for segment in shape.segments)
    pushes: list[KlinePush] = []
    index = 0
    quote = taker = Fraction(0)
    count = 0
    close = Fraction(shape.base)
    bar_open = 0
    for boundary in range(PUSH_STEP_MS, end + MINUTE_MS + 1, PUSH_STEP_MS):
        changed = False
        while index < len(trades) and trades[index].at_ms < boundary:
            trade = trades[index]
            if trade.at_ms // MINUTE_MS * MINUTE_MS != bar_open:
                break
            value = trade.price * trade.qty
            quote += value
            taker += value if trade.taker_buy else 0
            count += 1
            close = trade.price
            changed = True
            index += 1
        minute_end = boundary % MINUTE_MS == 0
        if changed or minute_end:
            pushes.append(
                KlinePush(
                    symbol=symbol,
                    event_ms=EPOCH + boundary,
                    open_ms=EPOCH + bar_open,
                    close=decimal_fraction(close),
                    quote_volume=decimal_fraction(quote),
                    taker_buy_quote=decimal_fraction(taker),
                    trades=count,
                    closed=minute_end,
                )
            )
        if minute_end:
            bar_open = boundary
            quote = taker = Fraction(0)
            count = 0
            if boundary >= end:
                break
    return pushes


def calm_bars(name: str, bars: int = CALM_BARS) -> list[tuple[int, Decimal, Decimal]]:
    """``bars`` closed 1m bars before ``EPOCH``: (open_ms, close, quote_volume), the close
    alternating +-2 bps around the base, the volume of the shape's first (calm) segment."""
    shape = PUMP_SHAPES[name]
    base = Fraction(shape.base)
    t0, t1, _b0, _b1, rate, usd, _buy, _spread = shape.segments[0]
    del t0, t1
    volume = Decimal(rate * usd * 60)
    rows: list[tuple[int, Decimal, Decimal]] = []
    for index in range(bars):
        sign = 1 if index % 2 == 0 else -1
        close = base * (1 + Fraction(sign * CALM_ZIGZAG_BPS, 10_000))
        rows.append((EPOCH - (bars - index) * MINUTE_MS, decimal_fraction(close), volume))
    return rows
