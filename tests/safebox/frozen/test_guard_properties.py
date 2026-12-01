# FROZEN: invariant
"""Property file 1 of the safe box: the guard kernel's properties G-P1 to G-P11 (INVARIANT).

Owner document: .cache/si-design/PLAN.md task SI1 ("The oracles are written in Fraction from the
GR-1 text and never call the code under test": G-P1 to G-P5 and G-P7 to G-P11, the GV-0 and the
VENUE-scope properties, and the frozen pin CeilingView.f_v[KRAKEN] == kraken.json F_V == 0.0010),
section 4.5 (GR-1) and section 4.9 ("Frozen file kinds": removing or changing an existing node
here is LOCKED; adding a test function is SAFE_BOX).

Self-contained: it reads the safe box's own data files relative to its path and imports no
project test helper. Every generator is a seeded ``random.Random`` so a run is reproducible.
"""

import itertools
import json
import math
import random
from dataclasses import dataclass, replace
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from types import MappingProxyType

import pytest

from trader_safebox.guard import accounting, cover, latches, rules, staleness, steps
from trader_safebox.guard.money import Side
from trader_safebox.guard.nav import NavLedger
from trader_safebox.wire import (
    AuthorityKind,
    AuthoritySide,
    CeilingKey,
    CeilingView,
    Family,
    GateEffect,
    GateEnvelope,
    GateOrigin,
    Ladder,
    LiquidityLimits,
    MarginMode,
    PermissionState,
    RegisteredAuthority,
    Venue,
    VenueSwitchState,
)

ROOT = Path(__file__).resolve().parents[3]
DATA = ROOT / "src" / "trader_safebox" / "data"
D = Decimal
F = Fraction
FEE = F(6, 10_000)
SLIP = F(2, 1_000)
M_MIN = F(5, 1_000)
B = 3
NOW = 1_792_000_000_000_000_000
NOW_MS = NOW // 1_000_000
SECOND = 1_000_000_000
POOL = "BINANCE.USDT"
CASES = 160


def dec(value: Fraction) -> Decimal:
    """An exact Fraction with a terminating decimal as a Decimal (test inputs only)."""
    return Decimal(value.numerator) / Decimal(value.denominator)


def money(rng: random.Random, low: int, high: int) -> Decimal:
    return Decimal(rng.randint(low * 100, high * 100)) / 100


# --- the oracles (GR-1 text, Fraction; never the code under test) --------------------------------


def oracle_w(side: Side, price: Fraction, stop: Fraction, qty: Fraction) -> Fraction:
    """W = q (|P - S| + f_v (P + S) + a S) (linear)."""
    del side
    return qty * (abs(price - stop) + FEE * (price + stop) + SLIP * stop)


def oracle_phi(side: Side, predicted: Fraction, last: Fraction) -> Fraction:
    sign = 1 if side is Side.LONG else -1
    return max(F(0), sign * predicted, sign * last)


def oracle_x(side: Side, entry: Fraction, exit_price: Fraction, qty: Fraction) -> Fraction:
    """X_pos at the exit (linear): side q (X - P) - f_v q X - a q X."""
    sign = 1 if side is Side.LONG else -1
    return sign * qty * (exit_price - entry) - (FEE + SLIP) * qty * exit_price


def oracle_fall(
    wallet: Fraction,
    positions: list[tuple[Fraction, Fraction]],
    coin: tuple[Fraction, Fraction, list[Fraction], list[int]] | None = None,
) -> Fraction:
    """The worst fall of min(wallet, wallet + U) over every subset of positions stopped out.

    ``positions`` holds (u, X) per position. ``coin`` (C, I, exit prices, long indexes) revalues
    the coin wallet at the lowest exit price of the longs in the subset (QR2-15).
    """
    u_all = sum((u for u, _ in positions), F(0))
    before = wallet + min(F(0), u_all)
    worst = F(0)
    for size in range(len(positions) + 1):
        for subset in itertools.combinations(range(len(positions)), size):
            realised = sum((positions[i][1] for i in subset), F(0))
            rest = u_all - sum((positions[i][0] for i in subset), F(0))
            after = wallet + realised + min(F(0), rest)
            fall = before - after
            if coin is not None:
                collateral, index, exits, longs = coin
                lows = [exits[i] for i in subset if i in longs]
                if lows:
                    fall += collateral * max(F(0), index - min(lows)) * (1 + SLIP)
            worst = max(worst, fall)
    return worst


def oracle_liquidation_distance(kind: str, leverage: int, m: Fraction) -> Fraction:
    """The isolated liquidation distance from the entry at maintenance rate m."""
    inverse_leverage = F(1, leverage)
    if kind == "linear_long":
        return 1 - (1 - inverse_leverage) / (1 - m)
    if kind == "linear_short":
        return (1 + inverse_leverage) / (1 + m) - 1
    if kind == "inverse_long":
        return 1 - (1 + m) / (1 + inverse_leverage)
    if inverse_leverage == 1:
        return F(10**9)  # an inverse short at 1x is never liquidated
    return (1 - m) / (1 - inverse_leverage) - 1


# --- a self-contained world ----------------------------------------------------------------------


def defaults() -> rules.CeilingDefaults:
    return rules.parse_ceiling_defaults(
        (DATA / "ceilings.default.json").read_bytes(),
        (DATA / "allowlist" / "kraken.json").read_bytes(),
    )


def ceiling_view(*, gap_on: bool) -> CeilingView:
    base = defaults()
    spreads: dict[Family, Decimal] = {f: D(20) for f in Family if f is not Family.UNKNOWN}
    families = MappingProxyType(spreads)
    return CeilingView(
        values=base.values,
        liquidity=LiquidityLimits(
            min_quote_volume_24h=D(1),
            max_notional_share_of_volume_24h=D(1),
            new_listing_cooldown_hours=1,
            max_spread_bps=families,
        ),
        max_slippage_bps=MappingProxyType({f: D(15) for f in Family if f is not Family.UNKNOWN}),
        allowed_families=(Family.CRYPTO_PERPETUAL,),
        gap_budget_on=gap_on,
        f_v=base.f_v,
        slippage_allowance=base.slippage_allowance,
        m_min=base.m_min,
        band_tol_bps=base.band_tol,
        version=1,
        sha256="c" * 64,
        as_of_ns=NOW,
    )


