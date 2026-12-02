"""LE1 deterministic Decimal statistics; no policy writer or trading authority (L0).

Learning PLAN5.2/LE1: decay/Kish, cluster and Newey-West corrections, fixed-n0 shrinkage,
Wilson intervals and fixed-sample design. Estimates are not LOOSEN gates. Missing or
unidentifiable variance/effective sample size stays None, not zero evidence.
LEARN_CTX is prec34/ROUND_HALF_EVEN with fatal arithmetic/float traps; external values
are quantized1e-12. No float, host clock, entropy, numpy or trader imports.
"""

from collections import deque
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from decimal import (
    ROUND_CEILING,
    ROUND_HALF_EVEN,
    Context,
    Decimal,
    DivisionByZero,
    FloatOperation,
    InvalidOperation,
    Overflow,
    localcontext,
)
from typing import Final

from trader_domain.lab_vocab import INT64_MAX

D = Decimal
LEARN_CTX: Final = Context(
    prec=34,
    rounding=ROUND_HALF_EVEN,
    traps=[DivisionByZero, InvalidOperation, Overflow, FloatOperation],
)
OUTPUT_QUANTUM: Final = D("1e-12")
Z90: Final = D("1.2816")
_WINSOR_LOW: Final = D("-3")
_WINSOR_HIGH: Final = D("3")
_MIN_VARIANCE_COUNT: Final = 2
_MIN_CLUSTER_COUNT: Final = 2
_MIN_META_CELLS: Final = 2
_HALF: Final = D("0.5")
_TWO: Final = D(2)
_DAY_NS: Final = 86_400_000_000_000
_MAX_REF_CHARS: Final = 160
_PI: Final = D("3.141592653589793238462643383279503")
_CDF_TERMS: Final = 256
_CDF_SERIES_STOP: Final = D("1e-33")
_CDF_SPLIT: Final = D(3)
_INVERSE_LIMIT: Final = D(16)
_BISECTION_STEPS: Final = 128


def native_decimal(value: Decimal) -> Decimal:
    """Finite native Decimal; official numeric text decoding belongs outside this kernel."""
    if type(value) is not Decimal:
        raise TypeError("learning arithmetic requires native Decimal, never float/bool/text")
    if not value.is_finite():
        raise ValueError("learning arithmetic requires finite Decimal")
    return value


def quantize(value: Decimal) -> Decimal:
    with localcontext(LEARN_CTX):
        return native_decimal(value).quantize(OUTPUT_QUANTUM)


def _count(value: int, *, minimum: int = 0) -> None:
    if type(value) is not int or not minimum <= value <= INT64_MAX:
        raise ValueError("learning count/time must be an exact integer in range")


def winsor(
    value: Decimal, *, lower: Decimal = _WINSOR_LOW, upper: Decimal = _WINSOR_HIGH
) -> Decimal:
    value, lower, upper = map(native_decimal, (value, lower, upper))
    if lower > upper:
        raise ValueError("winsor lower bound exceeds upper bound")
    return quantize(min(upper, max(lower, value)))


@dataclass(frozen=True, slots=True)
class Observation:
    at_ns: int
    sample_ref: str
    value: Decimal

    def __post_init__(self) -> None:
        _count(self.at_ns)
        native_decimal(self.value)
        if type(self.sample_ref) is not str or not 0 < len(self.sample_ref) <= _MAX_REF_CHARS:
            raise ValueError("observation requires a bounded explicit source reference")


@dataclass(frozen=True, slots=True)
class MomentEstimate:
    count: int
    mean: Decimal | None
    variance: Decimal | None
    kish: Decimal | None
    weight_sum: Decimal
    weight_square_sum: Decimal


class _Window:
    def __init__(self, window_ns: int | None) -> None:
        self.window_ns = window_ns
        self.queue: deque[Observation] = deque()
        self.count = 0
        self.w = self.w2 = self.wx = self.wxx = D(0)

    def capacity(self, now_ns: int, maximum: int) -> None:
        if self.window_ns is None:
            return
        if len(self.queue) >= maximum and self.queue[0].at_ns >= now_ns - self.window_ns:
            raise ValueError("learning window capacity exhausted; no observations discarded")

    def advance(self, *, now_ns: int, factor: Decimal, half_life_ns: int) -> None:
        self.w *= factor
        self.w2 *= factor * factor
        self.wx *= factor
        self.wxx *= factor
        if self.window_ns is not None:
            while self.queue and self.queue[0].at_ns < now_ns - self.window_ns:
                old = self.queue.popleft()
                weight = (-(D(now_ns - old.at_ns) / D(half_life_ns)) * _TWO.ln()).exp()
                self.w -= weight
                self.w2 -= weight * weight
                self.wx -= weight * old.value
                self.wxx -= weight * old.value * old.value
                self.count -= 1
        if not self.count:
            self.w = self.w2 = self.wx = self.wxx = D(0)

    def append(self, item: Observation) -> None:
        if self.window_ns is not None:
            self.queue.append(item)
        self.count += 1
        self.w += 1
        self.w2 += 1
        self.wx += item.value
        self.wxx += item.value * item.value

    def estimate(self) -> MomentEstimate:
        if self.w <= 0 or self.w2 <= 0:
            return MomentEstimate(self.count, None, None, None, D(0), D(0))
        mean = self.wx / self.w
        denominator = self.w - self.w2 / self.w
        numerator = self.wxx - self.wx * self.wx / self.w
        if numerator < -OUTPUT_QUANTUM:
            raise ValueError("invalid weighted variance state")
        variance = max(D(0), numerator) / denominator if denominator > 0 else None
        return MomentEstimate(
            self.count,
            quantize(mean),
            quantize(variance) if variance is not None else None,
            quantize(self.w * self.w / self.w2),
            quantize(self.w),
            quantize(self.w2),
        )


