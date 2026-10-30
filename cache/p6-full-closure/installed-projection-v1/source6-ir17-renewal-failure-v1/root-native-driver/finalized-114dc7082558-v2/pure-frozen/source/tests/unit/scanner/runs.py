"""The product side of the scanner goldens: the same feeds as ``oracles/goldens.py``, run through
``trader_domain`` (scan_features, surge, btc_state, regime_v1)."""

from decimal import Decimal
from typing import Final

from tests.unit.scanner.oracles.goldens import (
    FX4_DAYS,
    FX4_SIGMA_MIN_BARS,
    FX6_SYMBOLS,
    SURGE_COST,
    btc_fx3_series,
    fx4_rows,
    fx4_symbols,
    quarter_bars,
)
from tests.unit.scanner.support import (
    EPOCH,
    MINUTE_MS,
    PUMP_SHAPES,
    bar_pushes,
    calm_bars,
    candle,
    fx6_candles,
    minute_candle,
    shape_pushes,
)
from trader_domain.btc_state import BtcStateMachine
from trader_domain.candles import Timeframe
from trader_domain.regime_v1 import (
    RegimeContext,
    RegimeParams,
    classify_close,
    hour_indicators_of,
    new_hour_series,
    new_quarter_series,
    new_regime_state,
    quarter_moves_of,
)
from trader_domain.scan_features import KlinePush, ScanFeatureParams, SymbolScan
from trader_domain.scan_vocab import Tier
from trader_domain.surge import SurgeContext, SurgeDetector

HOUR_MS: Final = 3_600_000
QUARTER_MS: Final = 900_000

Json = dict[str, object]


def _surge_run(
    symbol: str,
    warm: list[tuple[int, Decimal, Decimal]],
    pushes: list[KlinePush],
    params: ScanFeatureParams,
) -> Json:
    scan = SymbolScan(symbol, params)
    for open_ms, close, quote in warm:
        scan.closed_bar(open_ms, close, quote)
    detector = SurgeDetector()
    alarms: list[list[object]] = []
    records: list[list[object]] = []
    for push in pushes:
        scan.push(push)
        features = scan.features()
        assert features is not None
        context = SurgeContext(
            tier=Tier.UNIVERSE,
            round_trip_cost_fraction=Decimal(str(SURGE_COST)),
            receipt_ms=push.event_ms,
            offset_uncertainty_ms=0,
            detect_ms=push.event_ms,
        )
        seen = detector.observe(features, context)
        if seen.alarm is not None:
            alarms.append([seen.alarm.event_ms, seen.alarm.kind.value])
        if seen.record is not None:
            records.append([seen.record.first_event_ms, seen.record.kind.value])
    return {"alarms": alarms, "records": records}


def surge_fx3() -> Json:
    """FX-3 surges by the product (E relative to EPOCH)."""
    shapes: Json = {}
    for name in PUMP_SHAPES:
        result = _surge_run("ALTUSDT", calm_bars(name), shape_pushes(name), ScanFeatureParams())
        shapes[name] = {
            key: [[row[0] - EPOCH, row[1]] for row in rows]  # type: ignore[attr-defined]
            for key, rows in result.items()
        }
    return shapes


def surge_fx4(days: tuple[str, ...] = FX4_DAYS) -> Json:
    """FX-4 surges by the product."""
    params = ScanFeatureParams(sigma_min_bars=FX4_SIGMA_MIN_BARS)
    return {
        day: {
            symbol: _surge_run(symbol, [], bar_pushes(symbol, fx4_rows(day, symbol)), params)
            for symbol in fx4_symbols(day)
        }
        for day in days
    }


def _changes(readings: list[tuple[int, str]]) -> list[list[object]]:
    out: list[list[object]] = []
    previous = None
    for moment, state in readings:
        if state != previous:
            out.append([moment, state])
            previous = state
    return out


