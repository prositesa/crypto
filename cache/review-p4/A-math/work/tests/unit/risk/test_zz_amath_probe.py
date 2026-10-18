"""Reviewer probe (A-math): Fraction oracles for R4-R7 arithmetic. Lives only in the review copy."""

import hashlib
import math
import random
from decimal import Context, Decimal, ROUND_CEILING, ROUND_FLOOR
from fractions import Fraction

import pytest

from tests.unit.risk.money_support import FAQ_BTC_TABLE, FAQ_ETH_TABLE, SYNTHETIC_CRYPTO_TABLE, make_table
from tests.unit.risk.support import make_limits, make_method
from trader_domain.exchange_models import MarginType, PositionDirection
from trader_domain.risk_intent import OrderKind
from trader_domain.risk_money import (
    CostTerms,
    LiquidationStatus,
    cost_to_open,
    floor_to_step,
    funding_times_within,
    liquidation_price,
    loss_per_unit,
    price_on_tick,
    stop_toward_entry,
    TickRounding,
)
from trader_domain.risk_inputs import BracketBasis
from trader_domain.risk_sizing import (
    LeverageCase,
    choose_leverage,
    kelly_lcb_fraction,
    stop_sanity,
    add_on_loss_side,
    drawdown_multiplier,
)
from trader_domain.risk_stats import AtrEstimate, VolQuality, portfolio_cvar, ScenarioSet
from trader_domain.venues import MarginModel

LONG = PositionDirection.LONG
SHORT = PositionDirection.SHORT
SIGN = {LONG: 1, SHORT: -1}
METHOD = make_method()
LIMITS = make_limits()
Q8 = Fraction(1, 10**8)


def _ceil_to(v: Fraction, q: Fraction) -> Fraction:
    return math.ceil(v / q) * q


def _floor_to(v: Fraction, q: Fraction) -> Fraction:
    return math.floor(v / q) * q


# ------------------------------------------------------------------ liquidation oracle


def _tiers(table):
    return [
        (Fraction(t.floor), Fraction(t.cap), Fraction(t.maint_margin_ratio), Fraction(t.cum))
        for t in table.tiers
    ]


def oracle_liq(table, s, q, ep, w, cs):
    """Linear (cs None) or inverse; NOTIONAL basis. Exhaustive per-tier roots; the root nearest the
    entry on the loss side whose tier holds the size at that price."""
    roots = []
    for f, c, m, cum in _tiers(table):
        if cs is None:
            den = q * m - s * q
            if den == 0:
                continue
            p = (w + cum - s * q * ep) / den
            size = q * p
        else:
            den = (w + cum) / cs + s * q / ep
            if den == 0:
                continue
            p = q * (m + s) / den
            size = q * cs
        if p > 0 and f <= size < c:
            roots.append(p)
    if not roots:
        return None
    return max(roots) if s > 0 else min(roots)


@pytest.mark.parametrize("seed", range(6))
def test_probe_liquidation_against_oracle(seed: int) -> None:
    rng = random.Random(seed)
    tick = Decimal("0.01")
    mismatches = []
    for _ in range(400):
        table = rng.choice([FAQ_BTC_TABLE, FAQ_ETH_TABLE, SYNTHETIC_CRYPTO_TABLE])
        side = rng.choice([LONG, SHORT])
        s = SIGN[side]
        ep = Decimal(rng.randint(1000, 10_000_000)) / 100
        cap_notional = Fraction(table.tiers[-1].cap)
        notional = Fraction(rng.randint(1, int(cap_notional) - 1))
        q = _floor_to(notional / Fraction(ep), Fraction(1, 1000))
        if q <= 0:
            continue
        entry_tier = next(t for t in table.tiers if Fraction(t.floor) <= q * Fraction(ep) < Fraction(t.cap))
        lever = rng.randint(1, entry_tier.max_leverage)
        w = _floor_to(q * Fraction(ep) / lever, Q8)
        est = liquidation_price(
            table,
            model=MarginModel.BINANCE_USDM,
            side=side,
            quantity=Decimal(q.numerator) / Decimal(q.denominator),
            entry_price=ep,
            wallet=Decimal(w.numerator) / Decimal(w.denominator),
            contract_size=None,
            contract_value=None,
            tick=tick,
            cross=None,
            venue_terms=None,
        )
        oracle = oracle_liq(table, s, q, Fraction(ep), w, None)
        if oracle is None:
            # long: no positive root -> NONE; short: the root leaves the table -> CALC_FAILURE
            want_status = LiquidationStatus.NONE if s > 0 else LiquidationStatus.CALC_FAILURE
            ok = est.status is want_status or (
                est.status is LiquidationStatus.CALC_FAILURE and Fraction(q) * Fraction(ep) >= cap_notional
            )
        else:
            want = (_ceil_to if s > 0 else _floor_to)(oracle, Fraction(tick))
            ok = est.status is LiquidationStatus.PRICE and Fraction(est.price) == want
        if not ok:
            mismatches.append((table.symbol, side, ep, q, lever, w, est, oracle))
    assert not mismatches, mismatches[:3]


