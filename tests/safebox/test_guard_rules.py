"""The guard kernel (GR-1, task SI1): every golden of the plan and the rule-by-rule behaviour.

Owner document: .cache/si-design/PLAN.md task SI1 ("Goldens at every boundary" and the listed
mutations), section 4.5 (GR-1) and section 6.D (KRAKEN). Every expected number is written from
the plan's text (or computed here in Fraction), never read back from the code under test.
"""

import tomllib
from dataclasses import replace
from decimal import Decimal, Inexact, localcontext
from fractions import Fraction
from types import MappingProxyType

import pytest

from tests.safebox import guard_support as g
from trader_safebox import wire
from trader_safebox.codes import GuardCode, RefusalKind
from trader_safebox.guard import accounting, cover, latches, nav, rules, staleness, steps
from trader_safebox.guard.money import GuardInputError, Side, exact_decimal, up
from trader_safebox.wire import (
    AuthorityKind,
    BandToleranceRule,
    CeilingKey,
    Family,
    GateEffect,
    GateOrigin,
    HumanResume,
    HumanResumeKind,
    Ladder,
    MarginMode,
    PermissionState,
    Venue,
    VenueSwitchState,
)

D = Decimal
F = Fraction
FEE = D("0.0006")
A = D("0.002")
SECOND = 1_000_000_000
DAY = 86_400 * SECOND


def q2(value: Decimal) -> Decimal:
    return value.quantize(D("0.01"))


def top(*venues: Venue, daily: str = "0.20", drawdown: str = "0.25") -> steps.LadderState:
    return g.steps_at(venues or (Venue.BINANCE,), risk="0.10", daily=daily, drawdown=drawdown)


# --- his data files -----------------------------------------------------------------------------


def test_the_ceiling_defaults_are_his_values_and_kraken_f_v_comes_from_kraken_json() -> None:
    base = g.defaults()
    assert {key: str(value) for key, value in base.values.items()} == {
        CeilingKey.RISK_PER_TRADE: "0.10",
        CeilingKey.DAILY_LOSS: "0.20",
        CeilingKey.DRAWDOWN_FLATTEN: "0.25",
        CeilingKey.DRAWDOWN_REST_S: "86400",
        CeilingKey.TOTAL_LOSS: "0.40",
        CeilingKey.LEVERAGE: "50",
        CeilingKey.LIQ_BUFFER_MULT: "3",
        CeilingKey.FAST_DAILY_LOSS: "0.10",
        CeilingKey.OPEN_POSITIONS: "10",
        CeilingKey.MARGIN_MODE: "ISOLATED",
    }
    assert base.gap_budget_on is True
    assert dict(base.f_v) == {
        Venue.BINANCE: FEE,
        Venue.BYBIT: FEE,
        Venue.OKX: FEE,
        Venue.KRAKEN: D("0.0010"),
    }
    assert (base.slippage_allowance, base.m_min) == (A, D("0.005"))
    assert base.band_tol == BandToleranceRule(min_bps=D(5), min_ticks=2)


def test_a_ceilings_file_without_the_gap_budget_flag_is_refused_never_read_as_off() -> None:
    text = (g.DATA / "ceilings.default.json").read_text(encoding="utf-8")
    kraken = (g.DATA / "allowlist" / "kraken.json").read_bytes()
    without = text.replace('"gap_budget": true', '"other": true')
    with pytest.raises(GuardInputError):
        rules.parse_ceiling_defaults(without.encode(), kraken)
    with pytest.raises(GuardInputError):
        rules.parse_ceiling_defaults(text.replace('"0.10"', "0.10", 1).encode(), kraken)
    with pytest.raises(GuardInputError):
        rules.parse_ceiling_defaults(text.encode(), b'{"constants": {}}')


def test_the_shipped_kraken_fee_cap_fits_the_independent_guard_ceiling() -> None:
    settings_file = g.DATA.parents[2] / "config" / "settings" / "defaults.export.toml"
    settings = tomllib.loads(settings_file.read_text(encoding="utf-8"))
    fee_cap = F(settings["config"]["venue.kraken.fee_max_taker_bps"])
    assert 0 < fee_cap <= F(g.defaults().f_v[Venue.KRAKEN]) * 10_000


def test_the_ladders_are_the_g17_steps_and_the_7_day_pace() -> None:
    table = g.specs()
    assert [str(s) for s in table.ladders[Ladder.RISK_PER_TRADE].steps] == [
        "0.005",
        "0.0075",
        "0.01",
        "0.015",
        "0.02",
        "0.03",
        "0.04",
        "0.05",
        "0.07",
        "0.10",
    ]
    assert [str(s) for s in table.ladders[Ladder.DAILY_LOSS].steps] == [
        "0.20",
    ]
    assert [str(s) for s in table.ladders[Ladder.DRAWDOWN].steps] == [
        "0.25",
    ]
    assert [str(s) for s in table.ladders[Ladder.FAST].steps] == [
        "0.02",
        "0.04",
        "0.06",
        "0.08",
        "0.10",
    ]
    assert table.ladders[Ladder.DAILY_LOSS].floor_width == D("0.02")
    assert table.ladders[Ladder.DRAWDOWN].floor_width == D("0.025")
    assert table.pace_ns == 7 * DAY


# --- W and F_next -------------------------------------------------------------------------------


def test_inverse_w_golden() -> None:
    w = accounting.w_inverse(
        price=D(80_000), stop=D(79_200), contracts=D(2), contract_size=D(100), f_v=FEE, a=A
    )
    assert w.quantize(D("0.0001")) == D("2.6602")
    assert F(w) >= 200 * (F(800, 79_200) + 2 * F(FEE) + F(A))


def test_kraken_fee_w_golden() -> None:
    kraken = accounting.w_linear(
        price=D(80_000), stop=D(79_200), qty=D("0.005"), f_v=D("0.0010"), a=A
    )
    assert kraken == D("5.588")
    assert accounting.w_linear(price=D(80_000), stop=D(79_200), qty=D("0.005"), f_v=FEE, a=A) == (
        D("5.2696")
    )
    assert g.defaults().f_v[Venue.KRAKEN] * 10_000 >= 10  # venue.kraken.fee_max_taker_bps 10


def test_an_add_sums_its_legs_under_its_one_declared_stop() -> None:
    legs = (
        accounting.Leg(price=D(100), size=D(1), contract_size=None),
        accounting.Leg(price=D(102), size=D(1), contract_size=None),
    )
    both = accounting.w_legs(legs, stop=D(99), f_v=FEE, a=A)
    one = accounting.w_linear(price=D(100), stop=D(99), qty=D(1), f_v=FEE, a=A)
    two = accounting.w_linear(price=D(102), stop=D(99), qty=D(1), f_v=FEE, a=A)
    assert both == one + two


@pytest.mark.parametrize(
    ("side", "predicted", "last", "phi"),
    [
        (Side.SHORT, "-0.010", "-0.001", "0.010"),
        (Side.SHORT, "-0.003", "-0.010", "0.010"),
        (Side.LONG, "0.001", "0.010", "0.010"),
        (Side.SHORT, "0.005", "0.002", "0"),
    ],
)
def test_funding_takes_the_larger_adverse_rate_per_side(
    side: Side, predicted: str, last: str, phi: str
) -> None:
    assert accounting.adverse_rate_exact(side, D(predicted), D(last)) == F(D(phi))


def test_funding_golden_f_next_64_6_makes_g6f_refuse() -> None:
    f_next = accounting.f_next(
        side=Side.LONG, notional_usd=D("3229.8"), predicted=D("0.02"), last=D(0)
    )
    assert f_next.quantize(D("0.1")) == D("64.6")
    funded = g.market("1000", predicted="0.02")
    item = replace(g.venue(mark="1000", leverage=50), markets=MappingProxyType({g.SYMBOL: funded}))
    decision = g.run(
        g.entry(price="1000", size="3.2298"),
        g.view(item),
        env=g.envelope(stop="997", leverage=50),
        guard_steps=top(),
    )
    assert (decision.code, decision.kind) == (GuardCode.FUNDING_RESERVE, RefusalKind.RACE)
    no_funding = g.run(
        g.entry(price="1000", size="3.2298"),
        g.view(g.venue(mark="1000", leverage=50)),
        env=g.envelope(stop="997", leverage=50),
        guard_steps=top(),
    )
    assert no_funding.code is None


@pytest.mark.parametrize(("size", "passes"), [("8.61", True), ("8.62", False)])
def test_short_funding_golden_caps_the_notional_near_861_not_1406(size: str, passes: bool) -> None:
    market = g.market("100", predicted="-0.010", last="-0.001")
    item = replace(g.venue(leverage=20), markets=MappingProxyType({g.SYMBOL: market}))
    decision = g.run(
        g.entry(side=Side.SHORT, size=size),
        g.view(item),
        env=g.envelope(stop="101", leverage=20),
        guard_steps=top(),
    )
    assert decision.code == (None if passes else GuardCode.FUNDING_RESERVE)


# --- G7: the leverage bound ----------------------------------------------------------------------


def bound(
    venue: Venue,
    entry: str,
    stop: str,
    *rates: tuple[str, str],
    qty: str = "1",
    leverage: int = 10,
    f_v: Decimal = FEE,
    basis: accounting.TierBasis = accounting.TierBasis.USD_NOTIONAL,
) -> int:
    table = g.tiers(*rates, basis=basis)
    return accounting.guard_leverage_bound(
        venue=venue,
        entry=D(entry),
        stop=D(stop),
        position_qty=D(qty),
        contract_size=None,
        leverage=leverage,
        table=table,
        f_v=f_v,
        m_min=D("0.005"),
        buffer_mult=3,
        cap=50,
    ).l_max


def liquidation_distances(leverage: int, m: Fraction) -> tuple[Fraction, Fraction, Fraction]:
    """Isolated liquidation distances from the entry (QR2-16): inverse long, linear long, linear
    short, at maintenance rate ``m``."""
    inverse_long = 1 - (1 + m) / (1 + F(1, leverage))
    linear_long = 1 - (1 - F(1, leverage)) / (1 - m)
    linear_short = (1 + F(1, leverage)) / (1 + m) - 1
    return inverse_long, linear_long, linear_short


def test_leverage_golden_d1_gives_21_and_every_distance_clears_four_stop_distances() -> None:
    assert bound(Venue.BINANCE, "100", "99", ("0", "0.004")) == 21
    distances = liquidation_distances(21, F(D("0.004")))
    rounded = [D(x.numerator * 100) / D(x.denominator) for x in distances]
    assert [r.quantize(D("0.001")) for r in rounded] == [D("4.164"), D("4.379"), D("4.345")]
    assert all(distance >= F(4, 100) for distance in distances)
    assert bound(Venue.BINANCE, "100", "99.5", ("0", "0.005")) == 39


def test_leverage_goldens_on_kraken_with_c_v_and_the_usd_tier_basis() -> None:
    kraken = D("0.0010")
    assert bound(Venue.KRAKEN, "1000", "997", ("0", "0.01"), f_v=kraken) == 42
    assert bound(Venue.BINANCE, "1000", "997", ("0", "0.01"), f_v=kraken) == 44  # no c_v
    assert bound(Venue.KRAKEN, "1000", "1004.87", ("0", "0.005"), f_v=kraken) == 38
    assert bound(Venue.KRAKEN, "1000", "995", ("0", "0.05"), f_v=kraken) == 13
    two_tiers = (("0", "0.01"), ("100000", "0.02"))
    assert bound(Venue.KRAKEN, "60000", "59820", *two_tiers, qty="2", f_v=kraken) == 29


def test_leverage_uses_the_tier_containing_the_bound_notional_and_c_v_on_okx() -> None:
    two = (("0", "0.004"), ("50000", "0.025"))
    assert bound(Venue.BINANCE, "100000", "99000", *two) == 14
    assert bound(Venue.BINANCE, "10000", "9900", *two) == 21
    okx = accounting.TierBasis.CONTRACTS
    assert bound(Venue.OKX, "100", "99", ("0", "0.01"), basis=okx) == 18


def test_leverage_bound_is_zero_when_four_stop_distances_reach_the_entry() -> None:
    assert accounting.leverage_bound(D("0.25"), D("0.005"), buffer_mult=3, cap=50) == 0
    assert accounting.leverage_bound(D("0.001"), D("0.005"), buffer_mult=3, cap=50) == 50
    with pytest.raises(GuardInputError):
        bound(Venue.OKX, "100", "99", ("0", "0.01"))  # OKX tiers are on contracts


