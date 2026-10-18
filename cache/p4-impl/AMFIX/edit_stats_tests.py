from pathlib import Path

p = Path("tests/unit/risk/test_stats.py")
t = p.read_text(encoding="utf-8")


def rep(old: str, new: str) -> None:
    global t
    assert t.count(old) == 1, old[:70]
    t = t.replace(old, new)


rep(
    """def test_fhs_scenario_uses_the_sigma_known_the_day_before_and_the_floor() -> None:""",
    """def test_fhs_scenario_uses_the_sigma_known_the_day_before() -> None:""",
)
rep(
    """    for value in returns[20:]:
        z = value / max(math.sqrt(level), 0.005)
        expected.append(max(-0.99, z * 0.02))""",
    """    for value in returns[20:]:
        z = value / math.sqrt(level)  # plan R5: sigma_(t-1) as it is, no floor
        expected.append(max(-0.99, z * 0.02))""",
)
rep(
    """def test_fhs_scenarios_refuse_what_they_cannot_use() -> None:""",
    '''def _daily_series(closes: Sequence[Decimal]) -> CoinSeries:
    bars = synthetic_bars("XYZUSDT", D1, closes, last_open_ms=LAST_1D_OPEN)
    hourly = synthetic_bars("XYZUSDT", H1, _wave(500, "0.2"), last_open_ms=LAST_1H_OPEN)
    return CoinSeries(
        coin="XYZ",
        key=InstrumentKey(ContractVenue.USD_M, "XYZUSDT"),
        family=ContractFamily.CRYPTO_PERPETUAL,
        underlying=UnderlyingKind.COIN,
        bars_1h=hourly,
        bars_1d=bars,
        completeness_1h=completeness_of(hourly),
    )


def test_fhs_a_jump_after_a_calm_spell_is_scaled_by_the_calm_sigma_not_a_floor() -> None:
    # review A-math F4: 299 calm days of +-0.05 % then -5 %: sigma_(t-1) is about 0.0005, far below
    # the 0.005 crypto floor; the plan's z = r / sigma_(t-1) gives the -99 % scenario, a floored
    # denominator would give about -20 %
    closes, price = [], Decimal(100)
    for index in range(299):
        price = price * (Decimal("1.0005") if index % 2 == 0 else Decimal("0.9995"))
        closes.append(price.quantize(Decimal("0.00000001")))
    closes.append((closes[-1] * Decimal("0.95")).quantize(Decimal("0.00000001")))
    series = _daily_series(closes)
    method = stats_method({"risk.inv.cvar_min_days": 1})
    scenarios = fhs_scenarios([series], {"XYZ": Decimal("0.02")}, clock=CLOCK, method=method)
    returns = [float(b) / float(a) - 1 for a, b in pairwise(closes)]
    level = math.fsum(r * r for r in returns[:20]) / 20
    for value in returns[20:-1]:
        level = 0.94 * level + 0.06 * value * value
    assert math.sqrt(level) < 0.005
    oracle = max(-0.99, returns[-1] / math.sqrt(level) * 0.02)
    assert oracle == -0.99
    assert scenarios.moves[-1][0] == Decimal("-0.99")


def test_fhs_a_zero_sigma_known_the_day_before_is_a_calc_failure() -> None:
    # 22 flat days seed a zero EWMA variance: the next day has no z (never a ZeroDivisionError)
    closes = [Decimal(100)] * 22 + _wave(10, "0.5")
    series = _daily_series(closes)
    method = stats_method({"risk.inv.cvar_min_days": 1})
    with pytest.raises(StatsError, match="zero") as caught:
        fhs_scenarios([series], {"XYZ": Decimal("0.02")}, clock=CLOCK, method=method)
    assert _code(caught) is RiskCode.CALC_FAILURE


def test_fhs_keeps_the_newest_days_of_its_window() -> None:
    btc = series_of("BTCUSDT")
    method = stats_method({"risk.inv.cvar_max_days": 300})
    scenarios = fhs_scenarios([btc], {"BTC": Decimal("0.02")}, clock=CLOCK, method=method)
    assert len(scenarios.days) == 300
    assert scenarios.days[-1] == btc.bars_1d[-1].open_time_ms
    assert list(scenarios.days) == [bar.open_time_ms for bar in btc.bars_1d[-300:]]


def test_fhs_a_coin_with_exactly_the_minimum_days_has_full_history() -> None:
    btc = series_of("BTCUSDT")
    days = len(btc.bars_1d) - 21  # the 1d EWMA is seeded on 20 returns
    exact = stats_method({"risk.inv.cvar_min_days": days})
    scenarios = fhs_scenarios([btc], {"BTC": Decimal("0.02")}, clock=CLOCK, method=exact)
    assert (scenarios.coins, scenarios.short_history, len(scenarios.days)) == (("BTC",), (), days)
    one_more = stats_method({"risk.inv.cvar_min_days": days + 1})
    short = fhs_scenarios([btc], {"BTC": Decimal("0.02")}, clock=CLOCK, method=one_more)
    assert (short.coins, short.short_history) == ((), ("BTC",))


def test_fhs_scenarios_refuse_what_they_cannot_use() -> None:''',
)
rep(
    """def test_vt05_more_than_a_fifth_of_zero_range_bars_in_the_last_168_is_unreliable() -> None:
    assert _quality(_flatten(BTC_1H, 33)) is VolQuality.OK  # 33 / 168 = 0.196
    assert _quality(_flatten(BTC_1H, 34)) is VolQuality.UNRELIABLE  # 34 / 168 = 0.202
""",
    """def test_vt05_more_than_a_fifth_of_zero_range_bars_in_the_last_168_is_unreliable() -> None:
    assert _quality(_flatten(BTC_1H, 33)) is VolQuality.OK  # 33 / 168 = 0.196
    assert _quality(_flatten(BTC_1H, 34)) is VolQuality.UNRELIABLE  # 34 / 168 = 0.202


def test_vt05_a_zero_range_share_exactly_at_the_limit_is_reliable() -> None:
    # 42 / 168 is exactly a quarter: at the limit is allowed, one bar more is not
    quarter = stats_method({"risk.inv.max_zero_range_share": "0.25"})
    for count, quality in ((42, VolQuality.OK), (43, VolQuality.UNRELIABLE)):
        bars = _flatten(BTC_1H, count)
        got = series_quality(bars, completeness=completeness_of(bars), clock=CLOCK, method=quarter)
        assert got is quality
""",
)
rep(
    """def test_sigma_floor_refuses_the_unknown_family() -> None:""",
    '''def test_sigma_ref_is_the_median_of_the_newest_readings() -> None:
    # 700 wild hours, then 800 calm ones: more than 30 daily readings, the wild ones the oldest
    wild = _wave(700, "1.0")
    calm = [wild[-1] + (price - 100) for price in _wave(800, "0.02")]
    hourly = synthetic_bars("XYZUSDT", H1, wild + calm, last_open_ms=LAST_1H_OPEN)
    daily = synthetic_bars("XYZUSDT", D1, _wave(70, "0.0001"), last_open_ms=LAST_1D_OPEN)
    series = CoinSeries(
        coin="XYZ",
        key=InstrumentKey(ContractVenue.USD_M, "XYZUSDT"),
        family=ContractFamily.CRYPTO_PERPETUAL,
        underlying=UnderlyingKind.COIN,
        bars_1h=hourly,
        bars_1d=daily,
        completeness_1h=completeness_of(hourly),
    )
    estimate = vol_estimate(series, clock=CLOCK, method=METHOD)
    oracle = oracle_vol(
        hourly, daily, lam_h=0.5 ** (1 / 24), lam_d=0.94, floor=0.005, reference_days=30
    )
    every = oracle_vol(
        hourly, daily, lam_h=0.5 ** (1 / 24), lam_d=0.94, floor=0.005, reference_days=10**6
    )
    assert every.readings > 50
    assert estimate.readings == oracle.readings == 30
    assert estimate.sigma_ref is not None
    assert abs(float(estimate.sigma_ref) - oracle.sigma_ref) < 1e-12
    assert oracle.sigma_ref < every.sigma_ref  # the old wild readings are left out


def test_sigma_floor_refuses_the_unknown_family() -> None:''',
)
p.write_bytes(t.encode("utf-8"))
