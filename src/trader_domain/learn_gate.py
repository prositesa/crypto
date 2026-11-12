"""LE10 part 1: paired upward-ladder evidence for the S1 SHADOW stage (pure L0).

Learning PLAN 5.5 (paired statistic, e-process, e-LOND, stage S1), 5.6 (robustness) and
LE10. Everything here is a deterministic function of caller-supplied facts and a caller-owned
policy: no clock, entropy, I/O, storage, configuration default or trader import. A verdict is
DATA. It publishes, persists and authenticates nothing; Core (ChangeGate) must bind the real
pre-registration, journal order, e-LOND epoch and evidence source before any effect.

Fail closed: a missing input (None) never passes a floor or a robustness check, duplicate or
unpaired episode slots are refused outright, and the UNKNOWN regime never counts as a bucket.
The e-LOND budget is only READ (level and threshold of the next test); it is never advanced.
Round 2 adds S2, the rollback triggers and the change-point exception of the long/recent check.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal, localcontext
from enum import StrEnum
from fractions import Fraction
from typing import Annotated, Final, Literal, Self

from pydantic import Field, StrictBool, StrictInt, model_validator

from trader_domain.brain_pack import RegimeBucket
from trader_domain.exchange_models import Symbol
from trader_domain.lab_vocab import INT64_MAX, LabModel, Nanoseconds, Ref
from trader_domain.learn_adapt import ParamSpec
from trader_domain.learn_records import LearningRawDecimal, LearningRecordDecimal, Positive, Share
from trader_domain.learn_seq import EbEProcess, ELondBudget
from trader_domain.learn_stats import (
    LEARN_CTX,
    Z90,
    bounds,
    design_effect,
    hac_factor,
    n_eff,
    native_decimal,
    quantize,
)
from trader_domain.risk_records import Sha256Hex

D = Decimal
DAY_NS: Final = 86_400_000_000_000
ADAPT_RELATIVE_CAP: Final = Fraction(1, 5)
"""The relative step cap learn_adapt enforces on a parameter change (|new - old| <= |old|/5)."""
_MIN_VARIANCE_COUNT: Final = 2
_NEIGHBOURS: Final = 2

Count = Annotated[StrictInt, Field(ge=1, le=INT64_MAX)]
OpenShare = Annotated[LearningRawDecimal, Field(gt=0, lt=1)]
PositiveShare = Annotated[LearningRawDecimal, Field(gt=0, le=1)]


class ExclusionReason(StrEnum):
    """PLAN 5.6 exclusions; a closed catalogue, counted but never fed to the e-process."""

    INTEGRITY_NOT_CLEAN = "INTEGRITY_NOT_CLEAN"
    DATA_QUALITY = "DATA_QUALITY"
    LIQUIDITY_FLOOR = "LIQUIDITY_FLOOR"
    YOUNG_LISTING = "YOUNG_LISTING"
    OWN_IMPACT = "OWN_IMPACT"


class GateRefusal(StrEnum):
    """Why an S1 study does not pass; the declaration order is the canonical order."""

    NO_DISCOVERY = "NO_DISCOVERY"
    N_EFF_BELOW_FLOOR = "N_EFF_BELOW_FLOOR"
    SYMBOLS_BELOW_FLOOR = "SYMBOLS_BELOW_FLOOR"
    REGIMES_BELOW_FLOOR = "REGIMES_BELOW_FLOOR"
    DAYS_BELOW_FLOOR = "DAYS_BELOW_FLOOR"
    OWN_LCB_BELOW_ZERO = "OWN_LCB_BELOW_ZERO"
    ROBUSTNESS_FAILED = "ROBUSTNESS_FAILED"


class RobustnessName(StrEnum):
    """The six PLAN 5.6 checks, in the order every report carries them."""

    TRIMMED_MEAN = "TRIMMED_MEAN"
    SYMBOL_CONCENTRATION = "SYMBOL_CONCENTRATION"
    DAY_CONCENTRATION = "DAY_CONCENTRATION"
    HALF_WINDOW_SIGN = "HALF_WINDOW_SIGN"
    PLATEAU = "PLATEAU"
    LONG_RECENT_SIGN = "LONG_RECENT_SIGN"
    EXCLUDED_SHARE = "EXCLUDED_SHARE"


ROBUSTNESS_ORDER: Final = tuple(RobustnessName)


class GatePolicy(LabModel):
    """Required caller-owned thresholds (PLAN section 7 learn.gate.*); no defaults live here."""

    policy_hash: Sha256Hex
    fdr_alpha: OpenShare
    lambda_cap: OpenShare
    clip_r: Positive
    s1_min_obs: Count
    s1_min_symbols: Count
    s1_min_regimes: Count
    s1_min_per_regime: Count
    s1_min_days: Count
    step_rel_max: PositiveShare
    grid_steps: Count
    concentration_symbol: PositiveShare
    concentration_day: PositiveShare
    trim: Annotated[LearningRawDecimal, Field(ge=0, lt=1)]
    max_excluded_share: Share
    stress_multiple: Annotated[LearningRawDecimal, Field(ge=1)]
    """Provenance of the cost stress both sides were filled at; not applied by this module."""


class PairedEpisode(LabModel):
    """One episode slot both versions saw. R is 0 for a side that saw it and did not act;
    None means that side has no observation of the slot, which is an unpaired slot."""

    episode_ref: Ref
    at_ns: Nanoseconds
    symbol: Symbol
    regime_bucket: RegimeBucket | Literal["UNKNOWN"]
    cluster_id: Ref
    r_variant: LearningRawDecimal | None
    r_champion: LearningRawDecimal | None
    exclusion: ExclusionReason | None


class RobustnessCheck(LabModel):
    name: RobustnessName
    passed: StrictBool
    observed: LearningRecordDecimal | None
    """The measured quantity the check compared; None when it could not be measured."""

    @model_validator(mode="after")
    def _measured(self) -> Self:
        if self.passed and self.observed is None:
            raise ValueError("an unmeasured robustness check never passes")
        return self


class RobustnessReport(LabModel):
    checks: tuple[RobustnessCheck, ...]

    @model_validator(mode="after")
    def _catalogue(self) -> Self:
        if tuple(check.name for check in self.checks) != ROBUSTNESS_ORDER:
            raise ValueError("robustness checks cover the exact ordered catalogue")
        return self

    @property
    def all_pass(self) -> bool:
        return all(check.passed for check in self.checks)


class StudyVerdict(LabModel):
    """S1 SHADOW verdict with EvidenceSnapshot-compatible numbers; data, never authority.

    cs_lower/cs_upper are the confidence sequence of the clipped paired difference d in R;
    a running intersection may be empty and is reported as measured. n_eff is the effective
    sample of d; own_n_eff that of the variant's own unclipped net R, which own_lcb90 uses."""

    stage: Literal["S1"]
    policy_hash: Sha256Hex
    passed: StrictBool
    refusals: tuple[GateRefusal, ...]
    discovered: StrictBool
    n: Nanoseconds
    n_eff: Annotated[LearningRecordDecimal, Field(ge=0)] | None
    log_e: LearningRecordDecimal
    log_threshold: LearningRecordDecimal
    e_value: Annotated[LearningRecordDecimal, Field(ge=0)] | None
    threshold: LearningRecordDecimal | None
    alpha_j: Share
    j: Nanoseconds
    cs_lower: LearningRecordDecimal
    cs_upper: LearningRecordDecimal
    own_n_eff: Annotated[LearningRecordDecimal, Field(ge=0)] | None
    own_lcb90: LearningRecordDecimal | None
    symbols: Nanoseconds
    regimes: Nanoseconds
    days: Nanoseconds
    excluded_counts: tuple[tuple[Ref, Nanoseconds], ...]
    window_start_ns: Nanoseconds
    window_end_ns: Nanoseconds
    robustness: RobustnessReport

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.refusals != tuple(x for x in GateRefusal if x in self.refusals):
            raise ValueError("refusal reasons are distinct in catalogue order")
        if (
            self.passed is bool(self.refusals)
            or self.discovered is (GateRefusal.NO_DISCOVERY in self.refusals)
            or self.robustness.all_pass is (GateRefusal.ROBUSTNESS_FAILED in self.refusals)
        ):
            raise ValueError("a verdict passes exactly when it carries no refusal")
        if self.window_end_ns < self.window_start_ns:
            raise ValueError("evidence window is ordered")
        names = tuple(key for key, _ in self.excluded_counts)
        if names != tuple(sorted(set(names))):
            raise ValueError("excluded counts use distinct sorted reasons")
        return self


