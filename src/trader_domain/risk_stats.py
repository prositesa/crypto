"""Statistics of the risk engine: volatility, correlation and clusters, scenarios and CVaR, the
stress move and the stress loss (L0).

Owner document: master-prompt M§43 (portfolio risk: correlation, clusters, tail risk) and M§55
    (no decision on incomplete data); RISK_PORTFOLIO.md RK-40 to RK-45 (volatility-scaled size,
    the stop sanity, the CVaR budget and the stress cap); GLOSSARY.md 0.5 (floats only for ratios
    and statistics); the Phase 4 plan of 2026-10-15 (task R5, decisions D-05, D-18, D-19 and D-21;
    amendment 2, the crash days 2020-03-12 and 2021-05-19; P4 AMENDMENT 5: statistics per
    ``CoinKey`` from the reference instrument's bars).
Filled in: Phase 4 (AR-P-04), task R5.

The statistics are floats built only from ``+ - * /``, ``math.sqrt`` and ``math.fsum`` (IEEE 754
gives the same bits on every platform for these; ``exp``, ``log`` and ``pow`` are banned in the
decision path) and are crossed into Decimal ONCE, by ``quantize_ratio`` at 1E-12 (D-21). A NaN or an
infinity anywhere is ``RISK.CALC_FAILURE``; a statistic that cannot be formed from the data is
``RISK.STATS_UNAVAILABLE``. Both reach the caller as ``StatsError`` (its ``code``) or as a quality
that is not OK; nothing here returns a default number. Money that comes out of here (a CVaR, a
stress loss) is exact rational arithmetic on the Decimal inputs, rounded up once to
``risk_money.MONEY_QUANTUM`` (a loss is never rounded toward zero).

Inputs are closed bars of the reference instrument of one coin (``CoinSeries``): the Binance USD-M
USDT perpetual when it is listed, else the venue's own (multi-venue plan 4.1); the caller chooses
the instrument. A bar series is used only when every bar is a TRADE bar (mark, index and premium
bars are not prices: the premium series is a rate and may be negative), closed by the
exchange-corrected clock (``BarClock``; the forming bar is never read), contiguous and on its
timeframe.

Decisions the plan leaves open, taken here (each only tightens or is neutral):

* The seasonal profile is the mean squared 1h return of each hour of the UTC day divided by the
  mean over all hours, shrunk toward 1 with ``SEASONAL_SHRINKAGE`` pseudo-observations, and scaled
  so that its 24 factors average 1 (the scale cancels in ``sigma_d``).
* The 1d EWMA (lambda ``risk.inv.lambda_d``) is seeded on the mean square of its first
  ``DAILY_SEED_DAYS`` returns (the techniques investigation's seed of 2026-10-15).
* ``sigma_ref`` is the median of the daily readings (one at each UTC day close after the warm-up)
  of the last ``risk.inv.vol_reference_days`` days; a series with 720 bars has fewer than 30 such
  readings, so the median is over those it has, and none at all is INSUFFICIENT.
* A missing correlation window does not make ``rho_used`` smaller: ``rho_used`` is the largest of
  the windows that exist and, when any window is missing, the missing-rho value (1 within a group,
  0.5 across groups).
* The portfolio sigma of the normal floor counts every pair at ``+rho_used`` on absolute notionals
  (no hedge credit, plan amendment 2).
* The crash constants apply to both sides (they only tighten).
* The stress loss of a CROSSED position also adds its fees (the plan writes ``|N| x s``; the fees
  only tighten).

No I/O, no clock read, no randomness.
"""

import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from decimal import (
    ROUND_HALF_EVEN,
    Context,
    Decimal,
    DivisionByZero,
    InvalidOperation,
    Overflow,
)
from enum import StrEnum
from fractions import Fraction
from itertools import pairwise
from types import MappingProxyType
from typing import Final

from trader_domain.candles import Candle, CandleKind, Timeframe, last_closed_open_ms
from trader_domain.contract_family import ContractFamily, UnderlyingKind
from trader_domain.exchange_models import MarginType, PositionDirection
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_inputs import SeriesCompleteness
from trader_domain.risk_limits import RiskMethod
from trader_domain.risk_money import MONEY_QUANTUM
from trader_domain.risk_records import JsonObject, content_hash, plain_object
from trader_domain.venues import CoinKey, InstrumentKey, coin_key

# ---------------------------------------------------------------------------------------------
# Constants of the method (plan task R5; the tunable ones are risk.inv.* keys in RiskMethod)
# ---------------------------------------------------------------------------------------------

RATIO_QUANTUM: Final = Decimal("1E-12")
"""Every statistic crosses into Decimal at this quantum (D-21)."""
HOURS_PER_DAY: Final = 24
SEED_BARS: Final = 24
"""The 1h EWMA is seeded on the mean square of its first 24 deseasonalised returns (plan R5)."""
WARMUP_BARS: Final = 168
"""At least 168 EWMA updates after the seed before a 1h reading counts (plan R5)."""
ZERO_RANGE_WINDOW: Final = 168
"""The zero-range share is measured on the last 168 bars (plan R5, series gates)."""
SEASONAL_SHRINKAGE: Final = 30
"""n0, the pseudo-observations that shrink each hour's factor toward 1 (plan R5)."""
DAILY_SEED_DAYS: Final = 20
"""The 1d EWMA is seeded on the mean square of its first 20 returns (module docstring)."""
ATR_PERIOD: Final = 14
"""Wilder's ATR period, used for the stop sanity only (plan R5)."""
SCENARIO_FLOOR: Final = Decimal("-0.99")
"""An FHS scenario never moves a price by more than -99 % (plan R5)."""
NORMAL_CVAR_MULTIPLIERS: Final = MappingProxyType({Decimal("0.975"): Decimal("2.3378")})
"""The normal CVaR in sigmas, phi(z) / (1 - alpha), at the levels the plan gives (alpha 0.975:
2.3378). Another level has no row and is ``CALC_FAILURE`` (computing phi would need ``exp``)."""
BISECTION_STEPS: Final = 40
"""``max_add_under_cvar`` halves its interval 40 times, then floors to the step (plan R5)."""
MISSING_RHO_SAME_GROUP: Final = Decimal(1)
MISSING_RHO_ACROSS_GROUPS: Final = Decimal("0.5")
CRYPTO_GROUP: Final = "CRYPTO"
"""The correlation group of every crypto family (TradFi is grouped by its underlying type)."""
CRASH_DAYS: Final = MappingProxyType(
    {
        "2025-10-10": MappingProxyType(
            {
                "BTC": Decimal("0.165"),
                "ETH": Decimal("0.221"),
                "BNB": Decimal("0.344"),
                "SOL": Decimal("0.360"),
                "XRP": Decimal("0.579"),
                "LINK": Decimal("0.629"),
                "DOGE": Decimal("0.662"),
                "AVAX": Decimal("0.703"),
            }
        ),
        "2020-03-12": MappingProxyType({"BTC": Decimal("0.452"), "ETH": Decimal("0.512")}),
        "2021-05-19": MappingProxyType({"BTC": Decimal("0.331"), "ETH": Decimal("0.585")}),
    }
)
"""The worst 1-day adverse moves (1 - low / previous close) of three crash days, per coin, a
CONSTANT table (LIVE): 2025-10-10 from the captured USD-M 1d klines of 2026-10-15 (Phase 4 plan
R5); 2020-03-12 and 2021-05-19 from the BTCUSDT and ETHUSDT 1d klines read on 2026-10-15 (plan
amendment 2, techniques triage T079). A coin's crash move is the largest of its rows."""

