from pathlib import Path

p = Path("tests/unit/risk/test_sizing.py")
t = p.read_text(encoding="utf-8")


def rep(old: str, new: str) -> None:
    global t
    assert t.count(old) == 1, old[:70]
    t = t.replace(old, new)


rep(
    "from decimal import Decimal\n",
    "from decimal import Context, Decimal\n",
)
rep(
    "from trader_domain.risk_money import LiquidationStatus\n",
    "from trader_domain.risk_money import LiquidationStatus, bracket_for, liquidation_price\n",
)

# --- the stop sanity (review A-math F1, plan amendment 6) ---
start = t.index("def test_the_stop_is_too_tight_below_half_an_atr_or_four_round_trips() -> None:")
end = t.index("def test_the_liquidation_requirement_is_the_largest_of_its_four_terms() -> None:")
t = (
    t[:start]
    + '''def test_the_stop_is_too_tight_below_one_and_a_half_atr_or_four_round_trips() -> None:
    assert METHOD.stop_min_atr_multiple == Decimal("1.5")  # plan amendment 6
    cost = round_trip_cost_fraction(
        entry_fee_rate=Decimal("0.0005"), exit_fee_rate=Decimal("0.0005")
    )
    assert cost == Decimal("0.0010")
    assert round_trip_cost_fraction(
        entry_fee_rate=Decimal("-0.0001"), exit_fee_rate=Decimal("0.0005")
    ) == Decimal("0.0005")

    def sanity(stop: str, atr: AtrEstimate = ATR_OK, swing: str | None = None) -> RiskCode | None:
        return stop_sanity(
            entry_price=Decimal(100_000), stop_price=Decimal(stop),
            swing_price=None if swing is None else Decimal(swing), atr=atr,
            round_trip_cost=cost, method=METHOD,
        )  # fmt: skip

    # 1.5 x ATR 400 = 600 below the entry; 4 x 0.10% = 400: the ATR term binds at 600
    assert sanity("99401") is RiskCode.STOP_TOO_TIGHT
    assert sanity("99400") is None
    # a calm ATR of 100: 1.5 x 100 = 150 below the cost term, which binds at 400
    calm_atr = AtrEstimate(quality=VolQuality.OK, atr=Decimal(100), bars=200)
    assert sanity("99601", calm_atr) is RiskCode.STOP_TOO_TIGHT
    assert sanity("99600", calm_atr) is None
    # a short: 1.5 x ATR 2,000 = 3,000 above the entry
    wide_atr = AtrEstimate(quality=VolQuality.OK, atr=Decimal(2000), bars=200)
    assert sanity("102999", wide_atr) is RiskCode.STOP_TOO_TIGHT
    assert sanity("103000", wide_atr) is None
    stale = AtrEstimate(quality=VolQuality.STALE, atr=None, bars=10)
    assert sanity("90000", stale) is RiskCode.STATS_UNAVAILABLE
    # review A-math F1: entry 100, ATR 2: a stop at 98 is one ATR away, too tight; 97 is 1.5
    two = AtrEstimate(quality=VolQuality.OK, atr=Decimal(2), bars=200)
    for stop, expected in (("98", RiskCode.STOP_TOO_TIGHT), ("97", None)):
        got = stop_sanity(
            entry_price=Decimal(100), stop_price=Decimal(stop), swing_price=None, atr=two,
            round_trip_cost=Decimal("0.001"), method=METHOD,
        )  # fmt: skip
        assert got is expected


def test_the_stop_lies_beyond_the_recent_swing() -> None:
    def sanity(stop: str, swing: str | None) -> RiskCode | None:
        return stop_sanity(
            entry_price=Decimal(100_000), stop_price=Decimal(stop),
            swing_price=None if swing is None else Decimal(swing), atr=ATR_OK,
            round_trip_cost=Decimal("0.0001"), method=METHOD,
        )  # fmt: skip

    # a long: the stop must lie below the swing low; at it or above is too tight
    assert sanity("99000", "99000") is RiskCode.STOP_TOO_TIGHT
    assert sanity("99300", "99000") is RiskCode.STOP_TOO_TIGHT
    assert sanity("98999", "99000") is None
    # a short: above the swing high
    assert sanity("101000", "101000") is RiskCode.STOP_TOO_TIGHT
    assert sanity("101001", "101000") is None
    # no swing level in the plan: only the ATR and cost terms decide
    assert sanity("99400", None) is None
    with pytest.raises(ValueError, match="swing"):
        sanity("99000", "0")


'''
    + t[end:]
)