def paired_d(r_variant: Decimal, r_champion: Decimal, *, clip_r: Decimal) -> Decimal:
    """d = clip(R_variant - R_champion, -clip_r, +clip_r) (PLAN 5.5)."""
    variant, champion, clip = map(native_decimal, (r_variant, r_champion, clip_r))
    if clip <= 0:
        raise ValueError("the paired clip must be positive")
    with localcontext(LEARN_CTX):
        return min(clip, max(-clip, variant - champion))


def paired_x(r_variant: Decimal, r_champion: Decimal, *, clip_r: Decimal) -> Decimal:
    """x = (d + clip_r)/(2 clip_r) in [0,1]; x = 1/2 is the null of no difference."""
    d = paired_d(r_variant, r_champion, clip_r=clip_r)
    with localcontext(LEARN_CTX):
        return (d + clip_r) / (2 * clip_r)


def next_variants(spec: ParamSpec, current: Decimal, *, policy: GatePolicy) -> tuple[Decimal, ...]:
    """Deterministic +/- grid neighbours of ``current``, ascending.

    Each value lies on the declared grid inside [lo, hi] and satisfies the cap learn_adapt
    enforces on a parameter change (at most one grid step and at most |old|/5); the policy
    can only tighten that cap. A current value off the grid is refused."""
    checked_spec = ParamSpec.model_validate(spec)
    checked_policy = GatePolicy.model_validate(policy)
    old_value = native_decimal(current)
    if not checked_spec.contains(old_value):
        raise ValueError("the current parameter value is off its declared grid")
    old, step = Fraction(old_value), Fraction(checked_spec.grid_step)
    relative = min(ADAPT_RELATIVE_CAP, Fraction(checked_policy.step_rel_max))
    found: list[Decimal] = []
    for steps in range(1, checked_policy.grid_steps + 1):
        delta = steps * step
        if delta > step or delta > abs(old) * relative:
            break
        for sign in (-1, 1):
            with localcontext(LEARN_CTX):
                value = old_value + sign * steps * checked_spec.grid_step
            if Fraction(value) != old + sign * delta:
                raise ValueError("a grid neighbour is not exactly representable")
            if checked_spec.contains(value):
                found.append(value)
    return tuple(sorted(found))


