"""Regime v1: the M§14 labels, their groups, membership scores, the LE8 hysteresis, the flip budget
and the classifier version (L0).

"Which kind of market is this pair (or the market as a whole) in, so that a rule can say where it
may and may not act?" Exact ``Decimal`` from closed bars and a few context facts; every output is
labelled UNCALIBRATED (K12: a membership score in [0, 1], called a posterior only after M§72).

* M§14 labels (``MarketLabel``, 21) map onto the K13 groups (``RegimeGroup``) or onto a session tag
  (``SessionTag``) by the total table ``LABEL_MAP``: TREND_UP {Strong Uptrend, Uptrend}, TREND_DOWN
  {Downtrend, Strong Downtrend}, RANGE {Range, Low Volatility}, EXPANSION {Breakout, High
  Volatility, Liquidity Expansion}, STRESS {Panic, Chaotic, Short Squeeze, Long Squeeze}, EVENT
  {News, Post-News}, THIN {Weekend, Liquidity Contraction (a low hour-of-week volume percentile)};
  the Asian, European and US sessions are tags; Unknown is UNKNOWN.
* Inputs: closed 1h TRADE bars (ER10, ADX14, z24, the Donchian 20 position, the volatility ratio)
  and closed 15m TRADE bars (``z15``, the newest 15m log return over the root mean square of the
  96 before it) for STRESS and EVENT; and, in ``RegimeContext``, the BTC state, the forceOrder flow
  of each side against its normal (SAMPLE), the spread against its normal (the blow-out), the
  event calendar phase and the hour-of-week volume percentile. ``z24`` and the volatility ratio are
  regime v0's (brain_targets: the 24h log return over the EWMA sigma of half-life 24 bars times
  sqrt 24; the root mean square of the last 24 hourly returns over that of the last 168), read
  over the last 336 returns. ADX14 is Wilder's over the last 150 bars.
* Label scores (UNCALIBRATED; ``ramp(x, a, b) = clamp((x - a) / (b - a), 0, 1)``): each label is a
  mean or a maximum of ramps, written out in ``label_scores``. A context fact that is missing adds
  0 (never a positive guess); a label whose bar indicators are missing is None. A group's
  membership is the maximum of its known labels (None when none is known).
* LE8 hysteresis, per group: it ENTERS when its membership is at least 0.70 on 3 consecutive closed
  bars of its timeframe (1h; 15m for STRESS and EVENT); it EXITS at a closed bar where the
  membership is at most 0.40 once it has been active for at least 4 h. An unknown membership holds
  the group as it is (no progress, no exit). Several groups may be active together (the label
  vector of M§14); the PRIMARY regime is the first active one in the order STRESS, EVENT, THIN,
  EXPANSION, TREND_DOWN, TREND_UP, RANGE, else UNKNOWN.
* Flip budget: a flip is the EXIT of a group (one completed episode). More than 3 flips of one
  group within 7 days lock the scope to UNKNOWN for 7 days (REGIME_UNSTABLE): every group is
  inactive (the lock's own deactivations are not flips), and when the lock ends the counts start
  from zero.
* ``classifier_version``: ``rgm_`` + the content id of the formula tag and every parameter. A state
  carries its version and a step with other parameters is refused, so a stored state or transition
  is never relabelled by a later classifier; regime v0 (brain_targets) is untouched.

Owner document: .cache/p10-design/PLAN.md (Phases 10-11, 2026-10-15), K12 (UNCALIBRATED
    membership), K13 (the groups), 4.2 (regime_v1.py) and task OP7 (Regime v1: inputs, LE8
    hysteresis 0.70 for 3 bars, exit 0.40, dwell 4 h, more than 3 flips in 7 days locks to UNKNOWN
    for 7 days, classifier_version, stored states never relabelled, v0 kept);
    .cache/learning-design/PLAN.md LE8; master-prompt M§14.
Filled in: Phase 10 Lane E (task OP7, L0 part), 2026-10-23. Decisions taken here (the plan gives
    the inputs and the hysteresis, not the formulas): the label formulas and their ramp bounds; a
    flip is an EXIT; the lock is per scope and triggered by any one group; several groups may be
    active, with the primary by the order above; the session windows (UTC, fixed: Asian 00-09,
    European 07-16, US 13-22).

Pure L0: no I/O, no clock, no randomness.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from decimal import ROUND_HALF_EVEN, Context, Decimal, localcontext
from enum import StrEnum
from itertools import pairwise
from types import MappingProxyType
from typing import Final

from trader_domain.btc_state import BtcState
from trader_domain.candles import Candle, CandleKind, Timeframe
from trader_domain.canonical_json import content_id
from trader_domain.scan_vocab import ValueLabel

# ---------------------------------------------------------------------------------------------
# Vocabulary
# ---------------------------------------------------------------------------------------------


class RegimeGroup(StrEnum):
    """The K13 regime groups; UNKNOWN is never scored."""

    TREND_UP = "TREND_UP"
    TREND_DOWN = "TREND_DOWN"
    RANGE = "RANGE"
    EXPANSION = "EXPANSION"
    STRESS = "STRESS"
    EVENT = "EVENT"
    THIN = "THIN"
    UNKNOWN = "UNKNOWN"


class SessionTag(StrEnum):
    """The M§14 sessions, tags beside the groups (K13)."""

    ASIAN = "ASIAN"
    EUROPEAN = "EUROPEAN"
    US = "US"


class MarketLabel(StrEnum):
    """The 21 labels of master-prompt M§14, in its order."""

    STRONG_UPTREND = "STRONG_UPTREND"
    UPTREND = "UPTREND"
    RANGE = "RANGE"
    BREAKOUT = "BREAKOUT"
    HIGH_VOLATILITY = "HIGH_VOLATILITY"
    LOW_VOLATILITY = "LOW_VOLATILITY"
    DOWNTREND = "DOWNTREND"
    STRONG_DOWNTREND = "STRONG_DOWNTREND"
    CHAOTIC = "CHAOTIC"
    PANIC = "PANIC"
    SHORT_SQUEEZE = "SHORT_SQUEEZE"
    LONG_SQUEEZE = "LONG_SQUEEZE"
    LIQUIDITY_EXPANSION = "LIQUIDITY_EXPANSION"
    LIQUIDITY_CONTRACTION = "LIQUIDITY_CONTRACTION"
    NEWS = "NEWS"
    POST_NEWS = "POST_NEWS"
    WEEKEND = "WEEKEND"
    ASIAN_SESSION = "ASIAN_SESSION"
    EUROPEAN_SESSION = "EUROPEAN_SESSION"
    US_SESSION = "US_SESSION"
    UNKNOWN = "UNKNOWN"


LABEL_MAP: Final = MappingProxyType(
    {
        MarketLabel.STRONG_UPTREND: RegimeGroup.TREND_UP,
        MarketLabel.UPTREND: RegimeGroup.TREND_UP,
        MarketLabel.RANGE: RegimeGroup.RANGE,
        MarketLabel.BREAKOUT: RegimeGroup.EXPANSION,
        MarketLabel.HIGH_VOLATILITY: RegimeGroup.EXPANSION,
        MarketLabel.LOW_VOLATILITY: RegimeGroup.RANGE,
        MarketLabel.DOWNTREND: RegimeGroup.TREND_DOWN,
        MarketLabel.STRONG_DOWNTREND: RegimeGroup.TREND_DOWN,
        MarketLabel.CHAOTIC: RegimeGroup.STRESS,
        MarketLabel.PANIC: RegimeGroup.STRESS,
        MarketLabel.SHORT_SQUEEZE: RegimeGroup.STRESS,
        MarketLabel.LONG_SQUEEZE: RegimeGroup.STRESS,
        MarketLabel.LIQUIDITY_EXPANSION: RegimeGroup.EXPANSION,
        MarketLabel.LIQUIDITY_CONTRACTION: RegimeGroup.THIN,
        MarketLabel.NEWS: RegimeGroup.EVENT,
        MarketLabel.POST_NEWS: RegimeGroup.EVENT,
        MarketLabel.WEEKEND: RegimeGroup.THIN,
        MarketLabel.ASIAN_SESSION: SessionTag.ASIAN,
        MarketLabel.EUROPEAN_SESSION: SessionTag.EUROPEAN,
        MarketLabel.US_SESSION: SessionTag.US,
        MarketLabel.UNKNOWN: RegimeGroup.UNKNOWN,
    }
)
"""M§14 label -> exactly one group or one session tag (K13); total."""

SCORED_GROUPS: Final = (
    RegimeGroup.STRESS,
    RegimeGroup.EVENT,
    RegimeGroup.THIN,
    RegimeGroup.EXPANSION,
    RegimeGroup.TREND_DOWN,
    RegimeGroup.TREND_UP,
    RegimeGroup.RANGE,
)
"""The seven scored groups, in PRIMARY order (the most conservative first)."""

GROUP_TIMEFRAME: Final = MappingProxyType(
    {
        RegimeGroup.STRESS: Timeframe.M15,
        RegimeGroup.EVENT: Timeframe.M15,
        RegimeGroup.THIN: Timeframe.H1,
        RegimeGroup.EXPANSION: Timeframe.H1,
        RegimeGroup.TREND_DOWN: Timeframe.H1,
        RegimeGroup.TREND_UP: Timeframe.H1,
        RegimeGroup.RANGE: Timeframe.H1,
    }
)
"""OP7: 1h closes, plus 15m closes for EVENT and STRESS."""


class EventPhase(StrEnum):
    """The calendar phase of a scope (C5 EVENT_WINDOW: a static calendar)."""

    NONE = "NONE"
    NEWS = "NEWS"
    POST_NEWS = "POST_NEWS"


class RegimeChange(StrEnum):
    """What a ``RegimeTransition`` records."""

    ENTER = "ENTER"
    EXIT = "EXIT"
    LOCK = "LOCK"
    UNLOCK = "UNLOCK"


class RegimeReason(StrEnum):
    """Why a reading's primary is what it is."""

    OK = "OK"
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"
    """The 1h indicators cannot be formed at this close (warm-up, a gap, a stale series)."""
    REGIME_UNSTABLE = "REGIME_UNSTABLE"
    """The scope is locked to UNKNOWN by the flip budget."""