def test_g7_refuses_a_leverage_above_the_line_and_classifies_its_races() -> None:
    above = g.run(g.entry(), g.view(g.venue(leverage=22)), env=g.envelope(leverage=22))
    assert above.code == GuardCode.LIQUIDATION_BUFFER
    assert above.kind is RefusalKind.CATEGORICAL
    unknown = replace(
        g.venue(),
        leverage=MappingProxyType(
            {g.SYMBOL: rules.LeverageInForce(value=None, source=rules.LeverageSource.SBOX_READ)}
        ),
    )
    assert g.run(g.entry(), g.view(unknown)).code == GuardCode.LEVERAGE_UNKNOWN
    assert g.run(g.entry(), env=g.envelope(leverage=9)).code == GuardCode.ENVELOPE_MISMATCH
    foreign = replace(
        g.venue(leverage=9),
        leverage=MappingProxyType(
            {g.SYMBOL: rules.LeverageInForce(value=9, source=rules.LeverageSource.FOREIGN)}
        ),
    )
    assert g.run(g.entry(), g.view(foreign)).code == GuardCode.LEVERAGE_CHANGED
    assert g.run(g.entry(), env=g.envelope(bracket="2" * 64)).code == GuardCode.BRACKET_CHANGED
    old = g.venue()
    old = replace(
        old,
        instruments=MappingProxyType(
            {g.SYMBOL: replace(old.instruments[g.SYMBOL], tiers_age_ms=3_600_001)}
        ),
    )
    assert g.run(g.entry(), g.view(old)).code == GuardCode.VIEW_STALE


# --- A_v ----------------------------------------------------------------------------------------


def pool(u: str, k: str = "0") -> accounting.PoolTerms:
    return accounting.PoolTerms(pool_id="p", unrealized_usd=D(u), k_usd=D(k))


def held_risk(x: str, f: str = "0") -> accounting.HeldRisk:
    return accounting.HeldRisk(pool_id="p", x_pos_usd=D(x), f_next_usd=D(f))


def test_a_v_goldens() -> None:
    assert accounting.at_risk(pools=(pool("40"),), held=(held_risk("5"),), pending=()) == 0
    two = (held_risk("10"), held_risk("-20"))
    assert accounting.at_risk(pools=(pool("-3"),), held=two, pending=()) == 17
    pending = (accounting.PendingRisk(w_usd=D(20), f_next_usd=D(0)),) * 2
    assert accounting.at_risk(pools=(pool("60"),), held=(held_risk("20"),), pending=pending) == 40


def test_unrealised_profit_never_offsets_another_positions_stop_loss() -> None:
    held = (held_risk("40"), held_risk("-20"))
    assert accounting.at_risk(pools=(pool("45"),), held=held, pending=()) == 20


def test_a_v_carries_f_next_and_the_coin_pool_term_once() -> None:
    funded = accounting.at_risk(pools=(pool("0", "2"),), held=(held_risk("-5", "1.5"),), pending=())
    assert funded == D("8.5")
    assert (
        accounting.at_risk_price(
            pools=(pool("0", "2"),), held=(held_risk("-5", "1.5"),), pending=()
        )
        == 7
    )


def test_a_third_w_20_entry_is_refused_beside_two_pending_and_a_winner() -> None:
    winner = g.held(
        qty="1",
        entry_price="100",
        stop="99",
        s_star="120",
        mark="160",
        stops=(g.stop_order(trigger="120"),),
    )
    pending = tuple(
        rules.Pending(
            symbol=name,
            side=Side.LONG,
            pool_id="BINANCE.USDT",
            w_usd=D(20),
            f_next_usd=D(0),
            notional_usd=D(1500),
            leverage=10,
            arming=False,
            declared_stop=D(99),
            inverse=False,
        )
        for name in ("ETHUSDT", "SOLUSDT")
    )
    item = replace(
        g.add_symbol(g.venue(), "XRPUSDT"),
        holdings=(g.holding(winner),),
        pending=pending,
        pools=(
            accounting.PoolBalance(
                pool_id="BINANCE.USDT", wallet_usd=D(200), margin_balance_usd=D(260)
            ),
        ),
    )
    decision = g.run(
        g.entry(symbol="XRPUSDT", coin="XRP", size="15"),
        g.view(item),
        env=g.envelope(symbol="XRPUSDT"),
        guard_steps=top(),
    )
    assert decision.code == GuardCode.HEADROOM_DAILY


# --- KRAKEN -------------------------------------------------------------------------------------


def flex(
    collateral: str, margin: str, portfolio: str = "400", balance: str = "200"
) -> accounting.KrakenFlex:
    return accounting.KrakenFlex(
        collateral_value=D(collateral),
        margin_equity=D(margin),
        portfolio_value=D(portfolio),
        balance_value=D(balance),
        total_unrealized=D(200),
        unrealized_funding=D("0.5"),
    )


def test_kraken_equity_golden_counts_collateral_and_never_open_profit() -> None:
    collateral = D(200) * D("0.99864") * D("0.995")
    e_kr = accounting.kraken_equity(flex(str(collateral), str(collateral + 200)))
    assert e_kr == collateral
    assert q2(e_kr) == D("198.73")
    assert q2(D("0.10") * e_kr) == D("19.87")
    assert D("0.20") * e_kr <= D("39.75")
    assert accounting.kraken_equity(flex("200", "150")) == 150


def test_a_kraken_winner_falling_back_to_break_even_fires_no_drawdown_latch() -> None:
    ledger = nav.NavLedger.activate(D(200))
    for margin in ("240", "200"):
        e_kr = accounting.kraken_equity(flex("200", margin))
        ledger = ledger.read(e_kr)
        h = accounting.drawdown_headroom(
            equity=e_kr, step=D("0.15"), hwm_nav=ledger.hwm_nav, units=ledger.units
        )
        assert h == 30


def test_a_kraken_entry_passes_and_the_fee_ceiling_admits_only_the_drill() -> None:
    def run_kraken(
        sample: str | None, size: str = "0.5", kind: AuthorityKind = AuthorityKind.PLAN
    ) -> GuardCode | None:
        item = g.kraken_venue(fee_sample=sample)
        guard_view = g.view(item, authorities={g.AUTH: g.authority(kind)})
        decision = g.run(g.entry(v=Venue.KRAKEN, size=size), guard_view, env=g.envelope(kind=kind))
        return decision.code

    assert run_kraken("0.0005") is None
    assert run_kraken("0.0025") == GuardCode.FEE_ABOVE_CEILING
    assert run_kraken(None) == GuardCode.FEE_ABOVE_CEILING
    assert run_kraken(None, size="0.001", kind=AuthorityKind.DRILL) is None


def test_kraken_fx_latch_unified_wallet_and_other_collateral_refuse_kraken_entries() -> None:
    item = g.kraken_venue()
    assert item.kraken is not None
    cases = {
        GuardCode.VIEW_STALE: (
            replace(item.kraken, p_last=D("1.03")),
            replace(item.kraken, p_age_ms=120_001),
            replace(item.kraken, unified_wallet_clear=False),
        ),
        GuardCode.VIEW_UNEXPECTED_COLLATERAL: (replace(item.kraken, unexpected_collateral=True),),
    }
    for expected, views in cases.items():
        for kraken in views:
            decision = g.run(g.entry(v=Venue.KRAKEN), g.view(replace(item, kraken=kraken)))
            assert decision.code == expected


# --- the NAV ledger ----------------------------------------------------------------------------


def test_nav_ledger_golden_h_v_on_the_guards_own_e_v_basis() -> None:
    ledger = nav.NavLedger.activate(D(200))
    pools = (
        accounting.PoolBalance(pool_id="p", wallet_usd=D("199.1"), margin_balance_usd=D("269.1")),
    )
    equity, ledger = nav.fresh_read(ledger, pools)
    h = accounting.drawdown_headroom(
        equity=equity, step=D("0.25"), hwm_nav=ledger.hwm_nav, units=ledger.units
    )
    assert (equity, h) == (D("199.1"), D("49.1"))
    realised = (
        accounting.PoolBalance(pool_id="p", wallet_usd=D("269.1"), margin_balance_usd=D("269.1")),
    )
    equity, ledger = nav.fresh_read(ledger, realised)
    assert ledger.hwm_equity() == D("269.1")
    h = accounting.drawdown_headroom(
        equity=equity, step=D("0.25"), hwm_nav=ledger.hwm_nav, units=ledger.units
    )
    assert h == D("67.275")


def test_flows_change_units_not_nav_a_deposit_after_a_drawdown_gives_about_4_6() -> None:
    ledger = nav.NavLedger.activate(D(200)).read(D(152))
    ledger = ledger.flow(D(200), D(152))
    h = accounting.drawdown_headroom(
        equity=D(352), step=D("0.25"), hwm_nav=ledger.hwm_nav, units=ledger.units
    )
    assert D("4.6") < h < D("4.7")
    after = nav.NavLedger.activate(D(200)).read(D(160)).flow(D(-80), D(160))
    assert after.drawdown(D(80)) == D("0.2")


def test_a_drawdown_rest_end_rebases_the_hwm_to_the_current_nav() -> None:
    ledger = nav.NavLedger.activate(D(200)).read(D(150)).rebase(D(150))
    assert ledger.hwm_equity() == D(150)


# --- G17 and the reset floor ------------------------------------------------------------------


def loss(day: str, drawdown: str) -> steps.VenueLoss:
    return steps.VenueLoss(day_loss=D(day), drawdown=D(drawdown))


def h_at(state: steps.LadderState, equity: str) -> Decimal:
    return accounting.drawdown_headroom(
        equity=D(equity),
        step=state.step(Venue.BINANCE, Ladder.DRAWDOWN),
        hwm_nav=D(1),
        units=D(200),
    )


def venue_reset(state: steps.LadderState, day: str, drawdown: str) -> steps.LadderState:
    return state.reset(
        steps.StopScope.VENUE, Venue.BINANCE, {Venue.BINANCE: loss(day, drawdown)}, g.NOW_NS
    )


def test_reset_keeps_the_approved_daily_and_drawdown_limits() -> None:
    state = venue_reset(g.steps_at(risk="0.03", drawdown="0.25"), "0", "0.20")
    assert state.step(Venue.BINANCE, Ladder.DRAWDOWN) == D("0.25")
    assert state.step(Venue.BINANCE, Ladder.DAILY_LOSS) == D("0.20")
    assert not state.is_pending(Venue.BINANCE, Ladder.DRAWDOWN)
    assert state.step(Venue.BINANCE, Ladder.RISK_PER_TRADE) == D("0.005")
    assert h_at(state, "160") == D("10.0")
    state = state.fresh_read(Venue.BINANCE, loss("0", "0.124"), g.NOW_NS)
    assert state.step(Venue.BINANCE, Ladder.DRAWDOWN) == D("0.25")
    assert not state.is_pending(Venue.BINANCE, Ladder.DRAWDOWN)


@pytest.mark.parametrize(
    ("drawdown", "step", "equity", "h"),
    [("0.16", "0.25", "168", "18.0"), ("0.24", "0.25", "152", "2.0")],
)
def test_reset_floor_goldens(drawdown: str, step: str, equity: str, h: str) -> None:
    state = venue_reset(g.steps_at(drawdown="0.25"), "0", drawdown)
    assert state.step(Venue.BINANCE, Ladder.DRAWDOWN) == D(step)
    assert h_at(state, equity) == D(h)


def test_fixed_drawdown_cannot_be_raised_or_lowered_by_a_reset() -> None:
    state = venue_reset(g.steps_at(drawdown="0.25"), "0", "0.16")
    assert state.step(Venue.BINANCE, Ladder.DRAWDOWN) == D("0.25")
    worse = state.fresh_read(Venue.BINANCE, loss("0", "0.22"), g.NOW_NS)
    assert worse.step(Venue.BINANCE, Ladder.DRAWDOWN) == D("0.25")
    _, refused = worse.up(Venue.BINANCE, Ladder.DRAWDOWN, g.clock(g.NOW_NS + 8 * DAY))
    assert refused == GuardCode.CLIMB_STEP


def test_realized_daily_loss_latches_without_flattening_an_open_book() -> None:
    state = g.steps_at(daily="0.20", drawdown="0.25")
    d_v = accounting.daily_headroom(step=D("0.20"), day_start=D(200), realized_net=D(-40))
    condition = latches.VenueCondition(
        daily_headroom=d_v,
        drawdown_headroom=h_at(state, "164"),
        fast_headroom=D(4),
        fresh=True,
        estimated=False,
    )
    machine, fired = latches.LatchMachine.clear((Venue.BINANCE,)).observe(
        conditions={Venue.BINANCE: condition},
        total_headroom=D(100),
        fast_total_headroom=D(4),
        every_venue_fresh=True,
        any_without_snapshot=False,
        now_ns=g.NOW_NS,
        rest_s=86_400,
    )
    assert [(f.kind, f.flatten) for f in fired] == [(latches.LatchKind.DAILY, False)]
    state = venue_reset(state, "0.18", "0.18")
    assert state.step(Venue.BINANCE, Ladder.DRAWDOWN) == D("0.25")
    assert h_at(state, "164") == D("14.0")
    again = replace(condition, drawdown_headroom=h_at(state, "164"))
    _, more = machine.observe(
        conditions={Venue.BINANCE: again},
        total_headroom=D(100),
        fast_total_headroom=D(4),
        every_venue_fresh=True,
        any_without_snapshot=False,
        now_ns=g.NOW_NS,
        rest_s=86_400,
    )
    assert more == ()