_MIN_PAIRS: Final = 2
"""A correlation or a beta needs at least two pairs."""
_DAY_MS: Final = Timeframe.D1.milliseconds
_HOUR_MS: Final = Timeframe.H1.milliseconds
_DAY_CLOSE_HOUR: Final = HOURS_PER_DAY - 1
_RATIO: Final = Context(prec=60, rounding=ROUND_HALF_EVEN, traps=[InvalidOperation, Overflow])
"""The context of ``quantize_ratio``: 60 digits hold any statistic the engine can use; a value
beyond them traps and is ``CALC_FAILURE``."""
_EXACT: Final = Context(
    prec=400, rounding=ROUND_HALF_EVEN, traps=[InvalidOperation, DivisionByZero, Overflow]
)
_ROOT: Final = Context(prec=50, rounding=ROUND_HALF_EVEN, traps=[InvalidOperation, Overflow])
"""Engineering bound, no document id: 50 digits for the square root of the portfolio variance,
far below one ``MONEY_QUANTUM`` of error before the result is rounded up."""
_ATR: Final = Context(prec=50, rounding=ROUND_HALF_EVEN, traps=[InvalidOperation, Overflow])
_ATR_RESULT: Final = Context(prec=34, rounding=ROUND_HALF_EVEN, traps=[InvalidOperation])
_SIGNS: Final = MappingProxyType({PositionDirection.LONG: 1, PositionDirection.SHORT: -1})
_TRADFI_FLOORS: Final = MappingProxyType(
    {
        UnderlyingKind.EQUITY: "stress_floor_equity",
        UnderlyingKind.HK_EQUITY: "stress_floor_equity",
        UnderlyingKind.KR_EQUITY: "stress_floor_equity",
        UnderlyingKind.CN_EQUITY: "stress_floor_equity",
        UnderlyingKind.COMMODITY: "stress_floor_commodity",
        UnderlyingKind.FX: "stress_floor_fx",
        UnderlyingKind.PREMARKET: "stress_floor_premarket",
    }
)
"""The stress floor of each TradFi underlying (plan section 5: equity including HK, KR and CN,
commodity, FX, PREMARKET). A TradFi contract on any other underlying has no floor and is refused."""


class StatsError(ValueError):
    """A statistic that cannot be formed: ``code`` is ``RISK.STATS_UNAVAILABLE`` (not enough or
    not usable data) or ``RISK.CALC_FAILURE`` (a NaN, an infinity, an impossible input)."""

    def __init__(self, code: RiskCode, message: str) -> None:
        """Keep ``code`` for the caller, which turns it into a refusal."""
        super().__init__(f"{code.value}: {message}")
        self.code = code


def _whole(value: object, minimum: int) -> bool:
    """True for an int (never a bool) of at least ``minimum``."""
    return isinstance(value, int) and not isinstance(value, bool) and value >= minimum


def _known(family: object) -> bool:
    """True for a family that is not UNKNOWN."""
    return isinstance(family, ContractFamily) and family.is_known


def _finite_decimal(value: object) -> bool:
    return isinstance(value, Decimal) and value.is_finite()


def _failure(message: str) -> StatsError:
    return StatsError(RiskCode.CALC_FAILURE, message)


def _unavailable(message: str) -> StatsError:
    return StatsError(RiskCode.STATS_UNAVAILABLE, message)


# ---------------------------------------------------------------------------------------------
# Kernels
# ---------------------------------------------------------------------------------------------


def _checked(values: Iterable[float]) -> tuple[float, ...]:
    """The values as a tuple of finite floats (an int is accepted, a bool never)."""
    result = tuple(values)
    for value in result:
        if isinstance(value, bool) or not isinstance(value, float | int):
            raise _failure("a statistic is computed from numbers only")
        if not math.isfinite(value):
            raise _failure("a statistic met a NaN or an infinity")
    return result


def _fsum(values: Iterable[float]) -> float:
    """``math.fsum``, with an intermediate overflow turned into CALC_FAILURE."""
    try:
        return math.fsum(values)
    except OverflowError:
        raise _failure("a statistic overflowed") from None


def _finite_result(value: float) -> float:
    if not math.isfinite(value):
        raise _failure("a statistic overflowed")
    return value


def quantize_ratio(value: float) -> Decimal:
    """``value`` as a Decimal at ``RATIO_QUANTUM`` (half even), the one crossing of a float
    statistic into Decimal (D-21).

    Raises:
        StatsError: CALC_FAILURE for a NaN, an infinity or a value beyond 60 digits.
    """
    (number,) = _checked((value,))
    try:
        result = _RATIO.quantize(Decimal(number), RATIO_QUANTUM)
    except (InvalidOperation, Overflow):
        raise _failure("a statistic is too large for its Decimal") from None
    return _RATIO.add(result, Decimal(0))


def simple_returns(closes: Sequence[float]) -> tuple[float, ...]:
    """The simple returns ``c[i] / c[i - 1] - 1`` of a price series, oldest first.

    Raises:
        StatsError: CALC_FAILURE for a price that is not finite or not above zero.
    """
    prices = _checked(closes)
    if any(price <= 0 for price in prices):
        raise _failure("a price of a return series must be above zero")
    return tuple(
        _finite_result(prices[index] / prices[index - 1] - 1.0) for index in range(1, len(prices))
    )


def mean(values: Sequence[float]) -> float:
    """The mean, ``fsum(values) / n``.

    Raises:
        StatsError: STATS_UNAVAILABLE for no value; CALC_FAILURE for a NaN or an infinity.
    """
    numbers = _checked(values)
    if not numbers:
        raise _unavailable("a mean needs at least one value")
    return _finite_result(_fsum(numbers) / len(numbers))


def variance(values: Sequence[float]) -> float:
    """The population variance, ``fsum((x - mean)^2) / n``.

    Raises:
        StatsError: as ``mean``.
    """
    numbers = _checked(values)
    centre = mean(numbers)
    return _finite_result(
        _fsum((value - centre) * (value - centre) for value in numbers) / len(numbers)
    )


def covariance(first: Sequence[float], second: Sequence[float]) -> float:
    """The population covariance of two series of the same length.

    Raises:
        StatsError: CALC_FAILURE for series of different lengths; otherwise as ``mean``.
    """
    xs, ys = _checked(first), _checked(second)
    if len(xs) != len(ys):
        raise _failure("a covariance needs two series of the same length")
    mx, my = mean(xs), mean(ys)
    return _finite_result(_fsum((x - mx) * (y - my) for x, y in zip(xs, ys, strict=True)) / len(xs))


def _mean_square(values: Sequence[float]) -> float:
    return _finite_result(_fsum(value * value for value in values) / len(values))


def _median(values: Sequence[float]) -> float:
    ordered = sorted(values)
    middle = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[middle]
    return (ordered[middle - 1] + ordered[middle]) / 2.0


# ---------------------------------------------------------------------------------------------
# Inputs: the clock of the bars and the series of one coin
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class BarClock:
    """The exchange-corrected clock the bars are judged by: its best estimate of the exchange time
    and the half-width of that estimate (``candles.is_bar_closed``)."""

    exchange_now_ms: int
    uncertainty_ms: int

    def last_closed(self, timeframe: Timeframe) -> int | None:
        """The open time of the newest closed bar of ``timeframe``, or None."""
        return last_closed_open_ms(self.exchange_now_ms, timeframe, self.uncertainty_ms)