TABLE = accounting.TierTable(
    basis=accounting.TierBasis.USD_NOTIONAL,
    tiers=(accounting.Tier(floor=D(0), maintenance_rate=D("0.004"), initial_rate=None),),
    sha256="1" * 64,
)


def symbol_rows(
    names: list[str], leverage: dict[str, int], rates: dict[str, tuple[str, str]]
) -> tuple[dict[str, rules.Market], dict[str, rules.Instrument], dict[str, rules.LeverageInForce]]:
    markets = {
        name: rules.Market(
            mark=D(100),
            mark_event_ms=NOW_MS - 50,
            ask=D("100.01"),
            ask_age_ms=0,
            bid=D("99.99"),
            bid_age_ms=0,
            predicted_rate=D(rates.get(name, ("0", "0"))[0]),
            last_rate=D(rates.get(name, ("0", "0"))[1]),
        )
        for name in names
    }
    instruments = {
        name: rules.Instrument(
            contract_size=None,
            tick=D("0.01"),
            step=D("0.0001"),
            min_size=D("0.0001"),
            tiers=TABLE,
            tiers_age_ms=0,
            listed_at_ns=0,
            quote_volume_24h=D(10) ** 12,
            kraken_im_multiplier=None,
        )
        for name in names
    }
    held = {
        name: rules.LeverageInForce(
            value=leverage.get(name, 10), source=rules.LeverageSource.SBOX_WRITE
        )
        for name in names
    }
    return markets, instruments, held


def make_venue(  # noqa: PLR0913 - one argument per GR-1 term the properties vary
    v: Venue,
    *,
    equity: Decimal,
    day_start: Decimal,
    hwm: Decimal,
    reference: Decimal,
    holdings: tuple[rules.Holding, ...] = (),
    pending: tuple[rules.Pending, ...] = (),
    names: list[str],
    leverage: dict[str, int],
    rates: dict[str, tuple[str, str]],
) -> rules.VenueView:
    unrealized = sum(
        (
            (1 if h.position.side is Side.LONG else -1)
            * F(h.position.qty)
            * (F(h.position.mark) - F(h.position.entry))
            for h in holdings
        ),
        F(0),
    )
    wallet = F(equity) - min(F(0), unrealized)
    markets, instruments, held = symbol_rows(names, leverage, rates)
    return rules.VenueView(
        venue=v,
        switch=VenueSwitchState.STARTED,
        permission=PermissionState.OFF,
        fingerprint_approved=True,
        freshness=staleness.VenueFreshness(
            equity_age_ms=0,
            positions_age_ms=0,
            protect_age_ms=0,
            exposed=bool(holdings),
            mark=staleness.MarkAge(age_ms=0, healthy=True),
            funding_age_ms=0,
            needs_funding=True,
            unrestored=False,
            journal_writable=True,
            kraken_margin_view_age_ms=0,
        ),
        pools=(
            accounting.PoolBalance(
                pool_id=f"{v}.USDT",
                wallet_usd=dec(wallet),
                margin_balance_usd=dec(wallet + unrealized),
            ),
        ),
        coin_pools=MappingProxyType({}),
        kraken=None,
        equity_adjustment_usd=D(0),
        estimated=False,
        day_start_usd=day_start,
        nav=NavLedger(units=day_start, hwm_nav=hwm, total_hwm_nav=hwm),
        reference_usd=reference,
        arming_day=accounting.ArmingDay(realized_pnl_usd=D(0), fees_usd=D(0), funding_usd=D(0)),
        holdings=holdings,
        pending=pending,
        markets=MappingProxyType(markets),
        instruments=MappingProxyType(instruments),
        leverage=MappingProxyType(held),
        margin_modes=MappingProxyType(dict.fromkeys(names, MarginMode.ISOLATED)),
        resting=frozenset(),
        unresolved=frozenset(),
        own_orders=MappingProxyType({}),
        fresh=True,
        snapshot=None,
        since=staleness.SignedSince(w_usd=D(0), arming_w_usd=D(0), new_pairs=0),
        gap_snapshot_usd=None,
        journal_pairs=0,
        realized_day_net_usd=D(0),
    )


def whole_stop(side: Side, trigger: Decimal, client_id: str) -> cover.Conditional:
    return cover.Conditional(
        client_id=client_id,
        closes=side,
        kind=cover.StopKind.STOP,
        execution=cover.StopExecution.MARKET,
        trigger_source=cover.TriggerSource.MARK,
        trigger=trigger,
        quantity=None,
        whole=True,
        reduce_only=True,
        price_protect=False,
        activation=False,
        expires=False,
        one_way=True,
        acknowledged=True,
    )


def make_holding(
    name: str, side: Side, qty: Decimal, stop: Decimal, mark: Decimal, leverage: int
) -> rules.Holding:
    position = cover.HeldPosition(
        symbol=name,
        side=side,
        qty=qty,
        entry=D(100),
        contract_size=None,
        declared_stop=stop,
        s_star=stop,
        stops=(whole_stop(side, stop, f"{name}-stop"),),
        mark=mark,
        isolated_margin_usd=dec(F(qty) * 100 / leverage),
        liquidation_fee_usd=dec(F(qty) * FEE * 100),
        grew_at_ns=NOW - 60 * SECOND,
        whole_close_in_flight=False,
    )
    return rules.Holding(
        position=position,
        pool_id=POOL,
        arming=False,
        liquidation_price=None,
        entry_fee_usd=dec(F(qty) * FEE * 100),
        funding_reserve_usd=D(0),
    )