def test_stop_live_resets_every_ladder_without_a_flatten() -> None:
    state = g.steps_at((Venue.BINANCE, Venue.BYBIT), drawdown="0.25", fast="0.06")
    state = state.reset(
        steps.StopScope.EVERYWHERE,
        None,
        {Venue.BINANCE: loss("0", "0.18"), Venue.BYBIT: None},
        g.NOW_NS,
    )
    assert h_at(state, "164") == D("14.0") > 0
    assert state.step(Venue.BINANCE, Ladder.FAST) == D("0.02")
    assert state.step(Venue.BYBIT, Ladder.DRAWDOWN) == D("0.25")  # waits for its fresh read
    state = state.fresh_read(Venue.BYBIT, loss("0", "0"), g.NOW_NS)
    assert state.step(Venue.BYBIT, Ladder.DRAWDOWN) == D("0.25")


def b3_candidates(f_a: str, f_b: str) -> tuple[accounting.TrimCandidate, ...]:
    return tuple(
        accounting.TrimCandidate(
            key=key,
            pool_id="p",
            qty=D(10),
            step=D("0.001"),
            min_qty=D("0.001"),
            unit_cost_usd=D(100),
            x_pos_usd=D(-19),
            unrealized_usd=D(0),
            f_next_usd=D(f),
        )
        for key, f in (("A", f_a), ("B", f_b))
    )


def b3_budget_after_global_reset() -> Decimal:
    state = g.steps_at(daily="0.20", drawdown="0.25")
    state = state.reset(steps.StopScope.EVERYWHERE, None, {Venue.BINANCE: loss("0", "0")}, g.NOW_NS)
    assert state.step(Venue.BINANCE, Ladder.DAILY_LOSS) == D("0.20")
    daily, drawdown = state.b3_steps(Venue.BINANCE, pre_reset_open=True)
    d_v = accounting.daily_headroom(step=daily, day_start=D(200), realized_net=D(0))
    h_v = accounting.drawdown_headroom(equity=D(200), step=drawdown, hwm_nav=D(1), units=D(200))
    return min(d_v, h_v)


def test_b3_judges_pre_reset_positions_at_the_pre_reset_steps_and_trims_the_largest_payer() -> None:
    budget = b3_budget_after_global_reset()
    assert budget == 40
    calm = accounting.b3_trim(
        candidates=b3_candidates("0.75", "0.75"),
        pools=(pool("0"),),
        other_held=(),
        budget=budget,
        f_v=FEE,
        a=A,
    )
    assert calm == accounting.TrimResult(trims=(), fits=True)
    paying = accounting.b3_trim(
        candidates=b3_candidates("1.5", "1.0"),
        pools=(pool("0"),),
        other_held=(),
        budget=budget,
        f_v=FEE,
        a=A,
    )
    assert paying.trims == (accounting.Trim(key="A", qty=D("0.280"), whole=False),)
    assert paying.fits


def test_b3_closes_a_position_whole_only_when_no_trim_restores_the_fit() -> None:
    candidates = b3_candidates("30", "1")
    result = accounting.b3_trim(
        candidates=candidates, pools=(pool("0"),), other_held=(), budget=D(20), f_v=FEE, a=A
    )
    assert result.trims[0].key == "A"
    assert result.fits
    hopeless = accounting.b3_trim(
        candidates=candidates, pools=(pool("0"),), other_held=(), budget=D(-100), f_v=FEE, a=A
    )
    assert [t.whole for t in hopeless.trims] == [True, True]
    assert not hopeless.fits


def test_a_step_up_at_7_days_minus_1_s_is_refused_and_at_7_days_admitted() -> None:
    state = g.steps_at()
    state, first = state.up(Venue.BINANCE, Ladder.RISK_PER_TRADE, g.clock())
    assert first is None
    _, early = state.up(Venue.BINANCE, Ladder.RISK_PER_TRADE, g.clock(g.NOW_NS + 7 * DAY - SECOND))
    assert early == GuardCode.CLIMB_STEP
    later, ok = state.up(Venue.BINANCE, Ladder.RISK_PER_TRADE, g.clock(g.NOW_NS + 7 * DAY))
    assert ok is None
    assert later.step(Venue.BINANCE, Ladder.RISK_PER_TRADE) == D("0.01")


@pytest.mark.parametrize("skew", [90 * DAY, -DAY, SECOND + 1])
def test_an_untrusted_boot_clock_accepts_no_step_up_and_no_latch_clear(skew: int) -> None:
    _, refused = g.steps_at().up(Venue.BINANCE, Ladder.RISK_PER_TRADE, g.clock(skew_ns=skew))
    assert refused == GuardCode.CLIMB_STEP
    machine = replace(
        latches.LatchMachine.clear((Venue.BINANCE,)),
        venues=MappingProxyType(
            {
                Venue.BINANCE: latches.VenueLatches(
                    daily_until_ns=g.NOW_NS, drawdown_until_ns=g.NOW_NS, fast_until_ns=None
                )
            }
        ),
        total=True,
    )
    later = g.clock(g.NOW_NS + 2 * DAY, skew_ns=skew)
    assert machine.expire(later) == (machine, ())
    assert machine.clear_total(later, venue=Venue.BINANCE) == (machine, False)


def test_the_pace_and_the_rest_are_measured_on_the_corrected_clock() -> None:
    stored = g.steps_at()
    stored, _ = stored.up(Venue.BINANCE, Ladder.RISK_PER_TRADE, g.clock())
    _, refused = stored.up(Venue.BINANCE, Ladder.RISK_PER_TRADE, g.clock(g.NOW_NS - SECOND))
    assert refused == GuardCode.CLIMB_STEP  # its last step up lies in the future
    condition = latches.VenueCondition(
        daily_headroom=D(1),
        drawdown_headroom=D(0),
        fast_headroom=D(1),
        fresh=True,
        estimated=False,
        flat=True,
    )
    machine, fired = latches.LatchMachine.clear((Venue.BINANCE,)).observe(
        conditions={Venue.BINANCE: condition},
        total_headroom=D(10),
        fast_total_headroom=D(1),
        every_venue_fresh=True,
        any_without_snapshot=False,
        now_ns=g.NOW_NS,
        rest_s=86_400,
    )
    assert [(f.kind, f.flatten) for f in fired] == [(latches.LatchKind.DRAWDOWN, False)]
    conditions = {Venue.BINANCE: condition}
    assert machine.expire(g.clock(g.NOW_NS + DAY - SECOND), conditions=conditions)[1] == ()
    assert machine.expire(g.clock(g.NOW_NS + DAY), conditions=conditions)[1] == (Venue.BINANCE,)


def test_a_kraken_daily_latch_leaves_binance_at_its_3_percent_step() -> None:
    venues = (Venue.BINANCE, Venue.KRAKEN)
    state = g.steps_at(venues, risk="0.03")
    condition = latches.VenueCondition(
        daily_headroom=D(0), drawdown_headroom=D(5), fast_headroom=D(1), fresh=True, estimated=False
    )
    machine, fired = latches.LatchMachine.clear(venues).observe(
        conditions={Venue.KRAKEN: condition},
        total_headroom=D(10),
        fast_total_headroom=D(1),
        every_venue_fresh=True,
        any_without_snapshot=False,
        now_ns=g.NOW_NS,
        rest_s=86_400,
    )
    for event in fired:
        state = state.reset(event.reset, event.venue, {Venue.KRAKEN: loss("0.1", "0")}, g.NOW_NS)
    assert state.step(Venue.BINANCE, Ladder.RISK_PER_TRADE) == D("0.03")
    assert state.step(Venue.KRAKEN, Ladder.RISK_PER_TRADE) == D("0.005")
    assert not machine.blocks(Venue.BINANCE, arming=True)
    assert machine.blocks(Venue.KRAKEN, arming=False)


def test_a_venue_stop_resets_only_its_venue_and_a_global_stop_every_venue() -> None:
    venues = (Venue.BINANCE, Venue.BYBIT)
    state = g.steps_at(venues, risk="0.03")
    venue_only = state.reset(steps.StopScope.VENUE, Venue.BYBIT, {}, g.NOW_NS)
    assert venue_only.step(Venue.BINANCE, Ladder.RISK_PER_TRADE) == D("0.03")
    everywhere = state.reset(steps.StopScope.EVERYWHERE, None, {}, g.NOW_NS)
    assert {everywhere.step(v, Ladder.RISK_PER_TRADE) for v in venues} == {D("0.005")}


# --- G11: the latches --------------------------------------------------------------------------


def condition(
    d: str = "1", h: str = "1", fast: str = "1", *, estimated: bool = False
) -> latches.VenueCondition:
    return latches.VenueCondition(
        daily_headroom=D(d),
        drawdown_headroom=D(h),
        fast_headroom=D(fast),
        fresh=True,
        estimated=estimated,
    )


def observe(
    item: latches.VenueCondition, total: str = "1", *, fresh_all: bool = True, without: bool = False
) -> tuple[latches.LatchMachine, tuple[latches.Fired, ...]]:
    return latches.LatchMachine.clear((Venue.BINANCE,)).observe(
        conditions={Venue.BINANCE: replace(item, total_headroom=D(total), fresh=not without)},
        total_headroom=D(total),
        fast_total_headroom=D(1),
        every_venue_fresh=fresh_all,
        any_without_snapshot=without,
        now_ns=g.NOW_NS,
        rest_s=86_400,
    )


def test_d_v_zero_and_t_zero_fire_their_latches_and_estimates_never_trip() -> None:
    assert [f.kind for f in observe(condition(d="0"))[1]] == [latches.LatchKind.DAILY]
    assert observe(condition(d="0.00000001"))[1] == ()
    total = observe(condition(), total="0")[1]
    assert [(f.kind, f.reset, f.flatten) for f in total] == [
        (latches.LatchKind.TOTAL, steps.StopScope.VENUE, False)
    ]
    assert [f.kind for f in observe(condition(), total="0", fresh_all=False)[1]] == [
        latches.LatchKind.TOTAL
    ]
    assert observe(condition(estimated=True), total="-5")[1] == ()
    assert observe(condition(), total="-5", without=True)[1] == ()
    assert observe(condition(d="-1", h="-1", estimated=True))[1] == ()


def test_the_daily_latch_clears_at_the_next_utc_midnight() -> None:
    machine, _ = observe(condition(d="0"))
    midnight = latches.next_midnight_ns(g.NOW_NS)
    assert midnight % DAY == 0
    assert g.NOW_NS < midnight <= g.NOW_NS + DAY
    assert machine.blocks(Venue.BINANCE, arming=False)
    cleared, _ = machine.expire(g.clock(midnight))
    assert not cleared.blocks(Venue.BINANCE, arming=False)


def test_the_fast_latch_blocks_only_arming_entries() -> None:
    machine, fired = observe(condition(fast="0"))
    assert [(f.kind, f.reset) for f in fired] == [(latches.LatchKind.FAST, steps.StopScope.FAST)]
    assert machine.blocks(Venue.BINANCE, arming=True)
    assert not machine.blocks(Venue.BINANCE, arming=False)


def test_a_latched_venue_refuses_entries() -> None:
    machine, _ = observe(condition(d="0"))
    guard_state = replace(g.state(), latches=machine)
    assert g.run(g.entry(), guard_state=guard_state).code == GuardCode.LATCHED
    unstable, _ = latches.LatchMachine.clear(tuple(Venue)).unstable()
    assert g.run(g.entry(), guard_state=replace(g.state(), latches=unstable)).code == (
        GuardCode.LATCHED
    )


# --- the effect -------------------------------------------------------------------------------


def with_holding(
    position: cover.HeldPosition, item: rules.VenueView | None = None
) -> rules.GuardView:
    return g.view(replace(item or g.venue(), holdings=(g.holding(position),)))


def cancel(target: str, *, side: Side = Side.LONG) -> rules.GuardRequest:
    return replace(
        g.entry(side=side),
        action=rules.Action.CANCEL,
        order_type=None,
        price=None,
        size=None,
        target=target,
    )


def amend(target: str, order: cover.Conditional) -> rules.GuardRequest:
    return replace(
        g.entry(side=order.closes),
        action=rules.Action.AMEND,
        order_type=None,
        price=None,
        size=None,
        target=target,
        conditional=order,
    )


