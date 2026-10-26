"""Leakage canaries (task OP7 Tests: "a leakage canary on every feature: perturbing future data
changes no past output"). Each accumulator is replayed on an event stream, its output read right
after every event at that event's time; then every event after a cut is perturbed and the stream
replayed: every output up to the cut must be equal. The kline features and the regime bars have
their own canaries in test_scan_features.py and test_regime_v1.py (review round 2 added these)."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from decimal import Decimal
from fractions import Fraction
from typing import Final

import pytest

from tests.unit.scanner.support import fx1, minute_candle
from trader_domain.btc_state import BtcParams, BtcStateMachine
from trader_domain.exchange_models import Side
from trader_domain.scan_features import (
    AbsorptionParams,
    BookTickerProxy,
    FootprintAbsorption,
    ForcedFlowScan,
    ImpactCoefficient,
    KlineFeatures,
    MarkScan,
    OpenInterestScan,
    OrderFlowImbalance,
    TickerScan,
    TradeFlowImbalance,
    Vpin,
)
from trader_domain.scan_vocab import FeatureState, Tier
from trader_domain.surge import SurgeContext, SurgeDetector

T0: Final = 1_800_000_000_000
MINUTE: Final = 60_000


@dataclass(frozen=True)
class Event:
    """One input of a stream: its time, a kind and its numbers."""

    at_ms: int
    kind: str
    values: tuple[object, ...]


Run = Callable[[Sequence[Event]], list[object]]


def assert_no_leak(run: Run, events: list[Event], perturb: Callable[[Event], Event]) -> None:
    """Outputs up to each cut never change when every later event is perturbed."""
    base = run(events)
    assert len(base) == len(events)
    for cut in (len(events) // 4, len(events) // 2, len(events) - 2):
        changed = events[: cut + 1] + [perturb(event) for event in events[cut + 1 :]]
        assert run(changed)[: cut + 1] == base[: cut + 1]


def _scale(event: Event, factor: object, *positions: int) -> Event:
    values = list(event.values)
    for position in positions:
        value = values[position]
        if isinstance(value, Decimal):
            values[position] = value * Decimal(str(factor))
        elif isinstance(value, float):
            values[position] = value * float(str(factor))
    return replace(event, values=tuple(values))


# --- the BTC state ------------------------------------------------------------------------------


def _btc_events() -> list[Event]:
    events: list[Event] = []
    for index in range(80):
        opened = T0 + index * MINUTE
        close = Decimal(100_000) * (Decimal("1.0001") if index % 2 else Decimal("0.9999"))
        if index >= 70:
            close *= Decimal(1) - Decimal(index - 69) / 200
        events.append(Event(opened + MINUTE - 1, "bar", (opened, close)))
        events.extend(
            Event(opened + MINUTE + second * 1_000, "mid", (close,)) for second in (10, 30, 50)
        )
    return sorted(events, key=lambda event: event.at_ms)


def _run_btc(events: Sequence[Event]) -> list[object]:
    machine = BtcStateMachine(BtcParams(sigma_min_bars=30))
    out: list[object] = []
    for event in events:
        if event.kind == "bar":
            opened, close = event.values
            assert isinstance(opened, int)
            machine.bar(minute_candle("BTCUSDT", opened, str(close)))
        else:
            level = event.values[0]
            assert isinstance(level, Decimal)
            machine.mid(event.at_ms, level)
        out.append(machine.evaluate(event.at_ms))
    return out


def test_btc_state_has_no_leak() -> None:
    events = _btc_events()
    assert_no_leak(
        _run_btc, events, lambda event: _scale(event, "0.97", 1 if event.kind == "bar" else 0)
    )


# --- the surge detector -------------------------------------------------------------------------


def _surge_events() -> list[Event]:
    events: list[Event] = []
    for index in range(120):
        z_60 = float((index * 7) % 13 - 4)
        vr_60 = float((index * 5) % 9)
        r_60s = z_60 / 500
        events.append(
            Event(
                T0 + index * 750, "push", (z_60, vr_60, r_60s, Decimal(1) + Decimal(index) / 1000)
            )
        )
    return events


def _run_surge(events: Sequence[Event]) -> list[object]:
    detector = SurgeDetector()
    out: list[object] = []
    for event in events:
        z_60, vr_60, r_60s, close = event.values
        assert isinstance(z_60, float)
        assert isinstance(vr_60, float)
        assert isinstance(r_60s, float)
        assert isinstance(close, Decimal)
        features = KlineFeatures(
            symbol="ALTUSDT", as_of_ms=event.at_ms, bar_open_ms=event.at_ms - event.at_ms % MINUTE,
            close=close, r_1s=0.0, r_5s=0.0, r_60s=r_60s, r_5m=0.0, r_15m=0.0, vr_5s=1.0,
            vr_60=vr_60, ti_60=0.0, sigma_1m=0.001, z_5s=0.0, z_60=z_60, state=FeatureState.OK,
        )  # fmt: skip
        context = SurgeContext(
            tier=Tier.UNIVERSE, round_trip_cost_fraction=Decimal("0.001"),
            receipt_ms=event.at_ms + 100, offset_uncertainty_ms=5, detect_ms=event.at_ms + 101,
        )  # fmt: skip
        out.append(detector.observe(features, context))
    return out


def test_surge_detector_has_no_leak() -> None:
    assert_no_leak(_run_surge, _surge_events(), lambda event: _scale(event, -3, 0, 1, 2))


# --- the arrays and the polls -------------------------------------------------------------------


def _rows(name: str, symbol: str) -> list[list[object]]:
    rows: list[list[object]] = fx1()[name]  # type: ignore[assignment]
    return [row for row in rows if row[1] == symbol]


def _mark_events() -> list[Event]:
    return [
        Event(int(str(e)), "mark", (Decimal(str(p)), Decimal(str(i)), float(str(r)), int(str(t))))
        for e, _, p, i, r, t in _rows("mark_rows", "BTCUSDT")
    ]


def _run_mark(events: Sequence[Event]) -> list[object]:
    scan = MarkScan()
    out: list[object] = []
    for event in events:
        p, i, r, funding_at = event.values
        assert isinstance(p, Decimal)
        assert isinstance(i, Decimal)
        assert isinstance(r, float)
        assert isinstance(funding_at, int)
        scan.update(event.at_ms, p, i, r, funding_at)
        out.append(scan.features(event.at_ms))
    return out


def _oi_events() -> list[Event]:
    return [
        Event(T0 + minute * MINUTE + (minute * 7_919) % 3_000, "oi", (Decimal(1000 + minute * 3),))
        for minute in range(150)
    ]


def _run_oi(events: Sequence[Event]) -> list[object]:
    scan = OpenInterestScan()
    out: list[object] = []
    for event in events:
        value = event.values[0]
        assert isinstance(value, Decimal)
        scan.update(event.at_ms, value)
        out.append(scan.change(event.at_ms))
    return out


def _forced_events() -> list[Event]:
    return [
        Event(T0 + index * 1_700, "print", ("SELL" if index % 3 else "BUY", Decimal(10 + index)))
        for index in range(120)
    ]


def _run_forced(events: Sequence[Event]) -> list[object]:
    scan = ForcedFlowScan()
    out: list[object] = []
    for event in events:
        side, volume = event.values
        assert isinstance(volume, Decimal)
        scan.update(event.at_ms, Side(str(side)), volume)
        out.append(scan.flow(event.at_ms))
    return out


def _flip_print(event: Event) -> Event:
    side, volume = event.values
    return replace(event, values=("BUY" if side == "SELL" else "SELL", volume))


def _ticker_events() -> list[Event]:
    return [
        Event(int(str(e)), "ticker", (Decimal(str(q)), int(str(last))))
        for e, _, _, q, last, _ in _rows("ticker_rows", "BTCUSDT")
    ]


def _run_ticker(events: Sequence[Event]) -> list[object]:
    scan = TickerScan()
    out: list[object] = []
    for event in events:
        volume, last = event.values
        assert isinstance(volume, Decimal)
        assert isinstance(last, int)
        scan.update(event.at_ms, volume, last)
        out.append(scan.features())
    return out


def _more_trades(event: Event) -> Event:
    volume, last = event.values
    assert isinstance(last, int)
    return replace(event, values=(volume, last + 1_000))


def _book_events() -> list[Event]:
    rows: list[list[object]] = fx1()["book_tops"]  # type: ignore[assignment]
    return [
        Event(
            int(str(e)),
            "top",
            (Decimal(str(b)), Decimal(str(bq)), Decimal(str(a)), Decimal(str(aq))),
        )
        for e, b, bq, a, aq in rows[:300]
    ]


def _run_proxy(events: Sequence[Event]) -> list[object]:
    proxy = BookTickerProxy()
    out: list[object] = []
    for event in events:
        bid, _, ask, _ = event.values
        assert isinstance(bid, Decimal)
        assert isinstance(ask, Decimal)
        proxy.update(event.at_ms, bid, ask)
        out.append(proxy.spread(event.at_ms))
    return out


def _run_ofi(events: Sequence[Event]) -> list[object]:
    ofi = OrderFlowImbalance(5_000)
    out: list[object] = []
    for event in events:
        bid, bid_qty, ask, ask_qty = event.values
        assert isinstance(bid, Decimal)
        assert isinstance(bid_qty, Decimal)
        assert isinstance(ask, Decimal)
        assert isinstance(ask_qty, Decimal)
        ofi.update(event.at_ms, (bid, bid_qty, ask, ask_qty))
        out.append(ofi.value(event.at_ms))
    return out


# --- the hot-only trade features ----------------------------------------------------------------


def _trade_events() -> list[Event]:
    rows: list[list[object]] = fx1()["agg_trades"]  # type: ignore[assignment]
    return [
        Event(int(str(e)), "trade", (Decimal(str(p)), Decimal(str(q)), not bool(m)))
        for e, _, p, q, m in rows
    ]


def _side(value: object) -> Side:
    return Side.BUY if value else Side.SELL


def _run_trade_flow(events: Sequence[Event]) -> list[object]:
    imbalance = TradeFlowImbalance(10_000)
    out: list[object] = []
    for event in events:
        _, qty, buy = event.values
        assert isinstance(qty, Decimal)
        imbalance.update(event.at_ms, qty, _side(buy))
        out.append(imbalance.value(event.at_ms))
    return out


def _run_vpin(events: Sequence[Event]) -> list[object]:
    vpin = Vpin(Decimal("0.05"), 4)
    out: list[object] = []
    for event in events:
        _, qty, buy = event.values
        assert isinstance(qty, Decimal)
        vpin.update(qty, _side(buy))
        out.append(vpin.value())
    return out


def _run_impact(events: Sequence[Event]) -> list[object]:
    impact = ImpactCoefficient(30)
    out: list[object] = []
    for event in events:
        price, qty, buy = event.values
        assert isinstance(price, Decimal)
        assert isinstance(qty, Decimal)
        impact.mid(event.at_ms, price)
        impact.trade(event.at_ms, price * qty, _side(buy))
        out.append(impact.value(event.at_ms))
    return out


def _run_footprint(events: Sequence[Event]) -> list[object]:
    footprint = FootprintAbsorption(
        AbsorptionParams(window_s=1, baseline_windows=3, multiple=Decimal(2))
    )
    out: list[object] = []
    for event in events:
        price, qty, buy = event.values
        assert isinstance(price, Decimal)
        assert isinstance(qty, Decimal)
        footprint.update(event.at_ms, price, qty, _side(buy))
        out.append(footprint.flag(event.at_ms))
    return out


def _flip_trade(event: Event) -> Event:
    price, qty, buy = event.values
    assert isinstance(price, Decimal)
    assert isinstance(qty, Decimal)
    return replace(event, values=(price * Decimal("1.01"), qty * 7, not buy))


CASES: Final = {
    "mark": (_run_mark, _mark_events, lambda event: _scale(event, 1.5, 0, 2)),
    "open_interest": (_run_oi, _oi_events, lambda event: _scale(event, 2, 0)),
    "forced_flow": (_run_forced, _forced_events, _flip_print),
    "ticker": (_run_ticker, _ticker_events, _more_trades),
    "bookticker_proxy": (_run_proxy, _book_events, lambda event: _scale(event, "1.01", 2)),
    "order_flow_imbalance": (_run_ofi, _book_events, lambda event: _scale(event, 3, 1, 3)),
    "trade_flow_imbalance": (_run_trade_flow, _trade_events, _flip_trade),
    "vpin": (_run_vpin, _trade_events, _flip_trade),
    "impact": (_run_impact, _trade_events, _flip_trade),
    "footprint": (_run_footprint, _trade_events, _flip_trade),
}


@pytest.mark.parametrize("name", sorted(CASES))
def test_no_accumulator_reads_the_future(name: str) -> None:
    run, events, perturb = CASES[name]
    stream = events()
    assert len(stream) >= 8
    assert_no_leak(run, stream, perturb)


def test_the_canary_sees_a_leak() -> None:
    """The canary itself: an accumulator that reads the whole stream is caught."""

    def leaky(events: Sequence[Event]) -> list[object]:
        total = sum((Fraction(str(event.values[0])) for event in events), Fraction(0))
        return [total for _ in events]

    with pytest.raises(AssertionError):
        assert_no_leak(leaky, _oi_events(), lambda event: _scale(event, 2, 0))
