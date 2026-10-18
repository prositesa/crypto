from pathlib import Path

p = Path("tests/unit/risk/test_stats.py")
t = p.read_text(encoding="utf-8")


def rep(old: str, new: str) -> None:
    global t
    assert t.count(old) == 1, old[:70]
    t = t.replace(old, new)


rep(
    "    StressPosition,\n    VolQuality,\n    beta,\n",
    "    StressPosition,\n    VolQuality,\n    aligned_returns,\n    beta,\n",
)
rep(
    """def test_cr02_the_same_coin_is_one_bet_with_rho_one() -> None:""",
    '''def test_cr_a_window_with_exactly_its_minimum_of_returns_is_measured() -> None:
    btc, xau = series_of("BTCUSDT"), series_of("XAUUSDT")
    hourly = len(aligned_returns(btc.bars_1h, xau.bars_1h, timeframe=H1, window=720)[0])
    daily = len(aligned_returns(btc.bars_1d, xau.bars_1d, timeframe=D1, window=180)[0])

    def value(extra_1h: int, extra_1d: int) -> Decimal:
        method = stats_method(
            {
                "risk.inv.corr_1h_min_bars": hourly + extra_1h,
                "risk.inv.corr_1d_min_bars": daily + extra_1d,
            }
        )
        return rho_used(btc, xau, clock=CLOCK, method=method)

    # both windows measured: |rho| of gold and bitcoin, below the 0.5 of a missing pair
    assert value(0, 0) < Decimal("0.5")
    # one return short of a minimum: that window is missing, the 0.5 across groups joins
    assert value(1, 0) == Decimal("0.5")
    assert value(0, 1) == Decimal("0.5")


def test_cr_a_bar_not_flagged_closed_makes_its_window_missing() -> None:
    btc, eth = series_of("BTCUSDT"), series_of("ETHUSDT")
    measured = rho_used(btc, eth, clock=CLOCK, method=METHOD)
    assert measured < Decimal(1)
    bars = list(btc.bars_1h)
    bars[-10] = dataclasses.replace(bars[-10], closed=False)  # an old bar, not the newest
    flagged = series_of("BTCUSDT", bars_1h=tuple(bars))
    assert rho_used(flagged, eth, clock=CLOCK, method=METHOD) == Decimal(1)


def test_cr02_the_same_coin_is_one_bet_with_rho_one() -> None:''',
)
rep(
    """def test_stress_move_takes_the_largest_of_window_crash_and_floor() -> None:""",
    '''def test_the_worst_adverse_move_keeps_the_newest_window_only() -> None:
    closes = [Decimal(100), Decimal(50)] + [Decimal(50)] * 8  # the crash is the oldest pair
    daily = synthetic_bars("XYZUSDT", D1, closes, last_open_ms=LAST_1D_OPEN)
    assert worst_adverse_move(daily, LONG, window=3) == Decimal(0)
    assert worst_adverse_move(daily, LONG, window=9) == Decimal("0.5")


def test_stress_move_takes_the_largest_of_window_crash_and_floor() -> None:''',
)
p.write_bytes(t.encode("utf-8"))
