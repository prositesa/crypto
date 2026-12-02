"""Float reference for BtcState (plan OP7 BtcState, K20, Q8; law L10).

Independent of ``trader_domain.btc_state`` (Decimal, incremental): this one is float
(``math.log``, ``math.sqrt``, ``math.fsum``) and recomputes each value from the raw series.

Rules:
  * sigma after bar b: the normalised EWMA (half-life 360 bars) of the squared log returns of the
    newest ``min_bars - 1`` one-minute returns among the bars up to b (a return only between two
    bars one minute apart; the newest has weight 1), looking back at most ``2 x min_bars`` minutes;
    none with fewer returns or a zero value. Sigma for minute m: the one after bar m - 1 when that
    bar exists, else the one after bar m - 2 when that bar exists, else none (review round 2: a
    missing bar no longer restarts the warm-up);
  * z_w at a mid (t, M): ln(M / M_ref) / (sigma(minute of t) x sqrt(w / 60)), M_ref the newest of
    the per-second LAST mids with E <= t - w (the ring reaches 3720 s back from the newest mid);
  * a shock is satisfied at a mid when z_60 or z_300 is at most -k (down) or at least +k (up); a
    latch holds while last satisfaction <= now < last satisfaction + hold;
  * CALM when |z_300| <= 1.5, |z_3600| <= 2 and sigma / median(hourly sigma readings of the last 24
    hours) <= 1.3; the reading of a whole hour is the sigma after the bar ending at it; NORMAL
    otherwise; UNKNOWN when no latch holds and (not warm, the newest mid older than 5 s, or a shock
    window without a reference).
The state shows the more recent latch when both hold.
"""

import bisect
import math
import statistics
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

MINUTE_MS: Final = 60_000
HOUR_MS: Final = 3_600_000
SECOND_MS: Final = 1000
RING_S: Final = 3720


@dataclass(frozen=True)
class BtcRules:
    """The OP7 numbers."""

    k_shock: float = 4.0
    hold_s: int = 900
    calm_z_short: float = 1.5
    calm_z_long: float = 2.0
    calm_ratio: float = 1.3
    half_life: int = 360
    min_bars: int = 1440
    mid_max_age_ms: int = 5000


@dataclass(frozen=True)
class BtcRef:
    """The reference reading at one moment."""

    state: str
    z_60: float | None
    z_300: float | None
    z_3600: float | None
    sigma: float | None


