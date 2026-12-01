"""Quota-free code baselines, pure DATA kernels without provider or trading authority.

CLIMATOLOGY uses the original pack's exact class counts. The engineering recipe
NAIVE_MOMENTUM_SIGN2_V1 fits nine fixed sign(z1), sign(z24) conditional-frequency
cells, per symbol/target/horizon, over thirty days of prior resolved B3 events.
No optimiser, smoothing, pseudocount, calibration fit or winner selection runs.

Source hashes and exchange availability/publication points are explicit facts
supplied by an owning port. These immutable DATA contracts do not prove that
port's native custody, fabricate missing history, or read/convert any clock.
Production publication, labels, journal and scoreboard integration remain with
their existing owners. A baseline is never a ProviderId, vote or AI availability.
"""

from collections.abc import Sequence
from enum import StrEnum
from fractions import Fraction
from itertools import product
from typing import Annotated, Final, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StrictInt, model_validator

from trader_domain.brain_ids import MAX_INT64, PackRef, Sha256Hex, pack_ref_of
from trader_domain.brain_pack import (
    ClassCounts,
    EvidencePack,
    ExchMs,
    OutcomeClass,
    PackSymbol,
    SymbolStats,
)
from trader_domain.brain_scoring import Probs, probs_of_counts
from trader_domain.brain_targets import (
    CLIMATOLOGY_DAYS,
    CLIMATOLOGY_HORIZONS_S,
    DAY_MS,
    SECOND_MS,
    TARGET_VERSION,
    DirectionLabel,
    DirectionTarget,
    LabelPolicy,
    LabelStatus,
    VoidReason,
    _is_late,
    reference_open_ms,
)
from trader_domain.canonical_json import canonical_bytes, canonical_sha256

CLIMATOLOGY_V1: Final = "CLIMATOLOGY_V1"
NAIVE_MOMENTUM_SIGN2_V1: Final = "NAIVE_MOMENTUM_SIGN2_V1"
_WINDOW_MS: Final = CLIMATOLOGY_DAYS * DAY_MS
_Version1 = Annotated[StrictInt, Field(ge=1, le=1)]


class BaselineId(StrEnum):
    CLIMATOLOGY = "CLIMATOLOGY"
    NAIVE_MOMENTUM = "NAIVE_MOMENTUM"


class BaselineSign(StrEnum):
    NEG = "NEG"
    ZERO = "ZERO"
    POS = "POS"


class BaselineUnavailableReason(StrEnum):
    FEATURES_UNAVAILABLE = "FEATURES_UNAVAILABLE"
    SOURCE_AVAILABILITY_UNKNOWN = "SOURCE_AVAILABILITY_UNKNOWN"
    SOURCE_NOT_YET_AVAILABLE = "SOURCE_NOT_YET_AVAILABLE"
    MODEL_UNAVAILABLE = "MODEL_UNAVAILABLE"
    MODEL_PUBLICATION_UNKNOWN = "MODEL_PUBLICATION_UNKNOWN"
    MODEL_NOT_YET_PUBLISHED = "MODEL_NOT_YET_PUBLISHED"
    MODEL_INPUT_AFTER_CUT = "MODEL_INPUT_AFTER_CUT"
    MODEL_SCOPE_MISMATCH = "MODEL_SCOPE_MISMATCH"
    NO_KNOWN_TRAINING_ROWS = "NO_KNOWN_TRAINING_ROWS"
    UNSEEN_STATE = "UNSEEN_STATE"


_STATES: Final = tuple(product(BaselineSign, repeat=2))


class _Model(BaseModel):
    model_config = ConfigDict(
        frozen=True, extra="forbid", strict=True, allow_inf_nan=False, hide_input_in_errors=True
    )

    def canonical(self) -> bytes:
        """Canonical DATA, not a publication or source-ownership receipt."""
        return canonical_bytes(self.model_dump(mode="python"))

    def sha256(self) -> str:
        return canonical_sha256(self.model_dump(mode="python"))


