"""Cash and margin kernels (full-venue plan FV, task FV2; plan sections 7.1 and 7.2).

Goldens come from the plan's worked numbers: section 7.10 (200 USD per venue, r_eff 0.005: a spot
BTC position of about 37 USD of notional at W <= 1.00 and about 20 USD under the 6 USD stress cap,
W about 0.027 x notional with Binance fees; isolated margin at 3x with about 7 USD own collateral
and 13 USD borrowed), section 7.2 (lambda_eff = 1.5 lambda at L_m = 3 on the position-value basis;
Binance 1.18 at 3x, 1.15 at 5x, 1.05 at 10x; Kraken margin_stop 40 %) and the 7.9 defaults (rho 2,
max APR 0.25, H 72, B 3, a 0.002, a_s 0.005, g 0.02, inventory share 0.50, debt share 0.25).

Every formula is also checked on generated cases (fixed grids, no random draw: Phase 4 keeps
exactly three property files) against an independent ``fractions.Fraction`` oracle written here
from the plan's text: it raises ``1 + r`` with ``**`` instead of the kernel's loop and rounds with
integer floor division instead of ``math.floor`` / ``math.ceil``. The "off-grid" grids use inputs
whose exact results lie between two steps of the 1E-8 money grid or the 1E-12 ratio grid, so the
plan's rounding rule (section 7: losses, debts and reserves UP, equity and headroom DOWN) shows in
every published value; on the grid both directions give the same number.

Mutations of the plan (FV2): M2-1 interest compounded H - 1 times (``test_interest_*``); M2-2 the
short liquidation with q instead of q + Int(q) (``test_short_liquidation_*``); M2-3 S_eff without
its floor (``test_spot_stop_floor_*``); M2-4 sell capacity without q_lock
(``test_sell_capacity_*``); M2-5 the base interest of W_short at P instead of S
(``test_short_trade_risk_*``); M2-6 ML*_OKX = 1.00 (``test_okx_*``); M2-7 the debt headroom
without the pending borrows (``test_debt_headroom_*``). The review round adds: every rounding
direction flipped (``test_*_round*``), every input guard loosened
(``test_malformed_records_and_calls_are_refused``), every range edge moved
(``test_range_edges_*``), the Decimal range bound and the exact-context signal
(``test_*_decimal_range_*``, ``test_a_result_beyond_*``) and the OKX liability reading at L_m <= 1
(``test_okx_liability_reading_*``).
"""

import ast
import itertools
from collections.abc import Callable
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from typing import Final

import pytest

from tests.architecture.rules.sources import scan_text
from tests.architecture.test_risk_static import risk_files, scan_risk_static
from trader_domain import risk_cash
from trader_domain.exchange_models import (
    DECIMAL_MAX_DIGITS,
    DECIMAL_MAX_EXPONENT,
    PositionDirection,
)
from trader_domain.risk_cash import (
    MAX_INTEREST_HOURS,
    BorrowAsset,
    CashMarginRefusal,
    CashPool,
    LimitCheck,
    LotMark,
    MarginEntry,
    MarginLevelRow,
    MarginTerms,
    OkxFeeBasis,
    OpenLiability,
    PendingBorrow,
    borrow_available,
    borrow_rate,
    cash_free,
    cash_ok,
    debt_headroom,
    debt_ok,
    entry_borrow,
    interest_bound,
    inventory_headroom,
    inventory_ok,
    kraken_hourly_rate,
    kraken_margin_level,
    kraken_ml_long,
    kraken_ml_short,
    leverage_tier_ml,
    margin_buffer_ok,
    margin_debt,
    margin_leverage,
    margin_leverage_ok,
    margin_liq_price_long,
    margin_liq_price_short,
    margin_stop_refusal,
    margin_stress_long,
    margin_stress_short,
    margin_trade_risk_long,
    margin_trade_risk_short,
    okx_margin_ratio,
    okx_ml_equivalent,
    open_liability_value,
    owned_quantity,
    pending_liability_value,
    risk_budget_check,
    sell_capacity,
    sell_ok,
    spot_pool_equity,
    spot_side_refusal,
    spot_stop_eff,
    spot_stress,
    spot_trade_risk,
)
from trader_domain.risk_codes import RiskCode

LONG: Final = PositionDirection.LONG
SHORT: Final = PositionDirection.SHORT
D = Decimal
F = Fraction

# The 7.9 defaults and the 7.10 frame (inputs of the tests; the kernels take every one as an
# argument).
E_V: Final = D("200")
R_EFF: Final = D("0.005")
G: Final = D("0.02")
A_S: Final = D("0.005")
A_FUT: Final = D("0.002")
F_BN: Final = D("0.001")
F_KR: Final = D("0.008")
BUFFER: Final = D("3")
H72: Final = 72
BTC: Final = D("80000")
BINANCE_ROWS: Final = (
    MarginLevelRow(max_leverage=3, level=D("1.18")),
    MarginLevelRow(max_leverage=5, level=D("1.15")),
    MarginLevelRow(max_leverage=10, level=D("1.05")),
)
MONEY: Final = F(1, 10**8)
RATIO: Final = F(1, 10**12)


# --- the independent oracle ------------------------------------------------------------------


def _as_decimal(count: int, quantum: Fraction) -> Decimal:
    """``count x quantum`` as an exact Decimal (quantum = 10^-k), built from its digits."""
    exponent = -(len(str(quantum.denominator)) - 1)
    sign = 0 if count >= 0 else 1
    return Decimal((sign, tuple(int(digit) for digit in str(abs(count))), exponent))