def _bars_of(bars: object, symbol: str, timeframe: Timeframe) -> bool:
    """True for a tuple of Candles of ``symbol`` on ``timeframe``."""
    if not isinstance(bars, tuple):
        return False
    return all(
        isinstance(bar, Candle) and bar.symbol == symbol and bar.timeframe is timeframe
        for bar in bars
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class CoinSeries:
    """The statistics series of one coin: the closed 1h and 1d bars of its reference instrument
    (P4 AMENDMENT 5), the instrument's family and underlying, and what the store knows of the 1h
    series. ``completeness_1h`` None means unknown, which never passes.

    Raises (on construction):
        ValueError: an invalid coin, an UNKNOWN family, a bar of another symbol or timeframe.
    """

    coin: CoinKey
    key: InstrumentKey
    family: ContractFamily
    underlying: UnderlyingKind
    bars_1h: tuple[Candle, ...]
    bars_1d: tuple[Candle, ...]
    completeness_1h: SeriesCompleteness | None

    def __post_init__(self) -> None:
        """Refuse a series that does not belong to one instrument."""
        coin_key(self.coin)
        if not isinstance(self.key, InstrumentKey):
            raise TypeError("key is an InstrumentKey")
        if not _known(self.family):
            raise ValueError("a statistics series has a known family")
        if not isinstance(self.underlying, UnderlyingKind):
            raise TypeError("underlying is an UnderlyingKind")
        for bars, timeframe in ((self.bars_1h, Timeframe.H1), (self.bars_1d, Timeframe.D1)):
            if not _bars_of(bars, self.key.symbol, timeframe):
                raise ValueError(f"the {timeframe} bars are Candles of {self.key.symbol}")
        completeness = self.completeness_1h
        if completeness is not None and (
            completeness.symbol != self.key.symbol or completeness.timeframe is not Timeframe.H1
        ):
            raise ValueError("completeness_1h describes the 1h series of this instrument")


# ---------------------------------------------------------------------------------------------
# Series gates
# ---------------------------------------------------------------------------------------------


class VolQuality(StrEnum):
    """Whether a series may be used (plan R5, series gates).

    UNRELIABLE: not a trade-price series, or too many zero-range bars; INCOMPLETE: a forming bar,
    a gap, a bar off its timeframe or a store that says the history is incomplete or unknown;
    INSUFFICIENT: too few bars; STALE: the newest bar is not the last closed bar.
    """

    OK = "OK"
    INSUFFICIENT = "INSUFFICIENT"
    INCOMPLETE = "INCOMPLETE"
    STALE = "STALE"
    UNRELIABLE = "UNRELIABLE"


def _shape_fault(
    bars: Sequence[Candle], timeframe: Timeframe, clock: BarClock
) -> VolQuality | None:
    """UNRELIABLE for a bar that is not a TRADE bar; INCOMPLETE for a forming bar (open after the
    last closed bar, or not marked closed), a bar off ``timeframe`` or a gap. Prices are not read:
    a forming bar is refused on its flag and its times alone."""
    if any(bar.kind is not CandleKind.TRADE for bar in bars):
        return VolQuality.UNRELIABLE
    last = clock.last_closed(timeframe)
    if any(
        not bar.closed or bar.timeframe is not timeframe or last is None or bar.open_time_ms > last
        for bar in bars
    ):
        return VolQuality.INCOMPLETE
    step = timeframe.milliseconds
    if any(
        later.open_time_ms - earlier.open_time_ms != step or later.symbol != earlier.symbol
        for earlier, later in pairwise(bars)
    ):
        return VolQuality.INCOMPLETE
    return None


def _fresh(bars: Sequence[Candle], timeframe: Timeframe, clock: BarClock) -> bool:
    return bool(bars) and bars[-1].open_time_ms == clock.last_closed(timeframe)


def _zero_range_share_ok(bars: Sequence[Candle], method: RiskMethod) -> bool:
    window = bars[-ZERO_RANGE_WINDOW:]
    flat = sum(1 for bar in window if bar.high == bar.low)
    return Fraction(flat, len(window)) <= Fraction(method.max_zero_range_share)


def series_quality(
    bars: Sequence[Candle],
    *,
    completeness: SeriesCompleteness | None,
    clock: BarClock,
    method: RiskMethod,
) -> VolQuality:
    """The quality of a 1h statistics series, judged in this order: UNRELIABLE (a bar that is not
    a TRADE bar), INCOMPLETE (a forming bar, a gap, the store's completeness unknown or not
    complete), INSUFFICIENT (fewer than ``risk.inv.min_1h_bars`` bars, or fewer returns than the
    seed and the warm-up need), STALE (the newest bar is not the last closed bar), UNRELIABLE
    (more than ``risk.inv.max_zero_range_share`` zero-range bars among the last 168), else OK."""
    shape = _shape_fault(bars, Timeframe.H1, clock)
    if shape is not None:
        return shape
    if completeness is None or not completeness.complete:
        return VolQuality.INCOMPLETE
    if len(bars) < max(method.min_1h_bars, SEED_BARS + WARMUP_BARS + 1):
        return VolQuality.INSUFFICIENT
    if not _fresh(bars, Timeframe.H1, clock):
        return VolQuality.STALE
    if not _zero_range_share_ok(bars, method):
        return VolQuality.UNRELIABLE
    return VolQuality.OK


def _daily_quality(bars: Sequence[Candle], clock: BarClock, minimum: int) -> VolQuality:
    shape = _shape_fault(bars, Timeframe.D1, clock)
    if shape is not None:
        return shape
    if len(bars) < minimum:
        return VolQuality.INSUFFICIENT
    if not _fresh(bars, Timeframe.D1, clock):
        return VolQuality.STALE
    return VolQuality.OK


def _closes(bars: Sequence[Candle]) -> tuple[float, ...]:
    return tuple(float(bar.close) for bar in bars)


# ---------------------------------------------------------------------------------------------
# Volatility
# ---------------------------------------------------------------------------------------------


def seasonal_profile(
    returns: Sequence[float], hours: Sequence[int], *, shrinkage: int = SEASONAL_SHRINKAGE
) -> tuple[float, ...]:
    """The 24 seasonal variance factors ``S_h^2`` of the hours of the UTC day.

    ``S_h^2 = (n_h x m_h / m + n0) / (n_h + n0)``, ``m_h`` the mean squared return of hour ``h``,
    ``m`` that of all hours, ``n_h`` the returns of hour ``h`` and ``n0`` the shrinkage, then
    scaled so that the 24 factors average 1. A series with no movement gives 1 for every hour.

    Raises:
        StatsError: STATS_UNAVAILABLE for no return; CALC_FAILURE for unequal lengths, an hour
            outside 0..23, a shrinkage below 1 or a NaN.
    """
    values = _checked(returns)
    if len(values) != len(hours) or any(
        not _whole(hour, 0) or hour >= HOURS_PER_DAY for hour in hours
    ):
        raise _failure("a seasonal profile needs one hour of the day per return")
    if not _whole(shrinkage, 1):
        raise _failure("the shrinkage is an integer of at least 1")
    if not values:
        raise _unavailable("a seasonal profile needs returns")
    overall = _mean_square(values)
    if overall == 0.0:
        return (1.0,) * HOURS_PER_DAY
    raw: list[float] = []
    for hour in range(HOURS_PER_DAY):
        own = [value for value, at in zip(values, hours, strict=True) if at == hour]
        ratio = _mean_square(own) / overall if own else 1.0
        raw.append((len(own) * ratio + shrinkage) / (len(own) + shrinkage))
    scale = _fsum(raw) / HOURS_PER_DAY
    return tuple(_finite_result(factor / scale) for factor in raw)


def _ewma(squares: Sequence[float], lam: float, seed: int) -> list[float | None]:
    """The EWMA variance after each square: None before the seed, the mean of the first ``seed``
    squares at index ``seed - 1``, then ``lam x v + (1 - lam) x x^2``."""
    path: list[float | None] = [None] * len(squares)
    if len(squares) < seed:
        return path
    level = _fsum(squares[:seed]) / seed
    path[seed - 1] = level
    for index in range(seed, len(squares)):
        level = lam * level + (1.0 - lam) * squares[index]
        path[index] = _finite_result(level)
    return path


def _daily_variances(bars: Sequence[Candle], lam: float) -> list[float | None]:
    """Per bar (aligned with ``bars``), the 1d EWMA variance after that bar's return."""
    returns = simple_returns(_closes(bars))
    return [None, *_ewma([value * value for value in returns], lam, DAILY_SEED_DAYS)]


@dataclass(frozen=True, slots=True)
class _HourlyPath:
    sigma_now: float
    readings: tuple[tuple[int, float], ...]
    """(the open time of the UTC day that closed, the 1h-based daily sigma at its close)."""


def _hourly_path(bars: Sequence[Candle], method: RiskMethod) -> _HourlyPath:
    returns = simple_returns(_closes(bars))
    hours = [(bar.open_time_ms // _HOUR_MS) % HOURS_PER_DAY for bar in bars[1:]]
    profile = seasonal_profile(returns, hours)
    squares = [value * value / profile[hour] for value, hour in zip(returns, hours, strict=True)]
    path = _ewma(squares, method.ewma_lambda, SEED_BARS)
    ahead = [
        _fsum(profile[(hour + step) % HOURS_PER_DAY] for step in range(1, HOURS_PER_DAY + 1))
        for hour in range(HOURS_PER_DAY)
    ]
    readings: list[tuple[int, float]] = []
    sigma_now = 0.0
    first = SEED_BARS + WARMUP_BARS - 1
    for index in range(first, len(returns)):
        level = path[index]
        if level is None:  # pragma: no cover - the path is set from the seed on
            raise _failure("the EWMA path has a hole")
        sigma_now = math.sqrt(level * ahead[hours[index]])
        if hours[index] == _DAY_CLOSE_HOUR:
            day = bars[index + 1].open_time_ms - _DAY_CLOSE_HOUR * _HOUR_MS
            readings.append((day, sigma_now))
    return _HourlyPath(sigma_now=_finite_result(sigma_now), readings=tuple(readings))


def sigma_floor(family: ContractFamily, method: RiskMethod) -> Decimal:
    """The daily sigma floor: ``risk.inv.sigma_floor.tradfi`` for TradFi, crypto otherwise.

    Raises:
        ValueError: the UNKNOWN family.
    """
    if not _known(family):
        raise ValueError("a sigma floor needs a known family")
    if family is ContractFamily.TRADIFI_PERPETUAL:
        return method.sigma_floor_tradfi
    return method.sigma_floor_crypto


@dataclass(frozen=True, slots=True, kw_only=True)
class VolEstimate:
    """The volatility of one coin (plan R5): daily sigmas as fractions of price, quantised.

    ``sigma_now = max(sigma_1h, sigma_1d, floor)``; ``sigma_ref`` the median of the floored daily
    readings of the reference window; ``floored`` True when the floor decided ``sigma_now``. Only an
    OK estimate carries sigmas; any other quality carries none (never a default).
    """

    coin: CoinKey
    quality: VolQuality
    sigma_now: Decimal | None
    sigma_ref: Decimal | None
    sigma_1h: Decimal | None
    sigma_1d: Decimal | None
    sigma_floor: Decimal
    floored: bool
    readings: int

    def __post_init__(self) -> None:
        """An OK estimate has every sigma; another quality has none."""
        values = (self.sigma_now, self.sigma_ref, self.sigma_1h, self.sigma_1d)
        carried = {value is not None for value in values}
        if carried != {self.quality is VolQuality.OK}:
            raise ValueError("an OK estimate carries every sigma and no other carries any")

    @property
    def code(self) -> RiskCode | None:
        """``RISK.STATS_UNAVAILABLE`` unless the estimate is OK."""
        return None if self.quality is VolQuality.OK else RiskCode.STATS_UNAVAILABLE


def _daily_sigmas(bars: Sequence[Candle], method: RiskMethod) -> dict[int, float]:
    """Per day (its open time), the 1d EWMA sigma after that day's return, from the seed on."""
    variances = _daily_variances(bars, float(method.lambda_d))
    return {
        bar.open_time_ms: math.sqrt(level)
        for bar, level in zip(bars, variances, strict=True)
        if level is not None
    }


def _no_estimate(series: CoinSeries, quality: VolQuality, floor: Decimal) -> VolEstimate:
    return VolEstimate(
        coin=series.coin,
        quality=quality,
        sigma_now=None,
        sigma_ref=None,
        sigma_1h=None,
        sigma_1d=None,
        sigma_floor=floor,
        floored=False,
        readings=0,
    )


def vol_estimate(series: CoinSeries, *, clock: BarClock, method: RiskMethod) -> VolEstimate:
    """The volatility of ``series`` (plan R5).

    The EWMA (half-life ``risk.inv.vol_half_life_bars``, seeded on ``SEED_BARS``, at least
    ``WARMUP_BARS`` updates) runs on the deseasonalised 1h simple returns; ``sigma_1h = sqrt(v x
    the sum of S_h^2 over the next 24 hours)``; ``sigma_1d`` is the EWMA (``risk.inv.lambda_d``)
    of the 1d simple returns; both series must pass their gates, else the quality says why.

    Raises:
        StatsError: CALC_FAILURE for a NaN or an infinity on the way.
    """
    floor = sigma_floor(series.family, method)
    quality = series_quality(
        series.bars_1h, completeness=series.completeness_1h, clock=clock, method=method
    )
    if quality is VolQuality.OK:
        quality = _daily_quality(series.bars_1d, clock, DAILY_SEED_DAYS + 1)
    if quality is not VolQuality.OK:
        return _no_estimate(series, quality, floor)
    hourly = _hourly_path(series.bars_1h, method)
    by_day = _daily_sigmas(series.bars_1d, method)
    lowest = float(floor)
    readings = [max(sigma, by_day[day], lowest) for day, sigma in hourly.readings if day in by_day][
        -method.vol_reference_days :
    ]
    if not readings:
        return _no_estimate(series, VolQuality.INSUFFICIENT, floor)
    sigma_1h = quantize_ratio(hourly.sigma_now)
    sigma_1d = quantize_ratio(by_day[series.bars_1d[-1].open_time_ms])
    measured = max(sigma_1h, sigma_1d)
    return VolEstimate(
        coin=series.coin,
        quality=quality,
        sigma_now=max(measured, floor),
        sigma_ref=max(quantize_ratio(_median(readings)), floor),
        sigma_1h=sigma_1h,
        sigma_1d=sigma_1d,
        sigma_floor=floor,
        floored=floor > measured,
        readings=len(readings),
    )


@dataclass(frozen=True, slots=True)
class AtrEstimate:
    """Wilder's average true range of a closed series, in price units; None unless OK."""

    quality: VolQuality
    atr: Decimal | None
    bars: int


def wilder_atr(
    bars: Sequence[Candle], *, timeframe: Timeframe, clock: BarClock, period: int = ATR_PERIOD
) -> AtrEstimate:
    """Wilder's ATR on the intent's timeframe (plan R5, the stop sanity only).

    The first true range is ``high - low``, later ones ``max(high - low, |high - previous close|,
    |low - previous close|)``; the seed is the mean of the first ``period`` true ranges, then
    ``atr = (atr x (period - 1) + tr) / period``, in Decimal (50 digits, the result kept to 34).
    The series must be closed, contiguous TRADE bars ending at the last closed bar.
    """
    if not _whole(period, 1):
        raise ValueError("the ATR period is an integer of at least 1")
    quality = _shape_fault(bars, timeframe, clock)
    if quality is None and len(bars) < period:
        quality = VolQuality.INSUFFICIENT
    if quality is None and not _fresh(bars, timeframe, clock):
        quality = VolQuality.STALE
    if quality is not None:
        return AtrEstimate(quality=quality, atr=None, bars=len(bars))
    ranges: list[Decimal] = []
    previous: Decimal | None = None
    for bar in bars:
        span = _ATR.subtract(bar.high, bar.low)
        if previous is not None:
            span = max(span, abs(_ATR.subtract(bar.high, previous)))
            span = max(span, abs(_ATR.subtract(bar.low, previous)))
        ranges.append(span)
        previous = bar.close
    size = Decimal(period)
    level = Decimal(0)
    for span in ranges[:period]:
        level = _ATR.add(level, span)
    level = _ATR.divide(level, size)
    for span in ranges[period:]:
        level = _ATR.divide(_ATR.add(_ATR.multiply(level, size - 1), span), size)
    return AtrEstimate(quality=VolQuality.OK, atr=_ATR_RESULT.plus(level), bars=len(bars))


# ---------------------------------------------------------------------------------------------
# Correlation and clusters
# ---------------------------------------------------------------------------------------------


def pair_correlation(first: Sequence[float], second: Sequence[float]) -> float | None:
    """Pearson's correlation of two aligned return series, clamped to [-1, 1]; None when there
    are fewer than two pairs or one series does not move (a missing rho, never a guess).

    Raises:
        StatsError: CALC_FAILURE for unequal lengths or a NaN.
    """
    xs, ys = _checked(first), _checked(second)
    if len(xs) != len(ys):
        raise _failure("a correlation needs two series of the same length")
    if len(xs) < _MIN_PAIRS:
        return None
    vx, vy = variance(xs), variance(ys)
    if vx == 0.0 or vy == 0.0:
        return None
    rho = covariance(xs, ys) / math.sqrt(vx * vy)
    return max(-1.0, min(1.0, _finite_result(rho)))


def beta(asset: Sequence[float], market: Sequence[float]) -> float | None:
    """``cov(asset, market) / var(market)`` (a metric only, plan R5); None when the market series
    does not move or has fewer than two values.

    Raises:
        StatsError: as ``covariance``.
    """
    xs, ys = _checked(asset), _checked(market)
    if len(xs) != len(ys):
        raise _failure("a beta needs two series of the same length")
    if len(ys) < _MIN_PAIRS:
        return None
    spread = variance(ys)
    if spread == 0.0:
        return None
    return _finite_result(covariance(xs, ys) / spread)


def _returns_by_open(bars: Sequence[Candle], timeframe: Timeframe) -> dict[int, float]:
    """The simple return of each bar whose previous bar is the bar just before it."""
    step = timeframe.milliseconds
    result: dict[int, float] = {}
    for earlier, later in pairwise(bars):
        if later.open_time_ms - earlier.open_time_ms == step:
            (value,) = simple_returns((float(earlier.close), float(later.close)))
            result[later.open_time_ms] = value
    return result


def aligned_returns(
    first: Sequence[Candle], second: Sequence[Candle], *, timeframe: Timeframe, window: int
) -> tuple[tuple[float, ...], tuple[float, ...]]:
    """The simple returns of two series on the bars both have (each return between two adjacent
    bars), the newest ``window`` of them, oldest first."""
    mine, theirs = _returns_by_open(first, timeframe), _returns_by_open(second, timeframe)
    common = sorted(set(mine) & set(theirs))[-window:] if window > 0 else []
    return tuple(mine[t] for t in common), tuple(theirs[t] for t in common)


def correlation_group(family: ContractFamily, underlying: UnderlyingKind) -> str:
    """The group of the missing-rho rule: every crypto family together; TradFi by underlying
    type (plan R5).

    Raises:
        ValueError: the UNKNOWN family.
    """
    if not _known(family):
        raise ValueError("a correlation group needs a known family")
    if family is ContractFamily.TRADIFI_PERPETUAL:
        return f"TRADFI_{underlying.value}"
    return CRYPTO_GROUP


def _usable_for_correlation(bars: Sequence[Candle], timeframe: Timeframe, clock: BarClock) -> bool:
    """Closed TRADE bars of ``timeframe`` in rising order (gaps are allowed: alignment skips
    them)."""
    if any(bar.kind is not CandleKind.TRADE for bar in bars):
        return False
    last = clock.last_closed(timeframe)
    if any(not bar.closed or last is None or bar.open_time_ms > last for bar in bars):
        return False
    return all(earlier.open_time_ms < later.open_time_ms for earlier, later in pairwise(bars))


def rho_used(
    first: CoinSeries, second: CoinSeries, *, clock: BarClock, method: RiskMethod
) -> Decimal:
    """The correlation the engine uses for two coins (plan R5).

    1 for the same coin. Otherwise the largest of ``|rho|`` over the newest
    ``risk.inv.corr_1h_bars`` aligned 1h returns (at least ``corr_1h_min_bars``) and ``|rho|``
    over the newest ``corr_1d_bars`` aligned 1d returns (at least ``corr_1d_min_bars``); when a
    window is missing (too few returns, a series that does not move or is not usable) the
    missing-rho value joins the maximum: 1 within one correlation group, 0.5 across groups.
    """
    if first.coin == second.coin:
        return MISSING_RHO_SAME_GROUP
    same_group = correlation_group(first.family, first.underlying) == correlation_group(
        second.family, second.underlying
    )
    fallback = MISSING_RHO_SAME_GROUP if same_group else MISSING_RHO_ACROSS_GROUPS
    windows = (
        (first.bars_1h, second.bars_1h, Timeframe.H1, method.corr_1h_bars, method.corr_1h_min_bars),
        (first.bars_1d, second.bars_1d, Timeframe.D1, method.corr_1d_bars, method.corr_1d_min_bars),
    )
    measured: list[Decimal] = []
    missing = False
    for mine, theirs, timeframe, window, minimum in windows:
        rho: float | None = None
        if _usable_for_correlation(mine, timeframe, clock) and _usable_for_correlation(
            theirs, timeframe, clock
        ):
            xs, ys = aligned_returns(mine, theirs, timeframe=timeframe, window=window)
            rho = pair_correlation(xs, ys) if len(xs) >= minimum else None
        if rho is None:
            missing = True
        else:
            measured.append(quantize_ratio(abs(rho)))
    if missing:
        measured.append(fallback)
    return max(measured)


@dataclass(frozen=True, slots=True)
class CorrelationMatrix:
    """``rho_used`` for every pair of a set of coins (sorted), with each coin's group."""

    coins: tuple[CoinKey, ...]
    groups: Mapping[CoinKey, str]
    values: Mapping[tuple[CoinKey, CoinKey], Decimal]

    def __post_init__(self) -> None:
        """Every pair of distinct coins has one value in [0, 1], keyed in sorted order."""
        if list(self.coins) != sorted(set(self.coins)) or set(self.groups) != set(self.coins):
            raise ValueError("the coins are distinct and sorted, each with its group")
        pairs = {(a, b) for index, a in enumerate(self.coins) for b in self.coins[index + 1 :]}
        if set(self.values) != pairs or any(
            not _finite_decimal(value) or not Decimal(0) <= value <= Decimal(1)
            for value in self.values.values()
        ):
            raise ValueError("every pair of distinct coins has one rho in [0, 1]")
        object.__setattr__(self, "groups", MappingProxyType(dict(self.groups)))
        object.__setattr__(self, "values", MappingProxyType(dict(self.values)))

    def rho(self, first: CoinKey, second: CoinKey) -> Decimal:
        """The value for two coins of the matrix; 1 for a coin with itself.

        Raises:
            StatsError: STATS_UNAVAILABLE for a coin the matrix does not hold.
        """
        if first not in self.groups or second not in self.groups:
            raise _unavailable("the correlation matrix does not hold this coin")
        if first == second:
            return MISSING_RHO_SAME_GROUP
        return self.values[(first, second) if first < second else (second, first)]


def correlation_matrix(
    series: Sequence[CoinSeries], *, clock: BarClock, method: RiskMethod
) -> CorrelationMatrix:
    """``rho_used`` for every pair of the coins of ``series`` (one series per coin; the order of
    ``series`` does not matter).

    Raises:
        ValueError: two series of one coin.
    """
    by_coin = {item.coin: item for item in series}
    if len(by_coin) != len(series):
        raise ValueError("one statistics series per coin")
    coins = tuple(sorted(by_coin))
    values = {
        (a, b): rho_used(by_coin[a], by_coin[b], clock=clock, method=method)
        for index, a in enumerate(coins)
        for b in coins[index + 1 :]
    }
    groups = {
        coin: correlation_group(by_coin[coin].family, by_coin[coin].underlying) for coin in coins
    }
    return CorrelationMatrix(coins=coins, groups=groups, values=values)


def clusters(matrix: CorrelationMatrix, *, threshold: Decimal) -> tuple[tuple[CoinKey, ...], ...]:
    """The clusters of the matrix: union-find over the sorted coins and the pairs in sorted order,
    an edge where ``rho_used >= threshold`` (``risk.inv.cluster_rho``). Each cluster is sorted and
    the clusters are sorted by their first coin; the result is independent of any input order."""
    parent = {coin: coin for coin in matrix.coins}

    def root(coin: CoinKey) -> CoinKey:
        while parent[coin] != coin:
            parent[coin] = parent[parent[coin]]
            coin = parent[coin]
        return coin

    for (first, second), value in sorted(matrix.values.items()):
        if value >= threshold:
            a, b = root(first), root(second)
            if a != b:
                parent[max(a, b)] = min(a, b)
    groups: dict[CoinKey, list[CoinKey]] = {}
    for coin in matrix.coins:
        groups.setdefault(root(coin), []).append(coin)
    return tuple(sorted(tuple(members) for members in groups.values()))


# ---------------------------------------------------------------------------------------------
# Scenarios and CVaR
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class ScenarioSet:
    """Filtered historical scenarios on aligned days (plan R5, stored once under its hash).

    ``moves[t][i]`` is the 1-day relative move of ``coins[i]`` on ``days[t]`` (the day's open time);
    ``sigmas`` holds the ``sigma_now`` of every coin, the ``short_history`` coins (fewer than
    ``risk.inv.cvar_min_days`` scenario days, D-18) included.
    """

    coins: tuple[CoinKey, ...]
    days: tuple[int, ...]
    moves: tuple[tuple[Decimal, ...], ...]
    sigmas: Mapping[CoinKey, Decimal]
    short_history: tuple[CoinKey, ...]

    def __post_init__(self) -> None:
        """Refuse a set that is not a rectangle of finite moves on rising days."""
        if list(self.coins) != sorted(set(self.coins)):
            raise ValueError("the coins are distinct and sorted")
        if list(self.short_history) != sorted(set(self.short_history)) or set(
            self.short_history
        ) & set(self.coins):
            raise ValueError("the short-history coins are distinct, sorted and not scenario coins")
        if any(later <= earlier for earlier, later in pairwise(self.days)):
            raise ValueError("the days rise strictly")
        if len(self.moves) != len(self.days) or any(
            len(row) != len(self.coins) or not all(_finite_decimal(move) for move in row)
            for row in self.moves
        ):
            raise ValueError("one finite move per coin and day")
        if set(self.sigmas) != set(self.coins) | set(self.short_history) or any(
            not _finite_decimal(sigma) or sigma <= 0 for sigma in self.sigmas.values()
        ):
            raise ValueError("every coin has a sigma above zero")
        object.__setattr__(self, "sigmas", MappingProxyType(dict(self.sigmas)))

    def content(self) -> JsonObject:
        """The canonical content the hash names."""
        return plain_object(
            {
                "v": 1,
                "coins": list(self.coins),
                "days": list(self.days),
                "moves": [list(row) for row in self.moves],
                "sigmas": dict(sorted(self.sigmas.items())),
                "short_history": list(self.short_history),
            }
        )

    @property
    def scenario_set_hash(self) -> str:
        """The SHA-256 of ``content``."""
        return content_hash(self.content())


def _filtered_moves(
    item: CoinSeries, sigma: Decimal, clock: BarClock, method: RiskMethod
) -> dict[int, Decimal]:
    """Per day, ``max(-0.99, z x sigma_now)`` with ``z = r_t / sigma_(t-1)``, the EWMA sigma known
    the day before as it is (plan R5: the family floors apply to the volatility estimate, not to
    this denominator; a floor there would shrink the scenario of a jump after a calm spell); empty
    for too short a series.

    Raises:
        StatsError: CALC_FAILURE for a zero ``sigma_(t-1)`` (a flat stretch of the 1d series has
            no z), STATS_UNAVAILABLE for a 1d series that is not usable.
    """
    quality = _daily_quality(item.bars_1d, clock, DAILY_SEED_DAYS + 2)
    if quality is VolQuality.INSUFFICIENT:
        return {}
    if quality is not VolQuality.OK:
        raise _unavailable(f"the 1d series of {item.coin} is {quality}")
    variances = _daily_variances(item.bars_1d, float(method.lambda_d))
    returns = simple_returns(_closes(item.bars_1d))
    scale = float(sigma)
    moves: dict[int, Decimal] = {}
    for index in range(DAILY_SEED_DAYS + 1, len(item.bars_1d)):
        known = variances[index - 1]
        if known is None:  # pragma: no cover - the path is set from the seed on
            raise _failure("the EWMA path has a hole")
        if known <= 0:
            raise _failure(f"the 1d EWMA sigma of {item.coin} is zero: no z")
        z = returns[index - 1] / max(math.sqrt(known), 0.005)
        moves[item.bars_1d[index].open_time_ms] = max(SCENARIO_FLOOR, quantize_ratio(z * scale))
    return moves


def fhs_scenarios(
    series: Sequence[CoinSeries],
    sigmas: Mapping[CoinKey, Decimal],
    *,
    clock: BarClock,
    method: RiskMethod,
) -> ScenarioSet:
    """The filtered historical scenarios of the coins of ``series`` on 1d bars (plan R5).

    W is every day all long-history coins have, the newest ``risk.inv.cvar_max_days`` of them; a
    coin with fewer than ``risk.inv.cvar_min_days`` scenario days is a short-history coin (D-18):
    it has no scenario column and enters the CVaR through the add-on. ``sigmas`` are the coins'
    ``sigma_now``.

    Raises:
        ValueError: two series of one coin.
        StatsError: STATS_UNAVAILABLE for a coin without a sigma or a 1d series that is not usable.
    """
    by_coin = {item.coin: item for item in series}
    if len(by_coin) != len(series):
        raise ValueError("one statistics series per coin")
    columns: dict[CoinKey, dict[int, Decimal]] = {}
    short: list[CoinKey] = []
    for coin in sorted(by_coin):
        sigma = sigmas.get(coin)
        if sigma is None:
            raise _unavailable(f"no sigma for {coin}")
        moves = _filtered_moves(by_coin[coin], sigma, clock, method)
        if len(moves) >= method.cvar_min_days:
            columns[coin] = moves
        else:
            short.append(coin)
    coins = tuple(sorted(columns))
    common = sorted(set.intersection(*(set(m) for m in columns.values()))) if columns else []
    days = tuple(common[-method.cvar_max_days :])
    if coins and len(days) < method.cvar_min_days:
        raise _unavailable("the long-history coins share too few days")
    return ScenarioSet(
        coins=coins,
        days=days,
        moves=tuple(tuple(columns[coin][day] for coin in coins) for day in days),
        sigmas={coin: sigmas[coin] for coin in by_coin},
        short_history=tuple(short),
    )


def _exposure(value: object) -> Fraction:
    if not isinstance(value, Decimal) or not value.is_finite():
        raise ValueError("an exposure is a finite Decimal (signed USD notional)")
    return Fraction(value)


def _money_up(value: Fraction) -> Decimal:
    count = math.ceil(value / Fraction(MONEY_QUANTUM))
    return _EXACT.multiply(Decimal(count), MONEY_QUANTUM)


def _money_nearest(value: Fraction) -> Decimal:
    count = round(value / Fraction(MONEY_QUANTUM))
    return _EXACT.multiply(Decimal(count), MONEY_QUANTUM)


def _tail_size(window: int, alpha: Decimal) -> int:
    """``k = ceil(W x (1 - alpha))``, exactly."""
    if not _finite_decimal(alpha) or not Decimal(0) < alpha < Decimal(1):
        raise _failure("alpha lies in (0, 1)")
    return math.ceil(window * (1 - Fraction(alpha)))


@dataclass(frozen=True, slots=True)
class _Tail:
    value: Fraction
    k: int
    days: tuple[int, ...]
    components: dict[CoinKey, Fraction]


def _fhs_tail(
    scenarios: ScenarioSet, exposures: Mapping[CoinKey, Fraction], alpha: Decimal
) -> _Tail:
    window = len(scenarios.days)
    if window == 0:
        if any(exposures.values()):
            raise _unavailable("no scenario day for an exposure")
        return _Tail(value=Fraction(0), k=0, days=(), components={})
    k = _tail_size(window, alpha)
    columns = [
        (index, exposures[coin])
        for index, coin in enumerate(scenarios.coins)
        if exposures.get(coin)
    ]
    rows = [[Fraction(move) for move in row] for row in scenarios.moves]
    losses = [-sum((n * row[i] for i, n in columns), Fraction(0)) for row in rows]
    order = sorted(range(window), key=lambda t: (-losses[t], scenarios.days[t]))[:k]
    components = {
        scenarios.coins[i]: sum((-n * rows[t][i] for t in order), Fraction(0)) / k
        for i, n in columns
    }
    return _Tail(
        value=sum((losses[t] for t in order), Fraction(0)) / k,
        k=k,
        days=tuple(scenarios.days[t] for t in order),
        components=components,
    )


@dataclass(frozen=True, slots=True)
class CvarResult:
    """The FHS CVaR of a book (USD, rounded up), its tail size ``k`` and window, the tail days
    (worst first) and the Euler components (USD, nearest quantum; they sum to the CVaR within one
    quantum per coin)."""

    cvar: Decimal
    k: int
    window: int
    tail_days: tuple[int, ...]
    components: Mapping[CoinKey, Decimal]


def _scenario_exposures(
    scenarios: ScenarioSet, exposures: Mapping[CoinKey, Decimal]
) -> dict[CoinKey, Fraction]:
    result = {coin: _exposure(value) for coin, value in exposures.items()}
    if any(coin not in scenarios.coins for coin, value in result.items() if value):
        raise _unavailable("an exposure in a coin without scenarios")
    return result


def portfolio_cvar(
    scenarios: ScenarioSet, exposures: Mapping[CoinKey, Decimal], *, alpha: Decimal
) -> CvarResult:
    """The mean of the ``k = ceil(W x (1 - alpha))`` worst scenario losses of a book (plan R5).

    ``exposures`` are signed USD notionals per coin (long above zero); the loss of day t is
    ``-sum(N_i x move_ti)``; ties are broken by date (the earlier day first). The Euler component
    of a coin is its mean loss over the tail days.

    Raises:
        StatsError: STATS_UNAVAILABLE for an exposure in a coin without scenarios; CALC_FAILURE
            for alpha outside (0, 1).
    """
    tail = _fhs_tail(scenarios, _scenario_exposures(scenarios, exposures), alpha)
    return CvarResult(
        cvar=_money_up(tail.value),
        k=tail.k,
        window=len(scenarios.days),
        tail_days=tail.days,
        components=MappingProxyType(
            {coin: _money_nearest(value) for coin, value in sorted(tail.components.items())}
        ),
    )


@dataclass(frozen=True, slots=True)
class CvarUsed:
    """``used = max(FHS, normal floor) + add-on`` (plan R5, D-18), each in USD rounded up."""

    fhs: CvarResult
    normal_floor: Decimal
    addon: Decimal
    used: Decimal


def _normal_multiplier(method: RiskMethod) -> Fraction:
    row = NORMAL_CVAR_MULTIPLIERS.get(method.cvar_alpha)
    if row is None:
        raise _failure("no normal CVaR multiplier for this alpha")
    return Fraction(method.cvar_tail_multiplier) * Fraction(row)


def _square_root(value: Fraction) -> Fraction:
    if value <= 0:
        return Fraction(0)
    number = _ROOT.divide(Decimal(value.numerator), Decimal(value.denominator))
    return Fraction(_ROOT.sqrt(number))


@dataclass(frozen=True, slots=True)
class _UsedParts:
    tail: _Tail
    normal: Fraction
    addon: Fraction

    @property
    def used(self) -> Fraction:
        return max(self.tail.value, self.normal) + self.addon


def _used_parts(
    scenarios: ScenarioSet,
    matrix: CorrelationMatrix,
    exposures: Mapping[CoinKey, Fraction],
    method: RiskMethod,
) -> _UsedParts:
    unknown = [
        coin
        for coin, value in exposures.items()
        if value and coin not in scenarios.coins and coin not in scenarios.short_history
    ]
    if unknown:
        raise _unavailable("an exposure in a coin without statistics")
    multiplier = _normal_multiplier(method)
    scaled = {c: abs(v) * Fraction(scenarios.sigmas[c]) for c, v in exposures.items() if v}
    longs = {c: v for c, v in scaled.items() if c in scenarios.coins}
    shorts = {c: v for c, v in scaled.items() if c in scenarios.short_history}
    tail = _fhs_tail(
        scenarios, {c: v for c, v in exposures.items() if c in scenarios.coins}, method.cvar_alpha
    )
    spread = sum(
        (
            first * second * Fraction(matrix.rho(a, b))
            for a, first in longs.items()
            for b, second in longs.items()
        ),
        Fraction(0),
    )
    return _UsedParts(
        tail=tail,
        normal=multiplier * _square_root(spread),
        addon=multiplier * sum(shorts.values(), Fraction(0)),
    )


def cvar_used(
    scenarios: ScenarioSet,
    matrix: CorrelationMatrix,
    exposures: Mapping[CoinKey, Decimal],
    *,
    method: RiskMethod,
) -> CvarUsed:
    """The CVaR the engine budgets (plan R5): ``max(FHS, 1.4 x 2.3378 x sigma_p)`` over the
    long-history coins, plus the D-18 add-on ``1.4 x 2.3378 x |N| x sigma_now`` of each
    short-history coin (rho 1, no diversification). ``sigma_p`` counts every pair of long-history
    coins at ``+rho_used`` on absolute notionals (no hedge credit).

    Raises:
        StatsError: STATS_UNAVAILABLE for an exposure in a coin without statistics or a pair the
            matrix does not hold; CALC_FAILURE for an alpha without a normal multiplier.
    """
    parts = _used_parts(
        scenarios,
        matrix,
        {coin: _exposure(value) for coin, value in exposures.items()},
        method,
    )
    fhs = CvarResult(
        cvar=_money_up(parts.tail.value),
        k=parts.tail.k,
        window=len(scenarios.days),
        tail_days=parts.tail.days,
        components=MappingProxyType(
            {coin: _money_nearest(value) for coin, value in sorted(parts.tail.components.items())}
        ),
    )
    return CvarUsed(
        fhs=fhs,
        normal_floor=_money_up(parts.normal),
        addon=_money_up(parts.addon),
        used=_money_up(parts.used),
    )


@dataclass(frozen=True, slots=True)
class CvarModel:
    """What ``max_add_under_cvar`` evaluates a book with."""

    scenarios: ScenarioSet
    matrix: CorrelationMatrix
    method: RiskMethod


@dataclass(frozen=True, slots=True, kw_only=True)
class CvarCandidate:
    """The position to add: its coin and side, the USD notional of one unit of quantity, the
    quantity step and the largest quantity the other caps allow."""

    coin: CoinKey
    side: PositionDirection
    unit_notional: Decimal
    step: Decimal
    upper: Decimal


def max_add_under_cvar(
    model: CvarModel,
    exposures: Mapping[CoinKey, Decimal],
    candidate: CvarCandidate,
    *,
    budget: Decimal,
) -> Decimal:
    """The largest quantity of ``candidate`` whose book keeps ``cvar_used <= budget`` (plan R5).

    0 when the book is already over the budget; ``upper`` (floored to the step) when it fits;
    otherwise 40 deterministic bisection steps on [0, upper], then the feasible end floored to the
    step, raised by one step when that step still fits (a feasible end exactly on the grid, which
    the bisection only approaches from below). The feasible quantities are an interval from 0
    (CVaR is convex in the position), so the answer is the largest fitting multiple of the step
    whenever ``upper / step <= 2^40``.

    Raises:
        ValueError: a side that is not LONG or SHORT, a unit notional or step not above zero, a
            negative upper bound or budget.
        StatsError: as ``cvar_used``.
    """
    sign = _SIGNS.get(candidate.side)
    unit, step, upper = (
        _exposure(candidate.unit_notional),
        _exposure(candidate.step),
        _exposure(candidate.upper),
    )
    limit = _exposure(budget)
    if sign is None or unit <= 0 or step <= 0 or upper < 0 or limit < 0:
        raise ValueError("a LONG or SHORT candidate with a positive unit and step, and a budget")
    base = {coin: _exposure(value) for coin, value in exposures.items()}

    def fits(quantity: Fraction) -> bool:
        book = dict(base)
        book[candidate.coin] = book.get(candidate.coin, Fraction(0)) + sign * quantity * unit
        parts = _used_parts(model.scenarios, model.matrix, book, model.method)
        return _money_up(parts.used) <= budget

    if not fits(Fraction(0)):
        return Decimal(0)
    low, high = Fraction(0), upper
    if not fits(high):
        for _ in range(BISECTION_STEPS):
            middle = (low + high) / 2
            if fits(middle):
                low = middle
            else:
                high = middle
    else:
        low = high
    steps = math.floor(low / step)
    # the bisection only approaches a boundary that lies exactly on the grid (the feasible end
    # itself fits): the next step up is tried, so the answer is maximal on the step grid
    if (steps + 1) * step <= upper and fits((steps + 1) * step):
        steps += 1
    return _EXACT.multiply(Decimal(steps), candidate.step)


# ---------------------------------------------------------------------------------------------
# Stress
# ---------------------------------------------------------------------------------------------


def crash_move(coin: CoinKey) -> Decimal | None:
    """The largest crash-day move of ``coin`` (``CRASH_DAYS``), or None when it has no row."""
    moves = [day[coin] for day in CRASH_DAYS.values() if coin in day]
    return max(moves) if moves else None


def stress_floor(family: ContractFamily, underlying: UnderlyingKind, method: RiskMethod) -> Decimal:
    """The family floor of the stress move (plan section 5): crypto for every crypto family; for
    TradFi by underlying (equity including HK, KR and CN, commodity, FX, PREMARKET).

    Raises:
        ValueError: the UNKNOWN family, or a TradFi contract on an underlying without a floor.
    """
    if not _known(family):
        raise ValueError("a stress floor needs a known family")
    if family is not ContractFamily.TRADIFI_PERPETUAL:
        return method.stress_floor_crypto
    name = _TRADFI_FLOORS.get(underlying)
    if name is None:
        raise ValueError("no stress floor for this TradFi underlying")
    value: Decimal = getattr(method, name)
    return value


def worst_adverse_move(
    bars: Sequence[Candle], side: PositionDirection, *, window: int
) -> Decimal | None:
    """The worst 1-day adverse move of the newest ``window`` day pairs: ``1 - low / previous
    close`` for a long, ``high / previous close - 1`` for a short, rounded up to
    ``RATIO_QUANTUM``; None without a pair of adjacent days."""
    sign = _SIGNS.get(side)
    if sign is None:
        raise ValueError("a side is LONG or SHORT")
    worst: Fraction | None = None
    pairs = list(pairwise(bars))[-window:] if window > 0 else []
    for earlier, later in pairs:
        if later.open_time_ms - earlier.open_time_ms != _DAY_MS or earlier.close <= 0:
            continue
        previous = Fraction(earlier.close)
        if sign > 0:
            move = 1 - Fraction(later.low) / previous
        else:
            move = Fraction(later.high) / previous - 1
        worst = max(move, Fraction(0)) if worst is None else max(worst, move)
    if worst is None:
        return None
    count = math.ceil(worst / Fraction(RATIO_QUANTUM))
    return _EXACT.multiply(Decimal(count), RATIO_QUANTUM)


def stress_move(
    series: CoinSeries, side: PositionDirection, *, clock: BarClock, method: RiskMethod
) -> Decimal:
    """The stress move of a position (plan R5): the largest of the worst 1-day adverse move of the
    newest ``risk.inv.cvar_max_days`` days, the crash constant of the coin and the family floor.

    Raises:
        StatsError: STATS_UNAVAILABLE for a 1d series with a forming bar, a gap or bars that are
            not trade prices.
        ValueError: as ``stress_floor``.
    """
    fault = _shape_fault(series.bars_1d, Timeframe.D1, clock)
    if fault is not None:
        raise _unavailable(f"the 1d series of {series.coin} is {fault}")
    measured = (
        worst_adverse_move(series.bars_1d, side, window=method.cvar_max_days),
        crash_move(series.coin),
    )
    floor = stress_floor(series.family, series.underlying, method)
    return max([floor, *(term for term in measured if term is not None)])


@dataclass(frozen=True, slots=True, kw_only=True)
class StressPosition:
    """One position of the stress loss: its absolute USD notional, stress move, margin type,
    leverage and the fees of closing it."""

    notional: Decimal
    move: Decimal
    margin_type: MarginType
    leverage: int
    fees: Decimal


def position_stress_loss(position: StressPosition) -> Decimal:
    """``W = min(|N| x s, |N| / L) + fees`` under ISOLATED (the posted margin bounds the loss) and
    ``|N| x s + fees`` under CROSSED, rounded up to ``MONEY_QUANTUM`` (plan R5).

    Raises:
        ValueError: a negative or non-finite amount, a leverage below 1, another margin type.
    """
    notional, move, fees = (
        _exposure(position.notional),
        _exposure(position.move),
        _exposure(position.fees),
    )
    leverage = position.leverage
    if notional < 0 or move < 0 or fees < 0:
        raise ValueError("a notional, a move and fees are not negative")
    if not _whole(leverage, 1):
        raise ValueError("the leverage is an integer of at least 1")
    if position.margin_type is MarginType.ISOLATED:
        return _money_up(min(notional * move, notional / leverage) + fees)
    if position.margin_type is MarginType.CROSSED:
        return _money_up(notional * move + fees)
    raise ValueError("a stress loss is ISOLATED or CROSSED")


def stress_loss(positions: Sequence[StressPosition]) -> Decimal:
    """The book's stress loss, the sum of each position's ``position_stress_loss``."""
    total = Decimal(0)
    for position in positions:
        total = _EXACT.add(total, position_stress_loss(position))
    return total
