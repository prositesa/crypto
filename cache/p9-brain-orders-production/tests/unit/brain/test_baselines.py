"""Quota-free baseline kernels over declared unit DATA, without native authority.

Real PackBuilder/PackStore, Candle, B3 target/label and score primitives are used.
The supplied source/prefix hashes and exchange availability points are explicit
DATA inputs, not proof of a native feed, original publication or clock custody.
No provider, account, vote, quota debit, Runtime or paid request is synthesized.
"""

from __future__ import annotations

import hashlib
from decimal import Decimal
from fractions import Fraction
from typing import TYPE_CHECKING, Literal

import pytest
from pydantic import ValidationError

from tests.unit.brain import pack_builders as packs
from tests.unit.brain.score_builders import candle, flat_minute
from tests.unit.brain.test_pack_builder import Facts, built
from trader.sys.service.brain_packs import PackStore
from trader_domain.brain_baselines import (
    BaselineFeaturesV1,
    BaselineForecastV1,
    BaselineId,
    BaselineSign,
    BaselineSourceV1,
    BaselineTrainingRowV1,
    BaselineUnavailable,
    BaselineUnavailableReason,
    MomentumFitV1,
    PublishedMomentumFitV1,
    climatology_forecast,
    features_of,
    fit_momentum,
    momentum_forecast,
)
from trader_domain.brain_pack import (
    ClassCounts,
    EvidencePack,
    OutcomeClass,
    SymbolFacts,
    SymbolStats,
)
from trader_domain.brain_scoring import brier3, log_loss3, probs_of_counts
from trader_domain.brain_targets import (
    CLIMATOLOGY_DAYS,
    DAY_MS,
    HOUR_MS,
    MINUTE_MS,
    DirectionTarget,
    LabelPolicy,
    LabelStatus,
    direction_label,
    reference_open_ms,
    regime_of,
)

if TYPE_CHECKING:
    from pathlib import Path


D = Decimal
BASE = packs.AS_OF_MS + 40 * DAY_MS
CUT = BASE + 2 * DAY_MS
POLICY = LabelPolicy()
POSITIVE = (BaselineSign.POS, BaselineSign.POS)


def digest(value: str) -> str:
    return hashlib.sha256(value.encode("ascii")).hexdigest()


def source(available: int | None = CUT) -> BaselineSourceV1:
    return BaselineSourceV1(
        prefix_sha256=digest("original declared unit source prefix"),
        source_sha256=digest("original declared unit source capture"),
        available_exch_ms=available,
    )


def feature(
    as_of: int = BASE,
    *,
    ret_1h: str = "0.004",
    z24: str = "1.2",
    symbol: str = "BTCUSDT",
    with_stats: bool = True,
) -> BaselineFeaturesV1 | None:
    stats = SymbolStats.model_validate(
        {**packs.symbol_stats().model_dump(mode="python"), "ret_1h": D(ret_1h), "z24": D(z24)},
        strict=True,
    )
    facts = SymbolFacts.model_validate(
        {
            **packs.symbol_facts(symbol).model_dump(mode="python"),
            "stats": stats if with_stats else None,
            "regime": regime_of(stats.z24, stats.vol_ratio) if with_stats else None,
        },
        strict=True,
    )
    return features_of(EvidencePack.seal(as_of_exch_ms=as_of, symbols=(facts,)), symbol)


