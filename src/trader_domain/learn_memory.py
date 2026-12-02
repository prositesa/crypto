"""LE11 pure kernel: lesson ladder, pattern discovery V0-V5 and the MemoryRecord (L0).

Learning PLAN LE11 (lesson ladder, pattern discovery V0-V5, MemoryRecord with the M§41 fields)
and 5.2 (INSUFFICIENT_DATA below n_eff 30 or when the half-width is above 0.5R). Everything here
is a deterministic function of caller-supplied facts and a caller-owned policy: no clock, entropy,
storage, table, brain call or configuration default. The caller supplies the exchange time
(``at_ns``), the latest observation time (``last_observed_ns``), the independent events and the
1,000 matched-baseline draws; nothing here draws a random number.

Lesson text is DATA typed ``brain_pack.LessonText`` (1 to 300 printable ASCII characters, the
brain pack's own rule, reused rather than restated); this module never edits it and no decision
here ever reads it. A lesson never sets a gate statistic or a prior. A verdict or record is DATA;
it publishes, persists and authenticates nothing.

Pattern pipeline stages (each stage refuses with its own closed verdict):
    V0  independent events: per symbol, consecutive events at least ``min_spacing_ns`` apart, and
        at least ``min_events`` discovery events; the confirmation check (V3) applies the same
        spacing inside the confirmation data and across the registration boundary (each symbol's
        first confirmation event at least ``min_spacing_ns`` after its last discovery event).
        Cross-symbol clustering is the caller's duty: events arrive already thinned across
        symbols (learning PLAN section 6: correlated trades in one cluster-hour count as about
        one; M§43: LONG BTC + ETH + SOL is not three independent risks). No cross-symbol spacing
        rule is set here; such a policy is an owner decision, not invented by this kernel;
    V1  empirical one-sided p-value against the 1,000 matched-baseline draws:
        (1 + #{draw >= mean}) / 1001, with the EXACT rational mean (``_exact_mean``); only the
        means stored in a PatternResult are quantized to 1e-12;
    V2  Benjamini-Hochberg step-up over the family at the caller-owned q (0.10 by the plan);
    V3  pre-registered confirmation on later data (every event after ``registered_ns``) with its
        own 1,000 draws and its own exact mean, at the caller-owned ``confirm_alpha``;
    V4  at least 3 symbols, and both chronological halves of the discovery data above the
        discovery baseline mean;
    V5  regime split: per regime bucket with at least ``min_regime_events`` events; all positive is
        VALIDATED, some positive is REGIME_SPECIFIC (only those regimes), none is NOT_ROBUST.
Only VALIDATED or REGIME_SPECIFIC may become a hypothesis.
"""

from collections.abc import Mapping, Sequence
from decimal import Decimal, localcontext
from enum import StrEnum
from fractions import Fraction
from types import MappingProxyType
from typing import Annotated, Final, Literal, Self

from pydantic import Field, StrictBool, StrictInt, model_validator

from trader_domain.brain_pack import LessonText, RegimeBucket
from trader_domain.exchange_models import Symbol
from trader_domain.lab_vocab import INT64_MAX, LabModel, Nanoseconds, Ref
from trader_domain.learn_records import (
    ExactRatio,
    LearningRawDecimal,
    LearningRecordDecimal,
    Share,
)
from trader_domain.learn_stats import (
    LEARN_CTX,
    OUTPUT_QUANTUM,
    Z90,
    bounds,
    n_eff,
    native_decimal,
    quantize,
)
from trader_domain.learn_stats import wilson as wilson_bounds
from trader_domain.risk_records import Sha256Hex

