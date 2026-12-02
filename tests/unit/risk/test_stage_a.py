"""Stage A arithmetic association from real statistics, without source authority.

The bars and release reference are explicit synthetic test data. All method and
economic limits remain the current registry defaults; the family fixture's
hand-written statistics are replaced before any positive decision is evaluated.
"""

import socket
import time
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, replace
from decimal import Decimal
from pathlib import Path
from types import MappingProxyType
from typing import Any, Final

import pytest

from tests.unit.risk.engine_support import management_case
from tests.unit.risk.family_support import FamilyCase, family_case, family_spec
from tests.unit.risk.support import TRADE_ID, make_intent, make_method
from trader.risk import stage_a
from trader.risk.stage_a import StageACapture, capture_stage_a_from_context
from trader_domain.candles import Candle, CandleKind, CandleSource, Timeframe
from trader_domain.clock import SystemClock
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.guard_wire import GuardFacts
from trader_domain.risk_evaluate import DerivedInputs, derive_inputs, evaluate
from trader_domain.risk_inputs import SeriesCompleteness
from trader_domain.risk_intent import IntentEffect
from trader_domain.risk_limits import RiskMethod
from trader_domain.risk_records import GENESIS_HASH
from trader_domain.risk_replay import DecisionContextV2
from trader_domain.risk_stats import BarClock, CoinSeries, StatsError, VolQuality, clusters
from trader_domain.risk_verdict import VerdictDecision
from trader_domain.risk_verify import verify_approval
from trader_domain.venues import InstrumentKey

D = Decimal
_RELEASE: Final = "a" * 64  # A fixture reference, never a measured release identity.
_OTHER: Final = "b" * 64
_NS_PER_MS: Final = 1_000_000
_HOURS: Final = 2160
_DAYS: Final = 400
_DECISION_BARS: Final = 40


@dataclass(frozen=True)
class _Fixture:
    """Actual inputs, computation and externally anchored expected decision."""

    case: FamilyCase
    series: tuple[CoinSeries, ...]
    decision_bars: Mapping[InstrumentKey, tuple[Candle, ...]]
    bar_clock: BarClock
    context: DecisionContextV2
    record_bytes: bytes


def _bars(
    symbol: str, timeframe: Timeframe, count: int, price: Decimal, now_ms: int
) -> tuple[Candle, ...]:
    """Nonflat, contiguous, closed trade bars; final close equals market price."""
    step = timeframe.milliseconds
    last = now_ms - now_ms % step - step
    cycle = (0, 1, -1, 2)
    closes = tuple(price + D(cycle[(i - count + 1) % 4]) / D(100) for i in range(count))
    rows: list[Candle] = []
    previous = closes[0]
    for index, close in enumerate(closes):
        moment = last - (count - 1 - index) * step
        rows.append(
            Candle(
                symbol=symbol,
                timeframe=timeframe,
                kind=CandleKind.TRADE,
                source=CandleSource.REST,
                open_time_ms=moment,
                close_time_ms=moment + step - 1,
                open=previous,
                high=max(previous, close) + D(".01"),
                low=min(previous, close) - D(".01"),
                close=close,
                volume=D(1),
                quote_volume=price,
                trades=2,
                taker_buy_volume=D(".5"),
                taker_buy_quote_volume=price / D(2),
                closed=True,
            )
        )
        previous = close
    return tuple(rows)


def _seal(
    case: FamilyCase,
    series: tuple[CoinSeries, ...],
    decision_bars: Mapping[InstrumentKey, tuple[Candle, ...]],
    bar_clock: BarClock,
) -> _Fixture:
    """Use the actual evaluator and independent verifier, including real refusals."""
    guard = case[5].guard
    assert guard is None or type(guard) is GuardFacts
    answer = evaluate(*case)
    if answer.approval is not None:
        assert verify_approval(*case, answer)
    context = DecisionContextV2.capture(
        *case,
        original_ceiling=case[5].ceiling,
        original_guard=guard,
        expected_answer=answer,
        release_sha256=_RELEASE,
        record_prev_hash=GENESIS_HASH,
        record_at_utc_ns=case[1].now_utc_ns,
    )
    record_bytes = context.cited_record().to_json().encode("ascii")
    context.replay(
        expected_context_hash=context.context_hash,
        expected_release_sha256=_RELEASE,
        expected_record_bytes=record_bytes,
    )
    return _Fixture(case, series, decision_bars, bar_clock, context, record_bytes)