def test_cancels_are_reducing_except_the_cover_stop_of_an_open_position() -> None:
    position = g.held(
        stops=(
            g.stop_order(client_id="cover"),
            g.stop_order(client_id="tp", kind=cover.StopKind.TAKE_PROFIT),
        )
    )
    guard_view = with_holding(position)
    assert rules.classify_effect(cancel("tp"), guard_view) is GateEffect.RISK_REDUCING
    assert rules.classify_effect(cancel("unknown"), guard_view) is GateEffect.RISK_REDUCING
    assert rules.classify_effect(cancel("cover"), guard_view) is GateEffect.RISK_INCREASING
    two = g.held(stops=(g.stop_order(client_id="cover"), g.stop_order(client_id="second")))
    assert rules.classify_effect(cancel("cover"), with_holding(two)) is GateEffect.RISK_REDUCING
    closing = replace(position, whole_close_in_flight=True)
    assert rules.classify_effect(cancel("cover"), with_holding(closing)) is (
        GateEffect.RISK_REDUCING
    )
    assert rules.classify_effect(cancel("cover"), g.view()) is GateEffect.RISK_REDUCING


def test_amends_are_judged_as_the_order_will_stand_and_zero_is_a_cancel() -> None:
    short = g.held(
        side=Side.SHORT,
        stop="101",
        mark="100",
        stops=(g.stop_order(client_id="cover", closes=Side.SHORT, trigger="101"),),
    )
    guard_view = with_holding(short)
    zero = g.stop_order(client_id="cover", closes=Side.SHORT, trigger="0")
    assert rules.classify_effect(amend("cover", zero), guard_view) is GateEffect.RISK_INCREASING
    tighter = g.stop_order(client_id="cover", closes=Side.SHORT, trigger="100.5")
    assert rules.classify_effect(amend("cover", tighter), guard_view) is GateEffect.RISK_REDUCING
    looser = g.stop_order(client_id="cover", closes=Side.SHORT, trigger="102")
    assert rules.classify_effect(amend("cover", looser), guard_view) is GateEffect.RISK_INCREASING


def test_replace_stop_is_reducing_only_with_a_whole_valid_stop_at_or_tighter_than_s_star() -> None:
    guard_view = with_holding(g.held(stops=(g.stop_order(client_id="cover"),)))

    def replaced(order: cover.Conditional) -> GateEffect:
        request = replace(amend("cover", order), action=rules.Action.REPLACE_STOP)
        return rules.classify_effect(request, guard_view)

    assert replaced(g.stop_order(client_id="new", trigger="99.5")) is GateEffect.RISK_REDUCING
    assert replaced(g.stop_order(client_id="new", trigger="98")) is GateEffect.RISK_INCREASING
    limit = g.stop_order(client_id="new", trigger="99.5", execution=cover.StopExecution.LIMIT)
    assert replaced(limit) is GateEffect.RISK_INCREASING
    partial = g.stop_order(client_id="new", trigger="99.5", quantity="0.5")
    assert replaced(partial) is GateEffect.RISK_INCREASING


def test_reduce_only_orders_are_reducing_and_settings_are_settings() -> None:
    reduce = replace(g.entry(), reduce_only=True)
    assert rules.classify_effect(reduce, g.view()) is GateEffect.RISK_REDUCING
    stop = replace(g.entry(), action=rules.Action.CONDITIONAL, conditional=g.stop_order())
    assert rules.classify_effect(stop, g.view()) is GateEffect.RISK_REDUCING
    entry_stop = replace(stop, conditional=g.stop_order(reduce_only=False, quantity="1"))
    assert rules.classify_effect(entry_stop, g.view()) is GateEffect.RISK_INCREASING
    for action in rules.SETTING_ACTIONS:
        request = replace(g.entry(), action=action)
        assert rules.classify_effect(request, g.view()) is GateEffect.SETTING


def test_a_conditional_entry_and_a_market_entry_are_refused_by_form() -> None:
    stop = replace(
        g.entry(),
        action=rules.Action.CONDITIONAL,
        conditional=g.stop_order(reduce_only=False, quantity="1"),
    )
    assert g.run(stop).code == GuardCode.FORM
    market = replace(g.entry(), order_type=rules.OrderType.MARKET)
    assert (g.run(market).code, g.run(market).kind) == (GuardCode.FORM, RefusalKind.CATEGORICAL)


def test_a_stop_on_the_profit_side_or_a_looser_attached_stop_is_refused() -> None:
    assert g.run(g.entry(), env=g.envelope(stop="101")).code == GuardCode.STOP_SIDE
    attached = replace(g.entry(), attached_stop=D("98"))
    assert g.run(attached).code == GuardCode.STOP_SIDE
    tighter = replace(g.entry(), attached_stop=D("99.5"))
    assert g.run(tighter).code is None


def test_a_stop_through_the_mark_is_categorical_only_against_the_cited_mark() -> None:
    item = replace(g.venue(), markets=MappingProxyType({g.SYMBOL: g.market("98.5")}))
    guard_view = g.view(item)
    cited_mark = rules.MarkHistory(
        ticks=MappingProxyType(
            {(Venue.BINANCE, g.SYMBOL): (rules.MarkTick(event_ms=g.NOW_MS - 100, mark=D(100)),)}
        )
    )
    race = g.run(g.entry(), guard_view, history=cited_mark)
    assert (race.code, race.kind) == (GuardCode.STOP_SIDE_MARK, RefusalKind.RACE)
    both = g.run(g.entry(), guard_view)
    assert (both.code, both.kind) == (GuardCode.STOP_SIDE, RefusalKind.CATEGORICAL)


def test_a_product_that_is_not_built_is_refused_even_when_it_reduces() -> None:
    spot = replace(g.entry(side=Side.SHORT), product="SPOT", reduce_only=True)
    decision = g.run(spot, with_envelope=False)
    assert (decision.code, decision.kind) == (GuardCode.ALLOWLIST, RefusalKind.CATEGORICAL)
    unknown = replace(g.entry(), product=Family.UNKNOWN.value)
    assert g.run(unknown).code == GuardCode.ALLOWLIST


def test_risk_reducing_requests_pass_under_every_latch_halt_staleness_and_canary() -> None:
    machine, _ = latches.LatchMachine.clear(tuple(Venue)).unstable()
    stale = replace(
        g.venue(),
        switch=VenueSwitchState.STOPPED,
        permission=PermissionState.ON,
        freshness=replace(g.fresh(), unrestored=True, journal_writable=False),
    )
    guard_view = replace(g.view(stale), live_on=False, halt=True)
    canary = rules.CanaryState(
        active=True,
        evidence_venue=Venue.BYBIT,
        drill_slot_reserved=True,
        other_venues=rules.CanaryPolicy.PAUSE,
        opened=MappingProxyType({Venue.BINANCE: 9}),
    )
    reduce = replace(g.entry(), reduce_only=True)
    decision = g.run(
        reduce,
        guard_view,
        guard_state=replace(g.state(), latches=machine),
        canary=canary,
        with_envelope=False,
        cited=False,
    )
    assert decision.verdict is rules.Verdict.PASS
    assert decision.effect is GateEffect.RISK_REDUCING


def test_the_envelope_rules() -> None:
    assert g.run(g.entry(), env=g.envelope(effect=GateEffect.RISK_REDUCING)).code == (
        GuardCode.ENVELOPE_MISMATCH
    )
    system = g.run(g.entry(), env=g.envelope(origin=GateOrigin.SYSTEM))
    assert (system.code, system.kind) == (GuardCode.ENVELOPE_MISMATCH, RefusalKind.CATEGORICAL)
    assert g.run(g.entry(), with_envelope=False).code == GuardCode.ENVELOPE_MISMATCH
    fabricated = g.run(g.entry(), cited=None)
    assert (fabricated.code, fabricated.kind) == (
        GuardCode.ENVELOPE_MISMATCH,
        RefusalKind.CATEGORICAL,
    )
    old = g.cited_from(g.view(), g.steps_at(), as_of_ns=g.NOW_NS - 6 * SECOND)
    stale = g.run(g.entry(), cited=old)
    assert (stale.code, stale.kind) == (GuardCode.ENVELOPE_STALE, RefusalKind.RACE)
    no_tick = g.run(g.entry(), history=rules.MarkHistory(ticks=MappingProxyType({})))
    assert no_tick.code == GuardCode.ENVELOPE_STALE


# --- the snapshot rule ---------------------------------------------------------------------------


def test_a_2_1_percent_e_v_fall_between_snapshot_and_gate_is_a_race() -> None:
    cited = g.cited_from(g.view(g.venue(equity="200")), g.steps_at())
    decision = g.run(g.entry(size="0.75"), g.view(g.venue(equity="195.8")), cited=cited)
    assert (decision.code, decision.kind) == (GuardCode.RISK_PER_TRADE_RACE, RefusalKind.RACE)
    both = g.run(g.entry(size="0.75"), g.view(g.venue(equity="195.8")))
    assert (both.code, both.kind) == (GuardCode.RISK_PER_TRADE, RefusalKind.CATEGORICAL)


def test_a_ladder_reset_after_the_cited_snapshot_is_a_race() -> None:
    guard_view = g.view()
    cited = g.cited_from(guard_view, g.steps_at(risk="0.01"))
    decision = g.run(g.entry(size="1.1386"), guard_view, cited=cited)
    assert decision.code == GuardCode.RISK_PER_TRADE_RACE


def test_w_exactly_at_r_e_v_passes_and_one_step_more_is_refused() -> None:
    guard_view = g.view(g.venue(equity="263.48"))
    assert g.run(g.entry(size="1"), guard_view).code is None
    assert g.run(g.entry(size="1.001"), guard_view).code == GuardCode.RISK_PER_TRADE


# --- G8, G9, G9g, G10 ---------------------------------------------------------------------------


def pending(symbol: str, *, w: str = "0", notional: str = "0") -> rules.Pending:
    return rules.Pending(
        symbol=symbol,
        side=Side.LONG,
        pool_id="BINANCE.USDT",
        w_usd=D(w),
        f_next_usd=D(0),
        notional_usd=D(notional),
        leverage=10,
        arming=False,
        declared_stop=D(99),
        inverse=False,
    )


def test_g8_counts_distinct_pairs_so_an_add_or_a_twap_slice_does_not_raise_it() -> None:
    others = (*(pending(f"S{i}USDT") for i in range(9)), pending("S0USDT"))
    position = g.held(qty="0.2")
    item = replace(
        g.add_symbol(g.venue(), "XRPUSDT"), holdings=(g.holding(position),), pending=others
    )
    guard_view = g.view(item)
    assert g.run(g.entry(size="0.2"), guard_view).code is None
    new = g.run(
        g.entry(symbol="XRPUSDT", coin="XRP", size="0.2"),
        guard_view,
        env=g.envelope(symbol="XRPUSDT"),
    )
    assert new.code == GuardCode.OPEN_POSITIONS


def gap_position(symbol: str = g.SYMBOL, *, venue: Venue = Venue.BINANCE) -> rules.Holding:
    position = g.held(symbol=symbol, qty="15.1814", margin="72.29", liq_fee="0.91")
    pool_id = "KRAKEN.FLEX" if venue is Venue.KRAKEN else f"{venue}.USDT"
    return g.holding(position, pool=pool_id, entry_fee="0.91")


def test_gap_budget_golden_per_position_terms() -> None:
    n = 20 / (F(1) / 100 + F(FEE) * F(199, 100) + F(A) * F(99, 100))
    term = accounting.gap_terms(
        held=(),
        pending=(accounting.GapPending(notional_usd=up(n), leverage=21, f_v=FEE),),
    )
    assert q2(up(n)) == D("1518.14")
    assert q2(up(n / 21)) == D("72.29")
    assert q2(term) == D("74.11")
    assert 4 * term <= 320 < 5 * term
    two_at_15 = accounting.gap_terms(
        held=(),
        pending=(accounting.GapPending(notional_usd=up(n), leverage=15, f_v=FEE),) * 2,
    )
    assert two_at_15 > 202


def gap_scene(*, gap_budget_on: bool) -> rules.GuardDecision:
    venues = []
    for v in (Venue.BINANCE, Venue.BYBIT, Venue.OKX, Venue.KRAKEN):
        item = g.kraken_venue() if v is Venue.KRAKEN else g.venue(v, leverage=21)
        if v is Venue.BINANCE:
            item = g.add_symbol(item, "ETHUSDT", leverage=21)
        venues.append(replace(item, holdings=(gap_position(venue=v),)))
    return g.run(
        g.entry(symbol="ETHUSDT", coin="ETH", size="15.1814"),
        g.view(*venues),
        env=g.envelope(symbol="ETHUSDT", leverage=21),
        guard_steps=top(*(item.venue for item in venues)),
        guard_ceilings=g.ceilings(gap_budget_on=gap_budget_on),
    )


def test_the_fifth_gap_entry_is_refused_by_g9g_while_g9_alone_passes_it() -> None:
    refused = gap_scene(gap_budget_on=True)
    assert (refused.code, refused.kind) == (GuardCode.HEADROOM_GAP, RefusalKind.RACE)
    assert gap_scene(gap_budget_on=False).code is None