def training_row(
    *,
    outcome: OutcomeClass = OutcomeClass.UP,
    horizon: int = 3600,
    receipt_lag_ms: int = 0,
    status: LabelStatus = LabelStatus.RESOLVED,
    available: int | Literal["ready"] | None = "ready",
    given: BaselineFeaturesV1 | None = None,
    reference: str = "row",
) -> BaselineTrainingRowV1:
    features = feature() if given is None else given
    assert features is not None
    receipt = features.as_of_exch_ms + receipt_lag_ms
    target = DirectionTarget(
        as_of_ms=features.as_of_exch_ms,
        receipt_ms=receipt,
        recorded_ms=(
            features.as_of_exch_ms + POLICY.max_record_lag_s * 1000 + 1
            if status is LabelStatus.EXCLUDED_LATE
            else receipt
        ),
        horizon_s=horizon,
        theta=features.stats.theta_1h if horizon == 3600 else features.stats.theta_4h,
    )
    ref_open = reference_open_ms(receipt)
    end = ref_open + horizon * 1000
    ready = end + POLICY.embargo_s * 1000
    bars = [flat_minute(ref_open + minute * MINUTE_MS) for minute in range(horizon // 60)]
    close = {OutcomeClass.UP: D(110), OutcomeClass.FLAT: D(100), OutcomeClass.DOWN: D(90)}[outcome]
    bars[-1] = candle(end - MINUTE_MS, (D(100), max(D(100), close), min(D(100), close), close))
    if status is LabelStatus.VOID:
        del bars[1]
    label = direction_label(
        target, bars, ready - 1 if status is LabelStatus.PENDING else ready, policy=POLICY
    )
    assert label.status is status
    return BaselineTrainingRowV1.from_label(
        features,
        target,
        label,
        label_policy=POLICY,
        label_available_exch_ms=label.ready_ms if isinstance(available, str) else available,
        source_ref=digest(reference),
    )


def altered(row: BaselineTrainingRowV1, **changes: object) -> BaselineTrainingRowV1:
    return BaselineTrainingRowV1.model_validate(
        {**{name: getattr(row, name) for name in type(row).model_fields}, **changes}, strict=True
    )


def fitted(
    rows: tuple[BaselineTrainingRowV1, ...], *, cut: int = CUT, horizon: int = 3600
) -> MomentumFitV1:
    result = fit_momentum(
        rows, source=source(cut), symbol="BTCUSDT", horizon_s=horizon, input_cut_exch_ms=cut
    )
    assert isinstance(result, MomentumFitV1)
    return result


def predict(fit: MomentumFitV1, given: BaselineFeaturesV1 | None = None) -> BaselineForecastV1:
    current = feature(CUT + DAY_MS) if given is None else given
    assert current is not None
    result = momentum_forecast(
        current,
        source=source(CUT),
        horizon_s=fit.horizon_s,
        model=PublishedMomentumFitV1(fit=fit, published_exch_ms=CUT),
    )
    assert isinstance(result, BaselineForecastV1)
    return result


def sign(value: str) -> BaselineSign:
    if D(value) < 0:
        return BaselineSign.NEG
    return BaselineSign.POS if D(value) > 0 else BaselineSign.ZERO


def test_climatology_uses_actual_stored_pack_counts_and_existing_score_kernels(
    tmp_path: Path,
) -> None:
    pack = built(Facts())
    directory = tmp_path / "packs"
    directory.mkdir(mode=0o700)
    with PackStore(directory) as store:
        store.put(pack)
        restored = store.get(pack.content_sha256())
        assert restored is not None
        features = features_of(restored, "BTCUSDT")
        assert features is not None
        for horizon, counts in ((3600, features.stats.clim_1h), (14400, features.stats.clim_4h)):
            result = climatology_forecast(
                features, source=source(features.as_of_exch_ms), horizon_s=horizon
            )
            assert isinstance(result, BaselineForecastV1)
            assert result.baseline is BaselineId.CLIMATOLOGY
            assert result.model_sha256 is None
            assert result.model_published_exch_ms is None
            assert result.features.pack_sha256 == pack.content_sha256()
            assert result.counts == counts
            assert result.probabilities == probs_of_counts(counts)
            assert brier3(result.probabilities, OutcomeClass.UP) == brier3(
                probs_of_counts(counts), OutcomeClass.UP
            )
            assert log_loss3(result.probabilities, OutcomeClass.DOWN) == log_loss3(
                probs_of_counts(counts), OutcomeClass.DOWN
            )


@pytest.mark.parametrize("left", ["-0.004", "0", "0.004"])
@pytest.mark.parametrize("right", ["-1.2", "0", "1.2"])
def test_both_normalized_features_choose_each_of_the_nine_states(left: str, right: str) -> None:
    given = feature(ret_1h=left, z24=right)
    assert given is not None
    assert given.z1 == Fraction(D(left)) / Fraction(given.stats.sigma_1h)
    assert given.state == (sign(left), sign(right))


@pytest.mark.parametrize("horizon", [3600, 14400])
def test_empirical_fit_has_exact_counts_without_pseudocounts_or_probability_rounding(
    horizon: int,
) -> None:
    rows = tuple(
        training_row(
            given=feature(BASE + index * HOUR_MS),
            outcome=outcome,
            horizon=horizon,
            reference=f"event{index}",
        )
        for index, outcome in enumerate(
            (OutcomeClass.UP, OutcomeClass.UP, OutcomeClass.FLAT, OutcomeClass.DOWN)
        )
    )
    model = fitted(rows, horizon=horizon)
    assert model.n_rows == 4
    selected = next(b for b in model.buckets if (b.z1_sign, b.z24_sign) == POSITIVE)
    assert selected.counts == ClassCounts(up=2, flat=1, down=1)
    assert len(model.buckets) == 9
    assert all(b.counts is None for b in model.buckets if (b.z1_sign, b.z24_sign) != POSITIVE)
    result = predict(model)
    assert result.baseline is BaselineId.NAIVE_MOMENTUM
    assert result.probabilities == (Fraction(1, 2), Fraction(1, 4), Fraction(1, 4))
    assert brier3(result.probabilities, OutcomeClass.UP) == Fraction(3, 8)
    assert log_loss3(result.probabilities, OutcomeClass.UP) == D("0.693147181")
    assert result.model_sha256 == model.sha256()


def test_genuine_event_aliases_count_once_but_different_reference_targets_remain_separate() -> None:
    first = training_row(reference="first")
    alias = altered(first, source_ref=digest("actual second source reference to same event"))
    shared = first.features
    later = training_row(
        given=shared, receipt_lag_ms=MINUTE_MS, outcome=OutcomeClass.DOWN, reference="later-target"
    )
    model = fitted((first, alias, first, later))
    assert model.n_rows == 2
    assert predict(model).counts == ClassCounts(up=1, flat=0, down=1)
    assert model.sha256() == fitted((later, first, alias, first)).sha256()


def test_fitted_table_keeps_both_features_for_every_state() -> None:
    signs = ("-0.004", "0", "0.004")
    long_signs = ("-1.2", "0", "1.2")
    outcomes = (OutcomeClass.UP, OutcomeClass.FLAT, OutcomeClass.DOWN)
    rows = tuple(
        training_row(
            given=feature(BASE + (3 * i + j) * HOUR_MS, ret_1h=left, z24=right),
            outcome=outcomes[(i + j) % 3],
            reference=f"state-{i}-{j}",
        )
        for i, left in enumerate(signs)
        for j, right in enumerate(long_signs)
    )
    model = fitted(rows)
    assert model.n_rows == 9
    for i, left in enumerate(signs):
        for j, right in enumerate(long_signs):
            current = feature(CUT + DAY_MS, ret_1h=left, z24=right)
            assert current is not None
            forecast = predict(model, current)
            observed = outcomes[(i + j) % 3]
            expected = tuple(Fraction(int(outcome is observed)) for outcome in outcomes)
            assert forecast.probabilities == expected
            assert brier3(forecast.probabilities, observed) == 0


def test_completed_fit_does_not_retain_the_callers_mutable_row_container() -> None:
    rows = [training_row(reference="captured")]
    model = fit_momentum(
        rows, source=source(), symbol="BTCUSDT", horizon_s=3600, input_cut_exch_ms=CUT
    )
    assert isinstance(model, MomentumFitV1)
    captured = model.canonical()
    rows.clear()
    rows.append(training_row(outcome=OutcomeClass.DOWN, reference="later-caller-edit"))
    assert model.canonical() == captured
    assert predict(model).counts == ClassCounts(up=1, flat=0, down=0)


@pytest.mark.parametrize("conflict", ["outcome", "features", "availability"])
def test_conflicting_aliases_are_visible_instead_of_choosing_one(conflict: str) -> None:
    first = training_row()
    if conflict == "outcome":
        other = training_row(outcome=OutcomeClass.DOWN)
    elif conflict == "availability":
        other = altered(first, label_available_exch_ms=CUT - 1)
    else:
        features = BaselineFeaturesV1.model_validate(
            {
                **first.features.model_dump(mode="python"),
                "stats": SymbolStats.model_validate(
                    {**first.features.stats.model_dump(mode="python"), "z24": D(-1)}, strict=True
                ),
            },
            strict=True,
        )
        other = altered(first, features=features)
    with pytest.raises(ValueError, match="conflicting training event"):
        fitted((first, other))


@pytest.mark.parametrize(
    "status", [LabelStatus.PENDING, LabelStatus.VOID, LabelStatus.EXCLUDED_LATE]
)
def test_only_resolved_b3_labels_can_enter_the_fit(status: LabelStatus) -> None:
    known = training_row(reference="known")
    excluded = training_row(given=feature(BASE + HOUR_MS), status=status, reference="not-resolved")
    assert predict(fitted((known, excluded))).counts == ClassCounts(up=1, flat=0, down=0)


@pytest.mark.parametrize("availability", [None, CUT + 1])
def test_unknown_or_future_label_availability_cannot_enter_an_original_fit(
    availability: int | None,
) -> None:
    known = training_row(reference="known")
    excluded = training_row(
        given=feature(BASE + HOUR_MS), available=availability, reference="not-known"
    )
    assert fitted((known, excluded)).sha256() == fitted((known,)).sha256()


def test_embargo_and_thirty_day_original_window_are_applied_before_any_counts() -> None:
    cut = CUT
    lower = cut - CLIMATOLOGY_DAYS * DAY_MS
    at_lower = training_row(given=feature(lower), reference="at-window-start")
    too_old = training_row(given=feature(lower - 1), reference="before-window-start")
    future_label = training_row(given=feature(cut - HOUR_MS), reference="embargo-not-complete")
    model = fitted((at_lower, too_old, future_label))
    assert model.window_start_exch_ms == lower
    assert model.n_rows == 1
    assert predict(model).counts == ClassCounts(up=1, flat=0, down=0)


def test_future_outcome_changes_do_not_change_the_prequential_prediction() -> None:
    known = training_row(reference="known")
    future_up = training_row(
        given=feature(CUT - HOUR_MS), outcome=OutcomeClass.UP, reference="held-out"
    )
    future_down = training_row(
        given=feature(CUT - HOUR_MS), outcome=OutcomeClass.DOWN, reference="held-out"
    )
    before_up = fitted((known, future_up))
    before_down = fitted((known, future_down))
    assert before_up.sha256() == before_down.sha256() == fitted((known,)).sha256()
    assert predict(before_up).canonical() == predict(before_down).canonical()
    later_cut = future_down.label_ready_ms
    after = fitted((known, future_down), cut=later_cut)
    assert after.n_rows == 2
    assert next(b for b in after.buckets if (b.z1_sign, b.z24_sign) == POSITIVE).counts == (
        ClassCounts(up=1, flat=0, down=1)
    )


@pytest.mark.parametrize(
    ("available", "reason"),
    [(None, "SOURCE_AVAILABILITY_UNKNOWN"), (CUT + 1, "SOURCE_NOT_YET_AVAILABLE")],
)
def test_original_source_availability_is_required(available: int | None, reason: str) -> None:
    result = fit_momentum(
        (training_row(),),
        source=source(available),
        symbol="BTCUSDT",
        horizon_s=3600,
        input_cut_exch_ms=CUT,
    )
    assert isinstance(result, BaselineUnavailable)
    assert result.reason is BaselineUnavailableReason(reason)


@pytest.mark.parametrize(
    ("published", "reason"),
    [(None, "MODEL_PUBLICATION_UNKNOWN"), (CUT + DAY_MS + 1, "MODEL_NOT_YET_PUBLISHED")],
)
def test_publication_is_distinct_from_the_old_model_input_cut(
    published: int | None, reason: str
) -> None:
    model = fitted((training_row(),))
    result = momentum_forecast(
        feature(CUT + DAY_MS),
        source=source(CUT),
        horizon_s=3600,
        model=PublishedMomentumFitV1(fit=model, published_exch_ms=published),
    )
    assert isinstance(result, BaselineUnavailable)
    assert result.reason is BaselineUnavailableReason(reason)


def test_later_publication_admits_a_new_capture_but_never_rewrites_an_old_forecast_cut() -> None:
    old = feature(CUT + DAY_MS)
    assert old is not None
    published = old.as_of_exch_ms + 1
    model = PublishedMomentumFitV1(fit=fitted((training_row(),)), published_exch_ms=published)
    later = momentum_forecast(feature(published), source=source(), horizon_s=3600, model=model)
    assert isinstance(later, BaselineForecastV1)
    historical = momentum_forecast(old, source=source(), horizon_s=3600, model=model)
    assert isinstance(historical, BaselineUnavailable)
    assert historical.reason is BaselineUnavailableReason.MODEL_NOT_YET_PUBLISHED


def test_publication_data_cannot_make_a_future_model_input_cut_eligible() -> None:
    model = fit_momentum(
        (training_row(),),
        source=source(CUT - 2),
        symbol="BTCUSDT",
        horizon_s=3600,
        input_cut_exch_ms=CUT,
    )
    assert isinstance(model, MomentumFitV1)
    result = momentum_forecast(
        feature(CUT - 1),
        source=source(CUT - 1),
        horizon_s=3600,
        model=PublishedMomentumFitV1(fit=model, published_exch_ms=CUT - 2),
    )
    assert isinstance(result, BaselineUnavailable)
    assert result.reason is BaselineUnavailableReason.MODEL_INPUT_AFTER_CUT


def test_known_model_publication_cannot_precede_its_actual_source_availability() -> None:
    model = fitted((training_row(),))
    assert model.source.available_exch_ms == CUT
    with pytest.raises(ValidationError, match="publication"):
        PublishedMomentumFitV1(fit=model, published_exch_ms=CUT - 1)


def test_forecast_retains_the_original_model_publication_point_in_canonical_data() -> None:
    fit = fitted((training_row(),))
    publication = CUT + HOUR_MS
    result = momentum_forecast(
        feature(CUT + DAY_MS),
        source=source(),
        horizon_s=3600,
        model=PublishedMomentumFitV1(fit=fit, published_exch_ms=publication),
    )
    assert isinstance(result, BaselineForecastV1)
    assert result.model_published_exch_ms == publication
    assert result.model_published_exch_ms != fit.input_cut_exch_ms
    assert result.model_sha256 == fit.sha256()
    restored = BaselineForecastV1.model_validate_json(result.canonical(), strict=True)
    assert restored == result
    assert restored.sha256() == result.sha256()


@pytest.mark.parametrize("publication", [None, True, CUT + DAY_MS + 1])
def test_momentum_canonical_contract_refuses_unknown_bool_or_future_publication(
    publication: object,
) -> None:
    actual = predict(fitted((training_row(),)))
    with pytest.raises(ValidationError):
        BaselineForecastV1.model_validate(
            {**actual.model_dump(mode="python"), "model_published_exch_ms": publication},
            strict=True,
        )


def test_independent_climatology_cannot_claim_a_model_publication() -> None:
    actual = climatology_forecast(feature(CUT + DAY_MS), source=source(), horizon_s=3600)
    assert isinstance(actual, BaselineForecastV1)
    with pytest.raises(ValidationError):
        BaselineForecastV1.model_validate(
            {**actual.model_dump(mode="python"), "model_published_exch_ms": CUT}, strict=True
        )


def test_unseen_state_is_unknown_and_does_not_alias_the_independent_climatology() -> None:
    features = feature(CUT + DAY_MS, ret_1h="-0.004", z24="-1.2")
    model = fitted((training_row(),))
    unknown = momentum_forecast(
        features,
        source=source(),
        horizon_s=3600,
        model=PublishedMomentumFitV1(fit=model, published_exch_ms=CUT),
    )
    assert isinstance(unknown, BaselineUnavailable)
    assert unknown.reason is BaselineUnavailableReason.UNSEEN_STATE
    independent = climatology_forecast(features, source=source(), horizon_s=3600)
    assert isinstance(independent, BaselineForecastV1)
    assert independent.baseline is BaselineId.CLIMATOLOGY


def test_unknown_original_market_source_propagates_through_both_forecast_kernels() -> None:
    features = feature(CUT + DAY_MS)
    model = PublishedMomentumFitV1(fit=fitted((training_row(),)), published_exch_ms=CUT)
    results = (
        climatology_forecast(features, source=source(None), horizon_s=3600),
        momentum_forecast(features, source=source(None), horizon_s=3600, model=model),
    )
    assert all(isinstance(result, BaselineUnavailable) for result in results)
    assert all(
        isinstance(result, BaselineUnavailable)
        and result.reason is BaselineUnavailableReason.SOURCE_AVAILABILITY_UNKNOWN
        for result in results
    )


def test_a_model_for_another_horizon_cannot_supply_this_target() -> None:
    result = momentum_forecast(
        feature(CUT + DAY_MS),
        source=source(),
        horizon_s=14400,
        model=PublishedMomentumFitV1(fit=fitted((training_row(),)), published_exch_ms=CUT),
    )
    assert isinstance(result, BaselineUnavailable)
    assert result.reason is BaselineUnavailableReason.MODEL_SCOPE_MISMATCH


@pytest.mark.parametrize("field", ["ref_open_ms", "end_ms", "label_ready_ms"])
def test_row_geometry_must_match_the_existing_b3_target_and_embargo(field: str) -> None:
    row = training_row()
    with pytest.raises(ValidationError):
        altered(row, **{field: getattr(row, field) + 1})


def test_a_resolved_label_cannot_change_the_original_pack_theta_or_hide_a_late_target() -> None:
    row = training_row()
    other_theta = DirectionTarget(
        as_of_ms=row.target.as_of_ms,
        receipt_ms=row.target.receipt_ms,
        recorded_ms=row.target.recorded_ms,
        horizon_s=row.target.horizon_s,
        theta=row.target.theta * 2,
    )
    with pytest.raises(ValidationError):
        altered(row, target=other_theta)
    late = training_row(status=LabelStatus.EXCLUDED_LATE)
    with pytest.raises(ValidationError):
        altered(late, label_status=LabelStatus.RESOLVED, outcome=OutcomeClass.UP)


def test_missing_pack_statistics_and_empty_training_are_explicitly_unknown() -> None:
    missing = climatology_forecast(feature(with_stats=False), source=source(), horizon_s=3600)
    assert isinstance(missing, BaselineUnavailable)
    assert missing.reason is BaselineUnavailableReason.FEATURES_UNAVAILABLE
    empty = fit_momentum(
        (), source=source(), symbol="BTCUSDT", horizon_s=3600, input_cut_exch_ms=CUT
    )
    assert isinstance(empty, BaselineUnavailable)
    assert empty.reason is BaselineUnavailableReason.NO_KNOWN_TRAINING_ROWS


def test_external_contracts_are_strict_frozen_and_keep_nonprovider_identity() -> None:
    with pytest.raises(ValueError, match="not a valid BaselineId"):
        BaselineId("claude_cli")
    values = source().model_dump(mode="python")
    with pytest.raises(ValidationError):
        BaselineSourceV1.model_validate({**values, "available_exch_ms": True}, strict=True)
    with pytest.raises(ValidationError):
        BaselineSourceV1.model_validate({**values, "unexpected": 1}, strict=True)
    with pytest.raises(ValidationError):
        source().available_exch_ms = CUT + 1  # type: ignore[misc]