# ---------------------------------------------------------------------------------------------
# Constants (the formula; a change of any of them is a new FORMULA_TAG)
# ---------------------------------------------------------------------------------------------

FORMULA_TAG: Final = "regime_v1.labels.1"
CLASSIFIER_PREFIX: Final = "rgm_"
HOUR_MS: Final = 3_600_000
QUARTER_MS: Final = 900_000
DAY_MS: Final = 86_400_000
ER_BARS: Final = 10
ADX_PERIOD: Final = 14
ADX_WINDOW_BARS: Final = 150
"""Engineering bound, no document id: Wilder's ADX over the last 150 bars only (a bounded window,
so a replay from the bar store gives the same value); the seed's weight is then below 1e-4."""
DONCHIAN_BARS: Final = 20
Z_BARS: Final = 24
VOL_SHORT_BARS: Final = 24
VOL_LONG_BARS: Final = 168
SIGMA_HALF_LIFE_BARS: Final = 24
SIGMA_MIN_RETURNS: Final = 168
"""regime v0 (brain_targets): half-life 24 bars, at least 168 returns."""
HISTORY_RETURNS: Final = 336
"""The 1h returns read for z24 and the volatility ratio (14 days)."""
QUARTER_BASELINE_RETURNS: Final = 96
"""z15: the newest 15m return over the root mean square of the 96 before it (24 h)."""
SATURDAY: Final = 5
WEEKDAY_OFFSET: Final = 3
"""1970-01-01 was a Thursday: ``(days + 3) % 7`` is 0 on a Monday."""
DAYS_PER_WEEK: Final = 7
HOURS_PER_DAY: Final = 24
SESSION_HOURS: Final = MappingProxyType(
    {SessionTag.ASIAN: (0, 9), SessionTag.EUROPEAN: (7, 16), SessionTag.US: (13, 22)}
)
"""Fixed UTC windows [start, end) of the session tags (approximate; no daylight saving)."""
HUNDRED: Final = Decimal(100)
SCORE_QUANTUM: Final = Decimal("1E-9")

