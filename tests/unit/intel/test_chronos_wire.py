"""Lossless causal wire identity and original manifest/forecast compatibility controls."""

from dataclasses import replace
from decimal import Decimal
from typing import cast

import pytest

from tests.unit.domain.test_chronos_forecast import RUNTIME, quantiles, request
from tests.unit.intel.test_chronos import manifest
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.chronos_forecast import (
    MODEL_ID,
    MODEL_REVISION,
    ChronosForecast,
    ChronosRequest,
    ChronosResultAudit,
    ChronosWorkerReady,
    ForecastOutcome,
    ForecastStatus,
)
from trader_lab.chronos import LocalManifest


def test_request_wire_retains_full_original_candle_and_receipt_without_changing_input_hash() -> (
    None
):
    original = request()
    first = original.context[0]
    bar = replace(
        first.bar,
        open=Decimal(99),
        low=Decimal(98),
        high=Decimal(105),
        volume=Decimal(7),
        quote_volume=Decimal(700),
        trades=12,
    )
    original = replace(original, context=(replace(first, bar=bar), *original.context[1:]))
    decoded = ChronosRequest.from_record(loads_strict(canonical_bytes(original.to_record())))
    assert decoded == original
    assert decoded.context[0].bar.to_record() == bar.to_record()
    assert decoded.context[0].received_at_utc_ns == first.received_at_utc_ns
    assert decoded.input_sha256 == original.input_sha256
    assert decoded.scaled_context == original.scaled_context


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("horizon", True),
        ("deadline_monotonic_ns", "100"),
        ("context", []),
        ("instrument", "USD_M/ALTUSDT"),
    ],
)
def test_request_decoder_refuses_wrong_native_types_and_missing_original_context(
    field: str, value: object
) -> None:
    row = request().to_record()
    row[field] = value
    with pytest.raises((TypeError, ValueError)):
        ChronosRequest.from_record(loads_strict(canonical_bytes(row)))


def test_nested_candle_decoder_does_not_accept_unknown_fields_or_boolean_closed() -> None:
    row = cast("dict[str, object]", loads_strict(canonical_bytes(request().to_record())))
    context = cast("list[dict[str, object]]", row["context"])
    bar = cast("dict[str, object]", context[0]["bar"])
    bar["invented"] = "unused"
    with pytest.raises(ValueError, match="fields"):
        ChronosRequest.from_record(row)
    del bar["invented"]
    bar["closed"] = True
    with pytest.raises(ValueError, match="closed"):
        ChronosRequest.from_record(row)


def test_forecast_record_shape_remains_original_and_decoder_binds_all_coordinates() -> None:
    req = request()
    forecast = ChronosForecast(request=req, runtime_sha256=RUNTIME, move_quantiles=quantiles())
    row = loads_strict(canonical_bytes(forecast.to_record()))
    assert ChronosForecast.from_record(row, request=req) == forecast
    with pytest.raises(ValueError, match="coordinates"):
        ChronosForecast.from_record(row, request=replace(req, cutoff_utc_ns=req.cutoff_utc_ns + 1))
    assert isinstance(row, dict)
    row["quantile_levels"] = ["0.1"] * 9
    with pytest.raises(ValueError, match="levels"):
        ChronosForecast.from_record(row, request=req)


@pytest.mark.parametrize(
    ("status", "moment"),
    [(ForecastStatus.READY, 99), (ForecastStatus.LATE, 100), (ForecastStatus.EXPIRED, 100)],
)
def test_outcome_roundtrip_retains_completed_late_data_and_real_expiry(
    status: ForecastStatus, moment: int
) -> None:
    req = request()
    forecast = (
        None
        if status is ForecastStatus.EXPIRED
        else ChronosForecast(request=req, runtime_sha256=RUNTIME, move_quantiles=quantiles())
    )
    outcome = ForecastOutcome(
        status=status, request=req, observed_monotonic_ns=moment, forecast=forecast
    )
    row = loads_strict(canonical_bytes(outcome.to_record()))
    assert ForecastOutcome.from_record(row, request=req) == outcome
    with pytest.raises(ValueError, match="another request"):
        ForecastOutcome.from_record(row, request=replace(req, cycle_ref="other-cycle"))


def test_ready_and_original_manifest_codecs_preserve_identity_and_reject_extra_fields() -> None:
    ready = ChronosWorkerReady(
        model_id=MODEL_ID,
        model_revision=MODEL_REVISION,
        runtime_sha256=RUNTIME,
        worker_uid=1006,
        worker_pid=42,
        max_request_bytes=65536,
        max_response_bytes=65536,
    )
    assert ChronosWorkerReady.from_record(loads_strict(canonical_bytes(ready.to_record()))) == ready
    original = manifest()
    record = loads_strict(canonical_bytes(original.to_record()))
    decoded = LocalManifest.from_record(record)
    assert decoded == original
    assert decoded.sha256 == original.sha256
    assert isinstance(record, dict)
    record["family"] = "CHRONOS_BOLT"
    with pytest.raises(ValueError, match="fields"):
        LocalManifest.from_record(record)


def test_core_receipt_after_original_deadline_withholds_earlier_worker_ready_data() -> None:
    req = request()
    forecast = ChronosForecast(request=req, runtime_sha256=RUNTIME, move_quantiles=quantiles())
    outcome = ForecastOutcome(
        status=ForecastStatus.READY, request=req, observed_monotonic_ns=99, forecast=forecast
    )
    audit = ChronosResultAudit(outcome=outcome, returned_utc_ns=500, returned_monotonic_ns=100)
    assert not audit.current
    assert audit.outcome.forecast is forecast
