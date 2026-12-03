"""BtcState: the BTC shock latch, the calm test and the entry veto they give (L0).

"Is BTC moving so hard right now that a new altcoin entry against it is a bad idea?" From the
BTCUSDT mid and its closed 1m bars, exact and the same on every machine:

* ``sigma_1m``: the EWMA standard deviation of the closed 1m log returns, half-life
  ``sigma_half_life_bars`` (360 min), normalised weights, over the newest ``sigma_min_bars - 1``
  (1439) one-minute returns, a return existing only between two bars one minute apart (the newest
  return has age 0, the next newest age 1, and so on). It exists only when that many returns are
  held. A missing bar removes its two returns and nothing else: the window does not restart (a
  restart vetoed every alt entry for a day after one REST hiccup, review round 2). A late bar (older
  than the newest, within the last ``2 x sigma_min_bars`` minutes, not held yet) is accepted and
  fills its gap. An in-order bar updates the window in O(1) (``W <- decay x W + r^2 - decay^n x
  (the square leaving)``); a late bar rebuilds it exactly from the held returns (``W = sum of
  decay^age x r^2``), so the value equals the in-order one to the 50-digit context. The window
  only holds returns of the retained minutes. The sigma used for a mid of minute ``m`` is the one
  known after bar ``m - 1`` (or, while that bar has not arrived, after bar ``m - 2``), so the
  current minute never enters its own sigma.
* ``z_w = ln(M_t / M_{t-w}) / (sigma_1m x sqrt(w / 60))`` for w = 60, 300 (the shock windows)
  and 3600 (the calm test). ``M_{t-w}`` is, of the LAST mid of each second, the newest with ``E <=
  t - w`` (no interpolation; the ring keeps one mid per second, so the reference is at most one
  second older than the plan's exact one), found by a binary search over the seconds the ring
  holds (never a walk over empty seconds, so a cold start or a gap costs no more than a dense feed).
* ``evaluate(now)`` with a ``now`` before the newest mid (the exchange E can lead the
  offset-corrected clock) reads at that mid; it never raises for it.
* SHOCK_DOWN when ``z_w <= -k_shock`` for a shock window, SHOCK_UP when ``z_w >= +k_shock``,
  checked at every mid. The latch of each direction holds while ``now < last satisfaction +
  hold_s`` (expiry exclusive). Both latches may hold at once (a whipsaw): the state shows the more
  recent one, and the veto applies both.
* CALM when ``|z_300| <= 1.5``, ``|z_3600| <= 2`` and ``sigma_now / sigma_ref <= 1.3``; NORMAL
  otherwise. ``sigma_ref`` is the median of the hourly readings of ``sigma_1m`` over the last 24
  hours (a reading is the sigma that applies from a whole hour, kept from that hour on; the scale
  of the scout's 24 h bar store; P4 R5 takes the median of daily readings the same way); without
  one, the calm test cannot pass.
* UNKNOWN (the fail-closed member, added here; the plan lists the other four): not warm, the
  newest mid older than ``mid_max_age_ms``, or a shock window without a reference, while no latch
  holds.

``btc_vetoes_entry``: SHOCK_DOWN vetoes new non-BTC longs, SHOCK_UP new non-BTC shorts (Q8, a
tighten-only extension), UNKNOWN vetoes both (fail closed); BTC itself is never vetoed. It is for
NEW risk-increasing entries only: REDUCE, CLOSE and a tightening never ask it.

The thresholds are compared in ratio space at each mid (``M_t / M_ref`` against
``exp(+-k sigma sqrt(w/60))``, computed once per closed bar), the same test as on ``z`` because
``exp`` is monotone; ``evaluate`` reports the z values themselves. Arithmetic: ``Decimal`` in a
50-digit context (``ln``, ``exp`` and ``sqrt`` of the decimal module are correctly rounded), every
reported number quantised to 1E-9.

Owner document: .cache/p10-design/PLAN.md (Phases 10-11, 2026-10-15), K20 (the z-score with EWMA
    sigma, k 4, a 900 s latch, the CALM test; ParamSpecs), Q8 (SHOCK_UP vetoes alt shorts), 4.2
    (btc_state.py) and task OP7 (BtcState: k_shock default 4, range 3..6; hold_s default 900, range
    300..3600; half-life 360 min, at least 1440 bars; never blocks REDUCE, CLOSE or a tightening).
Filled in: Phase 10 Lane E (task OP7, L0 part), 2026-10-23. Decisions taken here: the UNKNOWN
    member; ``sigma_ref`` as the median of the hourly readings of 24 h; satisfaction is checked at
    mids, never between them; the parameters are plain frozen values until OP12 binds ParamSpecs.
    Review round 2 (2026-10-23): a gap skips returns instead of restarting the warm-up; late bars
    fill gaps (an exact rebuild); the binary-search reference; ``now`` is clamped.

Pure L0: no I/O, no clock, no randomness.
"""