class DecayedMoments:
    """Three actual timestamp windows, with O(1) decayed sufficient statistics.

    Finite windows keep only their window buffer for subtraction, not a data-retention
    policy. The raw learning store remains the record owner. Capacity is explicit and
    fails closed. Equal timestamps must be source-sorted; build canonicalizes a batch.
    """

    def __init__(
        self,
        *,
        half_life_ns: int,
        max_window_observations: int,
        medium_ns: int = 90 * _DAY_NS,
        recent_ns: int = 14 * _DAY_NS,
    ) -> None:
        for number in (half_life_ns, max_window_observations, medium_ns, recent_ns):
            _count(number, minimum=1)
        if medium_ns <= recent_ns:
            raise ValueError("medium window must exceed recent window")
        self.half_life_ns = half_life_ns
        self.maximum = max_window_observations
        self.windows = (_Window(None), _Window(medium_ns), _Window(recent_ns))
        self.last_key: tuple[int, str] | None = None
        self.now_ns: int | None = None

    @classmethod
    def build(
        cls,
        observations: Iterable[Observation],
        *,
        now_ns: int,
        half_life_ns: int,
        max_window_observations: int,
    ) -> "DecayedMoments":
        state = cls(half_life_ns=half_life_ns, max_window_observations=max_window_observations)
        for item in sorted(observations, key=lambda item: (item.at_ns, item.sample_ref)):
            state.update(item)
        state.advance(now_ns)
        return state

    def advance(self, now_ns: int) -> None:
        _count(now_ns)
        if self.now_ns is not None and now_ns < self.now_ns:
            raise ValueError("learning exchange time regressed")
        with localcontext(LEARN_CTX):
            factor = (
                D(1)
                if self.now_ns is None
                else (-(D(now_ns - self.now_ns) / D(self.half_life_ns)) * _TWO.ln()).exp()
            )
            for window in self.windows:
                window.advance(
                    now_ns=now_ns,
                    factor=D(1) if window.window_ns is None else factor,
                    half_life_ns=self.half_life_ns,
                )
        self.now_ns = now_ns

    def update(self, item: Observation) -> None:
        if type(item) is not Observation:
            raise TypeError("native Observation required")
        item = Observation(item.at_ns, item.sample_ref, winsor(item.value))
        key = (item.at_ns, item.sample_ref)
        if self.last_key is not None and key <= self.last_key:
            raise ValueError("observations require distinct canonical time/source order")
        for window in self.windows:
            window.capacity(item.at_ns, self.maximum)
        self.advance(item.at_ns)
        with localcontext(LEARN_CTX):
            for window in self.windows:
                window.append(item)
        self.last_key = key

    def snapshot(self) -> tuple[MomentEstimate, MomentEstimate, MomentEstimate]:
        with localcontext(LEARN_CTX):
            long, medium, recent = (window.estimate() for window in self.windows)
            return long, medium, recent


def _values(values: Sequence[Decimal]) -> tuple[Decimal, ...]:
    return tuple(native_decimal(value) for value in values)


def design_effect(values: Sequence[Decimal], clusters: Sequence[str]) -> Decimal | None:
    """Cluster-robust/intercept iid variance ratio, floored1; one cluster stays unknown."""
    observations = _values(values)
    if len(observations) != len(clusters) or any(
        type(key) is not str or not key for key in clusters
    ):
        raise ValueError("cluster identities match every actual observation")
    groups: dict[str, Decimal] = {}
    if len(observations) < _MIN_VARIANCE_COUNT or len(set(clusters)) < _MIN_CLUSTER_COUNT:
        return None
    with localcontext(LEARN_CTX):
        n = D(len(observations))
        mean = sum(observations, D(0)) / n
        denominator = sum(((value - mean) ** 2 for value in observations), D(0))
        if denominator == 0:
            return D(1)
        for value, key in zip(observations, clusters, strict=True):
            groups[key] = groups.get(key, D(0)) + value - mean
        g = D(len(groups))
        numerator = sum((groups[key] ** 2 for key in sorted(groups)), D(0))
        return quantize(max(D(1), g / (g - 1) * (n - 1) / n * numerator / denominator))


