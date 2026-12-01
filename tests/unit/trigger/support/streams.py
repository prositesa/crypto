"""FX-3: the pump-shape DSL tables and their deterministic expander (label SYNTHETIC).

Source: lane P0-5's draft ``.cache/p10-design/fixtures/fx3/pump_shapes.py`` (plan 6.0, task OP6's
"support/streams.py (the FX-3 DSL)"; tests never read ``.cache``, so the tables live here). Shape
sizes are anchored on the seven CAPTURED pump minutes of the sibling capture (moves of 555-1626
bps, 1 s moves up to 1021 bps), but every stream is scripted.

A shape is a table of segments ``(t0_ms, t1_ms, bps0, bps1, trades_per_s, quote_usd_per_trade,
taker_buy_pct, spread_bps)``: the mid moves linearly from bps0 to bps1 of the base price; trades
are spaced evenly (rounded half-even to the tick; quantity on the step; the taker side follows an
exact Bresenham pattern, no random numbers); the strict top comes every 100 ms around the mid
(bid down, ask up, at least one tick apart); marks every 1000 ms. ``hot_from_ms`` models a cold
symbol (no strict trade or top before it); receipt = E + ``lag_ms``.

Every shape carries the decision class a careful reader expects for the two reference plans
(written by hand): FIRE, SKIP:<guard>, LATE or NO_FIRE in a time window. One change from the
draft: the guard set also publishes ``TF_OK`` (the product fails closed on a missing G10 verdict).
"""

from dataclasses import dataclass
from fractions import Fraction
from typing import Final

from tests.unit.trigger.oracles.fraction_eval import Entry, Event, Plan, Pred, Sheet

EPOCH: Final = 1_792_000_020_000
"""A whole minute (UTC 2026-10-14 20:27:00); the SYNTHETIC time axis."""
ARM_REF: Final = "arm_" + "1" * 26
"""The reference arming's id (``arm_`` + 26 Crockford characters)."""
LINEAGE_REF: Final = "lin_pump_ref"
FUNDING_PERIOD_MS: Final = 28_800_000
TOP_EVERY_MS: Final = 100
MARK_EVERY_MS: Final = 1000
BPS: Final = 10_000
PERCENT: Final = 100

type Segment = tuple[int, int, int, int, int, int, int, int]
"""(t0_ms, t1_ms, bps0, bps1, trades_per_s, quote_usd_per_trade, taker_buy_pct, spread_bps)"""


@dataclass(frozen=True)
class Shape:
    about: str
    segments: tuple[Segment, ...]
    btc: tuple[Segment, ...]
    states: tuple[tuple[int, str, str, str], ...]
    expect: dict[str, tuple[str, int | None, int | None]]
    guards: tuple[tuple[str, str], ...] = ()
    hot_from_ms: int = 0
    symbol: str = "ALTUSDT"
    base: str = "1.0000"
    tick: str = "0.0001"
    step: str = "1"
    lag_ms: int = 150
    funding: str = "0.00010000"


CALM_BTC: Final[tuple[Segment, ...]] = ((0, 90_000, 0, 0, 20, 5_000, 50, 1),)
_STEP: Final[tuple[Segment, ...]] = (
    (0, 40_000, 0, 0, 5, 200, 50, 4),
    (40_000, 40_800, 0, 700, 400, 400, 90, 6),
    (40_800, 80_000, 700, 700, 40, 300, 60, 6),
)
_SPIKE: Final[tuple[Segment, ...]] = (
    (0, 40_000, 0, 0, 5, 200, 50, 4),
    (40_000, 40_200, 0, 300, 300, 400, 95, 8),
    (40_200, 41_500, 300, 0, 200, 400, 10, 8),
    (41_500, 60_000, 0, 0, 10, 200, 50, 4),
)
_SURGE_40050: Final = ((40_050, "ALTUSDT", "SURGE_ALARM", "TRUE"),)


def _both(
    kind: str, low: int | None = None, high: int | None = None
) -> dict[str, tuple[str, int | None, int | None]]:
    return {"PUMP_LONG": (kind, low, high), "PUMP_REDUCE": (kind, low, high)}