def up(value: Fraction, quantum: Fraction = MONEY) -> Decimal:
    steps = value / quantum
    return _as_decimal(-((-steps.numerator) // steps.denominator), quantum)


def down(value: Fraction, quantum: Fraction = MONEY) -> Decimal:
    steps = value / quantum
    return _as_decimal(steps.numerator // steps.denominator, quantum)


def o_interest(amount: Fraction, rate: Fraction, hours: int) -> Fraction:
    """Int(X) rounded up, as the rational the formulas take."""
    return F(up(amount * ((1 + rate) ** hours - 1)))


def entry(  # noqa: PLR0913 - the plan's inputs of one margin entry
    side: PositionDirection,
    *,
    q: str = "0.00025",
    p: str = "80000",
    s: str = "76000",
    c: str = "6.67",
    f: str = "0.001",
    base_fee: str = "0",
    a: str = "0.002",
    open_fee: str = "0",
) -> MarginEntry:
    return MarginEntry(
        side=side,
        quantity=D(q),
        price=D(p),
        stop=D(s),
        collateral=D(c),
        fee_rate=D(f),
        base_fee=D(base_fee),
        stop_slippage=D(a),
        open_fee=D(open_fee),
    )


def terms(rate: str = "0.00004", hours: int = H72, level: str = "1.18") -> MarginTerms:
    return MarginTerms(hourly_rate=D(rate), hours=hours, liquidation_level=D(level))


def o_long_liq(e: MarginEntry, t: MarginTerms, tick: Decimal) -> Decimal | None:
    q, p, c, f = F(e.quantity), F(e.price), F(e.collateral), F(e.fee_rate)
    debt = q * p * (1 + f) - c
    if debt <= 0:
        return None
    interest = o_interest(debt, F(t.hourly_rate), t.hours)
    price = F(t.liquidation_level) * (debt + interest) / (q - F(e.base_fee))
    return up(price, F(tick))


def o_short_liq(e: MarginEntry, t: MarginTerms, tick: Decimal) -> Decimal:
    q, p, c, f = F(e.quantity), F(e.price), F(e.collateral), F(e.fee_rate)
    k = c + q * p * (1 - f)
    interest = o_interest(q, F(t.hourly_rate), t.hours)
    return down(k / (F(t.liquidation_level) * (q + interest)), F(tick))


def o_w_long(e: MarginEntry, t: MarginTerms) -> Decimal:
    q, p, s, c, f, a = (
        F(x) for x in (e.quantity, e.price, e.stop, e.collateral, e.fee_rate, e.stop_slippage)
    )
    debt = max(F(0), q * p * (1 + f) - c)
    interest = o_interest(debt, F(t.hourly_rate), t.hours)
    return up(q * ((p - s) + f * (p + s) + a * s) + interest + F(e.open_fee))


def o_w_short(e: MarginEntry, t: MarginTerms) -> Decimal:
    q, p, s, f, a = (F(x) for x in (e.quantity, e.price, e.stop, e.fee_rate, e.stop_slippage))
    interest = o_interest(q, F(t.hourly_rate), t.hours)
    return up(q * ((s - p) + f * (p + s) + a * s) + interest * s + F(e.open_fee))


def o_stress_long(e: MarginEntry, t: MarginTerms, move: Fraction, lam: Fraction) -> Decimal:
    q, p, c, f = F(e.quantity), F(e.price), F(e.collateral), F(e.fee_rate)
    debt = max(F(0), q * p * (1 + f) - c)
    interest = o_interest(debt, F(t.hourly_rate), t.hours)
    return up(min(q * p * move, c + lam * debt) + 2 * f * q * p + interest)


def o_stress_short(e: MarginEntry, t: MarginTerms, move: Fraction, lam: Fraction) -> Decimal:
    q, p, c, f = F(e.quantity), F(e.price), F(e.collateral), F(e.fee_rate)
    r, h, ml = F(t.hourly_rate), t.hours, F(t.liquidation_level)
    exact_interest = q * ((1 + r) ** h - 1)
    liquidation = (c + q * p * (1 - f)) / (ml * (q + exact_interest))
    interest = o_interest(q, r, h)
    return up(
        min(q * p * move, c + lam * q * liquidation) + 2 * f * q * p + interest * p * (1 + move)
    )


def o_okx_ratio(
    side: PositionDirection,
    assets: Fraction,
    liability: Fraction,
    mmr: Fraction,
    lam: Fraction,
    basis: OkxFeeBasis,
    price: Fraction,
) -> Fraction:
    """OKX's ratio, written from the help text: equity / (|liability| x mmr + liquidation fee)."""
    if side is LONG:
        position_value = assets * price
        fee_base = liability if basis is OkxFeeBasis.LIABILITY else position_value
        return (position_value - liability) / (liability * mmr + lam * fee_base)
    owed = liability * price
    return (assets - owed) / (owed * mmr + lam * owed)


def _raises(call: Callable[[], object]) -> None:
    with pytest.raises(ValueError):  # noqa: PT011 - every refusal of bad input is a ValueError
        call()


# --- spot: the 7.10 goldens ------------------------------------------------------------------


def test_spot_trade_risk_golden_binance_btc_at_37_usd() -> None:
    # 7.10: "the stop floor 2 % gives W ~ 0.027 x notional (Binance fees) -> notional <= 37 USD".
    w = spot_trade_risk(
        quantity=D("0.0004625"),
        price=BTC,
        stop=D("79000"),
        fee_rate=F_BN,
        stop_slippage=A_S,
        min_stop_gap=G,
    )
    assert w == D("0.99456")
    assert F(w) / 37 == F("0.02688")
    assert risk_budget_check(risk=w, risk_fraction=R_EFF, equity=E_V).ok
    w38 = spot_trade_risk(
        quantity=D("0.000475"),
        price=BTC,
        stop=D("79000"),
        fee_rate=F_BN,
        stop_slippage=A_S,
        min_stop_gap=G,
    )
    assert w38 == D("1.02144")
    check = risk_budget_check(risk=w38, risk_fraction=R_EFF, equity=E_V)
    assert check == LimitCheck(
        need=D("1.02144"), room=D("1.00"), refusal=CashMarginRefusal.LIMIT_RISK_PER_TRADE
    )


def test_spot_stress_golden_about_20_usd_under_the_6_usd_cap() -> None:
    # 7.10: "the stress cap with the crypto floor 0.30 gives notional <= about 20 USD".
    cap = F("0.03") * F(E_V)
    under = spot_stress(quantity=D("0.00024825"), price=BTC, stress_down=D("0.30"), fee_rate=F_BN)
    over = spot_stress(quantity=D("0.000248375"), price=BTC, stress_down=D("0.30"), fee_rate=F_BN)
    assert under == D("5.99772")
    assert over == D("6.00074")
    assert F(under) <= cap < F(over)


def test_spot_stress_kraken_round_trip_fee_is_1_6_percent() -> None:
    # 7.10: "At Kraken Tier 1 the round trip costs about 1.6 % (0.80 % taker each way)".
    stress = spot_stress(quantity=D("1"), price=D("100"), stress_down=D("0"), fee_rate=F_KR)
    assert stress == D("1.6")


def test_spot_stop_floor_golden() -> None:
    # S_eff = min(S, P (1 - g)): a stop 0.125 % away is sized as if 2 % away.
    assert spot_stop_eff(price=BTC, stop=D("79900"), min_stop_gap=G) == D("78400")
    assert spot_stop_eff(price=BTC, stop=D("70000"), min_stop_gap=G) == D("70000")
    near = spot_trade_risk(
        quantity=D("0.0004625"),
        price=BTC,
        stop=D("79900"),
        fee_rate=F_BN,
        stop_slippage=A_S,
        min_stop_gap=G,
    )
    assert near == D("0.99456")


def test_spot_side_rules() -> None:
    assert spot_side_refusal(LONG) is None
    assert spot_side_refusal(SHORT) is CashMarginRefusal.SPOT_SHORT_NEEDS_MARGIN
    _raises(lambda: spot_side_refusal(PositionDirection.FLAT))


SPOT_GRID: Final = tuple(
    itertools.product(
        ("0.001", "0.5", "3"),
        ("0.0123", "25.5", "81000"),
        ("0.5", "0.97", "0.99"),
        ("0", "0.001", "0.008"),
        ("0", "0.005"),
        ("0", "0.02"),
    )
)


@pytest.mark.parametrize(("q", "p", "stop_share", "f", "a", "g"), SPOT_GRID)
def test_spot_kernels_match_the_oracle_on_generated_cases(
    q: str, p: str, stop_share: str, f: str, a: str, g: str
) -> None:
    qf, pf, ff, af, gf = F(q), F(p), F(f), F(a), F(g)
    stop = D(p) * D(stop_share)
    s_eff = min(F(stop), pf * (1 - gf))
    expected = up(qf * ((pf - s_eff) + ff * (pf + s_eff) + af * s_eff))
    got = spot_trade_risk(
        quantity=D(q), price=D(p), stop=stop, fee_rate=D(f), stop_slippage=D(a), min_stop_gap=D(g)
    )
    assert got == expected
    assert F(got) >= qf * (pf - F(stop))  # the loss at the stop is never understated
    move = F("0.30")
    assert spot_stress(quantity=D(q), price=D(p), stress_down=D("0.30"), fee_rate=D(f)) == up(
        qf * pf * move + 2 * ff * qf * pf
    )
    pool = CashPool(
        bot_stable=D("1000"),
        resting_buy_notional=D("10"),
        unified=False,
        futures_margin_in_use=D("0"),
    )
    check = cash_ok(quantity=D(q), price=D(p), fee_rate=D(f), pool=pool)
    assert check.need == up(qf * pf * (1 + ff))
    assert check.ok == (qf * pf * (1 + ff) <= F(990))


# --- spot: cash, inventory, lots and sell capacity -------------------------------------------


def test_cash_free_subtracts_resting_buys_and_unified_futures_margin() -> None:
    unified = CashPool(
        bot_stable=D("100"),
        resting_buy_notional=D("20"),
        unified=True,
        futures_margin_in_use=D("30"),
    )
    assert cash_free(unified) == D("50")
    separate = CashPool(
        bot_stable=D("100"),
        resting_buy_notional=D("20"),
        unified=False,
        futures_margin_in_use=D("0"),
    )
    assert cash_free(separate) == D("80")
    short = CashPool(
        bot_stable=D("10"),
        resting_buy_notional=D("20"),
        unified=False,
        futures_margin_in_use=D("0"),
    )
    assert cash_free(short) == D("0")
    _raises(
        lambda: CashPool(
            bot_stable=D("1"),
            resting_buy_notional=D("0"),
            unified=False,
            futures_margin_in_use=D("1"),
        )
    )
    _raises(
        lambda: CashPool(
            bot_stable=D("1"),
            resting_buy_notional=D("0"),
            unified=1,  # type: ignore[arg-type]
            futures_margin_in_use=D("0"),
        )
    )
    _raises(lambda: cash_free(object()))  # type: ignore[arg-type]


def test_cash_ok_boundary() -> None:
    pool = CashPool(
        bot_stable=D("100"),
        resting_buy_notional=D("20"),
        unified=True,
        futures_margin_in_use=D("30"),
    )
    exact = cash_ok(quantity=D("0.000625"), price=BTC, fee_rate=D("0"), pool=pool)
    assert exact == LimitCheck(need=D("50"), room=D("50"), refusal=None)
    with_fee = cash_ok(quantity=D("0.0005"), price=BTC, fee_rate=D("0.25"), pool=pool)
    assert with_fee.ok
    assert with_fee.need == D("50")
    tighter = CashPool(
        bot_stable=D("99.99999999"),
        resting_buy_notional=D("20"),
        unified=True,
        futures_margin_in_use=D("30"),
    )
    refused = cash_ok(quantity=D("0.000625"), price=BTC, fee_rate=D("0"), pool=tighter)
    assert refused.refusal is CashMarginRefusal.CASH_INSUFFICIENT
    assert refused.room == D("49.99999999")


def test_inventory_headroom_golden_and_boundary() -> None:
    lots = (LotMark(quantity=D("0.001"), price=BTC),)
    headroom = inventory_headroom(lots=lots, max_inventory_share=D("0.50"), equity=E_V)
    assert headroom == D("20")
    assert inventory_ok(quantity=D("0.00025"), price=BTC, headroom=headroom).ok
    over = inventory_ok(quantity=D("0.000250000125"), price=BTC, headroom=headroom)
    assert over == LimitCheck(
        need=D("20.00001"), room=D("20"), refusal=CashMarginRefusal.LIMIT_INVENTORY
    )
    full = (LotMark(quantity=D("0.002"), price=BTC),)
    assert inventory_headroom(lots=full, max_inventory_share=D("0.50"), equity=E_V) == D("0")


def test_inventory_needs_a_price_for_every_lot_but_equity_counts_it_zero() -> None:
    lots = (LotMark(quantity=D("0.001"), price=BTC), LotMark(quantity=D("5"), price=None))
    _raises(lambda: inventory_headroom(lots=lots, max_inventory_share=D("0.5"), equity=E_V))
    assert spot_pool_equity(cash=D("50"), lots=lots) == D("130")
    _raises(lambda: spot_pool_equity(cash=D("50"), lots=(object(),)))  # type: ignore[arg-type]


def test_owned_quantity_takes_the_base_fee_off() -> None:
    assert owned_quantity(filled=D("0.01"), base_fee=D("0.00001")) == D("0.00999")
    assert owned_quantity(filled=D("0.01"), base_fee=D("0")) == D("0.01")
    _raises(lambda: owned_quantity(filled=D("0.01"), base_fee=D("0.02")))


def test_sell_capacity_subtracts_the_locked_quantity() -> None:
    lots = (D("0.3"), D("0.2"))
    assert sell_capacity(lots=lots, locked=D("0.1")) == D("0.4")
    assert sell_capacity(lots=lots, locked=D("0.1"), replaced=D("0.1")) == D("0.5")
    assert sell_capacity(lots=lots, locked=D("0.6")) == D("0")
    assert sell_capacity(lots=(), locked=D("0")) == D("0")
    _raises(lambda: sell_capacity(lots=lots, locked=D("0.1"), replaced=D("0.2")))
    assert sell_ok(quantity=D("0.4"), capacity=D("0.4")).ok
    refused = sell_ok(quantity=D("0.40000001"), capacity=D("0.4"))
    assert refused.refusal is CashMarginRefusal.INVENTORY_NOT_OWNED


@pytest.mark.parametrize(
    ("lots", "locked", "replaced"),
    [
        (lots, locked, replaced)
        for lots in ((), ("0.1",), ("0.3", "0.2"), ("1", "2", "0.00000001"))
        for locked in ("0", "0.05", "0.5", "5")
        for replaced in ("0", "0.05", "0.5")
        if F(replaced) <= F(locked)
    ],
)
def test_sell_capacity_is_never_above_the_bot_lots(
    lots: tuple[str, ...], locked: str, replaced: str
) -> None:
    owned = sum((F(lot) for lot in lots), F(0))
    capacity = sell_capacity(lots=[D(lot) for lot in lots], locked=D(locked), replaced=D(replaced))
    assert F(0) <= F(capacity) <= owned
    assert F(capacity) == max(F(0), owned - F(locked) + F(replaced))


# --- margin: rates and the interest bound ----------------------------------------------------


def test_borrow_rate_golden_and_apr_boundary() -> None:
    rate = borrow_rate(
        current_hourly=D("0.00001"),
        next_hourly=D("0.00002"),
        rate_stress=D("2"),
        max_apr=D("0.25"),
    )
    assert (rate.raw_hourly, rate.hourly, rate.annual, rate.refusal) == (
        D("0.00002"),
        D("0.00004"),
        D("0.1752"),
        None,
    )
    at_limit = borrow_rate(
        current_hourly=D("0.0000285"),
        next_hourly=D("0.00001"),
        rate_stress=D("2"),
        max_apr=D("0.24966"),
    )
    assert at_limit.annual == D("0.24966")
    assert at_limit.refusal is None
    above = borrow_rate(
        current_hourly=D("0.0000285"),
        next_hourly=D("0.00001"),
        rate_stress=D("2"),
        max_apr=D("0.249659999999"),
    )
    assert above.refusal is CashMarginRefusal.BORROW_RATE_TOO_HIGH
    _raises(
        lambda: borrow_rate(
            current_hourly=D("0.00001"),
            next_hourly=D("0"),
            rate_stress=D("0.5"),
            max_apr=D("0.25"),
        )
    )


def test_kraken_hourly_rate_is_the_rollover_over_four_hours() -> None:
    assert kraken_hourly_rate(rollover_rate=D("0.0002")) == D("0.00005")


def test_interest_bound_golden() -> None:
    assert interest_bound(amount=D("13.35"), hourly_rate=D("0.00004"), hours=1) == D("0.000534")
    assert interest_bound(amount=D("13.35"), hourly_rate=D("0.00004"), hours=H72) == D("0.03850265")
    assert interest_bound(amount=D("0.00025"), hourly_rate=D("0.00004"), hours=H72) == D(
        "0.00000073"
    )
    assert interest_bound(amount=D("13.35"), hourly_rate=D("0"), hours=H72) == D("0")
    assert interest_bound(amount=D("0"), hourly_rate=D("0.00004"), hours=H72) == D("0")


@pytest.mark.parametrize(
    ("amount", "rate", "hours"),
    list(
        itertools.product(
            ("0.00025", "13.35", "123456.78901234"),
            ("0.000001", "0.00004", "0.0012345", "0.05"),
            (1, 2, 24, 71, 72, 168, MAX_INTEREST_HOURS),
        )
    ),
)
def test_interest_bound_matches_the_oracle_on_generated_cases(
    amount: str, rate: str, hours: int
) -> None:
    got = interest_bound(amount=D(amount), hourly_rate=D(rate), hours=hours)
    assert got == up(F(amount) * ((1 + F(rate)) ** hours - 1))


def test_interest_grows_with_the_horizon_and_the_rate() -> None:
    by_hours = [
        interest_bound(amount=D("13.35"), hourly_rate=D("0.00004"), hours=h)
        for h in (1, 24, 71, 72, 168)
    ]
    assert by_hours == sorted(set(by_hours))
    by_rate = [
        interest_bound(amount=D("13.35"), hourly_rate=D(r), hours=H72)
        for r in ("0", "0.00001", "0.00004", "0.0001")
    ]
    assert by_rate == sorted(set(by_rate))


@pytest.mark.parametrize("hours", [0, MAX_INTEREST_HOURS + 1, True, 72.0, -1])
def test_interest_hours_are_a_bounded_integer(hours: object) -> None:
    _raises(lambda: interest_bound(amount=D("1"), hourly_rate=D("0.0001"), hours=hours))  # type: ignore[arg-type]


# --- margin: the 7.10 entry at 3x ------------------------------------------------------------


def test_margin_long_golden_at_3x() -> None:
    # 7.10: "Isolated margin at 3x: ... about 7 USD own collateral and 13 USD borrowed".
    e = entry(LONG)
    assert margin_debt(e) == D("13.35")
    assert margin_leverage(e) == D("2.998500749625")
    assert margin_leverage_ok(e, max_leverage=3, venue_max_leverage=10).ok
    level = leverage_tier_ml(leverage=margin_leverage(e), rows=BINANCE_ROWS)
    assert level == D("1.18")
    t = terms(level=str(level))
    liquidation = margin_liq_price_long(e, t, tick=D("0.01"))
    assert (liquidation.debt, liquidation.interest, liquidation.price) == (
        D("13.35"),
        D("0.03850265"),
        D("63193.74"),
    )
    assert margin_trade_risk_long(e, t) == D("1.11550265")
    stress = margin_stress_long(e, t, stress_down=D("0.30"), liquidation_fee_rate=D("0.02"))
    assert stress == D("6.07850265")


def test_short_liquidation_golden() -> None:
    e = entry(SHORT, s="84000")
    liquidation = margin_liq_price_short(e, terms(), tick=D("0.01"))
    assert (liquidation.debt, liquidation.interest, liquidation.price) == (
        D("0.00025"),
        D("0.00000073"),
        D("90075.96"),
    )
    # Without the interest the price would be 90338.98: farther from the entry, on the unsafe side.
    assert liquidation.price is not None
    assert liquidation.price < D("90338.98")


def test_short_trade_risk_golden() -> None:
    e = entry(SHORT, s="84000")
    # q x [(S - P) + f (P + S) + a S] = 1.083 and Int(q) x S = 0.00000073 x 84000 = 0.06132.
    assert margin_trade_risk_short(e, terms()) == D("1.14432")


def test_short_stress_golden() -> None:
    e = entry(SHORT, s="84000")
    stress = margin_stress_short(e, terms(), stress_up=D("0.30"), liquidation_fee_rate=D("0.02"))
    # min(6, 7.1204) + 0.04 + 0.00000073 x 80000 x 1.3 = 6.11592
    assert stress == D("6.11592")


def test_the_opening_fee_is_part_of_the_trade_risk() -> None:
    # Kraken's borrow opening fee (0.01-0.05 %), given as an amount in quote by the venue row.
    assert margin_trade_risk_long(entry(LONG, open_fee="0.001"), terms()) == D("1.11650265")
    short = entry(SHORT, s="84000", open_fee="0.001")
    assert margin_trade_risk_short(short, terms()) == D("1.14532")


def test_margin_stop_is_mandatory() -> None:
    assert margin_stop_refusal(None) is CashMarginRefusal.MARGIN_NEEDS_STOP
    assert margin_stop_refusal(D("76000")) is None
    _raises(lambda: margin_stop_refusal(D("0")))


# --- margin: generated cases against the oracle ----------------------------------------------

MARGIN_GRID: Final = tuple(
    row
    for row in itertools.product(
        (LONG, SHORT),
        (("0.00025", "80000", "0.01"), ("0.5", "2.5", "0.0001")),
        ("0.01", "0.07"),  # stop distance as a share of the price
        ("0.34", "0.5", "1.2"),  # own collateral as a share of the notional (1.2: no debt)
        (("0", False), ("0.001", False), ("0.001", True)),  # the fee, and whether paid in base
        (("0", 1), ("0", H72), ("0.00004", 1), ("0.00004", H72)),  # the rate and the hours
        ("1.05", "1.18"),
        ("0.30", "1"),  # the stress move: 1 selects the liquidation bound of the min()
    )
    if not (row[0] is SHORT and row[4][1])
)


@pytest.mark.parametrize(
    ("side", "instrument", "distance", "collateral", "fee", "interest", "level", "move"),
    MARGIN_GRID,
)
def test_margin_kernels_match_the_oracle_on_generated_cases(  # noqa: PLR0913, PLR0917 - one grid row
    side: PositionDirection,
    instrument: tuple[str, str, str],
    distance: str,
    collateral: str,
    fee: tuple[str, bool],
    interest: tuple[str, int],
    level: str,
    move: str,
) -> None:
    q, p, tick = instrument
    fee_rate, in_base = fee
    notional = D(q) * D(p)
    stop = D(p) * (1 - D(distance)) if side is LONG else D(p) * (1 + D(distance))
    base_fee = str(D(q) * D(fee_rate)) if in_base else "0"
    e = entry(
        side, q=q, p=p, s=str(stop), c=str(notional * D(collateral)), f=fee_rate, base_fee=base_fee
    )
    t = terms(rate=interest[0], hours=interest[1], level=level)
    lam = F("0.02")
    if side is LONG:
        assert margin_liq_price_long(e, t, tick=D(tick)).price == o_long_liq(e, t, D(tick))
        assert margin_trade_risk_long(e, t) == o_w_long(e, t)
        got = margin_stress_long(e, t, stress_down=D(move), liquidation_fee_rate=D("0.02"))
        assert got == o_stress_long(e, t, F(move), lam)
    else:
        assert margin_liq_price_short(e, t, tick=D(tick)).price == o_short_liq(e, t, D(tick))
        assert margin_trade_risk_short(e, t) == o_w_short(e, t)
        got = margin_stress_short(e, t, stress_up=D(move), liquidation_fee_rate=D("0.02"))
        assert got == o_stress_short(e, t, F(move), lam)


def test_long_liquidation_uses_the_quantity_net_of_the_base_fee() -> None:
    plain = margin_liq_price_long(entry(LONG), terms(), tick=D("0.01")).price
    net = margin_liq_price_long(entry(LONG, base_fee="0.00000025"), terms(), tick=D("0.01")).price
    # 1.18 x 13.38850265 / 0.00024975 = 63256.9894... up to the tick: nearer the entry.
    assert (plain, net) == (D("63193.74"), D("63256.99"))


def test_a_long_without_debt_is_never_liquidated() -> None:
    e = entry(LONG, c="25")
    assert margin_debt(e) == D("0")
    liquidation = margin_liq_price_long(e, terms(), tick=D("0.01"))
    assert (liquidation.debt, liquidation.interest, liquidation.price) == (D("0"), D("0"), None)
    assert (
        margin_buffer_ok(
            side=LONG, price=BTC, stop=D("76000"), liquidation_price=None, buffer=BUFFER
        )
        is None
    )


def test_more_interest_moves_the_liquidation_toward_the_entry() -> None:
    rates = ("0", "0.00002", "0.00004", "0.0001")
    longs = [margin_liq_price_long(entry(LONG), terms(rate=r), tick=D("0.01")).price for r in rates]
    shorts = [
        margin_liq_price_short(entry(SHORT, s="84000"), terms(rate=r), tick=D("0.01")).price
        for r in rates
    ]
    long_prices = [price for price in longs if price is not None]
    short_prices = [price for price in shorts if price is not None]
    assert long_prices == sorted(set(long_prices))
    assert len(long_prices) == len(rates)
    assert short_prices == sorted(set(short_prices), reverse=True)
    assert len(short_prices) == len(rates)


def test_a_longer_horizon_raises_the_trade_risk() -> None:
    horizons = (1, 24, 72, 168)
    longs = [margin_trade_risk_long(entry(LONG), terms(hours=h)) for h in horizons]
    shorts = [margin_trade_risk_short(entry(SHORT, s="84000"), terms(hours=h)) for h in horizons]
    assert longs == sorted(set(longs))
    assert shorts == sorted(set(shorts))


# --- margin: the buffer law and the leverage -------------------------------------------------


def test_buffer_law_long_boundary() -> None:
    # P_liq 63193.74: P - 4 (P - S) = 63193.74 at S = 75798.435.
    def check(stop: str) -> CashMarginRefusal | None:
        return margin_buffer_ok(
            side=LONG, price=BTC, stop=D(stop), liquidation_price=D("63193.74"), buffer=BUFFER
        )

    assert check("76000") is None
    assert check("75798.435") is None
    assert check("75798.434") is CashMarginRefusal.LIMIT_LIQUIDATION_BUFFER


def test_buffer_law_short_boundary() -> None:
    # P_liq 90075.96: P + 4 (S - P) = 90075.96 at S = 82518.99.
    def check(stop: str) -> CashMarginRefusal | None:
        return margin_buffer_ok(
            side=SHORT, price=BTC, stop=D(stop), liquidation_price=D("90075.96"), buffer=BUFFER
        )

    assert check("82000") is None
    assert check("82518.99") is None
    assert check("82519") is CashMarginRefusal.LIMIT_LIQUIDATION_BUFFER


@pytest.mark.parametrize(
    ("side", "stop", "liquidation"),
    [
        (LONG, D("81000"), D("60000")),
        (SHORT, D("79000"), D("90000")),
        (SHORT, D("81000"), None),
        (PositionDirection.FLAT, D("79000"), D("60000")),
    ],
)
def test_buffer_law_refuses_malformed_input(
    side: PositionDirection, stop: Decimal, liquidation: Decimal | None
) -> None:
    _raises(
        lambda: margin_buffer_ok(
            side=side, price=BTC, stop=stop, liquidation_price=liquidation, buffer=BUFFER
        )
    )


@pytest.mark.parametrize(
    ("side", "price", "stop", "liquidation", "buffer"),
    list(
        itertools.product(
            (LONG, SHORT),
            ("100",),
            ("1", "5", "20"),  # the stop distance
            ("2", "15", "40", "79", "80", "81", "95", "99"),  # the liquidation distance
            ("0", "1.5", "3"),
        )
    ),
)
def test_buffer_law_matches_its_inequality(
    side: PositionDirection, price: str, stop: str, liquidation: str, buffer: str
) -> None:
    p, d_s, d_l, b = F(price), F(stop), F(liquidation), F(buffer)
    sign = -1 if side is LONG else 1
    s, liq = p + sign * d_s, p + sign * d_l
    safe = (liq <= p - (b + 1) * (p - s)) if side is LONG else (liq >= p + (b + 1) * (s - p))
    got = margin_buffer_ok(
        side=side, price=D(price), stop=D(str(s)), liquidation_price=D(str(liq)), buffer=D(buffer)
    )
    assert got is (None if safe else CashMarginRefusal.LIMIT_LIQUIDATION_BUFFER)


def test_leverage_boundary() -> None:
    at_three = entry(LONG, c="6.6666667")
    assert margin_leverage_ok(at_three, max_leverage=3, venue_max_leverage=10).ok
    exact = entry(LONG, q="0.0003", c="8")
    assert margin_leverage(exact) == D("3")
    assert margin_leverage_ok(exact, max_leverage=3, venue_max_leverage=10).ok
    above = entry(LONG, q="0.0003", c="7.99999999")
    check = margin_leverage_ok(above, max_leverage=3, venue_max_leverage=10)
    assert check.refusal is CashMarginRefusal.LIMIT_LEVERAGE
    assert check.need == D("3.000000003751")
    assert check.room == D("3")
    venue = margin_leverage_ok(exact, max_leverage=3, venue_max_leverage=2)
    assert venue.refusal is CashMarginRefusal.LIMIT_LEVERAGE
    assert venue.room == D("2")
    _raises(lambda: margin_leverage_ok(exact, max_leverage=0, venue_max_leverage=2))


# --- margin: the debt cap with pending borrows -----------------------------------------------


def _open_pairs() -> tuple[OpenLiability, ...]:
    return (
        OpenLiability(
            quote_debt=D("13.35"),
            quote_interest=D("0.01"),
            base_debt=D("0"),
            base_interest=D("0"),
            index_price=None,
        ),
        OpenLiability(
            quote_debt=D("0"),
            quote_interest=D("0"),
            base_debt=D("0.0001"),
            base_interest=D("0.000001"),
            index_price=BTC,
        ),
    )


def _pending() -> tuple[PendingBorrow, ...]:
    return (
        PendingBorrow(
            asset=BorrowAsset.QUOTE,
            amount=D("13.35"),
            index_price=None,
            hourly_rate=D("0.00004"),
            hours=H72,
        ),
        PendingBorrow(
            asset=BorrowAsset.BASE,
            amount=D("0.00025"),
            index_price=BTC,
            hourly_rate=D("0.00004"),
            hours=H72,
        ),
    )


def test_debt_headroom_counts_pending_borrows() -> None:
    open_pairs, pending = _open_pairs(), _pending()
    assert [open_liability_value(pair) for pair in open_pairs] == [D("13.36"), D("8.08")]
    assert [pending_liability_value(borrow) for borrow in pending] == [
        D("13.38850265"),
        D("20.0584"),
    ]
    headroom = debt_headroom(
        open_liabilities=open_pairs, pending=pending, max_debt_share=D("0.25"), equity=D("400")
    )
    # 100 - 13.36 - 8.08 - 13.38850265 - 20.0584
    assert headroom == D("45.11309735")
    without_pending = debt_headroom(
        open_liabilities=open_pairs, pending=(), max_debt_share=D("0.25"), equity=D("400")
    )
    assert without_pending == D("78.56")
    assert headroom < without_pending
    full = debt_headroom(
        open_liabilities=open_pairs, pending=pending, max_debt_share=D("0.25"), equity=E_V
    )
    assert full == D("0")


def test_debt_ok_boundary() -> None:
    def candidate(amount: str) -> PendingBorrow:
        return PendingBorrow(
            asset=BorrowAsset.QUOTE,
            amount=D(amount),
            index_price=None,
            hourly_rate=D("0"),
            hours=1,
        )

    assert debt_ok(candidate("45.11309735"), headroom=D("45.11309735")).ok
    refused = debt_ok(candidate("45.11309736"), headroom=D("45.11309735"))
    assert refused.refusal is CashMarginRefusal.LIMIT_LIABILITY
    loaded = debt_ok(
        PendingBorrow(
            asset=BorrowAsset.QUOTE,
            amount=D("13.35"),
            index_price=None,
            hourly_rate=D("0.00004"),
            hours=H72,
        ),
        headroom=D("13.38850264"),
    )
    assert loaded.refusal is CashMarginRefusal.LIMIT_LIABILITY  # the interest reserve counts


def test_entry_borrow_is_the_maximum_borrow_until_read() -> None:
    long_borrow = entry_borrow(entry(LONG), terms())
    assert long_borrow == PendingBorrow(
        asset=BorrowAsset.QUOTE,
        amount=D("13.35"),
        index_price=None,
        hourly_rate=D("0.00004"),
        hours=H72,
    )
    short_borrow = entry_borrow(entry(SHORT, s="84000"), terms(), index_price=BTC)
    assert short_borrow.asset is BorrowAsset.BASE
    assert pending_liability_value(short_borrow) == D("20.0584")
    _raises(lambda: entry_borrow(entry(SHORT, s="84000"), terms()))
    _raises(lambda: entry_borrow(entry(LONG), terms(), index_price=BTC))


def test_borrowable_read_covers_the_whole_borrow() -> None:
    assert borrow_available(need=D("13.35"), borrowable=D("13.35")).ok
    short = borrow_available(need=D("13.35"), borrowable=D("13.34999999"))
    assert short.refusal is CashMarginRefusal.BORROW_UNAVAILABLE


# --- ML*: Binance, OKX, Kraken ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("leverage", "level"),
    [
        ("1", "1.18"),
        ("2.5", "1.18"),
        ("3", "1.18"),
        ("3.000000000001", "1.15"),
        ("5", "1.15"),
        ("5.5", "1.05"),
        ("10", "1.05"),
    ],
)
def test_binance_level_is_the_row_of_the_leverage_rounded_up(leverage: str, level: str) -> None:
    assert leverage_tier_ml(leverage=D(leverage), rows=BINANCE_ROWS) == D(level)


def test_binance_level_refuses_a_leverage_beyond_the_table_and_a_bad_table() -> None:
    _raises(lambda: leverage_tier_ml(leverage=D("10.000000000001"), rows=BINANCE_ROWS))
    _raises(lambda: leverage_tier_ml(leverage=D("2"), rows=()))
    _raises(lambda: leverage_tier_ml(leverage=D("2"), rows=tuple(reversed(BINANCE_ROWS))))
    _raises(lambda: MarginLevelRow(max_leverage=3, level=D("1")))


def test_okx_ml_golden() -> None:
    # 7.2: on the position-value basis lambda_eff = lambda x L_m / (L_m - 1) = 1.5 lambda at 3x.
    def level(basis: OkxFeeBasis, fee: str = "0.001", leverage: str = "3") -> Decimal:
        return okx_ml_equivalent(
            mmr_tier=D("0.05"), fee_rate=D(fee), fee_basis=basis, leverage=D(leverage)
        )

    assert level(OkxFeeBasis.LIABILITY) == D("1.051")
    assert level(OkxFeeBasis.POSITION_VALUE) == D("1.0515")
    assert level(OkxFeeBasis.UNVERIFIED) == D("1.0515")
    # Far above the plan's 3x the entry-time reading would fall below OKX's own level: floored.
    assert level(OkxFeeBasis.POSITION_VALUE, fee="0.2", leverage="100") == D("1.3125")
    assert level(OkxFeeBasis.LIABILITY, fee="0") == D("1.05")


def test_okx_ml_agrees_with_okx_ratio_at_the_liquidation_boundary() -> None:
    def ratio(
        side: PositionDirection,
        assets: str,
        liability: str,
        fee: str,
        basis: OkxFeeBasis,
        price: str,
    ) -> Decimal:
        return okx_margin_ratio(
            side=side,
            assets=D(assets),
            liability=D(liability),
            mmr_tier=D("0.05"),
            fee_rate=D(fee),
            fee_basis=basis,
            price=D(price),
        )

    # LIABILITY: ML* 1.051; a long owing 2000.5 on 1 coin liquidates at 1.051 x 2000.5.
    assert ratio(LONG, "1", "2000.5", "0.001", OkxFeeBasis.LIABILITY, "2102.5255") == D("1")
    assert ratio(LONG, "1", "2000.5", "0.001", OkxFeeBasis.LIABILITY, "2102.53") > D("1")
    assert ratio(LONG, "1", "2000.5", "0.001", OkxFeeBasis.LIABILITY, "2102.52") < D("1")
    # A short holding 2102.5255 owing 1 coin liquidates at 2102.5255 / 1.051 = 2000.5.
    assert ratio(SHORT, "2102.5255", "1", "0.001", OkxFeeBasis.LIABILITY, "2000.5") == D("1")
    assert ratio(SHORT, "2102.5255", "1", "0.001", OkxFeeBasis.LIABILITY, "2000.49") > D("1")
    assert ratio(SHORT, "2102.5255", "1", "0.001", OkxFeeBasis.LIABILITY, "2000.51") < D("1")
    # POSITION_VALUE, the floored level 1.3125: a long owing 2000 liquidates at 2625.
    assert ratio(LONG, "1", "2000", "0.2", OkxFeeBasis.POSITION_VALUE, "2625") == D("1")
    # UNVERIFIED is the smaller ratio of the two bases.
    both = ratio(LONG, "1", "2000", "0.2", OkxFeeBasis.UNVERIFIED, "2625")
    assert both == min(
        ratio(LONG, "1", "2000", "0.2", basis, "2625")
        for basis in (OkxFeeBasis.LIABILITY, OkxFeeBasis.POSITION_VALUE)
    )


OKX_GRID: Final = tuple(
    itertools.product(
        (LONG, SHORT),
        ("0.01", "0.05", "0.1"),
        ("0", "0.0005", "0.001", "0.02"),
        tuple(OkxFeeBasis),
        ("1.5", "2", "3", "10", "25"),
    )
)


@pytest.mark.parametrize(("side", "mmr", "fee", "basis", "leverage"), OKX_GRID)
def test_okx_ml_is_above_one_and_never_after_okx_liquidates(
    side: PositionDirection, mmr: str, fee: str, basis: OkxFeeBasis, leverage: str
) -> None:
    level = okx_ml_equivalent(
        mmr_tier=D(mmr), fee_rate=D(fee), fee_basis=basis, leverage=D(leverage)
    )
    assert level > 1
    ml, m, lam = F(level), F(mmr), F(fee)
    covered = (
        (OkxFeeBasis.LIABILITY, OkxFeeBasis.POSITION_VALUE)
        if basis is OkxFeeBasis.UNVERIFIED
        else (basis,)
    )
    for reading in covered:
        if side is LONG:  # owes 1000 quote on 1 coin: our price ML* x 1000
            at = o_okx_ratio(LONG, F(1), F(1000), m, lam, reading, ml * 1000)
        else:  # holds 1000 quote owing 1 coin: our price 1000 / ML*
            at = o_okx_ratio(SHORT, F(1000), F(1), m, lam, reading, F(1000) / ml)
        assert at >= 1  # OKX has not liquidated yet at our liquidation price
        if basis is OkxFeeBasis.LIABILITY:
            assert at - 1 < RATIO * 10**4  # and it agrees up to the rounding of ML*


@pytest.mark.parametrize(
    ("side", "assets", "liability", "fee", "basis", "price"),
    list(
        itertools.product(
            (LONG, SHORT),
            ("1", "2102.5255"),
            ("1", "2000.5"),
            ("0", "0.001", "0.2"),
            (OkxFeeBasis.LIABILITY, OkxFeeBasis.POSITION_VALUE),
            ("1500", "2000.5", "2625"),
        )
    ),
)
def test_okx_ratio_matches_the_oracle(
    side: PositionDirection, assets: str, liability: str, fee: str, basis: OkxFeeBasis, price: str
) -> None:
    got = okx_margin_ratio(
        side=side,
        assets=D(assets),
        liability=D(liability),
        mmr_tier=D("0.05"),
        fee_rate=D(fee),
        fee_basis=basis,
        price=D(price),
    )
    expected = o_okx_ratio(side, F(assets), F(liability), F("0.05"), F(fee), basis, F(price))
    assert got == down(expected, RATIO)


def test_okx_inputs_fail_closed() -> None:
    _raises(
        lambda: okx_ml_equivalent(
            mmr_tier=D("0"), fee_rate=D("0.001"), fee_basis=OkxFeeBasis.LIABILITY, leverage=D("3")
        )
    )
    _raises(
        lambda: okx_ml_equivalent(
            mmr_tier=D("0.05"),
            fee_rate=D("0.001"),
            fee_basis=OkxFeeBasis.POSITION_VALUE,
            leverage=D("1"),
        )
    )
    _raises(
        lambda: okx_ml_equivalent(
            mmr_tier=D("0.05"),
            fee_rate=D("0.001"),
            fee_basis="LIABILITY",  # type: ignore[arg-type]
            leverage=D("3"),
        )
    )


def test_okx_liability_reading_takes_a_leverage_at_or_below_one() -> None:
    # D = q x P x (1 + f) - C_u: collateral that covers q x P but not the fee borrows the fee alone.
    fee_only = entry(LONG, q="1", p="100", s="90", c="100.05")
    assert margin_debt(fee_only) == D("0.05")
    lm = margin_leverage(fee_only)
    assert lm == D("0.999500249875")

    def level(basis: OkxFeeBasis, leverage: Decimal) -> Decimal:
        return okx_ml_equivalent(
            mmr_tier=D("0.05"), fee_rate=D("0.001"), fee_basis=basis, leverage=leverage
        )

    # The liability reading 1 + mmr + lambda does not use L_m at all.
    assert level(OkxFeeBasis.LIABILITY, lm) == D("1.051")
    assert level(OkxFeeBasis.LIABILITY, D("1")) == D("1.051")
    # lambda x L_m / (L_m - 1) needs L_m above 1: those readings still fail closed.
    for basis in (OkxFeeBasis.POSITION_VALUE, OkxFeeBasis.UNVERIFIED):
        _raises(lambda basis=basis: level(basis, lm))
        _raises(lambda basis=basis: level(basis, D("1")))
    for basis in OkxFeeBasis:
        _raises(lambda basis=basis: level(basis, D("0")))


def test_kraken_levels_golden_and_agreement() -> None:
    # 7.2: margin_stop 40 % of equity / used margin. At 3x a long of 1 coin at 3000 uses 1000 and
    # owes 2000: ML* = 1 + 0.4 x 1000 / 2000 = 1.2, liquidation at 1.2 x 2000 = 2400.
    long_level = kraken_ml_long(margin_stop=D("0.40"), used_margin=D("1000"), liability=D("2000"))
    assert long_level == D("1.2")
    assert kraken_margin_level(
        side=LONG, assets=D("1"), liability=D("2000"), used_margin=D("1000"), price=D("2400")
    ) == D("0.4")
    # A short holding 4000 with 1000 used: ML* = 4000 / 3600, liquidation at 3600 on 1 coin.
    short_level = kraken_ml_short(margin_stop=D("0.40"), used_margin=D("1000"), assets=D("4000"))
    assert short_level == D("1.111111111112")
    assert kraken_margin_level(
        side=SHORT, assets=D("4000"), liability=D("1"), used_margin=D("1000"), price=D("3600")
    ) == D("0.4")
    _raises(lambda: kraken_ml_short(margin_stop=D("0.40"), used_margin=D("1000"), assets=D("400")))
    _raises(lambda: kraken_ml_long(margin_stop=D("1.5"), used_margin=D("1000"), liability=D("1")))


# --- rounding: off-grid cases against the oracle (plan 7) ------------------------------------


def o_check(need: Decimal, room: Decimal, refusal: CashMarginRefusal) -> LimitCheck:
    """The oracle's check: refused exactly when the rounded need exceeds the rounded room."""
    return LimitCheck(need=need, room=room, refusal=None if need <= room else refusal)


def test_off_grid_goldens_round_on_the_safe_side() -> None:
    # 1 + 0.4 x 1000 / 3000 = 1.1333...: a level ML* rounds UP.
    level = kraken_ml_long(margin_stop=D("0.4"), used_margin=D("1000"), liability=D("3000"))
    assert level == D("1.133333333334")
    # 0.25 x 200.00000001 = 50.0000000025: a headroom rounds DOWN.
    headroom = debt_headroom(
        open_liabilities=(), pending=(), max_debt_share=D("0.25"), equity=D("200.00000001")
    )
    assert headroom == D("50.00000000")
    # 0.00012345 x 80000.01 = 9.8760012345: a need rounds UP.
    check = inventory_ok(quantity=D("0.00012345"), price=D("80000.01"), headroom=D("9.876"))
    assert (check.need, check.room) == (D("9.87600124"), D("9.876"))
    # A lot of 0.000000013 at 0.7 is worth 9.1E-9: equity and headroom fall by it, a need rises.
    lot = (LotMark(quantity=D("0.000000013"), price=D("0.7")),)
    assert spot_pool_equity(cash=D("0"), lots=lot) == D("0")
    assert inventory_headroom(lots=lot, max_inventory_share=D("1"), equity=D("1")) == D(
        "0.99999999"
    )
    small = inventory_ok(quantity=D("0.000000013"), price=D("0.7"), headroom=D("1"))
    assert small.need == D("0.00000001")


@pytest.mark.parametrize(
    ("stable", "resting", "futures"),
    list(
        itertools.product(
            ("100", "100.123456789", "20.000000009", "0.000000015"),
            ("0", "20.000000005", "0.0000000049"),
            ("0", "0.000000004", "30.5"),
        )
    ),
)
def test_cash_free_and_cash_ok_round_on_off_grid_cases(
    stable: str, resting: str, futures: str
) -> None:
    pool = CashPool(
        bot_stable=D(stable),
        resting_buy_notional=D(resting),
        unified=True,
        futures_margin_in_use=D(futures),
    )
    room = down(max(F(0), F(stable) - F(resting) - F(futures)))
    assert cash_free(pool) == room
    q, p, f = "0.000000013", "0.7", "0.001"
    need = up(F(q) * F(p) * (1 + F(f)))
    got = cash_ok(quantity=D(q), price=D(p), fee_rate=D(f), pool=pool)
    assert got == o_check(need, room, CashMarginRefusal.CASH_INSUFFICIENT)


INVENTORY_LOTS: Final = (
    (),
    (("0.000000013", "0.7"),),
    (("0.00012345", "80000.01"), ("3", "0.333333333")),
)


@pytest.mark.parametrize(
    ("lots", "share", "equity"),
    list(itertools.product(INVENTORY_LOTS, ("0.5", "0.123456789"), ("200", "200.00000001"))),
)
def test_inventory_headroom_and_pool_equity_round_down_on_off_grid_cases(
    lots: tuple[tuple[str, str], ...], share: str, equity: str
) -> None:
    marks = tuple(LotMark(quantity=D(q), price=D(p)) for q, p in lots)
    held = sum((F(q) * F(p) for q, p in lots), F(0))
    headroom = inventory_headroom(lots=marks, max_inventory_share=D(share), equity=D(equity))
    assert headroom == down(max(F(0), F(share) * F(equity) - held))
    cash = "50.000000001"
    assert spot_pool_equity(cash=D(cash), lots=marks) == down(F(cash) + held)


@pytest.mark.parametrize(
    ("q", "p", "headroom"),
    list(
        itertools.product(
            ("0.00012345", "0.000000013"),
            ("80000.01", "0.7"),
            ("0", "0.000000009", "9.876", "9.876000005", "9.87600124"),
        )
    ),
)
def test_inventory_ok_rounds_on_off_grid_cases(q: str, p: str, headroom: str) -> None:
    got = inventory_ok(quantity=D(q), price=D(p), headroom=D(headroom))
    expected = o_check(up(F(q) * F(p)), down(F(headroom)), CashMarginRefusal.LIMIT_INVENTORY)
    assert got == expected


@pytest.mark.parametrize(
    ("risk", "fraction", "equity"),
    list(
        itertools.product(
            ("0.123456789", "0.999999995", "1", "1.000000001"),
            ("0.005", "0.0049999999"),
            ("200", "200.00000001", "199.999999999"),
        )
    ),
)
def test_risk_budget_check_rounds_on_off_grid_cases(risk: str, fraction: str, equity: str) -> None:
    got = risk_budget_check(risk=D(risk), risk_fraction=D(fraction), equity=D(equity))
    room = down(F(fraction) * F(equity))
    assert got == o_check(up(F(risk)), room, CashMarginRefusal.LIMIT_RISK_PER_TRADE)


OFF_GRID_OPEN: Final = (
    OpenLiability(
        quote_debt=D("13.350000001"),
        quote_interest=D("0.000000004"),
        base_debt=D("0"),
        base_interest=D("0"),
        index_price=None,
    ),
    OpenLiability(
        quote_debt=D("0"),
        quote_interest=D("0"),
        base_debt=D("0.00012345"),
        base_interest=D("0.000000001"),
        index_price=D("80000.01"),
    ),
)
OFF_GRID_PENDING: Final = (
    PendingBorrow(
        asset=BorrowAsset.QUOTE,
        amount=D("13.350000001"),
        index_price=None,
        hourly_rate=D("0.0000417"),
        hours=H72,
    ),
    PendingBorrow(
        asset=BorrowAsset.BASE,
        amount=D("0.00012345"),
        index_price=D("80000.01"),
        hourly_rate=D("0.000041666666666666666667"),
        hours=7,
    ),
)


def o_open(liability: OpenLiability) -> Fraction:
    base = F(liability.base_debt) + F(liability.base_interest)
    index = F(0) if liability.index_price is None else F(liability.index_price)
    return F(liability.quote_debt) + F(liability.quote_interest) + base * index


def o_pending(borrow: PendingBorrow) -> Fraction:
    amount = F(borrow.amount)
    price = F(1) if borrow.index_price is None else F(borrow.index_price)
    return (amount + o_interest(amount, F(borrow.hourly_rate), borrow.hours)) * price


@pytest.mark.parametrize(
    ("open_count", "pending_count", "share", "equity"),
    list(
        itertools.product(
            (0, 1, 2), (0, 1, 2), ("0.25", "0.123456789"), ("200.00000001", "400", "1000.000000003")
        )
    ),
)
def test_debt_cap_rounds_liabilities_up_and_headroom_down_on_off_grid_cases(
    open_count: int, pending_count: int, share: str, equity: str
) -> None:
    open_pairs, pending = OFF_GRID_OPEN[:open_count], OFF_GRID_PENDING[:pending_count]
    assert [open_liability_value(pair) for pair in open_pairs] == [
        up(o_open(pair)) for pair in open_pairs
    ]
    assert [pending_liability_value(borrow) for borrow in pending] == [
        up(o_pending(borrow)) for borrow in pending
    ]
    used = sum(map(o_open, open_pairs), F(0)) + sum(map(o_pending, pending), F(0))
    headroom = debt_headroom(
        open_liabilities=open_pairs, pending=pending, max_debt_share=D(share), equity=D(equity)
    )
    assert headroom == down(max(F(0), F(share) * F(equity) - used))


@pytest.mark.parametrize(
    ("borrow", "headroom"),
    list(
        itertools.product(
            OFF_GRID_PENDING, ("0", "9.876000005", "9.87600159", "13.395", "1000.000000001")
        )
    ),
)
def test_debt_ok_rounds_on_off_grid_cases(borrow: PendingBorrow, headroom: str) -> None:
    expected = o_check(up(o_pending(borrow)), down(F(headroom)), CashMarginRefusal.LIMIT_LIABILITY)
    assert debt_ok(borrow, headroom=D(headroom)) == expected


OFF_GRID_MARGIN: Final = tuple(
    itertools.product(
        (LONG, SHORT),
        (("0.00012345", "80000.01", "0.01"), ("0.333333333", "2.71828183", "0.0001")),
        ("0.0123456789", "0.07"),  # stop distance as a share of the price
        ("0.34", "0.5000000001", "1.2"),  # own collateral as a share of the notional
        ("0", "0.00075"),  # the fee rate
        (("0.0000417", H72), ("0.000041666666666666666667", 7)),  # the rate and the hours
        ("1.05", "1.1812345"),
        ("0.3", "1"),  # the stress move
    )
)


@pytest.mark.parametrize(
    ("side", "instrument", "distance", "collateral", "fee", "interest", "level", "move"),
    OFF_GRID_MARGIN,
)
def test_margin_kernels_round_on_the_safe_side_on_off_grid_cases(  # noqa: PLR0913, PLR0917 - one grid row
    side: PositionDirection,
    instrument: tuple[str, str, str],
    distance: str,
    collateral: str,
    fee: str,
    interest: tuple[str, int],
    level: str,
    move: str,
) -> None:
    q, p, tick = instrument
    notional = D(q) * D(p)
    stop = D(p) * (1 - D(distance)) if side is LONG else D(p) * (1 + D(distance))
    e = entry(side, q=q, p=p, s=str(stop), c=str(notional * D(collateral)), f=fee)
    t = terms(rate=interest[0], hours=interest[1], level=level)
    rate, lam = F(interest[0]), F("0.02")
    if side is LONG:
        debt = max(F(0), F(q) * F(p) * (1 + F(fee)) - F(e.collateral))
        assert margin_debt(e) == up(debt)
        assert entry_borrow(e, t).amount == up(debt)
        liquidation = margin_liq_price_long(e, t, tick=D(tick))
        assert (liquidation.debt, F(liquidation.interest), liquidation.price) == (
            up(debt),
            o_interest(debt, rate, interest[1]),
            o_long_liq(e, t, D(tick)),
        )
        assert margin_trade_risk_long(e, t) == o_w_long(e, t)
        got = margin_stress_long(e, t, stress_down=D(move), liquidation_fee_rate=D("0.02"))
        assert got == o_stress_long(e, t, F(move), lam)
    else:
        assert margin_debt(e) == D(q)
        liquidation = margin_liq_price_short(e, t, tick=D(tick))
        assert (liquidation.debt, F(liquidation.interest), liquidation.price) == (
            D(q),
            o_interest(F(q), rate, interest[1]),
            o_short_liq(e, t, D(tick)),
        )
        assert margin_trade_risk_short(e, t) == o_w_short(e, t)
        got = margin_stress_short(e, t, stress_up=D(move), liquidation_fee_rate=D("0.02"))
        assert got == o_stress_short(e, t, F(move), lam)


@pytest.mark.parametrize(
    ("stop", "used", "liability"),
    list(
        itertools.product(
            ("0.4", "0.333333333", "1"),
            ("1000", "1000.000000001", "7"),
            ("3000", "2999.99999999", "0.7"),
        )
    ),
)
def test_kraken_levels_round_up_on_off_grid_cases(stop: str, used: str, liability: str) -> None:
    floor = F(stop) * F(used)
    got = kraken_ml_long(margin_stop=D(stop), used_margin=D(used), liability=D(liability))
    assert got == up(1 + floor / F(liability), RATIO)
    # A short holding K = floor + owed liquidates at K / (K - floor) = K / owed.
    held = D(stop) * D(used) + D(liability)
    got = kraken_ml_short(margin_stop=D(stop), used_margin=D(used), assets=held)
    assert got == up(F(held) / (F(held) - floor), RATIO)


@pytest.mark.parametrize(
    ("side", "assets", "liability", "used", "price"),
    list(
        itertools.product(
            (LONG, SHORT),
            ("1", "0.00012345", "7000.000000003"),
            ("2000", "2999.99999999"),
            ("1000", "7.000000001"),
            ("2400", "3000.000000007"),
        )
    ),
)
def test_kraken_margin_level_rounds_down_on_off_grid_cases(
    side: PositionDirection, assets: str, liability: str, used: str, price: str
) -> None:
    a, owed, at = F(assets), F(liability), F(price)
    equity = a * at - owed if side is LONG else a - owed * at
    got = kraken_margin_level(
        side=side, assets=D(assets), liability=D(liability), used_margin=D(used), price=D(price)
    )
    assert got == down(equity / F(used), RATIO)


# --- types, refusals and the static rule -----------------------------------------------------


class _Sub(Decimal):
    """A Decimal subclass: refused (exact types)."""


@pytest.mark.parametrize(
    "bad",
    [1.0, 1, True, None, "1", D("NaN"), D("sNaN"), D("Infinity"), D("-Infinity"), _Sub("1")],
)
def test_a_value_that_is_not_a_finite_decimal_is_refused(bad: object) -> None:
    _raises(
        lambda: spot_trade_risk(
            quantity=bad,  # type: ignore[arg-type]
            price=BTC,
            stop=D("79000"),
            fee_rate=F_BN,
            stop_slippage=A_S,
            min_stop_gap=G,
        )
    )
    _raises(lambda: interest_bound(amount=bad, hourly_rate=D("0.0001"), hours=1))  # type: ignore[arg-type]
    _raises(lambda: MarginEntry(**{**_entry_fields(), "collateral": bad}))  # type: ignore[arg-type]


def _entry_fields() -> dict[str, object]:
    e = entry(LONG)
    return {name: getattr(e, name) for name in MarginEntry.__dataclass_fields__}


@pytest.mark.parametrize(
    "changes",
    [
        {"side": PositionDirection.FLAT},
        {"side": "LONG"},
        {"stop": D("80000")},
        {"stop": D("81000")},
        {"side": SHORT, "stop": D("79000")},
        {"side": SHORT, "stop": D("84000"), "base_fee": D("0.000001")},
        {"base_fee": D("0.00025")},
        {"quantity": D("0")},
        {"collateral": D("0")},
        {"fee_rate": D("1")},
        {"stop_slippage": D("-0.001")},
        {"open_fee": D("-1")},
    ],
)
def test_a_malformed_margin_entry_is_refused(changes: dict[str, object]) -> None:
    _raises(lambda: MarginEntry(**{**_entry_fields(), **changes}))  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "build",
    [
        lambda: MarginTerms(hourly_rate=D("0.0001"), hours=72, liquidation_level=D("1")),
        lambda: MarginTerms(hourly_rate=D("1"), hours=72, liquidation_level=D("1.1")),
        lambda: MarginTerms(hourly_rate=D("0.0001"), hours=0, liquidation_level=D("1.1")),
        lambda: PendingBorrow(
            asset=BorrowAsset.BASE, amount=D("1"), index_price=None, hourly_rate=D("0"), hours=1
        ),
        lambda: PendingBorrow(
            asset=BorrowAsset.QUOTE, amount=D("1"), index_price=BTC, hourly_rate=D("0"), hours=1
        ),
        lambda: PendingBorrow(
            asset="QUOTE",  # type: ignore[arg-type]
            amount=D("1"),
            index_price=None,
            hourly_rate=D("0"),
            hours=1,
        ),
        lambda: OpenLiability(
            quote_debt=D("0"),
            quote_interest=D("0"),
            base_debt=D("1"),
            base_interest=D("0"),
            index_price=None,
        ),
        lambda: LotMark(quantity=D("1"), price=D("0")),
        lambda: LimitCheck(need=D("2"), room=D("1"), refusal=None),
        lambda: LimitCheck(need=D("1"), room=D("1"), refusal=CashMarginRefusal.LIMIT_LIABILITY),
        lambda: margin_liq_price_long(entry(SHORT, s="84000"), terms(), tick=D("0.01")),
        lambda: margin_liq_price_short(entry(LONG), terms(), tick=D("0.01")),
        lambda: margin_trade_risk_short(entry(LONG), terms()),
        lambda: margin_stress_long(
            entry(SHORT, s="84000"), terms(), stress_down=D("0.3"), liquidation_fee_rate=D("0")
        ),
        lambda: margin_liq_price_long(entry(LONG), terms(), tick=D("0")),
        lambda: margin_liq_price_short(
            entry(SHORT, q="1", p="2.5", s="3", c="1"), terms(), tick=D("10")
        ),
        lambda: spot_stop_eff(price=BTC, stop=BTC, min_stop_gap=G),
        lambda: spot_stress(quantity=D("1"), price=BTC, stress_down=D("1.1"), fee_rate=F_BN),
        lambda: risk_budget_check(risk=D("1"), risk_fraction=D("2"), equity=E_V),
        # A pending borrow with no horizon would carry no interest reserve.
        lambda: PendingBorrow(
            asset=BorrowAsset.QUOTE, amount=D("1"), index_price=None, hourly_rate=D("0"), hours=0
        ),
        # A base debt at an index of 0 would be valued at 0 in the debt cap.
        lambda: OpenLiability(
            quote_debt=D("0"),
            quote_interest=D("0"),
            base_debt=D("1"),
            base_interest=D("0"),
            index_price=D("0"),
        ),
        # A negative lot would enlarge the inventory headroom and the sell capacity.
        lambda: LotMark(quantity=D("-1"), price=BTC),
        lambda: sell_capacity(lots=(D("-1"),), locked=D("0")),
        # A negative or a whole liquidation fee, or a negative up move, would lower the stress.
        lambda: margin_stress_short(
            entry(SHORT, s="84000"), terms(), stress_up=D("0.3"), liquidation_fee_rate=D("-0.01")
        ),
        lambda: margin_stress_short(
            entry(SHORT, s="84000"), terms(), stress_up=D("0.3"), liquidation_fee_rate=D("1")
        ),
        lambda: margin_stress_short(
            entry(SHORT, s="84000"), terms(), stress_up=D("-0.1"), liquidation_fee_rate=D("0.02")
        ),
        lambda: margin_stress_long(
            entry(LONG), terms(), stress_down=D("1.1"), liquidation_fee_rate=D("0.02")
        ),
        # A negative buffer would weaken the buffer law.
        lambda: margin_buffer_ok(
            side=LONG, price=BTC, stop=D("76000"), liquidation_price=D("60000"), buffer=D("-1")
        ),
        # A zero liability: a ValueError, never a ZeroDivisionError (LIABILITY) or a ratio.
        lambda: okx_margin_ratio(
            side=LONG,
            assets=D("1"),
            liability=D("0"),
            mmr_tier=D("0.05"),
            fee_rate=D("0.001"),
            fee_basis=OkxFeeBasis.LIABILITY,
            price=D("2000"),
        ),
        lambda: okx_margin_ratio(
            side=LONG,
            assets=D("1"),
            liability=D("0"),
            mmr_tier=D("0.05"),
            fee_rate=D("0.001"),
            fee_basis=OkxFeeBasis.POSITION_VALUE,
            price=D("2000"),
        ),
        # A refusal is the enum itself, not its text.
        lambda: LimitCheck(
            need=D("2"),
            room=D("1"),
            refusal="RISK.LIMIT_LIABILITY",  # type: ignore[arg-type]
        ),
    ],
)
def test_malformed_records_and_calls_are_refused(build: Callable[[], object]) -> None:
    _raises(build)


# --- range edges -----------------------------------------------------------------------------


def test_range_edges_of_the_rates_the_fees_the_tiers_and_the_stops() -> None:
    # rho = 1 (no stress) is allowed; the stressed hourly rate must stay below 1.
    plain = borrow_rate(
        current_hourly=D("0.00001"), next_hourly=D("0"), rate_stress=D("1"), max_apr=D("0.25")
    )
    assert (plain.raw_hourly, plain.hourly) == (D("0.00001"), D("0.00001"))
    near = borrow_rate(
        current_hourly=D("0.4999999"), next_hourly=D("0"), rate_stress=D("2"), max_apr=D("10000")
    )
    assert near.hourly == D("0.9999998")
    _raises(
        lambda: borrow_rate(
            current_hourly=D("0.5"), next_hourly=D("0"), rate_stress=D("2"), max_apr=D("10000")
        )
    )
    _raises(
        lambda: borrow_rate(
            current_hourly=D("0.6"), next_hourly=D("0"), rate_stress=D("2"), max_apr=D("10000")
        )
    )
    # A fee of the whole fill leaves nothing owned, and is allowed.
    assert owned_quantity(filled=D("0.01"), base_fee=D("0.01")) == D("0")
    # Two rows of the same leverage make the table ambiguous.
    _raises(
        lambda: leverage_tier_ml(
            leverage=D("2"),
            rows=(
                MarginLevelRow(max_leverage=3, level=D("1.18")),
                MarginLevelRow(max_leverage=3, level=D("1.15")),
            ),
        )
    )
    # OKX's tier maintenance rate lies in (0, 1).
    assert okx_ml_equivalent(
        mmr_tier=D("0.999999"), fee_rate=D("0"), fee_basis=OkxFeeBasis.LIABILITY, leverage=D("3")
    ) == D("1.999999")
    _raises(
        lambda: okx_ml_equivalent(
            mmr_tier=D("1"), fee_rate=D("0"), fee_basis=OkxFeeBasis.LIABILITY, leverage=D("3")
        )
    )
    # Kraken's margin_stop lies in (0, 1]: 1 is allowed.
    assert kraken_ml_long(margin_stop=D("1"), used_margin=D("1000"), liability=D("2000")) == D(
        "1.5"
    )


# --- the Decimal range and the exact context -------------------------------------------------


def test_inputs_outside_the_decimal_range_are_refused() -> None:
    def bound(rate: str, amount: str = "13.35") -> Decimal:
        return interest_bound(amount=D(amount), hourly_rate=D(rate), hours=MAX_INTEREST_HOURS)

    def oracle(rate: str, amount: str = "13.35") -> Decimal:
        return up(F(amount) * ((1 + F(rate)) ** MAX_INTEREST_HOURS - 1))

    widest = "0." + "3" * DECIMAL_MAX_DIGITS  # 40 digits
    smallest = f"1E-{DECIMAL_MAX_EXPONENT}"
    largest = f"1E+{DECIMAL_MAX_EXPONENT}"
    # Accepted at each edge (the longest rate also bounds the time of the (1 + r)^H loop).
    assert bound(widest) == oracle(widest)
    assert bound(smallest) == oracle(smallest)
    assert bound("0E-50") == D("0")  # zero in any spelling
    assert bound("0.00004", amount=largest) == oracle("0.00004", amount=largest)
    # Refused one step beyond each edge, in every record that carries a rate.
    for rate in (widest + "3", f"1E-{DECIMAL_MAX_EXPONENT + 1}"):
        _raises(lambda rate=rate: bound(rate))
        _raises(lambda rate=rate: terms(rate=rate))
        _raises(
            lambda rate=rate: PendingBorrow(
                asset=BorrowAsset.QUOTE,
                amount=D("1"),
                index_price=None,
                hourly_rate=D(rate),
                hours=H72,
            )
        )
    _raises(lambda: bound("0.00004", amount=f"1E+{DECIMAL_MAX_EXPONENT + 1}"))
    # Inputs of more than 400 digits, beyond the exact context: a ValueError, never decimal.Inexact.
    _raises(lambda: sell_capacity(lots=(D("1"), D("1E-450")), locked=D("0")))
    _raises(lambda: spot_pool_equity(cash=D("1" * 450), lots=()))


def test_a_result_beyond_the_exact_context_is_a_value_error() -> None:
    # No input in the Decimal range is known to reach it; the module's ValueError contract (which
    # the engine turns into RISK.CALC_FAILURE) must hold even if a later formula does.
    _raises(lambda: risk_cash._exact(F(1, 3)))
    _raises(lambda: risk_cash._grid(F(10**401 + 1), D("1E-8"), up=True))


def test_refusal_values_are_the_risk_codes() -> None:
    existing = {
        CashMarginRefusal.LIMIT_RISK_PER_TRADE: RiskCode.LIMIT_RISK_PER_TRADE,
        CashMarginRefusal.LIMIT_LEVERAGE: RiskCode.LIMIT_LEVERAGE,
        CashMarginRefusal.LIMIT_LIQUIDATION_BUFFER: RiskCode.LIMIT_LIQUIDATION_BUFFER,
    }
    for refusal, code in existing.items():
        assert refusal.value == code.value
    assert {refusal.value for refusal in CashMarginRefusal} - {
        code.value for code in existing.values()
    } == {
        "RISK.SPOT_SHORT_NEEDS_MARGIN",
        "RISK.INVENTORY_NOT_OWNED",
        "RISK.CASH_INSUFFICIENT",
        "RISK.LIMIT_INVENTORY",
        "RISK.MARGIN_NEEDS_STOP",
        "RISK.BORROW_RATE_TOO_HIGH",
        "RISK.LIMIT_LIABILITY",
        "RISK.BORROW_UNAVAILABLE",
    }


def test_the_module_raises_powers_by_multiplication_and_passes_the_risk_rules() -> None:
    path = Path(risk_cash.__file__)
    tree = ast.parse(path.read_text(encoding="utf-8"))
    powers = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.BinOp | ast.AugAssign) and isinstance(node.op, ast.Pow)
    ]
    calls = {
        node.func.id
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
    }
    math_names = {
        node.attr
        for node in ast.walk(tree)
        if isinstance(node, ast.Attribute)
        and isinstance(node.value, ast.Name)
        and node.value.id == "math"
    }
    assert powers == []
    assert "pow" not in calls
    assert math_names <= {"ceil", "floor"}
    tree_path = Path(__file__).resolve().parents[3] / "src" / "trader_domain" / "risk_cash.py"
    assert tree_path in risk_files()
    label = "src/trader_domain/risk_cash.py"
    source = path.read_text(encoding="utf-8")
    assert [finding.render() for finding in scan_text(scan_risk_static, source, label)] == []
