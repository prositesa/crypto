"""Causal source revisions, exact indexing and numeric-only Chronos records; Linux pending."""

from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from itertools import permutations
from typing import Any, Final

import pytest

from trader_domain.candles import Candle, CandleKind, CandleSource, Timeframe
from trader_domain.chronos_forecast import (
    MODEL_ID,
    MODEL_REVISION,
    QUANTILES,
    ChronosForecast,
    ChronosObservation,
    ChronosRequest,
    ForecastOutcome,
    ForecastStatus,
    closed_context,
)
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.venues import InstrumentKey

KEY: Final = InstrumentKey(ContractVenue.USD_M, "ALTUSDT")
MINUTE: Final = Timeframe.M1.milliseconds
RUNTIME: Final = "a" * 64


def observation(index: int, value: str, *, received: int | None = None) -> ChronosObservation:
    amount = Decimal(value)
    bar = Candle(
        symbol=KEY.symbol,
        timeframe=Timeframe.M1,
        kind=CandleKind.TRADE,
        source=CandleSource.STREAM,
        open_time_ms=index * MINUTE,
        close_time_ms=(index + 1) * MINUTE - 1,
        open=amount,
        high=amount,
        low=amount,
        close=amount,
        volume=Decimal(1),
        quote_volume=amount,
        trades=1,
        taker_buy_volume=Decimal(0),
        taker_buy_quote_volume=Decimal(0),
        closed=True,
    )
    return ChronosObservation(
        bar=bar, received_at_utc_ns=(index + 1) * 100 if received is None else received
    )


def request() -> ChronosRequest:
    return ChronosRequest(
        key=KEY,
        family=ContractFamily.CRYPTO_PERPETUAL,
        timeframe=Timeframe.M1,
        cycle_ref="cycle-example",
        as_of_exch_ms=3 * MINUTE - 1,
        cutoff_utc_ns=300,
        deadline_monotonic_ns=100,
        horizon=2,
        context=(observation(0, "100"), observation(1, "110"), observation(2, "125")),
    )


def quantiles(horizon: int = 2) -> tuple[tuple[Decimal, ...], ...]:
    return tuple((level,) * horizon for level in QUANTILES)


def test_exact_indices_and_source_identity_bind_cycle_cutoff_and_receipts() -> None:
    item = request()
    assert item.scaled_context == (Fraction(4, 5), Fraction(22, 25), Fraction(1))
    assert (item.model_id, item.model_revision) == (MODEL_ID, MODEL_REVISION)
    assert replace(item).input_sha256 == item.input_sha256
    assert replace(item, cycle_ref="next-cycle").input_sha256 != item.input_sha256
    revised = replace(item.context[1], received_at_utc_ns=201)
    assert (
        replace(item, context=(item.context[0], revised, item.context[2])).input_sha256
        != item.input_sha256
    )


def test_late_corrections_and_future_rows_cannot_rewrite_the_input() -> None:
    item = request()
    late = observation(1, "999", received=301)
    future = observation(3, "999", received=250)
    selected = closed_context(
        KEY,
        Timeframe.M1,
        (*item.context, late, future),
        as_of_exch_ms=item.as_of_exch_ms,
        cutoff_utc_ns=300,
        context_length=3,
    )
    assert selected == item.context
    available = replace(late, received_at_utc_ns=299)
    selected = closed_context(
        KEY,
        Timeframe.M1,
        (*item.context, available),
        as_of_exch_ms=item.as_of_exch_ms,
        cutoff_utc_ns=300,
        context_length=3,
    )
    assert selected == (item.context[0], available, item.context[2])
    assert replace(item, context=selected).input_sha256 != item.input_sha256
    with pytest.raises(ValueError, match=r"ambiguous revisions"):
        closed_context(
            KEY,
            Timeframe.M1,
            (*item.context, observation(1, "999", received=200)),
            as_of_exch_ms=item.as_of_exch_ms,
            cutoff_utc_ns=300,
            context_length=3,
        )


