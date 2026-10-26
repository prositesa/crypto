"""Scan features (task OP7 "Features"): the kline-push state against a float reference on FX-1
(CAPTURED) and FX-3 (SYNTHETIC), the named rules (grid references, baselines before the bar,
warm-up, leakage), the array and poll features, the hot-only flow features against a Fraction
reference, breadth and the carried rows."""

import math
from collections.abc import Callable
from dataclasses import replace
from decimal import ROUND_HALF_EVEN, Context, Decimal, localcontext
from fractions import Fraction
from typing import Any, Final

import pytest

from tests.unit.scanner.oracles import flow_reference as flow
from tests.unit.scanner.oracles.scan_reference import RefFeatures, RefPush, ScanReference
from tests.unit.scanner.support import bar_pushes, calm_bars, fx1, shape_pushes
from trader_domain import scan_features as scan_module
from trader_domain.exchange_models import Side
from trader_domain.scan_features import (
    LN2,
    AbsorptionFlag,
    AbsorptionParams,
    BookTickerProxy,
    FootprintAbsorption,
    ForcedFlowScan,
    ImpactCoefficient,
    KlineFeatures,
    KlinePush,
    MarkScan,
    OpenInterestScan,
    OrderFlowImbalance,
    PushOutcome,
    ScanFeatureParams,
    SymbolScan,
    TickerFeatures,
    TickerScan,
    TradeFlowImbalance,
    Vpin,
    book_imbalance,
    coinm_quote_volume,
    ewma_decay,
    market_breadth,
    merge_features,
    scan_log,
    scan_price,
    scan_rows,
    scan_snapshot,
)
from trader_domain.scan_vocab import FeatureState, ValueLabel

FEATURE_TOLERANCE: Final = 1e-9
"""Explicit tolerance of the float features against the float reference (relative)."""
FEATURES: Final = (
    "r_1s", "r_5s", "r_60s", "r_5m", "r_15m", "vr_5s", "vr_60", "ti_60", "sigma_1m", "z_5s", "z_60",
)  # fmt: skip
MINUTE: Final = 60_000
T0: Final = 1_800_000_000_000
"""A whole minute (SYNTHETIC time axis of the named tests)."""
_Q: Final = Decimal("1E-9")
_CTX: Final = Context(prec=50, rounding=ROUND_HALF_EVEN)


def push(
    timing: tuple[int, int],
    close: Decimal,
    quote: Decimal,
    *,
    taker: Decimal = Decimal(0),
    trades: int = 0,
    closed: bool = False,
) -> KlinePush:
    """One ALTUSDT push at (E, bar open) with cumulative bar values."""
    return KlinePush(
        symbol="ALTUSDT",
        event_ms=timing[0],
        open_ms=timing[1],
        close=close,
        quote_volume=quote,
        taker_buy_quote=taker,
        trades=trades,
        closed=closed,
    )


def warmed(bars: int = 60, *, volume: Decimal = Decimal(60), sigma_min: int = 30) -> SymbolScan:
    """A state warmed by ``bars`` closed bars before T0 (closes +-2 bps around 1.0)."""
    scan = SymbolScan("ALTUSDT", ScanFeatureParams(sigma_min_bars=sigma_min))
    for index in range(bars):
        close = Decimal("1.0002") if index % 2 == 0 else Decimal("0.9998")
        scan.closed_bar(T0 - (bars - index) * MINUTE, close, volume)
    return scan


def features_of(scan: SymbolScan) -> KlineFeatures:
    """The features (there is a push)."""
    value = scan.features()
    assert value is not None
    return value


def _close(product: float | None, reference: float | None) -> bool:
    if product is None or reference is None:
        return product is reference
    return abs(product - reference) <= FEATURE_TOLERANCE * max(abs(reference), 1e-12)


def assert_matches(product: KlineFeatures, reference: RefFeatures) -> None:
    """Every feature within the explicit tolerance of the reference (None where it is None)."""
    for name in FEATURES:
        assert _close(getattr(product, name), getattr(reference, name)), name


def ref_pushes(pushes: list[KlinePush]) -> list[RefPush]:
    """The pushes for the reference."""
    return [
        RefPush(
            p.event_ms,
            p.open_ms,
            float(p.close),
            float(p.quote_volume),
            float(p.taker_buy_quote),
            p.trades,
            p.closed,
        )
        for p in pushes
    ]


# --- the deterministic logarithm and the constants -----------------------------------------


@pytest.mark.parametrize(
    "value",
    [
        1.0,
        1.0000001,
        0.9999999,
        1.0001,
        0.9999,
        0.5,
        2.0,
        1.5,
        0.75,
        1e-30,
        1e30,
        123456.789,
        0.001234,
    ],
)
def test_scan_log_matches_the_natural_logarithm(value: float) -> None:
    expected = math.log(value)
    assert abs(scan_log(value) - expected) <= 4e-16 * max(1.0, abs(expected))


@pytest.mark.parametrize("value", [0.0, -1.0, math.nan, math.inf, 1])
def test_scan_log_refuses_what_has_no_logarithm(value: object) -> None:
    with pytest.raises(ValueError, match=r"finite float|above zero"):
        scan_log(value)  # type: ignore[arg-type]


def test_the_constants_are_the_correctly_rounded_values() -> None:
    assert float(_CTX.ln(Decimal(2))) == LN2
    assert ewma_decay(360) == float(_CTX.exp(-_CTX.ln(Decimal(2)) / 360))
    assert abs(ewma_decay(360) - 2.0 ** (-1.0 / 360)) <= 2e-16
    with pytest.raises(ValueError, match="half_life"):
        ewma_decay(0)


# --- pushes --------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "fields",
    [
        {"close": Decimal(0)},
        {"close": Decimal("NaN")},
        {"quote_volume": Decimal("-1.0")},
        {"taker_buy_quote": Decimal(11)},
        {"open_ms": T0 + 1},
        {"event_ms": T0 - 1},
        {"trades": -1},
        {"closed": 1},
        {"symbol": ""},
        {"close": 1},
    ],
)
def test_a_push_no_exchange_could_send_is_refused(fields: dict[str, Any]) -> None:
    good = push((T0 + 500, T0), Decimal("1.0"), Decimal("10.0"), taker=Decimal("5.0"))
    with pytest.raises(ValueError, match=r"must|exceeds|before|boundary"):
        replace(good, **fields)