# --- RK-55 (review A-math F2) ---
start = t.index("def test_rk55_an_add_on_the_loss_side_of_the_combined_entry_averages_down() -> None:")
t = (
    t[:start]
    + '''def test_rk55_an_add_on_the_loss_side_of_the_combined_entry_averages_down() -> None:
    # a pyramid: 0.010 held at 90, 0.010 added at 100 (entry 95)
    legs = [(Decimal("0.010"), Decimal(90)), (Decimal("0.010"), Decimal(100))]
    assert add_on_loss_side(side=LONG, mark_price=Decimal(94), legs=legs, contract_size=None)
    assert not add_on_loss_side(side=LONG, mark_price=Decimal(96), legs=legs, contract_size=None)
    # a short held at 100 adding at 90 (entry 95)
    short_legs = [(Decimal("0.010"), Decimal(100)), (Decimal("0.010"), Decimal(90))]
    assert add_on_loss_side(
        side=SHORT, mark_price=Decimal(96), legs=short_legs, contract_size=None
    )
    assert not add_on_loss_side(
        side=SHORT, mark_price=Decimal(94), legs=short_legs, contract_size=None
    )
    # inverse: the harmonic entry of 100 @ 50 and 100 @ 100 is 66.67, not the arithmetic 75
    inverse = [(Decimal(100), Decimal(50)), (Decimal(100), Decimal(100))]
    assert not add_on_loss_side(
        side=LONG, mark_price=Decimal(70), legs=inverse, contract_size=Decimal(10)
    )
    assert add_on_loss_side(side=LONG, mark_price=Decimal(70), legs=inverse, contract_size=None)


def test_rk55_a_losing_held_position_or_an_add_below_its_entry_averages_down() -> None:
    # review A-math F2: long 1 @ 100, mark 90 (losing), a LIMIT add of 10 @ 50: the combined
    # entry 54.55 lies below the mark, yet this is averaging down
    far = [(Decimal(1), Decimal(100)), (Decimal(10), Decimal(50))]
    assert add_on_loss_side(side=LONG, mark_price=Decimal(90), legs=far, contract_size=None)
    # the held position losing, the add above the mark: refused as well
    above = [(Decimal(1), Decimal(100)), (Decimal(1), Decimal(120))]
    assert add_on_loss_side(side=LONG, mark_price=Decimal(99), legs=above, contract_size=None)
    # a winning long (held 90, mark 100) adding at a LIMIT 85 below its held entry
    dip = [(Decimal(1), Decimal(90)), (Decimal("0.1"), Decimal(85))]
    assert add_on_loss_side(side=LONG, mark_price=Decimal(100), legs=dip, contract_size=None)
    # the mirror for a short: held 110, mark 100, adding at 115
    rise = [(Decimal(1), Decimal(110)), (Decimal("0.1"), Decimal(115))]
    assert add_on_loss_side(side=SHORT, mark_price=Decimal(100), legs=rise, contract_size=None)
    with pytest.raises(ValueError, match="held legs and the add"):
        add_on_loss_side(side=LONG, mark_price=Decimal(90), legs=far[:1], contract_size=None)


def test_rk55_a_mark_exactly_at_an_entry_is_not_on_its_loss_side() -> None:
    legs = [(Decimal(1), Decimal(90)), (Decimal(1), Decimal(100))]  # combined 95
    assert not add_on_loss_side(side=LONG, mark_price=Decimal(95), legs=legs, contract_size=None)
    flat = [(Decimal(1), Decimal(100)), (Decimal(1), Decimal(100))]
    assert not add_on_loss_side(side=LONG, mark_price=Decimal(100), legs=flat, contract_size=None)
    assert not add_on_loss_side(
        side=SHORT, mark_price=Decimal(100), legs=flat, contract_size=None
    )


# --- review A-mutation of 2026-10-18 ------------------------------------------------------------


def test_kl05_a_working_cap_below_the_probe_bounds_no_edge_too() -> None:
    tight = dataclasses.replace(TERMS, max_fraction=Decimal("0.0005"))
    assert Fraction(tight.probe_fraction) > Fraction(tight.max_fraction)
    no_edge = kelly_cap(
        state("0.05"), outcomes([-1] * 60), terms=tight, now_utc_ns=T0,
        at_closed_equity_high=False, pooled_cap=None,
    )  # fmt: skip
    assert (no_edge.phase, no_edge.cap) == (KellyPhase.NO_EDGE, Decimal("0.0005"))
    assert kelly_fraction_for(no_edge, RiskBook.PAPER) == (
        Decimal("0.0005"),
        RiskCode.KELLY_NO_EDGE,
    )
    tiny = kelly_cap(
        state("0.05"), outcomes(COUNTER), terms=tight, now_utc_ns=T0,
        at_closed_equity_high=False, pooled_cap=None,
    )  # fmt: skip
    assert (tiny.phase, tiny.cap) == (KellyPhase.ACTIVE, Decimal("0.0005"))


def _exact_decimal(value: Fraction) -> Decimal:
    exact = Context(prec=200)
    return exact.divide(Decimal(value.numerator), Decimal(value.denominator))


def test_kl02_the_square_root_is_moved_up_so_an_exact_grid_value_comes_out_below() -> None:
    # two results t + 2 and t (n = 2, t the quantile for one degree of freedom): mu = t + 1,
    # s^2 = 2, sqrt(s^2 / n) = 1 exactly, so mu_LB = 1; kappa = 0.01 (s^2 + mu^2) makes the exact
    # fraction 0.01. The root is taken one unit UP, so mu_LB and the fraction come out a hair
    # below and the cut gives one quantum less (a root moved down would give 0.01 itself).
    z = Fraction("1.2816")
    t = z + (z**3 + z) / 4
    mu = t + 1
    kappa = Fraction(1, 100) * (2 + mu * mu)
    got = kelly_lcb_fraction(
        [_exact_decimal(t + 2), _exact_decimal(t)],
        kelly_fraction=_exact_decimal(kappa),
        quantile=Decimal("1.2816"),
    )
    assert got == Decimal("0.009999999999")


def test_the_isolated_wallet_of_the_estimate_is_cut_down() -> None:
    # 0.031 BTC at 82,760 is 2,565.56 USD; the margin budget 1,000 gives 3x, whose wallet
    # 855.18666... is cut down to 855.18666666 (the nearer liquidation, the safe side)
    choice = choose_leverage(
        case(quantity=Decimal("0.031"), margin_used=Decimal(5000), tick=Decimal("0.00000001"))
    )
    assert choice.leverage == 3

    def estimate(wallet: str) -> Any:
        return liquidation_price(
            BTC_TABLE, model=MarginModel.BINANCE_USDM, side=LONG, quantity=Decimal("0.031"),
            entry_price=Decimal("82760.00"), wallet=Decimal(wallet), contract_size=None,
            contract_value=None, tick=Decimal("0.00000001"), cross=None, venue_terms=None,
        )  # fmt: skip

    assert choice.liquidation == estimate("855.18666666")
    assert estimate("855.18666667") != estimate("855.18666666")


def test_a_bracket_size_off_the_decimal_grid_takes_the_tier_above() -> None:
    # 1 contract of 100 USD at 300 is 1/3 BTC: rounded UP to 0.33333334, the second tier (10x),
    # never down into the laxer first tier (20x)
    table = BracketTable(
        symbol="BTCUSD_PERP",
        venue=ContractVenue.COIN_M,
        source=BracketSource.SIGNED_READ,
        basis=BracketBasis.QUANTITY,
        tiers=(
            BracketTier(
                floor=Decimal(0), cap=Decimal("0.33333334"), maint_margin_ratio=Decimal("0.01"),
                cum=Decimal(0), max_leverage=20,
            ),
            BracketTier(
                floor=Decimal("0.33333334"), cap=Decimal(1000),
                maint_margin_ratio=Decimal("0.02"), cum=Decimal("0.0033333334"), max_leverage=10,
            ),
        ),
        as_of_utc_ns=T0,
    )  # fmt: skip
    tier = bracket_for(table, Decimal("0.33333334"))
    assert tier is not None
    assert tier.max_leverage == 10
    choice = choose_leverage(
        case(model=MarginModel.BINANCE_COINM, table=table, quantity=Decimal(1),
             entry_price=Decimal(300), step=Decimal(1), contract_size=Decimal(100),
             requirement=Decimal("0.001"), leverage_caps=(20,)),
    )  # fmt: skip
    assert choice.highest_allowed == 10


def test_a_liquidation_exactly_at_the_requirement_meets_it() -> None:
    # 0.03 BTC at 100,000: the 5x estimate's distance is a short decimal; as the requirement it
    # is met (L_hi 5), a hair more is not (L_hi 4)
    entry = Decimal(100_000)
    five = liquidation_price(
        BTC_TABLE, model=MarginModel.BINANCE_USDM, side=LONG, quantity=Decimal("0.03"),
        entry_price=entry, wallet=Decimal(600), contract_size=None, contract_value=None,
        tick=Decimal("0.10"), cross=None, venue_terms=None,
    )  # fmt: skip
    assert five.price is not None
    distance = (entry - five.price) / entry
    exact = choose_leverage(
        case(quantity=Decimal("0.03"), entry_price=entry, requirement=distance)
    )
    assert exact.highest_allowed == 5
    above = choose_leverage(
        case(quantity=Decimal("0.03"), entry_price=entry, requirement=distance + Decimal("1E-9"))
    )
    assert above.highest_allowed == 4


def test_lq03_the_stress_share_binds_a_tie_with_the_margin_budget() -> None:
    # CROSSED: the stress cap 300 / 0.30 = 1,000 USD and the margin room (6,000 - 5,800) x 5 =
    # 1,000 USD tie at L_hi 5; D-04: the stress share names the clip
    tie = choose_leverage(
        case(stress_move=Decimal("0.30"), margin_type=MarginType.CROSSED,
             margin_used=Decimal(5800), leverage_caps=(5,)),
    )  # fmt: skip
    assert (tie.leverage, tie.quantity, tie.binding) == (
        5,
        Decimal("0.012"),
        RiskCode.LIMIT_STRESS_LOSS,
    )
'''
)
p.write_bytes(t.encode("utf-8"))