D = Decimal
DAY_NS: Final = 86_400_000_000_000
LESSON_EXPIRY_NS: Final = 180 * DAY_NS
"""PLAN LE11: a claim unobserved for 180 days becomes EXPIRED."""
BASELINE_DRAWS: Final = 1000
"""PLAN LE11: a matched baseline with 1,000 draws (supplied by the caller, never drawn here)."""
MIN_PATTERN_SYMBOLS: Final = 3
"""PLAN LE11: at least 3 symbols."""
MIN_MEMORY_N_EFF: Final = D(30)
"""PLAN 5.2 / M§41: INSUFFICIENT_DATA below n_eff 30."""
MAX_HALF_WIDTH_R: Final = D("0.5")
"""PLAN 5.2 / M§41: INSUFFICIENT_DATA when the interval half-width is above 0.5R."""
MAX_PATTERN_EVENTS: Final = 100_000
"""Engineering allocation bound for one candidate's events, not a statistical rule."""
MAX_PATTERN_FAMILY: Final = 10_000
"""Engineering allocation bound for one Benjamini-Hochberg family, not a statistical rule."""
MAX_CONDITIONS: Final = 16
"""Engineering bound for the references naming one pattern's conditions."""
MAX_CENTRE_SKEW_QUANTA: Final = 2
"""The largest skew ``(upper - mean) - (mean - lower)`` of a genuine ``window_estimate`` interval,
in 1e-12 output quanta (learn_stats.OUTPUT_QUANTUM), derived from the producer's code:

learn_stats.bounds rounds ``mean - w`` and ``mean + w`` from the UNQUANTIZED mean (each a sum at
34 digits, then quantize) and window_estimate rounds the mean itself (one quantize). The three
rounding errors are at most 0.55, 0.55 and 0.5 quanta (the 34-digit sum adds at most 0.05 quanta
below 1e21; from 1e21 it already lands on the grid, and from 1e22 quantize refuses). Upper, lower
and mean are all on the grid, so the skew is a whole number of quanta of size at most
0.55 + 0.55 + 2 x 0.5 = 2.1, hence at most 2. Mean 0.2000000000005 with standard error 6.25E-10
(w = 8.01E-10 exactly) reaches it: lower 0.199999999200, mean 0.200000000000, upper
0.200000000802."""
_QUANTUM: Final = Fraction(OUTPUT_QUANTUM)

Count = Annotated[StrictInt, Field(ge=1, le=INT64_MAX)]
OpenShare = Annotated[LearningRawDecimal, Field(gt=0, lt=1)]


def _exchange_ns(value: int) -> int:
    if type(value) is not int or not 0 <= value <= INT64_MAX:
        raise ValueError("exchange time must be an exact integer in range")
    return value


# --- (1) the lesson ladder ----------------------------------------------------------------------


class LessonState(StrEnum):
    CANDIDATE = "CANDIDATE"
    SUPPORTED = "SUPPORTED"
    VALIDATED = "VALIDATED"
    APPLIED = "APPLIED"
    REFUTED = "REFUTED"
    EXPIRED = "EXPIRED"


_S = LessonState
LEGAL_TRANSITIONS: Final[Mapping[LessonState, frozenset[LessonState]]] = MappingProxyType(
    {
        _S.CANDIDATE: frozenset({_S.SUPPORTED, _S.REFUTED, _S.EXPIRED}),
        _S.SUPPORTED: frozenset({_S.VALIDATED, _S.REFUTED, _S.EXPIRED}),
        _S.VALIDATED: frozenset({_S.APPLIED, _S.REFUTED, _S.EXPIRED}),
        _S.APPLIED: frozenset({_S.REFUTED, _S.EXPIRED}),
        _S.REFUTED: frozenset(),
        _S.EXPIRED: frozenset(),
    }
)
"""The only legal moves; REFUTED and EXPIRED are terminal. Anything else raises."""


class IllegalLessonTransitionError(ValueError):
    """A move outside LEGAL_TRANSITIONS, from a terminal state, or against the 180-day rule."""


class Lesson(LabModel):
    """One claim. ``text`` is DATA (``brain_pack.LessonText``): no decision here reads it."""

    lesson_ref: Ref
    text: LessonText
    state: LessonState
    created_ns: Nanoseconds
    last_observed_ns: Nanoseconds

    @model_validator(mode="after")
    def _coherent(self) -> Self:
        if self.last_observed_ns < self.created_ns:
            raise ValueError("a lesson is not observed before it exists")
        return self


def _unobserved_too_long(previous_ns: int, latest_ns: int, at_ns: int) -> bool:
    """True when either gap without an observation reached 180 days."""
    return latest_ns - previous_ns >= LESSON_EXPIRY_NS or at_ns - latest_ns >= LESSON_EXPIRY_NS


def _checked_times(lesson: Lesson, at_ns: int, last_observed_ns: int) -> Lesson:
    checked = Lesson.model_validate(lesson)
    _exchange_ns(at_ns)
    _exchange_ns(last_observed_ns)
    if not checked.last_observed_ns <= last_observed_ns <= at_ns:
        raise ValueError("observation time never regresses and never lies in the future")
    return checked


