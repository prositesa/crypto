"""Float reference for the OP7 kline features and the surge tests (plan L10).

Independent of ``trader_domain.scan_features``: it restates the rules over the whole input (the
warm-up bars and every push) with ``math.log``, ``statistics.median`` and ``math.fsum``, indexes
the input once, and answers each push by looking back over that index; it keeps no running
window sums and shares no code with the product.

The rules (plan OP7 "Features", 6.6, and the scan-grade one-second grid):
  * a push's increments are its cumulative q, Q, n minus the previous push of the same bar (from
    zero at a bar's first push), booked to the second ``E // 1000``;
  * ``c_ref(d)`` is the close of the newest observation in a second at most ``S - d`` and later
    than ``latest - 900`` (S the push's second, ``latest`` the newest observed second); the
    observations are the warm-up bars (each at the second its bar ended) and the pushes;
  * a bar is closed at push k when an x = true push of it or a push of a later bar is among the
    pushes up to k; a closed bar's values are its last push's (a warm-up bar's are its own);
  * the baseline of bar B: the 60 bars B - 60 min .. B - 1 min, all present: their median and
    their sum / 720; sigma of bar B: the normalised EWMA of the squared log returns between
    consecutive bars before B (the newest return has age 0), when bar B - 1 min exists and there
    are at least ``sigma_min_bars`` returns;
  * ``r_5m``/``r_15m``: the newest closed bar against the bar 5/15 min before it.
"""

import bisect
import math
import statistics
from collections.abc import Sequence
from dataclasses import dataclass
from fractions import Fraction
from typing import Final

MINUTE_MS: Final = 60_000
SECOND_MS: Final = 1000
RING_S: Final = 900
BASELINE_BARS: Final = 60
FIVE_SECOND_SLOTS: Final = 720


@dataclass(frozen=True)
class RefPush:
    """One push: E, bar open, close, cumulative q, Q, n, closed."""

    event_ms: int
    open_ms: int
    close: float
    quote: float
    taker: float
    trades: int
    closed: bool


@dataclass(frozen=True)
class RefFeatures:
    """The reference values (None where the rules give none)."""

    r_1s: float | None
    r_5s: float | None
    r_60s: float | None
    r_5m: float | None
    r_15m: float | None
    vr_5s: float | None
    vr_60: float | None
    ti_60: float | None
    sigma_1m: float | None
    z_5s: float | None
    z_60: float | None