def test_revision_selection_and_latest_tie_refusal_are_permutation_invariant() -> None:
    item = request()
    old = item.context[1]
    conflicting_old = observation(1, "999", received=old.received_at_utc_ns)
    newer = observation(1, "111", received=250)
    expected = (item.context[0], newer, item.context[2])
    for order in permutations((old, conflicting_old, newer)):
        assert (
            closed_context(
                KEY,
                Timeframe.M1,
                (item.context[0], *order, item.context[2]),
                as_of_exch_ms=item.as_of_exch_ms,
                cutoff_utc_ns=300,
                context_length=3,
            )
            == expected
        )
    conflicting_latest = observation(1, "999", received=250)
    for order in permutations((old, newer, conflicting_latest)):
        with pytest.raises(ValueError, match=r"ambiguous revisions"):
            closed_context(
                KEY,
                Timeframe.M1,
                (item.context[0], *order, item.context[2]),
                as_of_exch_ms=item.as_of_exch_ms,
                cutoff_utc_ns=300,
                context_length=3,
            )


@pytest.mark.parametrize(
    "change",
    [
        pytest.param({"context": ()}, id="empty"),
        pytest.param({"horizon": 65}, id="too-long"),
        pytest.param({"horizon": True}, id="bool-horizon"),
        pytest.param({"deadline_monotonic_ns": -1}, id="deadline"),
        pytest.param({"cutoff_utc_ns": True}, id="bool-cutoff"),
        pytest.param({"model_revision": "main"}, id="moving-revision"),
        pytest.param({"model_id": "amazon/chronos-2"}, id="different-model"),
        pytest.param({"family": ContractFamily.QUARTERLY_DELIVERY}, id="removed-product"),
        pytest.param({"family": "CRYPTO_PERPETUAL"}, id="family-enum"),
    ],
)
def test_request_refuses_invalid_bounds_and_identity(change: dict[str, Any]) -> None:
    with pytest.raises((TypeError, ValueError)):
        replace(request(), **change)


@pytest.mark.parametrize(
    "segment",
    [
        ContractVenue.USD_M,
        ContractVenue.BYBIT_LINEAR,
        ContractVenue.OKX_SWAP,
        ContractVenue.KRAKEN_PF,
    ],
)
@pytest.mark.parametrize(
    "family", [ContractFamily.CRYPTO_PERPETUAL, ContractFamily.TRADIFI_PERPETUAL]
)
def test_request_accepts_each_linear_quantity_contract(
    segment: ContractVenue, family: ContractFamily
) -> None:
    original = request()
    key = InstrumentKey(segment, KEY.symbol)
    item = replace(original, key=key, family=family)
    assert item.key == key
    assert item.family is family
    assert item.context == original.context


@pytest.mark.parametrize(
    "family", [ContractFamily.CRYPTO_PERPETUAL, ContractFamily.TRADIFI_PERPETUAL]
)
def test_inverse_segment_is_refused_even_with_a_retained_family(family: ContractFamily) -> None:
    key = InstrumentKey(ContractVenue.COIN_M, KEY.symbol)
    with pytest.raises(ValueError, match="retained perpetual"):
        replace(request(), key=key, family=family)


@pytest.mark.parametrize(
    "segment",
    [
        ContractVenue.USD_M,
        ContractVenue.COIN_M,
        ContractVenue.BYBIT_LINEAR,
        ContractVenue.OKX_SWAP,
        ContractVenue.KRAKEN_PF,
    ],
)
@pytest.mark.parametrize(
    "family",
    [
        ContractFamily.QUARTERLY_DELIVERY,
        ContractFamily.COIN_M_PERPETUAL,
        ContractFamily.COIN_M_DELIVERY,
        ContractFamily.UNKNOWN,
    ],
)
def test_removed_and_unknown_families_are_refused_on_every_segment(
    segment: ContractVenue, family: ContractFamily
) -> None:
    key = InstrumentKey(segment, KEY.symbol)
    with pytest.raises(ValueError, match="retained perpetual"):
        replace(request(), key=key, family=family)


