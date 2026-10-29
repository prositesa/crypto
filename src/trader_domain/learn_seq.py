"""LE1 sequential Decimal statistics; data, never governance/actor admission (L0).

Primary: arxiv2010.09686v7 Theorem2/eq13-15 (EB), PMLR238xu24a Theorem1(e-LOND),
Howard arxiv1810.08240v9 eq14 (normal mixture, diagnostic only). EbEProcess assumes
[0,1] observations with the conditional null mean; parsing/hashing cannot establish this.
Normal-mixture estimates with an observed sd are NOT a coverage guarantee or a gate.
No clocks, entropy, numpy, float, I/O or trader imports.
"""

from dataclasses import dataclass, replace
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal, InvalidOperation, localcontext
from functools import lru_cache
from typing import Final

from trader_domain.lab_vocab import INT64_MAX
from trader_domain.learn_stats import LEARN_CTX, OUTPUT_QUANTUM, Bounds, native_decimal, quantize

D = Decimal
CUSUM_CLIP_RATIO: Final = D("0.5")
"""inv.learn.cusum_clip_ratio (class C, PLAN section 7): one standardised increment is clipped
to +/- h x this ratio, so with the FIR start h/2 one observation never reaches h (LE1)."""
_SIEGMUND_CORRECTION: Final = D("1.166")
_LEVEL_CACHE: Final = 64
_ZERO: Final = D(0)
_ONE: Final = D(1)
_HALF: Final = D("0.5")
_QUARTER: Final = D("0.25")
_DEFAULT_CAP: Final = D("0.75")
_SERIES_LIMIT: Final = 256
_SERIES_SMALL: Final = D("0.01")
_SERIES_TOLERANCE: Final = D("1e-40")
_SEARCH_STEPS: Final = 128
_OUTPUT_PLACES: Final = 12


def _integer(value: int) -> None:
    if type(value) is not int or not 0 <= value <= INT64_MAX:
        raise ValueError("sequential observation count must be a nonnegative int64")


@lru_cache(maxsize=_LEVEL_CACHE)
def _ln_inverse(level: Decimal, numerator: int) -> Decimal:
    """ln(numerator/level) in LEARN_CTX. Pure and correctly rounded, so memoising the few alpha
    levels in use changes no bit; it only spares two Decimal logarithms per observation."""
    with localcontext(LEARN_CTX):
        return (D(numerator) / level).ln()


def _expm1_minus_x(value: Decimal) -> Decimal:
    if value.copy_abs() >= _SERIES_SMALL:
        return value.exp() - value - 1
    term = value * value / 2
    total = term
    for index in range(3, _SERIES_LIMIT):
        term *= value / D(index)
        total += term
        if term.copy_abs() <= total.copy_abs() * _SERIES_TOLERANCE:
            return total
    raise ArithmeticError("Siegmund series did not converge")


def siegmund_arl(drift: Decimal, h: Decimal) -> Decimal:
    drift, h = map(native_decimal, (drift, h))
    if h < 0:
        raise ValueError("CUSUM threshold cannot be negative")
    with localcontext(LEARN_CTX):
        b = h + _SIEGMUND_CORRECTION
        result = b * b if drift == 0 else _expm1_minus_x(-2 * drift * b) / (2 * drift * drift)
        return quantize(result)


def h_for_arl0(k: Decimal, target: Decimal) -> Decimal:
    k, target = map(native_decimal, (k, target))
    if k <= 0 or target <= siegmund_arl(-k, D(0)):
        raise ValueError("positive CUSUM reference and a feasible ARL0 target are required")
    with localcontext(LEARN_CTX):
        low, high = D(0), D(1)
        for _ in range(_SEARCH_STEPS):
            if siegmund_arl(-k, high) >= target:
                break
            high *= 2
        else:
            raise ArithmeticError("CUSUM threshold could not be bracketed")
        for _ in range(_SEARCH_STEPS):
            mid = (low + high) / 2
            if siegmund_arl(-k, mid) < target:
                low = mid
            else:
                high = mid
        return high.quantize(OUTPUT_QUANTUM, rounding=ROUND_CEILING)