def test_stale_rewound_and_foreign_pushes_change_nothing() -> None:
    scan = warmed()
    assert (
        scan.push(push((T0 + 1_500, T0), Decimal("1.0"), Decimal("10.0"))) is PushOutcome.ACCEPTED
    )
    before = features_of(scan)
    assert scan.push(push((T0 + 1_400, T0), Decimal("1.1"), Decimal("20.0"))) is PushOutcome.STALE
    assert scan.push(push((T0 + 2_000, T0), Decimal("1.1"), Decimal("5.0"))) is PushOutcome.REWOUND
    assert features_of(scan) == before
    assert (
        scan.push(push((T0 + 59_999, T0), Decimal("1.0"), Decimal("12.0"), closed=True))
        is PushOutcome.ACCEPTED
    )
    assert scan.push(push((T0 + 60_100, T0), Decimal("1.0"), Decimal("13.0"))) is PushOutcome.STALE
    assert (
        scan.push(push((T0 + 60_200, T0 - MINUTE), Decimal("1.0"), Decimal("13.0")))
        is PushOutcome.STALE
    )
    with pytest.raises(ValueError, match="another symbol"):
        scan.push(
            replace(
                push((T0 + 61_000, T0 + MINUTE), Decimal("1.0"), Decimal("1.0")), symbol="BTCUSDT"
            )
        )


def test_increments_reset_at_a_new_bar_and_fill_the_windows() -> None:
    """dq is the difference of cumulative values within a bar and starts from zero at x = true."""
    scan = warmed(volume=Decimal(60))
    scan.push(
        push((T0 + 58_000, T0), Decimal("1.0"), Decimal("10.0"), taker=Decimal("6.0"), trades=2)
    )
    scan.push(
        push(
            (T0 + 59_500, T0),
            Decimal("1.0"),
            Decimal("25.0"),
            taker=Decimal("20.0"),
            trades=5,
            closed=True,
        )
    )
    scan.push(
        push(
            (T0 + 60_400, T0 + MINUTE),
            Decimal("1.0"),
            Decimal("4.0"),
            taker=Decimal("1.0"),
            trades=1,
        )
    )
    value = features_of(scan)
    # vol(60 s) = 10 + 15 + 4; the new bar's baseline is the 60 bars before it (59 calm + 25)
    baseline = sorted([60.0] * 59 + [25.0])
    median = (baseline[29] + baseline[30]) / 2
    assert value.vr_60 == pytest.approx(29.0 / median, rel=1e-12)
    # vol(5 s) holds seconds 56..60: all three increments, 10 + 15 + 4
    assert value.vr_5s == pytest.approx(29.0 / ((59 * 60.0 + 25.0) / 720), rel=1e-12)
    assert value.ti_60 == pytest.approx((2 * (6.0 + 14.0 + 1.0) - 29.0) / 29.0, rel=1e-12)


def test_window_references_are_the_close_at_the_end_of_the_grid_second() -> None:
    """r_1s compares with the close at the END of the previous second, not the push 1 s before."""
    scan = warmed()
    scan.push(push((T0 + 1_250, T0), Decimal("1.0"), Decimal("1.0")))
    scan.push(push((T0 + 1_750, T0), Decimal("1.1"), Decimal("2.0")))
    scan.push(push((T0 + 2_100, T0), Decimal("1.2"), Decimal("3.0")))
    value = features_of(scan)
    assert value.r_1s == pytest.approx(math.log(1.2 / 1.1), rel=1e-14)
    # 60 s back (second T0 - 58 s) is in the warm-up: the newest bar END at or before it is the
    # bar opening at T0 - 2 min, whose close (1.0002) is kept at its last second (T0 - 61 s)
    assert value.r_60s == pytest.approx(math.log(1.2 / 1.0002), rel=1e-14)


def test_baselines_and_sigma_exclude_the_bar_being_evaluated() -> None:
    """A surge bar's own volume and return never enter its own VR_60 or z_60 (plan 6.6)."""
    scan = warmed(volume=Decimal(60))
    scan.push(push((T0 + 59_000, T0), Decimal("1.05"), Decimal("6000.0"), closed=True))
    value = features_of(scan)
    assert value.vr_60 == pytest.approx(6_000.0 / 60.0, rel=1e-12)
    returns = [math.log(0.9998 / 1.0002), math.log(1.0002 / 0.9998)] * 30
    decay = 2.0 ** (-1.0 / 360)
    weights = [decay**age for age in range(59)]
    sigma = math.sqrt(
        sum(w * r * r for w, r in zip(weights, reversed(returns[:59]), strict=True)) / sum(weights)
    )
    assert value.sigma_1m == pytest.approx(sigma, rel=1e-9)
    assert value.z_60 == pytest.approx(math.log(1.05 / 0.9998) / sigma, rel=1e-9)


def test_features_are_insufficient_data_until_sigma_is_warm() -> None:
    cold = warmed(bars=60, sigma_min=60)
    cold.push(push((T0 + 1_000, T0), Decimal("1.0"), Decimal("1.0")))
    value = features_of(cold)
    assert value.sigma_1m is None
    assert value.z_60 is None
    assert value.state is FeatureState.INSUFFICIENT_DATA
    warm = warmed(bars=61, sigma_min=60)
    warm.push(push((T0 + 1_000, T0), Decimal("1.0"), Decimal("1.0")))
    assert features_of(warm).state is FeatureState.OK
    assert features_of(warm).label is ValueLabel.SCAN_GRADE
    assert SymbolScan("ALTUSDT").features() is None


def test_sigma_never_takes_a_return_across_a_bar_gap() -> None:
    """A bar after a gap adds no return; the next contiguous bar adds its own (decided in the
    hand-off; scan_features keeps the window across the gap)."""
    scan = warmed(bars=60, sigma_min=30)
    assert scan.closed_bar(T0 + MINUTE, Decimal("1.5"), Decimal("60.0"))
    assert scan.closed_bar(T0 + 2 * MINUTE, Decimal("1.5"), Decimal("60.0"))
    scan.push(push((T0 + 3 * MINUTE + 1_000, T0 + 3 * MINUTE), Decimal("1.5"), Decimal("1.0")))
    value = features_of(scan)
    calm = [math.log(0.9998 / 1.0002), math.log(1.0002 / 0.9998)] * 30
    returns = [*calm[:59], 0.0]
    decay = 2.0 ** (-1.0 / 360)
    weights = [decay**age for age in range(len(returns))]
    sigma = math.sqrt(
        sum(w * r * r for w, r in zip(weights, reversed(returns), strict=True)) / sum(weights)
    )
    assert value.sigma_1m == pytest.approx(sigma, rel=1e-9)


def test_a_bar_gap_leaves_the_next_bar_without_a_baseline() -> None:
    scan = warmed()
    scan.push(push((T0 + 2 * MINUTE + 1_000, T0 + 2 * MINUTE), Decimal("1.0"), Decimal("1.0")))
    value = features_of(scan)
    assert value.vr_60 is None
    assert value.sigma_1m is None
    assert value.state is FeatureState.INSUFFICIENT_DATA