@pytest.fixture(scope="module")
def original() -> _Fixture:
    """Two fully described instruments and enough bars for the unchanged method."""
    btc = family_spec("BTC", ContractFamily.CRYPTO_PERPETUAL)
    eth = family_spec("ETH", ContractFamily.CRYPTO_PERPETUAL)
    case = family_case(btc, price=D(100), extra_specs=(eth,), prices={"ETH": D(50)})
    method = make_method()
    assert method.min_1h_bars == 720
    assert method.corr_1h_min_bars >= 500
    clock = BarClock(exchange_now_ms=case[1].now_utc_ns // _NS_PER_MS, uncertainty_ms=0)
    rows: list[CoinSeries] = []
    decision: dict[InstrumentKey, tuple[Candle, ...]] = {}
    for spec, price in ((btc, D(100)), (eth, D(50))):
        assert spec.underlying_type is not None
        hourly = _bars(spec.symbol, Timeframe.H1, _HOURS, price, clock.exchange_now_ms)
        daily = _bars(spec.symbol, Timeframe.D1, _DAYS, price, clock.exchange_now_ms)
        coverage = SeriesCompleteness(
            symbol=spec.symbol,
            timeframe=Timeframe.H1,
            bar_count=len(hourly),
            first_open_ms=hourly[0].open_time_ms,
            last_open_ms=hourly[-1].open_time_ms,
            gap_count=0,
            incomplete=False,
            as_of_utc_ns=case[1].now_utc_ns,
        )
        rows.append(
            CoinSeries(
                coin=spec.base_asset,
                key=spec.key,
                family=spec.family,
                underlying=spec.underlying_type,
                bars_1h=hourly,
                bars_1d=daily,
                completeness_1h=coverage,
            )
        )
        decision[spec.key] = hourly[-_DECISION_BARS:]
    series = tuple(rows)
    actual = derive_inputs(
        series, decision_bars=decision, timeframe=Timeframe.H1, clock=clock, method=method
    )
    assert all(row.volatility.quality is VolQuality.OK for row in actual.instruments)
    assert all(row.atr.quality is VolQuality.OK for row in actual.instruments)
    assert not actual.cvar_model.scenarios.short_history
    terms = replace(
        case[5].book_terms,
        stress_moves=actual.stress_moves,
        clusters=clusters(actual.cvar_model.matrix, threshold=method.cluster_rho),
    )
    case = (*case[:4], actual, replace(case[5], method=method, book_terms=terms))
    answer = evaluate(*case)
    assert answer.verdict.decision is VerdictDecision.APPROVED
    assert answer.approval is not None
    assert verify_approval(*case, answer)
    return _seal(case, series, decision, clock)


def _arguments(original: _Fixture) -> dict[str, Any]:
    """Every required external anchor and actual original is explicit."""
    return {
        "expected_context_hash": original.context.context_hash,
        "expected_release_sha256": _RELEASE,
        "expected_record_bytes": original.record_bytes,
        "series": original.series,
        "decision_bars": original.decision_bars,
        "timeframe": Timeframe.H1,
        "bar_clock": original.bar_clock,
        "method": original.case[5].method,
    }


def _capture(original: _Fixture, **changes: Any) -> StageACapture:
    values = _arguments(original)
    values.update(changes)
    return capture_stage_a_from_context(original.context.to_bytes(), **values)


def _changed_bars(original: _Fixture, bars: Mapping[InstrumentKey, tuple[Candle, ...]]) -> _Fixture:
    """Recompute actual statistics and actual decision for changed bar originals."""
    actual = derive_inputs(
        original.series,
        decision_bars=bars,
        timeframe=Timeframe.H1,
        clock=original.bar_clock,
        method=original.case[5].method,
    )
    case = (*original.case[:4], actual, original.case[5])
    return _seal(case, original.series, bars, original.bar_clock)


def test_genuine_default_method_statistics_and_complete_anchors_are_retained(
    original: _Fixture,
) -> None:
    capture = _capture(original)
    assert capture.context_bytes == original.context.to_bytes()
    assert capture.context_hash == original.context.context_hash
    assert capture.release_sha256 == _RELEASE
    assert capture.record_bytes == original.record_bytes
    assert capture.series == original.series
    assert [(row.key, row.bars) for row in capture.decision_bars] == list(
        original.decision_bars.items()
    )
    assert capture.timeframe is Timeframe.H1
    assert capture.bar_clock == original.bar_clock
    assert capture.method == make_method()
    assert len(capture.series[0].bars_1h) == _HOURS
    assert len(capture.series[0].bars_1d) == _DAYS


@pytest.mark.parametrize(
    "field", ["expected_context_hash", "expected_release_sha256", "expected_record_bytes"]
)
def test_each_external_anchor_is_required_independently(original: _Fixture, field: str) -> None:
    values = _arguments(original)
    del values[field]
    with pytest.raises(TypeError):
        capture_stage_a_from_context(original.context.to_bytes(), **values)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("expected_context_hash", _OTHER),
        ("expected_release_sha256", _OTHER),
        ("expected_record_bytes", b"{}"),
        ("expected_context_hash", True),
        ("expected_release_sha256", "not-a-release-hash"),
        ("expected_record_bytes", "not-bytes"),
    ],
)
def test_wrong_or_structurally_invalid_external_anchor_refuses(
    original: _Fixture, field: str, value: object
) -> None:
    with pytest.raises(ValueError, match=r"."):
        _capture(original, **{field: value})