SHAPES: Final[dict[str, Shape]] = {
    "STEP": Shape(
        "+700 bps in 800 ms, then holds (anchor: AGTUSDT 2026-10-15 16:50, 555 bps)",
        _STEP,
        CALM_BTC,
        _SURGE_40050,
        _both("FIRE", 40_150, 40_250),
    ),
    "RAMP": Shape(
        "+800 bps over 40 s (20 bps/s): only the 30 s branch reaches its bar",
        (
            (0, 40_000, 0, 0, 5, 200, 50, 4),
            (40_000, 80_000, 0, 800, 60, 300, 70, 5),
            (80_000, 90_000, 800, 800, 20, 300, 55, 5),
        ),
        CALM_BTC,
        ((41_000, "ALTUSDT", "SURGE_ALARM", "TRUE"),),
        _both("FIRE", 54_800, 55_600),
    ),
    "SPIKE_REVERT_2S": Shape(
        "+300 bps in 200 ms, back by 1.5 s; COLD symbol (hot streams from 41.6 s)",
        _SPIKE,
        CALM_BTC,
        _SURGE_40050,
        _both("LATE"),
        hot_from_ms=41_600,
    ),
    "SPIKE_REVERT_2S_HOT": Shape(
        "the same spike on a symbol already hot: the 5 s branch fires inside the spike",
        _SPIKE,
        CALM_BTC,
        ((40_010, "ALTUSDT", "SURGE_ALARM", "TRUE"),),
        _both("FIRE", 40_090, 40_130),
    ),
    "THIN_BOOK_PUMP": Shape(
        "the STEP move on a thin book: spread 8 bps passes, the liquidity pre-check (G7) fails",
        (
            (0, 40_000, 0, 0, 2, 50, 50, 8),
            (40_000, 40_800, 0, 700, 100, 80, 90, 8),
            (40_800, 80_000, 700, 700, 5, 50, 60, 8),
        ),
        CALM_BTC,
        _SURGE_40050,
        {
            "PUMP_LONG": ("SKIP:G7_LIQUIDITY", 40_150, 40_350),
            "PUMP_REDUCE": ("FIRE", 40_150, 40_350),
        },
        guards=(("LIQ_OK", "FALSE"),),
    ),
    "THIN_BOOK_WIDE": Shape(
        "the STEP move with a 30 bps spread: SPREAD <= 10 bps keeps the trigger FALSE",
        (
            (0, 40_000, 0, 0, 2, 50, 50, 30),
            (40_000, 40_800, 0, 700, 100, 80, 90, 30),
            (40_800, 80_000, 700, 700, 5, 50, 60, 30),
        ),
        CALM_BTC,
        _SURGE_40050,
        _both("NO_FIRE"),
    ),
    "BTC_SHOCK": Shape(
        "BTC -250 bps over 60 s (SHOCK_DOWN from 30 s, as OP7 would latch it), alt STEP at 40 s",
        _STEP,
        (
            (0, 10_000, 0, 0, 20, 5_000, 50, 1),
            (10_000, 70_000, 0, -250, 80, 20_000, 20, 1),
            (70_000, 90_000, -250, -250, 20, 5_000, 50, 1),
        ),
        ((30_000, "GLOBAL", "BTC_STATE", "SHOCK_DOWN"), *_SURGE_40050),
        {
            "PUMP_LONG": ("SKIP:G6_BTC_SHOCK", 40_150, 40_250),
            "PUMP_REDUCE": ("FIRE", 40_150, 40_250),
        },
    ),
    "STEP_IN_WARMUP": Shape(
        "STEP with the move at 20 s, inside the 30 s warm-up: no edge, no fire (observation O-2)",
        (
            (0, 20_000, 0, 0, 5, 200, 50, 4),
            (20_000, 20_800, 0, 700, 400, 400, 90, 6),
            (20_800, 60_000, 700, 700, 40, 300, 60, 6),
        ),
        CALM_BTC,
        ((20_050, "ALTUSDT", "SURGE_ALARM", "TRUE"),),
        _both("NO_FIRE"),
    ),
}


# --- the expander --------------------------------------------------------------------------------