class BaselineSourceV1(_Model):
    """Original source/prefix facts; None explicitly means availability UNKNOWN."""

    prefix_sha256: Sha256Hex
    source_sha256: Sha256Hex
    available_exch_ms: ExchMs | None


class BaselineFeaturesV1(_Model):
    pack_sha256: Sha256Hex
    pack_ref: PackRef
    symbol: PackSymbol
    as_of_exch_ms: ExchMs
    stats: SymbolStats

    @model_validator(mode="after")
    def _bound(self) -> Self:
        if self.pack_ref != pack_ref_of(self.pack_sha256):
            raise ValueError("baseline feature pack differs")
        return self

    @property
    def z1(self) -> Fraction:
        """Exact normalised return; the already validated sigma is positive."""
        return Fraction(self.stats.ret_1h) / Fraction(self.stats.sigma_1h)

    @property
    def state(self) -> tuple[BaselineSign, BaselineSign]:
        return _sign(self.z1), _sign(Fraction(self.stats.z24))


def _sign(value: Fraction) -> BaselineSign:
    if value < 0:
        return BaselineSign.NEG
    return BaselineSign.POS if value > 0 else BaselineSign.ZERO


def _horizon(value: int) -> int:
    if type(value) is not int or value not in CLIMATOLOGY_HORIZONS_S:
        raise ValueError("baseline horizon is one or four hours")
    return value


class BaselineTrainingRowV1(_Model):
    """An original B3 target/label and its actual source availability, not a new label."""

    features: BaselineFeaturesV1
    target: DirectionTarget
    label_policy: LabelPolicy
    target_version: _Version1 = TARGET_VERSION
    ref_open_ms: ExchMs
    end_ms: ExchMs
    label_ready_ms: ExchMs
    label_status: LabelStatus
    outcome: OutcomeClass | None
    void_reason: VoidReason | None
    label_available_exch_ms: ExchMs | None
    source_ref: Sha256Hex

    @model_validator(mode="after")
    def _bound(self) -> Self:
        target = self.target
        _horizon(target.horizon_s)
        theta = (
            self.features.stats.theta_1h
            if target.horizon_s == CLIMATOLOGY_HORIZONS_S[0]
            else self.features.stats.theta_4h
        )
        ref = reference_open_ms(target.receipt_ms)
        end = ref + target.horizon_s * SECOND_MS
        if (target.as_of_ms, target.theta) != (self.features.as_of_exch_ms, theta):
            raise ValueError("baseline target differs from original pack")
        if (self.ref_open_ms, self.end_ms, self.label_ready_ms) != (
            ref,
            end,
            end + self.label_policy.embargo_s * SECOND_MS,
        ):
            raise ValueError("baseline label differs from original B3 target")
        if (self.label_status is LabelStatus.RESOLVED) != (self.outcome is not None):
            raise ValueError("only a resolved baseline training label has an outcome")
        if (self.label_status is LabelStatus.VOID) != (self.void_reason is not None):
            raise ValueError("only a void baseline training label has its reason")
        if self.label_status is LabelStatus.RESOLVED and _is_late(
            target.as_of_ms, target.recorded_ms, self.label_policy
        ):
            raise ValueError("an excluded-late B3 target cannot be resolved training data")
        return self

    @classmethod
    def from_label(
        cls,
        features: BaselineFeaturesV1,
        target: DirectionTarget,
        label: DirectionLabel,
        *,
        label_policy: LabelPolicy,
        label_available_exch_ms: int | None,
        source_ref: str,
    ) -> Self:
        return cls(
            features=features,
            target=target,
            label_policy=label_policy,
            ref_open_ms=label.ref_open_ms,
            end_ms=label.end_ms,
            label_ready_ms=label.ready_ms,
            label_status=label.status,
            outcome=label.outcome,
            void_reason=label.void_reason,
            label_available_exch_ms=label_available_exch_ms,
            source_ref=source_ref,
        )