@pytest.mark.parametrize("change", ["coin", "floored", "readings", "atr-bars"])
def test_full_comparison_catches_fields_not_covered_by_derived_hash(
    original: _Fixture, change: str
) -> None:
    actual = original.case[4]
    first = actual.instruments[0]
    if change == "atr-bars":
        altered = replace(first, atr=replace(first.atr, bars=first.atr.bars + 1))
    else:
        updates: dict[str, Any] = {
            "coin": "SOL",
            "floored": not first.volatility.floored,
            "readings": first.volatility.readings + 1,
        }
        altered = replace(first, volatility=replace(first.volatility, **{change: updates[change]}))
    changed = replace(actual, instruments=(altered, *actual.instruments[1:]))
    assert changed != actual
    assert changed.derived_hash == actual.derived_hash
    case = (*original.case[:4], changed, original.case[5])
    answer = evaluate(*case)
    assert answer.approval is not None
    assert verify_approval(*case, answer)
    anchored = _seal(case, original.series, original.decision_bars, original.bar_clock)
    with pytest.raises(ValueError, match=r"."):
        _capture(anchored)


def _inactive_method(original: _Fixture) -> RiskMethod:
    values = original.case[5].method.model_dump()
    values["kelly_recent_trades"] += 1
    return RiskMethod.model_validate(values)


def test_supplied_full_method_cannot_be_replaced_even_when_statistics_match(
    original: _Fixture,
) -> None:
    other = _inactive_method(original)
    changed = derive_inputs(
        original.series,
        decision_bars=original.decision_bars,
        timeframe=Timeframe.H1,
        clock=original.bar_clock,
        method=other,
    )
    assert (
        replace(changed, cvar_model=replace(changed.cvar_model, method=make_method()))
        == (original.case[4])
    )
    with pytest.raises(ValueError, match=r"."):
        _capture(original, method=other)


def test_stored_policy_method_must_also_match_full_stored_derived_method(
    original: _Fixture,
) -> None:
    policy = replace(original.case[5], method=_inactive_method(original))
    case = (*original.case[:5], policy)
    answer = evaluate(*case)
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert answer.approval is None
    anchored = _seal(case, original.series, original.decision_bars, original.bar_clock)
    with pytest.raises(ValueError, match=r"."):
        _capture(anchored, method=policy.method)