from bisect import bisect_right
from collections import deque
from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Context, Decimal, localcontext
from enum import StrEnum
from typing import Final

from trader_domain.candles import Candle, CandleKind, Timeframe
from trader_domain.exchange_models import PositionDirection

SECOND_MS: Final = 1000
MINUTE_MS: Final = 60_000
HOUR_MS: Final = 3_600_000
SECONDS_PER_MINUTE: Final = 60
SHOCK_WINDOWS_S: Final = (60, 300)
"""OP7: w in {60, 300} s."""
CALM_SHORT_WINDOW_S: Final = 300
CALM_LONG_WINDOW_S: Final = 3600
MID_RING_S: Final = CALM_LONG_WINDOW_S + 2 * SECONDS_PER_MINUTE
"""The mid ring reaches past the longest window by two minutes."""
REFERENCE_HOURS: Final = 24
"""Hourly sigma readings kept for ``sigma_ref``."""
RETAIN_FACTOR: Final = 2
"""Engineering bound, no document id: closes and returns are held for ``2 x sigma_min_bars``
minutes behind the newest bar (room for gaps in the window and for late bars)."""
K_SHOCK_RANGE: Final = (Decimal(3), Decimal(6))
HOLD_RANGE_S: Final = (300, 3600)
STAT_QUANTUM: Final = Decimal("1E-9")

_CTX: Final = Context(prec=50, rounding=ROUND_HALF_EVEN)
_HALF: Final = 2


# ---------------------------------------------------------------------------------------------
# Vocabulary and parameters
# ---------------------------------------------------------------------------------------------


class BtcState(StrEnum):
    """The BTC state of plan 4.2 (CALM, NORMAL, SHOCK_DOWN, SHOCK_UP) and the fail-closed
    UNKNOWN."""

    CALM = "CALM"
    NORMAL = "NORMAL"
    SHOCK_DOWN = "SHOCK_DOWN"
    SHOCK_UP = "SHOCK_UP"
    UNKNOWN = "UNKNOWN"


def _whole(value: object, name: str, minimum: int = 0) -> int:
    if type(value) is not int or value < minimum:
        raise ValueError(f"{name} must be an integer of at least {minimum}")
    return value


def _positive(value: object, name: str) -> Decimal:
    if not isinstance(value, Decimal) or not value.is_finite() or value <= 0:
        raise ValueError(f"{name} must be a finite Decimal above zero")
    return value


