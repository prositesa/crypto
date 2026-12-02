"""Neutral original calibration ABI and wire facts, without a writer or statistics."""

from dataclasses import fields, replace
from decimal import Decimal

import pytest
from pydantic import ValidationError

from trader.adapters.paper import calibration as legacy
from trader_domain import learn_realism as native
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.contract_family import ContractFamily
from trader_domain.fill_calibration import (
    CalibBucket,
    CalibHaircutThresholds,
    CalibrationLabel,
    OrderKind,
    SizeShare,
    Tercile,
    haircut_bps,
)
from trader_domain.learn_realism import (
    CalibrationBatch,
    CalibrationExclusion,
    CalibrationObservation,
    CalibrationReason,
    CalibrationSeries,
    CalibrationUpdate,
    MeanResidualBound,
    ReferenceKind,
    decode_calibration_batch,
    encode_calibration_batch,
)
from trader_domain.paper_results import PaperResultQuality
from trader_domain.risk_intent import IntentOrigin, RiskBook

WIRE_BOUND = 65_536


def original_batch() -> CalibrationBatch:
    bucket = CalibBucket(
        ContractFamily.CRYPTO_PERPETUAL,
        Tercile.HIGH,
        OrderKind.MAKER,
        SizeShare.UNDER_1_PCT,
        Tercile.LOW,
    )
    first = CalibrationObservation(
        "book/walk@v1#original",
        ReferenceKind.PRELIVE_BOOK_WALK,
        bucket,
        "cost/model@v1#original",
        1_800_000_000_000,
        Decimal("9.2500"),
        Decimal("5.000"),
        IntentOrigin.AI,
        RiskBook.PAPER,
        PaperResultQuality.COMPLETE,
        hypothetical=False,
    )
    second = replace(first, source_ref="book/walk@v1#second", reference_cost_bps=Decimal("2.500"))
    excluded = replace(first, source_ref="manual:original", origin=IntentOrigin.MANUAL)
    series = CalibrationSeries(
        first.reference_kind,
        bucket,
        first.cost_model_version,
        (first, second),
        (Decimal("4.2500"), Decimal("-2.500")),
    )
    return CalibrationBatch(
        "calibration:original",
        (second, excluded, first),
        (
            CalibrationUpdate(
                series,
                MeanResidualBound("le1:original-bound", Decimal("3.1250")),
                Decimal("3.1250"),
                CalibrationLabel.CALIBRATED_PRELIVE,
                CalibrationReason.CALIBRATED,
            ),
            CalibrationUpdate(
                replace(series, observations=(second,), residuals_bps=(Decimal("-2.500"),)),
                None,
                None,
                CalibrationLabel.UNCALIBRATED,
                CalibrationReason.BOUND_UNAVAILABLE,
            ),
        ),
        (CalibrationExclusion(excluded.source_ref, CalibrationReason.MANUAL),),
    )


def test_legacy_imports_are_the_same_native_types_and_keep_original_constructor_fields() -> None:
    for name in (
        "ReferenceKind",
        "CalibrationReason",
        "CalibrationObservation",
        "CalibrationSeries",
        "MeanResidualBound",
        "CalibrationUpdate",
        "CalibrationExclusion",
        "CalibrationBatch",
    ):
        assert getattr(legacy, name) is getattr(native, name)
    assert tuple(field.name for field in fields(legacy.CalibrationObservation)) == (
        "source_ref",
        "reference_kind",
        "bucket",
        "cost_model_version",
        "exchange_ms",
        "reference_cost_bps",
        "model_cost_bps",
        "origin",
        "book",
        "quality",
        "hypothetical",
    )
    batch = original_batch()
    assert batch.observations[0].residual_bps == Decimal("-2.500")


def test_wire_retains_original_order_decimal_quantum_and_unknown_bound() -> None:
    batch = original_batch()
    raw = encode_calibration_batch(batch, max_bytes=WIRE_BOUND)
    restored = decode_calibration_batch(raw, max_bytes=WIRE_BOUND)
    assert restored == batch
    assert tuple(row.source_ref for row in restored.observations) == (
        "book/walk@v1#second",
        "manual:original",
        "book/walk@v1#original",
    )
    assert restored.observations[2].reference_cost_bps.as_tuple() == Decimal("9.2500").as_tuple()
    assert restored.updates[0].bound is not None
    assert restored.updates[0].bound.upper_bps.as_tuple() == Decimal("3.1250").as_tuple()
    assert restored.updates[1].bound is None
    assert restored.updates[1].haircut_bps is None
    assert restored.updates[1].label is CalibrationLabel.UNCALIBRATED
    assert restored.exclusions == batch.exclusions
    assert encode_calibration_batch(restored, max_bytes=WIRE_BOUND) == raw