@pytest.mark.parametrize("where", ["used", "unused"])
def test_uniformly_wrong_symbol_cannot_hide_behind_atr_numeric_equality(
    original: _Fixture, where: str
) -> None:
    bars = dict(original.decision_bars)
    key = original.series[0].key
    wrong = tuple(replace(bar, symbol="SOLUSDT") for bar in bars[key])
    if where == "unused":
        key = InstrumentKey(key.segment, "XRPUSDT")
    bars[key] = wrong
    if where == "used":
        computed = derive_inputs(
            original.series,
            decision_bars=bars,
            timeframe=Timeframe.H1,
            clock=original.bar_clock,
            method=original.case[5].method,
        )
        assert computed == original.case[4]  # ATR sees uniform symbols, not the mapping key.
    with pytest.raises(ValueError, match=r"."):
        _capture(original, decision_bars=bars)


def test_supplied_timeframe_must_match_context_even_when_full_statistics_match(
    original: _Fixture,
) -> None:
    other = Timeframe.M5
    last = original.bar_clock.last_closed(other)
    assert last is not None
    bars = {
        key: tuple(
            replace(
                bar,
                timeframe=other,
                open_time_ms=last - (len(rows) - 1 - index) * other.milliseconds,
                close_time_ms=last
                - (len(rows) - 1 - index) * other.milliseconds
                + other.milliseconds
                - 1,
            )
            for index, bar in enumerate(rows)
        )
        for key, rows in original.decision_bars.items()
    }
    computed = derive_inputs(
        original.series,
        decision_bars=bars,
        timeframe=other,
        clock=original.bar_clock,
        method=original.case[5].method,
    )
    assert computed == original.case[4]
    with pytest.raises(ValueError, match=r"."):
        _capture(original, decision_bars=bars)
    with pytest.raises(ValueError, match=r"."):
        _capture(original, decision_bars=bars, timeframe=other)


def test_missing_context_intent_timeframe_is_unsupported_not_defaulted(original: _Fixture) -> None:
    managed = management_case()
    intent = make_intent(
        action="CLOSE",
        trade_ref=TRADE_ID,
        order_kind="MARKET",
        entry_price=None,
        time_in_force=None,
        sizing=None,
        protection=None,
        invalidation_price=None,
        leverage_request=None,
        margin_type_pref=None,
        timeframe=None,
    )
    case = (intent, *managed[1:4], original.case[4], managed[5])
    answer = evaluate(*case)
    assert answer.verdict.decision is VerdictDecision.APPROVED
    assert answer.verdict.effect is IntentEffect.RISK_REDUCING
    assert answer.approval is None
    anchored = _seal(case, original.series, original.decision_bars, original.bar_clock)
    with pytest.raises(ValueError, match=r"."):
        _capture(anchored)


def test_same_bar_numerical_results_do_not_allow_a_different_context_clock(
    original: _Fixture,
) -> None:
    clock = replace(original.bar_clock, exchange_now_ms=original.bar_clock.exchange_now_ms + 1)
    computed = derive_inputs(
        original.series,
        decision_bars=original.decision_bars,
        timeframe=Timeframe.H1,
        clock=clock,
        method=original.case[5].method,
    )
    assert computed == original.case[4]
    with pytest.raises(ValueError, match=r"."):
        _capture(original, bar_clock=clock)


@pytest.mark.parametrize("fault", ["forming", "mark", "gap", "reversed"])
def test_welltyped_negative_quality_originals_are_not_repaired_or_blanket_rejected(
    original: _Fixture, fault: str
) -> None:
    bars = dict(original.decision_bars)
    key = original.series[0].key
    rows = bars[key]
    if fault == "forming":
        rows = (*rows[:-1], replace(rows[-1], closed=False))
    elif fault == "mark":
        rows = tuple(replace(bar, kind=CandleKind.MARK) for bar in rows)
    elif fault == "gap":
        rows = (*rows[:10], *rows[11:])
    else:
        rows = tuple(reversed(rows))
    bars[key] = rows
    anchored = _changed_bars(original, bars)
    expected = VolQuality.UNRELIABLE if fault == "mark" else VolQuality.INCOMPLETE
    assert anchored.case[4].instruments[0].atr.quality is expected
    answer = evaluate(*anchored.case)
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert answer.approval is None
    capture = _capture(anchored)
    assert next(row.bars for row in capture.decision_bars if row.key == key) == rows