def hac_factor(values: Sequence[Decimal], *, lags: int | None) -> Decimal | None:
    """Bartlett/Newey-West correction; missing overlap lag remains unknown."""
    observations = _values(values)
    if lags is None:
        return None
    _count(lags)
    if len(observations) < _MIN_VARIANCE_COUNT or lags >= len(observations):
        return None
    if lags == 0:
        return D(1)
    with localcontext(LEARN_CTX):
        n = D(len(observations))
        mean = sum(observations, D(0)) / n
        residuals = tuple(value - mean for value in observations)
        gamma0 = sum((value * value for value in residuals), D(0)) / n
        if gamma0 == 0:
            return D(1)
        estimate = gamma0
        for lag in range(1, lags + 1):
            covariance = (
                sum(
                    (
                        residuals[index] * residuals[index - lag]
                        for index in range(lag, len(residuals))
                    ),
                    D(0),
                )
                / n
            )
            estimate += 2 * (1 - D(lag) / D(lags + 1)) * covariance
        return quantize(max(D(1), estimate / gamma0))


def n_eff(
    weights: Sequence[Decimal], *, deff: Decimal | None, hac: Decimal | None
) -> Decimal | None:
    values = _values(weights)
    if any(value < 0 for value in values):
        raise ValueError("Kish weights cannot be negative")
    if deff is None or hac is None or not values:
        return None
    deff, hac = native_decimal(deff), native_decimal(hac)
    if deff < 1 or hac < 1:
        raise ValueError("dependence factors cannot increase Kish evidence")
    with localcontext(LEARN_CTX):
        total = sum(values, D(0))
        squares = sum((value * value for value in values), D(0))
        return None if squares == 0 else quantize(total * total / squares / deff / hac)


@dataclass(frozen=True, slots=True)
class PriorEstimate:
    n0: Decimal
    tau_squared: Decimal | None
    used_default: bool


def dersimonian_laird_n0(
    means: Sequence[Decimal],
    variances: Sequence[Decimal],
    *,
    within_variance: Decimal,
    minimum: Decimal,
    maximum: Decimal,
    fallback: Decimal,
) -> PriorEstimate:
    """Display-only DL diagnostic; never supplies n0 for decisions or ranking."""
    values, variance = _values(means), _values(variances)
    within_variance, minimum, maximum, fallback = map(
        native_decimal, (within_variance, minimum, maximum, fallback)
    )
    if (
        len(values) != len(variance)
        or within_variance < 0
        or not 0 < minimum <= fallback <= maximum
    ):
        raise ValueError("DL inputs and explicit prior bounds are inconsistent")
    if len(values) < _MIN_META_CELLS or any(value <= 0 for value in variance):
        return PriorEstimate(quantize(fallback), None, used_default=True)
    with localcontext(LEARN_CTX):
        weights = tuple(1 / value for value in variance)
        total = sum(weights, D(0))
        mean = sum((w * x for w, x in zip(weights, values, strict=True)), D(0)) / total
        q = sum((w * (x - mean) ** 2 for w, x in zip(weights, values, strict=True)), D(0))
        c = total - sum((w * w for w in weights), D(0)) / total
        tau = max(D(0), (q - D(len(values) - 1)) / c)
        n0 = maximum if tau == 0 else min(maximum, max(minimum, within_variance / tau))
        return PriorEstimate(quantize(n0), quantize(tau), used_default=False)


@dataclass(frozen=True, slots=True)
class ShrunkEstimate:
    mean: Decimal
    standard_error: Decimal


def shrink(
    mean: Decimal, sd: Decimal, effective_n: Decimal, parent_mean: Decimal, n0: Decimal
) -> ShrunkEstimate:
    """Shrink a cell estimate toward its parent with the one fixed prior strength ``n0``.

    Learning AMENDMENT LE-DESIGN/5.2-SHRINK: callers pass ``learn.shrink.n0_default`` (180) for
    estimates, ranking and m_regime; no n0 is estimated from the data.
    """
    mean, sd, effective_n, parent_mean, n0 = map(
        native_decimal, (mean, sd, effective_n, parent_mean, n0)
    )
    if sd < 0 or effective_n < 0 or n0 <= 0:
        raise ValueError("shrinkage requires nonnegative sample information and a positive prior")
    with localcontext(LEARN_CTX):
        denominator = effective_n + n0
        return ShrunkEstimate(
            quantize((effective_n * mean + n0 * parent_mean) / denominator),
            quantize(sd / denominator.sqrt()),
        )


