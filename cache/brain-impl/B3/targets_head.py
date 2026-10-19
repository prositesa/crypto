"""Targets and outcome labels of the brain's forecasts and plans, target version 1 (L0).

"What exactly did a forecast predict, and what happened?" Two halves:

TARGETS, frozen into the evidence pack BEFORE any label bar closes (``frozen_targets_of``), from
closed 1h last-price (``TRADE``) bars only; a bar that has not closed by the pack's ``as_of`` is
never read (mutation M48), so the targets do not change when a later bar changes (P-LA1):

* ``sigma_1h``: the EWMA of the closed 1h log returns, half-life 24 bars, normalised weights
  (sum of ``lambda^age * r^2`` over sum of ``lambda^age``), at least 168 returns; at most the last
  ``TARGET_HISTORY_HOURS`` returns are read, so the result depends on a bounded window only.
* ``theta_h = 0.43 * sigma_h`` with ``sigma_h = sigma_1h * sqrt(h / 1h)``: the dead zone of the
  three classes UP (``r >= theta``), DOWN (``r <= -theta``) and FLAT (in between).
* climatology: the class counts of every 1h-stepped horizon window of the last 30 days, each
  classed with the sigma known at its own start (``ClassCounts`` of the pack, 1h and 4h).
* regime bucket v0: trend UP if ``z24 >= 1``, DOWN if ``z24 <= -1``, else RANGE; volatility HIGH if
  the volatility ratio is ``>= 1.3``, else NORMAL. ``z24`` is the 24h log return over
  ``sigma_1h * sqrt(24)``; the volatility ratio is the root mean square of the last 24 hourly
  returns over that of the last 168 (the pack field ``vol_ratio``).
* the pack's other code features: the 1h, 4h and 24h log returns and ATR14 (the mean of the last
  14 true ranges, price units).

LABELS, computed by code after the fact from closed 1m last-price bars:

* Direction (``direction_label``): ``r = ln(P_end / P_ref)``. ``P_ref`` is the OPEN of the first
  1m bar whose open time is at or after the answer's receipt (exchange clock: no credit for
  latency, no look-ahead); ``P_end`` is the CLOSE of the bar that ends at ``P_ref time + h``
  (mutation M49). The class uses the ``theta_h`` frozen in the pack, never one recomputed later.
  ``P_ref`` may be fixed once (``fix_reference``) and handed back: the frozen value is used, never
  re-read from the store (mutation M53).
* Barrier (``barrier_label``): walk 1m bars from ``P_ref``; the first touch of the stop or of
  TP1 decides; both in one bar is AMBIGUOUS, scored as STOP_FIRST and flagged; the end of
  ``max_hold`` is TIMEOUT; a LIMIT never touched within its fill window is NOT_FILLED; MFE and MAE
  are in R (``|fill - stop|``).
* Timing (P-LA3): a label is PENDING until the END of its window plus ``ai.label.embargo_s``
  (mutation M50) and is never partial. A record written after ``as_of + ai.label.max_record_lag_s``
  is EXCLUDED_LATE whatever the bars say (mutation M51). VOID: a missing 1m bar inside the window
  with a later bar present (a gap is never FLAT, mutation M52), a TradFi NO_TRADING or UNKNOWN
  session overlapping the window, or still unresolved ``ai.label.void_after_s`` after the window.

Arithmetic: ``Decimal`` in an explicit 40-digit context (``ln``, ``exp`` and ``sqrt`` of the
decimal module are correctly rounded and the same on every machine); no float, no ``math`` module
and no ``pow`` here (brain plan B3: those stay in brain_scoring and brain_calibration). Every
statistic leaves this module quantised to 1E-9 (brain plan section 6). Nothing here reads trade
PnL or a loss streak (M§26, AP-04).

Owner document: the brain plan of 2026-10-15, task B3 (targets and labels; the quant report,
    sections 4-5), C11 (the first 1m open at or after receipt), section 5.4 (``ai.label.*``) and
    section 6 (determinism, fail closed); master-prompt M§75 (no look-ahead); Phase 3 candles
    (``Candle``, MD-41: every minute has a bar).
Filled in: the early brain (brain plan task B3, 2026-10-15), Stage A.

Pure L0: no I/O, no clock, no randomness.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Context, Decimal, localcontext
from enum import StrEnum
from typing import Final

from trader_domain.brain_outputs import EntryKind, PlanSide
from trader_domain.brain_pack import (
    HORIZONS_S,
    STAT_QUANTUM,
    ClassCounts,
    OutcomeClass,
    PackSession,
    RegimeBucket,
    SymbolStats,
)
from trader_domain.candles import Candle, CandleKind, Timeframe

TARGET_VERSION: Final = 1
"""Brain plan B3: the target definition of this module. Any change of it is a new version."""

THETA_SIGMA_FACTOR: Final = Decimal("0.43")
"""Brain plan B3: ``theta_h = 0.43 * sigma_h`` (about a third per class under a normal law)."""
SIGMA_HALF_LIFE_BARS: Final = 24
"""Brain plan B3: the EWMA of the 1h log returns has a half-life of 24 bars."""
SIGMA_MIN_RETURNS: Final = 168
"""Brain plan B3: sigma_1h needs at least 168 closed 1h returns (one week)."""
CLIMATOLOGY_DAYS: Final = 30
"""Brain plan B3: climatology is the 30-day empirical class frequency."""
TREND_Z: Final = Decimal(1)
"""Brain plan B3, regime bucket v0: trend UP at ``z24 >= 1.0``, DOWN at ``z24 <= -1.0``."""
VOL_HIGH_RATIO: Final = Decimal("1.3")
"""Brain plan B3, regime bucket v0: volatility HIGH at a ratio of 1.3 or more."""
Z_BARS: Final = 24
"""Brain plan B3: z24 is the 24-hour log return in units of ``sigma_1h * sqrt(24)``."""
VOL_SHORT_BARS: Final = 24
VOL_LONG_BARS: Final = 168
"""Engineering choice recorded in the B3 handoff (the quant report was not in the repository):
the volatility ratio is the RMS of the last 24 hourly returns over the RMS of the last 168."""
ATR_BARS: Final = 14
"""Brain plan B2: ATR14 of the 1h bars."""
RET_4H_BARS: Final = 4
RET_24H_BARS: Final = 24
SECOND_MS: Final = 1_000
MINUTE_MS: Final = 60_000
HOUR_MS: Final = 3_600_000
DAY_MS: Final = 86_400_000
CLIMATOLOGY_HORIZONS_S: Final = (3_600, 14_400)
"""The horizons whose climatology the pack carries (``clim_1h``, ``clim_4h``). A 15m horizon
needs 15m bars and has no climatology in pack v1."""
MAX_HORIZON_HOURS: Final = max(CLIMATOLOGY_HORIZONS_S) // 3_600
TARGET_HISTORY_HOURS: Final = CLIMATOLOGY_DAYS * 24 + SIGMA_MIN_RETURNS + MAX_HORIZON_HOURS
"""The most hourly returns ``frozen_targets_of`` reads (892): 30 days of windows, each with its
own 168-return sigma, and the longest horizon. Older bars never change a target."""

DEFAULT_EMBARGO_S: Final = 120
MIN_EMBARGO_S: Final = 0
MAX_EMBARGO_S: Final = 900
"""Brain plan section 5.4: ``ai.label.embargo_s`` default 120, range 0..900."""
DEFAULT_VOID_AFTER_S: Final = 604_800
MIN_VOID_AFTER_S: Final = 86_400
MAX_VOID_AFTER_S: Final = 2_592_000
"""Brain plan section 5.4: ``ai.label.void_after_s`` default 604800, range 86400..2592000."""
DEFAULT_MAX_RECORD_LAG_S: Final = 360
MIN_MAX_RECORD_LAG_S: Final = 60
MAX_MAX_RECORD_LAG_S: Final = 1_200
"""Brain plan section 5.4: ``ai.label.max_record_lag_s`` default ``forecast_deadline_s + 60``
(300 + 60), range 60..1200."""
MAX_HOLD_S: Final = 86_400
"""Brain output schemas: a plan holds at most 1440 minutes."""
MAX_FILL_WINDOW_S: Final = 14_400
"""Brain output schemas: an entry order lives at most 240 minutes."""

_CTX: Final = Context(prec=40, rounding=ROUND_HALF_EVEN)
"""The context of every computation here: 40 digits, half to even."""
_HALF: Final = Decimal("0.5")
_NO_TRADE_SESSIONS: Final = frozenset({PackSession.NO_TRADING, PackSession.UNKNOWN})


class LabelStatus(StrEnum):
    """Where a label stands. Only RESOLVED is ever scored."""

    PENDING = "PENDING"
    RESOLVED = "RESOLVED"
    VOID = "VOID"
    EXCLUDED_LATE = "EXCLUDED_LATE"


class VoidReason(StrEnum):
    """Why a label is VOID."""

    GAP = "GAP"
    SESSION_CLOSED = "SESSION_CLOSED"
    UNRESOLVED = "UNRESOLVED"


class BarrierOutcome(StrEnum):
    """What a plan's barriers gave (brain plan B3)."""

    TP_FIRST = "TP_FIRST"
    STOP_FIRST = "STOP_FIRST"
    AMBIGUOUS = "AMBIGUOUS"
    TIMEOUT = "TIMEOUT"
    NOT_FILLED = "NOT_FILLED"