def test_missing_empty_and_unused_mapping_rows_are_retained_without_repair(
    original: _Fixture,
) -> None:
    key = original.series[0].key
    missing = {item: rows for item, rows in original.decision_bars.items() if item != key}
    anchored = _changed_bars(original, missing)
    assert anchored.case[4].instruments[0].atr.quality is VolQuality.INSUFFICIENT
    absent = _capture(anchored)
    assert key not in {row.key for row in absent.decision_bars}
    explicit = _capture(anchored, decision_bars={key: (), **missing})
    assert explicit.decision_bars[0].key == key
    assert explicit.decision_bars[0].bars == ()
    extra = InstrumentKey(key.segment, "SOLUSDT")
    unused = tuple(replace(bar, symbol=extra.symbol) for bar in original.decision_bars[key])
    supplied = {extra: unused, **original.decision_bars}
    retained = _capture(original, decision_bars=MappingProxyType(supplied))
    assert retained.decision_bars[0].key == extra
    assert retained.decision_bars[0].bars == unused
    assert [row.key for row in retained.decision_bars] == list(supplied)


def _forged_method(original: RiskMethod, fault: str) -> RiskMethod:
    """A fresh model with one lost or incorrectly typed original field."""
    method = original.model_copy(deep=True)
    if fault == "method-missing":
        del method.__dict__["ewma_lambda"]
        method.__pydantic_fields_set__.discard("ewma_lambda")
    elif fault == "method-extra":
        method.__dict__["ignored_future_field"] = 1
    else:
        field, value = {
            "method-bool": ("min_1h_bars", True),
            "method-string": ("stats_timeframe", "1h"),
            "method-float": ("ewma_lambda", 0.5),
            "method-decimal-float": ("ewma_lambda", D(str(method.ewma_lambda))),
        }[fault]
        method.__dict__[field] = value
    return method


def _forged_coverage(original: CoinSeries, fault: str) -> CoinSeries:
    """Keep the identity valid while corrupting the nested original model."""
    assert original.completeness_1h is not None
    coverage = original.completeness_1h.model_copy(deep=True)
    if fault == "coverage-missing":
        del coverage.__dict__["gap_count"]
        coverage.__pydantic_fields_set__.discard("gap_count")
    elif fault == "coverage-extra":
        coverage.__dict__["ignored_future_field"] = 1
    else:
        coverage.__dict__["bar_count"] = True
    return replace(original, completeness_1h=coverage)


def _forged_bar(original: CoinSeries, fault: str) -> CoinSeries:
    """A fresh Candle whose identity still belongs to the original series."""
    bar = replace(original.bars_1h[0])
    if fault == "bar-missing":
        object.__delattr__(bar, "volume")
    else:
        field, value = {
            "bar-string-decimal": ("volume", "1"),
            "bar-bool-int": ("trades", True),
            "bar-float-decimal": ("high", float(bar.high)),
            "bar-string-enum": ("source", "REST"),
        }[fault]
        object.__setattr__(bar, field, value)
    return replace(original, bars_1h=(bar, *original.bars_1h[1:]))


def _forged_series(original: CoinSeries, fault: str) -> CoinSeries:
    """A fresh frozen series with one unsupported identity or container shape."""
    item = replace(original)
    if fault == "series-missing":
        object.__delattr__(item, "completeness_1h")
    elif fault == "series-family-string":
        object.__setattr__(item, "family", item.family.value)
    elif fault == "series-underlying-string":
        object.__setattr__(item, "underlying", item.underlying.value)
    elif fault == "series-tuple-list":
        object.__setattr__(item, "bars_1d", list(item.bars_1d))
    else:
        key = replace(item.key)
        object.__setattr__(key, "segment", key.segment.value)
        object.__setattr__(item, "key", key)
    return item