def test_external_wire_uses_explicit_byte_bound_and_original_input_validation() -> None:
    raw = encode_calibration_batch(original_batch(), max_bytes=WIRE_BOUND)
    with pytest.raises(ValueError, match="wire bound"):
        encode_calibration_batch(original_batch(), max_bytes=len(raw) - 1)
    with pytest.raises(ValueError, match="bounded original calibration bytes"):
        decode_calibration_batch(raw, max_bytes=len(raw) - 1)
    value = loads_strict(raw)
    assert isinstance(value, dict)
    observations = value["observations"]
    assert isinstance(observations, list)
    observations[0]["exchange_ms"] = True
    with pytest.raises(ValidationError, match="exchange_ms"):
        decode_calibration_batch(canonical_bytes(value), max_bytes=WIRE_BOUND)
    with pytest.raises(ValueError, match="positive original calibration wire bound"):
        decode_calibration_batch(raw, max_bytes=0)


def test_codec_does_not_turn_nonfinite_residual_data_into_financial_text() -> None:
    batch = original_batch()
    unknown = replace(batch.updates[0].series, residuals_bps=(Decimal("NaN"),))
    changed = replace(batch, updates=(replace(batch.updates[0], series=unknown),))
    with pytest.raises(ValueError, match="finite calibration Decimal"):
        encode_calibration_batch(changed, max_bytes=WIRE_BOUND)


def test_exact_derived_residual_above_exchange_input_precision_round_trips() -> None:
    batch = original_batch()
    row = replace(
        batch.observations[0],
        reference_cost_bps=Decimal("1E+30"),
        model_cost_bps=Decimal("1E-30"),
    )
    expected = Decimal("999999999999999999999999999999.999999999999999999999999999999")
    assert row.residual_bps == expected
    series = replace(batch.updates[1].series, observations=(row,), residuals_bps=(expected,))
    actual = replace(
        batch,
        observations=(row,),
        updates=(replace(batch.updates[1], series=series),),
        exclusions=(),
    )
    raw = encode_calibration_batch(actual, max_bytes=WIRE_BOUND)
    restored = decode_calibration_batch(raw, max_bytes=WIRE_BOUND)
    assert restored.updates[0].series.residuals_bps[0].as_tuple() == expected.as_tuple()
    assert restored.observations[0].reference_cost_bps.as_tuple() == Decimal("1E+30").as_tuple()
    assert restored.observations[0].model_cost_bps.as_tuple() == Decimal("1E-30").as_tuple()
    assert encode_calibration_batch(restored, max_bytes=WIRE_BOUND) == raw


def test_derived_le1_bound_and_haircut_retain_precision_beyond_market_inputs() -> None:
    upper = Decimal("999999999999999999999999999999.999999999999999999999999999999")
    bound = MeanResidualBound(ref="LE1/original-derived-upper", upper_bps=upper)
    batch = original_batch()
    update = replace(batch.updates[0], bound=bound, haircut_bps=upper)
    actual = replace(batch, updates=(update,))
    restored = decode_calibration_batch(
        encode_calibration_batch(actual, max_bytes=WIRE_BOUND), max_bytes=WIRE_BOUND
    )
    assert restored.updates[0].bound is not None
    assert restored.updates[0].bound.upper_bps.as_tuple() == upper.as_tuple()
    haircut = haircut_bps(30, bound.upper_bps, CalibHaircutThresholds(min_fills=30))
    assert haircut is not None
    assert haircut.as_tuple() == upper.as_tuple()


@pytest.mark.parametrize("upper", [Decimal("NaN"), Decimal("sNaN"), Decimal("Infinity")])
def test_derived_le1_bound_still_refuses_nonfinite_values(upper: Decimal) -> None:
    with pytest.raises(ValueError, match="finite Decimal"):
        MeanResidualBound(ref="LE1/nonfinite", upper_bps=upper)