# --- small helpers --------------------------------------------------------------------------------


def _quantised(value: Decimal) -> Decimal:
    """``value`` at 1E-9, half to even (brain plan section 6)."""
    return value.quantize(STAT_QUANTUM, rounding=ROUND_HALF_EVEN, context=_CTX)


def _whole(value: object, low: int, high: int, name: str) -> int:
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{name} must be an integer in {low}..{high}")
    return value


def _positive_decimal(value: object, name: str) -> Decimal:
    if not isinstance(value, Decimal) or not value.is_finite() or value <= 0:
        raise ValueError(f"{name} must be a finite Decimal above zero")
    return value


def log_return(p_end: Decimal, p_ref: Decimal) -> Decimal:
    """``ln(p_end / p_ref)`` at 1E-9 (both prices above zero).

    Raises:
        ValueError: a price is not a finite Decimal above zero.
    """
    end = _positive_decimal(p_end, "p_end")
    ref = _positive_decimal(p_ref, "p_ref")
    with localcontext(_CTX):
        return _quantised((end / ref).ln())


def outcome_class(r: Decimal, theta: Decimal) -> OutcomeClass:
    """UP if ``r >= theta``, DOWN if ``r <= -theta``, else FLAT (``theta`` above zero).

    Raises:
        ValueError: ``theta`` is not above zero or ``r`` is not a finite Decimal.
    """
    width = _positive_decimal(theta, "theta")
    if not isinstance(r, Decimal) or not r.is_finite():
        raise ValueError("r must be a finite Decimal")
    if r >= width:
        return OutcomeClass.UP
    if r <= -width:
        return OutcomeClass.DOWN
    return OutcomeClass.FLAT