def _forged_originals(original: _Fixture, fault: str) -> dict[str, Any]:
    """Alter one ORIGINAL graph before the production validation/copy boundary."""
    if fault == "series-list":
        return {"series": list(original.series)}
    if fault.startswith("clock-"):
        clock = replace(original.bar_clock)
        if fault == "clock-missing":
            object.__delattr__(clock, "uncertainty_ms")
        else:
            field = "exchange_now_ms" if fault == "clock-bool" else "uncertainty_ms"
            object.__setattr__(clock, field, True if fault == "clock-bool" else -1)
        return {"bar_clock": clock}
    if fault == "timeframe-string":
        return {"timeframe": "1h"}
    if fault == "mapping-list":
        return {"decision_bars": list(original.decision_bars.items())}
    if fault.startswith("method-"):
        return {"method": _forged_method(original.case[5].method, fault)}
    item = original.series[0]
    if fault.startswith("coverage-"):
        item = _forged_coverage(item, fault)
    elif fault.startswith("bar-"):
        item = _forged_bar(item, fault)
    else:
        item = _forged_series(item, fault)
    return {"series": (item, *original.series[1:])}


@pytest.mark.parametrize(
    "fault",
    [
        "series-list",
        "series-missing",
        "series-family-string",
        "series-underlying-string",
        "series-tuple-list",
        "key-string-enum",
        "clock-bool",
        "clock-negative",
        "clock-missing",
        "timeframe-string",
        "mapping-list",
        "method-missing",
        "method-extra",
        "method-bool",
        "method-string",
        "method-float",
        "method-decimal-float",
        "coverage-missing",
        "coverage-extra",
        "coverage-bool",
        "bar-missing",
        "bar-string-decimal",
        "bar-bool-int",
        "bar-float-decimal",
        "bar-string-enum",
    ],
)
def test_original_graph_forgery_is_not_normalized_or_default_repaired(
    original: _Fixture, fault: str
) -> None:
    changes = _forged_originals(original, fault)
    with pytest.raises((ValueError, TypeError), match=r"."):
        _capture(original, **changes)


@pytest.mark.parametrize("duplicate", ["coin", "key"])
def test_duplicate_reference_identity_refuses_before_keyed_normalization(
    original: _Fixture, duplicate: str
) -> None:
    first, second = original.series
    if duplicate == "coin":
        changed = replace(second, coin=first.coin)
    else:
        changed = replace(first, coin=second.coin)
    with pytest.raises(ValueError, match=r"."):
        _capture(original, series=(first, changed))


def test_unknown_completeness_is_not_replaced_by_synthetic_success(original: _Fixture) -> None:
    first = replace(original.series[0], completeness_1h=None)
    with pytest.raises(StatsError):
        _capture(original, series=(first, *original.series[1:]))


def test_numeric_decimal_encoding_and_unused_metadata_do_not_fake_a_mismatch(
    original: _Fixture,
) -> None:
    first = original.series[0]
    old = first.bars_1h[0]
    parts = old.open.as_tuple()
    assert isinstance(parts.exponent, int)
    same_open = D((parts.sign, (*parts.digits, 0, 0), parts.exponent - 2))
    assert same_open == old.open
    assert same_open.as_tuple() != old.open.as_tuple()
    bar = replace(
        old,
        open=same_open,
        volume=D("0E-8"),
        quote_volume=D("-0"),
        taker_buy_volume=D("1E-8"),
        taker_buy_quote_volume=D("0.00000001"),
        source=CandleSource.STREAM,
    )
    item = replace(first, bars_1h=(bar, *first.bars_1h[1:]))
    capture = _capture(original, series=(item, *original.series[1:]))
    retained = capture.series[0].bars_1h[0]
    assert retained.volume == D(0)
    assert retained.quote_volume == D(0)
    assert retained.taker_buy_volume == D(".00000001")
    assert retained.source is CandleSource.STREAM