@dataclass(frozen=True, slots=True)
class _Row:
    episode: PairedEpisode
    d: Decimal
    x: Decimal
    own: Decimal
    day: int


@dataclass(frozen=True, slots=True)
class _Window:
    rows: tuple[_Row, ...]
    excluded_counts: tuple[tuple[str, int], ...]
    total: int
    start_ns: int
    end_ns: int

    @property
    def excluded(self) -> int:
        return self.total - len(self.rows)


def _window(episodes: Sequence[PairedEpisode], policy: GatePolicy) -> _Window:
    """Canonical (at_ns, episode_ref) order; duplicate and unpaired slots are refused."""
    checked = sorted(
        (PairedEpisode.model_validate(item) for item in episodes),
        key=lambda item: (item.at_ns, item.episode_ref),
    )
    if not checked:
        raise ValueError("a paired study needs at least one episode slot")
    if len({item.episode_ref for item in checked}) != len(checked):
        raise ValueError("duplicate episode slot in a paired study")
    rows: list[_Row] = []
    counts: dict[str, int] = {}
    clip = policy.clip_r
    for item in checked:
        if item.exclusion is not None:
            counts[item.exclusion.value] = counts.get(item.exclusion.value, 0) + 1
            continue
        if item.r_variant is None or item.r_champion is None:
            raise ValueError("unpaired episode slot: both versions must have seen it")
        rows.append(
            _Row(
                item,
                paired_d(item.r_variant, item.r_champion, clip_r=clip),
                paired_x(item.r_variant, item.r_champion, clip_r=clip),
                item.r_variant,
                item.at_ns // DAY_NS,
            )
        )
    return _Window(
        tuple(rows),
        tuple(sorted(counts.items())),
        len(checked),
        checked[0].at_ns,
        checked[-1].at_ns,
    )