def test_closed_bars_fill_close_and_order_the_history() -> None:
    scan = warmed()
    assert scan.closed_bar(T0 - 5 * MINUTE, Decimal("1.0"), Decimal("1.0")) is False
    scan.push(push((T0 + 1_000, T0), Decimal("1.0"), Decimal("5.0")))
    assert scan.closed_bar(T0, Decimal("1.01"), Decimal("80.0")) is True
    assert scan.incomplete_bars == 0
    scan.push(push((T0 + MINUTE + 1_000, T0 + MINUTE), Decimal("1.0"), Decimal("5.0")))
    assert scan.closed_bar(T0 + 3 * MINUTE, Decimal("1.0"), Decimal("9.0")) is True
    assert scan.incomplete_bars == 1
    assert (
        scan.push(push((T0 + 3 * MINUTE + 100, T0 + 3 * MINUTE), Decimal("1.0"), Decimal("9.0")))
        is PushOutcome.STALE
    )
    with pytest.raises(ValueError, match="boundary"):
        scan.closed_bar(T0 + 1, Decimal("1.0"), Decimal("1.0"))


def test_a_missed_closing_push_closes_the_bar_as_incomplete() -> None:
    scan = warmed()
    scan.push(push((T0 + 1_000, T0), Decimal("1.0"), Decimal("5.0")))
    scan.push(push((T0 + MINUTE + 1_000, T0 + MINUTE), Decimal("1.0"), Decimal("1.0")))
    assert scan.incomplete_bars == 1
    assert scan.last_event_ms == T0 + MINUTE + 1_000


def test_perturbing_future_pushes_changes_no_past_feature() -> None:
    """The leakage canary (OP7): every feature at push k depends on pushes up to k only."""
    pushes = shape_pushes("STEP")
    warm = calm_bars("STEP")

    def run(series: list[KlinePush]) -> list[KlineFeatures]:
        scan = SymbolScan("ALTUSDT")
        for open_ms, close, quote in warm:
            scan.closed_bar(open_ms, close, quote)
        out: list[KlineFeatures] = []
        for item in series:
            scan.push(item)
            out.append(features_of(scan))
        return out

    base = run(pushes)
    for cut in (10, 160, 170, len(pushes) - 2):
        changed = pushes[: cut + 1] + [
            replace(
                p,
                close=p.close * Decimal("1.05"),
                quote_volume=p.quote_volume * 3,
                taker_buy_quote=Decimal(0),
            )
            for p in pushes[cut + 1 :]
        ]
        assert run(changed)[: cut + 1] == base[: cut + 1]


# --- goldens against the float reference -----------------------------------------------------


def _compare(
    symbol: str,
    warm: list[tuple[int, Decimal, Decimal]],
    pushes: list[KlinePush],
    params: ScanFeatureParams,
) -> int:
    scan = SymbolScan(symbol, params)
    for open_ms, close, quote in warm:
        scan.closed_bar(open_ms, close, quote)
    reference = ScanReference(
        [(moment, float(close), float(quote)) for moment, close, quote in warm],
        ref_pushes(pushes),
        half_life=params.sigma_half_life_bars,
        sigma_min_bars=params.sigma_min_bars,
    )
    known = 0
    for index, item in enumerate(pushes):
        assert scan.push(item) is PushOutcome.ACCEPTED
        value = features_of(scan)
        assert_matches(value, reference.features(index))
        known += value.state is FeatureState.OK
    return known


def test_fx1_bar_windows_match_the_reference() -> None:
    """FX-1 CAPTURED: 40 symbols x 2 windows of 75 REST bars, one closing push per bar."""
    windows: dict[str, dict[str, dict[str, list[list[object]]]]] = fx1()["k40"]  # type: ignore[assignment]
    params = ScanFeatureParams(sigma_min_bars=30)
    known = 0
    for window in windows.values():
        for symbol, rows in window["rows"].items():
            known += _compare(symbol, [], bar_pushes(symbol, rows), params)
    assert known > 0


def test_fx1_intra_minute_pushes_match_the_reference() -> None:
    """FX-1 CAPTURED: the 29 btcusdt@kline_1m pushes, warmed by the W1 REST bars before them."""
    document = fx1()
    rows: list[list[object]] = document["k40"]["W1"]["rows"]["BTCUSDT"]  # type: ignore[index]
    raw: list[list[object]] = document["kline_pushes"]  # type: ignore[assignment]
    first_open = int(str(raw[0][1]))
    warm = [
        (int(str(r[0])), Decimal(str(r[1])), Decimal(str(r[2])))
        for r in rows
        if int(str(r[0])) < first_open
    ]
    pushes = [
        KlinePush(
            symbol="BTCUSDT",
            event_ms=int(str(e)),
            open_ms=int(str(t)),
            close=Decimal(str(c)),
            quote_volume=Decimal(str(q)),
            taker_buy_quote=Decimal(str(qq)),
            trades=int(str(n)),
            closed=x is True,
        )
        for e, t, c, q, qq, n, x in raw
    ]
    assert sum(p.closed for p in pushes) == 1
    assert _compare("BTCUSDT", warm, pushes, ScanFeatureParams(sigma_min_bars=30)) == len(pushes)


@pytest.mark.parametrize("shape", ["STEP", "RAMP", "SPIKE_REVERT_2S", "THIN_BOOK_PUMP"])
def test_fx3_pushes_match_the_reference(shape: str) -> None:
    """FX-3 SYNTHETIC: the pump shapes after 13 calm hours (every push, default parameters)."""
    pushes = shape_pushes(shape)
    assert _compare("ALTUSDT", calm_bars(shape), pushes, ScanFeatureParams()) == len(pushes)


# --- the arrays and the polls -------------------------------------------------------------------


def test_ticker_rate_comes_from_the_deltas_of_the_last_trade_id() -> None:
    rows: list[list[object]] = fx1()["ticker_rows"]  # type: ignore[assignment]
    scan = TickerScan()
    previous: list[object] | None = None
    for event, symbol, _, quote, last_id, _ in rows:
        if symbol != "BTCUSDT":
            continue
        assert scan.update(int(str(event)), Decimal(str(quote)), int(str(last_id)))
        value = scan.features()
        assert value is not None
        assert value.quote_volume_24h == Decimal(str(quote))
        if previous is None:
            assert value.trades_per_s is None
        else:
            elapsed = (int(str(event)) - int(str(previous[0]))) / 1000
            assert value.trades_per_s == (int(str(last_id)) - int(str(previous[4]))) / elapsed
        previous = [event, symbol, None, quote, last_id]
    assert previous is not None
    assert not scan.update(int(str(previous[0])), Decimal("1.0"), 1)
    assert scan.update(int(str(previous[0])) + 1, Decimal("1.0"), 1)
    assert scan.features() is not None
    assert scan.features().trades_per_s is None  # type: ignore[union-attr]
    assert TickerScan().features() is None