def lesson_transition(
    lesson: Lesson, target: LessonState, *, at_ns: int, last_observed_ns: int
) -> Lesson:
    """Move one lesson along the ladder at exchange time ``at_ns``.

    EXPIRED is legal only when the claim went 180 days unobserved; then it is the ONLY legal
    target (a stale claim is never promoted, refuted or re-observed).
    """
    checked = _checked_times(lesson, at_ns, last_observed_ns)
    target = LessonState(target)
    if target not in LEGAL_TRANSITIONS[checked.state]:
        raise IllegalLessonTransitionError(
            f"{checked.state} -> {target} is not a legal lesson move"
        )
    stale = _unobserved_too_long(checked.last_observed_ns, last_observed_ns, at_ns)
    if stale and target is not LessonState.EXPIRED:
        raise IllegalLessonTransitionError(
            "a claim unobserved for 180 days can only become EXPIRED"
        )
    if target is LessonState.EXPIRED and not stale:
        raise IllegalLessonTransitionError("EXPIRED needs 180 days without an observation")
    return Lesson(
        lesson_ref=checked.lesson_ref,
        text=checked.text,
        state=target,
        created_ns=checked.created_ns,
        last_observed_ns=last_observed_ns,
    )


def record_observation(lesson: Lesson, *, at_ns: int, last_observed_ns: int) -> Lesson:
    """Refresh the observation time without a state change; a stale or terminal claim refuses."""
    checked = _checked_times(lesson, at_ns, last_observed_ns)
    if not LEGAL_TRANSITIONS[checked.state]:
        raise IllegalLessonTransitionError("a terminal lesson is not observed again")
    if _unobserved_too_long(checked.last_observed_ns, last_observed_ns, at_ns):
        raise IllegalLessonTransitionError(
            "a claim unobserved for 180 days can only become EXPIRED"
        )
    return Lesson(
        lesson_ref=checked.lesson_ref,
        text=checked.text,
        state=checked.state,
        created_ns=checked.created_ns,
        last_observed_ns=last_observed_ns,
    )


def expire_if_stale(lesson: Lesson, *, at_ns: int) -> Lesson:
    """The 180-day rule applied at ``at_ns``: a stale non-terminal claim becomes EXPIRED."""
    checked = _checked_times(lesson, at_ns, lesson.last_observed_ns)
    if not LEGAL_TRANSITIONS[checked.state] or at_ns - checked.last_observed_ns < LESSON_EXPIRY_NS:
        return checked
    return lesson_transition(
        checked, LessonState.EXPIRED, at_ns=at_ns, last_observed_ns=checked.last_observed_ns
    )


# --- (2) pattern discovery V0-V5 ----------------------------------------------------------------


class PatternVerdict(StrEnum):
    NOT_INDEPENDENT = "NOT_INDEPENDENT"
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"
    NOT_SIGNIFICANT = "NOT_SIGNIFICANT"
    NOT_CONFIRMED = "NOT_CONFIRMED"
    NOT_ROBUST = "NOT_ROBUST"
    VALIDATED = "VALIDATED"
    REGIME_SPECIFIC = "REGIME_SPECIFIC"


HYPOTHESIS_VERDICTS: Final = frozenset({PatternVerdict.VALIDATED, PatternVerdict.REGIME_SPECIFIC})


def may_become_hypothesis(verdict: PatternVerdict) -> bool:
    """PLAN LE11: only VALIDATED or REGIME_SPECIFIC patterns become hypotheses."""
    return PatternVerdict(verdict) in HYPOTHESIS_VERDICTS


PatternStage = Literal["V0", "V1", "V2", "V3", "V4", "V5"]
Baseline = Annotated[
    tuple[LearningRecordDecimal, ...],
    Field(min_length=BASELINE_DRAWS, max_length=BASELINE_DRAWS),
]


class PatternEvent(LabModel):
    """One independent event: its outcome in R, its symbol and its regime bucket."""

    event_ref: Ref
    symbol: Symbol
    at_ns: Nanoseconds
    outcome_r: LearningRecordDecimal
    regime: RegimeBucket


Events = Annotated[tuple[PatternEvent, ...], Field(max_length=MAX_PATTERN_EVENTS)]


