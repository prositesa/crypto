"""BT7 deterministic validation estimates, not a promotion or trading authority (L0).

P12 PLAN4.5: raw, unclipped moments for PSR/DSR; complete-linkage trial clusters;
exhaustive mean-R CSCV with CASH; corrected Politis-White stationary bootstrap.
Primary equations observed2026-10-27: Bailey/Lopez de Prado2014 Eq1-2
(davidhbailey.com/dhbpapers/deflated-sharpe.pdf), Bailey et al CSCV2.2/3.1
(davidhbailey.com/dhbpapers/backtest-prob.pdf), Patton/Politis/White2009
(public.econ.duke.edu/~ap172/Patton_Politis_White_2009.pdf). PW tuning follows
sample-autocovariance/flat-top formulas in arch8.0.0 author documentation.
No dependency on arch, numpy, libm transcendentals or a second RNG/CDF implementation.

Inputs describe supplied observations and method choices, not authenticated data or
complete trial-ledger history. Missing/degenerate uncertainty stays None. Bootstrap
intervals assume the supplied episode series is suitable for stationary resampling.
Actual matching, trial accounting, funding/cost/regime producers and gates live elsewhere.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import ROUND_CEILING, Decimal, localcontext
from fractions import Fraction
from itertools import combinations, pairwise
from math import comb
from typing import Annotated, Literal

from pydantic import Field, StrictInt, model_validator

from trader_domain.exchange_models import to_decimal
from trader_domain.lab_report_numeric import ReportNumber, as_fraction, statistical_values
from trader_domain.lab_rng import SplitMix64Stream
from trader_domain.lab_vocab import INT64_MAX, MAX_REF_CHARS, UINT64_MAX, LabModel, Ref
from trader_domain.learn_records import ExactRatio, LearningRawDecimal, LearningRecordDecimal
from trader_domain.learn_stats import (
    LEARN_CTX,
    native_decimal,
    normal_cdf,
    normal_quantile,
    quantize,
)

D = Decimal
EULER_GAMMA = D("0.5772156649015328606065120900824024")
MAX_SERIES = 10_000
MAX_CANDIDATES = 256
MAX_COMBINATIONS = 10_000
MAX_DRAWS = 100_000
MAX_RESAMPLED_POINTS = 50_000_000
HALF = D("0.5")
MIN_VARIANCE_OBSERVATIONS = 2
MIN_PW_OBSERVATIONS = 6
MIN_CORRELATION_RUN = 5


def _integer(value: int, *, low: int = 1, high: int = INT64_MAX) -> int:
    if type(value) is not int or not low <= value <= high:
        raise ValueError("counts are native integers within their allocation bound")
    return value


def _values(values: Sequence[Decimal]) -> tuple[Decimal, ...]:
    if not isinstance(values, (tuple, list)) or len(values) > MAX_SERIES:
        raise ValueError("observations are a bounded explicit sequence")
    return tuple(to_decimal(native_decimal(value)) for value in values)


def _mean(values: tuple[Decimal, ...]) -> Decimal:
    return sum(values, D(0)) / len(values)


@dataclass(frozen=True, slots=True)
class RawMoments:
    count: int
    mean: Decimal
    sample_variance: Decimal
    sharpe: Decimal | None
    skewness: Decimal | None
    kurtosis: Decimal | None


def raw_moments(values: Sequence[ReportNumber]) -> RawMoments | None:
    """Unwinsorized observations; kurtosis is raw, not excess; no variance invention."""
    rows = _values(statistical_values(values, max_values=MAX_SERIES))
    if len(rows) < MIN_VARIANCE_OBSERVATIONS:
        return None
    with localcontext(LEARN_CTX):
        if all(value == rows[0] for value in rows):
            return RawMoments(len(rows), +rows[0], D(0), None, None, None)
        mean = _mean(rows)
        centered = tuple(value - mean for value in rows)
        m2 = _mean(tuple(x * x for x in centered))
        variance = m2 * len(rows) / (len(rows) - 1)
        if m2 == 0:
            return RawMoments(len(rows), mean, variance, None, None, None)
        skew = _mean(tuple(x**3 for x in centered)) / (m2 * m2.sqrt())
        kurt = _mean(tuple(x**4 for x in centered)) / (m2 * m2)
        return RawMoments(len(rows), mean, variance, mean / variance.sqrt(), skew, kurt)


@dataclass(frozen=True, slots=True)
class PsrEstimate:
    z: Decimal
    z_squared: Decimal
    probability: Decimal


def psr(
    sr: Decimal, sr0: Decimal, effective_t: Decimal, skewness: Decimal, kurtosis: Decimal
) -> PsrEstimate | None:
    """Bailey/Lopez de Prado Eq2; caller supplies effective T and raw moments."""
    sr, sr0, effective_t, skewness, kurtosis = (
        to_decimal(native_decimal(x)) for x in (sr, sr0, effective_t, skewness, kurtosis)
    )
    if kurtosis < 1 or effective_t < 0:
        raise ValueError("raw kurtosis >=1 and nonnegative effective T are required")
    if effective_t <= 1:
        return None
    with localcontext(LEARN_CTX):
        denominator = 1 - skewness * sr + (kurtosis - 1) / 4 * sr * sr
        if denominator <= 0:
            return None
        numerator = (sr - sr0) * (effective_t - 1).sqrt()
        z = numerator / denominator.sqrt()
        return PsrEstimate(z, numerator * numerator / denominator, normal_cdf(z))


def expected_max_sharpe(trials: int, variance: Decimal, effective_t: Decimal) -> Decimal | None:
    """V=max(raw cross-trial variance,1/T); N includes failures/research trials upstream."""
    _integer(trials)
    variance, effective_t = (to_decimal(native_decimal(x)) for x in (variance, effective_t))
    if variance < 0 or effective_t < 0:
        raise ValueError("variance/effective T are nonnegative")
    if effective_t <= 1:
        return None
    if trials == 1:
        return D(0)
    with localcontext(LEARN_CTX):
        n = D(trials)
        value = (1 - EULER_GAMMA) * normal_quantile(1 - 1 / n) + EULER_GAMMA * normal_quantile(
            1 - 1 / (n * D(1).exp())
        )
        return max(variance, 1 / effective_t).sqrt() * value


def dsr(
    sr: Decimal,
    *,
    trials: int,
    variance: Decimal,
    effective_t: Decimal,
    skewness: Decimal,
    kurtosis: Decimal,
) -> PsrEstimate | None:
    threshold = expected_max_sharpe(trials, variance, effective_t)
    return None if threshold is None else psr(sr, threshold, effective_t, skewness, kurtosis)


@dataclass(frozen=True, slots=True)
class DeflationReport:
    family: PsrEstimate | None
    global_search: PsrEstimate | None
    family_trials: int
    global_trials: int


class SearchSize(LabModel):
    trials: Annotated[StrictInt, Field(gt=0, le=INT64_MAX)]
    variance: Annotated[LearningRawDecimal, Field(ge=0)]


def deflation_report(
    sr: Decimal,
    *,
    family: SearchSize,
    global_search: SearchSize,
    effective_t: Decimal,
    skewness: Decimal,
    kurtosis: Decimal,
) -> DeflationReport:
    """Separate family/global estimates; no threshold is silently promoted into a gate."""
    f, g = SearchSize.model_validate(family), SearchSize.model_validate(global_search)
    if f.trials > g.trials:
        raise ValueError("global trial count cannot omit the candidate family")
    family_result = dsr(
        sr,
        trials=f.trials,
        variance=f.variance,
        effective_t=effective_t,
        skewness=skewness,
        kurtosis=kurtosis,
    )
    total = dsr(
        sr,
        trials=g.trials,
        variance=g.variance,
        effective_t=effective_t,
        skewness=skewness,
        kurtosis=kurtosis,
    )
    return DeflationReport(family_result, total, f.trials, g.trials)


class CandidateBlocks(LabModel):
    """Synchronous equal-sized chronological block mean-R scores; CASH is added internally."""

    candidate_ref: Ref
    scores: Annotated[tuple[LearningRawDecimal, ...], Field(min_length=2, max_length=MAX_SERIES)]

    @model_validator(mode="after")
    def _reserved(self) -> "CandidateBlocks":
        if self.candidate_ref == "CASH":
            raise ValueError("CASH is reserved for the mandatory zero-return benchmark")
        return self


def _candidates(candidates: tuple[CandidateBlocks, ...]) -> tuple[CandidateBlocks, ...]:
    if type(candidates) is not tuple or not 0 < len(candidates) <= MAX_CANDIDATES:
        raise ValueError("candidate rows are a nonempty bounded immutable tuple")
    rows = tuple(
        sorted(
            (CandidateBlocks.model_validate(x) for x in candidates), key=lambda x: x.candidate_ref
        )
    )
    if len({x.candidate_ref for x in rows}) != len(rows) or len({len(x.scores) for x in rows}) != 1:
        raise ValueError("trial identities are unique and synchronous block coverage is complete")
    return rows


def _correlated(a: tuple[Decimal, ...], b: tuple[Decimal, ...], rho: Fraction) -> bool:
    # Exact raw arithmetic at the threshold, no square root or float conversion.
    x, y = tuple(map(Fraction, a)), tuple(map(Fraction, b))
    n = len(x)
    covariance = n * sum((u * v for u, v in zip(x, y, strict=True)), Fraction()) - sum(x) * sum(y)
    va = n * sum((u * u for u in x), Fraction()) - sum(x) ** 2
    vb = n * sum((v * v for v in y), Fraction()) - sum(y) ** 2
    return va > 0 and vb > 0 and covariance**2 >= rho**2 * va * vb


def correlation_clusters(
    candidates: tuple[CandidateBlocks, ...], *, rho: Decimal
) -> tuple[tuple[str, ...], ...]:
    """Deterministic complete linkage by absolute correlation; zero variance is unknown."""
    rows = _candidates(candidates)
    rho = to_decimal(native_decimal(rho))
    if not 0 < rho <= 1:
        raise ValueError("cluster absolute-correlation threshold lies in (0,1]")
    related = {
        (a.candidate_ref, b.candidate_ref): _correlated(a.scores, b.scores, Fraction(rho))
        for a, b in combinations(rows, 2)
    }
    groups: list[tuple[str, ...]] = [(x.candidate_ref,) for x in rows]
    while True:
        pair = next(
            (
                (i, j)
                for i, j in combinations(range(len(groups)), 2)
                if all(related[(min(a, b), max(a, b))] for a in groups[i] for b in groups[j])
            ),
            None,
        )
        if pair is None:
            return tuple(groups)
        i, j = pair
        merged = tuple(sorted((*groups[i], *groups[j])))
        groups = sorted([x for k, x in enumerate(groups) if k not in (i, j)] + [merged])


class CscvFold(LabModel):
    in_sample: tuple[StrictInt, ...]
    selected: Ref
    out_of_sample_rank: LearningRecordDecimal
    relative_rank: LearningRecordDecimal
    logit: LearningRecordDecimal


class PboEstimate(LabModel):
    probability: LearningRecordDecimal
    cash_selection_share: LearningRecordDecimal
    candidate_count: Annotated[StrictInt, Field(gt=0)]
    status: Literal["ESTIMATE", "NO_EDGE", "INSUFFICIENT_CANDIDATES"]
    folds: tuple[CscvFold, ...]


def _cscv_fold(scores: dict[str, tuple[Decimal, ...]], inside: tuple[int, ...]) -> CscvFold:
    outside = tuple(i for i in range(len(scores["CASH"])) if i not in inside)
    is_mean = {key: _mean(tuple(row[i] for i in inside)) for key, row in scores.items()}
    best = max(is_mean.values())
    selected = min(
        (key for key, value in is_mean.items() if value == best), key=lambda x: (x != "CASH", x)
    )
    oos = {key: _mean(tuple(row[i] for i in outside)) for key, row in scores.items()}
    target = oos[selected]
    rank = (
        1
        + D(sum(value < target for value in oos.values()))
        + D(sum(value == target for value in oos.values()) - 1) / 2
    )
    relative = rank / (len(scores) + 1)
    return CscvFold(
        in_sample=inside,
        selected=selected,
        out_of_sample_rank=rank,
        relative_rank=relative,
        logit=(relative / (1 - relative)).ln(),
    )


def pbo_cscv(
    candidates: tuple[CandidateBlocks, ...], *, minimum_candidates: int, cash_dominance_max: Decimal
) -> PboEstimate:
    """Exhaustive half-block combinations and midranks; equal IS ties prefer CASH.

    Minimum counts/dominance are explicit method inputs. An estimate alone is never
    approval, even when the requested count is small for a synthetic golden.
    """
    rows = _candidates(candidates)
    blocks = len(rows[0].scores)
    _integer(minimum_candidates, high=MAX_CANDIDATES)
    cash_dominance_max = native_decimal(cash_dominance_max)
    if not 0 <= cash_dominance_max <= 1:
        raise ValueError("CASH dominance fraction lies in [0,1]")
    if blocks % 2 or comb(blocks, blocks // 2) > MAX_COMBINATIONS:
        raise ValueError("CSCV has even blocks and bounded exhaustive combinations")
    scores = {row.candidate_ref: row.scores for row in rows}
    scores["CASH"] = (D(0),) * blocks
    with localcontext(LEARN_CTX):
        folds = tuple(_cscv_fold(scores, part) for part in combinations(range(blocks), blocks // 2))
        probability = D(sum(fold.relative_rank <= HALF for fold in folds)) / len(folds)
        cash = D(sum(fold.selected == "CASH" for fold in folds)) / len(folds)
        status: Literal["ESTIMATE", "NO_EDGE", "INSUFFICIENT_CANDIDATES"] = "ESTIMATE"
        if len(rows) < minimum_candidates:
            status = "INSUFFICIENT_CANDIDATES"
        if cash >= cash_dominance_max:
            status = "NO_EDGE"
        return PboEstimate(
            probability=quantize(probability),
            cash_selection_share=quantize(cash),
            candidate_count=len(rows),
            status=status,
            folds=folds,
        )


def _randbelow(stream: SplitMix64Stream, upper: int) -> int:
    _integer(upper, high=UINT64_MAX)
    ceiling = ((UINT64_MAX + 1) // upper) * upper
    while True:
        word = stream.next_uint64()
        if word < ceiling:
            return word % upper


def stationary_indices(
    size: int, *, block_length: int, stream: SplitMix64Stream
) -> tuple[int, ...]:
    """Uniform initial/restart indices; exact restart probability 1/integer mean length."""
    _integer(size, high=MAX_SERIES)
    _integer(block_length, high=MAX_SERIES)
    if type(stream) is not SplitMix64Stream:
        raise TypeError("bootstrap reuses the actual counter-addressable stream")
    index = _randbelow(stream, size)
    result = [index]
    for _ in range(1, size):
        index = (
            _randbelow(stream, size)
            if _randbelow(stream, block_length) == 0
            else (index + 1) % size
        )
        result.append(index)
    return tuple(result)


@dataclass(frozen=True, slots=True)
class BlockLengthEstimate:
    selected: int
    unbounded: Decimal
    bandwidth: int
    natural_cap: int


def _autocovariance(centered: tuple[Decimal, ...], lag: int) -> Decimal:
    return sum((centered[i] * centered[i - lag] for i in range(lag, len(centered))), D(0)) / len(
        centered
    )


def _pw_bandwidth(covariances: tuple[Decimal, ...], *, n: int, run: int) -> int:
    bound = 2 * (D(n).log10() / n).sqrt()
    gamma0 = covariances[0]
    for first in range(1, len(covariances) - run + 1):
        if all(abs(value / gamma0) < bound for value in covariances[first : first + run]):
            return min(2 * max(first - 1, 1), len(covariances) - 1)
    return len(covariances) - 1


def politis_white_block(
    values: Sequence[Decimal], *, minimum: int, maximum: int
) -> BlockLengthEstimate | None:
    """Corrected stationary d=2*sigma_long^4; report tuning and integer ceiling.

    Constant/too-short/zero long-run covariance series have no estimated block length.
    Caller supplies planned clamp[5,100]; no active configuration is invented here.
    """
    rows = _values(values)
    _integer(minimum, high=MAX_SERIES)
    _integer(maximum, low=minimum, high=MAX_SERIES)
    n = len(rows)
    if n < MIN_PW_OBSERVATIONS:
        return None
    with localcontext(LEARN_CTX):
        if all(value == rows[0] for value in rows):
            return None
        mean = _mean(rows)
        centered = tuple(value - mean for value in rows)
        run = max(MIN_CORRELATION_RUN, int(D(n).log10()))
        mmax = min(n - 1, int(D(n).sqrt().to_integral_value(rounding=ROUND_CEILING)) + run)
        covariance = tuple(_autocovariance(centered, lag) for lag in range(mmax + 1))
        if covariance[0] == 0:
            return None
        m = _pw_bandwidth(covariance, n=n, run=run)
        weighted = tuple((lag, min(D(1), 2 * (1 - D(lag) / m))) for lag in range(1, m + 1))
        g = sum((2 * weight * lag * covariance[lag] for lag, weight in weighted), D(0))
        long_variance = covariance[0] + sum(
            (2 * weight * covariance[lag] for lag, weight in weighted), D(0)
        )
        if long_variance <= 0:
            return None
        cube = g * g * n / (long_variance * long_variance)
        estimate = D(0) if cube == 0 else (cube.ln() / 3).exp()
        cap = int(min(3 * D(n).sqrt(), D(n) / 3).to_integral_value(rounding=ROUND_CEILING))
        clamped = max(D(minimum), min(D(maximum), D(cap), estimate))
        selected = int(clamped.to_integral_value(rounding=ROUND_CEILING))
        return BlockLengthEstimate(selected, estimate, m, cap)


def empirical_quantile(values: Sequence[Decimal], probability: Decimal) -> Decimal | None:
    rows = _values(values)
    probability = native_decimal(probability)
    if not 0 <= probability <= 1:
        raise ValueError("quantile probability lies in [0,1]")
    if not rows:
        return None
    return _quantile(rows, probability)


def _quantile(rows: Sequence[Decimal], probability: Decimal) -> Decimal:
    with localcontext(LEARN_CTX):
        index = max(0, int((probability * len(rows)).to_integral_value(rounding=ROUND_CEILING)) - 1)
        return sorted(rows)[index]


def matched_baseline_p(observed: Decimal, baseline_scores: Sequence[Decimal]) -> Decimal | None:
    """Plus-one upper-tail randomisation p. Upstream must supply actual matched draws."""
    observed, rows = native_decimal(observed), _values(baseline_scores)
    if not rows:
        return None
    with localcontext(LEARN_CTX):
        return quantize(D(1 + sum(value >= observed for value in rows)) / (len(rows) + 1))


def max_drawdown(values: Sequence[Decimal]) -> Decimal | None:
    """Absolute R drawdown of cumulative realised net returns, including initial zero."""
    rows = _values(values)
    if not rows:
        return None
    with localcontext(LEARN_CTX):
        level = peak = result = D(0)
        for value in rows:
            level += value
            peak = max(peak, level)
            result = max(result, peak - level)
        return result


@dataclass(frozen=True, slots=True)
class BootstrapEstimate:
    draws: int
    block_length: int
    mean_lcb: Decimal
    nonpositive_mean_probability: Decimal
    drawdown_p95: Decimal


def bootstrap_estimate(
    values: Sequence[Decimal],
    *,
    draws: int,
    block_length: int,
    alpha: Decimal,
    stream: SplitMix64Stream,
) -> BootstrapEstimate | None:
    """One-sided empirical mean LCB and drawdown percentile; no cost/fill simulation."""
    rows = _values(values)
    _integer(draws, high=MAX_DRAWS)
    _integer(block_length, high=MAX_SERIES)
    alpha = native_decimal(alpha)
    if not 0 < alpha < 1:
        raise ValueError("LCB alpha lies in (0,1)")
    if len(rows) * draws > MAX_RESAMPLED_POINTS:
        raise ValueError("bootstrap exceeds the resampled-point allocation bound")
    if not rows:
        return None
    means, drawdowns = [], []
    with localcontext(LEARN_CTX):
        for _ in range(draws):
            indices = stationary_indices(len(rows), block_length=block_length, stream=stream)
            sample = tuple(rows[i] for i in indices)
            means.append(_mean(sample))
            drawdowns.append(max_drawdown(sample))
        lcb = _quantile(means, alpha)
        dd = _quantile(tuple(x for x in drawdowns if x is not None), D("0.95"))
        return BootstrapEstimate(
            draws, block_length, lcb, quantize(D(sum(x <= 0 for x in means)) / draws), dd
        )


_EQUITY_POINT_FIELDS = 2


@dataclass(frozen=True, slots=True)
class UnderwaterDuration:
    """Duration of an observed step curve below its running observed peak.

    First observed equity establishes the initial peak; no earlier equity/history is
    invented. The value at each timestamp holds until the next observation/explicit
    as_of. This is not a claim about an unobserved continuous market-equity path.
    """

    method: Literal["OBSERVED_STEP_EQUITY"]
    observations: int
    as_of_ns: int
    total_ns: int
    longest_ns: int
    ongoing_ns: int
    underwater_now: bool


def time_under_water(
    points: tuple[tuple[int, Decimal], ...], *, as_of_ns: int
) -> UnderwaterDuration | None:
    """Exact integer durations; equality with the observed peak ends an episode."""
    _integer(as_of_ns, low=0)
    if type(points) is not tuple or len(points) > MAX_SERIES:
        raise ValueError("equity observations form a bounded immutable curve")
    if any(type(row) is not tuple or len(row) != _EQUITY_POINT_FIELDS for row in points):
        raise ValueError("each equity point has an explicit native time and value")
    if not points:
        return None
    times = tuple(_integer(row[0], low=0) for row in points)
    values = _values(tuple(row[1] for row in points))
    if any(a >= b for a, b in pairwise(times)) or as_of_ns < times[-1]:
        raise ValueError("equity times increase and explicit asof reaches the last observation")
    peak = values[0]
    start = None
    total = longest = 0
    for index, (time, value) in enumerate(zip(times, values, strict=True)):
        peak = max(peak, value)
        end = times[index + 1] if index + 1 < len(times) else as_of_ns
        if value < peak:
            total += end - time
            if start is None:
                start = time
            longest = max(longest, end - start)
        else:
            start = None
    ongoing = 0 if start is None else as_of_ns - start
    return UnderwaterDuration(
        "OBSERVED_STEP_EQUITY", len(values), as_of_ns, total, longest, ongoing, start is not None
    )


def grouped_returns(
    values: Sequence[ReportNumber], groups: tuple[str, ...]
) -> tuple[tuple[str, Fraction], ...]:
    """Exact additivity by supplied point-in-time labels, retaining negative contributions.

    Labels are data. This kernel neither classifies regimes nor applies concentration
    or promotion policy. No timestamp/source authenticity is inferred from a label.
    """
    if not isinstance(values, tuple | list) or len(values) > MAX_SERIES:
        raise ValueError("observations are a bounded explicit sequence")
    rows = tuple(
        as_fraction(value)
        if isinstance(value, ExactRatio)
        else Fraction(to_decimal(native_decimal(value)))
        for value in values
    )
    if type(groups) is not tuple or len(groups) != len(rows):
        raise ValueError("every supplied return has exactly one immutable group label")
    if any(type(name) is not str or not 0 < len(name) <= MAX_REF_CHARS for name in groups):
        raise ValueError("group labels are bounded native references, never missing/coerced")
    totals: dict[str, Fraction] = {}
    for value, name in zip(rows, groups, strict=True):
        totals[name] = totals.get(name, Fraction()) + Fraction(value)
    return tuple((name, totals[name]) for name in sorted(totals))