def test_coin_m_volume_is_converted_from_contracts() -> None:
    rows: list[list[object]] = fx1()["ticker_rows"]  # type: ignore[assignment]
    coin_m = [row for row in rows if row[1] == "BTCUSD_PERP"]
    assert coin_m
    contracts = Decimal(str(coin_m[0][2]))
    assert coinm_quote_volume(contracts, Decimal("100.0")) == contracts * Decimal(100)
    with pytest.raises(ValueError, match="contract_size"):
        coinm_quote_volume(contracts, Decimal("0.0"))


def test_mark_features_basis_funding_and_time_to_funding() -> None:
    rows: list[list[object]] = fx1()["mark_rows"]  # type: ignore[assignment]
    scan = MarkScan()
    for event, symbol, p, i, r, funding_at in rows:
        if symbol != "BTCUSDT":
            continue
        assert scan.update(
            int(str(event)), Decimal(str(p)), Decimal(str(i)), float(str(r)), int(str(funding_at))
        )
        value = scan.features(int(str(event)) + 250)
        assert value is not None
        assert value.basis_bps == pytest.approx(
            (float(str(p)) / float(str(i)) - 1) * 10_000, rel=1e-12
        )
        assert value.funding_rate == float(str(r))
        assert value.funding_rate_change_1h is None
        assert value.funding_in_ms == int(str(funding_at)) - int(str(event)) - 250
    synthetic = MarkScan()
    synthetic.update(T0, Decimal("100.0"), Decimal("100.0"), 0.0001, T0 + 7_200_000)
    synthetic.update(T0 + 3_600_000, Decimal("101.0"), Decimal("100.0"), 0.0003, T0 + 7_200_000)
    value = synthetic.features(T0 + 8_000_000)
    assert value is not None
    assert value.funding_rate_change_1h == pytest.approx(0.0002, rel=1e-12)
    assert value.basis_bps == pytest.approx(100.0, rel=1e-12)
    assert value.funding_in_ms == 0
    assert not synthetic.update(T0, Decimal("1.0"), Decimal("1.0"), 0.0, T0)
    # a now before the newest row (the exchange E leads the corrected clock) reads at that row
    skewed = synthetic.features(T0)
    assert skewed is not None
    assert skewed.funding_in_ms == 3_600_000
    assert skewed.funding_rate_change_1h == value.funding_rate_change_1h


def test_the_bookticker_spread_is_a_proxy_with_its_age() -> None:
    proxy = BookTickerProxy()
    assert proxy.spread(T0) is None
    assert proxy.update(T0, Decimal("99.0"), Decimal("101.0"))
    value = proxy.spread(T0 + 4_000)
    assert value is not None
    assert value.spread_bps == pytest.approx(200.0, rel=1e-12)
    assert value.age_ms == 4_000
    assert value.label is ValueLabel.PROXY
    assert not proxy.update(T0 + 1, Decimal("101.0"), Decimal("99.0"))
    assert not proxy.update(T0, Decimal("99.0"), Decimal("101.0"))


def test_forced_flow_sums_each_side_over_10_and_60_seconds() -> None:
    rows: list[list[object]] = fx1()["force_orders"]  # type: ignore[assignment]
    scan = ForcedFlowScan()
    sells = buys = Decimal(0)
    for event, _, side, average, filled, _ in rows:
        volume = Decimal(str(average)) * Decimal(str(filled))
        assert scan.update(int(str(event)), Side(str(side)), volume)
        if side == "SELL":
            sells += volume
        else:
            buys += volume
    last = max(int(str(row[0])) for row in rows)
    value = scan.flow(last)
    assert value.label is ValueLabel.SAMPLE
    assert value.forced_sell_quote_60s == pytest.approx(sells, rel=Decimal("1e-12"))
    assert value.forced_buy_quote_60s == pytest.approx(buys, rel=Decimal("1e-12"))
    synthetic = ForcedFlowScan()
    synthetic.update(T0, Side.SELL, Decimal("100.0"))
    synthetic.update(T0 + 50_000, Side.BUY, Decimal("7.0"))
    later = synthetic.flow(T0 + 55_000)
    assert (later.forced_sell_quote_10s, later.forced_sell_quote_60s) == (Decimal(0), Decimal(100))
    assert (later.forced_buy_quote_10s, later.forced_buy_quote_60s) == (Decimal(7), Decimal(7))
    gone = synthetic.flow(T0 + 60_000)
    assert gone.forced_sell_quote_60s == 0.0
    assert not synthetic.update(T0 + 1, Side.SELL, Decimal("1.0"))
    with pytest.raises(ValueError, match="BUY or SELL"):
        synthetic.update(T0 + 60_000, Side.UNKNOWN, Decimal("1.0"))
    assert synthetic.flow(T0) == synthetic.flow(T0 + 50_000)


def test_the_flow_windows_are_half_open() -> None:
    """(now - w, now]: a print or a trade exactly w old is out of the window."""
    forced = ForcedFlowScan()
    forced.update(T0, Side.SELL, Decimal("100.0"))
    edge = forced.flow(T0 + 10_000)
    assert (edge.forced_sell_quote_10s, edge.forced_sell_quote_60s) == (Decimal(0), Decimal(100))
    assert forced.flow(T0 + 9_999).forced_sell_quote_10s == 100.0
    assert forced.flow(T0 + 60_000).forced_sell_quote_60s == 0.0
    inside = TradeFlowImbalance(5_000)
    inside.update(T0, Decimal(1), Side.BUY)
    assert inside.value(T0 + 4_999) == Decimal(1)
    assert inside.value(T0 + 5_000) is None
    imbalance = TradeFlowImbalance(5_000)
    imbalance.update(T0, Decimal(1), Side.BUY)
    imbalance.update(T0 + 5_000, Decimal(1), Side.SELL)
    assert imbalance.value(T0 + 5_000) == Decimal(-1)