def test_caller_and_two_returned_original_graphs_are_independently_owned(
    original: _Fixture,
) -> None:
    base = original.series[0]
    key = replace(base.key)
    hourly = (replace(base.bars_1h[0]), *base.bars_1h[1:])
    assert base.completeness_1h is not None
    coverage = base.completeness_1h.model_copy(deep=True)
    item = replace(base, key=key, bars_1h=hourly, completeness_1h=coverage)
    series = (item, *original.series[1:])
    method = original.case[5].method.model_copy(deep=True)
    clock = replace(original.bar_clock)
    decision = {k: (replace(rows[0]), *rows[1:]) for k, rows in original.decision_bars.items()}
    first = _capture(
        original, series=series, method=method, bar_clock=clock, decision_bars=decision
    )
    second = _capture(
        original, series=series, method=method, bar_clock=clock, decision_bars=decision
    )
    coverage.__dict__["gap_count"] = 7
    method.__dict__["kelly_recent_trades"] += 1
    object.__setattr__(clock, "uncertainty_ms", 20)
    decision.clear()
    object.__setattr__(key, "symbol", "CALLER_CHANGED")
    for capture in (first, second):
        assert capture.series[0].key.symbol == base.key.symbol
        assert capture.series[0].completeness_1h == base.completeness_1h
        assert capture.method == original.case[5].method
        assert capture.bar_clock == original.bar_clock
        assert len(capture.decision_bars) == 2
    first.method.__dict__["kelly_recent_trades"] += 1
    assert second.method == original.case[5].method
    assert base.bars_1h[0].volume == D(1)
    assert original.case[5].method == make_method()