@dataclass(frozen=True, slots=True)
class Bounds:
    lower: Decimal
    upper: Decimal


def bounds(mean: Decimal, standard_error: Decimal, *, z: Decimal = Z90) -> Bounds:
    mean, standard_error, z = map(native_decimal, (mean, standard_error, z))
    if standard_error < 0 or z <= 0:
        raise ValueError("confidence width requires nonnegative error and positive z")
    with localcontext(LEARN_CTX):
        width = z * standard_error
        return Bounds(quantize(mean - width), quantize(mean + width))


def wilson(successes: int, total: int, *, z: Decimal = Z90) -> Bounds | None:
    _count(successes)
    _count(total)
    z = native_decimal(z)
    if successes > total or z <= 0:
        raise ValueError("Wilson count or z is invalid")
    if total == 0:
        return None
    with localcontext(LEARN_CTX):
        n = D(total)
        p = D(successes) / n
        z2 = z * z
        denominator = 1 + z2 / n
        center = (p + z2 / (2 * n)) / denominator
        width = z * ((p * (1 - p) + z2 / (4 * n)) / n).sqrt() / denominator
        return Bounds(quantize(max(D(0), center - width)), quantize(min(D(1), center + width)))


def _normal_tail(z: Decimal) -> Decimal:
    """Positive standard-normal tail: Taylor near0, Laplace continued fraction past3."""
    with localcontext(LEARN_CTX):
        if z < _CDF_SPLIT:
            term = z
            series = z
            for index in range(1, _CDF_TERMS):
                term *= z * z / D(2 * index + 1)
                series += term
                if term.copy_abs() < _CDF_SERIES_STOP:
                    break
            return _HALF - (-z * z / 2).exp() * series / (_TWO * _PI).sqrt()
        denominator = z
        for index in range(_CDF_TERMS, 0, -1):
            denominator = z + D(index) / denominator
        return (-z * z / 2).exp() / (_TWO * _PI).sqrt() / denominator


def normal_quantile(probability: Decimal) -> Decimal:
    probability = native_decimal(probability)
    if not 0 < probability < 1:
        raise ValueError("normal probability lies strictly between0and1")
    with localcontext(LEARN_CTX):
        tail = min(probability, 1 - probability)
        if tail < _normal_tail(_INVERSE_LIMIT):
            raise ValueError("normal probability exceeds the explicit numerical search domain")
        low, high = D(0), _INVERSE_LIMIT
        for _ in range(_BISECTION_STEPS):
            mid = (low + high) / 2
            if _normal_tail(mid) > tail:
                low = mid
            else:
                high = mid
        result = (low + high) / 2
        return quantize(-result if probability < _HALF else result)


def n_required_fixed(mu: Decimal, sd: Decimal, alpha: Decimal, power: Decimal) -> int | None:
    """One-sided fixed-N planning diagnostic, never an anytime gate or calendar wait."""
    mu, sd, alpha, power = map(native_decimal, (mu, sd, alpha, power))
    if not 0 < alpha < _HALF or not _HALF < power < 1 or sd < 0:
        raise ValueError("fixed-N alpha/power/sd are outside their defined domain")
    if mu <= 0 or sd == 0:
        return None
    with localcontext(LEARN_CTX):
        z = normal_quantile(1 - alpha) + normal_quantile(power)
        return int(((z * sd / mu) ** 2).to_integral_value(rounding=ROUND_CEILING))


def conservative_mean(long_mean: Decimal | None, decayed_mean: Decimal | None) -> Decimal | None:
    """LR35 sign disagreement uses the estimate nearer0; missing history stays unknown."""
    if long_mean is None or decayed_mean is None:
        return None
    long_mean, decayed_mean = map(native_decimal, (long_mean, decayed_mean))
    if (
        long_mean == 0
        or decayed_mean == 0
        or (long_mean < 0 < decayed_mean)
        or (decayed_mean < 0 < long_mean)
    ):
        return quantize(min((long_mean, decayed_mean), key=lambda value: value.copy_abs()))
    return quantize(decayed_mean)


def normal_cdf(z: Decimal) -> Decimal:
    """Standard-normal CDF at the LE1 output precision, not an exact real probability.

    Reuse the existing tail evaluator. Finite extreme inputs round to0/1 at1e-12;
    comparison precedes multiplication, so huge finite exponents never overflow.
    Only native Decimal enters this math API; record JSON decoding is separate.
    """
    z = native_decimal(z)
    if z.copy_abs() >= _INVERSE_LIMIT:
        return quantize(D(1) if z > 0 else D(0))
    with localcontext(LEARN_CTX):
        tail = _normal_tail(z.copy_abs())
        return quantize(tail if z < 0 else 1 - tail)
