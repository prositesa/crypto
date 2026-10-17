"""Fraction reference oracle: Binance futures liquidation price (USD-M linear, COIN-M inverse; isolated and cross).

Lane P0-5 draft for OP15 (tests/unit/position/, plan L10: "Binance's own liquidation formula", never product output).
Stdlib only, exact rational arithmetic (fractions.Fraction); a float is refused everywhere.

Formulas (one-way mode), as written in .cache/p4-design/PLAN.md R4 (lines 690-694):
  USD-M  (VERIFIED, LIVE reproduction of the Binance FAQ cross example: 1153.2565 and 26316.8933)
      LP = (WB - TMM1 + UPNL1 + cum - side*|Q|*EP) / (|Q|*MMR - side*|Q|)
  COIN-M (DERIVED, UNVERIFIED until Phase 5 compares positionRisk)
      LP = |N|*(MMR + side) / ((WB - TMM1 + UPNL1 + cum)/CS + side*|N|/EP)
  Isolated: WB = the isolated wallet, TMM1 = UPNL1 = 0. Cross: WB = the cross wallet; TMM1 and UPNL1 are the
  maintenance margin and unrealised PnL of every OTHER position of the same margin asset (frozen at their marks).

Defining identity, checked exactly at every returned price (plug-back residual must be 0):
  linear : WB - TMM1 + UPNL1 + side*|Q|*(P - EP)              == |Q|*P*MMR - cum
  inverse: WB - TMM1 + UPNL1 + side*|N|*CS*(1/EP - 1/P)       == |N|*CS/P*MMR - cum

Bracket choice. P4 iterates "on the tier that contains the notional AT the liquidation price, at most 8 times". This
oracle uses a DIFFERENT algorithm on purpose (an oracle that copies the product loop proves little): it solves the
formula on EVERY tier and keeps the tiers whose own notional at their own LP lies inside [floor, cap). Exactly one
consistent tier gives that LP; none gives CALC_FAILURE; two or more gives AMBIGUOUS (reported, never guessed).
  linear notional at P  = |Q| * P        (quote units, USDT)
  inverse notional at P = |N| * CS / P   (coin units; the COIN-M bracket unit is UNVERIFIED in P4, so a caller may
                                          pass notional_fn to override)

NONE: a zero denominator (C5: an inverse short at exactly 1x) or a non-positive price (a long whose wallet covers a
fall to zero). Observation for the P4 lead: R4 says "a non-positive denominator ... gives NONE", but in the forms
above the denominator is NEGATIVE for every normal USD-M long (|Q|*(MMR-1)) and for the COIN-M short worked examples
C2 and C3 (-0.00009 and -0.00005); taken literally that rule would return NONE for valid positions. The oracle uses
"denominator == 0 or LP <= 0".

Self-test: C:/Python314/python.exe -I liquidation_oracle.py   (prints PASS/FAIL per case, exit 1 on any failure)
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from fractions import Fraction
from typing import Callable

LONG = 1
SHORT = -1
Num = Fraction


def q(x: object) -> Fraction:
    """Exact conversion: int, Fraction or a decimal STRING. A float is refused (P4 D-26 spirit)."""
    if isinstance(x, bool) or isinstance(x, float):
        raise TypeError(f"refused non-exact number {x!r}")
    if isinstance(x, Fraction):
        return x
    if isinstance(x, int):
        return Fraction(x)
    if isinstance(x, str):
        return Fraction(x)
    raise TypeError(f"refused {type(x).__name__}")


def _side(side: int) -> int:
    if side not in (LONG, SHORT):
        raise ValueError("side must be +1 (long) or -1 (short)")
    return side


# ---------------------------------------------------------------------------------------------------------------
# single-tier formulas
# ---------------------------------------------------------------------------------------------------------------

def lp_linear(wb, tmm1, upnl1, cum, side, qty, ep, mmr) -> Fraction | None:
    s = _side(side)
    wb, tmm1, upnl1, cum, Q, ep, mmr = (q(v) for v in (wb, tmm1, upnl1, cum, qty, ep, mmr))
    Q = abs(Q)
    den = Q * mmr - s * Q
    if den == 0 or Q == 0:
        return None
    lp = (wb - tmm1 + upnl1 + cum - s * Q * ep) / den
    return lp if lp > 0 else None


def lp_inverse(wb, tmm1, upnl1, cum, side, contracts, ep, mmr, cs) -> Fraction | None:
    s = _side(side)
    wb, tmm1, upnl1, cum, N, ep, mmr, cs = (q(v) for v in (wb, tmm1, upnl1, cum, contracts, ep, mmr, cs))
    N = abs(N)
    if N == 0:
        return None
    den = (wb - tmm1 + upnl1 + cum) / cs + s * N / ep
    if den == 0:
        return None
    lp = N * (mmr + s) / den
    return lp if lp > 0 else None


def residual_linear(wb, tmm1, upnl1, cum, side, qty, ep, mmr, p) -> Fraction:
    s = _side(side)
    wb, tmm1, upnl1, cum, Q, ep, mmr, p = (q(v) for v in (wb, tmm1, upnl1, cum, qty, ep, mmr, p))
    Q = abs(Q)
    return (wb - tmm1 + upnl1 + s * Q * (p - ep)) - (Q * p * mmr - cum)


def residual_inverse(wb, tmm1, upnl1, cum, side, contracts, ep, mmr, cs, p) -> Fraction:
    s = _side(side)
    wb, tmm1, upnl1, cum, N, ep, mmr, cs, p = (q(v) for v in (wb, tmm1, upnl1, cum, contracts, ep, mmr, cs, p))
    N = abs(N)
    upnl = s * N * cs * (1 / ep - 1 / p)
    return (wb - tmm1 + upnl1 + upnl) - (N * cs / p * mmr - cum)


# ---------------------------------------------------------------------------------------------------------------
# brackets
# ---------------------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Tier:
    floor: Fraction
    cap: Fraction
    mmr: Fraction
    cum: Fraction
    max_leverage: int


def tiers_with_cum(rows: list[tuple]) -> list[Tier]:
    """rows: (floor, cap, max_leverage, mmr); cum by the recursion cum_n = cum_(n-1) + floor_n*(mmr_n - mmr_(n-1))."""
    out: list[Tier] = []
    cum = Fraction(0)
    prev_mmr = None
    for floor, cap, lev, mmr in rows:
        floor, cap, mmr = q(floor), q(cap), q(mmr)
        if prev_mmr is not None:
            cum = cum + floor * (mmr - prev_mmr)
        out.append(Tier(floor, cap, mmr, cum, int(lev)))
        prev_mmr = mmr
    return out


def maintenance_margin(tiers: list[Tier], notional) -> Fraction:
    n = q(notional)
    for t in tiers:
        if t.floor <= n < t.cap:
            return n * t.mmr - t.cum
    raise ValueError("notional outside every tier")


@dataclass(frozen=True)
class LiqEstimate:
    status: str                    # "OK" | "NONE" | "CALC_FAILURE" | "AMBIGUOUS"
    price: Fraction | None
    tier: int | None               # index into the tier list
    consistent: tuple[int, ...]    # every tier whose own LP falls inside it
    residual: Fraction | None


def liquidation_price(kind: str, *, side: int, size, ep, wb, tiers: list[Tier], tmm1=0, upnl1=0, cs=None,
                      notional_fn: Callable[[Fraction], Fraction] | None = None) -> LiqEstimate:
    """kind 'linear' (size = |Q| base units) or 'inverse' (size = |N| contracts, cs = contract size in USD)."""
    if kind not in ("linear", "inverse"):
        raise ValueError(kind)
    size_f = abs(q(size))
    if notional_fn is None:
        notional_fn = (lambda p: size_f * p) if kind == "linear" else (lambda p: size_f * q(cs) / p)
    found: list[tuple[int, Fraction]] = []
    any_price = False
    for i, t in enumerate(tiers):
        if kind == "linear":
            p = lp_linear(wb, tmm1, upnl1, t.cum, side, size_f, ep, t.mmr)
        else:
            p = lp_inverse(wb, tmm1, upnl1, t.cum, side, size_f, ep, t.mmr, cs)
        if p is None:
            continue
        any_price = True
        n = notional_fn(p)
        if t.floor <= n < t.cap:
            found.append((i, p))
    if not found:
        return LiqEstimate("CALC_FAILURE" if any_price else "NONE", None, None, (), None)
    if len(found) > 1 and len({p for _, p in found}) > 1:
        return LiqEstimate("AMBIGUOUS", None, None, tuple(i for i, _ in found), None)
    i, p = found[0]
    t = tiers[i]
    if kind == "linear":
        r = residual_linear(wb, tmm1, upnl1, t.cum, side, size_f, ep, t.mmr, p)
    else:
        r = residual_inverse(wb, tmm1, upnl1, t.cum, side, size_f, ep, t.mmr, cs, p)
    return LiqEstimate("OK", p, i, tuple(j for j, _ in found), r)


# ---------------------------------------------------------------------------------------------------------------
# PM-1 helper (OP15): the stop must sit strictly between the liquidation price and the mark, with a buffer
# ---------------------------------------------------------------------------------------------------------------

def stop_is_liquidation_safe(side: int, stop, mark, lp: Fraction | None, buffer_abs=0) -> bool:
    """long : lp + buffer < stop < mark ; short: mark < stop < lp - buffer ; lp None (no finite LP) needs only the
    mark side. buffer_abs is the P4 buffer converted to a price distance by the caller."""
    s = _side(side)
    stop, mark, buf = q(stop), q(mark), q(buffer_abs)
    if s == LONG:
        if not stop < mark:
            return False
        return lp is None or lp + buf < stop
    if not mark < stop:
        return False
    return lp is None or stop < lp - buf


def isolated_wallet_after_funding(wb0, qty, mark, rate, payments: int) -> Fraction:
    """Worked example 'Funding effect on the isolated long L1': the wallet falls by |Q|*mark*rate per payment.
    Whether Binance takes funding from the ISOLATED margin is UNVERIFIED (plan section 10; OP15 settles it)."""
    return q(wb0) - payments * abs(q(qty)) * q(mark) * q(rate)


def round_half_even(x: Fraction, places: int) -> Fraction:
    scale = 10 ** places
    return Fraction(round(x * scale), scale)  # round() on a Fraction is exact and half-to-even


# ---------------------------------------------------------------------------------------------------------------
# self-test: the P4 worked examples (.cache/p4-design/binance-risk-mechanics/worked_examples.py and liq_verify.py,
# testing/liq_usdm.py and coinm.py); expected values are the ones those scripts print, to 4 decimals
# ---------------------------------------------------------------------------------------------------------------

def _self_test() -> int:
    fails = 0

    def check(name: str, cond: bool, detail: str = "") -> None:
        nonlocal fails
        print(("PASS " if cond else "FAIL ") + name + (f"  [{detail}]" if detail else ""))
        if not cond:
            fails += 1

    def eq4(x: Fraction | None, s: str) -> bool:
        return x is not None and round_half_even(x, 4) == Fraction(s)

    one_tier = lambda mmr: [Tier(Fraction(0), Fraction(10) ** 12, q(mmr), Fraction(0), 125)]  # noqa: E731

    # USD-M isolated L1-L3 (worked_examples.py)
    for name, side, n, ep, lev, mmr, want in (
        ("L1 BTCUSDT long 0.010 @100000 10x mmr 0.4%", LONG, "0.010", "100000", 10, "0.004", "90361.4458"),
        ("L2 ETHUSDT short 1.000 @4000 5x mmr 0.5%", SHORT, "1.000", "4000", 5, "0.005", "4776.1194"),
        ("L3 XAUUSDT long 2.000 @4150 3x mmr 1.0%", LONG, "2.000", "4150", 3, "0.010", "2794.6128"),
    ):
        wb = q(n) * q(ep) / lev
        est = liquidation_price("linear", side=side, size=n, ep=ep, wb=wb, tiers=one_tier(mmr))
        cf = q(ep) * (1 - Fraction(1, lev)) / (1 - q(mmr)) if side == LONG else q(ep) * (1 + Fraction(1, lev)) / (1 + q(mmr))
        check(name, est.status == "OK" and eq4(est.price, want) and est.residual == 0 and est.price == cf,
              f"LP {float(est.price):.4f}, closed form equal {est.price == cf}, residual {est.residual}")

    # L4: bracket choice on the ASSUMED illustrative table (cum by recursion), 8 BTC long @100000 10x
    table = tiers_with_cum([(0, 50000, 125, "0.004"), (50000, 600000, 100, "0.005"),
                            (600000, 3000000, 75, "0.0065"), (3000000, 12000000, 50, "0.01")])
    check("cum recursion gives 0, 50, 950, 11450", [t.cum for t in table] == [0, 50, 950, 11450])
    cont = all(f * a.mmr - a.cum == f * b.mmr - b.cum for a, b in zip(table, table[1:]) for f in (b.floor,))
    check("maintenance margin continuous at every floor", cont)
    est = liquidation_price("linear", side=LONG, size=8, ep=100000, wb=80000, tiers=table)
    check("L4 long 8 BTC @100000 10x: tier 3 (index 2), LP 90469.3005, unique", est.status == "OK" and est.tier == 2
          and eq4(est.price, "90469.3005") and est.consistent == (2,) and est.residual == 0,
          f"status {est.status} tier {est.tier} LP {est.price and float(est.price):.4f}")
    check("L4 note: its entry notional (800,000) is already in the LP tier, so L4 cannot kill 'tier at entry notional'",
          table[2].floor <= 8 * 100000 < table[2].cap)
    # L5 (this lane, derived from the same ASSUMED table): long 30.5 BTC @100000 10x. Entry notional 3,050,000 is in
    # tier 4, but the notional at the LP (about 2.76M) is in tier 3: the entry-notional tier gives a different price.
    est5 = liquidation_price("linear", side=LONG, size="30.5", ep=100000, wb=305000, tiers=table)
    at_entry = lp_linear(305000, 0, 0, table[3].cum, LONG, "30.5", 100000, table[3].mmr)
    check("L5 long 30.5 BTC @100000 10x: LP tier 3 while the entry notional is in tier 4 (kills 'tier at entry')",
          est5.status == "OK" and est5.tier == 2 and est5.residual == 0 and table[3].floor <= q("30.5") * 100000
          and at_entry is not None and at_entry != est5.price and not (table[3].floor <= q("30.5") * at_entry),
          f"LP {float(est5.price):.4f} vs entry-tier formula {float(at_entry):.4f}")

    # USD-M cross, own example (single-asset USDT pool)
    WB = q(10000)
    A = dict(side=LONG, n=q("0.10"), ep=q(100000), mp=q(98000), mmr=q("0.004"), cum=q(0))
    B = dict(side=SHORT, n=q(2), ep=q(4000), mp=q(4100), mmr=q("0.004"), cum=q(0))
    for X in (A, B):
        X["mm"] = X["n"] * X["mp"] * X["mmr"] - X["cum"]
        X["upnl"] = X["side"] * X["n"] * (X["mp"] - X["ep"])
    pA = lp_linear(WB, B["mm"], B["upnl"], A["cum"], LONG, A["n"], A["ep"], A["mmr"])
    pB = lp_linear(WB, A["mm"], A["upnl"], B["cum"], SHORT, B["n"], B["ep"], B["mmr"])
    check("cross A long 0.10 BTC LP 2337.3494", eq4(pA, "2337.3494")
          and residual_linear(WB, B["mm"], B["upnl"], 0, LONG, A["n"], A["ep"], A["mmr"], pA) == 0)
    check("cross B short 2 ETH LP 8845.0199", eq4(pB, "8845.0199")
          and residual_linear(WB, A["mm"], A["upnl"], 0, SHORT, B["n"], B["ep"], B["mmr"], pB) == 0)

    # Binance FAQ cross example (liq_verify.py): LIVE reproduction 1153.2565 and 26316.8933 (FAQ 1153.26, 26316.89)
    WB = q("1535443.01")
    eth = dict(pos=q("3683.979"), ep=q("1456.84"), mp=q("1335.18"), mmr=q("0.10"), cum=q(135365))
    btc = dict(pos=q("109.488"), ep=q("32481.98"), mp=q("31967.27"), mmr=q("0.025"), cum=q(16300))
    for c in (eth, btc):
        c["mm"] = c["pos"] * c["mp"] * c["mmr"] - c["cum"]
        c["upnl"] = c["pos"] * (c["mp"] - c["ep"])
    pe = lp_linear(WB, btc["mm"], btc["upnl"], eth["cum"], LONG, eth["pos"], eth["ep"], eth["mmr"])
    pb = lp_linear(WB, eth["mm"], eth["upnl"], btc["cum"], LONG, btc["pos"], btc["ep"], btc["mmr"])
    check("FAQ cross ETH LP 1153.2565 (FAQ 1153.26)", eq4(pe, "1153.2565") and round_half_even(pe, 2) == q("1153.26"))
    check("FAQ cross BTC LP 26316.8933 (FAQ 26316.89)", eq4(pb, "26316.8933") and round_half_even(pb, 2) == q("26316.89"))

    # COIN-M isolated C1-C4 and C5 (contract size LIVE: BTCUSD 100, ETHUSD 10; MMR ASSUMED)
    for name, side, n, ep, lev, mmr, cs, want in (
        ("C1 BTCUSD_PERP long 10 @100000 10x", LONG, 10, 100000, 10, "0.004", 100, "91272.7273"),
        ("C2 BTCUSD_PERP short 10 @100000 10x", SHORT, 10, 100000, 10, "0.004", 100, "110666.6667"),
        ("C3 BTCUSD_PERP short 10 @100000 2x", SHORT, 10, 100000, 2, "0.004", 100, "199200.0000"),
        ("C4 ETHUSD_PERP long 50 @4000 5x", LONG, 50, 4000, 5, "0.005", 10, "3350.0000"),
    ):
        wb = q(n) * q(cs) / q(ep) / lev
        est = liquidation_price("inverse", side=side, size=n, ep=ep, wb=wb, tiers=one_tier(mmr), cs=cs)
        lv = Fraction(1, lev)
        cf = q(ep) * (1 + q(mmr)) / (1 + lv) if side == LONG else q(ep) * (1 - q(mmr)) / (1 - lv)
        den = wb / q(cs) + side * q(n) / q(ep)
        check(name, est.status == "OK" and eq4(est.price, want) and est.residual == 0 and est.price == cf,
              f"LP {float(est.price):.4f}, denominator {float(den):+.6g}")
    wb = q(10) * q(100) / q(100000)
    check("C5 BTCUSD_PERP short 10 @100000 1x: zero denominator -> NONE",
          lp_inverse(wb, 0, 0, 0, SHORT, 10, 100000, "0.004", 100) is None
          and liquidation_price("inverse", side=SHORT, size=10, ep=100000, wb=wb, tiers=one_tier("0.004"),
                                cs=100).status == "NONE")
    check("observation: C2's P4-form denominator is negative yet its LP is valid",
          (q(10) * 100 / q(100000) / 10) / 100 + SHORT * q(10) / q(100000) < 0)

    # COIN-M cross, two BTC-margined contracts (wallet 0.05 BTC)
    WB, cs = q("0.05"), q(100)
    P = dict(side=LONG, n=q(30), ep=q(100000), mp=q(97000), mmr=q("0.004"), cum=q(0))
    Qd = dict(side=SHORT, n=q(10), ep=q(102000), mp=q(97800), mmr=q("0.004"), cum=q(0))
    for X in (P, Qd):
        X["mm"] = X["n"] * cs / X["mp"] * X["mmr"] - X["cum"]
        X["upnl"] = X["side"] * X["n"] * cs * (1 / X["ep"] - 1 / X["mp"])
    pP = lp_inverse(WB, Qd["mm"], Qd["upnl"], P["cum"], LONG, P["n"], P["ep"], P["mmr"], cs)
    check("COIN-M cross long PERP 30 cont LP 37471.9485", eq4(pP, "37471.9485")
          and residual_inverse(WB, Qd["mm"], Qd["upnl"], 0, LONG, P["n"], P["ep"], P["mmr"], cs, pP) == 0)
    pQ = lp_inverse(WB, P["mm"], P["upnl"], Qd["cum"], SHORT, Qd["n"], Qd["ep"], Qd["mmr"], cs)
    check("COIN-M cross short quarterly 10 cont: formula gives -25444.1667 -> NONE", pQ is None)

    # coinm.py: isolated inverse at 1x (no finite short LP? no: 0.2 BTC for 100 contracts at 50,000) and 10x, identity
    for wbs, lab in (("0.2", "1x"), ("0.02", "10x")):
        for side in (LONG, SHORT):
            p = lp_inverse(wbs, 0, 0, 0, side, 100, 50000, "0.004", 100)
            ok = p is None if (side == SHORT and lab == "1x") else (
                p is not None and residual_inverse(wbs, 0, 0, 0, side, 100, 50000, "0.004", 100, p) == 0)
            check(f"coinm.py {lab} side {side:+d}: identity exact" + (" (NONE at 1x short)" if p is None else ""), ok,
                  f"LP {p and float(p):.4f}" if p else "NONE")

    # funding drift on the isolated long L1 (worked example)
    for k, want in ((0, "90361.4458"), (21, "90572.2892"), (90, "91265.0602")):
        wbk = isolated_wallet_after_funding(100, "0.010", 100000, "0.0001", k)
        p = lp_linear(wbk, 0, 0, 0, LONG, "0.010", 100000, "0.004")
        check(f"L1 after {k} funding payments of 0.01%: LP {want}", eq4(p, want))

    # ordering property: an inverse long is nearer than a linear long at the same leverage (P4 R4)
    lin = lp_linear(q("0.010") * 100000 / 10, 0, 0, 0, LONG, "0.010", 100000, "0.004")
    inv = lp_inverse(q(10) * 100 / q(100000) / 10, 0, 0, 0, LONG, 10, 100000, "0.004", 100)
    check("inverse long LP is nearer to entry than linear long LP at 10x", inv > lin, f"{float(inv):.2f} > {float(lin):.2f}")

    # PM-1 helper
    check("PM-1 long: LP < stop < mark is safe", stop_is_liquidation_safe(LONG, 95000, 100000, lin, 0))
    check("PM-1 long: stop below LP is unsafe", not stop_is_liquidation_safe(LONG, 90000, 100000, lin, 0))
    check("PM-1 long: buffer bites", not stop_is_liquidation_safe(LONG, 91000, 100000, lin, 1000))
    check("PM-1 short: mark < stop < LP is safe", stop_is_liquidation_safe(SHORT, 4500, 4000, q("4776.1194"), 0))
    check("PM-1 short: stop through the mark is unsafe", not stop_is_liquidation_safe(SHORT, 3990, 4000, q("4776.1194"), 0))

    # exactness: floats refused; a hostile decimal context changes nothing (no Decimal is used)
    try:
        lp_linear(100.0, 0, 0, 0, LONG, "0.01", 100000, "0.004")
        check("a float input is refused", False)
    except TypeError:
        check("a float input is refused", True)
    import decimal
    with decimal.localcontext() as ctx:
        ctx.prec = 5
        ctx.rounding = decimal.ROUND_UP
        again = lp_linear(WB * 0 + 100, 0, 0, 0, LONG, "0.010", 100000, "0.004")
    check("hostile decimal context (prec 5, ROUND_UP) changes nothing", again == lin)
    try:
        maintenance_margin(table, 10 ** 9)
        check("a notional beyond every tier is refused", False)
    except ValueError:
        check("a notional beyond every tier is refused", True)

    print("liquidation_oracle self-test:", "ALL PASS" if fails == 0 else f"{fails} FAILED")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(_self_test())