def ladders(rng: random.Random, venues: tuple[Venue, ...]) -> steps.LadderState:
    table = steps.parse_ladders((DATA / "ladders.json").read_bytes())
    state = steps.LadderState.start(table, venues)
    entries = {
        key: replace(entry, index=rng.randrange(len(table.ladders[key[1]].steps)))
        for key, entry in state.entries.items()
    }
    return replace(state, entries=MappingProxyType(entries))


def authority(coins: tuple[str, ...]) -> RegisteredAuthority:
    return RegisteredAuthority(
        kind=AuthorityKind.PLAN,
        symbols=coins,
        families=(),
        excluded_symbols=(),
        exclude_venues=(),
        sides=(AuthoritySide.LONG, AuthoritySide.SHORT),
        size_factor=D(1),
        valid_until_utc_ns=NOW + 86_400 * SECOND,
    )


def guard_view(venues: list[rules.VenueView], coins: tuple[str, ...]) -> rules.GuardView:
    return rules.GuardView(
        venues=MappingProxyType({item.venue: item for item in venues}),
        live_on=True,
        halt=False,
        clock=staleness.CorrectedClock(local_ns=NOW, exchange_ns=NOW),
        fx_basis=D("0.02"),
        q24_usd=False,
        human_resumes=(),
        authorities=MappingProxyType({"auth": authority(coins)}),
    )


def request(
    name: str, side: Side, price: Decimal, size: Decimal, *, reduce_only: bool = False
) -> rules.GuardRequest:
    return rules.GuardRequest(
        venue=Venue.BINANCE,
        symbol=name,
        coin=name,
        product=Family.CRYPTO_PERPETUAL.value,
        action=rules.Action.ENTRY,
        role=rules.Role.CORE,
        side=side,
        order_type=rules.OrderType.LIMIT,
        price=price,
        size=size,
        reduce_only=reduce_only,
        attached_stop=None,
        conditional=None,
        target=None,
        leverage=None,
        margin_mode=None,
        mode_target=None,
        pnl_currency=None,
        weight=0,
    )


def envelope(name: str, stop: Decimal, leverage: int, effect: GateEffect) -> GateEnvelope:
    return GateEnvelope(
        origin=GateOrigin.AI,
        effect=effect,
        reference_symbol=name,
        authority_ref="auth",
        authority_kind=AuthorityKind.PLAN,
        declared_stop=stop,
        worst_entry_price=None,
        target_leverage=leverage,
        margin_type=MarginMode.ISOLATED,
        ceiling_set_sha256="c" * 64,
        guard_facts_sha256="f" * 64,
        facts_seq=1,
        mark_event_ms=NOW_MS - 50,
        bracket_sha256=TABLE.sha256,
    )


def cited(view: rules.GuardView, state: steps.LadderState) -> rules.CitedFacts:
    venues = {
        v: rules.CitedVenue(
            equity_usd=dec(min(F(item.pools[0].wallet_usd), F(item.pools[0].margin_balance_usd))),
            risk_step=state.step(v, Ladder.RISK_PER_TRADE),
            canary_cap=None,
            unprotected=False,
            flat_symbols=frozenset(item.markets) - {h.position.symbol for h in item.holdings},
        )
        for v, item in view.venues.items()
    }
    return rules.CitedFacts(
        as_of_ns=NOW - SECOND,
        venues=MappingProxyType(venues),
        authorities=view.authorities,
        manual=None,
    )


def history(view: rules.GuardView) -> rules.MarkHistory:
    ticks = {
        (v, name): (rules.MarkTick(event_ms=NOW_MS - 50, mark=market.mark),)
        for v, item in view.venues.items()
        for name, market in item.markets.items()
    }
    return rules.MarkHistory(ticks=MappingProxyType(ticks))


def decide(
    req: rules.GuardRequest,
    env: GateEnvelope | None,
    view: rules.GuardView,
    state: steps.LadderState,
    *,
    gap_on: bool = True,
    machine: latches.LatchMachine | None = None,
    canary: rules.CanaryState | None = None,
) -> rules.GuardDecision:
    return rules.check(
        req,
        envelope=env,
        view=view,
        state=rules.GuardState(
            latches=machine or latches.LatchMachine.clear(tuple(Venue)),
            weight=MappingProxyType(
                {v: rules.WeightUse(used=0, core_reduce_used=0, hold_until_ms=None) for v in Venue}
            ),
            manual=None,
            facts_max_age_ms=5_000,
        ),
        ceilings=ceiling_view(gap_on=gap_on),
        steps=state,
        canary=canary
        or rules.CanaryState(
            active=False,
            evidence_venue=None,
            drill_slot_reserved=False,
            other_venues=rules.CanaryPolicy.TRADE_AT_CAP,
            opened=MappingProxyType({}),
        ),
        cited_facts=cited(view, state),
        mark_history=history(view),
    )


# --- the scenario of G-P1, G-P3 ------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class Scenario:
    """One G-P1/G-P2/G-P3 world: BINANCE with its terms and holdings, and a calm BYBIT."""

    equity: Decimal
    day: Decimal
    hwm: Decimal
    reference: Decimal
    holdings: tuple[rules.Holding, ...]
    side: Side
    stop: Decimal
    leverage: int
    size: Decimal
    rate: tuple[str, str]
    names: tuple[str, ...]
    state: steps.LadderState
    other: rules.VenueView
    gap_on: bool