class MomentumBucketV1(_Model):
    z1_sign: BaselineSign
    z24_sign: BaselineSign
    counts: ClassCounts | None


class MomentumFitV1(_Model):
    recipe_id: Literal["NAIVE_MOMENTUM_SIGN2_V1"] = NAIVE_MOMENTUM_SIGN2_V1
    symbol: PackSymbol
    horizon_s: StrictInt
    target_version: _Version1 = TARGET_VERSION
    input_cut_exch_ms: ExchMs
    window_start_exch_ms: ExchMs
    source: BaselineSourceV1
    cohort_sha256: Sha256Hex
    n_rows: Annotated[StrictInt, Field(ge=1, le=MAX_INT64)]
    buckets: tuple[MomentumBucketV1, ...]

    @model_validator(mode="after")
    def _bound(self) -> Self:
        _horizon(self.horizon_s)
        if self.window_start_exch_ms != max(0, self.input_cut_exch_ms - _WINDOW_MS):
            raise ValueError("baseline fit window differs from its versioned recipe")
        available = self.source.available_exch_ms
        if available is None or available > self.input_cut_exch_ms:
            raise ValueError("baseline fit source was not known at its original cut")
        if tuple((b.z1_sign, b.z24_sign) for b in self.buckets) != _STATES:
            raise ValueError("baseline fit has the nine ordered sign states")
        counted = sum(
            b.counts.up + b.counts.flat + b.counts.down
            for b in self.buckets
            if b.counts is not None
        )
        if counted != self.n_rows:
            raise ValueError("baseline fit row count differs")
        return self


class PublishedMomentumFitV1(_Model):
    """Publication DATA stays separate from the original training-input cut."""

    fit: MomentumFitV1
    published_exch_ms: ExchMs | None

    @model_validator(mode="after")
    def _publication(self) -> Self:
        available = self.fit.source.available_exch_ms
        if (
            self.published_exch_ms is not None
            and available is not None
            and self.published_exch_ms < available
        ):
            raise ValueError("baseline publication precedes its actual source availability")
        return self


class BaselineForecastV1(_Model):
    baseline: BaselineId
    recipe_id: Literal["CLIMATOLOGY_V1", "NAIVE_MOMENTUM_SIGN2_V1"]
    features: BaselineFeaturesV1
    horizon_s: StrictInt
    source: BaselineSourceV1
    counts: ClassCounts
    model_sha256: Sha256Hex | None
    model_published_exch_ms: ExchMs | None

    @model_validator(mode="after")
    def _bound(self) -> Self:
        _horizon(self.horizon_s)
        expected = (
            CLIMATOLOGY_V1 if self.baseline is BaselineId.CLIMATOLOGY else NAIVE_MOMENTUM_SIGN2_V1
        )
        climatology = self.baseline is BaselineId.CLIMATOLOGY
        if (
            self.recipe_id != expected
            or climatology != (self.model_sha256 is None)
            or climatology != (self.model_published_exch_ms is None)
        ):
            raise ValueError("baseline recipe/model binding differs")
        if (
            self.model_published_exch_ms is not None
            and self.model_published_exch_ms > self.features.as_of_exch_ms
        ):
            raise ValueError("baseline model was not published at its feature cut")
        if (
            self.source.available_exch_ms is None
            or self.source.available_exch_ms > self.features.as_of_exch_ms
        ):
            raise ValueError("baseline source was not known at its feature cut")
        if self.baseline is BaselineId.CLIMATOLOGY and self.counts != _clim(
            self.features, self.horizon_s
        ):
            raise ValueError("climatology differs from the original pack")
        return self

    @property
    def probabilities(self) -> Probs:
        return probs_of_counts(self.counts)


class BaselineUnavailable(_Model):
    baseline: BaselineId
    reason: BaselineUnavailableReason