def test_open_interest_change_over_5_minutes_and_1_hour_with_its_age() -> None:
    scan = OpenInterestScan()
    assert scan.change(T0) is None
    scan.update(T0, Decimal("1000.0"))
    scan.update(T0 + 3_000_000, Decimal("1100.0"))
    scan.update(T0 + 3_000_500, Decimal("1150.0"))
    scan.update(T0 + 3_300_000, Decimal("1200.0"))
    scan.update(T0 + 3_600_000, Decimal("1260.0"))
    value = scan.change(T0 + 3_605_000)
    assert value is not None
    assert value.age_ms == 5_000
    assert value.change_5m == pytest.approx(1260.0 / 1200.0 - 1, rel=1e-12)
    assert value.change_1h == pytest.approx(1260.0 / 1000.0 - 1, rel=1e-12)
    young = OpenInterestScan()
    young.update(T0, Decimal("1.0"))
    first = young.change(T0)
    assert first is not None
    assert (first.change_5m, first.change_1h) == (None, None)
    assert not young.update(T0, Decimal("2.0"))
    assert young.change(T0 - 5_000) == first  # a skewed now reads age 0


def _newest_at_or_before[Number](
    last_of_minute: dict[int, tuple[int, Number]], target: int
) -> tuple[int, Number] | None:
    """Brute force over the LAST row of each minute (every minute of these feeds has rows, so the
    answer is in one of the four minutes up to the target's): the newest at or before
    ``target``."""
    minute = target // MINUTE
    kept = [
        row
        for row in (last_of_minute.get(minute - lag) for lag in range(4))
        if row is not None and row[0] <= target
    ]
    return max(kept) if kept else None