def test_another_venues_gap_snapshot_does_not_spend_this_venues_budget() -> None:
    snapshot = staleness.VenueSnapshot(
        equity_usd=D(200),
        day_start_usd=D(200),
        reference_usd=D(200),
        at_risk_usd=D(0),
        open_pairs=1,
        fast_used_usd=D(0),
        as_of_ns=g.NOW_NS - 60 * SECOND,
    )
    stale = replace(g.venue(Venue.BYBIT), fresh=False, snapshot=snapshot, gap_snapshot_usd=D(300))
    decision = g.run(g.entry(), g.view(g.venue(), stale))
    assert decision.code is None
    calm = replace(stale, gap_snapshot_usd=D(10))
    assert g.run(g.entry(), g.view(g.venue(), calm)).code is None


def coin_scene(request: rules.GuardRequest, env_symbol: str, stop: str) -> rules.GuardDecision:
    inverse = g.tiers(("0", "0.004"))
    item = g.add_symbol(
        g.venue(),
        "BTCUSD",
        mark="80000",
        contract_size="100",
        tick="0.1",
        min_size="1",
        table=inverse,
    )
    item = g.add_symbol(
        item,
        "BTCUSD_260327",
        mark="80000",
        contract_size="100",
        tick="0.1",
        min_size="1",
        table=inverse,
    )
    long = g.held(
        symbol="BTCUSD",
        qty="15",
        entry_price="80000",
        stop="79200",
        mark="80000",
        contract_size="100",
        margin="150",
        stops=(g.stop_order(trigger="79200"),),
    )
    item = replace(
        item,
        pools=(
            accounting.PoolBalance(
                pool_id="BINANCE.BTC", wallet_usd=D(200), margin_balance_usd=D(200)
            ),
            accounting.PoolBalance(
                pool_id="BINANCE.USDT", wallet_usd=D(0), margin_balance_usd=D(0)
            ),
        ),
        coin_pools=MappingProxyType(g.coin_pool("BINANCE.BTC", collateral="0.0025", index="80000")),
        holdings=(g.holding(long, pool="BINANCE.BTC", liquidation_price="72000"),),
    )
    guard_view = g.view(item, q24_usd=True)
    a_v = rules.venue_at_risk(item, f_v=FEE, a=A, now_ns=g.NOW_NS, q24_usd=True)
    assert q2(a_v) == D("21.80")
    return g.run(
        request, guard_view, env=g.envelope(symbol=env_symbol, stop=stop), guard_steps=top()
    )


def test_coin_pool_golden_a_v_21_80_refuses_a_second_inverse_long() -> None:
    second = g.entry(
        symbol="BTCUSD_260327", price="80000", size="15", product=Family.COIN_M_DELIVERY.value
    )
    assert coin_scene(second, "BTCUSD_260327", "79200").code == GuardCode.HEADROOM_DAILY


def test_coin_pool_golden_refuses_a_btcusdt_w_20_entry_beside_the_coin_m_long() -> None:
    decision = coin_scene(g.entry(size="15.1814"), g.SYMBOL, "99")
    assert decision.code == GuardCode.HEADROOM_DAILY


def test_a_venue_without_snapshot_counts_zero_in_r_so_the_others_trade() -> None:
    lost = replace(
        g.venue(Venue.BINANCE, equity="500"),
        fresh=False,
        snapshot=None,
        freshness=replace(g.fresh(), unrestored=True),
    )
    others = [
        g.venue(Venue.BYBIT, equity="100"),
        g.venue(Venue.OKX, equity="100"),
        g.kraken_venue(equity="100"),
    ]
    guard_view = g.view(lost, *others)
    decision = g.run(g.entry(v=Venue.BYBIT, size="0.3"), guard_view)
    assert decision.code is None
    on_binance = g.run(g.entry(size="0.3"), guard_view)
    assert on_binance.code == GuardCode.UNRESTORED


def test_g10_counts_net_arming_loss_and_checks_each_venue() -> None:
    authorities = {g.AUTH: g.authority(AuthorityKind.ARMING)}
    env = g.envelope(kind=AuthorityKind.ARMING)
    fees_only = replace(g.venue(), arming_day=replace(g.venue().arming_day, fees_usd=D(5)))
    decision = g.run(g.entry(), g.view(fees_only, authorities=authorities), env=env)
    assert decision.code == GuardCode.FAST_BUDGET
    calm = g.run(g.entry(), g.view(g.venue(), authorities=authorities), env=env)
    assert calm.code is None
    loser = g.held(symbol="XRPUSDT", qty="5", stop="99", mark="100")
    base = g.add_symbol(g.venue(), "XRPUSDT")
    not_arming = replace(base, holdings=(g.holding(loser, arming=False),))
    assert g.run(g.entry(), g.view(not_arming, authorities=authorities), env=env).code is None
    arming = replace(base, holdings=(g.holding(loser, arming=True),))
    assert g.run(g.entry(), g.view(arming, authorities=authorities), env=env).code == (
        GuardCode.FAST_BUDGET
    )
    near = replace(g.venue(), arming_day=replace(g.venue().arming_day, fees_usd=D("3.9")))
    rich = g.venue(Venue.BYBIT, equity="10000")
    per_venue = g.run(g.entry(), g.view(near, rich, authorities=authorities), env=env)
    assert per_venue.code == GuardCode.FAST_BUDGET


# --- protection: VALID_STOP, cover, S*, X_pos, G14 ----------------------------------------------


@pytest.mark.parametrize(
    "order",
    [
        g.stop_order(execution=cover.StopExecution.LIMIT),
        g.stop_order(kind=cover.StopKind.TRAILING),
        g.stop_order(kind=cover.StopKind.TAKE_PROFIT),
        g.stop_order(price_protect=True),
        g.stop_order(source=cover.TriggerSource.LAST),
        g.stop_order(acknowledged=False),
        g.stop_order(trigger="98"),
        g.stop_order(trigger="100.5"),
        g.stop_order(closes=Side.SHORT),
        g.stop_order(reduce_only=False, quantity="1"),
    ],
)
def test_only_the_pinned_form_is_a_valid_stop(order: cover.Conditional) -> None:
    assert not cover.valid_stop(order, side=Side.LONG, declared_stop=D(99), mark=D(100))
    assert cover.valid_stop(g.stop_order(), side=Side.LONG, declared_stop=D(99), mark=D(100))


def test_cover_sums_partial_stops_and_s_star_moves_only_with_whole_cover() -> None:
    position = g.held(
        qty="1",
        stops=(
            g.stop_order(client_id="a", trigger="99.5", quantity="0.5"),
            g.stop_order(client_id="b", trigger="99.2", quantity="0.5"),
        ),
    )
    assert cover.cover(position, D("99.5")) == F(1, 2)
    assert not cover.has_whole_cover(position, D("99.5"))
    assert cover.has_whole_cover(position, D("99.2"))
    assert cover.s_star(position) == D("99.2")
    partial = g.held(
        qty="1",
        stops=(
            g.stop_order(trigger="99", quantity="1"),
            g.stop_order(client_id="tiny", trigger="99.9", quantity="0.01"),
        ),
    )
    assert cover.s_star(partial) == D(99)


def test_the_tiny_stop_bypass_is_refused() -> None:
    tiny = g.stop_order(client_id="tiny", trigger="99.9", quantity="0.01")
    position = g.held(qty="15", margin="150", stops=(g.stop_order(client_id="cover"), tiny))
    plain = replace(position, stops=(g.stop_order(client_id="cover"),))
    assert cover.s_star(position) == D(99)
    assert cover.x_pos(position, f_v=FEE, a=A, now_ns=g.NOW_NS) == cover.x_pos(
        plain, f_v=FEE, a=A, now_ns=g.NOW_NS
    )
    item = replace(
        g.add_symbol(g.venue(), "XRPUSDT"),
        holdings=(g.holding(position),),
        realized_day_net_usd=D(-20),
    )
    guard_view = g.view(item)
    more = g.run(
        g.entry(symbol="XRPUSDT", coin="XRP", size="3.8"),
        guard_view,
        env=g.envelope(symbol="XRPUSDT"),
        guard_steps=top(),
    )
    assert more.code == GuardCode.HEADROOM_DAILY
    assert rules.classify_effect(cancel("tiny"), guard_view) is GateEffect.RISK_REDUCING
    removal = g.run(cancel("cover"), guard_view, guard_steps=top())
    assert removal.effect is GateEffect.RISK_INCREASING
    assert removal.code == GuardCode.HEADROOM_DAILY


def test_x_pos_at_s_star_through_the_mark_and_without_cover() -> None:
    covered = g.held(qty="2", entry_price="100", stop="99")
    assert cover.x_pos(covered, f_v=FEE, a=A, now_ns=g.NOW_NS) == D(-2) - D("0.0026") * 2 * 99
    through = replace(covered, mark=D(98))
    assert cover.x_pos(through, f_v=FEE, a=A, now_ns=g.NOW_NS) == D(-4) - D("0.0026") * 2 * 98
    bare = replace(covered, stops=(), grew_at_ns=g.NOW_NS - 11 * SECOND)
    assert cover.x_pos(bare, f_v=FEE, a=A, now_ns=g.NOW_NS) == D("-10.06")
    fresh_fill = replace(bare, grew_at_ns=g.NOW_NS - 9 * SECOND)
    w = accounting.w_linear(price=D(100), stop=D(99), qty=D(2), f_v=FEE, a=A)
    assert cover.x_pos(fresh_fill, f_v=FEE, a=A, now_ns=g.NOW_NS) == -w


def test_an_inverse_x_pos_charges_both_fees_as_the_coin_pool_golden_reads() -> None:
    long = g.held(
        qty="15",
        entry_price="80000",
        stop="79200",
        mark="80000",
        contract_size="100",
        stops=(g.stop_order(trigger="79200"),),
    )
    assert cover.x_pos(long, f_v=FEE, a=A, now_ns=g.NOW_NS) == D("-19.8")


def test_entries_wait_for_whole_cover_10_s_after_a_growing_fill() -> None:
    bare = g.held(qty="0.1", stops=(), grew_at_ns=g.NOW_NS - 11 * SECOND)
    item = replace(g.add_symbol(g.venue(), "XRPUSDT"), holdings=(g.holding(bare),))
    request = g.entry(symbol="XRPUSDT", coin="XRP")
    env = g.envelope(symbol="XRPUSDT")
    race = g.run(request, g.view(item), env=env)
    assert (race.code, race.kind) == (GuardCode.PROTECTION_FLOOR_RACE, RefusalKind.RACE)
    cited = g.cited_from(g.view(item), g.steps_at())
    cited = replace(
        cited,
        venues=MappingProxyType(
            {Venue.BINANCE: replace(cited.venues[Venue.BINANCE], unprotected=True)}
        ),
    )
    both = g.run(request, g.view(item), env=env, cited=cited)
    assert (both.code, both.kind) == (GuardCode.PROTECTION_FLOOR, RefusalKind.CATEGORICAL)
    young = replace(bare, grew_at_ns=g.NOW_NS - 9 * SECOND)
    assert g.run(request, g.view(replace(item, holdings=(g.holding(young),))), env=env).code is None


# --- G2, G3, G5 -------------------------------------------------------------------------------


def test_g3_switches_and_freshness() -> None:
    assert g.run(g.entry(), replace(g.view(), live_on=False)).code == GuardCode.LIVE_OFF
    assert g.run(g.entry(), replace(g.view(), halt=True)).code == GuardCode.HALT
    stopped = replace(g.venue(), switch=VenueSwitchState.STOPPED)
    assert g.run(g.entry(), g.view(stopped)).code == GuardCode.VENUE_STOPPED
    stale = replace(g.venue(), freshness=replace(g.fresh(), equity_age_ms=120_001))
    assert g.run(g.entry(), g.view(stale)).code == GuardCode.VIEW_STALE
    exposed = replace(g.venue(), freshness=replace(g.fresh(exposed=True), equity_age_ms=10_001))
    assert g.run(g.entry(), g.view(exposed)).code == GuardCode.VIEW_STALE


def test_mark_freshness_golden_okx_unchanged_8_s_on_a_healthy_channel_passes() -> None:
    assert staleness.mark_fresh(Venue.OKX, staleness.MarkAge(age_ms=8_000, healthy=True))
    assert staleness.mark_fresh(Venue.OKX, staleness.MarkAge(age_ms=12_000, healthy=True))
    assert not staleness.mark_fresh(Venue.OKX, staleness.MarkAge(age_ms=12_001, healthy=True))
    assert not staleness.mark_fresh(Venue.OKX, staleness.MarkAge(age_ms=8_000, healthy=False))
    assert not staleness.mark_fresh(Venue.BINANCE, staleness.MarkAge(age_ms=8_000, healthy=True))
    okx = replace(g.venue(Venue.OKX), freshness=g.fresh(mark_age_ms=8_000))
    assert g.run(g.entry(v=Venue.OKX), g.view(okx)).code is None