@dataclass(frozen=True, slots=True)
class CusumState:
    reference_mean: Decimal
    sigma_ref: Decimal
    k: Decimal
    h: Decimal
    upper: bool
    score: Decimal = _ZERO
    observations: int = 0

    def __post_init__(self) -> None:
        for value in (self.reference_mean, self.sigma_ref, self.k, self.h, self.score):
            native_decimal(value)
        _integer(self.observations)
        if (
            self.sigma_ref < _HALF
            or self.k <= 0
            or self.h <= 0
            or self.score < 0
            or type(self.upper) is not bool
        ):
            raise ValueError("invalid native CUSUM state")
        with localcontext(LEARN_CTX):
            if self.observations == 0 and self.score not in (_ZERO, quantize(self.h / 2)):
                raise ValueError("inconsistent zero-observation CUSUM state")
            # FIR start (Lucas-Crosier h/2) plus at most one clipped increment per observation.
            maximum_score = (
                self.h / 2
                + OUTPUT_QUANTUM
                + D(self.observations)
                * (max(_ZERO, self.h * CUSUM_CLIP_RATIO - self.k) + OUTPUT_QUANTUM)
            )
            if self.score > maximum_score:
                raise ValueError("CUSUM state exceeds its clipped-increment bound")

    @classmethod
    def register(
        cls,
        *,
        mu_ref: Decimal,
        mu_bad: Decimal,
        sigma_ref: Decimal,
        arl0: Decimal,
        upper: bool = False,
        fir: bool = False,
    ) -> "CusumState":
        mu_ref, mu_bad, sigma_ref, arl0 = map(native_decimal, (mu_ref, mu_bad, sigma_ref, arl0))
        upper_value: object = upper
        fir_value: object = fir
        if (
            mu_bad >= mu_ref
            or sigma_ref < 0
            or type(upper_value) is not bool
            or type(fir_value) is not bool
        ):
            raise ValueError(
                "CUSUM registration requires a real adverse shift and native direction"
            )
        with localcontext(LEARN_CTX):
            sigma = max(_HALF, sigma_ref)
            k = (mu_ref - mu_bad) / (2 * sigma)
            h = h_for_arl0(k, arl0)
            return cls(
                mu_bad if upper else mu_ref, sigma, k, h, upper, quantize(h / 2) if fir else D(0)
            )

    def update(self, value: Decimal) -> "CusumState":
        value = native_decimal(value)
        _integer(self.observations + 1)
        with localcontext(LEARN_CTX):
            band = self.sigma_ref * self.h * CUSUM_CLIP_RATIO
            clipped_value = min(self.reference_mean + band, max(self.reference_mean - band, value))
            standardized = (clipped_value - self.reference_mean) / self.sigma_ref
            increment = standardized if self.upper else -standardized
            score = max(D(0), self.score + increment - self.k)
            return replace(self, score=quantize(score), observations=self.observations + 1)

    @property
    def alarm(self) -> bool:
        return quantize(self.score) > quantize(self.h)