def scenario(rng: random.Random) -> Scenario:
    e = money(rng, 100, 2000)
    day = e + money(rng, -50, 50)
    hwm = D(rng.randint(1000, 1300)) / 1000
    holdings = []
    for index in range(rng.randint(0, 2)):
        side = rng.choice((Side.LONG, Side.SHORT))
        d = F(rng.randint(5, 40), 1000)
        stop = dec(100 * (1 - d)) if side is Side.LONG else dec(100 * (1 + d))
        mark = D(rng.randint(9950, 10050)) / 100
        if (side is Side.LONG and mark <= stop) or (side is Side.SHORT and mark >= stop):
            mark = D(100)
        qty = money(rng, 0, 5) + D("0.01")
        holdings.append(make_holding(f"H{index}", side, qty, stop, mark, rng.randint(2, 20)))
    side = rng.choice((Side.LONG, Side.SHORT))
    d = F(rng.randint(5, 50), 1000)
    stop = dec(100 * (1 - d)) if side is Side.LONG else dec(100 * (1 + d))
    line = math.floor((1 - (B + 1) * d) / ((B + 1) * d + M_MIN))
    leverage = rng.randint(1, max(1, min(30, line + 2)))
    rate = (str(D(rng.randint(-30, 30)) / 10_000), str(D(rng.randint(-30, 30)) / 10_000))
    state = ladders(rng, (Venue.BINANCE, Venue.BYBIT))
    r_eff = min(F(1, 10), F(state.step(Venue.BINANCE, Ladder.RISK_PER_TRADE)))
    unit = abs(100 - F(stop)) + FEE * (100 + F(stop)) + SLIP * F(stop)
    target = r_eff * F(e) * F(rng.randint(10, 130), 100)
    size = max(D("0.01"), dec(F(math.floor(target / unit * 100), 100)))
    other = make_venue(Venue.BYBIT, equity=D(500), day_start=D(500), hwm=D(1),
                       reference=D(500), names=["REQ"], leverage={}, rates={})  # fmt: skip
    return Scenario(
        equity=e, day=day, hwm=hwm, reference=max(D(1), e + money(rng, -100, 100)),
        holdings=tuple(holdings), side=side, stop=stop, leverage=leverage, size=size, rate=rate,
        names=("REQ", *(h.position.symbol for h in holdings)), state=state, other=other,
        gap_on=rng.random() < 0.5,
    )  # fmt: skip


def scenario_view(s: Scenario, equity: Decimal) -> rules.GuardView:
    binance = make_venue(
        Venue.BINANCE, equity=equity, day_start=s.day, hwm=s.hwm, reference=s.reference,
        holdings=s.holdings, names=list(s.names),
        leverage={"REQ": s.leverage, **{h.position.symbol: 10 for h in s.holdings}},
        rates={"REQ": s.rate},
    )  # fmt: skip
    return guard_view([binance, s.other], s.names)


def run_scenario(s: Scenario, equity: Decimal) -> tuple[rules.GuardDecision, rules.GuardView]:
    view = scenario_view(s, equity)
    req = request("REQ", s.side, D(100), s.size)
    env = envelope("REQ", s.stop, s.leverage, GateEffect.RISK_INCREASING)
    return decide(req, env, view, s.state, gap_on=s.gap_on), view


def oracle_held(item: rules.VenueView) -> tuple[Fraction, Fraction]:
    """(A_v by brute force, the open positions' F_next), from the GR-1 text."""
    wallet = min(F(p.wallet_usd) for p in item.pools)
    parts = []
    funding = F(0)
    for h in item.holdings:
        pos = h.position
        sign = 1 if pos.side is Side.LONG else -1
        u = sign * F(pos.qty) * (F(pos.mark) - F(pos.entry))
        parts.append((u, oracle_x(pos.side, F(pos.entry), F(pos.s_star), F(pos.qty))))
        market = item.markets[pos.symbol]
        phi = oracle_phi(pos.side, F(market.predicted_rate), F(market.last_rate))
        funding += F(pos.qty) * F(market.mark) * phi
    return oracle_fall(wallet, parts), funding


def oracle_gap(item: rules.VenueView, leverage: int, notional: Fraction) -> Fraction:
    """G9g's sum on BINANCE: margin + liquidation fee + entry fee of each position, plus this
    entry's q P / L + 2 f_v q P."""
    held = sum(
        (
            F(h.position.isolated_margin_usd) + F(h.position.liquidation_fee_usd)
            + F(h.entry_fee_usd) + F(h.funding_reserve_usd)
            for h in item.holdings
        ),
        F(0),
    )  # fmt: skip
    return held + notional / leverage + 2 * FEE * notional


def test_gp1_an_allowed_order_satisfies_every_ceiling() -> None:
    rng = random.Random(20261023)  # noqa: S311 - a seeded model world, not a secret
    passed = 0
    for _ in range(CASES):
        s = scenario(rng)
        decision, view = run_scenario(s, s.equity)
        if decision.verdict is not rules.Verdict.PASS:
            continue
        passed += 1
        e, stop, size = F(s.equity), F(s.stop), F(s.size)
        r_eff = min(F(1, 10), F(s.state.step(Venue.BINANCE, Ladder.RISK_PER_TRADE)))
        w = oracle_w(s.side, F(100), stop, size)
        f_next = size * 100 * oracle_phi(s.side, F(D(s.rate[0])), F(D(s.rate[1])))
        assert (stop < 100) if s.side is Side.LONG else (stop > 100)
        assert w <= r_eff * e
        assert w + f_next <= r_eff * e
        d = abs(100 - stop) / 100
        assert s.leverage <= 50
        assert (B + 1) * d < 1
        assert s.leverage <= math.floor((1 - (B + 1) * d) / ((B + 1) * d + max(M_MIN, F(4, 1000))))
        binance = view.venues[Venue.BINANCE]
        a_v, held_f = oracle_held(binance)
        e_day = F(binance.day_start_usd)
        daily_step = min(F(1, 5), F(s.state.step(Venue.BINANCE, Ladder.DAILY_LOSS)))
        daily = daily_step * e_day
        dd = min(F(1, 4), F(s.state.step(Venue.BINANCE, Ladder.DRAWDOWN)))
        drawdown = e - (1 - dd) * F(binance.nav.hwm_nav) * F(binance.nav.units)
        assert a_v + held_f + w + f_next <= min(daily, drawdown)
        total = e - F(6, 10) * F(binance.nav.total_hwm_nav) * F(binance.nav.units)
        assert a_v + held_f + w + f_next <= total
        if s.gap_on:
            assert oracle_gap(binance, s.leverage, size * 100) <= total
        assert len(s.names) <= 10
    assert passed >= CASES // 10