def test_g2_permission_states() -> None:
    on = replace(g.venue(Venue.BYBIT), permission=PermissionState.ON)
    assert g.run(g.entry(), g.view(g.venue(), on)).code == GuardCode.PERMISSION
    resume = HumanResume(
        resume_id="r1",
        kind=HumanResumeKind.WITHDRAW_PERMISSION_OTHERS,
        scope=(Venue.BINANCE,),
        at_ns=g.NOW_NS,
    )
    resumed = replace(g.view(g.venue(), on), human_resumes=(resume,))
    assert g.run(g.entry(), resumed).code is None
    unknown = replace(g.venue(), permission=PermissionState.UNKNOWN)
    assert g.run(g.entry(), g.view(unknown)).code == GuardCode.PERMISSION
    other_unknown = replace(g.venue(Venue.BYBIT), permission=PermissionState.UNKNOWN)
    assert g.run(g.entry(), g.view(g.venue(), other_unknown)).code is None
    unapproved = replace(g.venue(), fingerprint_approved=False)
    assert g.run(g.entry(), g.view(unapproved)).code == GuardCode.PERMISSION


def test_g5_authority_coverage_and_expiry() -> None:
    assert g.run(g.entry(), env=g.envelope(ref="nope")).code == GuardCode.NO_BRAIN_AUTHORITY
    assert g.run(g.entry(coin="DOGE")).code == GuardCode.NO_BRAIN_AUTHORITY
    big = replace(g.authority(), size_factor=D("1.01"))
    assert g.run(g.entry(), g.view(authorities={g.AUTH: big})).code == GuardCode.NO_BRAIN_AUTHORITY
    excluded = replace(g.authority(), exclude_venues=(Venue.BINANCE,))
    assert g.run(g.entry(), g.view(authorities={g.AUTH: excluded})).code == (
        GuardCode.NO_BRAIN_AUTHORITY
    )
    expired = replace(g.authority(), valid_until_utc_ns=g.NOW_NS)
    decision = g.run(g.entry(), g.view(authorities={g.AUTH: expired}))
    assert (decision.code, decision.kind) == (GuardCode.AUTHORITY_EXPIRED, RefusalKind.RACE)


def test_g5_manual_book_needs_its_session_and_its_hourly_cap() -> None:
    env = g.envelope(origin=GateOrigin.MANUAL)
    assert g.run(g.entry(), env=env).code == GuardCode.NO_BRAIN_AUTHORITY
    session = rules.ManualSession(
        venues=frozenset({Venue.BINANCE}),
        symbols=frozenset({g.SYMBOL}),
        risk_increasing_last_hour=19,
    )
    guard_state = replace(g.state(), manual=session)
    assert g.run(g.entry(), env=env, guard_state=guard_state).code is None
    busy = replace(g.state(), manual=replace(session, risk_increasing_last_hour=20))
    assert g.run(g.entry(), env=env, guard_state=busy).code == GuardCode.RATE


# --- G12 ---------------------------------------------------------------------------------------


def band(
    side: Side,
    price: str,
    *,
    mark: str = "60000",
    ask: str = "60001",
    bid: str = "59999",
    tick: str = "0.1",
    ask_age: int = 0,
) -> bool:
    return rules.band_admits(
        rules.Band(
            side=side,
            price=D(price),
            mark=D(mark),
            ask=D(ask),
            ask_age_ms=ask_age,
            bid=D(bid),
            bid_age_ms=0,
            tick=D(tick),
            cap_bps=D(15),
            spread_bps=D(20),
            tolerance=BandToleranceRule(min_bps=D(5), min_ticks=2),
        )
    )


def test_g12_band_goldens() -> None:
    assert band(Side.LONG, "60121.0")
    assert not band(Side.LONG, "60121.1")
    assert band(Side.SHORT, "59879.1")
    assert not band(Side.SHORT, "59879.0")
    assert band(Side.LONG, "59700")
    assert band(Side.SHORT, "60300")
    assert not band(Side.LONG, "1.2000", mark="1.000", ask="1.2000", bid="1.1985", tick="0.0001")


def test_g12_uses_the_best_ask_only_while_it_is_fresh() -> None:
    assert band(Side.LONG, "100.25", mark="100", ask="101", bid="99.9", tick="0.01")
    assert not band(
        Side.LONG, "100.25", mark="100", ask="101", bid="99.9", tick="0.01", ask_age=3_001
    )


def test_g12_at_the_gate() -> None:
    item = replace(
        g.venue(),
        markets=MappingProxyType({g.SYMBOL: g.market("60000", ask="60001", bid="59999")}),
        instruments=MappingProxyType({g.SYMBOL: g.instrument(tick="0.1")}),
    )
    env = g.envelope(stop="59500")
    assert g.run(g.entry(price="60121.0", size="0.001"), g.view(item), env=env).code is None
    refused = g.run(g.entry(price="60121.1", size="0.001"), g.view(item), env=env)
    assert (refused.code, refused.kind) == (GuardCode.PRICE_BAND, RefusalKind.RACE)


def test_g12_liquidity_limits() -> None:
    young = replace(
        g.venue(),
        instruments=MappingProxyType(
            {g.SYMBOL: replace(g.instrument(), listed_at_ns=g.NOW_NS - 71 * 3_600 * SECOND)}
        ),
    )
    assert g.run(g.entry(), g.view(young)).code == GuardCode.LIQUIDITY
    thin = replace(
        g.venue(),
        instruments=MappingProxyType(
            {g.SYMBOL: replace(g.instrument(), quote_volume_24h=D(4_999_999))}
        ),
    )
    assert g.run(g.entry(), g.view(thin)).code == GuardCode.LIQUIDITY
    wide = replace(
        g.venue(), markets=MappingProxyType({g.SYMBOL: g.market(ask="100.2", bid="99.8")})
    )
    assert g.run(g.entry(), g.view(wide)).code == GuardCode.LIQUIDITY


# --- G15, G16, G18 ----------------------------------------------------------------------------


def setting(action: rules.Action, **changes: object) -> rules.GuardRequest:
    request = replace(g.entry(), action=action, order_type=None, price=None, size=None, side=None)
    return replace(request, **changes)  # type: ignore[arg-type]


def run_setting(
    request: rules.GuardRequest,
    item: rules.VenueView | None = None,
    cited: rules.CitedFacts | bool = True,
) -> rules.GuardDecision:
    return g.run(
        request, g.view(item or g.venue()), env=g.envelope(effect=GateEffect.SETTING), cited=cited
    )


def test_g15_values() -> None:
    assert (
        run_setting(setting(rules.Action.MARGIN_TYPE, margin_mode=MarginMode.ISOLATED)).code is None
    )
    crossed = run_setting(setting(rules.Action.MARGIN_TYPE, margin_mode=MarginMode.CROSSED))
    assert (crossed.code, crossed.kind) == (GuardCode.SETTING, RefusalKind.CATEGORICAL)
    assert run_setting(setting(rules.Action.MODE, mode_target=rules.ModeTarget.HEDGE)).code == (
        GuardCode.SETTING
    )
    assert run_setting(setting(rules.Action.LEVERAGE, leverage=50)).code is None
    assert run_setting(setting(rules.Action.LEVERAGE, leverage=51)).code == GuardCode.LEVERAGE
    assert run_setting(setting(rules.Action.LEVERAGE, leverage=None)).code == GuardCode.SETTING


def test_g15_kraken_pnl_currency_leverage_preference_and_maker_protection() -> None:
    kraken = g.kraken_venue()
    usd = setting(rules.Action.PNL_CURRENCY, venue=Venue.KRAKEN, pnl_currency="USD")
    assert run_setting(usd, kraken).code is None
    eur = replace(usd, pnl_currency="EUR")
    assert run_setting(eur, kraken).code == GuardCode.SETTING
    above_max = setting(rules.Action.LEVERAGE, venue=Venue.KRAKEN, leverage=51)
    assert run_setting(above_max, kraken).code == GuardCode.LEVERAGE
    instrument = g.instrument(table=g.tiers(("0", "0.004"), initial="0.05"), kraken_multiplier="1")
    low_max = replace(kraken, instruments=MappingProxyType({g.SYMBOL: instrument}))
    over = run_setting(replace(above_max, leverage=25), low_max)
    assert (over.code, over.kind) == (GuardCode.LEVERAGE_RACE, RefusalKind.RACE)
    assert kraken.kraken is not None
    busy = replace(kraken, kraken=replace(kraken.kraken, maker_protected_busy=True))
    assert run_setting(replace(above_max, leverage=10), busy).code == GuardCode.SETTING_NOT_FLAT


def test_g15_flat_state_by_the_snapshot_rule() -> None:
    request = setting(rules.Action.LEVERAGE, leverage=5)
    resting = replace(g.venue(), resting=frozenset({g.SYMBOL}))
    race = run_setting(request, resting)
    assert (race.code, race.kind) == (GuardCode.SETTING_NOT_FLAT, RefusalKind.RACE)
    cited = g.cited_from(g.view(resting), g.steps_at())
    cited = replace(
        cited,
        venues=MappingProxyType(
            {Venue.BINANCE: replace(cited.venues[Venue.BINANCE], flat_symbols=frozenset())}
        ),
    )
    both = run_setting(request, resting, cited=cited)
    assert (both.code, both.kind) == (GuardCode.SETTING, RefusalKind.CATEGORICAL)


def canary(**changes: object) -> rules.CanaryState:
    base = rules.CanaryState(
        active=True,
        evidence_venue=Venue.BINANCE,
        drill_slot_reserved=False,
        other_venues=rules.CanaryPolicy.TRADE_AT_CAP,
        opened=MappingProxyType({}),
    )
    return replace(base, **changes)  # type: ignore[arg-type]


def test_g16_caps_r_eff_at_a_quarter_step_and_counts_two_positions() -> None:
    cited = g.cited_from(g.view(), top())
    cited = replace(
        cited,
        venues=MappingProxyType(
            {Venue.BINANCE: replace(cited.venues[Venue.BINANCE], canary_cap=D("0.025"))}
        ),
    )
    small = g.run(g.entry(size="3.7"), guard_steps=top(), canary=canary(), cited=cited)
    assert small.code is None
    capped = g.run(g.entry(size="3.9"), guard_steps=top(), canary=canary(), cited=cited)
    assert capped.code == GuardCode.RISK_PER_TRADE
    full = canary(opened=MappingProxyType({Venue.BINANCE: 2}))
    assert g.run(g.entry(), guard_steps=top(), canary=full).code == GuardCode.CANARY
    reserved = canary(opened=MappingProxyType({Venue.BINANCE: 1}), drill_slot_reserved=True)
    assert g.run(g.entry(), guard_steps=top(), canary=reserved).code == GuardCode.CANARY
    one = canary(opened=MappingProxyType({Venue.BINANCE: 1}))
    assert g.run(g.entry(), guard_steps=top(), canary=one).code is None
    session = rules.ManualSession(
        venues=frozenset({Venue.BINANCE}),
        symbols=frozenset({g.SYMBOL}),
        risk_increasing_last_hour=0,
    )
    manual = g.run(
        g.entry(),
        env=g.envelope(origin=GateOrigin.MANUAL),
        canary=full,
        guard_steps=top(),
        guard_state=replace(g.state(), manual=session),
    )
    assert manual.code is None
    paused = canary(evidence_venue=Venue.BYBIT, other_venues=rules.CanaryPolicy.PAUSE)
    assert g.run(g.entry(), guard_steps=top(), canary=paused).code == GuardCode.CANARY


def test_g18_lanes_and_the_bound_by_construction() -> None:
    use = rules.WeightUse(used=1_199, core_reduce_used=299, hold_until_ms=None)

    def lane(
        name: rules.Lane,
        cost: int = 2,
        *,
        open_cancel: bool = False,
        weight: rules.WeightUse = use,
        venue: Venue = Venue.BINANCE,
    ) -> GuardCode | None:
        return rules.weight_check(
            venue=venue,
            lane=name,
            cost=cost,
            use=weight,
            now_ms=g.NOW_MS,
            open_entry_cancel=open_cancel,
        )[0]

    assert lane(rules.Lane.CORE) == GuardCode.WEIGHT
    assert lane(rules.Lane.CORE, 1) is None
    assert lane(rules.Lane.CORE_REDUCE) == GuardCode.WEIGHT
    assert lane(rules.Lane.CORE_REDUCE, 1) is None
    assert lane(rules.Lane.CORE_REDUCE, open_cancel=True) is None
    assert lane(rules.Lane.BACKSTOP, 500) is None
    assert lane(rules.Lane.CORE, 0) is None
    assert lane(rules.Lane.CORE, 900, venue=Venue.KRAKEN) is None
    held = rules.WeightUse(used=0, core_reduce_used=0, hold_until_ms=g.NOW_MS + 7_000)
    code, retry = rules.weight_check(
        venue=Venue.BINANCE,
        lane=rules.Lane.CORE,
        cost=1,
        use=held,
        now_ms=g.NOW_MS,
        open_entry_cancel=False,
    )
    assert (code, retry) == (GuardCode.WEIGHT, 7_000)
    assert lane(rules.Lane.CORE_REDUCE, open_cancel=True, weight=held) is None
    assert (
        1_200
        + rules.GUARD_LANE_MAX
        + rules.CORE_REDUCE_MAX
        + rules.OPEN_ENTRY_CANCELS_MAX
        + (rules.BACKSTOP_LANE_MAX)
        == 1_890
        < rules.WEIGHT_POOLS[Venue.BINANCE]
    )