_CTX: Final = Context(prec=50, rounding=ROUND_HALF_EVEN)
_ZERO: Final = Decimal(0)
_ONE: Final = Decimal(1)
_HALF: Final = Decimal("0.5")
_TWO: Final = Decimal(2)


# ---------------------------------------------------------------------------------------------
# Parameters
# ---------------------------------------------------------------------------------------------


def _whole(value: object, name: str, minimum: int = 0) -> int:
    if type(value) is not int or value < minimum:
        raise ValueError(f"{name} must be an integer of at least {minimum}")
    return value


def _unit(value: object, name: str) -> Decimal:
    if not isinstance(value, Decimal) or not value.is_finite() or not _ZERO <= value <= _ONE:
        raise ValueError(f"{name} must be a Decimal in [0, 1]")
    return value


@dataclass(frozen=True, slots=True, kw_only=True)
class RegimeParams:
    """The LE8 hysteresis and the flip budget (plain frozen values until OP12 binds ParamSpecs)."""

    enter_threshold: Decimal = Decimal("0.70")
    enter_bars: int = 3
    exit_threshold: Decimal = Decimal("0.40")
    min_dwell_ms: int = 4 * HOUR_MS
    flip_window_ms: int = 7 * DAY_MS
    max_flips: int = 3
    lock_ms: int = 7 * DAY_MS

    def __post_init__(self) -> None:
        """Refuse thresholds outside [0, 1] or not ordered, and non-positive durations."""
        enter = _unit(self.enter_threshold, "enter_threshold")
        leave = _unit(self.exit_threshold, "exit_threshold")
        if leave >= enter:
            raise ValueError("exit_threshold lies below enter_threshold")
        _whole(self.enter_bars, "enter_bars", 1)
        _whole(self.min_dwell_ms, "min_dwell_ms")
        _whole(self.flip_window_ms, "flip_window_ms", 1)
        _whole(self.max_flips, "max_flips", 1)
        _whole(self.lock_ms, "lock_ms", 1)


