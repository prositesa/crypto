"""Replays of the risk statistics on captured public klines (Phase 4 plan, task R5: VT-09 and
RP1-RP7).

VT-09 replays the volatility of the seven captured coins of 2026-10-15
(``tests/unit/risk/data``, README there) and pins every sigma at 1E-9; each is also checked
against the plan-text oracle of ``stats_support``. The fixtures hold 498 closed 1h bars, so the
method is built with ``min_1h_bars`` and ``corr_1h_min_bars`` 480 (``stats_support.stats_method``
says why).

RP1-RP7 replay the Phase 3 kline captures of 2026-10-10 (``tests/unit/domain/data``, README there),
judged by the exchange clock at the moment each was fetched:

* RP1 Wilder ATR14 = 11.3450008853 on BTCUSDT 1m and 6.2929886222 on XAUUSDT 1h (LIVE
  arithmetic of the Phase 4 testing investigation, ``vol_golden.py``, 50 digits);
* RP2 a flat tape: too short for the statistics, and as a long tape too many zero-range bars;
* RP3 premium-index klines are refused as prices;
* RP4 the forming bar changes the ATR, so it must never be read;
* RP5 too few bars are INSUFFICIENT;
* RP6 the correlation matrix and clusters of the captured coins;
* RP7 the scenario set, its hash, a CVaR and the stress moves of the captured coins.
"""

import dataclasses
import json
from datetime import datetime
from decimal import Decimal
from typing import Any, Final

import pytest

from tests.unit.risk.stats_support import (
    CLOCK,
    DOMAIN_DATA,
    LAST_1H_OPEN,
    SYMBOLS,
    completeness_of,
    make_bar,
    oracle_vol,
    series_of,
    stats_method,
)
from trader_domain.candles import Candle, CandleKind, Timeframe
from trader_domain.contract_family import ContractFamily, ContractVenue, UnderlyingKind
from trader_domain.exchange_models import PositionDirection
from trader_domain.risk_stats import (
    BarClock,
    CoinSeries,
    VolQuality,
    clusters,
    correlation_matrix,
    cvar_used,
    fhs_scenarios,
    stress_move,
    vol_estimate,
    wilder_atr,
)
from trader_domain.venues import InstrumentKey

METHOD: Final = stats_method()
TOLERANCE: Final = Decimal("1E-9")

# VT-09: sigma_now, sigma_ref, sigma_1h, sigma_1d of each captured coin (daily fractions).
CAPTURED_SIGMAS: Final = {
    "BTCUSDT": ("0.018080531616", "0.018834848411", "0.016740341043", "0.018080531616"),
    "ETHUSDT": ("0.026556303760", "0.023309314122", "0.026556303760", "0.023905638558"),
    "SOLUSDT": ("0.030669444166", "0.030179100482", "0.030669444166", "0.029416797076"),
    "AVAXUSDT": ("0.050752423509", "0.052086707312", "0.043423893954", "0.050752423509"),
    "XAUUSDT": ("0.010303181170", "0.010770292397", "0.010303181170", "0.009673985513"),
    "TSLAUSDT": ("0.017780965788", "0.018062612039", "0.017539385157", "0.017780965788"),
    "BTCUSD_PERP": ("0.018258653396", "0.018962935163", "0.016897168195", "0.018258653396"),
}


@pytest.mark.parametrize("symbol", SYMBOLS)
def test_vt09_the_captured_sigmas_replay_at_1e_9(symbol: str) -> None:
    series = series_of(symbol)
    estimate = vol_estimate(series, clock=CLOCK, method=METHOD)
    assert estimate.quality is VolQuality.OK
    got = (estimate.sigma_now, estimate.sigma_ref, estimate.sigma_1h, estimate.sigma_1d)
    for value, pinned in zip(got, CAPTURED_SIGMAS[symbol], strict=True):
        assert value is not None
        assert abs(value - Decimal(pinned)) <= TOLERANCE
    oracle = oracle_vol(
        series.bars_1h,
        series.bars_1d,
        lam_h=0.5 ** (1 / 24),
        lam_d=0.94,
        floor=float(estimate.sigma_floor),
        reference_days=30,
    )
    assert abs(float(got[2] or 0) - oracle.sigma_1h) < 1e-9
    assert abs(float(got[3] or 0) - oracle.sigma_1d) < 1e-9
    assert abs(float(got[1] or 0) - oracle.sigma_ref) < 1e-9
    assert estimate.readings == oracle.readings == 13
    assert not estimate.floored