class BtcReference:
    """The reference over closed 1m bars [(open_ms, close)] and mids [(E, mid)] (time order)."""

    def __init__(
        self,
        bars: Sequence[tuple[int, float]],
        mids: Sequence[tuple[int, float]],
        rules: BtcRules,
    ) -> None:
        """Index the series; sigma per minute is a definition over the bars."""
        self.rules = rules
        self.mids = list(mids)
        self.mid_times = [moment for moment, _ in self.mids]
        last_of_second: dict[int, tuple[int, float]] = {}
        for moment, mid in self.mids:
            last_of_second[moment // SECOND_MS] = (moment, mid)
        ordered = [last_of_second[second] for second in sorted(last_of_second)]
        self.second_times = [moment for moment, _ in ordered]
        self.second_mids = [mid for _, mid in ordered]
        self.closes = dict(bars)
        decay = 2.0 ** (-1.0 / rules.half_life)
        self.weights = [decay**age for age in range(rules.min_bars - 1)]
        self.weight_sum = math.fsum(self.weights)
        self._sigma: dict[int, float | None] = {}
        self._latest: list[tuple[int | None, int | None]] = []

    def sigma_after(self, bar_open: int) -> float | None:
        """The sigma known after the bar that opens at ``bar_open``."""
        if bar_open in self._sigma:
            return self._sigma[bar_open]
        needed = self.rules.min_bars - 1
        newest_first: list[float] = []
        later = bar_open
        while len(newest_first) < needed and later > bar_open - 2 * self.rules.min_bars * MINUTE_MS:
            earlier = later - MINUTE_MS
            if later in self.closes and earlier in self.closes:
                newest_first.append(math.log(self.closes[later] / self.closes[earlier]))
            later = earlier
        value = None
        if len(newest_first) == needed:
            squares = (w * r * r for w, r in zip(self.weights, newest_first, strict=True))
            value = math.sqrt(math.fsum(squares) / self.weight_sum) or None
        self._sigma[bar_open] = value
        return value

    def sigma(self, minute_open: int) -> float | None:
        """The sigma known for the minute that opens at ``minute_open``."""
        for lag in (1, 2):
            bar_open = minute_open - lag * MINUTE_MS
            if bar_open in self.closes:
                return self.sigma_after(bar_open)
        return None

    def _mid_at(self, index: int, target: int) -> float | None:
        """The newest per-second last mid with E <= target (before mid ``index``), in the ring."""
        newest = self.mid_times[index] // SECOND_MS
        j = bisect.bisect_right(self.second_times, target) - 1
        if j < 0 or self.second_times[j] // SECOND_MS <= newest - RING_S:
            return None
        return self.second_mids[j]

    def z(self, index: int, window_s: int) -> float | None:
        """z over ``window_s`` at mid ``index``."""
        moment, mid = self.mids[index]
        sigma = self._sigma_for(moment)
        reference = self._mid_at(index, moment - window_s * SECOND_MS)
        if sigma is None or reference is None:
            return None
        return math.log(mid / reference) / (sigma * math.sqrt(window_s / 60))

    def _sigma_for(self, moment: int) -> float | None:
        return self.sigma(moment - moment % MINUTE_MS)

    def hourly(self, hour: int) -> float | None:
        """The reading of a whole hour: the sigma after the bar that ends at it, if it exists."""
        bar_open = hour - MINUTE_MS
        return self.sigma_after(bar_open) if bar_open in self.closes else None

    def _satisfied(self, index: int) -> tuple[bool, bool]:
        down = up = False
        for window in (60, 300):
            value = self.z(index, window)
            if value is None:
                continue
            down = down or value <= -self.rules.k_shock
            up = up or value >= self.rules.k_shock
        return down, up

    def _latest_satisfied(self, last: int) -> tuple[int | None, int | None]:
        """The E of the newest down and up satisfaction among mids 0..last (each mid once)."""
        while len(self._latest) <= last:
            index = len(self._latest)
            down, up = self._satisfied(index)
            previous = self._latest[-1] if self._latest else (None, None)
            moment = self.mid_times[index]
            self._latest.append((moment if down else previous[0], moment if up else previous[1]))
        return self._latest[last]

    def reading(self, now_ms: int) -> BtcRef:
        """The reference state at ``now_ms`` (the mids with E <= now are the past)."""
        last = bisect.bisect_right(self.mid_times, now_ms) - 1
        hold = self.rules.hold_s * SECOND_MS
        down_at = up_at = None
        if last >= 0:
            newest_down, newest_up = self._latest_satisfied(last)
            if newest_down is not None and now_ms - hold < newest_down <= now_ms:
                down_at = newest_down
            if newest_up is not None and now_ms - hold < newest_up <= now_ms:
                up_at = newest_up
        if last < 0:
            return BtcRef("UNKNOWN", None, None, None, None)
        moment = self.mid_times[last]
        sigma = self._sigma_for(moment)
        z60, z300, z3600 = (self.z(last, window) for window in (60, 300, 3600))
        if down_at is not None and up_at is not None:
            state = "SHOCK_UP" if up_at > down_at else "SHOCK_DOWN"
        elif down_at is not None:
            state = "SHOCK_DOWN"
        elif up_at is not None:
            state = "SHOCK_UP"
        elif (
            sigma is None
            or now_ms - moment > self.rules.mid_max_age_ms
            or z60 is None
            or z300 is None
        ):
            state = "UNKNOWN"
        else:
            hours = [
                hour
                for hour in range(moment - moment % HOUR_MS, moment - 25 * HOUR_MS, -HOUR_MS)
                if hour <= moment
            ][:24]
            readings = [value for value in map(self.hourly, hours) if value is not None]
            ratio = sigma / statistics.median(readings) if readings else None
            calm = (
                abs(z300) <= self.rules.calm_z_short
                and z3600 is not None
                and abs(z3600) <= self.rules.calm_z_long
                and ratio is not None
                and ratio <= self.rules.calm_ratio
            )
            state = "CALM" if calm else "NORMAL"
        return BtcRef(state, z60, z300, z3600, sigma)