@dataclass(frozen=True, slots=True)
class EbEProcess:
    alpha: Decimal
    lambda_cap: Decimal = _DEFAULT_CAP
    null_mean: Decimal = _HALF
    observations: int = 0
    sum_x: Decimal = _ZERO
    residual_square_sum: Decimal = _ZERO
    weighted_x: Decimal = _ZERO
    weight_sum: Decimal = _ZERO
    penalty: Decimal = _ZERO
    log_e: Decimal = _ZERO
    lower: Decimal = _ZERO
    upper: Decimal = _ONE
    last_lambda: Decimal = _ZERO

    def __post_init__(self) -> None:
        for value in (
            self.alpha,
            self.lambda_cap,
            self.null_mean,
            self.sum_x,
            self.residual_square_sum,
            self.weighted_x,
            self.weight_sum,
            self.penalty,
            self.log_e,
            self.lower,
            self.upper,
            self.last_lambda,
        ):
            native_decimal(value)
        _integer(self.observations)
        if not 0 < self.alpha < 1 or not 0 < self.lambda_cap < 1 or not 0 <= self.null_mean <= 1:
            raise ValueError("EB alpha/lambda/null mean lie in their mathematical domains")
        if (
            not 0 <= self.sum_x <= self.observations
            or min(self.residual_square_sum, self.weight_sum, self.penalty) < 0
        ):
            raise ValueError("EB accumulated observation state is inconsistent")
        with localcontext(LEARN_CTX):
            if self.observations == 0:
                initial = (
                    self.sum_x,
                    self.residual_square_sum,
                    self.weighted_x,
                    self.weight_sum,
                    self.penalty,
                    self.log_e,
                    self.lower,
                    self.last_lambda,
                )
                if any(value != 0 for value in initial) or self.upper != 1:
                    raise ValueError("inconsistent zero-observation EB state")
            else:
                tolerance = D(self.observations) * OUTPUT_QUANTUM
                if (
                    self.residual_square_sum > self.observations + tolerance
                    or not 0 < self.weight_sum <= D(self.observations) * self.lambda_cap + tolerance
                    or not 0 <= self.weighted_x <= self.weight_sum + tolerance
                    or not 0 < self.last_lambda <= self.lambda_cap
                ):
                    raise ValueError("EB state violates bounded-observation sums")
                expected = self.weighted_x - self.null_mean * self.weight_sum - self.penalty
                if abs(self.log_e - expected) > tolerance:
                    raise ValueError("EB state log-e does not match its accumulated equation")

    @property
    def regularized_mean(self) -> Decimal:
        with localcontext(LEARN_CTX):
            return quantize((_HALF + self.sum_x) / D(self.observations + 1))

    @property
    def regularized_variance(self) -> Decimal:
        with localcontext(LEARN_CTX):
            return quantize((_QUARTER + self.residual_square_sum) / D(self.observations + 1))

    def update(self, x: Decimal) -> "EbEProcess":
        x = native_decimal(x)
        if not 0 <= x <= 1:
            raise ValueError("EB observation must lie in [0,1]")
        _integer(self.observations + 1)
        with localcontext(LEARN_CTX):
            t = self.observations + 1
            # Predictable quantities use only the prefix, before this observation.
            old_mean = (_HALF + self.sum_x) / D(t)
            old_variance = (_QUARTER + self.residual_square_sum) / D(t)
            lam = min(
                self.lambda_cap,
                (2 * _ln_inverse(self.alpha, 2) / (old_variance * D(t) * D(t + 1).ln())).sqrt(),
            )
            psi = (-(1 - lam).ln() - lam) / 4
            variance_term = 4 * (x - old_mean) ** 2
            penalty = self.penalty + variance_term * psi
            weight_sum = self.weight_sum + lam
            weighted_x = self.weighted_x + lam * x
            total = self.sum_x + x
            new_mean = (_HALF + total) / D(t + 1)
            residual = self.residual_square_sum + (x - new_mean) ** 2
            halfwidth = (_ln_inverse(self.alpha, 2) + penalty) / weight_sum
            center = weighted_x / weight_sum
            return replace(
                self,
                observations=t,
                sum_x=total,
                residual_square_sum=residual,
                weighted_x=weighted_x,
                weight_sum=weight_sum,
                penalty=penalty,
                log_e=self.log_e + lam * (x - self.null_mean) - variance_term * psi,
                lower=max(self.lower, D(0), quantize(center - halfwidth)),
                upper=min(self.upper, D(1), quantize(center + halfwidth)),
                last_lambda=lam,
            )

    @property
    def confidence_sequence(self) -> Bounds:
        """Running intersection may be empty; this is data, never a success fallback."""
        return Bounds(quantize(self.lower), quantize(self.upper))

    def crossed(self, *, alpha: Decimal | None = None) -> bool:
        level = self.alpha if alpha is None else native_decimal(alpha)
        if not 0 < level < 1:
            raise ValueError("EB test level lies strictly between0and1")
        with localcontext(LEARN_CTX):
            return quantize(self.log_e) >= quantize(_ln_inverse(level, 1))

    def e_value(self) -> Decimal | None:
        """Quantized display value, None outside representation; log_e remains usable."""
        with localcontext(LEARN_CTX):
            if self.log_e >= D(LEARN_CTX.prec - _OUTPUT_PLACES) * D(10).ln():
                return None
            try:
                return quantize(self.log_e.exp())
            except InvalidOperation:
                return None

    def snapshot(self) -> dict[str, Decimal | int]:
        """Quantized display/hash view, not a resumable authenticated state or authority."""
        return {
            "observations": self.observations,
            "mean": self.regularized_mean,
            "variance": self.regularized_variance,
            "log_e": quantize(self.log_e),
            "penalty": quantize(self.penalty),
            "weighted_x": quantize(self.weighted_x),
            "weight_sum": quantize(self.weight_sum),
            "lambda": quantize(self.last_lambda),
            "lower": quantize(self.lower),
            "upper": quantize(self.upper),
        }