def classifier_version(params: RegimeParams) -> str:
    """``rgm_`` + the content id of the formula tag and every parameter."""
    return content_id(
        CLASSIFIER_PREFIX,
        {
            "v": 1,
            "formula": FORMULA_TAG,
            "enter_threshold": params.enter_threshold,
            "enter_bars": params.enter_bars,
            "exit_threshold": params.exit_threshold,
            "min_dwell_ms": params.min_dwell_ms,
            "flip_window_ms": params.flip_window_ms,
            "max_flips": params.max_flips,
            "lock_ms": params.lock_ms,
        },
    )


# ---------------------------------------------------------------------------------------------
# Indicators
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class HourIndicators:
    """The 1h indicators of one scope as of a close (each quantised to 1E-9)."""

    er10: Decimal
    adx14: Decimal
    z24: Decimal
    donchian_position: Decimal
    vol_ratio: Decimal


@dataclass(frozen=True, slots=True, kw_only=True)
class RegimeContext:
    """The context facts of one step; a None is a missing fact (it adds nothing)."""

    btc_state: BtcState | None = None
    forced_sell_ratio: Decimal | None = None
    """forceOrder SELL quote volume (longs liquidated) over its normal (SAMPLE)."""
    forced_buy_ratio: Decimal | None = None
    """forceOrder BUY quote volume (shorts liquidated) over its normal (SAMPLE)."""
    spread_ratio: Decimal | None = None
    """The spread now over its normal (a blow-out is a large ratio)."""
    event_phase: EventPhase | None = None
    volume_percentile: Decimal | None = None
    """The hour-of-week volume percentile of the current hour, in [0, 1]."""

    def __post_init__(self) -> None:
        """Refuse a value of the wrong type or out of range."""
        if self.btc_state is not None and not isinstance(self.btc_state, BtcState):
            raise TypeError("btc_state must be a BtcState")
        if self.event_phase is not None and not isinstance(self.event_phase, EventPhase):
            raise TypeError("event_phase must be an EventPhase")
        for name in ("forced_sell_ratio", "forced_buy_ratio", "spread_ratio"):
            value: object = getattr(self, name)
            if value is not None and (
                not isinstance(value, Decimal) or not value.is_finite() or value < 0
            ):
                raise ValueError(f"{name} must be a finite Decimal of at least zero")
        if self.volume_percentile is not None:
            _unit(self.volume_percentile, "volume_percentile")


def _quantised(value: Decimal) -> Decimal:
    return value.quantize(SCORE_QUANTUM, rounding=ROUND_HALF_EVEN, context=_CTX)


def _closed_run(bars: Sequence[Candle], timeframe: Timeframe, as_of_ms: int) -> list[Candle]:
    """The trailing run of contiguous closed bars ending with the bar that closed at or before
    ``as_of_ms`` most recently; empty when that newest bar is missing.

    Raises:
        ValueError: a bar is not a closed TRADE bar of ``timeframe``, or the open times are not
            strictly ascending.
    """
    length = timeframe.milliseconds
    kept: list[Candle] = []
    for bar in bars:
        value: object = bar
        if (
            not isinstance(value, Candle)
            or bar.timeframe is not timeframe
            or bar.kind is not CandleKind.TRADE
            or not bar.closed
        ):
            raise ValueError(f"closed {timeframe.value} TRADE bars are required")
        if kept and bar.open_time_ms <= kept[-1].open_time_ms:
            raise ValueError("bar open times must be strictly ascending")
        if bar.open_time_ms + length <= as_of_ms:
            kept.append(bar)
    newest = as_of_ms - as_of_ms % length - length
    if not kept or kept[-1].open_time_ms != newest:
        return []
    start = len(kept) - 1
    while start > 0 and kept[start - 1].open_time_ms == kept[start].open_time_ms - length:
        start -= 1
    return kept[start:]


def _efficiency(closes: Sequence[Decimal]) -> Decimal:
    window = closes[-(ER_BARS + 1) :]
    path = sum((abs(after - before) for before, after in pairwise(window)), _ZERO)
    if path == 0:
        return _ZERO
    return abs(window[-1] - window[0]) / path


def _adx(bars: Sequence[Candle]) -> Decimal | None:
    run = bars[-ADX_WINDOW_BARS:]
    if len(run) < 2 * ADX_PERIOD + 1:
        return None
    ranges: list[Decimal] = []
    plus: list[Decimal] = []
    minus: list[Decimal] = []
    for before, bar in pairwise(run):
        ranges.append(
            max(bar.high - bar.low, abs(bar.high - before.close), abs(bar.low - before.close))
        )
        up, down = bar.high - before.high, before.low - bar.low
        plus.append(up if up > down and up > 0 else _ZERO)
        minus.append(down if down > up and down > 0 else _ZERO)
    period = Decimal(ADX_PERIOD)
    smooth_range = sum(ranges[:ADX_PERIOD], _ZERO)
    smooth_plus = sum(plus[:ADX_PERIOD], _ZERO)
    smooth_minus = sum(minus[:ADX_PERIOD], _ZERO)
    movements: list[Decimal] = []
    for index in range(ADX_PERIOD, len(ranges) + 1):
        if index > ADX_PERIOD:
            smooth_range += ranges[index - 1] - smooth_range / period
            smooth_plus += plus[index - 1] - smooth_plus / period
            smooth_minus += minus[index - 1] - smooth_minus / period
        if smooth_range == 0:
            movements.append(_ZERO)
            continue
        plus_di = HUNDRED * smooth_plus / smooth_range
        minus_di = HUNDRED * smooth_minus / smooth_range
        total = plus_di + minus_di
        movements.append(HUNDRED * abs(plus_di - minus_di) / total if total else _ZERO)
    adx = sum(movements[:ADX_PERIOD], _ZERO) / period
    for movement in movements[ADX_PERIOD:]:
        adx = (adx * (period - 1) + movement) / period
    return adx