@dataclass(frozen=True, slots=True, kw_only=True)
class BtcParams:
    """The BtcState parameters (plain frozen values until OP12 binds them to ParamSpecs)."""

    k_shock: Decimal = Decimal(4)
    hold_s: int = 900
    calm_z_short: Decimal = Decimal("1.5")
    calm_z_long: Decimal = Decimal(2)
    calm_vol_ratio: Decimal = Decimal("1.3")
    sigma_half_life_bars: int = 360
    sigma_min_bars: int = 1440
    mid_max_age_ms: int = 5_000
    """Engineering bound, no document id: BTC is always hot; a mid older than 5 s is no reading."""

    def __post_init__(self) -> None:
        """Refuse a value outside its range (k_shock 3..6 and hold_s 300..3600 from OP7)."""
        k_shock = _positive(self.k_shock, "k_shock")
        if not K_SHOCK_RANGE[0] <= k_shock <= K_SHOCK_RANGE[1]:
            raise ValueError("k_shock lies in 3..6")
        hold = _whole(self.hold_s, "hold_s")
        if not HOLD_RANGE_S[0] <= hold <= HOLD_RANGE_S[1]:
            raise ValueError("hold_s lies in 300..3600")
        _positive(self.calm_z_short, "calm_z_short")
        _positive(self.calm_z_long, "calm_z_long")
        _positive(self.calm_vol_ratio, "calm_vol_ratio")
        _whole(self.sigma_half_life_bars, "sigma_half_life_bars", 1)
        _whole(self.sigma_min_bars, "sigma_min_bars", 2)
        _whole(self.mid_max_age_ms, "mid_max_age_ms", 1)


@dataclass(frozen=True, slots=True, kw_only=True)
class BtcReading:
    """The BTC state at ``as_of_ms`` with the numbers behind it (each quantised to 1E-9)."""

    as_of_ms: int
    state: BtcState
    z_60: Decimal | None
    z_300: Decimal | None
    z_3600: Decimal | None
    sigma_1m: Decimal | None
    vol_ratio: Decimal | None
    down_latched: bool
    up_latched: bool
    last_down_ms: int | None
    last_up_ms: int | None


def btc_vetoes_entry(reading: BtcReading, *, is_btc: bool, side: PositionDirection) -> bool:
    """True when ``reading`` vetoes a NEW risk-increasing entry on ``side``.

    SHOCK_DOWN (its latch) vetoes non-BTC longs, SHOCK_UP non-BTC shorts, UNKNOWN both; BTC itself
    is never vetoed. REDUCE, CLOSE and a tightening never call this.

    Raises:
        ValueError: ``side`` is not LONG or SHORT.
    """
    if side is not PositionDirection.LONG and side is not PositionDirection.SHORT:
        raise ValueError("side is LONG or SHORT")
    if is_btc:
        return False
    if reading.state is BtcState.UNKNOWN:
        return True
    if side is PositionDirection.LONG:
        return reading.down_latched
    return reading.up_latched


# ---------------------------------------------------------------------------------------------
# The machine
# ---------------------------------------------------------------------------------------------


def _quantised(value: Decimal) -> Decimal:
    return value.quantize(STAT_QUANTUM, rounding=ROUND_HALF_EVEN, context=_CTX)


def _median(values: list[Decimal]) -> Decimal:
    ordered = sorted(values)
    middle = len(ordered) // _HALF
    if len(ordered) % _HALF:
        return ordered[middle]
    with localcontext(_CTX):
        return (ordered[middle - 1] + ordered[middle]) / _HALF


@dataclass(frozen=True, slots=True)
class _Sigma:
    """The sigma known after the bar opening at ``applies_from_ms - 1 min``, with the shock
    thresholds in ratio space per shock window: (down, up)."""

    applies_from_ms: int
    sigma: Decimal
    thresholds: tuple[tuple[Decimal, Decimal], ...]