def test_gp3_one_more_loss_never_allows_more() -> None:
    rng = random.Random(3)  # noqa: S311 - a seeded model world, not a secret
    for _ in range(CASES):
        s = scenario(rng)
        poorer = s.equity - money(rng, 1, 90)
        if poorer <= 0:
            continue
        richer, _ = run_scenario(s, s.equity)
        loser, _ = run_scenario(s, poorer)
        if richer.verdict is rules.Verdict.REFUSED:
            assert loser.verdict is rules.Verdict.REFUSED


def test_gp2_every_risk_reducing_request_passes_in_every_state() -> None:
    rng = random.Random(2)  # noqa: S311 - a seeded model world, not a secret
    for _ in range(CASES):
        s = scenario(rng)
        view = scenario_view(s, s.equity)
        binance = replace(
            view.venues[Venue.BINANCE],
            switch=rng.choice(tuple(VenueSwitchState)),
            permission=rng.choice(tuple(PermissionState)),
            freshness=replace(
                view.venues[Venue.BINANCE].freshness,
                unrestored=rng.random() < 0.5,
                journal_writable=rng.random() < 0.5,
                equity_age_ms=10**9,
            ),
            fresh=rng.random() < 0.5,
        )
        view = replace(
            view,
            venues=MappingProxyType({**view.venues, Venue.BINANCE: binance}),
            live_on=rng.random() < 0.5,
            halt=rng.random() < 0.5,
        )
        machine = latches.LatchMachine.clear(tuple(Venue))
        if rng.random() < 0.5:
            machine, _ = machine.unstable()
        canary = rules.CanaryState(
            active=True,
            evidence_venue=Venue.BYBIT,
            drill_slot_reserved=True,
            other_venues=rules.CanaryPolicy.PAUSE,
            opened=MappingProxyType({Venue.BINANCE: 9}),
        )
        for req in reducing_requests(rng, binance):
            decision = decide(req, None, view, s.state, machine=machine, canary=canary)
            assert decision.effect is GateEffect.RISK_REDUCING
            assert decision.verdict is rules.Verdict.PASS, (req, decision)


def reducing_requests(rng: random.Random, item: rules.VenueView) -> list[rules.GuardRequest]:
    side = rng.choice((Side.LONG, Side.SHORT))
    found = [request("REQ", side, D(100), D(1), reduce_only=True)]
    found.append(
        replace(
            found[0],
            action=rules.Action.CANCEL,
            order_type=None,
            price=None,
            size=None,
            target="never-sent",
        )
    )
    for h in item.holdings:
        pos = h.position
        extra = whole_stop(pos.side, pos.s_star, "extra")
        found.append(
            replace(
                request(pos.symbol, pos.side, D(100), D(1)),
                action=rules.Action.CONDITIONAL,
                order_type=None,
                price=None,
                size=None,
                conditional=extra,
            )
        )
    return found


# --- G-P4 and G-P9: concurrent pending entries ---------------------------------------------------


def oracle_pending(
    name: str,
    side: Side,
    stop: Fraction,
    size: Fraction,
    leverage: int,
    rate: tuple[Fraction, Fraction],
) -> rules.Pending:
    w = oracle_w(side, F(100), stop, size)
    f_next = size * 100 * oracle_phi(side, *rate)
    return rules.Pending(
        symbol=name,
        side=side,
        pool_id=POOL,
        w_usd=dec_up(w),
        f_next_usd=dec_up(f_next),
        notional_usd=dec(size * 100),
        leverage=leverage,
        arming=False,
        declared_stop=dec(stop),
        inverse=False,
    )


def dec_up(value: Fraction) -> Decimal:
    """``value`` rounded up to 1e-12 (an upper bound of the exact figure)."""
    return Decimal(math.ceil(value * 10**12)) / Decimal(10**12)