@dataclass(frozen=True, slots=True)
class ELondBudget:
    """Sequential e-LOND accounting only; actual journal/order/epoch binding is external."""

    alpha: Decimal
    tests: int = 0
    discoveries: int = 0

    def __post_init__(self) -> None:
        native_decimal(self.alpha)
        _integer(self.tests)
        _integer(self.discoveries)
        if not 0 < self.alpha < 1 or self.discoveries > self.tests:
            raise ValueError("invalid e-LOND budget state")

    @property
    def next_level(self) -> Decimal:
        with localcontext(LEARN_CTX):
            j = D(self.tests + 1)
            # Downward quantization cannot overspend the exact theoretical level.
            return (self.alpha * D(self.discoveries + 1) / (j * (j + 1))).quantize(
                OUTPUT_QUANTUM, rounding=ROUND_FLOOR
            )

    @property
    def next_threshold(self) -> Decimal | None:
        with localcontext(LEARN_CTX):
            if self.next_level == 0:
                return None
            j = D(self.tests + 1)
            exact_threshold = j * (j + 1) / (self.alpha * D(self.discoveries + 1))
            return exact_threshold.quantize(OUTPUT_QUANTUM, rounding=ROUND_CEILING)

    def advance(self, *, log_e_value: Decimal) -> tuple["ELondBudget", bool]:
        value = native_decimal(log_e_value)
        _integer(self.tests + 1)
        with localcontext(LEARN_CTX):
            threshold = self.next_threshold
            passed = threshold is not None and quantize(value) >= quantize(threshold.ln())
            return replace(
                self, tests=self.tests + 1, discoveries=self.discoveries + int(passed)
            ), passed


@dataclass(frozen=True, slots=True)
class MixtureEta:
    """Howard normal-mixture diagnostic, NOT an empirical-variance confidence guarantee."""

    alpha: Decimal
    rho: Decimal

    def __post_init__(self) -> None:
        native_decimal(self.alpha)
        native_decimal(self.rho)
        if not 0 < self.alpha < 1 or self.rho <= 0:
            raise ValueError("normal mixture alpha/rho are outside their domains")

    def boundary(self, variance_time: Decimal) -> Decimal:
        value = native_decimal(variance_time)
        if value < 0:
            raise ValueError("normal mixture variance time cannot be negative")
        with localcontext(LEARN_CTX):
            return quantize(
                (
                    (value + self.rho)
                    * ((value + self.rho) / (self.rho * self.alpha * self.alpha)).ln()
                ).sqrt()
            )

    def n_needed(self, *, mu: Decimal, sd: Decimal, observed: int, maximum: int) -> int | None:
        mu, sd = map(native_decimal, (mu, sd))
        _integer(observed)
        _integer(maximum)
        if maximum < 1 or sd < 0:
            raise ValueError("normal mixture search bound/sd are invalid")
        if mu <= 0 or sd == 0:
            return None
        with localcontext(LEARN_CTX):
            low, high = 0, 1
            while high < maximum and D(high) * mu < self.boundary(D(high) * sd * sd):
                low = high
                high = min(maximum, high * 2)
            if D(high) * mu < self.boundary(D(high) * sd * sd):
                return None
            while high - low > 1:
                mid = (low + high) // 2
                if D(mid) * mu >= self.boundary(D(mid) * sd * sd):
                    high = mid
                else:
                    low = mid
            return max(0, high - observed)

    @staticmethod
    def days(needed: int | None, *, observations_per_day: Decimal) -> Decimal | None:
        rate = native_decimal(observations_per_day)
        if needed is None or rate <= 0:
            return None
        _integer(needed)
        with localcontext(LEARN_CTX):
            return quantize(D(needed) / rate)