def test_vt09_a_wrong_lambda_moves_the_sigmas() -> None:
    series = series_of("BTCUSDT")
    other = vol_estimate(
        series, clock=CLOCK, method=stats_method({"risk.inv.vol_half_life_bars": 12})
    )
    assert other.sigma_1h is not None
    assert abs(other.sigma_1h - Decimal(CAPTURED_SIGMAS["BTCUSDT"][2])) > TOLERANCE


# ---------------------------------------------------------------------------------------------
# RP1-RP5: the Phase 3 kline captures
# ---------------------------------------------------------------------------------------------


def _capture(name: str) -> tuple[dict[str, Any], int]:
    document: dict[str, Any] = json.loads((DOMAIN_DATA / name).read_text(encoding="utf-8"))
    fetched = datetime.fromisoformat(document["fetched_utc"])
    return document, int(fetched.timestamp()) * 1000


def _bars(document: dict[str, Any], now_ms: int, *, forming: bool = False) -> tuple[Candle, ...]:
    timeframe, kind = Timeframe(document["interval"]), CandleKind(document["kind"])
    return tuple(
        make_bar(
            document["symbol"], timeframe, row[0], row[1:5], kind=kind, closed=row[6] <= now_ms
        )
        for row in document["rows"]
        if forming or row[6] <= now_ms
    )


@pytest.mark.parametrize(
    ("name", "expected", "bars"),
    [
        ("klines_btcusdt_1m.json", "11.3450008853", 498),
        ("klines_xauusdt_1h.json", "6.2929886222", 98),
    ],
)
def test_rp1_wilder_atr14_on_the_captured_tapes(name: str, expected: str, bars: int) -> None:
    document, now_ms = _capture(name)
    series = _bars(document, now_ms)
    answer = wilder_atr(
        series, timeframe=Timeframe(document["interval"]), clock=BarClock(now_ms, 0)
    )
    assert answer.quality is VolQuality.OK
    assert answer.bars == bars
    assert answer.atr is not None
    assert answer.atr.quantize(Decimal("1E-10")) == Decimal(expected)


@pytest.mark.parametrize("name", ["klines_netusdt_1m_flat.json", "klines_usdbrlusdt_1m_flat.json"])
def test_rp2_a_flat_tape_is_insufficient_or_unreliable_never_a_number(name: str) -> None:
    document, _ = _capture(name)
    rows = document["rows"]
    symbol = document["symbol"]

    def hourly(count: int) -> tuple[Candle, ...]:
        first = LAST_1H_OPEN - (count - 1) * 3_600_000
        return tuple(
            make_bar(symbol, Timeframe.H1, first + i * 3_600_000, rows[i % len(rows)][1:5])
            for i in range(count)
        )

    for count, quality in ((len(rows), VolQuality.INSUFFICIENT), (480, VolQuality.UNRELIABLE)):
        bars = hourly(count)
        series = CoinSeries(
            coin="FLAT",
            key=InstrumentKey(ContractVenue.USD_M, symbol),
            family=ContractFamily.CRYPTO_PERPETUAL,
            underlying=UnderlyingKind.COIN,
            bars_1h=bars,
            bars_1d=(),
            completeness_1h=completeness_of(bars),
        )
        estimate = vol_estimate(series, clock=CLOCK, method=METHOD)
        assert estimate.quality is quality
        assert estimate.sigma_now is None


def test_rp3_premium_index_klines_are_refused_as_prices() -> None:
    document, now_ms = _capture("klines_premium_xauusdt_1h.json")
    bars = _bars(document, now_ms)
    assert any(bar.close < 0 for bar in bars)  # a rate, not a price
    answer = wilder_atr(bars, timeframe=Timeframe.H1, clock=BarClock(now_ms, 0))
    assert answer.quality is VolQuality.UNRELIABLE
    assert answer.atr is None