def _display(value: Fraction) -> Decimal:
    with localcontext(LEARN_CTX):
        return quantize(D(value.numerator) / D(value.denominator))


def _check(name: RobustnessName, *, passed: bool, observed: Fraction | None) -> RobustnessCheck:
    return RobustnessCheck(
        name=name,
        passed=passed and observed is not None,
        observed=None if observed is None else _display(observed),
    )


def _trimmed(rows: tuple[_Row, ...], policy: GatePolicy) -> RobustnessCheck:
    """Mean d after dropping the floor(trim x n) largest |d|; ties drop the gains first."""
    removed = int(Fraction(policy.trim) * len(rows))
    kept = sorted(
        rows,
        key=lambda row: (-abs(row.d), -row.d, row.episode.at_ns, row.episode.episode_ref),
    )[removed:]
    if not kept:
        return _check(RobustnessName.TRIMMED_MEAN, passed=False, observed=None)
    mean = sum((Fraction(row.d) for row in kept), Fraction(0)) / len(kept)
    return _check(RobustnessName.TRIMMED_MEAN, passed=mean > 0, observed=mean)


def _concentration(
    name: RobustnessName, keys: Sequence[str | int], rows: tuple[_Row, ...], limit: Decimal
) -> RobustnessCheck:
    """Largest share of the sum of max(d, 0) held by one key (BUC-05 logic)."""
    gains: dict[str | int, Fraction] = {}
    for key, row in zip(keys, rows, strict=True):
        gains[key] = gains.get(key, Fraction(0)) + max(Fraction(row.d), Fraction(0))
    total = sum(gains.values(), Fraction(0))
    if total <= 0:
        return _check(name, passed=False, observed=None)
    share = max(gains.values()) / total
    return _check(name, passed=share <= Fraction(limit), observed=share)


def _same_sign(first: Fraction, second: Fraction) -> bool:
    return (first > 0 and second > 0) or (first < 0 and second < 0)


def _halves(rows: tuple[_Row, ...]) -> RobustnessCheck:
    if len(rows) < _MIN_VARIANCE_COUNT:
        return _check(RobustnessName.HALF_WINDOW_SIGN, passed=False, observed=None)
    cut = len(rows) // 2
    first, second = (
        sum((Fraction(row.d) for row in part), Fraction(0)) / len(part)
        for part in (rows[:cut], rows[cut:])
    )
    return _check(
        RobustnessName.HALF_WINDOW_SIGN,
        passed=_same_sign(first, second),
        observed=min(first, second),
    )


def _plateau(centres: Sequence[Decimal | None] | None) -> RobustnessCheck:
    if centres is None or len(centres) != _NEIGHBOURS or any(x is None for x in centres):
        return _check(RobustnessName.PLATEAU, passed=False, observed=None)
    lowest = min(Fraction(native_decimal(x)) for x in centres if x is not None)
    return _check(RobustnessName.PLATEAU, passed=lowest >= 0, observed=lowest)