@pytest.mark.parametrize("seed", range(3))
def test_probe_inverse_liquidation_against_oracle(seed: int) -> None:
    rng = random.Random(100 + seed)
    table = make_table([("0", "50000", "0.010", "0", 20)], symbol="BTCUSD_PERP")
    tick = Decimal("0.1")
    bad = []
    for _ in range(400):
        side = rng.choice([LONG, SHORT])
        s = SIGN[side]
        cs = Fraction(rng.choice([10, 100]))
        n = rng.randint(1, int(Fraction(49_999) / cs))
        ep = Decimal(rng.randint(100_000, 20_000_000)) / 100
        lever = rng.randint(1, 20)
        w = _floor_to(n * cs / Fraction(ep) / lever, Q8)
        est = liquidation_price(
            table,
            model=MarginModel.BINANCE_COINM,
            side=side,
            quantity=Decimal(n),
            entry_price=ep,
            wallet=Decimal(w.numerator) / Decimal(w.denominator),
            contract_size=Decimal(int(cs)),
            contract_value=None,
            tick=tick,
            cross=None,
            venue_terms=None,
        )
        oracle = oracle_liq(table, s, Fraction(n), Fraction(ep), w, cs)
        if oracle is None:
            ok = est.status is LiquidationStatus.NONE
        else:
            want = (_ceil_to if s > 0 else _floor_to)(oracle, Fraction(tick))
            ok = est.status is LiquidationStatus.PRICE and Fraction(est.price) == want
            # identity: coin balance equals coin maintenance at the exact root
            bal = w + s * n * cs * (1 / Fraction(ep) - 1 / oracle)
            mm = n * cs / oracle * Fraction("0.010")
            ok = ok and bal == mm
        if not ok:
            bad.append((side, cs, n, ep, lever, est, oracle))
    assert not bad, bad[:3]


def test_probe_inverse_long_nearer_than_linear_long() -> None:
    table_lin = make_table([("0", "1000000", "0.010", "0", 20)])
    table_inv = make_table([("0", "1000000", "0.010", "0", 20)], symbol="BTCUSD_PERP")
    ep = Decimal(100_000)
    for lever in range(2, 21):
        lin = liquidation_price(
            table_lin, model=MarginModel.BINANCE_USDM, side=LONG, quantity=Decimal(1),
            entry_price=ep, wallet=Decimal(100_000) / lever, contract_size=None,
            contract_value=None, tick=Decimal("0.1"), cross=None, venue_terms=None,
        )
        w = _floor_to(Fraction(1000 * 100, 100_000) / lever, Q8)
        inv = liquidation_price(
            table_inv, model=MarginModel.BINANCE_COINM, side=LONG, quantity=Decimal(1000),
            entry_price=ep, wallet=Decimal(w.numerator) / Decimal(w.denominator),
            contract_size=Decimal(100), contract_value=None, tick=Decimal("0.1"),
            cross=None, venue_terms=None,
        )
        assert inv.price > lin.price, (lever, inv, lin)


# ------------------------------------------------------------------ rounding