@pytest.mark.parametrize("name", ["klines_btcusdt_1m.json", "klines_xauusdt_1h.json"])
def test_rp4_the_forming_bar_changes_the_atr_so_it_is_never_read(name: str) -> None:
    document, now_ms = _capture(name)
    timeframe = Timeframe(document["interval"])
    clock = BarClock(now_ms, 0)
    closed = wilder_atr(_bars(document, now_ms), timeframe=timeframe, clock=clock)
    with_forming = _bars(document, now_ms, forming=True)
    assert with_forming[-1].closed is False
    refused = wilder_atr(with_forming, timeframe=timeframe, clock=clock)
    assert refused.quality is VolQuality.INCOMPLETE
    assert refused.atr is None
    # Once that bar has closed (one bar later on the clock) it counts, and the ATR moves.
    later = BarClock(now_ms + timeframe.milliseconds, 0)
    grown = tuple(dataclasses.replace(bar, closed=True) for bar in with_forming)
    moved = wilder_atr(grown, timeframe=timeframe, clock=later)
    assert moved.atr is not None
    assert closed.atr is not None
    assert abs(moved.atr - closed.atr) > Decimal("0.1")
    assert wilder_atr(_bars(document, now_ms), timeframe=timeframe, clock=later).quality is (
        VolQuality.STALE
    )


def test_rp5_too_few_bars_are_insufficient() -> None:
    document, now_ms = _capture("klines_xauusdt_1h.json")
    bars = _bars(document, now_ms)
    clock = BarClock(now_ms, 0)
    assert wilder_atr(bars[-14:], timeframe=Timeframe.H1, clock=clock).quality is VolQuality.OK
    short = wilder_atr(bars[-13:], timeframe=Timeframe.H1, clock=clock)
    assert short.quality is VolQuality.INSUFFICIENT
    assert short.atr is None
    with pytest.raises(ValueError, match="ATR period"):
        wilder_atr(bars, timeframe=Timeframe.H1, clock=clock, period=0)


# ---------------------------------------------------------------------------------------------
# RP6-RP7: correlation, scenarios, CVaR and stress of the captured coins
# ---------------------------------------------------------------------------------------------

BOOK_SYMBOLS: Final = tuple(symbol for symbol in SYMBOLS if symbol != "BTCUSD_PERP")
CAPTURED_RHO: Final = {
    ("AVAX", "BTC"): "0.658638806870",
    ("BTC", "ETH"): "0.883039853699",
    ("BTC", "SOL"): "0.837585664963",
    ("BTC", "XAU"): "0.515109843944",
    ("ETH", "SOL"): "0.850147074431",
    ("TSLA", "XAU"): "0.347216662107",
}
SCENARIO_HASH: Final = "f011a3c5888d2abdcc1b04ddda329301a87362253cf9deb8fd0bed740f0324a6"


def test_rp6_the_captured_matrix_and_clusters() -> None:
    series = [series_of(symbol) for symbol in BOOK_SYMBOLS]
    matrix = correlation_matrix(series, clock=CLOCK, method=METHOD)
    for pair, value in CAPTURED_RHO.items():
        assert abs(matrix.values[pair] - Decimal(value)) <= TOLERANCE
    # LIVE cross-check of the design (techniques, 2026-10-15): AVAX-BTC 0.66 on 1h, BTC-ETH
    # 0.88-0.91; the crypto coins form one cluster at 0.60, gold and Tesla stand alone.
    assert clusters(matrix, threshold=METHOD.cluster_rho) == (
        ("AVAX", "BTC", "ETH", "SOL"),
        ("TSLA",),
        ("XAU",),
    )


def test_rp7_the_captured_scenarios_cvar_and_stress() -> None:
    series = [series_of(symbol) for symbol in BOOK_SYMBOLS]
    sigmas = {s.coin: vol_estimate(s, clock=CLOCK, method=METHOD).sigma_now for s in series}
    scenarios = fhs_scenarios(series, sigmas, clock=CLOCK, method=METHOD)  # type: ignore[arg-type]
    assert scenarios.scenario_set_hash == SCENARIO_HASH
    assert scenarios.short_history == ("TSLA",)
    matrix = correlation_matrix(series, clock=CLOCK, method=METHOD)
    used = cvar_used(
        scenarios,
        matrix,
        {"BTC": Decimal(10_000), "ETH": Decimal(5_000), "TSLA": Decimal(2_000)},
        method=METHOD,
    )
    assert used.fhs.cvar == Decimal("943.18873271")
    assert used.normal_floor == Decimal("996.60729573")
    assert used.addon == Decimal("116.39135710")
    assert used.used == Decimal("1112.99865282")
    moves = {
        s.coin: stress_move(s, PositionDirection.LONG, clock=CLOCK, method=METHOD) for s in series
    }
    assert moves == {
        "BTC": Decimal("0.452"),
        "ETH": Decimal("0.585"),
        "SOL": Decimal("0.360144927537"),
        "AVAX": Decimal("0.703"),
        "XAU": Decimal("0.128973762101"),
        "TSLA": Decimal("0.12"),
    }