def _round_tick(x: Fraction, tick: Fraction, mode: str = "even") -> Fraction:
    n = x / tick
    if mode == "down":
        k = n.numerator // n.denominator
    elif mode == "up":
        k = -((-n.numerator) // n.denominator)
    else:
        k = round(n)  # exact half-even on a Fraction
    return k * tick


def _fmt(x: Fraction, tick: Fraction) -> str:
    places = 0
    while (tick * 10**places).denominator != 1:
        places += 1
    n = x * 10**places
    if n.denominator != 1:
        raise ValueError(f"{x} is not on the tick {tick}")
    digits = str(abs(n.numerator)).rjust(places + 1, "0")
    out = digits[:-places] + "." + digits[-places:] if places else digits
    return ("-" if n < 0 else "") + out


def _segment_at(segments: tuple[Segment, ...], t: int) -> Segment | None:
    return next((seg for seg in segments if seg[0] <= t < seg[1]), None)


def _mid_bps(segments: tuple[Segment, ...], t: int) -> Fraction:
    seg = _segment_at(segments, t)
    if seg is None:
        raise ValueError(f"no segment at {t}")
    t0, t1, b0, b1 = seg[:4]
    return Fraction(b0) + Fraction(b1 - b0) * Fraction(t - t0, t1 - t0)


@dataclass(frozen=True)
class _Trade:
    t: int
    price: Fraction
    qty: Fraction
    buyer_taker: bool


def _trades(
    segments: tuple[Segment, ...], base: Fraction, tick: Fraction, step: Fraction
) -> list[_Trade]:
    out: list[_Trade] = []
    for t0, t1, _b0, _b1, rate, usd, buy_pct, _spread in segments:
        duration = t1 - t0
        count = round(Fraction(rate * duration, 1000))
        acc = 0
        for k in range(count):
            t = t0 + int(Fraction(duration) * (2 * k + 1) / (2 * count))
            price = _round_tick(base * (1 + _mid_bps(segments, t) / BPS), tick)
            qty = max(step, _round_tick(Fraction(usd) / price, step))
            acc += buy_pct
            buyer = acc >= PERCENT
            if buyer:
                acc -= PERCENT
            out.append(_Trade(t, price, qty, buyer))
    return out


_ORDER_STATE, _ORDER_MARK, _ORDER_TOP, _ORDER_TRADE = 0, 1, 2, 3


def _raw(shape: Shape) -> list[tuple[int, int, str, Event]]:
    """(t, kind order, symbol, event without seq/E/rx) of every scripted event."""
    sym, hot = shape.symbol, shape.hot_from_ms
    base, tick, step = Fraction(shape.base), Fraction(shape.tick), Fraction(shape.step)
    segs = shape.segments
    end = max(seg[1] for seg in segs)
    raw: list[tuple[int, int, str, Event]] = []
    alt = _trades(segs, base, tick, step)
    for trade in alt:
        if trade.t >= hot:
            row = Event(
                0,
                "trade",
                0,
                0,
                sym,
                _fmt(trade.price, tick),
                _fmt(trade.qty, step),
                trade.buyer_taker,
            )
            raw.append((trade.t, _ORDER_TRADE, sym, row))
    btick, bstep = Fraction("0.1"), Fraction("0.001")
    for trade in _trades(shape.btc, Fraction(100_000), btick, bstep):
        row = Event(
            0,
            "trade",
            0,
            0,
            "BTCUSDT",
            _fmt(trade.price, btick),
            _fmt(trade.qty, bstep),
            trade.buyer_taker,
        )
        raw.append((trade.t, _ORDER_TRADE, "BTCUSDT", row))
    for t in range(hot - hot % TOP_EVERY_MS, end, TOP_EVERY_MS):
        seg = _segment_at(segs, t)
        if t < hot or seg is None:
            continue
        mid = base * (1 + _mid_bps(segs, t) / BPS)
        half = mid * Fraction(seg[7], 2 * BPS)
        bid = _round_tick(mid - half, tick, "down")
        ask = max(bid + tick, _round_tick(mid + half, tick, "up"))
        row = Event(0, "book", 0, 0, sym, bid=_fmt(bid, tick), ask=_fmt(ask, tick), strict=True)
        raw.append((t, _ORDER_TOP, sym, row))
    funding_t = (EPOCH // FUNDING_PERIOD_MS + 1) * FUNDING_PERIOD_MS
    ordered = sorted((trade.t, trade.price) for trade in alt)
    last, j = base, 0
    for t in range(0, end, MARK_EVERY_MS):
        while j < len(ordered) and ordered[j][0] <= t:
            last = ordered[j][1]
            j += 1
        text = _fmt(last, tick)
        row = Event(0, "mark", 0, 0, sym, p=text, i=text, r=shape.funding, T=funding_t)
        raw.append((t, _ORDER_MARK, sym, row))
    for t, scope, name, value in shape.states:
        raw.append((t, _ORDER_STATE, scope, Event(0, "state", 0, 0, scope, name=name, value=value)))
    return raw


def expand(shape: Shape) -> list[Event]:
    """The event list, ordered by (E, kind order, symbol, price), seq from 1."""
    guards = {
        "DATA_OK": "TRUE",
        "EXEC_OK": "TRUE",
        "FLAT": "TRUE",
        "LIQ_OK": "TRUE",
        "TF_OK": "TRUE",
    }
    guards.update(dict(shape.guards))
    pre = [
        Event(0, "guard", 0, 0, "GLOBAL", name="DATA_OK", value="TRUE"),
        Event(0, "state", 0, 0, "GLOBAL", name="BTC_STATE", value="NORMAL"),
        Event(0, "guard", 0, 0, LINEAGE_REF, name="CELL", value="ON"),
    ]
    pre += [
        Event(0, "guard", 0, 0, shape.symbol, name=k, value=v) for k, v in sorted(guards.items())
    ]
    events: list[Event] = []
    seq = 0
    for row in pre:
        seq += 1
        events.append(_stamp(row, seq, EPOCH - 1, EPOCH - 1))
    for t, _order, _sym, row in sorted(
        _raw(shape), key=lambda item: (item[0], item[1], item[2], item[3].p)
    ):
        seq += 1
        events.append(_stamp(row, seq, EPOCH + t, EPOCH + t + shape.lag_ms))
    return events


def _stamp(row: Event, seq: int, e: int, rx: int) -> Event:
    return Event(
        seq,
        row.type,
        e,
        rx,
        row.symbol,
        row.p,
        row.q,
        row.buyer_taker,
        row.bid,
        row.ask,
        row.strict,
        row.i,
        row.r,
        row.T,
        name=row.name,
        value=row.value,
        exact=row.exact,
        unit=row.unit,
    )


# --- reference plans and arming (DRAFT, SYNTHETIC; the real FAST specs are OP12's) ---------------


def reference_plans() -> list[Plan]:
    """PUMP_LONG (ENTRY) and PUMP_REDUCE (REDUCE): ARM ``SURGE_ALARM IS 1`` for 60 s; TRIGGER all
    ``RETURN(LAST, 1 s) GE 0 bps``, ``SPREAD LE 10 bps``, any ``RETURN(LAST, 5 s) GE 150 bps``,
    ``RETURN(LAST, 30 s) GE 300 bps``; authority ARMING (lineage ``lin_pump_ref``)."""
    trig_all = (
        Pred("RETURN", "GE", "0", "BPS", source="LAST", window_s=1),
        Pred("SPREAD", "LE", "10", "BPS"),
    )
    trig_any = (
        Pred("RETURN", "GE", "150", "BPS", source="LAST", window_s=5),
        Pred("RETURN", "GE", "300", "BPS", source="LAST", window_s=30),
    )
    arm = (Pred("SURGE_ALARM", "IS", "1", "STATE"),)
    return [
        Plan(
            plan_id,
            "ALTUSDT",
            "LONG",
            trig_all,
            trig_any,
            arm=arm,
            arm_window_s=60,
            origin="FAST",
            lineage=LINEAGE_REF,
            action=action,
            created_at=EPOCH,
            activated_at=EPOCH,
            valid_until=EPOCH + 3_000_000,
            authority="ARMING",
        )
        for plan_id, action in (("PUMP_LONG", "ENTRY"), ("PUMP_REDUCE", "REDUCE"))
    ]


def arming_sheet() -> Sheet:
    """A GLOBAL arming of ``lin_pump_ref`` for 60 minutes at factor 0.5, decided before EPOCH."""
    entry = Entry(LINEAGE_REF, "GLOBAL", "ALL", size_factor="0.5", valid_minutes=60)
    return Sheet(ARM_REF, EPOCH - 1, (entry,))
