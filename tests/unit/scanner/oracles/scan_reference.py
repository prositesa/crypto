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