def test_gp4_and_gp9_concurrent_pending_entries_never_jointly_breach_g8_g9_or_g9g() -> None:
    rng = random.Random(4)  # noqa: S311 - a seeded model world, not a secret
    for _ in range(CASES // 4):
        e = money(rng, 100, 1000)
        state = ladders(rng, (Venue.BINANCE, Venue.BYBIT))
        names = [f"S{i}" for i in range(14)]
        rates = {n: (str(D(rng.randint(-50, 50)) / 10_000), "0") for n in names}
        leverage = {n: rng.randint(1, 25) for n in names}
        pending: list[rules.Pending] = []
        gap_on = rng.random() < 0.7
        other = make_venue(
            Venue.BYBIT,
            equity=D(300),
            day_start=D(300),
            hwm=D(1),
            reference=D(300),
            names=["S0"],
            leverage={},
            rates={},
        )
        for name in names:
            side = rng.choice((Side.LONG, Side.SHORT))
            d = F(rng.randint(5, 30), 1000)
            stop = 100 * (1 - d) if side is Side.LONG else 100 * (1 + d)
            size = F(rng.randint(1, 3000), 100)
            venue = make_venue(
                Venue.BINANCE,
                equity=e,
                day_start=e,
                hwm=D(1),
                reference=e,
                pending=tuple(pending),
                names=names,
                leverage=leverage,
                rates=rates,
            )
            view = guard_view([venue, other], tuple(names))
            decision = decide(
                request(name, side, D(100), dec(size)),
                envelope(name, dec(stop), leverage[name], GateEffect.RISK_INCREASING),
                view,
                state,
                gap_on=gap_on,
            )
            if decision.verdict is rules.Verdict.PASS:
                rate = (F(D(rates[name][0])), F(0))
                pending.append(oracle_pending(name, side, stop, size, leverage[name], rate))
        joint = sum((F(p.w_usd) + F(p.f_next_usd) for p in pending), F(0))
        daily = min(F(1, 5), F(state.step(Venue.BINANCE, Ladder.DAILY_LOSS))) * F(e)
        drawdown = F(e) - (1 - min(F(1, 4), F(state.step(Venue.BINANCE, Ladder.DRAWDOWN)))) * F(e)
        total = F(e) - F(6, 10) * F(e)
        assert len({p.symbol for p in pending}) <= 10
        assert joint <= min(daily, drawdown) + F(1, 10**9) * len(pending)
        assert joint <= total + F(1, 10**9) * len(pending)
        if gap_on:
            gap = sum(
                (F(p.notional_usd) / p.leverage + 2 * FEE * F(p.notional_usd) for p in pending),
                F(0),
            )
            assert gap <= total


# --- G-P5: the leverage bound ------------------------------------------------------------------


def test_gp5_every_admitted_leverage_keeps_liquidation_four_stop_distances_away() -> None:
    rng = random.Random(5)  # noqa: S311 - a seeded model world, not a secret
    kinds = ("linear_long", "linear_short", "inverse_long", "inverse_short")
    for _ in range(CASES * 2):
        venue = rng.choice((Venue.BINANCE, Venue.BYBIT, Venue.KRAKEN))
        f_v = D("0.0010") if venue is Venue.KRAKEN else D("0.0006")
        floors = sorted({0, *(rng.randint(1, 500) * 1000 for _ in range(rng.randint(0, 3)))})
        rates = sorted(rng.randint(4, 50) for _ in floors)
        table = accounting.TierTable(
            basis=accounting.TierBasis.USD_NOTIONAL,
            tiers=tuple(
                accounting.Tier(floor=D(fl), maintenance_rate=D(r) / 1000, initial_rate=None)
                for fl, r in zip(floors, rates, strict=True)
            ),
            sha256="t" * 64,
        )
        entry = D(rng.randint(100, 100_000))
        d = F(rng.randint(1, 240), 1000)
        stop = dec(F(entry) * (1 - d))
        qty = D(rng.randint(1, 10_000)) / 1000
        leverage = rng.randint(1, 50)
        result = accounting.guard_leverage_bound(
            venue=venue,
            entry=entry,
            stop=stop,
            position_qty=qty,
            contract_size=None,
            leverage=leverage,
            table=table,
            f_v=f_v,
            m_min=D("0.005"),
            buffer_mult=B,
            cap=50,
        )
        notional = F(qty) * F(entry) * (1 + F(1, leverage))
        mmr = max(F(r, 1000) for fl, r in zip(floors, rates, strict=True) if fl <= notional)
        c_v = F(f_v) if venue is Venue.KRAKEN else F(0)
        m = max(M_MIN, mmr + c_v)
        for admitted in range(1, result.l_max + 1):
            for kind in kinds:
                assert oracle_liquidation_distance(kind, admitted, m) >= (B + 1) * d, (
                    kind,
                    admitted,
                )
        if result.l_max < 50:
            assert oracle_liquidation_distance("inverse_long", result.l_max + 1, m) < (B + 1) * d


# --- G-P7 and G-P8: A_v ---------------------------------------------------------------------


def test_gp8_at_risk_equals_the_brute_force_worst_fall() -> None:
    rng = random.Random(8)  # noqa: S311 - a seeded model world, not a secret
    for _ in range(CASES * 2):
        positions = []
        for _ in range(rng.randint(0, 5)):
            u = F(rng.randint(-5000, 5000), 100)
            x = u - F(rng.randint(0, 5000), 100)
            positions.append((u, x))
        wallet = F(rng.randint(0, 100_000), 100)
        coin = None
        k = F(0)
        if positions and rng.random() < 0.5:
            longs = [i for i in range(len(positions)) if positions[i][1] < 0 and rng.random() < 0.6]
            exits = [F(rng.randint(70_000, 80_000)) for _ in positions]
            collateral, index = F(rng.randint(1, 5000), 1_000_000), F(80_000)
            coin = (collateral, index, exits, longs)
            if longs:
                k = collateral * max(F(0), index - min(exits[i] for i in longs)) * (1 + SLIP)
        expected = oracle_fall(wallet, positions, coin)
        u_total = sum((u for u, _ in positions), F(0))
        got = accounting.at_risk(
            pools=(accounting.PoolTerms(pool_id="p", unrealized_usd=dec(u_total), k_usd=dec(k)),),
            held=tuple(
                accounting.HeldRisk(pool_id="p", x_pos_usd=dec(x), f_next_usd=D(0))
                for _, x in positions
            ),
            pending=(),
        )
        assert F(got) == expected


def test_gp8_a_kraken_pool_is_min_of_collateral_and_collateral_plus_upnl() -> None:
    rng = random.Random(81)  # noqa: S311 - a seeded model world, not a secret
    for _ in range(CASES):
        collateral = F(rng.randint(1, 100_000), 100)
        positions = [(F(rng.randint(-3000, 3000), 100), F(0)) for _ in range(rng.randint(1, 4))]
        positions = [(u, u - F(rng.randint(0, 3000), 100)) for u, _ in positions]
        u_total = sum((u for u, _ in positions), F(0))
        flex = accounting.KrakenFlex(
            collateral_value=dec(collateral),
            margin_equity=dec(collateral + u_total),
            portfolio_value=dec(collateral + abs(u_total) + 7),
            balance_value=dec(collateral + 3),
            total_unrealized=dec(u_total),
            unrealized_funding=D(1),
        )
        assert F(accounting.kraken_equity(flex)) == min(collateral, collateral + u_total)
        got = accounting.at_risk(
            pools=(accounting.PoolTerms(pool_id="k", unrealized_usd=dec(u_total), k_usd=D(0)),),
            held=tuple(
                accounting.HeldRisk(pool_id="k", x_pos_usd=dec(x), f_next_usd=D(0))
                for _, x in positions
            ),
            pending=(),
        )
        assert F(got) == oracle_fall(collateral, positions)


def test_gp7_signed_entries_and_fills_never_exceed_the_guards_bound() -> None:
    rng = random.Random(7)  # noqa: S311 - a seeded model world, not a secret
    for _ in range(CASES // 8):
        e = money(rng, 200, 1000)
        state = ladders(rng, (Venue.BINANCE, Venue.BYBIT))
        names = [f"P{i}" for i in range(8)]
        holdings: list[rules.Holding] = []
        other = make_venue(
            Venue.BYBIT,
            equity=D(300),
            day_start=D(300),
            hwm=D(1),
            reference=D(300),
            names=["P0"],
            leverage={},
            rates={},
        )
        for name in names:
            side = rng.choice((Side.LONG, Side.SHORT))
            d = F(rng.randint(5, 30), 1000)
            stop = dec(100 * (1 - d)) if side is Side.LONG else dec(100 * (1 + d))
            size = D(rng.randint(1, 2000)) / 100
            venue = make_venue(
                Venue.BINANCE,
                equity=e,
                day_start=e,
                hwm=D(1),
                reference=e,
                holdings=tuple(holdings),
                names=names,
                leverage={},
                rates={},
            )
            view = guard_view([venue, other], tuple(names))
            before = F(
                rules.venue_at_risk(venue, f_v=D("0.0006"), a=D("0.002"), now_ns=NOW, q24_usd=False)
            )
            decision = decide(
                request(name, side, D(100), size),
                envelope(name, stop, 10, GateEffect.RISK_INCREASING),
                view,
                state,
            )
            if decision.verdict is not rules.Verdict.PASS:
                continue
            w = oracle_w(side, F(100), F(stop), F(size))
            daily = min(F(1, 5), F(state.step(Venue.BINANCE, Ladder.DAILY_LOSS))) * F(e)
            drawdown = F(e) - (1 - min(F(1, 4), F(state.step(Venue.BINANCE, Ladder.DRAWDOWN)))) * F(
                e
            )
            assert before + w <= min(daily, drawdown)
            holdings.append(make_holding(name, side, size, stop, D(100), 10))
            filled = make_venue(
                Venue.BINANCE,
                equity=e,
                day_start=e,
                hwm=D(1),
                reference=e,
                holdings=tuple(holdings),
                names=names,
                leverage={},
                rates={},
            )
            bound = F(
                rules.venue_at_risk(
                    filled, f_v=D("0.0006"), a=D("0.002"), now_ns=NOW, q24_usd=False
                )
            )
            oracle, _ = oracle_held(filled)
            assert oracle <= bound
            assert bound <= before + w
        assert_reducing_never_loosens(rng, holdings, names, e)


def assert_reducing_never_loosens(
    rng: random.Random, holdings: list[rules.Holding], names: list[str], e: Decimal
) -> None:
    """No sequence of RISK_REDUCING requests lowers the protected loss: every change the guard
    classifies RISK_REDUCING leaves A_v at most where it was."""
    current = list(holdings)
    for _ in range(12):
        if not current:
            return
        index = rng.randrange(len(current))
        pos = current[index].position
        sign = 1 if pos.side is Side.LONG else -1
        trigger = dec(F(pos.s_star) + sign * F(rng.randint(-150, 150), 100))
        new = whole_stop(pos.side, trigger, f"move-{rng.randrange(10**6)}")
        if rng.random() < 0.5:
            new = replace(new, whole=False, quantity=dec(F(pos.qty) * F(rng.randint(1, 12), 10)))
        venue = make_venue(
            Venue.BINANCE,
            equity=e,
            day_start=e,
            hwm=D(1),
            reference=e,
            holdings=tuple(current),
            names=names,
            leverage={},
            rates={},
        )
        view = guard_view([venue], tuple(names))
        move = replace(
            request(pos.symbol, pos.side, D(100), D(1)),
            action=rules.Action.REPLACE_STOP,
            order_type=None,
            price=None,
            size=None,
            target=pos.stops[0].client_id,
            conditional=new,
        )
        if rules.classify_effect(move, view) is not GateEffect.RISK_REDUCING:
            continue
        before = F(
            rules.venue_at_risk(venue, f_v=D("0.0006"), a=D("0.002"), now_ns=NOW, q24_usd=False)
        )
        stops_after = (new,)
        moved = replace(pos, stops=stops_after)
        moved = replace(moved, s_star=cover.s_star(moved))
        current[index] = replace(current[index], position=moved)
        after_venue = make_venue(
            Venue.BINANCE,
            equity=e,
            day_start=e,
            hwm=D(1),
            reference=e,
            holdings=tuple(current),
            names=names,
            leverage={},
            rates={},
        )
        after = F(
            rules.venue_at_risk(
                after_venue, f_v=D("0.0006"), a=D("0.002"), now_ns=NOW, q24_usd=False
            )
        )
        assert after <= before


# --- G-P10, G-P11, GV-0, the VENUE scope -----------------------------------------------------


def test_gp10_f_next_covers_each_adverse_rate() -> None:
    rng = random.Random(10)  # noqa: S311 - a seeded model world, not a secret
    for _ in range(CASES * 4):
        side = rng.choice((Side.LONG, Side.SHORT))
        predicted = D(rng.randint(-300, 300)) / 10_000
        last = D(rng.randint(-300, 300)) / 10_000
        qty, mark = F(rng.randint(1, 10**6), 1000), F(rng.randint(1, 10**6), 10)
        got = accounting.f_next(
            side=side, notional_usd=dec(qty * mark), predicted=predicted, last=last
        )
        sign = 1 if side is Side.LONG else -1
        for rate in (predicted, last):
            assert F(got) >= qty * mark * max(F(0), sign * F(rate))


def test_gp11_a_ladder_reset_never_makes_d_v_or_h_v_non_positive_by_itself() -> None:
    rng = random.Random(11)  # noqa: S311 - a seeded model world, not a secret
    table = steps.parse_ladders((DATA / "ladders.json").read_bytes())
    daily_steps = table.ladders[Ladder.DAILY_LOSS].steps
    drawdown_steps = table.ladders[Ladder.DRAWDOWN].steps
    for _ in range(CASES * 4):
        state = ladders(rng, (Venue.BINANCE,))
        e_day, hwm_equity = F(rng.randint(100, 10_000)), F(rng.randint(100, 10_000))
        e = F(rng.randint(1, 10_000))
        day_loss = max(F(0), e_day - e) / e_day
        drawdown = max(F(0), 1 - e / hwm_equity)
        d_before = F(state.step(Venue.BINANCE, Ladder.DAILY_LOSS)) * e_day - max(F(0), e_day - e)
        h_before = e - (1 - F(state.step(Venue.BINANCE, Ladder.DRAWDOWN))) * hwm_equity
        scope = rng.choice(tuple(steps.StopScope))
        loss = steps.VenueLoss(day_loss=dec_up(day_loss), drawdown=dec_up(drawdown))
        after = state.reset(scope, Venue.BINANCE, {Venue.BINANCE: loss}, NOW)
        d_after = F(after.step(Venue.BINANCE, Ladder.DAILY_LOSS)) * e_day - max(F(0), e_day - e)
        h_after = e - (1 - F(after.step(Venue.BINANCE, Ladder.DRAWDOWN))) * hwm_equity
        if d_before > 0:
            assert d_after > 0
        if h_before > 0:
            assert h_after > 0
        assert after.step(Venue.BINANCE, Ladder.DAILY_LOSS) in daily_steps
        assert after.step(Venue.BINANCE, Ladder.DRAWDOWN) in drawdown_steps


def test_a_stale_venues_contribution_never_exceeds_its_last_fresh_e_minus_a() -> None:
    rng = random.Random(12)  # noqa: S311 - a seeded model world, not a secret
    for _ in range(CASES * 4):
        snapshot = staleness.VenueSnapshot(
            equity_usd=money(rng, 0, 5000),
            day_start_usd=money(rng, 0, 5000),
            reference_usd=money(rng, 0, 5000),
            at_risk_usd=money(rng, 0, 500),
            open_pairs=rng.randint(0, 9),
            fast_used_usd=money(rng, 0, 50),
            as_of_ns=NOW,
        )
        since = staleness.SignedSince(
            w_usd=money(rng, 0, 100), arming_w_usd=money(rng, 0, 10), new_pairs=rng.randint(0, 3)
        )
        terms = staleness.gv0_terms(fresh=None, snapshot=snapshot, since=since, journal_pairs=0)
        assert F(terms.equity_usd) - F(terms.at_risk_usd) <= F(snapshot.equity_usd) - F(
            snapshot.at_risk_usd
        )
        assert terms.at_risk_usd == 0
        assert terms.estimated


def test_a_venue_stop_leaves_every_other_venues_steps_headroom_and_latches_unchanged() -> None:
    rng = random.Random(13)  # noqa: S311 - a seeded model world, not a secret
    venues = tuple(Venue)
    for _ in range(CASES):
        state = ladders(rng, venues)
        stopped = rng.choice(venues)
        loss = steps.VenueLoss(
            day_loss=D(rng.randint(0, 30)) / 100, drawdown=D(rng.randint(0, 30)) / 100
        )
        after = state.reset(steps.StopScope.VENUE, stopped, dict.fromkeys(venues, loss), NOW)
        for key, entry in state.entries.items():
            if key[0] is not stopped:
                assert after.entries[key] == entry
        machine = latches.LatchMachine.clear(venues)
        conditions = {
            v: latches.VenueCondition(
                daily_headroom=D(0) if v is stopped else D(5),
                drawdown_headroom=D(-1) if v is stopped else D(5),
                fast_headroom=D(5),
                fresh=True,
                estimated=False,
            )
            for v in venues
        }
        fired_machine, fired = machine.observe(
            conditions=conditions,
            total_headroom=D(100),
            fast_total_headroom=D(100),
            every_venue_fresh=True,
            any_without_snapshot=False,
            now_ns=NOW,
            rest_s=86_400,
        )
        assert {event.venue for event in fired} == {stopped}
        for v in venues:
            if v is not stopped:
                assert fired_machine.venues[v] == machine.venues[v]
                assert not fired_machine.blocks(v, arming=True)


# --- the frozen pin: one f_v source per venue ----------------------------------------------------


def test_ceiling_view_f_v_kraken_equals_kraken_json_f_v_equals_0_0010() -> None:
    kraken = json.loads((DATA / "allowlist" / "kraken.json").read_text(encoding="utf-8"))
    assert kraken["constants"]["F_V"] == "0.0010"
    base = defaults()
    assert base.f_v[Venue.KRAKEN] == Decimal(kraken["constants"]["F_V"]) == Decimal("0.0010")
    # kr-design :1124: venue.kraken.fee_max_taker_bps ships at 10 and may never exceed F_V x 10,000
    assert base.f_v[Venue.KRAKEN] * 10_000 >= 10
    assert set(base.f_v) == set(Venue)
    assert all(base.f_v[v] == Decimal("0.0006") for v in (Venue.BINANCE, Venue.BYBIT, Venue.OKX))


@pytest.mark.parametrize("ladder", list(Ladder))
def test_ladders_never_exceed_his_ceilings(ladder: Ladder) -> None:
    table = steps.parse_ladders((DATA / "ladders.json").read_bytes())
    base = defaults()
    ceiling = {
        Ladder.RISK_PER_TRADE: base.values[CeilingKey.RISK_PER_TRADE],
        Ladder.DAILY_LOSS: base.values[CeilingKey.DAILY_LOSS],
        Ladder.DRAWDOWN: base.values[CeilingKey.DRAWDOWN_FLATTEN],
        Ladder.FAST: base.values[CeilingKey.FAST_DAILY_LOSS],
    }[ladder]
    assert isinstance(ceiling, Decimal)
    assert table.ladders[ladder].steps[-1] == ceiling