def _long_recent(long_mean: Decimal | None, recent_mean: Decimal | None) -> RobustnessCheck:
    if long_mean is None or recent_mean is None:
        return _check(RobustnessName.LONG_RECENT_SIGN, passed=False, observed=None)
    long_value, recent = Fraction(native_decimal(long_mean)), Fraction(native_decimal(recent_mean))
    return _check(
        RobustnessName.LONG_RECENT_SIGN, passed=_same_sign(long_value, recent), observed=recent
    )


def _robustness(
    window: _Window,
    policy: GatePolicy,
    neighbour_centres: Sequence[Decimal | None] | None,
    long_mean: Decimal | None,
    recent_mean: Decimal | None,
) -> RobustnessReport:
    rows = window.rows
    excluded = Fraction(window.excluded, window.total)
    return RobustnessReport(
        checks=(
            _trimmed(rows, policy),
            _concentration(
                RobustnessName.SYMBOL_CONCENTRATION,
                tuple(row.episode.symbol for row in rows),
                rows,
                policy.concentration_symbol,
            ),
            _concentration(
                RobustnessName.DAY_CONCENTRATION,
                tuple(row.day for row in rows),
                rows,
                policy.concentration_day,
            ),
            _halves(rows),
            _plateau(neighbour_centres),
            _long_recent(long_mean, recent_mean),
            _check(
                RobustnessName.EXCLUDED_SHARE,
                passed=excluded <= Fraction(policy.max_excluded_share),
                observed=excluded,
            ),
        )
    )


def robustness(
    episodes: Sequence[PairedEpisode],
    *,
    policy: GatePolicy,
    neighbour_centres: Sequence[Decimal | None] | None,
    long_mean: Decimal | None,
    recent_mean: Decimal | None,
) -> RobustnessReport:
    """The PLAN 5.6 checks as explicit per-check results; all must pass for any LOOSEN.

    ``neighbour_centres`` are the CS centres of the two grid neighbours of the new value and
    ``long_mean``/``recent_mean`` the long- and recent-window means of the cell, all measured
    by the caller. A missing one (None) fails its check; it is never read as agreement."""
    checked = GatePolicy.model_validate(policy)
    return _robustness(
        _window(episodes, checked), checked, neighbour_centres, long_mean, recent_mean
    )


def _own_lcb(rows: tuple[_Row, ...], effective: Decimal | None) -> Decimal | None:
    """One-sided 90% lower bound of the variant's own NET mean R (PLAN 5.5 S1 floor).

    The own R is the native, unclipped net R: clip_R bounds only the paired difference d that
    feeds the e-process; a fat left tail must reach this floor in full, in the mean and in the
    variance (no winsorisation). ``effective`` is the effective sample of the OWN series."""
    if effective is None or effective <= 0 or len(rows) < _MIN_VARIANCE_COUNT:
        return None
    with localcontext(LEARN_CTX):
        count = D(len(rows))
        mean = sum((row.own for row in rows), D(0)) / count
        variance = sum(((row.own - mean) ** 2 for row in rows), D(0)) / (count - 1)
        return bounds(mean, (variance / effective).sqrt(), z=Z90).lower


def _effective(
    values: tuple[Decimal, ...], rows: tuple[_Row, ...], overlap_lags: int | None
) -> Decimal | None:
    """Kish n over the cluster design effect and the Newey-West factor of ``values``.

    The paired d and the variant's own R carry different dependence (a shock shared by both
    versions cancels in d but stays in own R), so each series gets its own effective sample."""
    if not rows:
        return None
    return n_eff(
        tuple(D(1) for _ in rows),
        deff=design_effect(values, tuple(row.episode.cluster_id for row in rows)),
        hac=hac_factor(values, lags=overlap_lags),
    )