class _FitScope(_Model):
    symbol: PackSymbol
    horizon_s: StrictInt
    input_cut_exch_ms: ExchMs


def features_of(pack: EvidencePack, symbol: str) -> BaselineFeaturesV1 | None:
    facts = pack.facts_of(symbol)
    if facts is None or facts.stats is None:
        return None
    return BaselineFeaturesV1(
        pack_sha256=pack.content_sha256(),
        pack_ref=pack.pack_ref,
        symbol=facts.symbol,
        as_of_exch_ms=pack.as_of_exch_ms,
        stats=facts.stats,
    )


def _unavailable(baseline: BaselineId, reason: BaselineUnavailableReason) -> BaselineUnavailable:
    return BaselineUnavailable(baseline=baseline, reason=reason)


def _source_reason(source: BaselineSourceV1, cut: int) -> BaselineUnavailableReason | None:
    if source.available_exch_ms is None:
        return BaselineUnavailableReason.SOURCE_AVAILABILITY_UNKNOWN
    if source.available_exch_ms > cut:
        return BaselineUnavailableReason.SOURCE_NOT_YET_AVAILABLE
    return None


def _clim(features: BaselineFeaturesV1, horizon: int) -> ClassCounts:
    return (
        features.stats.clim_1h if horizon == CLIMATOLOGY_HORIZONS_S[0] else features.stats.clim_4h
    )


def climatology_forecast(
    features: BaselineFeaturesV1 | None, *, source: BaselineSourceV1, horizon_s: int
) -> BaselineForecastV1 | BaselineUnavailable:
    horizon = _horizon(horizon_s)
    baseline = BaselineId.CLIMATOLOGY
    if features is None:
        return _unavailable(baseline, BaselineUnavailableReason.FEATURES_UNAVAILABLE)
    reason = _source_reason(source, features.as_of_exch_ms)
    if reason is not None:
        return _unavailable(baseline, reason)
    return BaselineForecastV1(
        baseline=baseline,
        recipe_id=CLIMATOLOGY_V1,
        features=features,
        horizon_s=horizon,
        source=source,
        counts=_clim(features, horizon),
        model_sha256=None,
        model_published_exch_ms=None,
    )


def _event(row: BaselineTrainingRowV1) -> tuple[object, ...]:
    return (
        row.features.symbol,
        row.features.pack_sha256,
        row.target.theta,
        row.target_version,
        row.target.horizon_s,
        row.ref_open_ms,
        row.end_ms,
    )


def _alias_facts(row: BaselineTrainingRowV1) -> tuple[object, ...]:
    return (
        row.features,
        row.outcome,
        row.label_ready_ms,
        row.label_available_exch_ms,
        row.label_policy,
    )


def _eligible(row: BaselineTrainingRowV1, scope: _FitScope) -> bool:
    cut = scope.input_cut_exch_ms
    return (
        row.features.symbol == scope.symbol
        and row.target.horizon_s == scope.horizon_s
        and max(0, cut - _WINDOW_MS) <= row.features.as_of_exch_ms < cut
        and row.label_status is LabelStatus.RESOLVED
        and row.label_ready_ms <= cut
        and row.label_available_exch_ms is not None
        and row.label_available_exch_ms <= cut
    )