class PatternCandidate(LabModel):
    """A pre-registered candidate: discovery data up to ``registered_ns``, confirmation after."""

    pattern_ref: Ref
    registered_ns: Nanoseconds
    discovery: Events
    discovery_baseline: Baseline
    confirmation: Events
    confirmation_baseline: Baseline

    @model_validator(mode="after")
    def _pre_registered(self) -> Self:
        for events in (self.discovery, self.confirmation):
            keys = [(event.at_ns, event.event_ref) for event in events]
            if keys != sorted(keys):
                raise ValueError("pattern events are in canonical time/reference order")
        refs = [event.event_ref for event in (*self.discovery, *self.confirmation)]
        if len(set(refs)) != len(refs):
            raise ValueError("a pattern event occurs once")
        if any(event.at_ns > self.registered_ns for event in self.discovery):
            raise ValueError("discovery data ends at the pre-registration")
        if any(event.at_ns <= self.registered_ns for event in self.confirmation):
            raise ValueError("confirmation uses only data after the pre-registration")
        return self


class PatternPolicy(LabModel):
    """Caller-owned thresholds (fdr_q is 0.10 by the plan); not registered config defaults."""

    policy_hash: Sha256Hex
    fdr_q: OpenShare
    confirm_alpha: OpenShare
    min_spacing_ns: Count
    min_events: Count
    min_regime_events: Count


class PatternResult(LabModel):
    pattern_ref: Ref
    verdict: PatternVerdict
    stage: PatternStage
    discovery_mean_r: LearningRecordDecimal | None
    discovery_p: ExactRatio | None
    bh_rejected: StrictBool
    confirmation_mean_r: LearningRecordDecimal | None
    confirmation_p: ExactRatio | None
    symbols: Annotated[StrictInt, Field(ge=0, le=MAX_PATTERN_EVENTS)]
    half_means_r: tuple[LearningRecordDecimal, LearningRecordDecimal] | None
    positive_regimes: tuple[RegimeBucket, ...]
    other_regimes: tuple[RegimeBucket, ...]

    @model_validator(mode="after")
    def _coherent(self) -> Self:
        if may_become_hypothesis(self.verdict) and (
            not self.bh_rejected or self.stage != "V5" or not self.positive_regimes
        ):
            raise ValueError("a hypothesis-eligible pattern passed every stage")
        if self.verdict is PatternVerdict.VALIDATED and self.other_regimes:
            raise ValueError("VALIDATED holds in every evaluated regime")
        if self.verdict is PatternVerdict.REGIME_SPECIFIC and not self.other_regimes:
            raise ValueError("REGIME_SPECIFIC excludes at least one evaluated regime")
        return self


def _mean(values: Sequence[Decimal]) -> Decimal:
    """The mean quantized to 1e-12: the value a PatternResult stores (and V4/V5 compare)."""
    with localcontext(LEARN_CTX):
        return quantize(sum(map(native_decimal, values), D(0)) / D(len(values)))


def _exact_mean(values: Sequence[Decimal]) -> Fraction:
    """The exact rational mean V1 compares the draws with; never a rounded value."""
    return sum((Fraction(native_decimal(value)) for value in values), Fraction(0)) / len(values)


def empirical_p(observed: Decimal | Fraction, draws: Sequence[Decimal]) -> Fraction:
    """One-sided empirical p: (1 + #{draw >= observed}) / (1 + draws); exact rational.

    ``observed`` is compared exactly: V1 passes the exact Fraction mean (``_exact_mean``), so a
    draw equal to the true mean is counted even where the 1e-12 rounding of the mean lies above it
    (a rounded mean would make p too small, anti-conservative). A native Decimal is also exact.
    """
    exact = observed if isinstance(observed, Fraction) else Fraction(native_decimal(observed))
    if len(draws) != BASELINE_DRAWS:
        raise ValueError("the matched baseline has exactly 1,000 draws")
    at_least = sum(1 for draw in draws if Fraction(native_decimal(draw)) >= exact)
    return Fraction(1 + at_least, 1 + BASELINE_DRAWS)


def benjamini_hochberg(p_values: Sequence[Fraction], q: Fraction) -> tuple[bool, ...]:
    """BH step-up: reject the k smallest p for the largest k with p_(k) <= k q / m."""
    if not 0 < q < 1 or any(type(p) is not Fraction or not 0 < p <= 1 for p in p_values):
        raise ValueError("BH needs exact p-values in (0, 1] and q in (0, 1)")
    m = len(p_values)
    order = sorted(range(m), key=lambda index: (p_values[index], index))
    cut = 0
    for rank, index in enumerate(order, start=1):
        if p_values[index] <= Fraction(rank, m) * q:
            cut = rank
    rejected = set(order[:cut])
    return tuple(index in rejected for index in range(m))