def _known_regimes(rows: tuple[_Row, ...], minimum: int) -> int:
    counts: dict[RegimeBucket, int] = {}
    for row in rows:
        bucket = row.episode.regime_bucket
        if isinstance(bucket, RegimeBucket):
            counts[bucket] = counts.get(bucket, 0) + 1
    return sum(1 for count in counts.values() if count >= minimum)


def evaluate_study(
    episodes: Sequence[PairedEpisode],
    *,
    policy: GatePolicy,
    budget: ELondBudget,
    overlap_lags: int | None,
    neighbour_centres: Sequence[Decimal | None] | None,
    long_mean: Decimal | None,
    recent_mean: Decimal | None,
) -> StudyVerdict:
    """S1 SHADOW verdict of one pre-registered variant against its champion (PLAN 5.5).

    ``budget`` is the lineage's e-LOND state at registration: its next level alpha_j is the
    level this study is tested at. ``overlap_lags`` is the measured episode overlap for the
    Newey-West correction; None leaves the effective sample unknown, which fails its floor."""
    checked = GatePolicy.model_validate(policy)
    if type(budget) is not ELondBudget or budget.alpha != checked.fdr_alpha:
        raise ValueError("the e-LOND budget must be the policy's own FDR budget")
    alpha_j = budget.next_level
    if alpha_j <= 0:
        raise ValueError("the e-LOND budget has no testable level left")
    window = _window(episodes, checked)
    rows = window.rows
    process = EbEProcess(alpha=alpha_j, lambda_cap=checked.lambda_cap)
    for row in rows:
        process = process.update(row.x)
    discovered = process.crossed(alpha=alpha_j)
    effective = _effective(tuple(row.d for row in rows), rows, overlap_lags)
    own_effective = _effective(tuple(row.own for row in rows), rows, overlap_lags)
    own_lcb = _own_lcb(rows, own_effective)
    symbols = len({row.episode.symbol for row in rows})
    regimes = _known_regimes(rows, checked.s1_min_per_regime)
    days = len({row.day for row in rows})
    report = _robustness(window, checked, neighbour_centres, long_mean, recent_mean)
    failed = {
        GateRefusal.NO_DISCOVERY: not discovered,
        GateRefusal.N_EFF_BELOW_FLOOR: effective is None or effective < checked.s1_min_obs,
        GateRefusal.SYMBOLS_BELOW_FLOOR: symbols < checked.s1_min_symbols,
        GateRefusal.REGIMES_BELOW_FLOOR: regimes < checked.s1_min_regimes,
        GateRefusal.DAYS_BELOW_FLOOR: days < checked.s1_min_days,
        GateRefusal.OWN_LCB_BELOW_ZERO: own_lcb is None or own_lcb < 0,
        GateRefusal.ROBUSTNESS_FAILED: not report.all_pass,
    }
    refusals = tuple(reason for reason in GateRefusal if failed[reason])
    sequence = process.confidence_sequence
    with localcontext(LEARN_CTX):
        clip = checked.clip_r
        log_threshold = quantize((1 / alpha_j).ln())
        cs_lower = quantize(sequence.lower * 2 * clip - clip)
        cs_upper = quantize(sequence.upper * 2 * clip - clip)
    return StudyVerdict(
        stage="S1",
        policy_hash=checked.policy_hash,
        passed=not refusals,
        refusals=refusals,
        discovered=discovered,
        n=len(rows),
        n_eff=effective,
        log_e=quantize(process.log_e),
        log_threshold=log_threshold,
        e_value=process.e_value(),
        threshold=budget.next_threshold,
        alpha_j=alpha_j,
        j=budget.tests + 1,
        cs_lower=cs_lower,
        cs_upper=cs_upper,
        own_n_eff=own_effective,
        own_lcb90=own_lcb,
        symbols=symbols,
        regimes=regimes,
        days=days,
        excluded_counts=window.excluded_counts,
        window_start_ns=window.start_ns,
        window_end_ns=window.end_ns,
        robustness=report,
    )