def test_a_reducing_cancel_is_refused_only_by_core_reduce_weight_with_retry_after() -> None:
    busy = replace(
        g.state(),
        weight=MappingProxyType(
            {Venue.BINANCE: rules.WeightUse(used=0, core_reduce_used=300, hold_until_ms=None)}
        ),
    )
    decision = g.run(cancel("x"), guard_state=busy, with_envelope=False, cited=False)
    assert (decision.code, decision.kind, decision.retry_after_ms) == (
        GuardCode.WEIGHT,
        RefusalKind.RACE,
        60_000,
    )
    entry_cancel = replace(
        g.venue(),
        own_orders=MappingProxyType({"x": rules.OwnOrder(open=True, risk_increasing_entry=True)}),
    )
    admitted = g.run(
        cancel("x"), g.view(entry_cancel), guard_state=busy, with_envelope=False, cited=False
    )
    assert admitted.verdict is rules.Verdict.PASS


# --- GV-0 ------------------------------------------------------------------------------------


def test_gv0_terms() -> None:
    snapshot = staleness.VenueSnapshot(
        equity_usd=D(100),
        day_start_usd=D(110),
        reference_usd=D(90),
        at_risk_usd=D(30),
        open_pairs=2,
        fast_used_usd=D(1),
        as_of_ns=g.NOW_NS,
    )
    since = staleness.SignedSince(w_usd=D(5), arming_w_usd=D(2), new_pairs=1)
    terms = staleness.gv0_terms(fresh=None, snapshot=snapshot, since=since, journal_pairs=0)
    assert (terms.equity_usd, terms.at_risk_usd, terms.reference_usd, terms.day_start_usd) == (
        D(65),
        D(0),
        D(90),
        D(0),
    )
    assert (terms.open_pairs, terms.fast_used_usd, terms.estimated) == (3, D(3), True)
    lost = staleness.gv0_terms(fresh=None, snapshot=None, since=since, journal_pairs=4)
    assert (lost.equity_usd, lost.reference_usd, lost.open_pairs, lost.without_snapshot) == (
        D(0),
        D(0),
        4,
        True,
    )


# --- tests aimed at the plan's listed mutations ---------------------------------------------------


def test_k_p_is_counted_once_per_pool() -> None:
    inverse = g.tiers(("0", "0.004"))
    item = g.add_symbol(g.venue(), "BTCUSD", mark="80000", contract_size="100", table=inverse)
    item = g.add_symbol(item, "BTCUSD_Q", mark="80000", contract_size="100", table=inverse)
    first = g.held(
        symbol="BTCUSD",
        qty="15",
        entry_price="80000",
        stop="79200",
        mark="80000",
        contract_size="100",
        stops=(g.stop_order(trigger="79200"),),
    )
    second = g.held(
        symbol="BTCUSD_Q",
        qty="10",
        entry_price="80000",
        stop="79000",
        mark="80000",
        contract_size="100",
        stops=(g.stop_order(trigger="79000"),),
    )
    item = replace(
        item,
        pools=(
            accounting.PoolBalance(
                pool_id="BINANCE.BTC", wallet_usd=D(200), margin_balance_usd=D(200)
            ),
        ),
        coin_pools=MappingProxyType(g.coin_pool("BINANCE.BTC", collateral="0.0025", index="80000")),
        holdings=(g.holding(first, pool="BINANCE.BTC"), g.holding(second, pool="BINANCE.BTC")),
    )
    a_v = rules.venue_at_risk(item, f_v=FEE, a=A, now_ns=g.NOW_NS, q24_usd=True)
    k_once = D("0.0025") * (80_000 - 79_000) * (1 + A)
    assert a_v == D("19.8") + D("15.7") + k_once
    assert rules.venue_at_risk(item, f_v=FEE, a=A, now_ns=g.NOW_NS, q24_usd=False) == D("35.5")


def test_another_venues_loss_never_blocks_the_selected_venue() -> None:
    lost = replace(g.venue(Venue.BYBIT, equity="100"), reference_usd=D(1000))
    decision = g.run(g.entry(), g.view(g.venue(), lost))
    assert decision.code is None


def test_an_add_sums_its_legs_at_the_gate() -> None:
    position = g.held(qty="0.5")
    item = replace(g.venue(), holdings=(g.holding(position),))
    assert g.run(g.entry(size="0.5"), g.view(item)).code == GuardCode.RISK_PER_TRADE
    assert g.run(g.entry(size="0.5")).code is None


def test_a_stop_on_the_profit_side_of_the_price_is_refused_even_below_the_mark() -> None:
    above = replace(g.venue(), markets=MappingProxyType({g.SYMBOL: g.market("102")}))
    decision = g.run(g.entry(), g.view(above), env=g.envelope(stop="101"))
    assert (decision.code, decision.kind) == (GuardCode.STOP_SIDE, RefusalKind.CATEGORICAL)


def test_a_stale_other_venue_cannot_spend_the_selected_venues_total_room() -> None:
    snapshot = staleness.VenueSnapshot(
        equity_usd=D(100),
        day_start_usd=D(100),
        reference_usd=D(300),
        at_risk_usd=D(0),
        open_pairs=0,
        fast_used_usd=D(0),
        as_of_ns=g.NOW_NS - 60 * SECOND,
    )
    stale = replace(
        g.venue(Venue.BYBIT, equity="1000"),
        fresh=False,
        snapshot=snapshot,
        reference_usd=D(300),
        gap_snapshot_usd=D(0),
    )
    decision = g.run(g.entry(), g.view(g.venue(), stale))
    assert decision.code is None


# --- B4 LIQ_BUFFER's arithmetic (QR2-07: measured against S*_pos, never the declared stop) ------


def b4_long(s_star: str = "79200") -> cover.HeldPosition:
    return g.held(
        qty="0.01",
        entry_price="80000",
        stop="79200",
        s_star=s_star,
        mark="80000",
        stops=(g.stop_order(trigger=s_star),),
    )


def b4_short(mark: str = "80000") -> cover.HeldPosition:
    return g.held(side=Side.SHORT, qty="0.01", entry_price="80000", stop="80800", mark=mark)


def test_b4_fires_when_the_liquidation_price_lies_less_than_b_stop_distances_beyond_s_star() -> (
    None
):
    # abs(entry - S*_pos) = 800 and B = 3: the line lies 3 x 800 = 2,400 beyond S*_pos
    long, short = b4_long(), b4_short()
    assert not cover.b4_breached(long, liquidation_price=D("76800"), buffer_mult=3)
    assert cover.b4_breached(long, liquidation_price=D("76800.1"), buffer_mult=3)
    assert not cover.b4_breached(short, liquidation_price=D("83200"), buffer_mult=3)
    assert cover.b4_breached(short, liquidation_price=D("83199.9"), buffer_mult=3)
    with pytest.raises(GuardInputError):
        cover.b4_breached(long, liquidation_price=D("76800"), buffer_mult=0)


def test_b4_is_measured_against_s_star_never_the_declared_stop() -> None:
    # S*_pos 79,600 (whole cover there): 3 x 400 = 1,200 beyond it is 78,400. Against the
    # declared 79,200 the line would be 76,800, and 78,400 would fire.
    tightened = b4_long(s_star="79600")
    assert not cover.b4_breached(tightened, liquidation_price=D("78400"), buffer_mult=3)
    assert cover.b4_breached(tightened, liquidation_price=D("78400.1"), buffer_mult=3)


def test_b4_never_fires_with_s_star_at_or_beyond_the_entry() -> None:
    for star in ("80000", "80400"):
        locked = b4_long(s_star=star)
        assert not cover.b4_breached(locked, liquidation_price=D("79999"), buffer_mult=3)


def test_b4_new_stop_is_the_liquidation_distance_over_b_plus_1_rounded_toward_the_entry() -> None:
    tick = D("0.1")
    # abs(80,000 - 77,000) / (3 + 1) = 750: S' = 79,250, tighter than S*_pos 79,200
    s_prime = cover.b4_stop(b4_long(), liquidation_price=D("77000"), buffer_mult=3, tick=tick)
    assert s_prime == D("79250")
    # 2,999.7 / 4 = 749.925: 79,250.075 rounds toward the entry, up to 79,250.1
    s_prime = cover.b4_stop(b4_long(), liquidation_price=D("77000.3"), buffer_mult=3, tick=tick)
    assert s_prime == D("79250.1")
    # a short: 3,000.3 / 4 = 750.075: 80,750.075 rounds toward the entry, down to 80,750.0
    s_prime = cover.b4_stop(b4_short(), liquidation_price=D("83000.3"), buffer_mult=3, tick=tick)
    assert s_prime == D("80750")
    # S' at or looser than S*_pos: B4 places nothing
    for star in ("79250", "79600"):
        long = b4_long(s_star=star)
        assert cover.b4_stop(long, liquidation_price=D("77000"), buffer_mult=3, tick=tick) is None


def test_b4_closes_instead_when_the_mark_is_already_through_s_prime() -> None:
    long = b4_long()
    assert not cover.b4_mark_through(replace(long, mark=D("79250.1")), D("79250"))
    assert cover.b4_mark_through(replace(long, mark=D("79250")), D("79250"))
    assert cover.b4_mark_through(b4_short(mark="80750.1"), D("80750"))
    assert not cover.b4_mark_through(b4_short(mark="80749.9"), D("80750"))


@pytest.mark.parametrize("has_holding", [False, True])
@pytest.mark.parametrize("with_limit_fields", [False, True])
def test_a_conditional_entry_amend_is_increasing(
    has_holding: bool, with_limit_fields: bool
) -> None:
    order = g.stop_order(client_id="pending-entry", reduce_only=False, quantity="1")
    request = amend("pending-entry", order)
    if with_limit_fields:
        request = replace(request, order_type=rules.OrderType.LIMIT, price=D(100), size=D(1))
    guard_view = with_holding(g.held()) if has_holding else g.view()
    assert rules.classify_effect(request, guard_view) is GateEffect.RISK_INCREASING


@pytest.mark.parametrize("with_limit_fields", [False, True])
def test_a_conditional_entry_amend_cannot_use_the_no_envelope_reducing_lane(
    with_limit_fields: bool,
) -> None:
    order = g.stop_order(client_id="pending-entry", reduce_only=False, quantity="1")
    request = amend("pending-entry", order)
    if with_limit_fields:
        request = replace(request, order_type=rules.OrderType.LIMIT, price=D(100), size=D(1))
    answer = g.run(request, with_envelope=False)
    assert answer.verdict is rules.Verdict.REFUSED
    assert answer.code is GuardCode.ENVELOPE_MISMATCH


@pytest.mark.parametrize("has_holding", [False, True])
@pytest.mark.parametrize("with_limit_fields", [False, True])
def test_a_conditional_entry_amend_is_refused_by_form(
    has_holding: bool, with_limit_fields: bool
) -> None:
    order = g.stop_order(client_id="pending-entry", reduce_only=False, quantity="1")
    request = amend("pending-entry", order)
    if with_limit_fields:
        request = replace(request, order_type=rules.OrderType.LIMIT, price=D(100), size=D(1))
    guard_view = with_holding(g.held()) if has_holding else g.view()
    answer = g.run(request, guard_view)
    assert answer.verdict is rules.Verdict.REFUSED
    assert answer.code is GuardCode.FORM


def test_a_noncover_reduce_only_conditional_amend_remains_reducing() -> None:
    order = g.stop_order(client_id="take-profit", kind=cover.StopKind.TAKE_PROFIT)
    request = amend("take-profit", order)
    guard_view = replace(with_holding(g.held()), halt=True)
    assert rules.classify_effect(request, guard_view) is GateEffect.RISK_REDUCING
    assert g.run(request, guard_view, with_envelope=False).verdict is rules.Verdict.PASS