def _independent(events: Sequence[PatternEvent], spacing_ns: int) -> bool:
    last: dict[str, int] = {}
    for event in events:
        previous = last.get(event.symbol)
        if previous is not None and event.at_ns - previous < spacing_ns:
            return False
        last[event.symbol] = event.at_ns
    return True


def _spaced_across(
    before: Sequence[PatternEvent], after: Sequence[PatternEvent], spacing_ns: int
) -> bool:
    """V0 across the registration boundary: per symbol, the first ``after`` event is at least
    ``spacing_ns`` after the last ``before`` event (both are in canonical time order).

    Per symbol only: cross-symbol clustering is the caller's (see the module docstring)."""
    last = {event.symbol: event.at_ns for event in before}
    first: dict[str, int] = {}
    for event in after:
        first.setdefault(event.symbol, event.at_ns)
    return all(
        at_ns - last[symbol] >= spacing_ns for symbol, at_ns in first.items() if symbol in last
    )


def _result(
    candidate: PatternCandidate, verdict: PatternVerdict, stage: PatternStage, **known: object
) -> PatternResult:
    fields: dict[str, object] = {
        "discovery_mean_r": None,
        "discovery_p": None,
        "bh_rejected": False,
        "confirmation_mean_r": None,
        "confirmation_p": None,
        "symbols": len({event.symbol for event in candidate.discovery}),
        "half_means_r": None,
        "positive_regimes": (),
        "other_regimes": (),
    }
    fields.update(known)
    return PatternResult.model_validate(
        {"pattern_ref": candidate.pattern_ref, "verdict": verdict, "stage": stage, **fields}
    )


def _after_bh(
    candidate: PatternCandidate, policy: PatternPolicy, known: dict[str, object]
) -> PatternResult:
    confirmation = candidate.confirmation
    if len(confirmation) < policy.min_events:
        return _result(candidate, PatternVerdict.INSUFFICIENT_DATA, "V3", **known)
    spacing = policy.min_spacing_ns
    if not _independent(confirmation, spacing) or not _spaced_across(
        candidate.discovery, confirmation, spacing
    ):
        return _result(candidate, PatternVerdict.NOT_INDEPENDENT, "V3", **known)
    outcomes = [event.outcome_r for event in confirmation]
    confirm_mean = _mean(outcomes)
    confirm_p = empirical_p(_exact_mean(outcomes), candidate.confirmation_baseline)
    known |= {"confirmation_mean_r": confirm_mean, "confirmation_p": ExactRatio.of(confirm_p)}
    if confirm_p > Fraction(policy.confirm_alpha):
        return _result(candidate, PatternVerdict.NOT_CONFIRMED, "V3", **known)
    return _robust(candidate, policy, known)


def _robust(
    candidate: PatternCandidate, policy: PatternPolicy, known: dict[str, object]
) -> PatternResult:
    baseline_mean = _mean(candidate.discovery_baseline)
    discovery = candidate.discovery
    half = len(discovery) // 2
    halves = (discovery[:half], discovery[half:])
    if not all(halves):
        return _result(candidate, PatternVerdict.NOT_ROBUST, "V4", **known)
    half_means = tuple(_mean([event.outcome_r for event in part]) for part in halves)
    known["half_means_r"] = half_means
    symbols = len({event.symbol for event in discovery})
    if symbols < MIN_PATTERN_SYMBOLS or any(mean <= baseline_mean for mean in half_means):
        return _result(candidate, PatternVerdict.NOT_ROBUST, "V4", **known)
    return _regime_split(candidate, policy, known, baseline_mean)