def test_probe_rounding_grids() -> None:
    rng = random.Random(7)
    for _ in range(3000):
        step = Decimal(rng.choice(["0.001", "1", "0.00000001", "1000", "0.1", "5"]))
        v = Decimal(rng.randint(0, 10**12)) / Decimal(10 ** rng.randint(0, 9))
        got = Fraction(floor_to_step(v, step))
        assert got == _floor_to(Fraction(v), Fraction(step))
        if v > 0:
            tick = step
            up = Fraction(price_on_tick(v, tick, TickRounding.UP))
            assert up == _ceil_to(Fraction(v), Fraction(tick))
            sl = Fraction(stop_toward_entry(v, side=LONG, tick=tick))
            ss = Fraction(stop_toward_entry(v, side=SHORT, tick=tick))
            assert sl == _ceil_to(Fraction(v), Fraction(tick))
            assert ss == _floor_to(Fraction(v), Fraction(tick))


# ------------------------------------------------------------------ cost to open, funding, loss


def test_probe_cost_to_open_linear_oracle() -> None:
    rng = random.Random(11)
    for _ in range(2000):
        side = rng.choice([LONG, SHORT])
        s = SIGN[side]
        kind = rng.choice([OrderKind.MARKET, OrderKind.LIMIT])
        last = Fraction(rng.randint(1000, 10**7), 100)
        mark = Fraction(rng.randint(1000, 10**7), 100)
        order = None if kind is OrderKind.MARKET else Fraction(rng.randint(1000, 10**7), 100)
        q = Fraction(rng.randint(1, 10**5), 1000)
        lev = rng.randint(1, 125)
        guess = last * Fraction("1.0015")
        if kind is OrderKind.MARKET:
            assumed = guess
            filled = guess
        else:
            assumed = order if s > 0 else max(guess, mark, order)
            filled = order
        open_loss = q * abs(min(Fraction(0), s * (mark - filled)))
        want = _ceil_to(q * assumed / lev + open_loss, Q8)
        dec = lambda f: Decimal(f.numerator) / Decimal(f.denominator)  # noqa: E731
        got = cost_to_open(
            kind, side, model=MarginModel.BINANCE_USDM, quantity=dec(q),
            order_price=None if order is None else dec(order), last_price=dec(last),
            mark_price=dec(mark), leverage=lev, contract_size=None,
        )
        assert Fraction(got) == want


def test_probe_funding_times_oracle() -> None:
    rng = random.Random(3)
    for _ in range(3000):
        start = rng.randint(0, 10**6)
        nxt = start + rng.randint(0, 10**5)
        interval = rng.randint(1, 50_000)
        end = start + rng.randint(0, 3 * 10**5)
        want = 0
        t = nxt
        while t <= end:
            if t >= start:
                want += 1
            t += interval
        assert funding_times_within(
            next_funding_ms=nxt, interval_ms=interval, start_ms=start, end_ms=end
        ) == want


def test_probe_linear_loss_per_unit_oracle() -> None:
    rng = random.Random(5)
    for _ in range(2000):
        side = rng.choice([LONG, SHORT])
        s = SIGN[side]
        pe = Fraction(rng.randint(10_000, 10**7), 100)
        d = Fraction(rng.randint(1, 3000), 10_000)
        stop = pe * (1 - s * d)
        stop = Fraction(round(stop * 100), 100)
        if s * (pe - stop) <= 0:
            continue
        slip = Fraction(rng.randint(0, 100), 100)
        ce, cx = Fraction(rng.randint(-2, 10), 10_000), Fraction(rng.randint(-2, 10), 10_000)
        fr = Fraction(rng.randint(-100, 100), 1_000_000)
        n = rng.randint(0, 3)
        k = Fraction("2.0")
        sx = stop - s * k * slip
        if sx <= 0:
            continue
        want = abs(pe - sx) + max(0, ce) * pe + max(0, cx) * sx + pe * max(0, s * fr) * n
        dec = lambda f: Decimal(f.numerator) / Decimal(f.denominator)  # noqa: E731
        got = loss_per_unit(
            side=side, entry_price=dec(pe), stop_price=dec(stop), stop_slippage=dec(slip),
            costs=CostTerms(entry_fee_rate=dec(ce), exit_fee_rate=dec(cx), funding_rate=dec(fr),
                            funding_intervals=n, slippage_k=Decimal("2.0")),
            contract_size=None,
        )
        assert Fraction(got) == want