def sigma_of_horizon(sigma_1h: Decimal, horizon_s: int) -> Decimal:
    """``sigma_h = sigma_1h * sqrt(h / 1h)`` at 1E-9.

    Raises:
        ValueError: ``sigma_1h`` is not above zero or ``horizon_s`` is not a brain horizon.
    """
    sigma = _positive_decimal(sigma_1h, "sigma_1h")
    if horizon_s not in HORIZONS_S:
        raise ValueError(f"horizon_s is one of {HORIZONS_S}")
    with localcontext(_CTX):
        return _quantised(sigma * (Decimal(horizon_s) / Decimal(HOUR_MS // SECOND_MS)).sqrt())


def theta_of(sigma_1h: Decimal, horizon_s: int) -> Decimal:
    """``theta_h = 0.43 * sigma_h`` at 1E-9 (brain plan B3).

    Raises:
        ValueError: as ``sigma_of_horizon``.
    """
    sigma = _positive_decimal(sigma_1h, "sigma_1h")
    if horizon_s not in HORIZONS_S:
        raise ValueError(f"horizon_s is one of {HORIZONS_S}")
    with localcontext(_CTX):
        scale = (Decimal(horizon_s) / Decimal(HOUR_MS // SECOND_MS)).sqrt()
        return _quantised(THETA_SIGMA_FACTOR * sigma * scale)


def regime_of(z24: Decimal, vol_ratio: Decimal) -> RegimeBucket:
    """Regime bucket v0: trend by ``z24`` (+-1.0) times volatility by the ratio (1.3)."""
    if z24 >= TREND_Z:
        trend = "UP"
    elif z24 <= -TREND_Z:
        trend = "DOWN"
    else:
        trend = "RANGE"
    volatility = "HIGH" if vol_ratio >= VOL_HIGH_RATIO else "NORMAL"
    return RegimeBucket(f"{trend}_{volatility}")


# --- targets from closed 1h bars --------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class FrozenTargets:
    """The statistics of one symbol frozen into the pack, and its regime bucket."""

    stats: SymbolStats
    regime: RegimeBucket


def _closed_run(bars_1h: Sequence[Candle], as_of_exch_ms: int) -> list[Candle] | None:
    """The trailing run of consecutive CLOSED 1h bars ending at the newest hour before as_of.

    None when the newest bar closed by ``as_of`` is missing (stale data).
    """
    previous = -1
    kept: list[Candle] = []
    for bar in bars_1h:
        if not isinstance(bar, Candle) or bar.timeframe is not Timeframe.H1:
            raise ValueError("targets are computed from 1h candles")
        if bar.kind is not CandleKind.TRADE:
            raise ValueError("targets are computed from last-price (TRADE) candles")
        if bar.open_time_ms <= previous:
            raise ValueError("the candles are not in strictly ascending open time")
        previous = bar.open_time_ms
        if bar.closed and bar.open_time_ms + HOUR_MS <= as_of_exch_ms:
            kept.append(bar)
    newest = (as_of_exch_ms - HOUR_MS) - (as_of_exch_ms - HOUR_MS) % HOUR_MS
    if not kept or kept[-1].open_time_ms != newest:
        return None
    start = len(kept) - 1
    while start > 0 and kept[start - 1].open_time_ms == kept[start].open_time_ms - HOUR_MS:
        start -= 1
    run = kept[start:]
    return run[-(TARGET_HISTORY_HOURS + 1) :]


def _lambda() -> Decimal:
    """``2 ** (-1 / 24)`` as ``exp(-ln 2 / 24)`` in the module context."""
    with localcontext(_CTX):
        return (-(Decimal(2).ln()) / Decimal(SIGMA_HALF_LIFE_BARS)).exp()


def _sigma_path(returns: Sequence[Decimal]) -> list[Decimal | None]:
    """The EWMA sigma after each return, None until ``SIGMA_MIN_RETURNS`` returns were seen."""
    decay = _lambda()
    weighted = Decimal(0)
    weight = Decimal(0)
    path: list[Decimal | None] = []
    with localcontext(_CTX):
        for count, value in enumerate(returns, start=1):
            weighted = decay * weighted + value * value
            weight = decay * weight + 1
            path.append((weighted / weight).sqrt() if count >= SIGMA_MIN_RETURNS else None)
    return path


def _rms(values: Sequence[Decimal]) -> Decimal:
    with localcontext(_CTX):
        return (sum((value * value for value in values), Decimal(0)) / len(values)).sqrt()


def _climatology(
    returns: Sequence[Decimal],
    sigmas: Sequence[Decimal | None],
    close_ms: Sequence[int],
    as_of_exch_ms: int,
    horizon_s: int,
) -> ClassCounts | None:
    """Class counts of every 1h-stepped window of the last 30 days (None if there is none).

    ``returns[i]`` is the log return of the bar that closes at ``close_ms[i]``; a window starts
    at a close time ``close_ms[s]`` and holds the next ``h / 1h`` returns.
    """
    steps = horizon_s // (HOUR_MS // SECOND_MS)
    earliest = as_of_exch_ms - CLIMATOLOGY_DAYS * DAY_MS
    counts = {OutcomeClass.UP: 0, OutcomeClass.FLAT: 0, OutcomeClass.DOWN: 0}
    with localcontext(_CTX):
        scale = Decimal(steps).sqrt()
        for start in range(len(returns) - steps):
            sigma = sigmas[start]
            if sigma is None or sigma == 0 or close_ms[start] < earliest:
                continue
            theta = THETA_SIGMA_FACTOR * sigma * scale
            window = sum(returns[start + 1 : start + 1 + steps], Decimal(0))
            counts[outcome_class(window, theta)] += 1
    if sum(counts.values()) == 0:
        return None
    return ClassCounts(
        up=counts[OutcomeClass.UP], flat=counts[OutcomeClass.FLAT], down=counts[OutcomeClass.DOWN]
    )


def _true_range_mean(run: Sequence[Candle]) -> Decimal:
    ranges: list[Decimal] = []
    for before, bar in zip(run[-(ATR_BARS + 1) : -1], run[-ATR_BARS:], strict=True):
        ranges.append(
            max(bar.high - bar.low, abs(bar.high - before.close), abs(bar.low - before.close))
        )
    with localcontext(_CTX):
        return sum(ranges, Decimal(0)) / ATR_BARS


def frozen_targets_of(bars_1h: Sequence[Candle], as_of_exch_ms: int) -> FrozenTargets | None:
    """The pack statistics and regime of one symbol at ``as_of_exch_ms``, or None.

    Only 1h ``TRADE`` candles that are closed by ``as_of_exch_ms`` are read, from the trailing
    run of consecutive ones (at most ``TARGET_HISTORY_HOURS`` returns). None (INSUFFICIENT_DATA)
    when the newest closed hour is missing, fewer than 168 returns exist, the volatility is zero,
    or no climatology window fits.

    Raises:
        ValueError: a bar is not a 1h ``TRADE`` candle, or the open times are not strictly
            ascending.
    """
    as_of = _whole(as_of_exch_ms, 0, 2**63 - 1, "as_of_exch_ms")
    run = _closed_run(bars_1h, as_of)
    if run is None or len(run) < SIGMA_MIN_RETURNS + 1:
        return None
    closes = [bar.close for bar in run]
    if any(close <= 0 for close in closes):
        return None
    with localcontext(_CTX):
        returns = [(after / before).ln() for before, after in zip(closes, closes[1:], strict=False)]
    sigmas = _sigma_path(returns)
    sigma = sigmas[-1]
    long_rms = _rms(returns[-VOL_LONG_BARS:])
    if sigma is None or _quantised(sigma) == 0 or long_rms == 0:
        return None
    close_ms = [bar.open_time_ms + HOUR_MS for bar in run[1:]]
    clim_1h = _climatology(returns, sigmas, close_ms, as_of, CLIMATOLOGY_HORIZONS_S[0])
    clim_4h = _climatology(returns, sigmas, close_ms, as_of, CLIMATOLOGY_HORIZONS_S[1])
    if clim_1h is None or clim_4h is None:
        return None
    with localcontext(_CTX):
        ret_24h = sum(returns[-RET_24H_BARS:], Decimal(0))
        z24 = ret_24h / (sigma * Decimal(Z_BARS).sqrt())
        vol_ratio = _rms(returns[-VOL_SHORT_BARS:]) / long_rms
        stats = SymbolStats(
            ret_1h=_quantised(returns[-1]),
            ret_4h=_quantised(sum(returns[-RET_4H_BARS:], Decimal(0))),
            ret_24h=_quantised(ret_24h),
            atr14_1h=_quantised(_true_range_mean(run)),
            sigma_1h=_quantised(sigma),
            z24=_quantised(z24),
            vol_ratio=_quantised(vol_ratio),
            theta_1h=theta_of(_quantised(sigma), CLIMATOLOGY_HORIZONS_S[0]),
            theta_4h=theta_of(_quantised(sigma), CLIMATOLOGY_HORIZONS_S[1]),
            clim_1h=clim_1h,
            clim_4h=clim_4h,
        )
    return FrozenTargets(stats=stats, regime=regime_of(stats.z24, stats.vol_ratio))


# --- label timing and inputs ------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class LabelPolicy:
    """The ``ai.label.*`` settings (brain plan section 5.4), in seconds.

    Raises:
        ValueError: a value is out of its range.
    """

    embargo_s: int = DEFAULT_EMBARGO_S
    void_after_s: int = DEFAULT_VOID_AFTER_S
    max_record_lag_s: int = DEFAULT_MAX_RECORD_LAG_S

    def __post_init__(self) -> None:
        _whole(self.embargo_s, MIN_EMBARGO_S, MAX_EMBARGO_S, "embargo_s")
        _whole(self.void_after_s, MIN_VOID_AFTER_S, MAX_VOID_AFTER_S, "void_after_s")
        _whole(
            self.max_record_lag_s, MIN_MAX_RECORD_LAG_S, MAX_MAX_RECORD_LAG_S, "max_record_lag_s"
        )


DEFAULT_LABEL_POLICY: Final = LabelPolicy()


@dataclass(frozen=True, slots=True)
class SessionSpan:
    """A TradFi session span ``[start_ms, end_ms)`` of the label's symbol (exchange time)."""

    start_ms: int
    end_ms: int
    session: PackSession

    def __post_init__(self) -> None:
        _whole(self.start_ms, 0, 2**63 - 1, "start_ms")
        _whole(self.end_ms, self.start_ms + 1, 2**63 - 1, "end_ms")
        if not isinstance(self.session, PackSession):
            raise TypeError("session must be a PackSession")


@dataclass(frozen=True, slots=True)
class LabelReference:
    """``P_ref`` fixed once: the open of the reference bar (``fix_reference``)."""

    ref_open_ms: int
    p_ref: Decimal

    def __post_init__(self) -> None:
        _whole(self.ref_open_ms, 0, 2**63 - 1, "ref_open_ms")
        if self.ref_open_ms % MINUTE_MS:
            raise ValueError("ref_open_ms is on a minute boundary")
        _positive_decimal(self.p_ref, "p_ref")


def reference_open_ms(receipt_ms: int) -> int:
    """The open time of the first 1m bar at or after ``receipt_ms`` (brain plan C11)."""
    receipt = _whole(receipt_ms, 0, 2**63 - 1, "receipt_ms")
    remainder = receipt % MINUTE_MS
    return receipt if remainder == 0 else receipt - remainder + MINUTE_MS


def _minute_bars(bars_1m: Sequence[Candle], now_ms: int) -> dict[int, Candle]:
    """The CLOSED 1m ``TRADE`` bars by open time (a forming bar is never read, mutation M48)."""
    by_open: dict[int, Candle] = {}
    previous = -1
    for bar in bars_1m:
        if not isinstance(bar, Candle) or bar.timeframe is not Timeframe.M1:
            raise ValueError("labels are computed from 1m candles")
        if bar.kind is not CandleKind.TRADE:
            raise ValueError("labels are computed from last-price (TRADE) candles")
        if bar.open_time_ms <= previous:
            raise ValueError("the candles are not in strictly ascending open time")
        previous = bar.open_time_ms
        if bar.closed and bar.open_time_ms + MINUTE_MS <= now_ms:
            by_open[bar.open_time_ms] = bar
    return by_open


def fix_reference(bars_1m: Sequence[Candle], receipt_ms: int, now_ms: int) -> LabelReference | None:
    """``P_ref`` of an answer received at ``receipt_ms``, once its reference bar has closed.

    Raises:
        ValueError: as ``direction_label`` for the bars.
    """
    ref_open = reference_open_ms(receipt_ms)
    bar = _minute_bars(bars_1m, _whole(now_ms, 0, 2**63 - 1, "now_ms")).get(ref_open)
    return None if bar is None else LabelReference(ref_open_ms=ref_open, p_ref=bar.open)


def _session_closed(sessions: Sequence[SessionSpan], start_ms: int, end_ms: int) -> bool:
    """True when a NO_TRADING or UNKNOWN span overlaps ``[start_ms, end_ms)``."""
    for span in sessions:
        if not isinstance(span, SessionSpan):
            raise TypeError("sessions must be SessionSpan values")
        if span.session in _NO_TRADE_SESSIONS and span.start_ms < end_ms and start_ms < span.end_ms:
            return True
    return False


def _missing_status(
    by_open: Mapping[int, Candle], missing_ms: int, unresolved_after_ms: int, now_ms: int
) -> tuple[LabelStatus, VoidReason | None]:
    """A bar at ``missing_ms`` is missing: a GAP when a later bar exists, else PENDING or VOID."""
    if any(open_ms > missing_ms for open_ms in by_open):
        return LabelStatus.VOID, VoidReason.GAP
    if now_ms >= unresolved_after_ms:
        return LabelStatus.VOID, VoidReason.UNRESOLVED
    return LabelStatus.PENDING, None


def _check_record(as_of_ms: int, receipt_ms: int, recorded_ms: int) -> None:
    _whole(as_of_ms, 0, 2**63 - 1, "as_of_ms")
    _whole(receipt_ms, as_of_ms, 2**63 - 1, "receipt_ms (at or after as_of_ms)")
    _whole(recorded_ms, as_of_ms, 2**63 - 1, "recorded_ms (at or after as_of_ms)")


def _is_late(as_of_ms: int, recorded_ms: int, policy: LabelPolicy) -> bool:
    return recorded_ms > as_of_ms + policy.max_record_lag_s * SECOND_MS


def _reference_price(
    reference: LabelReference | None, ref_open: int, ref_bar: Candle
) -> Decimal:
    """The frozen ``P_ref`` if one was fixed (never re-read, M53), else the bar's open."""
    if reference is None:
        return ref_bar.open
    if reference.ref_open_ms != ref_open:
        raise ValueError("the reference does not belong to this answer's receipt time")
    return reference.p_ref