@pytest.mark.parametrize("fault", ["gap", "forming", "mixed", "late-receipt", "future-close"])
def test_request_refuses_noncausal_or_broken_context(fault: str) -> None:
    item = request()
    rows = list(item.context)
    if fault == "gap":
        rows.pop(1)
    elif fault == "forming":
        rows[1] = replace(rows[1], bar=replace(rows[1].bar, closed=False))
    elif fault == "mixed":
        rows[1] = replace(rows[1], bar=replace(rows[1].bar, symbol="OTHERUSDT"))
    elif fault == "late-receipt":
        rows[1] = replace(rows[1], received_at_utc_ns=301)
    else:
        rows[-1] = observation(3, "125")
    with pytest.raises(ValueError, match=r"contiguous|causal"):
        replace(item, context=tuple(rows))


def test_model_limit_is_2048_and_does_not_reuse_brain_pack_200() -> None:
    rows = tuple(observation(index, "100", received=index) for index in range(2048))
    item = replace(request(), context=rows, as_of_exch_ms=2048 * MINUTE - 1, cutoff_utc_ns=2048)
    assert len(item.context) == 2048
    with pytest.raises(ValueError, match=r"2048"):
        replace(item, context=(*rows, observation(2048, "100", received=2048)))


@pytest.mark.parametrize(
    "bad", [Decimal("NaN"), Decimal("Infinity"), Decimal(-1), Decimal("0.1234567891"), "0.1", True]
)
def test_invalid_numeric_quantiles_are_refused(bad: Any) -> None:
    rows: Any = list(quantiles())
    rows[0] = (bad, bad)
    with pytest.raises(ValueError, match=r"quantile"):
        ChronosForecast(request=request(), runtime_sha256=RUNTIME, move_quantiles=tuple(rows))


def test_crossing_quantiles_are_not_sorted_and_results_bind_original_request() -> None:
    rows = quantiles()
    with pytest.raises(ValueError, match=r"crossing"):
        ChronosForecast(
            request=request(), runtime_sha256=RUNTIME, move_quantiles=tuple(reversed(rows))
        )
    forecast = ChronosForecast(request=request(), runtime_sha256=RUNTIME, move_quantiles=rows)
    record = forecast.to_record()
    assert record["cycle_ref"] == "cycle-example"
    assert record["input_sha256"] == request().input_sha256
    assert record["quantile_levels"] == tuple(Decimal(i) / 10 for i in range(1, 10))
    assert record["move_quantiles"] == rows
    assert not {"vote", "authority_ref", "intent", "ai_available"} & set(record)


def test_deadline_status_retains_a_completed_late_forecast() -> None:
    item = request()
    forecast = ChronosForecast(request=item, runtime_sha256=RUNTIME, move_quantiles=quantiles())
    late = ForecastOutcome(
        status=ForecastStatus.LATE, request=item, observed_monotonic_ns=100, forecast=forecast
    )
    assert late.forecast is forecast
    with pytest.raises(ValueError, match=r"deadline"):
        replace(late, status=ForecastStatus.READY)
    with pytest.raises(ValueError, match=r"deadline"):
        replace(late, status=ForecastStatus.EXPIRED)


@pytest.mark.parametrize("status", ["READY", "LATE", "EXPIRED"])
def test_outcome_refuses_raw_string_statuses_at_the_deadline(status: Any) -> None:
    item = request()
    forecast = ChronosForecast(request=item, runtime_sha256=RUNTIME, move_quantiles=quantiles())
    with pytest.raises(TypeError, match=r"ForecastStatus enum"):
        ForecastOutcome(status=status, request=item, observed_monotonic_ns=100, forecast=forecast)


def test_outcome_and_forecast_require_their_actual_request_and_result_types() -> None:
    item = request()
    valid = ChronosForecast(request=item, runtime_sha256=RUNTIME, move_quantiles=quantiles())
    wrong: Any = "unparsed-record"
    with pytest.raises(TypeError, match=r"forecast request"):
        replace(valid, request=wrong)
    with pytest.raises(TypeError, match=r"outcome request"):
        ForecastOutcome(
            status=ForecastStatus.LATE, request=wrong, observed_monotonic_ns=100, forecast=valid
        )
    with pytest.raises(TypeError, match=r"completed forecast"):
        ForecastOutcome(
            status=ForecastStatus.LATE, request=item, observed_monotonic_ns=100, forecast=wrong
        )