class ScanReference:
    """The reference over one symbol's warm-up bars and pushes (in arrival order, all accepted)."""

    def __init__(
        self,
        warmup: Sequence[tuple[int, float, float]],
        pushes: Sequence[RefPush],
        *,
        half_life: int = 360,
        sigma_min_bars: int = 720,
    ) -> None:
        """Index the input once."""
        self.pushes = list(pushes)
        self.decay = 2.0 ** (-1.0 / half_life)
        self.sigma_min_bars = sigma_min_bars
        self.increments: list[tuple[int, float, float]] = []
        last: dict[int, RefPush] = {}
        for push in self.pushes:
            before = last.get(push.open_ms)
            if before is None:
                self.increments.append((push.event_ms // SECOND_MS, push.quote, push.taker))
            else:
                self.increments.append(
                    (
                        push.event_ms // SECOND_MS,
                        push.quote - before.quote,
                        push.taker - before.taker,
                    )
                )
            last[push.open_ms] = push
        self.final: dict[int, tuple[float, float]] = {o: (c, q) for o, c, q in warmup}
        for open_ms, push in last.items():
            self.final[open_ms] = (push.close, push.quote)
        self.opens = sorted(self.final)
        seeds = [((o + MINUTE_MS - 1) // SECOND_MS, c) for o, c, _ in warmup]
        self.observed_seconds = [second for second, _ in seeds]
        self.observed_closes = [close for _, close in seeds]
        self.warm_count = len(seeds)
        self.observed_seconds += [push.event_ms // SECOND_MS for push in self.pushes]
        self.observed_closes += [push.close for push in self.pushes]
        self.latest: list[int] = []
        for second in self.observed_seconds:
            self.latest.append(max(second, self.latest[-1]) if self.latest else second)
        self.sigmas = self._sigmas()

    def _sigmas(self) -> dict[int, float | None]:
        """Sigma of every bar B that follows a known bar (the bars before B are all closed)."""
        result: dict[int, float | None] = {}
        returns: list[float] = []
        previous: int | None = None
        for open_ms in self.opens:
            if previous is not None and open_ms - previous == MINUTE_MS:
                returns.append(math.log(self.final[open_ms][0] / self.final[previous][0]))
            previous = open_ms
            value = None
            if len(returns) >= self.sigma_min_bars:
                weights = [self.decay**age for age in range(len(returns))]
                squares = (w * r * r for w, r in zip(weights, reversed(returns), strict=True))
                value = math.sqrt(math.fsum(squares) / math.fsum(weights)) or None
            result[open_ms + MINUTE_MS] = value
        return result

    def _reference(self, k: int, target_second: int) -> float | None:
        count = self.warm_count + k + 1
        latest = self.latest[count - 1]
        index = bisect.bisect_right(self.observed_seconds, target_second, 0, count) - 1
        if index < 0 or self.observed_seconds[index] <= latest - RING_S:
            return None
        return self.observed_closes[index]

    def _window(self, k: int, second: int, width: int) -> tuple[float, float]:
        quotes: list[float] = []
        takers: list[float] = []
        j = k
        while j >= 0 and self.increments[j][0] > second - width:
            quotes.append(self.increments[j][1])
            takers.append(self.increments[j][2])
            j -= 1
        return math.fsum(quotes), math.fsum(takers)

    def _newest_closed(self, k: int) -> int | None:
        """The open of the newest bar closed at push k."""
        push = self.pushes[k]
        if push.closed:
            return push.open_ms
        index = bisect.bisect_left(self.opens, push.open_ms) - 1
        return self.opens[index] if index >= 0 else None

    def features(self, k: int) -> RefFeatures:
        """The reference values after push ``k``."""
        push = self.pushes[k]
        second = push.event_ms // SECOND_MS

        def ret(window: int) -> float | None:
            reference = self._reference(k, second - window)
            return None if reference is None else math.log(push.close / reference)

        vol_5, _ = self._window(k, second, 5)
        vol_60, taker_60 = self._window(k, second, 60)
        window = [push.open_ms - lag * MINUTE_MS for lag in range(BASELINE_BARS, 0, -1)]
        vr_5s = vr_60 = None
        if all(o in self.final for o in window):
            volumes = [self.final[o][1] for o in window]
            median = statistics.median(volumes)
            mean5 = math.fsum(volumes) / FIVE_SECOND_SLOTS
            vr_5s = vol_5 / mean5 if mean5 else None
            vr_60 = vol_60 / median if median else None
        newest = self._newest_closed(k)

        def bar_ret(minutes: int) -> float | None:
            if newest is None:
                return None
            earlier = newest - minutes * MINUTE_MS
            if earlier not in self.final:
                return None
            return math.log(self.final[newest][0] / self.final[earlier][0])

        sigma = self.sigmas.get(push.open_ms) if push.open_ms - MINUTE_MS in self.final else None
        r_5s, r_60s = ret(5), ret(60)
        return RefFeatures(
            r_1s=ret(1),
            r_5s=r_5s,
            r_60s=r_60s,
            r_5m=bar_ret(5),
            r_15m=bar_ret(15),
            vr_5s=vr_5s,
            vr_60=vr_60,
            ti_60=(2 * taker_60 - vol_60) / vol_60 if vol_60 > 0 else None,
            sigma_1m=sigma,
            z_5s=r_5s / (sigma * math.sqrt(5 / 60)) if sigma and r_5s is not None else None,
            z_60=r_60s / sigma if sigma and r_60s is not None else None,
        )


@dataclass(frozen=True)
class SurgeRules:
    """The OP7 numbers and the pair's round-trip cost estimate."""

    k_alarm: float = 6.0
    m_alarm: float = 5.0
    pump_sigma: float = 6.0
    cost_multiple: float = 4.0
    quiet_ms: int = 60_000
    cost: float = 0.001


def surge_decisions(
    features: Sequence[tuple[int, RefFeatures]], rules: SurgeRules
) -> tuple[list[tuple[int, str]], list[tuple[int, str]]]:
    """(alarms, records) as (E, PUMP|DUMP) from one symbol's (E, features) sequence.

    ALARM: on the push where ``|z_60| >= k`` and ``VR_60 >= m`` becomes true or turns direction;
    re-armed on a push where it is false; unknown values change nothing. RECORD: on a push with
    ``|z_60| >= pump_sigma`` and ``|r_60s| >= cost_multiple x cost`` that starts a move (no
    qualifying push of the same direction in the last ``quiet_ms``).
    """
    alarms: list[tuple[int, str]] = []
    records: list[tuple[int, str]] = []
    armed: str | None = None
    move: tuple[str, int] | None = None
    for moment, value in features:
        z, vr, r = value.z_60, value.vr_60, value.r_60s
        if z is not None and vr is not None and r is not None:
            if abs(z) >= rules.k_alarm and vr >= rules.m_alarm:
                kind = "PUMP" if z > 0 else "DUMP"
                if armed != kind:
                    alarms.append((moment, kind))
                armed = kind
            else:
                armed = None
        if z is None or r is None:
            continue
        if move is not None and moment - move[1] >= rules.quiet_ms:
            move = None
        if abs(z) >= rules.pump_sigma and abs(r) >= rules.cost_multiple * rules.cost:
            kind = "PUMP" if r > 0 else "DUMP"
            if move is None or move[0] != kind:
                records.append((moment, kind))
            move = (kind, moment)
    return alarms, records


# --- S5 DONCHIAN_BREAK (PLAN LR-2 S5 bullet and LR-10 item 2) -----------------------------------
#
# Restated from the plan text, not from the product: "UP when the bar's close is above the highest
# high of the 20 closed bars before it, DOWN when below their lowest low, INSIDE otherwise
# (close-based, never wick-based; the baseline excludes the evaluated bar)". Every predecessor is
# looked up by its own open time (evaluated - k x length, k = 1..20) in a table of the bars that
# open at or before the evaluated one; a missing, forming or foreign-series bar gives UNKNOWN.
# Prices are exact fractions of their decimal text; no product code is imported.

DONCHIAN_LOOKBACK: Final = 20


@dataclass(frozen=True)
class RefBar:
    """One bar: series key (symbol, kind, timeframe text), open time, length, prices, closed."""

    series: tuple[str, str, str]
    open_ms: int
    length_ms: int
    high: Fraction
    low: Fraction
    close: Fraction
    closed: bool


def _donchian_channel(
    table: dict[int, list[RefBar]], evaluated: RefBar
) -> tuple[Fraction, Fraction] | None:
    """(highest high, lowest low) of the 20 predecessors looked up by open time, or None."""
    start = evaluated.open_ms - DONCHIAN_LOOKBACK * evaluated.length_ms
    for open_ms, rows in table.items():
        on_grid = (open_ms - start) % evaluated.length_ms == 0
        if open_ms >= start and (not on_grid or len(rows) != 1):
            return None
    priors = [
        table.get(evaluated.open_ms - k * evaluated.length_ms, [])
        for k in range(1, DONCHIAN_LOOKBACK + 1)
    ]
    if any(len(rows) != 1 for rows in priors):
        return None
    channel = [rows[0] for rows in priors]
    if any(bar.series != evaluated.series or not bar.closed for bar in channel):
        return None
    return max(bar.high for bar in channel), min(bar.low for bar in channel)


def reference_donchian(bars: Sequence[RefBar], timeframe: str, evaluated_open_ms: int) -> str:
    """The S5 token (UP, DOWN, INSIDE or UNKNOWN) of the bar opening at ``evaluated_open_ms``."""
    table: dict[int, list[RefBar]] = {}
    for bar in bars:
        if bar.open_ms <= evaluated_open_ms:
            table.setdefault(bar.open_ms, []).append(bar)
    found = table.get(evaluated_open_ms, [])
    evaluated = found[0] if len(found) == 1 else None
    if evaluated is None or evaluated.series[2] != timeframe or not evaluated.closed:
        return "UNKNOWN"
    extremes = _donchian_channel(table, evaluated)
    if extremes is None:
        return "UNKNOWN"
    if evaluated.close > extremes[0]:
        return "UP"
    if evaluated.close < extremes[1]:
        return "DOWN"
    return "INSIDE"


# --- OP7-C knowledge part 1: bar primitives (NIS-C00 7.0 A; W5-P04 = VSA-P0 + HS1-P01) ----------
#
# Restated from the card text, not from the product: BATCH-3.md 7.0 A (the anatomy, ATRr, BREF, the
# size classes, NEARHI/NEARLO, EQ, eps_o, buf, the shapes, the 0.5 ATRr data check, the hygiene
# and its 50 clean bars), BATCH-5.md 6.4 (TR, TRu, TRd, CLV, CLV_TR, rng_pct over N_b = 20, the
# range and close classes, OUTSIDE/INSIDE, up/down, net = 2 tb / v - 1) and CANON.md E11 (a zero
# range has no close location, never 0.5). Every bar is looked up by its own open time in a table
# of the bars that open at or before the evaluated one; prices and volumes are exact fractions; the
# true range is spelled max(H - L, |H - C_prev|, |L - C_prev|) and the percentile is counted, so no
# formula is copied from the product. The choices the cards leave open are the product's documented
# ones, restated:
#   * ATRr is Wilder's ATR(14) over the last 150 clean bars before the evaluated one (the first
#     true range H - L, the seed the mean of the first 14, then (A x 13 + TR) / 14);
#   * the evaluated bar needs itself and 21 clean predecessors: the 20 window bars and the bar whose
#     close the oldest window bar's true range reads;
#   * rng_pct is the percentile rank (number below + half the number equal) / 20;
#   * a zero ATRr or BREF gives no size class and no shape; a zero range no CLV, close location,
#     close class, NEARHI or NEARLO (its CLV_TR is still measured on a jump); a zero ATRr no value
#     in ATR units; a zero volume no net, nor a taker-buy volume above the volume (an impossible
#     bar whose net would exceed 1; review r3b);
#   * the state is UNKNOWN unless that span is clean, INSUFFICIENT when the clean run reaches the
#     oldest bar of the input (warm-up); a clean bar is the only bar at its time, a closed TRADE bar
#     of the timeframe and the evaluated symbol, with no other bar opening between it and the next.

PRIMITIVE_LOOKBACK: Final = 20
PRIMITIVE_PERIOD: Final = 14
PRIMITIVE_ATR_BARS: Final = 150
PRIMITIVE_CLEAN: Final = 50
PRIMITIVE_KEYS: Final = (
    "bar_range", "body", "upper_shadow", "lower_shadow", "top", "bottom", "mid", "colour",
    "atr_ref", "body_ref", "sizes", "shapes", "near_high", "near_low", "eq_tolerance", "eps_o",
    "buf", "data_check", "range_atr", "true_range_atr", "true_range_up_atr",
    "true_range_down_atr", "clv", "clv_tr", "close_location", "range_pct", "range_class",
    "close_class", "outside", "inside", "direction", "taker_net",
)  # fmt: skip
"""The measured values of one bar (all None unless the state is OK)."""


@dataclass(frozen=True)
class RefKline:
    """One kline: series key (symbol, kind, timeframe text), open time, length, O H L C, the base
    volume, the taker-buy base volume and the closed flag."""

    series: tuple[str, str, str]
    open_ms: int
    length_ms: int
    open: Fraction
    high: Fraction
    low: Fraction
    close: Fraction
    volume: Fraction
    taker_buy: Fraction
    closed: bool


def _clean_bars(
    table: dict[int, list[RefKline]], evaluated_open_ms: int, timeframe: str
) -> list[RefKline]:
    """The clean run ending at the evaluated bar, oldest first. (Two bars at one time never come
    from the product's inputs: it refuses a repeated open time, review r3b.)"""
    found = table.get(evaluated_open_ms, [])
    if len(found) != 1:
        return []
    wanted = (found[0].series[0], "TRADE", timeframe)
    step = found[0].length_ms
    keys = sorted(table)
    run: list[RefKline] = []
    slot = evaluated_open_ms
    while True:
        rows = table.get(slot, [])
        if len(rows) != 1 or rows[0].series != wanted or not rows[0].closed:
            break
        if run and keys[bisect.bisect_right(keys, slot)] != slot + step:
            break
        run.append(rows[0])
        slot -= step
    run.reverse()
    return run


def _wilder_true_range(bar: RefKline, previous_close: Fraction) -> Fraction:
    return max(bar.high - bar.low, abs(bar.high - previous_close), abs(bar.low - previous_close))


def _reference_atr(bars: Sequence[RefKline]) -> Fraction:
    ranges = [bars[0].high - bars[0].low]
    ranges += [_wilder_true_range(bars[k], bars[k - 1].close) for k in range(1, len(bars))]
    average = sum(ranges[:PRIMITIVE_PERIOD], Fraction(0)) / PRIMITIVE_PERIOD
    for value in ranges[PRIMITIVE_PERIOD:]:
        average = (average * (PRIMITIVE_PERIOD - 1) + value) / PRIMITIVE_PERIOD
    return average


def _sizes_and_shapes(
    bar: RefKline, atr: Fraction, bref: Fraction
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    r = bar.high - bar.low
    b = abs(bar.close - bar.open)
    u = bar.high - max(bar.open, bar.close)
    d = min(bar.open, bar.close) - bar.low
    doji = r > 0 and b <= min(r / 10, bref / 4) and r >= Fraction(3, 10) * atr
    sizes = []
    if doji:
        sizes.append("DOJI")
    if not doji and b <= bref / 2:
        sizes.append("SMALL")
    if b >= Fraction(13, 10) * bref and b >= r / 2:
        sizes.append("LONG")
    if b >= 2 * bref:
        sizes.append("XLONG")
    shapes = []
    umbrella = d >= 2 * b and u <= r / 10 and d >= Fraction(11, 20) * r
    if umbrella and r >= Fraction(3, 4) * atr and not doji:
        shapes.append("UMBRELLA")
    inverted = u >= 2 * b and d <= r / 10 and u >= Fraction(11, 20) * r
    if inverted and r >= Fraction(4, 5) * atr and not doji:
        shapes.append("INV_UMBRELLA")
    return tuple(sorted(sizes)), tuple(sorted(shapes))


def _colour(bar: RefKline) -> str:
    if bar.close > bar.open:
        return "WHITE"
    if bar.close < bar.open:
        return "BLACK"
    return "NEITHER"


def _nis_c00(
    bar: RefKline, prior: RefKline, scales: tuple[Fraction, Fraction], tick: Fraction
) -> dict[str, object]:
    atr, bref = scales
    r = bar.high - bar.low
    known = atr > 0 and bref > 0
    sizes, shapes = _sizes_and_shapes(bar, atr, bref) if known else (None, None)
    return {
        "bar_range": r,
        "body": abs(bar.close - bar.open),
        "upper_shadow": bar.high - max(bar.open, bar.close),
        "lower_shadow": min(bar.open, bar.close) - bar.low,
        "top": max(bar.open, bar.close),
        "bottom": min(bar.open, bar.close),
        "mid": (bar.open + bar.close) / 2,
        "colour": _colour(bar),
        "atr_ref": atr,
        "body_ref": bref,
        "sizes": sizes,
        "shapes": shapes,
        "near_high": bar.high - bar.close <= Fraction(15, 100) * r if r > 0 else None,
        "near_low": bar.close - bar.low <= Fraction(15, 100) * r if r > 0 else None,
        "eq_tolerance": max(2 * tick, atr / 20),
        "eps_o": max(tick, atr / 50),
        "buf": max(2 * tick, atr / 5),
        "data_check": abs(bar.open - prior.close) > atr / 2,
    }


def _in_atr(distance: Fraction, atr: Fraction) -> Fraction | None:
    return None if atr == 0 else distance / atr


def _classes(pct: Fraction, location: Fraction | None) -> tuple[str, str | None]:
    """(range class, close class) from rng_pct and the close location in use."""
    range_class = "NORMAL"
    if pct <= Fraction(1, 5):
        range_class = "NARROW"
    elif pct >= Fraction(4, 5):
        range_class = "WIDE"
    if location is None:
        return range_class, None
    if location <= Fraction(33, 100):
        return range_class, "LOW"
    if location >= Fraction(67, 100):
        return range_class, "HIGH"
    return range_class, "MID"


def _w5_p04(
    bar: RefKline, prior: RefKline, atr: Fraction, window_tr: list[Fraction]
) -> dict[str, object]:
    rng = bar.high - bar.low
    tr = _wilder_true_range(bar, prior.close)
    below = len([value for value in window_tr if value < tr])
    equal = len([value for value in window_tr if value == tr])
    pct = (below + Fraction(equal, 2)) / PRIMITIVE_LOOKBACK
    clv = (bar.close - bar.low) / rng if rng != 0 else None
    jump = abs(bar.open - prior.close) > atr / 10
    clv_tr = (bar.close - min(bar.low, prior.close)) / tr if jump else None
    # BATCH-5.md 6.4: "CLV_TR ... used whenever |O - C_{t-1}| > 0.1 A", and the close class reads
    # the location in use; CANON E11 with BATCH-2.md VSA-P0: a bar with H = L is ZERO_RANGE and has
    # no close location at all (NULL), whatever CLV_TR would measure.
    location = None
    if rng != 0:
        location = clv_tr if jump else clv
    range_class, close_class = _classes(pct, location)
    direction = "UNCHANGED"
    if bar.close != prior.close:
        direction = "UP" if bar.close > prior.close else "DOWN"
    return {
        "range_atr": _in_atr(rng, atr),
        "true_range_atr": _in_atr(tr, atr),
        "true_range_up_atr": _in_atr(bar.high - prior.close, atr),
        "true_range_down_atr": _in_atr(prior.close - bar.low, atr),
        "clv": clv,
        "clv_tr": clv_tr,
        "close_location": location,
        "range_pct": pct,
        "range_class": range_class,
        "close_class": close_class,
        "outside": bar.high > prior.high and bar.low < prior.low,
        "inside": bar.high <= prior.high and bar.low >= prior.low,
        "direction": direction,
        "taker_net": (
            2 * bar.taker_buy / bar.volume - 1
            if bar.volume != 0 and bar.taker_buy <= bar.volume
            else None
        ),
    }


def _primitive_state(table: dict[int, list[RefKline]], run: list[RefKline]) -> str:
    """OK with the evaluated bar and 21 clean predecessors; else INSUFFICIENT when the clean run
    reaches the oldest bar of the input (warm-up), UNKNOWN otherwise."""
    if len(run) >= PRIMITIVE_LOOKBACK + 2:
        return "OK"
    if run and min(table) == run[0].open_ms:
        return "INSUFFICIENT"
    return "UNKNOWN"


def reference_bar_primitives(
    bars: Sequence[RefKline], timeframe: str, evaluated_open_ms: int, tick: Fraction
) -> dict[str, object]:
    """state, clean_bars, clean_for_entries and every ``PRIMITIVE_KEYS`` value of one bar."""
    table: dict[int, list[RefKline]] = {}
    for bar in bars:
        if bar.open_ms <= evaluated_open_ms:
            table.setdefault(bar.open_ms, []).append(bar)
    run = _clean_bars(table, evaluated_open_ms, timeframe)
    result: dict[str, object] = dict.fromkeys(PRIMITIVE_KEYS)
    result["clean_bars"] = len(run)
    result["clean_for_entries"] = len(run) >= PRIMITIVE_CLEAN
    state = _primitive_state(table, run)
    result["state"] = state
    if len(run) < PRIMITIVE_LOOKBACK + 2:
        return result
    bar, prior = run[-1], run[-2]
    atr = _reference_atr(run[:-1][-PRIMITIVE_ATR_BARS:])
    window = run[-1 - PRIMITIVE_LOOKBACK : -1]
    bref = statistics.median([abs(item.close - item.open) for item in window])
    window_tr = [
        _wilder_true_range(run[k], run[k - 1].close)
        for k in range(len(run) - 1 - PRIMITIVE_LOOKBACK, len(run) - 1)
    ]
    result.update(_nis_c00(bar, prior, (atr, bref), tick))
    result.update(_w5_p04(bar, prior, atr, window_tr))
    return result


# --- OP7-C knowledge part 6: NIS-C01 context gates (BATCH-3.md 7.0 B, primary T1) -------------
#
# Restated from the card text, not from the product: at the evaluated bar s, from the closed bars
# up to s - 1 only (7.0 A: "reference scales use only bars up to s - 1"):
#   * CTX_DN(s): (C[s-1] - C[s-8]) / ATRr <= -1.0 and C[s-1] < EMA20[s-1]; CTX_UP mirrors it;
#   * the EXT components: RSI14 (Wilder) >= 70 (<= 30) and (C[s-1] - EMA20) / ATRr >= 2 (<= -2);
#     the 50-bar high and low (s-50 .. s-1) for the consumer's "pattern's high >= the 50-bar high";
#   * RANGE(s): the efficiency ratio over 20 bars < 0.30 and neither CTX; the edge tolerance
#     0.25 ATRr, the close's distances to the 50-bar high and low in ATRr;
#   * the major trend: 15m -> 4h, 1h -> 4h, 4h -> 1d, 1d -> 1w (no 1w bars exist here: UNKNOWN);
#     the last completed HTF bar h only; MAJ_UP: C_htf > EMA50_htf and EMA50_htf rising over 3 HTF
#     bars, MAJ_DN mirrored, MAJ_FLAT otherwise.
# Every bar is looked up by its open time in a table of the bars opening at or before the bar read
# last (s - 1, or h), so no later bar is ever looked at. The choices the card leaves open are the
# product's documented ones, restated:
#   * ATRr is this oracle's Wilder ATR(14) (``_reference_atr``) over the last 150 clean bars up to
#     s - 1; EMA20 and RSI14 run over the same closes, EMA50 over the last 300 clean HTF closes;
#   * EMA(n) starts at the mean of the first n closes, then E <- (1 - k) E + k C, k = 2 / (n + 1);
#     RSI14 starts at the means of the first 14 gains and losses, then (A x 13 + x) / 14; it is
#     100 x gains / (gains + losses) and none when both are zero;
#   * ER20 = |C[s-1] - C[s-21]| / (the sum of the 20 absolute changes), 0 when that sum is 0;
#   * "rising over 3 HTF bars" is EMA50[h] > EMA50[h-3]; h opens at s - (s mod L) - L for the HTF
#     length L;
#   * the reading is OK with 50 clean bars up to s - 1, INSUFFICIENT when the clean run reaches the
#     oldest bar of the table, UNKNOWN otherwise; the major reading needs the bar s - 1 clean (its
#     symbol) and 53 clean HTF bars of that symbol ending at h, with the same INSUFFICIENT rule;
#   * values in ATR units are none when ATRr is zero; a range edge is |x - high_50| <= 0.25 ATRr.

CONTEXT_KEYS: Final = (
    "atr_ref", "close", "move_atr", "ema20", "ema_gap_atr", "rsi14", "efficiency", "high_50",
    "low_50", "top_distance_atr", "bottom_distance_atr", "edge_tolerance", "context", "ext_up",
    "ext_down",
)  # fmt: skip
"""The measured values of one context reading (all None unless its state is OK)."""
MAJOR_KEYS: Final = (
    "timeframe", "open_time_ms", "state", "clean_bars", "close", "ema50", "ema50_before", "trend",
)  # fmt: skip
"""The major reading; each key is prefixed ``major_`` in the result."""
CONTEXT_MINUTES: Final = {
    "1m": 1, "3m": 3, "5m": 5, "15m": 15, "30m": 30, "1h": 60, "4h": 240, "1d": 1440,
}  # fmt: skip
CONTEXT_HIGHER: Final = {"15m": "4h", "1h": "4h", "4h": "1d"}
CONTEXT_WINDOW: Final = 150
CONTEXT_CLEAN: Final = 50
MAJOR_WINDOW: Final = 300
MAJOR_CLEAN: Final = 53


def _table_up_to(bars: Sequence[RefKline], last_open_ms: int) -> dict[int, list[RefKline]]:
    table: dict[int, list[RefKline]] = {}
    for bar in bars:
        if bar.open_ms <= last_open_ms:
            table.setdefault(bar.open_ms, []).append(bar)
    return table


def _ema_at(closes: Sequence[Fraction], period: int, index: int) -> Fraction:
    """EMA(period) of closes[0 .. index]."""
    k = Fraction(2, period + 1)
    value = sum(closes[:period], Fraction(0)) / period
    for close in closes[period : index + 1]:
        value = (1 - k) * value + k * close
    return value


def _rsi14(closes: Sequence[Fraction]) -> Fraction | None:
    ups: list[Fraction] = []
    downs: list[Fraction] = []
    for k in range(1, len(closes)):
        delta = closes[k] - closes[k - 1]
        ups.append(delta if delta > 0 else Fraction(0))
        downs.append(-delta if delta < 0 else Fraction(0))
    up = sum(ups[:14], Fraction(0)) / 14
    down = sum(downs[:14], Fraction(0)) / 14
    for k in range(14, len(ups)):
        up = (up * 13 + ups[k]) / 14
        down = (down * 13 + downs[k]) / 14
    if up + down == 0:
        return None
    return 100 * up / (up + down)


def _er20(closes: Sequence[Fraction]) -> Fraction:
    window = closes[-21:]
    path = sum((abs(window[k] - window[k - 1]) for k in range(1, 21)), Fraction(0))
    return Fraction(0) if path == 0 else abs(window[20] - window[0]) / path


def _context_token(move: Fraction | None, close: Fraction, ema: Fraction, er: Fraction) -> str:
    if move is not None and move <= -1 and close < ema:
        return "CTX_DN"
    if move is not None and move >= 1 and close > ema:
        return "CTX_UP"
    return "RANGE" if er < Fraction(3, 10) else "NEITHER"


def _context_reading(run: list[RefKline]) -> dict[str, object]:
    window = run[-CONTEXT_WINDOW:]
    closes = [bar.close for bar in window]
    atr = _reference_atr(window)
    close = closes[-1]
    ema = _ema_at(closes, 20, len(closes) - 1)
    move = _in_atr(close - closes[-8], atr)
    gap = _in_atr(close - ema, atr)
    rsi = _rsi14(closes)
    er = _er20(closes)
    high = max(bar.high for bar in window[-50:])
    low = min(bar.low for bar in window[-50:])
    up = [("RSI", rsi is not None and rsi >= 70), ("EMA_GAP", gap is not None and gap >= 2)]
    down = [("RSI", rsi is not None and rsi <= 30), ("EMA_GAP", gap is not None and gap <= -2)]
    return {
        "atr_ref": atr,
        "close": close,
        "move_atr": move,
        "ema20": ema,
        "ema_gap_atr": gap,
        "rsi14": rsi,
        "efficiency": er,
        "high_50": high,
        "low_50": low,
        "top_distance_atr": _in_atr(high - close, atr),
        "bottom_distance_atr": _in_atr(close - low, atr),
        "edge_tolerance": atr / 4,
        "context": _context_token(move, close, ema, er),
        "ext_up": tuple(sorted(name for name, met in up if met)),
        "ext_down": tuple(sorted(name for name, met in down if met)),
    }


def _run_state(table: dict[int, list[RefKline]], run: list[RefKline], needed: int) -> str:
    """OK with ``needed`` clean bars; else INSUFFICIENT when the clean run reaches the oldest bar of
    the table (warm-up), UNKNOWN otherwise."""
    if len(run) >= needed:
        return "OK"
    if run and min(table) == run[0].open_ms:
        return "INSUFFICIENT"
    return "UNKNOWN"


def _major_reference(
    htf_bars: Sequence[RefKline], timeframe: str, evaluated_open_ms: int, symbol: str | None
) -> dict[str, object]:
    higher = CONTEXT_HIGHER.get(timeframe)
    reading: dict[str, object] = dict.fromkeys(MAJOR_KEYS)
    reading.update(timeframe=higher, state="UNKNOWN", clean_bars=0)
    if higher is None:
        return reading
    length = CONTEXT_MINUTES[higher] * MINUTE_MS
    last = evaluated_open_ms - evaluated_open_ms % length - length
    reading["open_time_ms"] = last
    if symbol is None:
        return reading
    table = _table_up_to(htf_bars, last)
    run = _clean_bars(table, last, higher)
    if run and run[-1].series[0] != symbol:
        run = []
    reading["clean_bars"] = len(run)
    reading["state"] = _run_state(table, run, MAJOR_CLEAN)
    if len(run) < MAJOR_CLEAN:
        return reading
    closes = [bar.close for bar in run[-MAJOR_WINDOW:]]
    level = _ema_at(closes, 50, len(closes) - 1)
    before = _ema_at(closes, 50, len(closes) - 4)
    close = closes[-1]
    trend = "MAJ_FLAT"
    if before < level < close:
        trend = "MAJ_UP"
    elif before > level > close:
        trend = "MAJ_DN"
    reading.update(close=close, ema50=level, ema50_before=before, trend=trend)
    return reading


def reference_bar_context(
    bars: Sequence[RefKline],
    timeframe: str,
    evaluated_open_ms: int,
    htf_bars: Sequence[RefKline],
) -> dict[str, object]:
    """state, clean_bars, every ``CONTEXT_KEYS`` value and every ``major_`` + ``MAJOR_KEYS`` value
    of the context of the bar opening at ``evaluated_open_ms``."""
    last = evaluated_open_ms - CONTEXT_MINUTES[timeframe] * MINUTE_MS
    table = _table_up_to(bars, last)
    run = _clean_bars(table, last, timeframe)
    if any(last < bar.open_ms < evaluated_open_ms for bar in bars):
        run = []
    result: dict[str, object] = dict.fromkeys(CONTEXT_KEYS)
    result["clean_bars"] = len(run)
    anchor = run[-1].series[0] if run else None
    major = _major_reference(htf_bars, timeframe, evaluated_open_ms, anchor)
    result.update({f"major_{key}": value for key, value in major.items()})
    result["state"] = _run_state(table, run, CONTEXT_CLEAN)
    if len(run) >= CONTEXT_CLEAN:
        result.update(_context_reading(run))
    return result