def _regime_split(
    candidate: PatternCandidate,
    policy: PatternPolicy,
    known: dict[str, object],
    baseline_mean: Decimal,
) -> PatternResult:
    by_regime: dict[RegimeBucket, list[Decimal]] = {}
    for event in (*candidate.discovery, *candidate.confirmation):
        by_regime.setdefault(event.regime, []).append(event.outcome_r)
    evaluated = [
        regime
        for regime in RegimeBucket
        if len(by_regime.get(regime, ())) >= policy.min_regime_events
    ]
    if not evaluated:
        return _result(candidate, PatternVerdict.INSUFFICIENT_DATA, "V5", **known)
    positive = tuple(regime for regime in evaluated if _mean(by_regime[regime]) > baseline_mean)
    other = tuple(regime for regime in evaluated if regime not in positive)
    known |= {"positive_regimes": positive, "other_regimes": other}
    if not positive:
        return _result(candidate, PatternVerdict.NOT_ROBUST, "V5", **known)
    verdict = PatternVerdict.REGIME_SPECIFIC if other else PatternVerdict.VALIDATED
    return _result(candidate, verdict, "V5", **known)


def discover_patterns(
    candidates: Sequence[PatternCandidate], policy: PatternPolicy
) -> tuple[PatternResult, ...]:
    """Run V0-V5 over one family; BH (V2) spans every candidate that reached V1."""
    checked_policy = PatternPolicy.model_validate(policy)
    checked = tuple(PatternCandidate.model_validate(candidate) for candidate in candidates)
    if len(checked) > MAX_PATTERN_FAMILY:
        raise ValueError("pattern family exceeds its allocation bound")
    if len({candidate.pattern_ref for candidate in checked}) != len(checked):
        raise ValueError("a pattern occurs once per family")
    results: list[PatternResult | None] = [None] * len(checked)
    tested: list[int] = []
    means: dict[int, Decimal] = {}
    p_values: dict[int, Fraction] = {}
    for index, candidate in enumerate(checked):
        if len(candidate.discovery) < checked_policy.min_events:
            results[index] = _result(candidate, PatternVerdict.INSUFFICIENT_DATA, "V0")
        elif not _independent(candidate.discovery, checked_policy.min_spacing_ns):
            results[index] = _result(candidate, PatternVerdict.NOT_INDEPENDENT, "V0")
        else:
            outcomes = [event.outcome_r for event in candidate.discovery]
            means[index] = _mean(outcomes)
            p_values[index] = empirical_p(_exact_mean(outcomes), candidate.discovery_baseline)
            tested.append(index)
    rejected = benjamini_hochberg(
        [p_values[index] for index in tested], Fraction(checked_policy.fdr_q)
    )
    for index, is_rejected in zip(tested, rejected, strict=True):
        candidate = checked[index]
        known: dict[str, object] = {
            "discovery_mean_r": means[index],
            "discovery_p": ExactRatio.of(p_values[index]),
            "bh_rejected": is_rejected,
        }
        results[index] = (
            _after_bh(candidate, checked_policy, known)
            if is_rejected
            else _result(candidate, PatternVerdict.NOT_SIGNIFICANT, "V2", **known)
        )
    return tuple(result for result in results if result is not None)


# --- (3) the MemoryRecord -----------------------------------------------------------------------


class MemoryWindow(StrEnum):
    LONG = "LONG"
    MEDIUM = "MEDIUM"
    RECENT = "RECENT"


class MemoryStatus(StrEnum):
    ESTIMATED = "ESTIMATED"
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"


def _sufficient(effective_n: Decimal | None, lower: Decimal, upper: Decimal) -> bool:
    if effective_n is None or effective_n < MIN_MEMORY_N_EFF:
        return False
    with localcontext(LEARN_CTX):
        return (upper - lower) / 2 <= MAX_HALF_WIDTH_R


def _on_grid(value: Decimal) -> bool:
    """A whole number of 1e-12 output quanta: the shape learn_stats.quantize writes."""
    return (Fraction(value) / _QUANTUM).denominator == 1


def _centred(mean: Decimal, lower: Decimal, upper: Decimal) -> bool:
    """Centred on the mean as window_estimate builds it, within MAX_CENTRE_SKEW_QUANTA."""
    skew = (Fraction(upper) - Fraction(mean)) - (Fraction(mean) - Fraction(lower))
    return abs(skew) <= MAX_CENTRE_SKEW_QUANTA * _QUANTUM


