"""LE10 part 1: paired upward-ladder evidence for the S1 SHADOW stage (pure L0).

Learning PLAN 5.5 (paired statistic, e-process, e-LOND, stage S1), 5.6 (robustness) and
LE10. Everything here is a deterministic function of caller-supplied facts and a caller-owned
policy: no clock, entropy, I/O, storage, configuration default or trader import. A verdict is
DATA. It publishes, persists and authenticates nothing; Core (ChangeGate) must bind the real
pre-registration, journal order, e-LOND epoch and evidence source before any effect.

Fail closed: a missing input (None) never passes a floor or a robustness check, duplicate or
unpaired episode slots are refused outright, and the UNKNOWN regime never counts as a bucket.
The e-LOND budget is only READ (level and threshold of the next test); it is never advanced.
Round 2 adds the S2 PAPER verdict, the change-point exception of the long/recent check, the
plateau at a grid bound and the doubled n_eff floor of an ESTIMATE-carried LOOSEN. Round 5 gives
a PaperVerdict seven named policy-free guards: the window order, DATA_NOT_FRESH against the S1
window end, PROTECTION_INCIDENT against the incident count, the unmeasured n_eff, slippage and
frequency ratios, and the sign of mean_d. Not guarded yet (next-round work): the count
implications (every s2_min_* is at least 1, so n == 0 refuses TRADES_BELOW_FLOOR, days == 0
DAYS_BELOW_FLOOR and n_eff < 1 N_EFF_BELOW_FLOOR) and the n/days/mean_d cross-field check.
Round 6 binds every S1 and S2 verdict to its pre-registration hash and variant (the S2 producer
refuses an S1 verdict of another registration or variant) and reads the e-LOND discovery from
one threshold source, ``elond_log_threshold``: the comparison ELondBudget.advance makes. The
hash is only named here; Core still binds it to the trial ledger's actual registration.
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
from trader_domain.learn_records import (
    LearningRawDecimal,
    LearningRecordDecimal,
    NonNegative,
    Positive,
    Share,
)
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
ESTIMATE_MAJORITY: Final = Fraction(1, 2)
"""A LOOSEN is carried mainly by ESTIMATE-labelled features above this attribution share."""
ESTIMATE_FLOOR_MULTIPLE: Final = 2

Count = Annotated[StrictInt, Field(ge=1, le=INT64_MAX)]
NonNegativeCount = Annotated[StrictInt, Field(ge=0, le=INT64_MAX)]
"""A count that may be zero (trades, days, incidents, alarms); the Nanoseconds bounds, by name."""
OpenShare = Annotated[LearningRawDecimal, Field(gt=0, lt=1)]
OneSidedLevel = Annotated[LearningRawDecimal, Field(gt=0, lt=D("0.5"))]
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
    """Required caller-owned thresholds (PLAN section 7 learn.gate.*); no defaults live here.

    ``policy_hash`` is only a label here: this module never derives it from the thresholds or
    checks it against them, so two policies with different thresholds can carry the same hash.
    Core (ChangeGate) must bind the hash to the policy content before any verdict counts."""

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
    s2_min_trades: Count
    s2_min_n_eff: Count
    s2_min_days: Count
    s2_cs_alpha: OneSidedLevel
    """One-sided level of the S2 lower confidence-sequence bound of d (0.05 is 95%)."""
    s2_cs_lower_floor: LearningRawDecimal
    s2_slippage_multiple: Positive
    s2_frequency_band: OpenShare


class ChangePoint(LabModel):
    """A caller-measured change-point test of the cell (e.g. a CUSUM score against its h).

    ``significant`` is the typed flag; it must equal its own evidence ``score > h`` (the
    CusumState alarm rule), so a flag can never stand without the value that raised it."""

    significant: StrictBool
    score: NonNegative
    h: Positive

    @model_validator(mode="after")
    def _evidence(self) -> Self:
        if self.significant is not (quantize(self.score) > quantize(self.h)):
            raise ValueError("a change-point flag must equal its own evidence score > h")
        return self


class GridPoint(LabModel):
    """The new parameter value on its declared grid; it decides how many neighbours exist."""

    spec: ParamSpec
    value: LearningRawDecimal

    @model_validator(mode="after")
    def _on_grid(self) -> Self:
        if not self.spec.contains(self.value):
            raise ValueError("the new parameter value is off its declared grid")
        return self

    @property
    def neighbours(self) -> int:
        """Number of the two +/-1 grid neighbours inside [lo, hi] (exact arithmetic)."""
        found = 0
        for sign in (-1, 1):
            with localcontext(LEARN_CTX):
                value = self.value + sign * self.spec.grid_step
            if Fraction(value) != Fraction(self.value) + sign * Fraction(self.spec.grid_step):
                raise ValueError("a grid neighbour is not exactly representable")
            found += self.spec.contains(value)
        return found


class LoosenEvidence(LabModel):
    """The caller-measured cell facts of one S1 LOOSEN (PLAN 5.6), all required.

    ``neighbour_centres`` are the CS centres of the existing grid neighbours of ``grid_point``,
    ``long_mean``/``recent_mean`` the long- and recent-window means of the cell,
    ``change_point`` its change-point test (None: no change point) and ``estimate_share`` the
    share of the LOOSEN carried by ESTIMATE-labelled features (None: unknown, read as mainly
    ESTIMATE). A missing measurement fails its check or tightens its floor; never the reverse."""

    grid_point: GridPoint
    neighbour_centres: tuple[LearningRawDecimal | None, ...] | None
    long_mean: LearningRawDecimal | None
    recent_mean: LearningRawDecimal | None
    change_point: ChangePoint | None
    estimate_share: Share | None


class SlippageEvidence(LabModel):
    """Measured paper slippage and the fill model's slippage for the same trades."""

    paper: NonNegative
    model: Positive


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
    sample of d; own_n_eff that of the variant's own unclipped net R, which own_lcb90 uses.
    ``prereg_hash`` and ``variant_ref`` name the pre-registration and the registered variant
    the study measured (the caller's inputs, never derived here; Core binds the hash to the
    trial ledger). ``log_threshold`` is ``elond_log_threshold`` of the budget and ``discovered``
    is log_e >= log_threshold, exactly the test ELondBudget.advance passes."""

    stage: Literal["S1"]
    policy_hash: Sha256Hex
    prereg_hash: Sha256Hex
    variant_ref: Ref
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
    min_obs: Count
    """The n_eff floor applied: s1_min_obs, doubled for an ESTIMATE-carried LOOSEN."""
    estimate_share: Share | None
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


def _plateau(centres: Sequence[Decimal | None] | None, grid_point: GridPoint) -> RobustnessCheck:
    """Every EXISTING grid neighbour has a CS centre >= 0: two inside the grid, exactly the
    one at a grid bound; a one-point grid has none and stays unmeasured."""
    expected = grid_point.neighbours
    if (
        expected == 0
        or centres is None
        or len(centres) != expected
        or any(x is None for x in centres)
    ):
        return _check(RobustnessName.PLATEAU, passed=False, observed=None)
    lowest = min(Fraction(native_decimal(x)) for x in centres if x is not None)
    return _check(RobustnessName.PLATEAU, passed=lowest >= 0, observed=lowest)


def _long_recent(
    long_mean: Decimal | None, recent_mean: Decimal | None, change_point: ChangePoint | None
) -> RobustnessCheck:
    """Long and recent windows agree in sign, unless a significant change point exists.

    The exception covers only a strict disagreement whose RECENT window gains (long < 0 <
    recent): after a change point the recent window is the evidence, and a losing recent window
    never carries a LOOSEN. A zero mean has no sign and fails either way."""
    if long_mean is None or recent_mean is None:
        return _check(RobustnessName.LONG_RECENT_SIGN, passed=False, observed=None)
    long_value, recent = Fraction(native_decimal(long_mean)), Fraction(native_decimal(recent_mean))
    point = None if change_point is None else ChangePoint.model_validate(change_point)
    excused = point is not None and point.significant and long_value < 0 < recent
    return _check(
        RobustnessName.LONG_RECENT_SIGN,
        passed=_same_sign(long_value, recent) or excused,
        observed=recent,
    )


def _robustness(
    window: _Window,
    policy: GatePolicy,
    neighbour_centres: Sequence[Decimal | None] | None,
    long_mean: Decimal | None,
    recent_mean: Decimal | None,
    grid_point: GridPoint,
    change_point: ChangePoint | None,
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
            _plateau(neighbour_centres, grid_point),
            _long_recent(long_mean, recent_mean, change_point),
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
    grid_point: GridPoint,
    change_point: ChangePoint | None,
) -> RobustnessReport:
    """The PLAN 5.6 checks as explicit per-check results; all must pass for any LOOSEN.

    ``neighbour_centres`` are the CS centres of the existing grid neighbours of the new value
    ``grid_point`` (two inside the grid, one at a bound) and ``long_mean``/``recent_mean`` the
    long- and recent-window means of the cell, all measured by the caller. A missing one (None)
    fails its check; it is never read as agreement. ``change_point`` is the caller's measured
    change-point test; None is no change point."""
    checked = GatePolicy.model_validate(policy)
    return _robustness(
        _window(episodes, checked),
        checked,
        neighbour_centres,
        long_mean,
        recent_mean,
        GridPoint.model_validate(grid_point),
        change_point,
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


def elond_log_threshold(budget: ELondBudget) -> Decimal:
    """quantize(ln(next_threshold)): the one e-LOND discovery threshold (PLAN 5.5 E >= 1/alpha_j).

    ELondBudget.advance passes a test exactly when quantize(log E) is at least this value, so
    the S1 verdict (``log_threshold``, ``discovered``) and learn_admission read the very test
    the budget's own advance applies. ln(1/alpha_j) of the floored level alpha_j is a different
    number for most j >= 2 (40 quanta above it at j = 2: 1/0.016666666666 against exactly 60)
    and is never the discovery threshold; alpha_j still sets the e-process and its confidence
    sequence."""
    threshold = budget.next_threshold
    if threshold is None:
        raise ValueError("the e-LOND budget has no testable level left")
    with localcontext(LEARN_CTX):
        return quantize(threshold.ln())


def evaluate_study(
    episodes: Sequence[PairedEpisode],
    *,
    policy: GatePolicy,
    budget: ELondBudget,
    overlap_lags: int | None,
    evidence: LoosenEvidence,
    prereg_hash: str,
    variant_ref: str,
) -> StudyVerdict:
    """S1 SHADOW verdict of one pre-registered variant against its champion (PLAN 5.5).

    ``budget`` is the lineage's e-LOND state at registration: its next level alpha_j is the
    level this study is tested at, and ``elond_log_threshold`` of it the discovery threshold.
    ``overlap_lags`` is the measured episode overlap for the Newey-West correction; None leaves
    the effective sample unknown, which fails its floor. ``evidence`` holds the measured cell
    facts; an ESTIMATE share above one half, or an unknown one (None), doubles the n_eff floor
    (PLAN 5.6). ``prereg_hash`` and ``variant_ref`` are the registration and the registered
    variant this study measured; the verdict carries them (required, no default)."""
    checked = GatePolicy.model_validate(policy)
    cell = LoosenEvidence.model_validate(evidence)
    share = cell.estimate_share
    min_obs = checked.s1_min_obs * (
        ESTIMATE_FLOOR_MULTIPLE if share is None or Fraction(share) > ESTIMATE_MAJORITY else 1
    )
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
    log_e = quantize(process.log_e)
    log_threshold = elond_log_threshold(budget)
    discovered = log_e >= log_threshold
    effective = _effective(tuple(row.d for row in rows), rows, overlap_lags)
    own_effective = _effective(tuple(row.own for row in rows), rows, overlap_lags)
    own_lcb = _own_lcb(rows, own_effective)
    symbols = len({row.episode.symbol for row in rows})
    regimes = _known_regimes(rows, checked.s1_min_per_regime)
    days = len({row.day for row in rows})
    report = _robustness(
        window,
        checked,
        cell.neighbour_centres,
        cell.long_mean,
        cell.recent_mean,
        cell.grid_point,
        cell.change_point,
    )
    failed = {
        GateRefusal.NO_DISCOVERY: not discovered,
        GateRefusal.N_EFF_BELOW_FLOOR: effective is None or effective < min_obs,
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
        cs_lower = quantize(sequence.lower * 2 * clip - clip)
        cs_upper = quantize(sequence.upper * 2 * clip - clip)
    return StudyVerdict(
        stage="S1",
        policy_hash=checked.policy_hash,
        prereg_hash=prereg_hash,
        variant_ref=variant_ref,
        passed=not refusals,
        refusals=refusals,
        discovered=discovered,
        n=len(rows),
        n_eff=effective,
        log_e=log_e,
        log_threshold=log_threshold,
        e_value=process.e_value(),
        threshold=budget.next_threshold,
        alpha_j=alpha_j,
        j=budget.tests + 1,
        cs_lower=cs_lower,
        cs_upper=cs_upper,
        own_n_eff=own_effective,
        own_lcb90=own_lcb,
        min_obs=min_obs,
        estimate_share=share,
        symbols=symbols,
        regimes=regimes,
        days=days,
        excluded_counts=window.excluded_counts,
        window_start_ns=window.start_ns,
        window_end_ns=window.end_ns,
        robustness=report,
    )


class PaperRefusal(StrEnum):
    """Why an S2 PAPER study does not pass; the declaration order is the canonical order."""

    S1_NOT_PASSED = "S1_NOT_PASSED"
    DATA_NOT_FRESH = "DATA_NOT_FRESH"
    TRADES_BELOW_FLOOR = "TRADES_BELOW_FLOOR"
    N_EFF_BELOW_FLOOR = "N_EFF_BELOW_FLOOR"
    DAYS_BELOW_FLOOR = "DAYS_BELOW_FLOOR"
    CS_LOWER_BELOW_FLOOR = "CS_LOWER_BELOW_FLOOR"
    MEAN_NOT_POSITIVE = "MEAN_NOT_POSITIVE"
    SLIPPAGE_ABOVE_MODEL = "SLIPPAGE_ABOVE_MODEL"
    FREQUENCY_OUTSIDE_BAND = "FREQUENCY_OUTSIDE_BAND"
    PROTECTION_INCIDENT = "PROTECTION_INCIDENT"
    EXCLUDED_SHARE_ABOVE_CAP = "EXCLUDED_SHARE_ABOVE_CAP"


class PaperVerdict(LabModel):
    """S2 PAPER verdict on fresh paired paper trades after a passed S1; data, never authority.

    cs_lower/cs_upper are the confidence sequence of the clipped paired difference d in R at
    the one-sided level s2_cs_alpha per side. A ratio is None when its input was not measured,
    which refuses its floor. ``prereg_hash`` and ``variant_ref`` are the S1 verdict's own
    registration and variant (evaluate_paper_stage refuses an S1 verdict of another one); Core
    binds the hash to the trial ledger.

    Seven named guards below check what the verdict's own numbers decide without the policy, so
    a hand-built verdict cannot pass beside them: the window order, stale data, a protection
    incident, an unmeasured n_eff, slippage or frequency, and the sign of mean_d. Not guarded
    yet (next-round work): the count implications (every s2_min_* is at least 1, so n == 0
    refuses TRADES_BELOW_FLOOR, days == 0 DAYS_BELOW_FLOOR and n_eff < 1 N_EFF_BELOW_FLOOR) and
    the n/days/mean_d cross-field check. The floors that need the policy (trades, n_eff, days,
    cs_lower, slippage, frequency band, excluded share) stay the producer's; Core re-derives
    them from the bound policy."""

    stage: Literal["S2"]
    policy_hash: Sha256Hex
    prereg_hash: Sha256Hex
    variant_ref: Ref
    passed: StrictBool
    refusals: tuple[PaperRefusal, ...]
    n: NonNegativeCount
    n_eff: Annotated[LearningRecordDecimal, Field(ge=0)] | None
    days: NonNegativeCount
    mean_d: LearningRecordDecimal | None
    cs_alpha: OneSidedLevel
    cs_lower: LearningRecordDecimal
    cs_upper: LearningRecordDecimal
    slippage_ratio: Annotated[LearningRecordDecimal, Field(ge=0)] | None
    trades_per_day: Annotated[LearningRecordDecimal, Field(ge=0)]
    frequency_ratio: Annotated[LearningRecordDecimal, Field(ge=0)] | None
    protection_incidents: NonNegativeCount | None
    excluded_counts: tuple[tuple[Ref, NonNegativeCount], ...]
    s1_window_end_ns: Nanoseconds
    window_start_ns: Nanoseconds
    window_end_ns: Nanoseconds

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.refusals != tuple(x for x in PaperRefusal if x in self.refusals):
            raise ValueError("refusal reasons are distinct in catalogue order")
        if self.passed is bool(self.refusals):
            raise ValueError("a verdict passes exactly when it carries no refusal")
        _paper_window_ordered(self)
        names = tuple(key for key, _ in self.excluded_counts)
        if names != tuple(sorted(set(names))):
            raise ValueError("excluded counts use distinct sorted reasons")
        _paper_fresh(self)
        _paper_protection(self)
        _paper_n_eff_measured(self)
        _paper_slippage_measured(self)
        _paper_frequency_measured(self)
        _paper_mean_sign(self)
        return self


def _paper_window_ordered(verdict: PaperVerdict) -> None:
    """The paper evidence window never ends before it starts (named so a mutant can delete it)."""
    if verdict.window_end_ns < verdict.window_start_ns:
        raise ValueError("evidence window is ordered")


def _paper_fresh(verdict: PaperVerdict) -> None:
    """DATA_NOT_FRESH exactly when the paper window starts at or before the S1 window end."""
    stale = verdict.window_start_ns <= verdict.s1_window_end_ns
    if stale is not (PaperRefusal.DATA_NOT_FRESH in verdict.refusals):
        raise ValueError(
            "DATA_NOT_FRESH is carried exactly when the paper window starts at or before"
            " the S1 window end"
        )


def _paper_protection(verdict: PaperVerdict) -> None:
    """PROTECTION_INCIDENT exactly when the incident count is unmeasured or positive."""
    incidents = verdict.protection_incidents
    raised = incidents is None or incidents > 0
    if raised is not (PaperRefusal.PROTECTION_INCIDENT in verdict.refusals):
        raise ValueError(
            "PROTECTION_INCIDENT is carried exactly when the incidents are unmeasured or positive"
        )


def _paper_n_eff_measured(verdict: PaperVerdict) -> None:
    """An unknown effective sample refuses its floor (a known one needs the policy)."""
    if verdict.n_eff is None and PaperRefusal.N_EFF_BELOW_FLOOR not in verdict.refusals:
        raise ValueError("an unmeasured n_eff carries N_EFF_BELOW_FLOOR")


def _paper_slippage_measured(verdict: PaperVerdict) -> None:
    """An unmeasured slippage ratio refuses its multiple (a measured one needs the policy)."""
    if verdict.slippage_ratio is None and PaperRefusal.SLIPPAGE_ABOVE_MODEL not in verdict.refusals:
        raise ValueError("an unmeasured slippage ratio carries SLIPPAGE_ABOVE_MODEL")


def _paper_frequency_measured(verdict: PaperVerdict) -> None:
    """An unmeasured frequency ratio refuses its band (a measured one needs the policy)."""
    if (
        verdict.frequency_ratio is None
        and PaperRefusal.FREQUENCY_OUTSIDE_BAND not in verdict.refusals
    ):
        raise ValueError("an unmeasured frequency ratio carries FREQUENCY_OUTSIDE_BAND")


def _paper_mean_sign(verdict: PaperVerdict) -> None:
    """MEAN_NOT_POSITIVE against the displayed mean_d.

    mean_d is ``_display`` of the exact Fraction mean: a 34-digit LEARN_CTX quotient (sign
    kept, never zero for a nonzero mean) quantized half even to OUTPUT_QUANTUM. Rounding is
    monotone and maps 0 to 0, so a positive mean_d implies a positive mean and a negative one a
    negative mean, but a displayed zero (0 or -0) can come from a mean of 0 or of +/- half a
    quantum or less. None or a negative mean_d needs the refusal, a positive one forbids it and
    a displayed zero decides nothing."""
    refused = PaperRefusal.MEAN_NOT_POSITIVE in verdict.refusals
    mean = verdict.mean_d
    if (mean is None or mean < 0) and not refused:
        raise ValueError("an unmeasured or negative mean_d carries MEAN_NOT_POSITIVE")
    if mean is not None and mean > 0 and refused:
        raise ValueError("a positive mean_d never carries MEAN_NOT_POSITIVE")


def _incidents(value: int | None) -> int | None:
    incidents: object = value
    if incidents is None:
        return None
    if type(incidents) is not int or incidents < 0:
        raise ValueError("protection incidents are a native nonnegative count")
    return incidents


def _predicted(value: Decimal | None) -> Decimal | None:
    if value is None:
        return None
    predicted = native_decimal(value)
    if predicted <= 0:
        raise ValueError("the predicted trade frequency is positive")
    return predicted


def _s1_same_registration(prior: StudyVerdict, prereg_hash: str) -> None:
    """S2 follows the S1 verdict of its own pre-registration (named so a mutant can delete it)."""
    if prior.prereg_hash != prereg_hash:
        raise ValueError("the S1 verdict belongs to another pre-registration")


def _s1_same_variant(prior: StudyVerdict, variant_ref: str) -> None:
    """S2 follows the S1 verdict of its own variant: a passed S1 of variant A never carries the
    paper trades of variant B (named so a mutant can delete it)."""
    if prior.variant_ref != variant_ref:
        raise ValueError("the S1 verdict measured another variant")


def evaluate_paper_stage(  # noqa: PLR0913 - every fact, policy and identity input is explicit
    episodes: Sequence[PairedEpisode],
    *,
    policy: GatePolicy,
    s1: StudyVerdict,
    overlap_lags: int | None,
    slippage: SlippageEvidence | None,
    predicted_trades_per_day: Decimal | None,
    protection_incidents: int | None,
    prereg_hash: str,
    variant_ref: str,
) -> PaperVerdict:
    """S2 PAPER verdict (PLAN 5.5 stage table) of the variant's paired paper trades.

    ``episodes`` are the paired paper trades (one slot per trade, both versions on the same
    fill model); their frequency is every slot, excluded ones too, over the UTC days the window
    spans. ``s1`` is the variant's S1 verdict under the same policy, registration and variant:
    S2 never passes without a passed S1 (no stage skip) and uses only trades after its window.
    ``slippage`` is the measured paper slippage beside the model's, ``predicted_trades_per_day``
    the S1 frequency prediction and ``protection_incidents`` the count of protection incidents
    in the window. ``prereg_hash`` and ``variant_ref`` are the registration and the variant the
    paper trades belong to (required, no default); an S1 verdict of another one is refused. A
    missing input (None) refuses its floor; it is never read as a pass."""
    checked = GatePolicy.model_validate(policy)
    prior = StudyVerdict.model_validate(s1)
    if prior.policy_hash != checked.policy_hash:
        raise ValueError("the S1 verdict was made under another policy")
    _s1_same_registration(prior, prereg_hash)
    _s1_same_variant(prior, variant_ref)
    incidents = _incidents(protection_incidents)
    predicted = _predicted(predicted_trades_per_day)
    evidence = None if slippage is None else SlippageEvidence.model_validate(slippage)
    window = _window(episodes, checked)
    rows = window.rows
    level = checked.s2_cs_alpha
    with localcontext(LEARN_CTX):
        # EbEProcess bounds are two-sided at alpha (ln(2/alpha)): each side is alpha/2.
        process = EbEProcess(alpha=2 * level, lambda_cap=checked.lambda_cap)
    for row in rows:
        process = process.update(row.x)
    effective = _effective(tuple(row.d for row in rows), rows, overlap_lags)
    days = len({row.day for row in rows})
    mean = sum((Fraction(row.d) for row in rows), Fraction(0)) / len(rows) if rows else None
    slip = None if evidence is None else Fraction(evidence.paper) / Fraction(evidence.model)
    per_day = Fraction(window.total, window.end_ns // DAY_NS - window.start_ns // DAY_NS + 1)
    frequency = None if predicted is None else per_day / Fraction(predicted)
    band = Fraction(checked.s2_frequency_band)
    sequence = process.confidence_sequence
    with localcontext(LEARN_CTX):
        clip = checked.clip_r
        cs_lower = quantize(sequence.lower * 2 * clip - clip)
        cs_upper = quantize(sequence.upper * 2 * clip - clip)
    failed = {
        PaperRefusal.S1_NOT_PASSED: not prior.passed,
        PaperRefusal.DATA_NOT_FRESH: window.start_ns <= prior.window_end_ns,
        PaperRefusal.TRADES_BELOW_FLOOR: len(rows) < checked.s2_min_trades,
        PaperRefusal.N_EFF_BELOW_FLOOR: effective is None or effective < checked.s2_min_n_eff,
        PaperRefusal.DAYS_BELOW_FLOOR: days < checked.s2_min_days,
        PaperRefusal.CS_LOWER_BELOW_FLOOR: cs_lower < checked.s2_cs_lower_floor,
        PaperRefusal.MEAN_NOT_POSITIVE: mean is None or mean <= 0,
        PaperRefusal.SLIPPAGE_ABOVE_MODEL: (
            slip is None or slip > Fraction(checked.s2_slippage_multiple)
        ),
        PaperRefusal.FREQUENCY_OUTSIDE_BAND: (
            frequency is None or not 1 - band <= frequency <= 1 + band
        ),
        PaperRefusal.PROTECTION_INCIDENT: incidents is None or incidents > 0,
        PaperRefusal.EXCLUDED_SHARE_ABOVE_CAP: (
            Fraction(window.excluded, window.total) > Fraction(checked.max_excluded_share)
        ),
    }
    refusals = tuple(reason for reason in PaperRefusal if failed[reason])
    return PaperVerdict(
        stage="S2",
        policy_hash=checked.policy_hash,
        prereg_hash=prereg_hash,
        variant_ref=variant_ref,
        passed=not refusals,
        refusals=refusals,
        n=len(rows),
        n_eff=effective,
        days=days,
        mean_d=None if mean is None else _display(mean),
        cs_alpha=level,
        cs_lower=cs_lower,
        cs_upper=cs_upper,
        slippage_ratio=None if slip is None else _display(slip),
        trades_per_day=_display(per_day),
        frequency_ratio=None if frequency is None else _display(frequency),
        protection_incidents=incidents,
        excluded_counts=window.excluded_counts,
        s1_window_end_ns=prior.window_end_ns,
        window_start_ns=window.start_ns,
        window_end_ns=window.end_ns,
    )