def test_probe_F3_inverse_exit_fee_understated_for_a_long() -> None:
    """USD cost of one inverse contract stopped at S_x: price move CS(Pe-Sx)/Pe plus the exit fee,
    which is (CS/Sx coin) x c_x valued at Sx = CS x c_x USD. The code gives CS c_x Sx/Pe."""
    got = loss_per_unit(
        side=LONG, entry_price=Decimal(100_000), stop_price=Decimal(90_000),
        stop_slippage=Decimal(0),
        costs=CostTerms(entry_fee_rate=Decimal(0), exit_fee_rate=Decimal("0.0005"),
                        funding_rate=Decimal(0), funding_intervals=0, slippage_k=Decimal(2)),
        contract_size=Decimal(100),
    )
    oracle = Fraction(100) * Fraction(10_000, 100_000) + Fraction(100) * Fraction("0.0005")
    print("F3 code", got, "oracle", oracle, float(oracle))
    assert Fraction(got) == oracle


# ------------------------------------------------------------------ Kelly


def _sqrt_frac(x: Fraction) -> Fraction:
    ctx = Context(prec=80)
    return Fraction(ctx.sqrt(ctx.divide(Decimal(x.numerator), Decimal(x.denominator))))


def test_probe_kelly_oracle() -> None:
    rng = random.Random(9)
    z = Fraction("1.2816")
    for _ in range(500):
        n = rng.randint(2, 120)
        res = [Fraction(rng.randint(-200, 400), 100) for _ in range(n)]
        mu = sum(res) / n
        var = sum((r - mu) ** 2 for r in res) / (n - 1)
        t = z + (z**3 + z) / (4 * (n - 1))
        lb = mu - t * _sqrt_frac(var / n)
        want = Fraction(0) if lb <= 0 else Fraction("0.25") * lb / (var + mu * mu)
        got = Fraction(kelly_lcb_fraction([Decimal(r.numerator) / Decimal(r.denominator) for r in res],
                                          kelly_fraction=Decimal("0.25"), quantile=Decimal("1.2816")))
        assert got <= want + Fraction(1, 10**30)
        assert want - got < Fraction(1, 10**12) + Fraction(1, 10**30)


def test_probe_drawdown_multiplier_oracle() -> None:
    for i in range(0, 1201):
        dd = Fraction(i, 10_000)
        start, floor, end = Fraction(METHOD.brake_drawdown_start), Fraction(METHOD.brake_drawdown_floor), Fraction("0.10")
        if dd <= start:
            want = Fraction(1)
        elif dd >= end:
            want = floor
        else:
            want = _floor_to(1 - (1 - floor) * (dd - start) / (end - start), Fraction(1, 10**12))
        got = drawdown_multiplier(drawdown=Decimal(i) / 10_000, limit=Decimal("0.10"), method=METHOD)
        assert Fraction(got) == want


# ------------------------------------------------------------------ choose_leverage oracle


def _lev_oracle(table, side, q, ep, req, caps, equity, mmax, used, g, s_move):
    s = SIGN[side]
    tiers = _tiers(table)
    n = q * ep
    tier = next((t for t in table.tiers if Fraction(t.floor) <= n < Fraction(t.cap)), None)
    if tier is None:
        return "CALC"
    top = min([*caps, tier.max_leverage, 125])
    l_hi = None
    for lev in range(top, 0, -1):
        w = _floor_to(n / lev, Q8)
        lp = oracle_liq(table, s, q, ep, w, None)
        if lp is None:
            if s < 0:
                return "CALC"
            l_hi = lev
            break
        lp_r = (_ceil_to if s > 0 else _floor_to)(lp, Fraction("0.01"))
        if s * (ep - lp_r) / ep >= req:
            l_hi = lev
            break
    budget = mmax * equity - used
    l_star = None
    if budget > 0:
        for lev in range(1, 10_000):
            if n / lev <= budget and n * min(s_move, Fraction(1, lev)) <= g * equity:
                l_star = lev
                break
    return l_hi, l_star