def btc_fx4(days: tuple[str, ...] = FX4_DAYS) -> Json:
    """FX-4 BtcState changes by the product."""
    result: Json = {}
    for day in days:
        machine = BtcStateMachine()
        readings: list[tuple[int, str]] = []
        for row in fx4_rows(day, "BTCUSDT"):
            bar = minute_candle("BTCUSDT", int(str(row[0])), str(row[1]))
            machine.bar(bar)
            machine.mid(bar.close_time_ms, bar.close)
            readings.append((bar.close_time_ms, machine.evaluate(bar.close_time_ms).state.value))
        result[day] = _changes(readings)
    return result


def btc_fx3() -> list[list[object]]:
    """FX-3 BTC_SHOCK changes by the product (E relative to EPOCH)."""
    bars, mids = btc_fx3_series()
    events: list[tuple[int, int, str, str]] = [
        (open_ms + MINUTE_MS - 1, 0, "bar", close) for open_ms, close in bars
    ]
    events += [(moment, 1, "mid", price) for moment, price in mids]
    opens = {open_ms + MINUTE_MS - 1: open_ms for open_ms, _ in bars}
    machine = BtcStateMachine()
    readings: list[tuple[int, str]] = []
    for moment, _, kind, value in sorted(events):
        if kind == "bar":
            machine.bar(minute_candle("BTCUSDT", opens[moment], value))
            continue
        machine.mid(moment, Decimal(value))
        if moment >= EPOCH:
            readings.append((moment, machine.evaluate(moment).state.value))
    return [[moment - EPOCH, state] for moment, state in _changes(readings)]  # type: ignore[operator]


def regime_fx6(symbols: tuple[str, ...] = FX6_SYMBOLS) -> Json:
    """FX-6 regime transitions by the product."""
    result: Json = {}
    params = RegimeParams()
    for symbol in symbols:
        state = new_regime_state(symbol, params)
        series = new_hour_series()
        transitions: list[list[object]] = []
        primary = "UNKNOWN"
        for bar in fx6_candles(symbol):
            series.add(bar)
            close = bar.open_time_ms + HOUR_MS
            step = classify_close(
                state,
                params,
                timeframe=Timeframe.H1,
                close_ms=close,
                hour=hour_indicators_of(series, close),
                moves=None,
                context=RegimeContext(),
            )
            state = step.state
            primary = step.reading.primary.value
            transitions += [[t.at_ms, t.change.value, t.group.value] for t in step.transitions]
        result[symbol] = {"transitions": transitions, "primary": primary}
    return result


def regime_fx4_stress(days: tuple[str, ...] = FX4_DAYS) -> Json:
    """FX-4 STRESS transitions by the product (15m steps, a 1h step at each whole hour)."""
    result: Json = {}
    params = RegimeParams()
    for day in days:
        state = new_regime_state("BTCUSDT", params)
        series = new_quarter_series()
        transitions: list[list[object]] = []
        primary = "UNKNOWN"
        for start, open_, high, low, close_price in quarter_bars(day):
            prices = (str(open_), str(high), str(low), str(close_price))
            series.add(candle("BTCUSDT", Timeframe.M15, start, prices))
            close = start + QUARTER_MS
            moves = quarter_moves_of(series, close)
            timeframes = (Timeframe.H1, Timeframe.M15) if close % HOUR_MS == 0 else (Timeframe.M15,)
            for timeframe in timeframes:
                step = classify_close(
                    state,
                    params,
                    timeframe=timeframe,
                    close_ms=close,
                    hour=None,
                    moves=moves,
                    context=RegimeContext(),
                )
                state = step.state
                primary = step.reading.primary.value
                transitions += [[t.at_ms, t.change.value, t.group.value] for t in step.transitions]
        result[day] = {"transitions": transitions, "primary": primary}
    return result


PRODUCT_RUNS: Final = {
    "surge_fx3_expected.json": surge_fx3,
    "surge_fx4_expected.json": surge_fx4,
    "btc_fx4_expected.json": btc_fx4,
    "btc_fx3_expected.json": btc_fx3,
    "regime_fx6_expected.json": regime_fx6,
    "regime_fx4_expected.json": regime_fx4_stress,
}