class WindowEstimate(LabModel):
    """One window's n_eff and 90% interval, or INSUFFICIENT_DATA with no number to pretend on.

    The shape window_estimate writes: ``n_eff`` is None (unknown dependence, no weight) or a
    quantized learn_stats.n_eff, whatever the status; an ESTIMATED mean and interval are on the
    1e-12 output grid (window_estimate writes the mean through learn_stats.quantize and both
    bounds through learn_stats.bounds, which quantizes them), the interval contains its mean and
    is centred on it within MAX_CENTRE_SKEW_QUANTA (learn_stats.bounds builds it from the
    unquantized mean, so exact symmetry is not a property of a genuine window).
    """

    window: MemoryWindow
    n_eff: Annotated[LearningRecordDecimal, Field(ge=0)] | None
    mean_r: LearningRecordDecimal | None
    lower_r: LearningRecordDecimal | None
    upper_r: LearningRecordDecimal | None
    status: MemoryStatus

    @model_validator(mode="after")
    def _honest(self) -> Self:
        if self.n_eff is not None and not _on_grid(self.n_eff):
            raise ValueError("n_eff is None or on the 1e-12 grid, as learn_stats.n_eff writes it")
        numbers = (self.mean_r, self.lower_r, self.upper_r)
        if self.status is MemoryStatus.INSUFFICIENT_DATA:
            if any(value is not None for value in numbers):
                raise ValueError("INSUFFICIENT_DATA carries no estimate")
            return self
        if self.mean_r is None or self.lower_r is None or self.upper_r is None:
            raise ValueError("an estimate carries its mean and interval")
        if not all(_on_grid(value) for value in (self.mean_r, self.lower_r, self.upper_r)):
            raise ValueError("an estimate is on the 1e-12 grid, as window_estimate writes it")
        if not self.lower_r <= self.mean_r <= self.upper_r:
            raise ValueError("the interval contains its mean")
        if not _centred(self.mean_r, self.lower_r, self.upper_r):
            raise ValueError("the interval is centred on its mean, as learn_stats.bounds builds it")
        if not _sufficient(self.n_eff, self.lower_r, self.upper_r):
            raise ValueError("below n_eff 30 or above a 0.5R half-width is INSUFFICIENT_DATA")
        return self


def window_estimate(
    window: MemoryWindow,
    *,
    weights: Sequence[Decimal],
    deff: Decimal | None,
    hac: Decimal | None,
    mean_r: Decimal,
    standard_error_r: Decimal,
) -> WindowEstimate:
    """n_eff by learn_stats.n_eff, the 90% interval by learn_stats.bounds (z 1.2816)."""
    effective = n_eff(weights, deff=deff, hac=hac)
    interval = bounds(mean_r, standard_error_r, z=Z90)
    if _sufficient(effective, interval.lower, interval.upper):
        return WindowEstimate(
            window=window,
            n_eff=effective,
            mean_r=quantize(mean_r),
            lower_r=interval.lower,
            upper_r=interval.upper,
            status=MemoryStatus.ESTIMATED,
        )
    return WindowEstimate(
        window=window,
        n_eff=effective,
        mean_r=None,
        lower_r=None,
        upper_r=None,
        status=MemoryStatus.INSUFFICIENT_DATA,
    )


_WINDOW_ORDER: Final = (MemoryWindow.LONG, MemoryWindow.MEDIUM, MemoryWindow.RECENT)


def _sample_ties(
    sample_size: int, windows: tuple[WindowEstimate, WindowEstimate, WindowEstimate]
) -> None:
    """A Kish n_eff never exceeds the observations it is built from (M§41: do not pretend
    certainty). An ESTIMATED LONG window has n_eff >= MIN_MEMORY_N_EFF, so this tie also makes
    every ESTIMATED record rest on at least that many observations."""
    if any(item.n_eff is not None and item.n_eff > sample_size for item in windows):
        raise ValueError("a window's n_eff never exceeds the record's sample size")