def test_the_one_hour_changes_hold_on_continuous_feeds() -> None:
    """Review round 2: on the 1 s mark array and on jittered 60 s OI polls the 1 h change is
    always formed after the first hour (61 kept minutes missed the reference almost always)."""
    mark = MarkScan()
    rows: dict[int, tuple[int, float]] = {}
    missing = 0
    for second in range(2 * 3600):
        moment = T0 + second * 1_000 + 250
        rate = 0.0001 + second * 1e-9
        rows[moment // MINUTE] = (moment, rate)
        assert mark.update(moment, Decimal("100.0"), Decimal("100.0"), rate, T0 + 8 * 3_600_000)
        if second < 3_662:
            continue
        value = mark.features(moment)
        assert value is not None
        reference = _newest_at_or_before(rows, moment - 3_600_000)
        assert reference is not None
        assert moment - 3_600_000 - reference[0] < 120_000
        if value.funding_rate_change_1h is None:
            missing += 1
            continue
        assert value.funding_rate_change_1h == rate - reference[1]
    assert missing == 0
    polls = OpenInterestScan()
    polled: dict[int, tuple[int, Decimal]] = {}
    for minute in range(130):
        moment = T0 + minute * MINUTE + 10_000 + (minute * 7_919) % 4_001 - 2_000
        polled[moment // MINUTE] = (moment, Decimal(1000) + minute)
        assert polls.update(moment, Decimal(1000) + minute)
        if minute < 62:
            continue
        change = polls.change(moment)
        assert change is not None
        assert change.change_1h is not None
        base = _newest_at_or_before(polled, moment - 3_600_000)
        assert base is not None
        assert change.change_1h == float(Fraction(1000 + minute) / Fraction(base[1])) - 1.0


def test_a_change_needs_a_reference_near_its_target() -> None:
    """A reference more than 2 min before E - w gives None, never a change over a longer window."""
    polls = OpenInterestScan()
    polls.update(T0, Decimal("1000.0"))
    polls.update(T0 + 3_600_000 + 119_999, Decimal("1100.0"))
    near = polls.change(T0 + 3_600_000 + 119_999)
    assert near is not None
    assert near.change_1h == pytest.approx(0.1, rel=1e-12)
    polls.update(T0 + 3_600_000 + 120_000, Decimal("1200.0"))
    far = polls.change(T0 + 3_600_000 + 120_000)
    assert far is not None
    assert far.change_1h is None
    assert far.change_5m is None


# --- hot-only flow features against the Fraction reference ------------------------------------


def dec(value: Fraction) -> Decimal:
    """An exact decimal Fraction as a Decimal."""
    return _CTX.divide(Decimal(value.numerator), Decimal(value.denominator))


def _q(value: Fraction | None) -> Decimal | None:
    if value is None:
        return None
    return (_CTX.divide(Decimal(value.numerator), Decimal(value.denominator))).quantize(
        _Q, rounding=ROUND_HALF_EVEN
    )


def _trades() -> list[flow.Trade]:
    rows: list[list[object]] = fx1()["agg_trades"]  # type: ignore[assignment]
    return [
        flow.Trade(int(str(e)), Fraction(str(p)), Fraction(str(q)), not bool(m))
        for e, _, p, q, m in rows
    ]


def test_trade_flow_and_vpin_match_the_reference_on_fx1() -> None:
    trades = _trades()
    imbalance = TradeFlowImbalance(10_000)
    bucket = Fraction(1, 10)
    vpin = Vpin(Decimal("0.1"), 5)
    for index, trade in enumerate(trades):
        side = Side.BUY if trade.taker_buy else Side.SELL
        imbalance.update(trade.event_ms, dec(trade.qty), side)
        vpin.update(dec(trade.qty), side)
        assert imbalance.value(trade.event_ms) == _q(
            flow.trade_flow(trades[: index + 1], trade.event_ms, 10_000)
        )
        assert vpin.value() == _q(flow.vpin(trades[: index + 1], bucket, 5))
    assert vpin.value() is not None


def test_order_flow_imbalance_matches_the_reference_on_fx1() -> None:
    rows: list[list[object]] = fx1()["book_tops"]  # type: ignore[assignment]
    tops = [
        (int(str(e)), Fraction(str(b)), Fraction(str(bq)), Fraction(str(a)), Fraction(str(aq)))
        for e, b, bq, a, aq in rows[:400]
    ]
    ofi = OrderFlowImbalance(5_000)
    for index, top in enumerate(tops):
        ofi.update(top[0], (dec(top[1]), dec(top[2]), dec(top[3]), dec(top[4])))
        if index % 37 == 0:
            assert ofi.value(top[0]) == _q(flow.ofi(tops[: index + 1], top[0], 5_000))
    assert ofi.value(tops[-1][0]) is not None


def test_impact_coefficient_matches_the_reference_on_fx1() -> None:
    trades = _trades()
    rows: list[list[object]] = fx1()["book_tops"]  # type: ignore[assignment]
    mids = [(int(str(e)), (Fraction(str(b)) + Fraction(str(a))) / 2) for e, b, _, a, _ in rows]
    start, end = trades[0].event_ms, trades[-1].event_ms
    events: list[tuple[int, int, object]] = [(t.event_ms, 1, t) for t in trades]
    events += [(moment, 0, mid) for moment, mid in mids if start <= moment <= end]
    events.sort(key=lambda event: (event[0], event[1]))
    impact = ImpactCoefficient(30)
    used_trades: list[tuple[int, Fraction, bool]] = []
    used_mids: list[tuple[int, Fraction]] = []
    checked = 0
    for moment, kind, item in events:
        if kind == 1 and isinstance(item, flow.Trade):
            impact.trade(
                moment, dec(item.price * item.qty), Side.BUY if item.taker_buy else Side.SELL
            )
            used_trades.append((moment, item.price * item.qty, item.taker_buy))
        elif isinstance(item, Fraction):
            impact.mid(moment, Decimal(item.numerator) / Decimal(item.denominator))
            used_mids.append((moment, item))
        if len(used_trades) % 10 == 0:
            expected = _q(flow.impact(used_trades, used_mids, moment + 1_000, 30))
            assert impact.value(moment + 1_000) == expected
            checked += expected is not None
    assert checked > 0


def test_book_imbalance_matches_the_reference_after_the_spoof_flag() -> None:
    depth: list[dict[str, list[list[str]]]] = fx1()["depth20"]  # type: ignore[assignment]
    for snapshot in depth:
        bids = [(Decimal(p), Decimal(q)) for p, q in snapshot["b"]]
        asks = [(Decimal(p), Decimal(q)) for p, q in snapshot["a"]]
        flagged = frozenset({bids[0][0], asks[2][0]})
        for marks in (frozenset[Decimal](), flagged):
            got = book_imbalance(bids, asks, half_distance_bps=Decimal(5), flagged_prices=marks)
            expected = flow.book_imbalance(
                [(Fraction(p), Fraction(q)) for p, q in bids],
                [(Fraction(p), Fraction(q)) for p, q in asks],
                Fraction(5),
                frozenset(Fraction(p) for p in marks),
            )
            assert got == _q(expected)
    with pytest.raises(ValueError, match="best first"):
        book_imbalance(
            [(Decimal(1), Decimal(1)), (Decimal(2), Decimal(1))],
            [(Decimal(3), Decimal(1))],
            half_distance_bps=Decimal(1),
        )
    assert book_imbalance([], [(Decimal(3), Decimal(1))], half_distance_bps=Decimal(1)) is None


def test_footprint_absorption_matches_the_reference() -> None:
    def trade(moment: int, price: str, qty: str, *, buy: bool) -> flow.Trade:
        return flow.Trade(moment, Fraction(price), Fraction(qty), buy)

    script = [
        trade(T0 + second * 1_000 + 10, "100", "1", buy=second % 2 == 0) for second in range(6)
    ]
    script += [
        trade(T0 + 6_100, "100", "5", buy=False),
        trade(T0 + 6_500, "100.1", "4", buy=False),
        trade(T0 + 7_200, "100", "1", buy=True),
        trade(T0 + 9_300, "100", "1", buy=True),
    ]
    footprint = FootprintAbsorption(
        AbsorptionParams(window_s=1, baseline_windows=5, multiple=Decimal(3))
    )
    flags = []
    for index, item in enumerate(script):
        footprint.update(
            item.event_ms, dec(item.price), dec(item.qty), Side.BUY if item.taker_buy else Side.SELL
        )
        for later in (0, 1_000, 2_000):
            moment = item.event_ms + later
            expected = flow.footprint(script[: index + 1], 1, 5, Fraction(3), moment)
            assert footprint.flag(moment).value == expected
            flags.append(expected)
    assert AbsorptionFlag.SELL_ABSORBED.value in flags


def test_the_footprint_flag_never_outlives_its_window() -> None:
    """Review round 2: the flag is read at a time; the window that absorbed is flagged while it is
    the last one that ended, and NONE once a later (here empty) window has ended."""
    footprint = FootprintAbsorption(
        AbsorptionParams(window_s=1, baseline_windows=3, multiple=Decimal(3))
    )
    for second in range(3):
        footprint.update(T0 + second * 1_000, Decimal(100), Decimal(1), Side.SELL)
    footprint.update(T0 + 3_100, Decimal(100), Decimal(5), Side.SELL)
    assert footprint.flag(T0 + 3_500) is AbsorptionFlag.NONE
    assert footprint.flag(T0 + 4_000) is AbsorptionFlag.SELL_ABSORBED
    assert footprint.flag(T0 + 4_999) is AbsorptionFlag.SELL_ABSORBED
    assert footprint.flag(T0 + 5_000) is AbsorptionFlag.NONE
    assert footprint.flag(T0 + 3_600_000) is AbsorptionFlag.NONE
    footprint.update(T0 + 4_200, Decimal(100), Decimal(1), Side.BUY)
    assert footprint.flag(T0 + 4_500) is AbsorptionFlag.SELL_ABSORBED
    assert footprint.flag(T0) is AbsorptionFlag.SELL_ABSORBED  # a skewed now reads at the trade


def test_the_footprint_normal_counts_empty_windows_as_zero() -> None:
    """T036 (hand-off item 7): one sell window then four empty ones make a normal of 1/5, so a
    sell of 1 is five times normal (absorbed at k = 3); ignoring the empty windows would make the
    normal 1 and the flag NONE."""
    footprint = FootprintAbsorption(
        AbsorptionParams(window_s=1, baseline_windows=5, multiple=Decimal(3))
    )
    footprint.update(T0, Decimal(100), Decimal(1), Side.SELL)
    footprint.update(T0 + 5_000, Decimal(100), Decimal(1), Side.SELL)
    assert footprint.flag(T0 + 6_000) is AbsorptionFlag.SELL_ABSORBED
    script = [
        flow.Trade(T0, Fraction(100), Fraction(1), taker_buy=False),
        flow.Trade(T0 + 5_000, Fraction(100), Fraction(1), taker_buy=False),
    ]
    assert flow.footprint(script, 1, 5, Fraction(3), T0 + 6_000) == "SELL_ABSORBED"


def test_hot_accumulators_refuse_out_of_order_events_and_unknown_sides() -> None:
    imbalance = TradeFlowImbalance(1_000)
    imbalance.update(T0, Decimal(1), Side.BUY)
    with pytest.raises(ValueError, match="E order"):
        imbalance.update(T0 - 1, Decimal(1), Side.BUY)
    with pytest.raises(ValueError, match="BUY or SELL"):
        imbalance.update(T0, Decimal(1), Side.UNKNOWN)
    impact = ImpactCoefficient(10)
    impact.mid(T0 + 2_000, Decimal(1))
    with pytest.raises(ValueError, match="E order"):
        impact.trade(T0, Decimal(1), Side.BUY)
    with pytest.raises(ValueError, match="bucket_volume"):
        Vpin(Decimal(0), 1)
    with pytest.raises(ValueError, match="window_ms"):
        OrderFlowImbalance(0)


# --- cross-section and rows ---------------------------------------------------------------------


def _row(
    symbol: str, as_of: int, r_15m: float | None, state: FeatureState = FeatureState.OK
) -> KlineFeatures:
    return KlineFeatures(
        symbol=symbol, as_of_ms=as_of, bar_open_ms=as_of - as_of % MINUTE,
        close=Decimal(1), r_1s=0.0,
        r_5s=0.0, r_60s=0.0, r_5m=0.0, r_15m=r_15m, vr_5s=1.0, vr_60=1.0, ti_60=0.0, sigma_1m=0.001,
        z_5s=0.0, z_60=0.0, state=state,
    )  # fmt: skip


def test_breadth_counts_rising_and_falling_pairs() -> None:
    rows = [_row("A", T0, 0.01), _row("B", T0, -0.02), _row("C", T0, 0.0), _row("D", T0, None)]
    value = market_breadth(rows)
    assert (value.rising, value.falling, value.known) == (1, 1, 3)
    assert value.share_rising == Fraction(1, 3)
    assert market_breadth([]).share_rising is None


def test_an_unchanged_symbol_is_carried_with_its_age() -> None:
    """M10-28: a symbol without a new push keeps its row, older, never dropped."""
    previous = {"AAAUSDT": _row("AAAUSDT", T0, 0.01), "BBBUSDT": _row("BBBUSDT", T0, 0.02)}
    merged = merge_features(previous, {"BBBUSDT": _row("BBBUSDT", T0 + 5_000, 0.03)})
    assert list(merged) == ["AAAUSDT", "BBBUSDT"]
    assert merged["AAAUSDT"] == previous["AAAUSDT"]
    rows = scan_rows(merged, T0 + 6_000)
    assert [(row.symbol, row.age_ms, row.fresh) for row in rows] == [
        ("AAAUSDT", 6_000, True),
        ("BBBUSDT", 1_000, True),
    ]
    with pytest.raises(ValueError, match="older"):
        merge_features(merged, {"AAAUSDT": _row("AAAUSDT", T0 - 1, 0.0)})
    with pytest.raises(ValueError, match="key"):
        merge_features(merged, {"AAAUSDT": _row("BBBUSDT", T0 + 9_000, 0.0)})


def test_a_stale_or_insufficient_row_is_never_fresh() -> None:
    """M10-25: a row older than its bound, or not OK, is not fresh."""
    latest = {
        "OLDUSDT": _row("OLDUSDT", T0, 0.0),
        "COLDUSDT": _row("COLDUSDT", T0 + 89_000, 0.0, FeatureState.INSUFFICIENT_DATA),
        "NEWUSDT": _row("NEWUSDT", T0 + 89_000, 0.0),
    }
    rows = {row.symbol: row for row in scan_rows(latest, T0 + 90_001)}
    assert rows["OLDUSDT"].age_ms == 90_001
    assert not rows["OLDUSDT"].fresh
    assert not rows["COLDUSDT"].fresh
    assert rows["NEWUSDT"].fresh
    assert {row.symbol: row.fresh for row in scan_rows(latest, T0 + 90_000)}["OLDUSDT"]
    # a row stamped after now (its E leads the corrected clock) has age 0; nothing raises
    skewed = {row.symbol: row for row in scan_rows(latest, T0)}
    assert (skewed["NEWUSDT"].age_ms, skewed["NEWUSDT"].fresh) == (0, True)
    assert not skewed["COLDUSDT"].fresh


def test_the_snapshot_counts_only_fresh_rows_in_its_breadth() -> None:
    latest = {
        "OLDUSDT": _row("OLDUSDT", T0, 0.05),
        "NEWUSDT": _row("NEWUSDT", T0 + 89_000, -0.01),
        "UPUSDT": _row("UPUSDT", T0 + 89_000, 0.02),
    }
    snapshot = scan_snapshot(latest, T0 + 90_001)
    assert snapshot.as_of_ms == T0 + 90_001
    assert [row.symbol for row in snapshot.rows] == ["NEWUSDT", "OLDUSDT", "UPUSDT"]
    assert (snapshot.breadth.rising, snapshot.breadth.falling, snapshot.breadth.known) == (1, 1, 2)
    assert snapshot.label is ValueLabel.SCAN_GRADE


def test_exact_price_and_sub_double_cumulative_increments_survive() -> None:
    """A tiny positive dq must not disappear beside a large cumulative quote amount."""
    scan = warmed(volume=Decimal(1))
    price = Decimal("12345678901234567.123456789")
    first = Decimal(10000000000000000)
    second = Decimal("10000000000000000.000000001")
    assert scan.push(push((T0 + 1_000, T0), price, first)) is PushOutcome.ACCEPTED
    assert scan.push(push((T0 + 7_000, T0), price, second)) is PushOutcome.ACCEPTED
    value = features_of(scan)
    assert value.close == price
    # The first push has left vol(5s); the exact increment is 1E-9, baseline mean5 is 1/12.
    assert value.vr_5s == pytest.approx(1.2e-8, rel=1e-12)
    assert scan.push(push((T0 + 7_001, T0), price, first)) is PushOutcome.REWOUND
    assert features_of(scan) == value


@pytest.mark.parametrize("field", ["close", "quote_volume", "taker_buy_quote"])
def test_binary_float_dimensional_inputs_are_refused(field: str) -> None:
    good = push((T0, T0), Decimal(1), Decimal(10), taker=Decimal(5))
    invalid: dict[str, Any] = {field: 1.0}
    with pytest.raises(ValueError, match="finite Decimal"):
        replace(good, **invalid)


def test_exact_quote_products_ignore_ambient_decimal_precision() -> None:
    with localcontext(Context(prec=4)):
        got = coinm_quote_volume(Decimal("12345678901234567.89"), Decimal("0.000000001"))
    assert got == Decimal("12345678.90123456789")


def test_quote_flow_totals_keep_sub_double_amounts_at_low_precision() -> None:
    scan = ForcedFlowScan()
    with localcontext(Context(prec=4)):
        scan.update(T0, Side.SELL, Decimal(10000000000000000))
        scan.update(T0 + 1, Side.SELL, Decimal("0.000000001"))
        value = scan.flow(T0 + 1)
    assert value.forced_sell_quote_10s == Decimal("10000000000000000.000000001")
    assert value.forced_sell_quote_60s == Decimal("10000000000000000.000000001")


# The shared exchange/Candle envelope applies to raw values, not derived totals.
RAW_BOUND_CASES: Final[tuple[tuple[str, Callable[[Decimal], object]], ...]] = (
    ("push_close", lambda value: push((T0, T0), value, Decimal(1))),
    ("push_quote", lambda value: push((T0, T0), Decimal(1), value)),
    ("push_taker", lambda value: push((T0, T0), Decimal(1), Decimal(1), taker=value)),
    ("feature_close", lambda value: replace(_row("ALTUSDT", T0, 0.0), close=value)),
    ("closed_bar_close", lambda value: SymbolScan("ALTUSDT").closed_bar(T0, value, Decimal(1))),
    ("closed_bar_quote", lambda value: SymbolScan("ALTUSDT").closed_bar(T0, Decimal(1), value)),
    ("contract_count", lambda value: coinm_quote_volume(value, Decimal(1))),
    ("contract_size", lambda value: coinm_quote_volume(Decimal(1), value)),
    (
        "ticker_feature_quote",
        lambda value: TickerFeatures(as_of_ms=T0, quote_volume_24h=value, trades_per_s=None),
    ),
    ("ticker_quote", lambda value: TickerScan().update(T0, value, 1)),
    ("mark_price", lambda value: MarkScan().update(T0, value, Decimal(1), 0.0, T0)),
    ("index_price", lambda value: MarkScan().update(T0, Decimal(1), value, 0.0, T0)),
    ("best_bid", lambda value: BookTickerProxy().update(T0, value, Decimal(2))),
    ("best_ask", lambda value: BookTickerProxy().update(T0, Decimal(1), value)),
    ("forced_quote", lambda value: ForcedFlowScan().update(T0, Side.SELL, value)),
    ("open_interest", lambda value: OpenInterestScan().update(T0, value)),
    (
        "book_price",
        lambda value: book_imbalance(
            [(value, Decimal(1))], [(Decimal(2), Decimal(1))], half_distance_bps=Decimal(5)
        ),
    ),
    (
        "book_qty",
        lambda value: book_imbalance(
            [(Decimal(1), value)], [(Decimal(2), Decimal(1))], half_distance_bps=Decimal(5)
        ),
    ),
    (
        "top_value",
        lambda value: OrderFlowImbalance(1000).update(
            T0, (value, Decimal(1), Decimal(2), Decimal(1))
        ),
    ),
    ("trade_flow_qty", lambda value: TradeFlowImbalance(1000).update(T0, value, Side.BUY)),
    ("impact_quote", lambda value: ImpactCoefficient(10).trade(T0, value, Side.BUY)),
    ("impact_mid", lambda value: ImpactCoefficient(10).mid(T0, value)),
    ("vpin_trade_qty", lambda value: Vpin(Decimal(1), 1).update(value, Side.BUY)),
    (
        "footprint_price",
        lambda value: FootprintAbsorption(
            AbsorptionParams(window_s=1, baseline_windows=1, multiple=Decimal(2))
        ).update(T0, value, Decimal(1), Side.BUY),
    ),
    (
        "footprint_qty",
        lambda value: FootprintAbsorption(
            AbsorptionParams(window_s=1, baseline_windows=1, multiple=Decimal(2))
        ).update(T0, Decimal(1), value, Side.BUY),
    ),
    ("scan_price", scan_price),
)


def guard_unbounded_fraction_conversion(monkeypatch: pytest.MonkeyPatch) -> None:
    """Bounded values/zero setup may convert; an oversized Decimal must never do so."""
    original = Fraction

    def guarded(value: int | Decimal | Fraction = 0) -> Fraction:
        # Independently spell the existing envelope so a broken/loosened source
        # normalizer can never make this negative fixture allocate a huge integer.
        if isinstance(value, Decimal) and (
            not value.is_finite()
            or len(value.as_tuple().digits) > 40
            or abs(value.adjusted()) > 30
        ):
            pytest.fail("an unbounded source Decimal reached Fraction conversion")
        return original(value)

    monkeypatch.setattr(scan_module, "Fraction", guarded)


@pytest.mark.parametrize(
    "make", [case[1] for case in RAW_BOUND_CASES], ids=[case[0] for case in RAW_BOUND_CASES]
)
def test_every_raw_market_entry_refuses_before_unbounded_fraction(
    monkeypatch: pytest.MonkeyPatch, make: Callable[[Decimal], object]
) -> None:
    guard_unbounded_fraction_conversion(monkeypatch)
    with pytest.raises(ValueError, match="normalized decimal bounds"):
        make(Decimal("1E31"))


@pytest.mark.parametrize(
    "value",
    [
        Decimal("1." + "2" * 40),
        Decimal("1E31"),
        Decimal("1E-31"),
        Decimal("1." + "2" * 10_000),
        Decimal("1E1000000000"),
        Decimal("1E-1000000000"),
        Decimal("0E1000000000"),
        Decimal("0E-1000000000"),
    ],
    ids=[
        "digits41",
        "exp31",
        "exp_minus31",
        "digits10001",
        "huge_exp",
        "huge_negative_exp",
        "huge_zero_exp",
        "huge_zero_negative_exp",
    ],
)
def test_oversized_coefficients_and_compact_exponents_never_expand_to_fractions(
    monkeypatch: pytest.MonkeyPatch, value: Decimal
) -> None:
    guard_unbounded_fraction_conversion(monkeypatch)
    with pytest.raises(ValueError, match="normalized decimal bounds"):
        coinm_quote_volume(value, Decimal(1))


@pytest.mark.parametrize(
    ("value", "positive"),
    [
        (Decimal(0), False),
        (Decimal("0E30"), False),
        (Decimal("0E-30"), False),
        (Decimal("1." + "2" * 39), True),
        (Decimal("1E30"), True),
        (Decimal("1E-30"), True),
    ],
    ids=["zero", "zero_exp30", "zero_exp_minus30", "digits40", "exp30", "exp_minus30"],
)
def test_existing_source_bounds_are_inclusive_and_do_not_round(
    value: Decimal, positive: bool
) -> None:
    close = value if positive else Decimal(1)
    item = push((T0, T0), close, value)
    assert item.quote_volume.as_tuple() == value.as_tuple()
    assert item.close.as_tuple() == close.as_tuple()
    scan = SymbolScan("ALTUSDT")
    assert scan.push(item) is PushOutcome.ACCEPTED
    assert features_of(scan).close == close


def test_derived_exact_amounts_are_not_reclassified_as_new_raw_inputs() -> None:
    assert coinm_quote_volume(Decimal("1E30"), Decimal("1E30")) == Decimal("1E60")
    scan = ForcedFlowScan()
    scan.update(T0, Side.SELL, Decimal("9E30"))
    scan.update(T0 + 1, Side.SELL, Decimal("9E30"))
    assert scan.flow(T0 + 1).forced_sell_quote_10s == Decimal("1.8E31")