@pytest.mark.parametrize(("size", "expected"), [("0.9", None), ("1", GuardCode.LEVERAGE_RACE)])
def test_kraken_venue_max_uses_the_applicable_usd_notional_tier(
    size: str, expected: GuardCode | None
) -> None:
    table = accounting.TierTable(
        basis=accounting.TierBasis.USD_NOTIONAL,
        tiers=(
            accounting.Tier(floor=D(0), maintenance_rate=D("0.004"), initial_rate=D("0.02")),
            accounting.Tier(floor=D(100), maintenance_rate=D("0.025"), initial_rate=D("0.05")),
        ),
        sha256=g.TIERS_SHA,
    )
    item = replace(
        g.venue(Venue.KRAKEN, leverage=30),
        instruments=MappingProxyType({g.SYMBOL: g.instrument(table=table, kraken_multiplier="1")}),
    )
    bound_notional = F(D(size)) * 100 * (1 + F(1, 30))
    im = F(5, 100) if bound_notional >= 100 else F(2, 100)
    venue_max = (1 / im).__floor__()
    assert (venue_max < 30) is (expected is GuardCode.LEVERAGE_RACE)
    answer = g.run(
        g.entry(v=Venue.KRAKEN, size=size),
        g.view(item),
        env=g.envelope(stop="99.99", leverage=30),
    )
    assert answer.code is expected
    assert answer.verdict is (rules.Verdict.PASS if expected is None else rules.Verdict.REFUSED)


def test_kraken_venue_max_refuses_a_missing_applicable_initial_margin() -> None:
    table = accounting.TierTable(
        basis=accounting.TierBasis.USD_NOTIONAL,
        tiers=(
            accounting.Tier(floor=D(0), maintenance_rate=D("0.004"), initial_rate=D("0.02")),
            accounting.Tier(floor=D(100), maintenance_rate=D("0.025"), initial_rate=None),
        ),
        sha256=g.TIERS_SHA,
    )
    item = replace(
        g.venue(Venue.KRAKEN, leverage=30),
        instruments=MappingProxyType({g.SYMBOL: g.instrument(table=table, kraken_multiplier="1")}),
    )
    answer = g.run(
        g.entry(v=Venue.KRAKEN, size="1"),
        g.view(item),
        env=g.envelope(stop="99.99", leverage=30),
    )
    assert answer.verdict is rules.Verdict.REFUSED
    assert answer.code is GuardCode.VIEW_STALE


@pytest.mark.parametrize("digits", [35, 40])
def test_coin_pool_low_preserves_a_wire_accepted_precise_stop(digits: int) -> None:
    stop = D("1." + "0" * (digits - 2) + "1")
    assert wire.encode(g.envelope(stop=str(stop)))
    inverse = accounting.InverseLong(
        stop=stop, pending=True, whole_cover=True, liquidation_price=None
    )
    low = accounting.coin_pool_low((inverse,))
    assert low is not None
    assert F(low) == F(stop)


@pytest.mark.parametrize("digits", [35, 40])
def test_coin_pool_reserve_does_not_round_its_low_up_past_the_index(digits: int) -> None:
    stop = D("1." + "0" * (digits - 2) + "1")
    index = D("1." + "0" * (digits - 2) + "2")
    assert wire.encode(g.envelope(stop=str(stop)))
    inverse = accounting.InverseLong(
        stop=stop, pending=True, whole_cover=True, liquidation_price=None
    )
    low = accounting.coin_pool_low((inverse,))
    got = accounting.coin_pool_k(collateral_coin=D(1), index_usd=index, low=low, a=A)
    expected = (F(index) - F(stop)) * (1 + F(A))
    assert expected > 0
    assert F(got) >= expected
    assert accounting.coin_pool_k(collateral_coin=D(1), index_usd=index, low=index, a=A) == 0
    assert accounting.coin_pool_low(()) is None


@pytest.mark.parametrize("digits", [35, 40])
def test_short_entry_risk_keeps_the_full_wire_accepted_declared_stop(digits: int) -> None:
    stop = D("1." + "0" * (digits - 2) + "1")
    env = g.envelope(stop=str(stop))
    assert wire.encode(env)
    exact_w = F(stop) - 1 + F(FEE) * (1 + F(stop)) + F(A) * F(stop)
    exact_cap = F(5, 1000) * F(D("0.64"))
    assert exact_w > exact_cap
    guard_view = g.view(g.venue(equity="0.64", mark="1"))
    answer = g.run(g.entry(price="1", size="1", side=Side.SHORT), guard_view, env=env)
    assert answer.verdict is rules.Verdict.REFUSED
    assert answer.code is GuardCode.RISK_PER_TRADE


@pytest.mark.parametrize("digits", [35, 40])
def test_a_precise_short_stop_still_allows_an_order_with_room(digits: int) -> None:
    stop = D("1." + "0" * (digits - 2) + "1")
    env = g.envelope(stop=str(stop))
    assert wire.encode(env)
    guard_view = g.view(g.venue(equity="0.64", mark="1"))
    answer = g.run(g.entry(price="1", size="0.5", side=Side.SHORT), guard_view, env=env)
    assert answer.verdict is rules.Verdict.PASS


@pytest.mark.parametrize("above", [False, True])
def test_g7_uses_the_full_accepted_position_quantity_at_a_tier_boundary(above: bool) -> None:
    quantity = "1.00000000000000000000000000000000001" if above else "1"
    threshold = D("105.000000000000000000000000000000001")
    table = accounting.TierTable(
        basis=accounting.TierBasis.USD_NOTIONAL,
        tiers=(
            accounting.Tier(floor=D(0), maintenance_rate=D("0.004"), initial_rate=None),
            accounting.Tier(floor=threshold, maintenance_rate=D("0.05"), initial_rate=None),
        ),
        sha256=g.TIERS_SHA,
    )
    item = replace(
        g.venue(leverage=20),
        instruments=MappingProxyType({g.SYMBOL: g.instrument(table=table)}),
    )
    # Independent GR1 oracle on exact accepted Decimal inputs, not a rounded tier probe.
    bound_notional = F(D(quantity)) * 100 * (1 + F(1, 20))
    assert (bound_notional >= F(threshold)) is above
    d = F(1, 100)
    mmr = F(5, 100) if above else F(4, 1000)
    m = max(F(5, 1000), mmr)
    limit = ((1 - 4 * d) / (4 * d + m)).__floor__()
    assert (limit < 20) is above
    answer = g.run(
        g.entry(size=quantity),
        g.view(item),
        env=g.envelope(leverage=20),
        guard_steps=top(),
    )
    assert answer.code is (GuardCode.LIQUIDATION_BUFFER if above else None)
    assert answer.verdict is (rules.Verdict.REFUSED if above else rules.Verdict.PASS)


@pytest.mark.parametrize("precise", [False, True])
def test_a_v_never_understates_the_exact_pool_pnl_fall(precise: bool) -> None:
    mark = "1.10000000000000000000000000000000001" if precise else "1.1"
    margin = "0.10000000000000000000000000000000001" if precise else "0.1"
    position = g.held(entry_price="2", stop="1", mark=mark)
    item = replace(
        g.venue(equity="1", mark=mark),
        pools=(
            accounting.PoolBalance(
                pool_id="BINANCE.USDT", wallet_usd=D(1), margin_balance_usd=D(margin)
            ),
        ),
        holdings=(g.holding(position),),
    )
    # Independent one-position subset oracle: execute the acknowledged whole stop1.
    u = F(D(mark)) - 2
    assert 1 + u == F(D(margin))
    x = 1 - 2 - (F(FEE) + F(A))
    before = min(F(1), 1 + u)
    after = 1 + x
    exact_fall = before - after
    got = rules.venue_at_risk(item, f_v=FEE, a=A, now_ns=g.NOW_NS, q24_usd=False)
    assert F(got) >= exact_fall


@pytest.mark.parametrize("precise", [False, True])
def test_b3_returns_the_actual_allowed_trim_that_its_fit_was_computed_with(precise: bool) -> None:
    step = D("0.10000000000000000000000000000000001") if precise else D("0.1")
    budget = D("0.900259999999999999999999999999999990026") if precise else D("0.90026")
    candidate = accounting.TrimCandidate(
        key="payer",
        pool_id="p",
        qty=D(1),
        step=step,
        min_qty=step,
        unit_cost_usd=D(1),
        x_pos_usd=D(0),
        unrealized_usd=D(0),
        f_next_usd=D(1),
    )
    got = accounting.b3_trim(
        candidates=(candidate,),
        pools=(accounting.PoolTerms(pool_id="p", unrealized_usd=D(0), k_usd=D(0)),),
        other_held=(),
        budget=budget,
        f_v=FEE,
        a=A,
    )
    assert got.fits
    assert len(got.trims) == 1
    cut = F(got.trims[0].qty)
    # Exact allowed step and actual returned quantity, not the producer's internal fit flag.
    assert cut == F(step)
    remaining_funding = 1 - cut
    actual_fee_and_slip = (F(FEE) + F(A)) * cut
    assert remaining_funding + actual_fee_and_slip <= F(budget)


@pytest.mark.parametrize("precise", [False, True])
def test_b4_keeps_the_exact_tick_price_it_selected_toward_the_entry(precise: bool) -> None:
    tick = D("0.010000000000000000000000000000000001") if precise else D("0.01")
    lp = D("1.0000000000000000000000000000000001") if precise else D(1)
    position = g.held(entry_price="2", stop="1", mark="2")
    price = cover.b4_stop(position, liquidation_price=lp, buffer_mult=3, tick=tick)
    assert price is not None
    raw = F(2) - (2 - F(lp)) / 4
    exact_tick_price = (raw / F(tick)).__ceil__() * F(tick)
    assert F(price) == exact_tick_price
    assert F(price) >= raw
    assert (F(price) / F(tick)).denominator == 1


@pytest.mark.parametrize("precise", [False, True])
def test_whole_short_cover_uses_its_actual_accepted_trigger_precision(precise: bool) -> None:
    trigger = "1.1000000000000000000000000000000001" if precise else "1.1"
    position = g.held(
        side=Side.SHORT,
        entry_price="1",
        stop="1.2",
        mark="1",
        stops=(g.stop_order(closes=Side.SHORT, trigger=trigger),),
    )
    assert cover.has_whole_cover(position, D(trigger))
    assert F(cover.s_star(position)) == F(D(trigger))
    price = cover.whole_cover_price(position, position.stops)
    assert price is not None
    assert F(price) == F(D(trigger))


# Add AFTER original-source RED only: new helper does not exist on original kernel.
# Additional imports: from decimal import Inexact, localcontext
# Additional import: from trader_safebox.guard.money import exact_decimal


@pytest.mark.parametrize("value", [F(0), F(1), F(-3, 20), F(7, 8), F(1, 5**40), F(12345, 10**39)])
def test_exact_terminating_values_ignore_the_ambient_context(value: F) -> None:
    with localcontext() as context:
        context.prec = 3
        context.traps[Inexact] = True
        assert F(exact_decimal(value)) == value


@pytest.mark.parametrize("value", [F(1, 3), F(2, 7)])
def test_exact_decimal_refuses_nonterminating_denominators(value: F) -> None:
    with pytest.raises(GuardInputError, match="terminating"):
        exact_decimal(value)


@pytest.mark.parametrize("value", [D("0.1"), 1, True, 0.1])
def test_exact_decimal_requires_an_exact_fraction(value: object) -> None:
    with pytest.raises(GuardInputError, match="Fraction"):
        exact_decimal(value)  # type: ignore[arg-type]  # exact runtime type boundary


# Cache-only additive ordinary test proposal; no execution/source application by reviewer.
# Reuses existing imports/builders of tests/safebox/test_guard_rules.py.


@pytest.mark.parametrize("trigger", [D(0), None], ids=["zero", "empty"])
def test_cancel_sentinel_amend_keeps_the_original_cover_loss_g14_route(
    trigger: D | None,
) -> None:
    position = g.held(stops=(g.stop_order(client_id="cover"),))
    guard_view = with_holding(position)
    # Zero/empty means CANCEL even when flags of a resulting entry are absent/false.
    order = replace(
        g.stop_order(client_id="cover", reduce_only=False, quantity="1"),
        trigger=trigger,
    )
    request = amend("cover", order)
    assert cover.is_cancel_sentinel(order)
    assert rules.classify_effect(request, guard_view) is GateEffect.RISK_INCREASING
    # Independent native fixture arithmetic: removing its only cover increases A to
    # isolated margin10 + liquidation fee.06, still below daily20/drawdown30/total80.
    before = F(1) + (F(FEE) + F(A)) * 99
    after = F(10) + F("0.06")
    assert before < after <= min(F("0.1") * 200, F("0.15") * 200, F("0.4") * 200)
    normal_cancel = g.run(cancel("cover"), guard_view)
    assert normal_cancel.verdict is rules.Verdict.PASS
    assert normal_cancel.code is None
    answer = g.run(request, guard_view)
    assert answer.effect is GateEffect.RISK_INCREASING
    assert answer.verdict is rules.Verdict.PASS
    assert answer.code is None