def _rms(values: Sequence[Decimal]) -> Decimal:
    return (sum((value * value for value in values), _ZERO) / len(values)).sqrt()


def _z24_and_ratio(closes: Sequence[Decimal]) -> tuple[Decimal, Decimal] | None:
    returns = [
        (after / before).ln() for before, after in pairwise(closes[-(HISTORY_RETURNS + 1) :])
    ]
    if len(returns) < SIGMA_MIN_RETURNS:
        return None
    decay = (-(_TWO.ln()) / SIGMA_HALF_LIFE_BARS).exp()
    weighted = weight = _ZERO
    for value in returns:
        weighted = decay * weighted + value * value
        weight = decay * weight + 1
    sigma = (weighted / weight).sqrt()
    long_rms = _rms(returns[-VOL_LONG_BARS:])
    if _quantised(sigma) == 0 or long_rms == 0:
        return None
    z24 = sum(returns[-Z_BARS:], _ZERO) / (sigma * Decimal(Z_BARS).sqrt())
    return z24, _rms(returns[-VOL_SHORT_BARS:]) / long_rms


def hour_indicators(bars_1h: Sequence[Candle], as_of_ms: int) -> HourIndicators | None:
    """The 1h indicators as of ``as_of_ms`` from the trailing run of closed 1h TRADE bars.

    None (INSUFFICIENT_DATA) when the newest closed hour is missing, fewer than 169 contiguous bars
    exist, or the volatility is zero.

    Raises:
        ValueError: a bar is not a closed 1h TRADE bar, the open times are not ascending, a close
            is not above zero, or ``as_of_ms`` is not a plain integer.
    """
    run = _closed_run(bars_1h, Timeframe.H1, _whole(as_of_ms, "as_of_ms"))
    if len(run) < SIGMA_MIN_RETURNS + 1:
        return None
    closes = [bar.close for bar in run]
    if any(close <= 0 for close in closes):
        raise ValueError("a close is not above zero")
    with localcontext(_CTX):
        z_and_ratio = _z24_and_ratio(closes)
        adx = _adx(run)
        if z_and_ratio is None or adx is None:
            return None
        channel = run[-DONCHIAN_BARS:]
        high = max(bar.high for bar in channel)
        low = min(bar.low for bar in channel)
        position = (closes[-1] - low) / (high - low) if high > low else _HALF
        return HourIndicators(
            er10=_quantised(_efficiency(closes)),
            adx14=_quantised(adx),
            z24=_quantised(z_and_ratio[0]),
            donchian_position=_quantised(position),
            vol_ratio=_quantised(z_and_ratio[1]),
        )


def quarter_z(bars_15m: Sequence[Candle], as_of_ms: int) -> Decimal | None:
    """``z15``: the newest closed 15m log return over the root mean square of the 96 before it.

    None when the newest closed 15m bar is missing, fewer than 98 contiguous bars exist, or the
    baseline is zero.

    Raises:
        ValueError: a bar is not a closed 15m TRADE bar, the open times are not ascending, a close
            is not above zero, or ``as_of_ms`` is not a plain integer.
    """
    run = _closed_run(bars_15m, Timeframe.M15, _whole(as_of_ms, "as_of_ms"))
    if len(run) < QUARTER_BASELINE_RETURNS + 2:
        return None
    closes = [bar.close for bar in run[-(QUARTER_BASELINE_RETURNS + 2) :]]
    if any(close <= 0 for close in closes):
        raise ValueError("a close is not above zero")
    with localcontext(_CTX):
        returns = [(after / before).ln() for before, after in pairwise(closes)]
        baseline = _rms(returns[:-1])
        if baseline == 0:
            return None
        return _quantised(returns[-1] / baseline)


# ---------------------------------------------------------------------------------------------
# Label scores and memberships
# ---------------------------------------------------------------------------------------------


def _ramp(value: Decimal | None, low: str, high: str) -> Decimal:
    """``clamp((value - low) / (high - low), 0, 1)``; a missing value is 0."""
    if value is None:
        return _ZERO
    bottom, top = Decimal(low), Decimal(high)
    with localcontext(_CTX):
        return min(_ONE, max(_ZERO, (value - bottom) / (top - bottom)))