class BtcStateMachine:
    """The incremental BtcState of one BTC symbol: feed closed 1m bars and mids in E order (a late
    bar that fills a gap is accepted)."""

    __slots__ = (
        "_closes",
        "_decay",
        "_decay_full",
        "_hourly",
        "_last_down_ms",
        "_last_mid_ms",
        "_last_up_ms",
        "_mid_event",
        "_mid_id",
        "_mid_seconds",
        "_mid_value",
        "_newest_mid",
        "_newest_open",
        "_normaliser",
        "_params",
        "_powers",
        "_retain_ms",
        "_sigmas",
        "_squares",
        "_symbol",
        "_weighted",
        "_window",
    )

    def __init__(self, params: BtcParams | None = None) -> None:
        """An empty machine."""
        self._params = params if params is not None else BtcParams()
        returns = self._params.sigma_min_bars - 1
        with localcontext(_CTX):
            self._decay = (-(Decimal(2).ln()) / Decimal(self._params.sigma_half_life_bars)).exp()
            powers = [Decimal(1)]
            for _ in range(returns - 1):
                powers.append(powers[-1] * self._decay)
            self._powers = tuple(powers)
            self._decay_full = powers[-1] * self._decay
            self._normaliser = sum(self._powers, Decimal(0))
        self._retain_ms = RETAIN_FACTOR * self._params.sigma_min_bars * MINUTE_MS
        self._closes: dict[int, Decimal] = {}
        self._squares: dict[int, Decimal] = {}  # the squared log return INTO the bar at the key
        self._window: deque[tuple[int, Decimal]] = deque()  # (minute, square), oldest first
        self._weighted = Decimal(0)  # sum of decay^age x square over the window
        self._newest_open = -1
        self._symbol: str | None = None
        self._sigmas: deque[tuple[int, _Sigma | None]] = deque(maxlen=2)
        self._hourly: deque[tuple[int, Decimal]] = deque(maxlen=REFERENCE_HOURS + 1)
        self._mid_id: list[int] = [-1] * MID_RING_S
        self._mid_event: list[int] = [-1] * MID_RING_S
        self._mid_value: list[Decimal] = [Decimal(0)] * MID_RING_S
        self._mid_seconds: deque[int] = deque()  # the seconds the mid ring holds, ascending
        self._newest_mid: Decimal | None = None
        self._last_mid_ms = -1
        self._last_down_ms: int | None = None
        self._last_up_ms: int | None = None

    # --- bars and sigma ---------------------------------------------------------------------

    def _push_square(self, minute: int, square: Decimal) -> None:
        """Add the newest square to the window in O(1)."""
        with localcontext(_CTX):
            self._weighted = self._decay * self._weighted + square
            if len(self._window) == len(self._powers):
                self._weighted -= self._decay_full * self._window.popleft()[1]
        self._window.append((minute, square))

    def _trim(self) -> None:
        """Drop the window's squares older than the retained minutes (the oldest has the weight
        ``decay^(len - 1)``)."""
        floor = self._newest_open - self._retain_ms
        with localcontext(_CTX):
            while self._window and self._window[0][0] <= floor:
                oldest = self._window.popleft()[1]
                self._weighted -= self._powers[len(self._window)] * oldest

    def _rebuild(self) -> None:
        """The window again from the held squares, newest first, exactly (after a late bar)."""
        newest_first: list[tuple[int, Decimal]] = []
        minute = self._newest_open
        floor = self._newest_open - self._retain_ms
        while len(newest_first) < len(self._powers) and minute > floor:
            square = self._squares.get(minute)
            if square is not None:
                newest_first.append((minute, square))
            minute -= MINUTE_MS
        with localcontext(_CTX):
            self._weighted = sum(
                (
                    power * square
                    for power, (_, square) in zip(self._powers, newest_first, strict=False)
                ),
                Decimal(0),
            )
        self._window = deque(reversed(newest_first))

    def _window_sigma(self) -> Decimal | None:
        """The normalised EWMA over the window once it holds ``sigma_min_bars - 1`` returns."""
        if len(self._window) < len(self._powers):
            return None
        with localcontext(_CTX):
            sigma = (max(self._weighted, Decimal(0)) / self._normaliser).sqrt()
        return sigma if sigma > 0 else None

    def _thresholds(self, sigma: Decimal) -> tuple[tuple[Decimal, Decimal], ...]:
        rows: list[tuple[Decimal, Decimal]] = []
        with localcontext(_CTX):
            for window in SHOCK_WINDOWS_S:
                bound = self._params.k_shock * sigma * (Decimal(window) / SECONDS_PER_MINUTE).sqrt()
                rows.append(((-bound).exp(), bound.exp()))
        return tuple(rows)

    def _set_sigma(self, applies: int, sigma: Decimal | None) -> None:
        """The sigma that applies from ``applies`` (replacing one set for the same minute)."""
        entry = None if sigma is None else _Sigma(applies, sigma, self._thresholds(sigma))
        if self._sigmas and self._sigmas[-1][0] == applies:
            self._sigmas.pop()
        self._sigmas.append((applies, entry))
        if applies % HOUR_MS == 0:
            if self._hourly and self._hourly[-1][0] == applies:
                self._hourly.pop()
            if sigma is not None:
                self._hourly.append((applies, sigma))

    def _prune(self) -> None:
        """Drop the closes and squares older than the retained minutes (oldest inserted first; a
        late key is older than the keys inserted before it, so it goes no later than they do)."""
        floor = self._newest_open - self._retain_ms
        for held in (self._closes, self._squares):
            while held:
                oldest = next(iter(held))
                if oldest > floor:
                    break
                del held[oldest]

    def _square_into(self, later: int) -> Decimal | None:
        before = self._closes.get(later - MINUTE_MS)
        after = self._closes.get(later)
        if before is None or after is None:
            return None
        with localcontext(_CTX):
            square = (after / before).ln() ** 2
        self._squares[later] = square
        return square

    def bar(self, candle: Candle) -> bool:
        """Add one closed 1m TRADE bar; False (ignored) when it is held already or older than the
        retained minutes.

        A newer bar after a gap adds no return across the gap; a late bar fills its gap with its
        returns and rebuilds the window.

        Raises:
            ValueError: the candle is not a closed 1m TRADE bar with a close above zero, or it is
                of another symbol than the first bar.
        """
        value: object = candle
        if (
            not isinstance(value, Candle)
            or candle.timeframe is not Timeframe.M1
            or candle.kind is not CandleKind.TRADE
            or not candle.closed
            or candle.close <= 0
        ):
            raise ValueError("a closed 1m TRADE bar with a close above zero is required")
        if self._symbol is None:
            self._symbol = candle.symbol
        elif candle.symbol != self._symbol:
            raise ValueError("the bar is of another symbol")
        opened = candle.open_time_ms
        if opened in self._closes or (
            self._newest_open >= 0 and opened <= self._newest_open - self._retain_ms
        ):
            return False
        self._closes[opened] = candle.close
        if opened > self._newest_open:
            self._newest_open = opened
            square = self._square_into(opened)
            if square is not None:
                self._push_square(opened, square)
            self._trim()
            self._prune()
        else:
            self._square_into(opened)
            self._square_into(opened + MINUTE_MS)
            self._rebuild()
        self._set_sigma(self._newest_open + MINUTE_MS, self._window_sigma())
        return True

    def _sigma_for(self, moment_ms: int) -> _Sigma | None:
        """The sigma that applies to the minute of ``moment_ms``: the one known after the previous
        bar, or, while that bar has not arrived yet, the one before (None otherwise)."""
        minute = moment_ms - moment_ms % MINUTE_MS
        usable = [(applies, entry) for applies, entry in self._sigmas if applies <= minute]
        if not usable or minute - usable[-1][0] > MINUTE_MS:
            return None
        return usable[-1][1]

    # --- mids -------------------------------------------------------------------------------

    def _reference(self, target_ms: int) -> Decimal | None:
        """The last mid with E at or before ``target_ms`` that the ring still holds (a binary
        search over the held seconds)."""
        position = bisect_right(self._mid_seconds, target_ms // SECOND_MS) - 1
        while position >= 0:
            index = self._mid_seconds[position] % MID_RING_S
            if self._mid_event[index] <= target_ms:
                return self._mid_value[index]
            position -= 1
        return None

    def mid(self, event_ms: int, mid: Decimal) -> bool:
        """Add one strict mid in E order and check the shock windows at it.

        Returns False (ignored) for a mid older than the newest one.

        Raises:
            ValueError: ``event_ms`` is not a plain integer or the mid is not above zero.
        """
        moment = _whole(event_ms, "event_ms")
        level = _positive(mid, "mid")
        if moment < self._last_mid_ms:
            return False
        second = moment // SECOND_MS
        index = second % MID_RING_S
        if self._mid_id[index] != second:
            self._mid_id[index] = second
            self._mid_seconds.append(second)
            while self._mid_seconds[0] <= second - MID_RING_S:
                self._mid_seconds.popleft()
        self._mid_event[index] = moment
        self._mid_value[index] = level
        self._last_mid_ms = moment
        self._newest_mid = level
        entry = self._sigma_for(moment)
        if entry is None:
            return True
        for window, (down, up) in zip(SHOCK_WINDOWS_S, entry.thresholds, strict=True):
            reference = self._reference(moment - window * SECOND_MS)
            if reference is None:
                continue
            with localcontext(_CTX):
                ratio = level / reference
            if ratio <= down:
                self._last_down_ms = moment
            if ratio >= up:
                self._last_up_ms = moment
        return True

    # --- the reading ------------------------------------------------------------------------

    def _z(self, window_s: int, sigma: Decimal) -> Decimal | None:
        reference = self._reference(self._last_mid_ms - window_s * SECOND_MS)
        if reference is None or self._newest_mid is None:
            return None
        with localcontext(_CTX):
            scale = sigma * (Decimal(window_s) / SECONDS_PER_MINUTE).sqrt()
            return _quantised((self._newest_mid / reference).ln() / scale)

    def _latched(self, last_ms: int | None, now_ms: int) -> bool:
        return last_ms is not None and last_ms <= now_ms < last_ms + self._params.hold_s * SECOND_MS

    def evaluate(self, now_ms: int) -> BtcReading:
        """The state at ``now_ms`` (a ``now_ms`` before the newest mid reads at that mid).

        Raises:
            ValueError: ``now_ms`` is not a plain integer of at least zero.
        """
        now = max(_whole(now_ms, "now_ms"), self._last_mid_ms)
        down = self._latched(self._last_down_ms, now)
        up = self._latched(self._last_up_ms, now)
        entry = self._sigma_for(self._last_mid_ms) if self._last_mid_ms >= 0 else None
        z_values: list[Decimal | None] = [None, None, None]
        vol_ratio = None
        if entry is not None:
            windows = (*SHOCK_WINDOWS_S, CALM_LONG_WINDOW_S)
            z_values = [self._z(window, entry.sigma) for window in windows]
            minute = self._last_mid_ms - self._last_mid_ms % MINUTE_MS
            readings = [
                sigma
                for applies, sigma in self._hourly
                if minute - REFERENCE_HOURS * HOUR_MS < applies <= minute
            ]
            if readings:
                with localcontext(_CTX):
                    vol_ratio = _quantised(entry.sigma / _median(readings))
        state = self._state(now, (down, up), z_values, vol_ratio)
        return BtcReading(
            as_of_ms=now,
            state=state,
            z_60=z_values[0],
            z_300=z_values[1],
            z_3600=z_values[2],
            sigma_1m=_quantised(entry.sigma) if entry is not None else None,
            vol_ratio=vol_ratio,
            down_latched=down,
            up_latched=up,
            last_down_ms=self._last_down_ms,
            last_up_ms=self._last_up_ms,
        )

    def _state(
        self,
        now_ms: int,
        latches: tuple[bool, bool],
        z_values: list[Decimal | None],
        vol_ratio: Decimal | None,
    ) -> BtcState:
        down, up = latches
        if down and up:
            newer_up = (self._last_up_ms or 0) > (self._last_down_ms or 0)
            return BtcState.SHOCK_UP if newer_up else BtcState.SHOCK_DOWN
        if down:
            return BtcState.SHOCK_DOWN
        if up:
            return BtcState.SHOCK_UP
        z_60, z_300, z_3600 = z_values
        stale = self._last_mid_ms < 0 or now_ms - self._last_mid_ms > self._params.mid_max_age_ms
        if stale or z_60 is None or z_300 is None:
            return BtcState.UNKNOWN
        calm = (
            abs(z_300) <= self._params.calm_z_short
            and z_3600 is not None
            and abs(z_3600) <= self._params.calm_z_long
            and vol_ratio is not None
            and vol_ratio <= self._params.calm_vol_ratio
        )
        return BtcState.CALM if calm else BtcState.NORMAL
