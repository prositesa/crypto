"""M2-36/37 structure records and B8-R05 causal context, pure L0 DATA.

No detector, score, sizing, trade permission or filter is supplied here. Pattern names use
``[A-Z][A-Z0-9]*(_[A-Z0-9]+)*``; the detector registry belongs to the Lab. A record's ``complete``
flag means only that its state is COMPLETE and its closed breakout bar crossed its level.

Readings pinned where the cards leave a choice:
* TOP reverses an up trend (down breakout), BOTTOM a down trend (up breakout). The prior origin
  is the immediately preceding opposite pivot supplied by the detector, in the same run.
  Net move is first pivot minus origin for TOP, its negative for BOTTOM. The price test is
  >= 3 times the supplied pre-breakout ATR; the alternative is the next higher rung's state.
* Width is elapsed bars between the first and last pivots, height is their max minus min,
  Height% is 100 times height / breakout level. The full retracement target is the origin price.
* YearPos uses the 365 closed daily bars before the breakout's UTC day; equality at 1/3 enters
  MIDDLE and at 2/3 HIGH. No annual high-low range gives UNKNOWN, not an imputed middle.
* Volume thirds split a run of n >= 3 bars at n//3 and 2*n//3, in time order. U is checked
  before DOME (both can hold for an all-zero series). ExtremeVol needs all five closed bars.
* An opposing pivot for an up breakout is a HIGH strictly above its close, for a down breakout
  a LOW strictly below it. It must be confirmed by the breakout and within 365 elapsed bars.
  NearOpp uses the close as the percent denominator; both thresholds are strict.

Every reference scale precedes the breakout: the detector supplies its ATR and the function
uses the prior 30 volumes, prior daily ranges and prior BTC SMA200. It clips future rows before
checking hygiene. A gap, forming bar or mixed series in a consumed window yields UNKNOWN.
Short clean annual/BTC histories are SHORT_HISTORY/INSUFFICIENT, never filled in. Arithmetic
uses Fraction; no Decimal context can round a ratio or raise Inexact. Prices keep Candle's
40-digit/+-30 bounds; ATR uses the existing Wilder 34-digit reading range (Etiny through a
Candle-derived maximum adjusted exponent of 31). No new duration control is introduced.

Excluded: training-fold TALL/NARROW, T016 regime recomputation, peer-breakout baskets, momentum
controls and promotion/filter trials (Lab/OP9). This leaf consumes numbers, never chart pixels
(M4-064). Authority: .cache/p10-design/PLAN.md OP7-C/r5d; BATCH-4 M2-36/37/55 and BATCH-8 B8-R05.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Context, Decimal
from enum import StrEnum
from fractions import Fraction
from itertools import pairwise
from typing import Final

from trader_domain.candles import Candle, CandleKind, Timeframe
from trader_domain.exchange_models import DECIMAL_MAX_DIGITS, DECIMAL_MAX_EXPONENT
from trader_domain.market_models import MAX_INT64
from trader_domain.swing_pivots import (
    PivotType,
    SwingDegree,
    SwingPivot,
    TrendState,
    trend_state,
)

FORMULA_TAG: Final = "pattern_context.1"
YEAR_BARS: Final = 365
BTC_BARS: Final = 200
VOLUME_BARS: Final = 30
EXTREME_RADIUS: Final = 2
VOLUME_FACTOR: Final = Fraction(11, 10)
PRIOR_ATR: Final = 3
NEAR_PERCENT: Final = 5
NEAR_ATR: Final = 2
_DAY: Final = Timeframe.D1.milliseconds
_ATR_DIGITS: Final = 34  # Wilder's existing published precision, risk_stats/swing_pivots.
_ATR_FLOOR: Final = Context(prec=_ATR_DIGITS).Etiny()
_OLS_MIN: Final = 2
_THIRDS: Final = 3
_EXTREME_COUNT: Final = 2 * EXTREME_RADIUS + 1


class PatternState(StrEnum):
    FORMING = "FORMING"
    COMPLETE = "COMPLETE"
    FAILED = "FAILED"
    STALE = "STALE"


class PatternSide(StrEnum):
    TOP = "TOP"
    BOTTOM = "BOTTOM"


class ContextState(StrEnum):
    OK = "OK"
    UNKNOWN = "UNKNOWN"


class YearBand(StrEnum):
    LOW = "LOW"
    MIDDLE = "MIDDLE"
    HIGH = "HIGH"
    SHORT_HISTORY = "SHORT_HISTORY"
    UNKNOWN = "UNKNOWN"


class VolumeShape(StrEnum):
    U = "U"
    DOME = "DOME"
    NEITHER = "NEITHER"


class VolumeFlag(StrEnum):
    HEAVY = "HEAVY"
    RISING = "RISING"
    FALLING = "FALLING"
    U = "U"
    DOME = "DOME"


class MarketProxy(StrEnum):
    BULL = "BULL"
    BEAR = "BEAR"
    INSUFFICIENT = "INSUFFICIENT"


def _price(value: object, name: str) -> Decimal:
    if not (
        isinstance(value, Decimal)
        and value.is_finite()
        and value > 0
        and len(value.as_tuple().digits) <= DECIMAL_MAX_DIGITS
        and abs(value.adjusted()) <= DECIMAL_MAX_EXPONENT
    ):
        raise ValueError(f"{name} needs a positive Decimal within the Candle bounds")
    return value


def _moment(value: object, name: str, frame: Timeframe) -> int:
    if type(value) is not int or not 0 <= value <= MAX_INT64 or value % frame.milliseconds:
        raise ValueError(f"{name} needs a non-negative bucket-aligned int")
    return value


def _run(pivot: SwingPivot) -> tuple[object, ...]:
    return (pivot.spec, pivot.symbol, pivot.timeframe, pivot.kind, pivot.run_open_ms)


@dataclass(frozen=True, slots=True, kw_only=True)
class PatternRecord:
    """A detector's immutable numerical structure, not authorization to trade.

    ``breakout_bar`` is the candidate bar for FORMING and the observed breakout for COMPLETE.
    ``as_of_open_ms`` is the closed-bar coordinate of this snapshot. ``atr`` is supplied DATA
    from before the breakout, never recomputed with the breakout bar by this leaf. Detector
    provenance/precedence is supplied by its caller; no second pivot detector is hidden here.
    """

    pattern_type: str
    symbol: str
    timeframe: Timeframe
    degree: SwingDegree
    state: PatternState
    side: PatternSide
    pivots: tuple[SwingPivot, ...]
    trend_origin: SwingPivot
    breakout_level: Decimal
    invalidation_level: Decimal
    min_target: Decimal
    max_target: Decimal
    breakout_bar: Candle
    atr: Decimal
    as_of_open_ms: int
    volume_flags: tuple[VolumeFlag, ...] = ()

    def __post_init__(self) -> None:
        self._validate_identity()
        self._validate_pivots()
        self._validate_levels()

    def _validate_identity(self) -> None:
        name: object = self.pattern_type
        if not isinstance(name, str) or not name or not name.isascii():
            raise ValueError("pattern_type needs the uppercase pattern grammar")
        parts = name.split("_")
        if not (
            "A" <= name[0] <= "Z"
            and all(
                part and all("A" <= c <= "Z" or "0" <= c <= "9" for c in part) for part in parts
            )
        ):
            raise ValueError("pattern_type needs the uppercase pattern grammar")
        enum_fields: tuple[tuple[object, type], ...] = (
            (self.timeframe, Timeframe),
            (self.degree, SwingDegree),
            (self.state, PatternState),
            (self.side, PatternSide),
        )
        if any(not isinstance(value, kind) for value, kind in enum_fields):
            raise TypeError("timeframe, degree, state and side need their closed enums")
        moment = _moment(self.as_of_open_ms, "as_of_open_ms", self.timeframe)
        bar: object = self.breakout_bar
        if not isinstance(bar, Candle):
            raise TypeError("breakout_bar needs a Candle")
        if not (
            bar.closed
            and bar.kind is CandleKind.TRADE
            and bar.low > 0
            and bar.symbol == self.symbol
            and bar.timeframe is self.timeframe
            and bar.open_time_ms <= moment
        ):
            raise ValueError("breakout_bar needs the closed positive TRADE series by as_of")
        atr: object = self.atr
        if not (
            isinstance(atr, Decimal)
            and atr.is_finite()
            and atr > 0
            and len(atr.as_tuple().digits) <= _ATR_DIGITS
            and _ATR_FLOOR <= atr.adjusted() <= DECIMAL_MAX_EXPONENT + 1
        ):
            raise ValueError("atr needs a positive bounded Wilder reading")
        flags: object = self.volume_flags
        if (
            not isinstance(flags, tuple)
            or any(not isinstance(flag, VolumeFlag) for flag in self.volume_flags)
            or len(set(self.volume_flags)) != len(self.volume_flags)
        ):
            raise ValueError("volume_flags need distinct closed VolumeFlag values in a tuple")

    def _validate_pivots(self) -> None:
        bar = self.breakout_bar
        rows: object = self.pivots
        if (
            not isinstance(rows, tuple)
            or not self.pivots
            or not all(isinstance(pivot, SwingPivot) for pivot in self.pivots)
        ):
            raise ValueError("pivots need a non-empty immutable tuple of SwingPivot")
        first = self.pivots[0]
        if any(
            _run(pivot) != _run(first)
            or pivot.symbol != self.symbol
            or pivot.timeframe is not self.timeframe
            or pivot.kind is not CandleKind.TRADE
            or pivot.price <= 0
            or pivot.confirm_open_ms > bar.open_time_ms
            for pivot in self.pivots
        ) or (first.spec.degree is not None and first.spec.degree is not self.degree):
            raise ValueError("pivots need one matching run, degree and series known by breakout")
        if any(
            left.pivot_open_ms >= right.pivot_open_ms
            or left.confirm_open_ms > right.confirm_open_ms
            for left, right in pairwise(self.pivots)
        ):
            raise ValueError("pivots need strictly ordered bars and non-decreasing confirmations")
        origin: object = self.trend_origin
        expected = PivotType.HIGH if self.side is PatternSide.TOP else PivotType.LOW
        if not (
            isinstance(origin, SwingPivot)
            and _run(origin) == _run(first)
            and origin.pivot_open_ms < first.pivot_open_ms
            and origin.confirm_open_ms <= first.confirm_open_ms
            and first.pivot_type is expected
            and origin.pivot_type is not expected
        ):
            raise ValueError("trend_origin needs the preceding opposite pivot of the same run")

    def _validate_levels(self) -> None:
        for field in ("breakout_level", "invalidation_level", "min_target", "max_target"):
            _price(getattr(self, field), field)
        if self.max_target != self.trend_origin.price:
            raise ValueError("max_target needs the full retracement to trend_origin.price")
        if self.side is PatternSide.TOP:
            levels_ok = (
                self.max_target <= self.min_target < self.breakout_level <= self.invalidation_level
            )
            crossed = self.breakout_bar.close < self.breakout_level
        else:
            levels_ok = (
                self.invalidation_level <= self.breakout_level < self.min_target <= self.max_target
            )
            crossed = self.breakout_bar.close > self.breakout_level
        if not levels_ok:
            raise ValueError("targets and invalidation need the direction of the pattern side")
        if self.state is PatternState.COMPLETE and not crossed:
            raise ValueError("COMPLETE needs a strict close beyond the breakout level")

    @property
    def complete(self) -> bool:
        """A state flag only; it grants no entry authority."""
        return self.state is PatternState.COMPLETE


@dataclass(frozen=True, slots=True, kw_only=True)
class PatternSize:
    height_pct: Fraction
    height_atr: Fraction
    width_bars: int


def pattern_size(pattern: PatternRecord) -> PatternSize:
    height = max(Fraction(p.price) for p in pattern.pivots) - min(
        Fraction(p.price) for p in pattern.pivots
    )
    return PatternSize(
        height_pct=100 * height / Fraction(pattern.breakout_level),
        height_atr=height / Fraction(pattern.atr),
        width_bars=(pattern.pivots[-1].pivot_open_ms - pattern.pivots[0].pivot_open_ms)
        // pattern.timeframe.milliseconds,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class PriorTrend:
    net_move: Fraction
    price_passed: bool
    higher_state: TrendState
    passed: bool


def prior_trend(pattern: PatternRecord, *, higher_pivots: Sequence[SwingPivot] = ()) -> PriorTrend:
    """M2-37's >= 3 ATR alternative to the next higher rung's directional state.

    BASE (k=2) and MINOR (k=1.5) both have INTERMEDIATE (k=3) next; INTERMEDIATE has MAJOR.
    MAJOR has no higher rung and UNKNOWN contributes no passing alternative.
    """
    delta = Fraction(pattern.pivots[0].price) - Fraction(pattern.trend_origin.price)
    net = delta if pattern.side is PatternSide.TOP else -delta
    by_price = net >= PRIOR_ATR * Fraction(pattern.atr)
    next_degree = (
        SwingDegree.MAJOR
        if pattern.degree is SwingDegree.INTERMEDIATE
        else None
        if pattern.degree is SwingDegree.MAJOR
        else SwingDegree.INTERMEDIATE
    )
    state = TrendState.UNKNOWN
    if higher_pivots:
        first = higher_pivots[0]
        if (
            next_degree is None
            or first.spec.degree is not next_degree
            or any(
                p.symbol != pattern.symbol
                or p.timeframe is not pattern.timeframe
                or p.kind is not CandleKind.TRADE
                for p in higher_pivots
            )
        ):
            raise ValueError("higher_pivots need the next degree of the pattern's series")
        state = trend_state(
            higher_pivots, first.spec, as_of_open_ms=pattern.breakout_bar.open_time_ms
        ).state
    directional = TrendState.UP if pattern.side is PatternSide.TOP else TrendState.DOWN
    return PriorTrend(
        net_move=net,
        price_passed=by_price,
        higher_state=state,
        passed=by_price or state is directional,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class PatternContext:
    state: ContextState
    year_pos: Fraction | None = None
    year_band: YearBand = YearBand.UNKNOWN
    height_pct: Fraction | None = None
    height_atr: Fraction | None = None
    width_bars: int | None = None
    volume_trend: int | None = None
    volume_shape: VolumeShape | None = None
    breakout_heavy: bool | None = None
    extreme_volume: tuple[tuple[int, Fraction | None], ...] = ()
    taker_share: Fraction | None = None
    proxy: MarketProxy = MarketProxy.INSUFFICIENT
    with_trend: bool | None = None
    near_pct: Fraction | None = None
    near_atr: Fraction | None = None
    near: bool | None = None
    apex_fraction: Fraction | None = None
    volume_flags: tuple[VolumeFlag, ...] = ()


def _clean(rows: Sequence[Candle], symbol: str, frame: Timeframe) -> bool:
    return all(
        row.closed
        and row.kind is CandleKind.TRADE
        and row.low > 0
        and row.symbol == symbol
        and row.timeframe is frame
        for row in rows
    ) and all(
        right.open_time_ms == left.open_time_ms + frame.milliseconds
        for left, right in pairwise(rows)
    )


def _mean(rows: Sequence[Candle]) -> Fraction:
    return sum((Fraction(row.volume) for row in rows), Fraction()) / len(rows)


def _volumes(rows: Sequence[Candle]) -> tuple[int | None, VolumeShape | None]:
    n = len(rows)
    values = [Fraction(row.volume) for row in rows]
    slope = n * sum((index * value for index, value in enumerate(values)), Fraction()) - (
        sum(values, Fraction()) * n * (n - 1) / 2
    )
    trend = (slope > 0) - (slope < 0) if n >= _OLS_MIN else None
    shape = None
    if n >= _THIRDS:
        one, two = n // 3, 2 * n // 3
        left, middle, right = _mean(rows[:one]), _mean(rows[one:two]), _mean(rows[two:])
        if left >= VOLUME_FACTOR * middle and right >= VOLUME_FACTOR * middle:
            shape = VolumeShape.U
        elif middle >= VOLUME_FACTOR * max(left, right):
            shape = VolumeShape.DOME
        else:
            shape = VolumeShape.NEITHER
    return trend, shape


def _daily(rows: Sequence[Candle], symbol: str, day: int, limit: int) -> tuple[list[Candle], bool]:
    prefix = [row for row in rows if row.open_time_ms + _DAY <= day][-limit:]
    return prefix, _clean(prefix, symbol, Timeframe.D1) and (
        not prefix or prefix[-1].open_time_ms + _DAY == day
    )


def _year(rows: Sequence[Candle], close: Decimal) -> tuple[Fraction | None, YearBand]:
    if len(rows) < YEAR_BARS:
        return None, YearBand.SHORT_HISTORY
    low = min(Fraction(row.low) for row in rows)
    high = max(Fraction(row.high) for row in rows)
    if high == low:
        return None, YearBand.UNKNOWN
    position = (Fraction(close) - low) / (high - low)
    band = (
        YearBand.HIGH
        if position >= Fraction(2, 3)
        else (YearBand.MIDDLE if position >= Fraction(1, 3) else YearBand.LOW)
    )
    return position, band


def _nearest(
    pattern: PatternRecord, pivots: Sequence[SwingPivot]
) -> tuple[Fraction | None, Fraction | None, bool | None, bool]:
    bo = pattern.breakout_bar
    candidates: list[Fraction] = []
    for pivot in pivots:
        if (
            pivot.confirm_open_ms > bo.open_time_ms
            or pivot.pivot_open_ms < bo.open_time_ms - YEAR_BARS * pattern.timeframe.milliseconds
        ):
            continue
        if (
            pivot.symbol != pattern.symbol
            or pivot.timeframe is not pattern.timeframe
            or pivot.kind is not CandleKind.TRADE
        ):
            return None, None, None, False
        distance = Fraction(pivot.price) - Fraction(bo.close)
        expected = PivotType.HIGH if pattern.side is PatternSide.BOTTOM else PivotType.LOW
        beyond = distance > 0 if pattern.side is PatternSide.BOTTOM else distance < 0
        if pivot.pivot_type is expected and beyond:
            candidates.append(abs(distance))
    if not candidates:
        return None, None, None, True
    distance = min(candidates)
    percent = 100 * distance / Fraction(bo.close)
    atr = distance / Fraction(pattern.atr)
    return percent, atr, percent < NEAR_PERCENT or atr < NEAR_ATR, True


def pattern_context(
    pattern: PatternRecord,
    bars: Sequence[Candle],
    *,
    daily_bars: Sequence[Candle] = (),
    btc_daily_bars: Sequence[Candle] = (),
    opposing_pivots: Sequence[SwingPivot] = (),
    apex_open_ms: int | None = None,
) -> PatternContext:
    """B8-R05 features at the breakout close; future data cannot change this result."""
    bo = pattern.breakout_bar
    frame = pattern.timeframe.milliseconds
    start = pattern.pivots[0].pivot_open_ms
    lower = min(start - EXTREME_RADIUS * frame, bo.open_time_ms - VOLUME_BARS * frame)
    rows = [row for row in bars if lower <= row.open_time_ms <= bo.open_time_ms]
    day = bo.open_time_ms // _DAY * _DAY
    daily, daily_ok = _daily(daily_bars, pattern.symbol, day, YEAR_BARS)
    btc, btc_ok = _daily(btc_daily_bars, "BTCUSDT", day, BTC_BARS)
    if not (
        rows
        and rows[0].open_time_ms <= start
        and rows[-1] == bo
        and _clean(rows, pattern.symbol, pattern.timeframe)
        and daily_ok
        and btc_ok
    ):
        return PatternContext(state=ContextState.UNKNOWN)
    size = pattern_size(pattern)
    run = [row for row in rows if start <= row.open_time_ms <= pattern.pivots[-1].pivot_open_ms]
    trend, shape = _volumes(run)
    before = [row for row in rows if row.open_time_ms < bo.open_time_ms][-VOLUME_BARS:]
    heavy = Fraction(bo.volume) > _mean(before) if len(before) == VOLUME_BARS else None
    year_pos, band = _year(daily, bo.close)
    proxy = MarketProxy.INSUFFICIENT
    with_trend = None
    if len(btc) == BTC_BARS:
        average = sum((Fraction(row.close) for row in btc), Fraction()) / BTC_BARS
        proxy = MarketProxy.BULL if Fraction(btc[-1].close) > average else MarketProxy.BEAR
        with_trend = (pattern.side is PatternSide.BOTTOM) == (proxy is MarketProxy.BULL)
    by_open = {row.open_time_ms: row for row in rows}
    extremes: list[tuple[int, Fraction | None]] = []
    for pivot in pattern.pivots:
        window = [
            by_open.get(pivot.pivot_open_ms + offset * frame)
            for offset in range(-EXTREME_RADIUS, EXTREME_RADIUS + 1)
        ]
        complete = [row for row in window if row is not None]
        extremes.append(
            (pivot.pivot_open_ms, _mean(complete) if len(complete) == _EXTREME_COUNT else None)
        )
    near_pct, near_atr, near, near_ok = _nearest(pattern, opposing_pivots)
    if not near_ok:
        return PatternContext(state=ContextState.UNKNOWN)
    apex = None
    if apex_open_ms is not None:
        moment = _moment(apex_open_ms, "apex_open_ms", pattern.timeframe)
        if moment <= start:
            raise ValueError("apex_open_ms needs to follow the pattern start")
        apex = Fraction(bo.open_time_ms - start, moment - start)
    flags: list[VolumeFlag] = []
    if heavy:
        flags.append(VolumeFlag.HEAVY)
    if trend:
        flags.append(VolumeFlag.RISING if trend > 0 else VolumeFlag.FALLING)
    if shape in (VolumeShape.U, VolumeShape.DOME):
        flags.append(VolumeFlag.U if shape is VolumeShape.U else VolumeFlag.DOME)
    return PatternContext(
        state=ContextState.OK,
        year_pos=year_pos,
        year_band=band,
        height_pct=size.height_pct,
        height_atr=size.height_atr,
        width_bars=size.width_bars,
        volume_trend=trend,
        volume_shape=shape,
        breakout_heavy=heavy,
        extreme_volume=tuple(extremes),
        taker_share=Fraction(bo.taker_buy_volume) / Fraction(bo.volume)
        if 0 < bo.volume >= bo.taker_buy_volume
        else None,
        proxy=proxy,
        with_trend=with_trend,
        near_pct=near_pct,
        near_atr=near_atr,
        near=near,
        apex_fraction=apex,
        volume_flags=tuple(flags),
    )