def _mean(*values: Decimal) -> Decimal:
    with localcontext(_CTX):
        return sum(values, _ZERO) / len(values)


def is_weekend(close_ms: int) -> bool:
    """True when the bar that closes at ``close_ms`` lies on a Saturday or Sunday (UTC)."""
    moment = _whole(close_ms, "close_ms", 1) - 1
    return (moment // DAY_MS + WEEKDAY_OFFSET) % DAYS_PER_WEEK >= SATURDAY


def session_tags(close_ms: int) -> frozenset[SessionTag]:
    """The session tags of the hour of the bar that closes at ``close_ms`` (UTC windows)."""
    hour = ((_whole(close_ms, "close_ms", 1) - 1) // HOUR_MS) % HOURS_PER_DAY
    return frozenset(tag for tag, (start, end) in SESSION_HOURS.items() if start <= hour < end)


_TREND_LABELS: Final = (
    MarketLabel.STRONG_UPTREND,
    MarketLabel.UPTREND,
    MarketLabel.DOWNTREND,
    MarketLabel.STRONG_DOWNTREND,
    MarketLabel.RANGE,
    MarketLabel.LOW_VOLATILITY,
    MarketLabel.BREAKOUT,
    MarketLabel.HIGH_VOLATILITY,
)
"""The labels scored from the 1h indicators alone."""


def _trend_labels(hour: HourIndicators) -> dict[MarketLabel, Decimal]:
    efficiency = _ramp(hour.er10, "0.15", "0.50")
    strength = _ramp(hour.adx14, "15", "35")
    up, down = _ramp(hour.z24, "0", "2"), _ramp(-hour.z24, "0", "2")
    high_side = _ramp(hour.donchian_position, "0.5", "1")
    low_side = _ramp(_ONE - hour.donchian_position, "0.5", "1")
    edge = _ramp(abs(hour.donchian_position - _HALF), "0.4", "0.5")
    return {
        MarketLabel.STRONG_UPTREND: _mean(
            efficiency, strength, _ramp(hour.z24, "1", "3"), high_side
        ),
        MarketLabel.UPTREND: _mean(efficiency, strength, up, high_side),
        MarketLabel.DOWNTREND: _mean(efficiency, strength, down, low_side),
        MarketLabel.STRONG_DOWNTREND: _mean(
            efficiency, strength, _ramp(-hour.z24, "1", "3"), low_side
        ),
        MarketLabel.RANGE: _mean(_ONE - efficiency, _ONE - strength, _ONE - max(up, down)),
        MarketLabel.LOW_VOLATILITY: _ramp(_ONE - hour.vol_ratio, "0", "0.4"),
        MarketLabel.BREAKOUT: _mean(edge, efficiency),
        MarketLabel.HIGH_VOLATILITY: _ramp(hour.vol_ratio, "1", "1.6"),
    }


def label_scores(
    hour: HourIndicators | None,
    z15: Decimal | None,
    context: RegimeContext,
    close_ms: int,
) -> Mapping[MarketLabel, Decimal | None]:
    """The UNCALIBRATED score of every scored M§14 label at the close ``close_ms``.

    The session tags and UNKNOWN are not scored. A label whose bar indicator is missing is None;
    a missing context fact adds 0.
    """
    scores: dict[MarketLabel, Decimal | None] = dict.fromkeys(_TREND_LABELS)
    if hour is not None:
        scores.update(_trend_labels(hour))
    crash = _ramp(-z15, "3", "6") if z15 is not None else None
    spike = _ramp(z15, "3", "6") if z15 is not None else None
    spread = _ramp(context.spread_ratio, "2", "4")
    shock = _ONE if context.btc_state is BtcState.SHOCK_DOWN else _ZERO
    scores[MarketLabel.PANIC] = max(crash, shock) if crash is not None else None
    chaotic = None
    if hour is not None:
        chaotic = max(
            _mean(_ramp(hour.vol_ratio, "1.6", "2.5"), _ONE - _ramp(hour.er10, "0.15", "0.50")),
            spread,
        )
    scores[MarketLabel.CHAOTIC] = chaotic
    scores[MarketLabel.SHORT_SQUEEZE] = (
        _mean(spike, _ramp(context.forced_buy_ratio, "2", "5")) if spike is not None else None
    )
    scores[MarketLabel.LONG_SQUEEZE] = (
        _mean(crash, _ramp(context.forced_sell_ratio, "2", "5")) if crash is not None else None
    )
    scores[MarketLabel.LIQUIDITY_EXPANSION] = _ramp(context.volume_percentile, "0.8", "1")
    contraction = _ZERO
    if context.volume_percentile is not None:
        contraction = _ramp(_ONE - context.volume_percentile, "0.8", "1")
    scores[MarketLabel.LIQUIDITY_CONTRACTION] = contraction
    scores[MarketLabel.NEWS] = _ONE if context.event_phase is EventPhase.NEWS else _ZERO
    scores[MarketLabel.POST_NEWS] = _ONE if context.event_phase is EventPhase.POST_NEWS else _ZERO
    scores[MarketLabel.WEEKEND] = _ONE if is_weekend(close_ms) else _ZERO
    return MappingProxyType(
        {label: None if score is None else _quantised(score) for label, score in scores.items()}
    )


def group_memberships(
    scores: Mapping[MarketLabel, Decimal | None],
) -> Mapping[RegimeGroup, Decimal | None]:
    """Each scored group's membership: the maximum of its known label scores, None if none."""
    result: dict[RegimeGroup, Decimal | None] = {}
    for group in SCORED_GROUPS:
        known = [
            score
            for label, score in scores.items()
            if LABEL_MAP.get(label) is group and score is not None
        ]
        result[group] = max(known) if known else None
    return MappingProxyType(result)


# ---------------------------------------------------------------------------------------------
# The hysteresis machine
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class GroupTrack:
    """The hysteresis state of one group in one scope."""

    group: RegimeGroup
    active: bool = False
    since_ms: int | None = None
    streak: int = 0
    exits: tuple[int, ...] = ()
    """The close times of this group's EXITs within the flip window."""


@dataclass(frozen=True, slots=True, kw_only=True)
class RegimeTransition:
    """One change of one scope, stamped with the classifier that made it (never relabelled)."""

    scope: str
    at_ms: int
    change: RegimeChange
    group: RegimeGroup
    membership: Decimal | None
    classifier_version: str


@dataclass(frozen=True, slots=True, kw_only=True)
class RegimeState:
    """The regime state of one scope (a symbol or the market)."""

    scope: str
    classifier_version: str
    tracks: tuple[GroupTrack, ...]
    locked_until_ms: int | None = None
    last_close_1h_ms: int = -1
    last_close_15m_ms: int = -1

    def track(self, group: RegimeGroup) -> GroupTrack:
        """The track of ``group``."""
        for track in self.tracks:
            if track.group is group:
                return track
        raise KeyError(group)

    @property
    def active(self) -> frozenset[RegimeGroup]:
        """The active groups."""
        return frozenset(track.group for track in self.tracks if track.active)

    @property
    def primary(self) -> RegimeGroup:
        """The first active group in PRIMARY order, else UNKNOWN."""
        for group in SCORED_GROUPS:
            if self.track(group).active:
                return group
        return RegimeGroup.UNKNOWN


@dataclass(frozen=True, slots=True, kw_only=True)
class RegimeReading:
    """The regime of one scope after one step (UNCALIBRATED)."""

    scope: str
    as_of_ms: int
    primary: RegimeGroup
    active: frozenset[RegimeGroup]
    reason: RegimeReason
    sessions: frozenset[SessionTag]
    memberships: tuple[tuple[RegimeGroup, Decimal | None], ...]
    classifier_version: str
    label: ValueLabel = ValueLabel.UNCALIBRATED


@dataclass(frozen=True, slots=True, kw_only=True)
class RegimeStep:
    """The result of one step: the new state, its transitions in order, and the reading."""

    state: RegimeState
    transitions: tuple[RegimeTransition, ...]
    reading: RegimeReading


def new_regime_state(scope: str, params: RegimeParams) -> RegimeState:
    """The initial state of ``scope``: every group inactive, UNKNOWN.

    Raises:
        ValueError: ``scope`` is not a non-empty string.
    """
    name: object = scope
    if not isinstance(name, str) or not name or name != name.strip():
        raise ValueError("scope must be a non-empty string")
    return RegimeState(
        scope=scope,
        classifier_version=classifier_version(params),
        tracks=tuple(GroupTrack(group=group) for group in SCORED_GROUPS),
    )


def _advance_track(
    track: GroupTrack, membership: Decimal | None, close_ms: int, params: RegimeParams
) -> tuple[GroupTrack, RegimeChange | None]:
    if membership is None:
        return replace(track, streak=0), None
    if not track.active:
        streak = track.streak + 1 if membership >= params.enter_threshold else 0
        if streak >= params.enter_bars:
            return replace(track, active=True, since_ms=close_ms, streak=0), RegimeChange.ENTER
        return replace(track, streak=streak), None
    dwelt = track.since_ms is not None and close_ms - track.since_ms >= params.min_dwell_ms
    if membership <= params.exit_threshold and dwelt:
        exits = (*track.exits, close_ms)
        return replace(track, active=False, since_ms=None, exits=exits), RegimeChange.EXIT
    return track, None


def _transition(
    state: RegimeState, at_ms: int, change: RegimeChange, group: RegimeGroup, value: Decimal | None
) -> RegimeTransition:
    return RegimeTransition(
        scope=state.scope,
        at_ms=at_ms,
        change=change,
        group=group,
        membership=value,
        classifier_version=state.classifier_version,
    )


def _checked_close(state: RegimeState, timeframe: Timeframe, close_ms: int) -> RegimeState:
    moment = _whole(close_ms, "close_ms", 1)
    if timeframe not in {Timeframe.H1, Timeframe.M15}:
        raise ValueError("a regime step is a 1h or a 15m close")
    if moment % timeframe.milliseconds != 0:
        raise ValueError("close_ms is not on a close of the timeframe")
    if timeframe is Timeframe.H1:
        if moment <= state.last_close_1h_ms:
            raise ValueError("1h steps must be in time order")
        return replace(state, last_close_1h_ms=moment)
    if moment <= state.last_close_15m_ms:
        raise ValueError("15m steps must be in time order")
    return replace(state, last_close_15m_ms=moment)


def step_regime(
    state: RegimeState,
    params: RegimeParams,
    *,
    timeframe: Timeframe,
    close_ms: int,
    memberships: Mapping[RegimeGroup, Decimal | None],
    indicators_known: bool = True,
) -> RegimeStep:
    """Advance the groups of ``timeframe`` at the close ``close_ms`` (1h or 15m, in time order).

    ``memberships`` gives the membership of each scored group (a group absent from it is unknown).
    ``indicators_known`` False marks a step whose 1h indicators could not be formed (the reading
    says INSUFFICIENT_DATA).

    Raises:
        ValueError: the parameters are not the state's classifier, the close is not on the
            timeframe or not after the previous close of that timeframe.
    """
    if classifier_version(params) != state.classifier_version:
        raise ValueError("the parameters are not the classifier of this state (never relabel)")
    current = _checked_close(state, timeframe, close_ms)
    transitions: list[RegimeTransition] = []
    if current.locked_until_ms is not None and close_ms >= current.locked_until_ms:
        current = replace(
            current,
            locked_until_ms=None,
            tracks=tuple(GroupTrack(group=track.group) for track in current.tracks),
        )
        transitions.append(
            _transition(current, close_ms, RegimeChange.UNLOCK, RegimeGroup.UNKNOWN, None)
        )
    if current.locked_until_ms is None:
        tracks: list[GroupTrack] = []
        for track in current.tracks:
            if GROUP_TIMEFRAME[track.group] is not timeframe:
                tracks.append(track)
                continue
            value = memberships.get(track.group)
            moved, change = _advance_track(track, value, close_ms, params)
            horizon = close_ms - params.flip_window_ms
            tracks.append(replace(moved, exits=tuple(t for t in moved.exits if t > horizon)))
            if change is not None:
                transitions.append(_transition(current, close_ms, change, track.group, value))
        current = replace(current, tracks=tuple(tracks))
        if any(len(track.exits) > params.max_flips for track in current.tracks):
            current = replace(
                current,
                locked_until_ms=close_ms + params.lock_ms,
                tracks=tuple(GroupTrack(group=track.group) for track in current.tracks),
            )
            transitions.append(
                _transition(current, close_ms, RegimeChange.LOCK, RegimeGroup.UNKNOWN, None)
            )
    locked = current.locked_until_ms is not None
    reason = RegimeReason.OK
    if locked:
        reason = RegimeReason.REGIME_UNSTABLE
    elif not indicators_known:
        reason = RegimeReason.INSUFFICIENT_DATA
    reading = RegimeReading(
        scope=current.scope,
        as_of_ms=close_ms,
        primary=RegimeGroup.UNKNOWN if reason is not RegimeReason.OK else current.primary,
        active=frozenset() if locked else current.active,
        reason=reason,
        sessions=session_tags(close_ms),
        memberships=tuple((group, memberships.get(group)) for group in SCORED_GROUPS),
        classifier_version=current.classifier_version,
    )
    return RegimeStep(state=current, transitions=tuple(transitions), reading=reading)


def classify_close(
    state: RegimeState,
    params: RegimeParams,
    *,
    timeframe: Timeframe,
    close_ms: int,
    bars_1h: Sequence[Candle],
    bars_15m: Sequence[Candle],
    context: RegimeContext,
) -> RegimeStep:
    """Indicators, label scores, memberships and the step, from the bars, at one close.

    The 15m bars may be empty (then ``z15`` is unknown and the squeeze and panic labels are None).

    Raises:
        ValueError: as ``hour_indicators``, ``quarter_z`` and ``step_regime``.
    """
    hour = hour_indicators(bars_1h, close_ms)
    z15 = quarter_z(bars_15m, close_ms) if bars_15m else None
    memberships = group_memberships(label_scores(hour, z15, context, close_ms))
    return step_regime(
        state,
        params,
        timeframe=timeframe,
        close_ms=close_ms,
        memberships=memberships,
        indicators_known=hour is not None,
    )