def test_actual_derivation_once_and_no_hidden_clock_file_or_network_reads(
    original: _Fixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[tuple[CoinSeries, ...]] = []
    actual = derive_inputs

    def counted(series: tuple[CoinSeries, ...], **kwargs: Any) -> DerivedInputs:
        calls.append(series)
        return actual(series, **kwargs)

    def bomb(*_args: Any, **_kwargs: Any) -> Any:
        pytest.fail("pure association attempted a hidden clock/file/network read")

    # Build all actual bytes before installing the scoped read bombs.
    data = original.context.to_bytes()
    values = _arguments(original)
    with monkeypatch.context() as patch:
        patch.setattr(stage_a, "derive_inputs", counted)
        patch.setattr(SystemClock, "now_utc_ns", bomb)
        patch.setattr(SystemClock, "monotonic_ns", bomb)
        patch.setattr(time, "time_ns", bomb)
        patch.setattr(time, "monotonic_ns", bomb)
        patch.setattr(Path, "read_bytes", bomb)
        patch.setattr(Path, "read_text", bomb)
        patch.setattr(socket, "create_connection", bomb)
        capture = capture_stage_a_from_context(data, **values)
    assert len(calls) == 1
    assert calls[0] == original.series
    assert calls[0] is not original.series
    assert capture.series == original.series


def _mapped_original(
    original: _Fixture,
) -> tuple[_Fixture, dict[InstrumentKey, InstrumentKey]]:
    """An actual new context whose extra instrument consumes reference volatility."""
    reference = original.series[0].key
    target = InstrumentKey(ContractVenue.COIN_M, "BTCUSD_PERP")
    bars = dict(original.decision_bars)
    bars[target] = _bars(
        target.symbol, Timeframe.H1, _DECISION_BARS, D(100), original.bar_clock.exchange_now_ms
    )
    links = {target: reference}
    actual = derive_inputs(
        original.series,
        decision_bars=bars,
        timeframe=Timeframe.H1,
        clock=original.bar_clock,
        method=original.case[5].method,
        instrument_references=links,
    )
    case = (*original.case[:4], actual, original.case[5])
    return _seal(case, original.series, bars, original.bar_clock), links


def test_mapped_actual_instrument_and_reference_originals_match_the_complete_context(
    original: _Fixture,
) -> None:
    mapped, links = _mapped_original(original)
    capture = _capture(mapped, instrument_references=links)
    assert capture.instrument_references == tuple(links.items())
    assert capture.context_hash == mapped.context.context_hash
    assert capture.record_bytes == mapped.record_bytes
    target, reference = next(iter(links.items()))
    actual = mapped.case[4].instrument(target)
    source = mapped.case[4].instrument(reference)
    assert actual is not None
    assert source is not None
    assert actual.volatility == source.volatility
    assert any(row.key == target for row in capture.decision_bars)
    # The old reference-only call cannot authenticate a context with an extra row.
    with pytest.raises(ValueError, match="complete stored derived inputs"):
        _capture(mapped)


def test_mapped_capture_retains_none_empty_identity_and_supplied_iteration_order(
    original: _Fixture,
) -> None:
    assert _capture(original).instrument_references is None
    assert _capture(original, instrument_references={}).instrument_references == ()
    identities = {item.key: item.key for item in reversed(original.series)}
    retained = _capture(original, instrument_references=identities)
    assert retained.instrument_references == tuple(identities.items())
    assert retained.context_bytes == original.context.to_bytes()
    assert retained.context_hash == original.context.context_hash


def test_wrong_mapped_reference_cannot_hide_behind_similar_derived_numbers(
    original: _Fixture,
) -> None:
    mapped, links = _mapped_original(original)
    target = next(iter(links))
    wrong = {target: original.series[1].key}
    with pytest.raises(ValueError, match="complete stored derived inputs"):
        _capture(mapped, instrument_references=wrong)


def test_mapped_capture_owns_each_key_and_preserves_two_independent_results(
    original: _Fixture,
) -> None:
    mapped, actual_links = _mapped_original(original)
    target, reference = next(iter(actual_links.items()))
    caller_target, caller_reference = replace(target), replace(reference)
    caller = {caller_target: caller_reference}
    first = _capture(mapped, instrument_references=caller)
    second = _capture(mapped, instrument_references=caller)
    caller.clear()
    object.__setattr__(caller_target, "symbol", "CHANGEDUSDT")
    object.__setattr__(caller_reference, "symbol", "CHANGEDUSDT")
    assert first.instrument_references == tuple(actual_links.items())
    assert second.instrument_references == tuple(actual_links.items())
    assert first.instrument_references is not None
    object.__setattr__(first.instrument_references[0][0], "symbol", "FIRSTUSDT")
    assert second.instrument_references == tuple(actual_links.items())
    assert mapped.series[0].key == reference


class _RepeatedReferences(Mapping[InstrumentKey, InstrumentKey]):
    def __init__(self, values: Mapping[InstrumentKey, InstrumentKey]) -> None:
        self._values = values

    def __getitem__(self, key: InstrumentKey) -> InstrumentKey:
        return self._values[key]

    def __iter__(self) -> Iterator[InstrumentKey]:
        return iter((*self._values, next(iter(self._values))))

    def __len__(self) -> int:
        return len(self._values) + 1


def test_original_duplicate_instrument_associations_refuse_before_keyed_normalization(
    original: _Fixture,
) -> None:
    mapped, links = _mapped_original(original)
    with pytest.raises(ValueError, match="repeat an actual instrument"):
        _capture(mapped, instrument_references=_RepeatedReferences(links))


@pytest.mark.parametrize("fault", ["segment", "symbol", "missing-reference"])
def test_mapped_capture_does_not_repair_forged_original_key_fields(
    original: _Fixture, fault: str
) -> None:
    mapped, links = _mapped_original(original)
    target, reference = (replace(key) for key in next(iter(links.items())))
    if fault == "segment":
        object.__setattr__(reference, "segment", reference.segment.value)
    elif fault == "symbol":
        object.__delattr__(reference, "symbol")
    else:
        reference = InstrumentKey(ContractVenue.USD_M, "MISSINGUSDT")
    with pytest.raises(ValueError, match=r"."):
        _capture(mapped, instrument_references={target: reference})


def test_validated_frozen_bars_are_kept_not_rebuilt(original: _Fixture) -> None:
    """VALIDATE-AT-BOUNDARY-20261121: every exact frozen bar is kept as it is (RED if each bar
    is rebuilt and validated again); non-exact fields stay refused by the forgery cases above."""
    for item in original.series:
        for bars in (item.bars_1h, item.bars_1d):
            kept = stage_a._bars(bars)
            assert len(kept) == len(bars)
            assert all(new is old for new, old in zip(kept, bars, strict=True))