@pytest.mark.parametrize("seed", range(4))
def test_probe_choose_leverage_oracle(seed: int) -> None:
    rng = random.Random(50 + seed)
    table = SYNTHETIC_CRYPTO_TABLE
    bad = []
    for _ in range(150):
        side = rng.choice([LONG, SHORT])
        ep = Fraction(rng.randint(100_000, 10_000_000), 100)
        equity = Fraction(rng.randint(1_000, 1_000_000))
        n_target = Fraction(rng.randint(10, 999_000))
        q = _floor_to(n_target / ep, Fraction(1, 1000))
        if q <= 0:
            continue
        req = Fraction(rng.randint(500, 4000), 10_000)
        caps = (rng.randint(1, 50), rng.randint(1, 50))
        mmax = Fraction(rng.randint(10, 100), 100)
        used = Fraction(rng.randint(0, int(equity) // 2))
        g = Fraction(rng.randint(1, 100), 1000)
        s_move = Fraction(rng.randint(5, 80), 100)
        dec = lambda f: Decimal(f.numerator) / Decimal(f.denominator)  # noqa: E731
        case = LeverageCase(
            side=side, model=MarginModel.BINANCE_USDM, table=table, quantity=dec(q),
            entry_price=dec(ep), step=Decimal("0.001"), tick=Decimal("0.01"), contract_size=None,
            contract_value=None, venue_terms=None, leverage_caps=caps, requirement=dec(req),
            stress_move=dec(s_move), margin_type=MarginType.ISOLATED, equity=dec(equity),
            margin_cap_fraction=dec(mmax), margin_used=dec(used), stress_cap_fraction=dec(g),
            existing_leverage=None,
        )
        got = choose_leverage(case)
        exp = _lev_oracle(table, side, q, ep, req, caps, equity, mmax, used, g, s_move)
        if exp == "CALC":
            if got.leverage is not None:
                bad.append(("calc", case, got))
            continue
        l_hi, l_star = exp
        if l_hi is None:
            if got.leverage is not None:
                bad.append(("nohi", got))
            continue
        if got.highest_allowed != l_hi:
            bad.append(("hi", l_hi, got.highest_allowed, case))
            continue
        if l_star is not None and l_star <= l_hi:
            if got.leverage != l_star or Fraction(got.quantity) != q:
                bad.append(("star", l_star, got))
        elif got.leverage is not None:
            # clipped at l_hi: margin and stress caps must hold, and the size must be maximal
            nq = Fraction(got.quantity) * ep
            budget = mmax * equity - used
            assert got.leverage == l_hi
            if not (nq / l_hi <= budget and nq * min(s_move, Fraction(1, l_hi)) <= g * equity):
                bad.append(("clipcap", got))
            nq2 = (Fraction(got.quantity) + Fraction(1, 1000)) * ep
            if nq2 / l_hi <= budget and nq2 * min(s_move, Fraction(1, l_hi)) <= g * equity and Fraction(got.quantity) < q:
                bad.append(("notmax", got))
    assert not bad, bad[:3]


# ------------------------------------------------------------------ CVaR oracle


def test_probe_cvar_oracle() -> None:
    rng = random.Random(21)
    for _ in range(100):
        days = tuple(range(1, rng.randint(2, 60) * 1000, 1000))
        coins = ("AAA", "BBB", "CCC")
        moves = tuple(
            tuple(Decimal(rng.randint(-300, 300)) / 1000 for _ in coins) for _ in days
        )
        sigmas = {c: Decimal("0.02") for c in coins}
        sc = ScenarioSet(coins=coins, days=days, moves=moves, sigmas=sigmas, short_history=())
        expo = {c: Decimal(rng.randint(-10_000, 10_000)) for c in coins}
        alpha = Decimal(rng.choice(["0.8", "0.9", "0.95", "0.975", "0.99"]))
        losses = [-sum(Fraction(expo[c]) * Fraction(m) for c, m in zip(coins, row)) for row in moves]
        k = math.ceil(len(days) * (1 - Fraction(alpha)))
        order = sorted(range(len(days)), key=lambda t: (-losses[t], days[t]))[:k]
        want = _ceil_to(sum(losses[t] for t in order) / k, Q8)
        got = portfolio_cvar(sc, expo, alpha=alpha)
        assert Fraction(got.cvar) == want
        assert got.k == k


# ------------------------------------------------------------------ findings


def test_probe_F1_stop_at_one_atr_passes_although_amendment6_asks_for_1_5_atr() -> None:
    """AMENDMENT 6: the stop is at least max(1.5 x ATR14, the recent swing, 4 x round-trip cost)."""
    entry = Decimal(100)
    atr = AtrEstimate(quality=VolQuality.OK, atr=Decimal(2), bars=100)
    stop = Decimal(98)  # exactly 1.0 ATR away; 1.5 ATR would be 97
    code = stop_sanity(entry_price=entry, stop_price=stop, atr=atr,
                       round_trip_cost=Decimal("0.001"), method=METHOD)
    print("F1 stop_min_atr_multiple", METHOD.stop_min_atr_multiple, "code", code)
    assert code is not None


def test_probe_F2_limit_add_below_the_mark_on_a_losing_long_passes() -> None:
    """RK-55 / M26 no averaging down: a long held at 100 with the mark at 90 is losing; an ADD of
    10 at a LIMIT price 50 is averaging down, but the combined weighted entry (54.5) is below the
    mark, so add_on_loss_side says False (the ADD is not refused)."""
    refused = add_on_loss_side(
        side=LONG, mark_price=Decimal(90),
        legs=[(Decimal(1), Decimal(100)), (Decimal(10), Decimal(50))], contract_size=None,
    )
    print("F2 refused", refused)
    assert refused


# ------------------------------------------------------------------ determinism hash (arm64)


def test_probe_hash_of_math_outputs() -> None:
    rng = random.Random(77)
    out = []
    for _ in range(300):
        ep = Decimal(rng.randint(1000, 10**7)) / 100
        q = Decimal(rng.randint(1, 10**5)) / 1000
        lev = rng.randint(1, 50)
        side = rng.choice([LONG, SHORT])
        est = liquidation_price(
            FAQ_BTC_TABLE, model=MarginModel.BINANCE_USDM, side=side, quantity=q, entry_price=ep,
            wallet=(q * ep / lev).quantize(Decimal("1E-8"), rounding=ROUND_FLOOR),
            contract_size=None, contract_value=None, tick=Decimal("0.01"), cross=None,
            venue_terms=None,
        )
        out.append(f"{est.status}:{est.price}:{est.tier_index}")
        res = [Decimal(rng.randint(-200, 400)) / 100 for _ in range(rng.randint(2, 80))]
        out.append(str(kelly_lcb_fraction(res, kelly_fraction=Decimal("0.25"), quantile=Decimal("1.2816"))))
    from tests.unit.risk.stats_support import CLOCK, series_of, stats_method
    from trader_domain.risk_stats import vol_estimate, correlation_matrix
    m = stats_method()
    for sym in ("BTCUSDT", "ETHUSDT", "XAUUSDT"):
        v = vol_estimate(series_of(sym), clock=CLOCK, method=m)
        out.append(f"{v.sigma_now}|{v.sigma_ref}|{v.sigma_1h}|{v.sigma_1d}")
    mat = correlation_matrix([series_of(s) for s in ("BTCUSDT", "ETHUSDT", "SOLUSDT")], clock=CLOCK, method=m)
    out.append(str(sorted(mat.values.items())))
    digest = hashlib.sha256("\n".join(out).encode()).hexdigest()
    print("AMATH-HASH", digest)
    assert digest == "264a5a1ad942ef6c797e0c2629e57a86a3cc070bbfd5491a44c6e8ad1451f8b7"


# ------------------------------------------------------------------ F4: FHS denominator floor


def test_probe_F4_fhs_z_uses_floored_sigma() -> None:
    from tests.unit.risk.stats_support import CLOCK, LAST_1D_OPEN, series_of, synthetic_bars, stats_method
    from trader_domain.risk_stats import fhs_scenarios
    from trader_domain.candles import Timeframe

    closes = []
    price = Decimal(100)
    for i in range(299):
        price = price * (Decimal("1.0005") if i % 2 == 0 else Decimal("0.9995"))
        closes.append(price.quantize(Decimal("0.00000001")))
    closes.append((closes[-1] * Decimal("0.95")).quantize(Decimal("0.00000001")))
    daily = synthetic_bars("BTCUSDT", Timeframe.D1, closes, last_open_ms=LAST_1D_OPEN)
    series = series_of("BTCUSDT", bars_1d=daily)
    m = stats_method()
    sigma_now = Decimal("0.02")
    sc = fhs_scenarios([series], {"BTC": sigma_now}, clock=CLOCK, method=m)
    code_move = sc.moves[-1][0]
    # plan oracle: z = r_t / sigma_(t-1), sigma from the 1d EWMA (lambda_d) seeded on 20 returns
    rets = [float(closes[i]) / float(closes[i - 1]) - 1.0 for i in range(1, len(closes))]
    lam = float(m.lambda_d)
    level = math.fsum(r * r for r in rets[:20]) / 20
    for r in rets[20:-1]:
        level = lam * level + (1 - lam) * r * r
    z = rets[-1] / math.sqrt(level)
    oracle = max(-0.99, z * float(sigma_now))
    print("F4 sigma_(t-1)", math.sqrt(level), "floor", m.sigma_floor_crypto, "code move", code_move, "plan move", oracle)
    assert abs(float(code_move) - oracle) < 1e-9


# ------------------------------------------------------------------ F5: pool availability


def test_probe_F5_pool_room_vs_cost_to_open_and_the_chosen_leverage() -> None:
    from tests.unit.risk.book_support import book_inputs, coin_spec, make_terms
    from tests.unit.risk.input_support import make_account, make_pool
    from trader_domain.risk_book import (
        RiskScope, book_exposures, book_metrics, cap_candidate, cap_headroom, equity_for_sizing,
    )
    from trader_domain.venues import VenueId

    terms = make_terms()
    spec = coin_spec("BTC")
    account = make_account(pools=(make_pool(available_balance=Decimal(1000)),))
    inputs = book_inputs([spec], accounts=(account,), taker=Decimal("0.0005"))
    scope = RiskScope.of_venue(VenueId.BINANCE)
    eq = equity_for_sizing(inputs, scope, terms)
    metrics = book_metrics(scope=scope, equity=eq, exposures=book_exposures(inputs, terms))
    cand = cap_candidate(
        inputs, spec, terms, side=LONG, order_kind=OrderKind.MARKET, entry_price=Decimal(100),
        unit_loss=Decimal(1), margin_type=MarginType.ISOLATED, leverage=5,
    )
    rows = cap_headroom(metrics, cand, LIMITS, base_equity=eq)
    (pool,) = [r for r in rows if r.key == "pool.available_balance"]
    q = pool.max_quantity
    cost = cost_to_open(
        OrderKind.MARKET, LONG, model=MarginModel.BINANCE_USDM, quantity=q, order_price=None,
        last_price=Decimal(100), mark_price=Decimal(100), leverage=5, contract_size=None,
    )
    fee = q * Decimal(100) * Decimal("0.0005")
    print("F5 pool room q", q, "cost_to_open", cost, "+fee", cost + fee, "available 1000")
    # D-04: leverage chosen after N, the lowest that fits the margin budget (0.6 x 10000)
    case = LeverageCase(
        side=LONG, model=MarginModel.BINANCE_USDM, table=SYNTHETIC_CRYPTO_TABLE, quantity=q,
        entry_price=Decimal(100), step=Decimal("0.001"), tick=Decimal("0.1"), contract_size=None,
        contract_value=None, venue_terms=None, leverage_caps=(5,), requirement=Decimal("0.08"),
        stress_move=Decimal("0.05"), margin_type=MarginType.ISOLATED, equity=eq,
        margin_cap_fraction=Decimal("0.60"), margin_used=Decimal(0), stress_cap_fraction=Decimal("0.03"),
        existing_leverage=None,
    )
    got = choose_leverage(case)
    print("F5 chosen leverage", got.leverage, "margin", Fraction(got.notional) / got.leverage)
    assert Fraction(got.notional) / got.leverage <= 1000