def fit_momentum(
    rows: Sequence[BaselineTrainingRowV1],
    *,
    source: BaselineSourceV1,
    symbol: str,
    horizon_s: int,
    input_cut_exch_ms: int,
) -> MomentumFitV1 | BaselineUnavailable:
    """Fit only eligible original rows; hashes preserve their distinct source aliases.

    Unknown/future availability and unfinished/late/void labels never become
    training outcomes. The source/prefix port must supply the actual cut's
    snapshot, rather than relabel a later capture as old available evidence.
    """
    scope = _FitScope(
        symbol=symbol, horizon_s=_horizon(horizon_s), input_cut_exch_ms=input_cut_exch_ms
    )
    baseline = BaselineId.NAIVE_MOMENTUM
    reason = _source_reason(source, scope.input_cut_exch_ms)
    if reason is not None:
        return _unavailable(baseline, reason)
    events: dict[tuple[object, ...], BaselineTrainingRowV1] = {}
    aliases: set[str] = set()
    for row in rows:
        if not _eligible(row, scope):
            continue
        key = _event(row)
        held = events.get(key)
        if held is not None and _alias_facts(held) != _alias_facts(row):
            raise ValueError("conflicting training event")
        events[key] = row
        aliases.add(row.canonical().decode("ascii"))
    if not events:
        return _unavailable(baseline, BaselineUnavailableReason.NO_KNOWN_TRAINING_ROWS)
    counts = {state: dict.fromkeys(OutcomeClass, 0) for state in _STATES}
    for row in events.values():
        if row.outcome is not None:
            counts[row.features.state][row.outcome] += 1
    buckets = []
    for state in _STATES:
        observed = counts[state]
        values = (
            None
            if not sum(observed.values())
            else ClassCounts(
                up=observed[OutcomeClass.UP],
                flat=observed[OutcomeClass.FLAT],
                down=observed[OutcomeClass.DOWN],
            )
        )
        buckets.append(MomentumBucketV1(z1_sign=state[0], z24_sign=state[1], counts=values))
    return MomentumFitV1(
        symbol=scope.symbol,
        horizon_s=scope.horizon_s,
        input_cut_exch_ms=scope.input_cut_exch_ms,
        window_start_exch_ms=max(0, scope.input_cut_exch_ms - _WINDOW_MS),
        source=source,
        cohort_sha256=canonical_sha256(tuple(sorted(aliases))),
        n_rows=len(events),
        buckets=tuple(buckets),
    )


def _model_reason(
    features: BaselineFeaturesV1, horizon: int, model: PublishedMomentumFitV1
) -> BaselineUnavailableReason | None:
    fit = model.fit
    if (fit.symbol, fit.horizon_s) != (features.symbol, horizon):
        return BaselineUnavailableReason.MODEL_SCOPE_MISMATCH
    if fit.input_cut_exch_ms > features.as_of_exch_ms:
        return BaselineUnavailableReason.MODEL_INPUT_AFTER_CUT
    if model.published_exch_ms is None:
        return BaselineUnavailableReason.MODEL_PUBLICATION_UNKNOWN
    if model.published_exch_ms > features.as_of_exch_ms:
        return BaselineUnavailableReason.MODEL_NOT_YET_PUBLISHED
    return None


def momentum_forecast(
    features: BaselineFeaturesV1 | None,
    *,
    source: BaselineSourceV1,
    horizon_s: int,
    model: PublishedMomentumFitV1 | None,
) -> BaselineForecastV1 | BaselineUnavailable:
    horizon = _horizon(horizon_s)
    baseline = BaselineId.NAIVE_MOMENTUM
    if features is None:
        return _unavailable(baseline, BaselineUnavailableReason.FEATURES_UNAVAILABLE)
    reason = _source_reason(source, features.as_of_exch_ms)
    if reason is not None:
        return _unavailable(baseline, reason)
    if model is None:
        return _unavailable(baseline, BaselineUnavailableReason.MODEL_UNAVAILABLE)
    reason = _model_reason(features, horizon, model)
    if reason is not None:
        return _unavailable(baseline, reason)
    fit = model.fit
    state = features.state
    counts = next(b.counts for b in fit.buckets if (b.z1_sign, b.z24_sign) == state)
    if counts is None:
        return _unavailable(baseline, BaselineUnavailableReason.UNSEEN_STATE)
    return BaselineForecastV1(
        baseline=baseline,
        recipe_id=NAIVE_MOMENTUM_SIGN2_V1,
        features=features,
        horizon_s=horizon,
        source=source,
        counts=counts,
        model_sha256=fit.sha256(),
        model_published_exch_ms=model.published_exch_ms,
    )