class MemoryRecord(LabModel):
    """M§41: pattern, conditions, sample size, win rate, average return, average loss, maximum
    drawdown, regime, confidence, last observed, validation status, strategy version; plus
    n_eff and the interval of each window. INSUFFICIENT_DATA blanks every summary number.

    Two ties are TRUSTED CALLER FACTS, not checked here, because a genuine producer output can
    break them and a check must never refuse one:
        - the MEDIUM and RECENT n_eff against the LONG n_eff: window_estimate takes each
          window's weights, design effect and HAC factor from the caller, and learn_stats.n_eff
          divides each window's Kish count by its OWN factors (each only >= 1), so a short window
          with a smaller design effect can have the larger n_eff (200 weights of 1 with deff 4
          give LONG 50; 90 weights of 1 with deff 1 give MEDIUM 90); even DecayedMoments, whose
          LONG window is undecayed, bounds only the Kish counts, not the factors;
        - ``average_return_r`` against the LONG interval: memory_record takes it apart from the
          window's mean and standard error (for example a raw average beside a shrunk mean).
    The sample tie (``_sample_ties``: a Kish n_eff never exceeds its observations) IS checked."""

    pattern_ref: Ref
    conditions: Annotated[tuple[Ref, ...], Field(min_length=1, max_length=MAX_CONDITIONS)]
    sample_size: Annotated[StrictInt, Field(ge=0, le=INT64_MAX)]
    wins: Annotated[StrictInt, Field(ge=0, le=INT64_MAX)]
    win_rate: Share | None
    confidence_lower: Share | None
    confidence_upper: Share | None
    average_return_r: LearningRecordDecimal | None
    average_loss_r: Annotated[LearningRecordDecimal, Field(le=0)] | None
    max_drawdown_r: Annotated[LearningRecordDecimal, Field(ge=0)] | None
    regime: RegimeBucket | None
    last_observed_ns: Nanoseconds
    validation_status: PatternVerdict
    strategy_version: Ref
    windows: tuple[WindowEstimate, WindowEstimate, WindowEstimate]
    status: MemoryStatus

    @model_validator(mode="after")
    def _honest(self) -> Self:
        if len(set(self.conditions)) != len(self.conditions):
            raise ValueError("a condition occurs once")
        if self.wins > self.sample_size:
            raise ValueError("wins never exceed the sample")
        if tuple(item.window for item in self.windows) != _WINDOW_ORDER:
            raise ValueError("windows are LONG, MEDIUM, RECENT")
        if self.status is not self.windows[0].status:
            raise ValueError("the record status is the LONG window's status")
        _sample_ties(self.sample_size, self.windows)
        summary = (
            self.win_rate,
            self.confidence_lower,
            self.confidence_upper,
            self.average_return_r,
            self.average_loss_r,
            self.max_drawdown_r,
        )
        if self.status is MemoryStatus.INSUFFICIENT_DATA:
            if any(value is not None for value in summary):
                raise ValueError("INSUFFICIENT_DATA pretends no certainty")
            return self
        if any(value is None for value in summary) or self.sample_size == 0:
            raise ValueError("an estimated record carries every M§41 number")
        interval = wilson_bounds(self.wins, self.sample_size, z=Z90)
        with localcontext(LEARN_CTX):
            rate = quantize(D(self.wins) / D(self.sample_size))
        if (
            interval is None
            or self.win_rate != rate
            or (self.confidence_lower, self.confidence_upper) != (interval.lower, interval.upper)
        ):
            raise ValueError("win rate and its Wilson 90% interval come from wins and sample")
        return self


def memory_record(  # noqa: PLR0913 - the M§41 field list itself
    *,
    pattern_ref: str,
    conditions: tuple[str, ...],
    sample_size: int,
    wins: int,
    average_return_r: Decimal,
    average_loss_r: Decimal,
    max_drawdown_r: Decimal,
    regime: RegimeBucket | None,
    last_observed_ns: int,
    validation_status: PatternVerdict,
    strategy_version: str,
    windows: tuple[WindowEstimate, WindowEstimate, WindowEstimate],
) -> MemoryRecord:
    """Build the record; the LONG window decides whether any summary number is shown."""
    status = windows[0].status
    estimated = status is MemoryStatus.ESTIMATED and sample_size > 0
    interval = wilson_bounds(wins, sample_size, z=Z90) if estimated else None
    rate: Decimal | None = None
    if estimated:
        with localcontext(LEARN_CTX):
            rate = quantize(D(wins) / D(sample_size))
    return MemoryRecord(
        pattern_ref=pattern_ref,
        conditions=conditions,
        sample_size=sample_size,
        wins=wins,
        win_rate=rate,
        confidence_lower=interval.lower if interval else None,
        confidence_upper=interval.upper if interval else None,
        average_return_r=quantize(average_return_r) if estimated else None,
        average_loss_r=quantize(average_loss_r) if estimated else None,
        max_drawdown_r=quantize(max_drawdown_r) if estimated else None,
        regime=regime,
        last_observed_ns=last_observed_ns,
        validation_status=validation_status,
        strategy_version=strategy_version,
        windows=windows,
        status=status,
    )
