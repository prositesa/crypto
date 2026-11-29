"""Option and structure kernels of the risk engine (program FV, task FV3;
.cache/fv-design/PLAN.md sections 7.5 and 7.9).

The oracles are ``fractions.Fraction`` arithmetic written from the plan's 7.5 text alone and never
call ``trader_domain.risk_options``: the expiry payoff of the legs, a brute-force minimum of it over
a fine grid of expiry prices (no knowledge of where the kinks are), the closed forms of each kind
(the plan's example ``L* = n m (K2 - K1) - n m (P1 - P2)``), the 15 points of the Greeks grid,
the conv loss factor, and the legging reserve as the largest brute-force reserve of every fill
state on a grid of filled shares (each short leg at most the long leg of its own type), with no
knowledge of corners. Generated cases come from a seeded ``random.Random`` (deterministic;
Phase 4's three property files stay three). Goldens are written out by hand. Mutations M3-1..M3-5
of the plan each turn a named test RED (M3-1 ``test_max_loss_counts_the_price_zero``, M3-2
``test_a_net_short_call_is_unbounded``, M3-3 ``test_legging_reserve_covers_the_long_legs``, M3-4
``test_the_grid_is_capped_by_the_remaining_max_loss``, M3-5
``test_calendars_and_diagonals_are_refused``).
"""

import ast
import dataclasses
import itertools
import math
import random
from collections.abc import Callable, Sequence
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from typing import Any, Final

import pytest

from trader_domain import risk_options
from trader_domain.clock import NS_PER_S
from trader_domain.exchange_models import PositionDirection, Side
from trader_domain.risk_options import (
    GREEK_UNITS,
    LONG_PREMIUM_KINDS,
    PLAN_TERMS,
    ExpiryOutcome,
    GreekSource,
    GreekUnits,
    GreekUse,
    LegFees,
    LegOutcome,
    OptionContract,
    OptionKind,
    OptionLeg,
    OptionQuote,
    OptionRefusal,
    OptionTerms,
    SettlementClass,
    StressGrid,
    Structure,
    StructureAdmission,
    StructureKind,
    admissible,
    book_loss,
    classify,
    delta_equivalent,
    expiry_outcome,
    expiry_refusal,
    fee_reserve,
    greek_grid_loss,
    greeks_refusals,
    hold_until_utc_ns,
    kink_prices,
    legging_reserve,
    max_loss,
    net_premium,
    net_vega,
    payoff,
    quote_refusals,
    remaining_max_loss,
    settle_fee_reserve,
    settlement_class,
    short_leg_caps,
    slope_at_infinity,
    stress_loss,
    structure_risk,
    trade_fee,
)

L: Final = PositionDirection.LONG
S: Final = PositionDirection.SHORT
C: Final = OptionKind.CALL_OPTION
P: Final = OptionKind.PUT_OPTION
NOW: Final = 1_800_000_000 * NS_PER_S
EXPIRY: Final = NOW + 7 * 86_400 * NS_PER_S
QUANTUM: Final = Fraction(1, 10**8)
QTYS: Final = ("1", "2", "0.5", "3")
MULTS: Final = ("1", "0.01", "0.1", "10")
SEEDS: Final = range(12)
ZERO_FEES: Final = LegFees(open_fee=Decimal(0), close_fee=Decimal(0), settle_fee=Decimal(0))
VERIFIED: Final = GreekUnits(
    per_contract=False,
    iv_unit=Decimal(1),
    vega_iv_step=Decimal("0.01"),
    theta_days=1,
    verified=True,
)
"""A verified units row in the normal form: an input of the tests, not a venue fact."""
UNLIMITED: Final = dataclasses.replace(
    PLAN_TERMS, short_uncovered_allowed=True, coin_settled_allowed=True
)
"""Both class-H flags set: what changes, and what does not."""


# --- builders (inputs, not oracles) ---------------------------------------------------------------


def contract(
    kind: OptionKind, strike: int | str, *, mult: str = "1", **where: Any
) -> OptionContract:
    fields: dict[str, Any] = {
        "underlying": "BTCUSD",
        "expiry_utc_ns": EXPIRY,
        "settlement_asset": "USDT",
        **where,
    }
    return OptionContract(kind=kind, strike=Decimal(strike), multiplier=Decimal(mult), **fields)


def leg(
    side: PositionDirection,
    kind: OptionKind,
    strike: int | str,
    *,
    qty: str = "1",
    premium: str = "0",
    mult: str = "1",
    **where: Any,
) -> OptionLeg:
    return OptionLeg(
        contract=contract(kind, strike, mult=mult, **where),
        side=side,
        qty=Decimal(qty),
        premium=Decimal(premium),
    )


def quote(of: OptionContract, **fields: Any) -> OptionQuote:
    base = OptionQuote(
        contract=of,
        mark=Decimal(10),
        mark_iv=Decimal("0.5"),
        bid=Decimal("9.8"),
        ask=Decimal("10.2"),
        bid_iv=Decimal("0.49"),
        ask_iv=Decimal("0.51"),
        open_interest=Decimal(1000),
        delta=Decimal("0.5") if of.kind is C else Decimal("-0.5"),
        gamma=Decimal("0.001"),
        vega=Decimal(1),
        theta=Decimal(-1),
        units=VERIFIED,
        marks_utc_ns=NOW,
        greeks_utc_ns=NOW,
    )
    return dataclasses.replace(base, **fields)


def rng_of(seed: object) -> random.Random:
    return random.Random(str(seed))  # noqa: S311 - reproducible test cases, not a secret


def price(rng: random.Random) -> str:
    return str(Decimal(rng.randint(0, 300)) / 20)


def kind_legs(kind: StructureKind, rng: random.Random) -> list[OptionLeg]:
    """Legs of ``kind`` with drawn strikes, size and premiums, in a shuffled order."""
    qty, mult = rng.choice(QTYS), rng.choice(MULTS)
    k1, k2, k3, k4 = sorted(rng.sample(range(50, 151, 5), 4))
    shapes: dict[StructureKind, list[tuple[PositionDirection, OptionKind, int]]] = {
        StructureKind.LONG_CALL: [(L, C, k2)],
        StructureKind.LONG_PUT: [(L, P, k2)],
        StructureKind.LONG_STRADDLE: [(L, P, k2), (L, C, k2)],
        StructureKind.LONG_STRANGLE: [(L, P, k1), (L, C, k3)],
        StructureKind.CALL_DEBIT_SPREAD: [(L, C, k1), (S, C, k3)],
        StructureKind.PUT_DEBIT_SPREAD: [(S, P, k1), (L, P, k3)],
        StructureKind.CALL_CREDIT_SPREAD: [(S, C, k1), (L, C, k3)],
        StructureKind.PUT_CREDIT_SPREAD: [(L, P, k1), (S, P, k3)],
        StructureKind.IRON_CONDOR: [(L, P, k1), (S, P, k2), (S, C, k3), (L, C, k4)],
    }
    legs = [
        leg(side, opt, strike, qty=qty, mult=mult, premium=price(rng))
        for side, opt, strike in shapes[kind]
    ]
    rng.shuffle(legs)
    return legs


def free_legs(rng: random.Random) -> list[OptionLeg]:
    """One to four legs of any side, type, strike and size (one underlying and expiry)."""
    return [
        leg(
            rng.choice((L, S)),
            rng.choice((C, P)),
            rng.randrange(50, 151, 5),
            qty=rng.choice(QTYS),
            mult=rng.choice(MULTS),
            premium=price(rng),
        )
        for _ in range(rng.randint(1, 4))
    ]


# --- oracles (Fraction, from the 7.5 text) --------------------------------------------------------


def units(one: OptionLeg) -> Fraction:
    return Fraction(one.qty) * Fraction(one.multiplier)


def eps(one: OptionLeg) -> int:
    return 1 if one.side is L else -1


def oracle_payoff(legs: Sequence[OptionLeg], x: Fraction) -> Fraction:
    total = Fraction(0)
    for one in legs:
        strike = Fraction(one.strike)
        value = max(x - strike, Fraction(0)) if one.kind is C else max(strike - x, Fraction(0))
        total += eps(one) * units(one) * value
    return total


def oracle_premium(legs: Sequence[OptionLeg]) -> Fraction:
    return sum((eps(one) * units(one) * Fraction(one.premium) for one in legs), Fraction(0))


def oracle_call_slope(legs: Sequence[OptionLeg]) -> Fraction:
    return sum((eps(one) * units(one) for one in legs if one.kind is C), Fraction(0))


def brute_force_max_loss(legs: Sequence[OptionLeg]) -> Fraction:
    """N0 minus the lowest payoff on the grid 0, 1/2, 1, ... up to three times the top strike."""
    top = 3 * max(Fraction(one.strike) for one in legs)
    step = Fraction(1, 2)
    lowest = min(oracle_payoff(legs, step * i) for i in range(int(top / step) + 1))
    return oracle_premium(legs) - lowest


def ceil_quantum(value: Fraction) -> Fraction:
    return Fraction(math.ceil(value / QUANTUM)) * QUANTUM


def oracle_grid(
    legs: Sequence[OptionLeg], greeks: Sequence[tuple[Fraction, ...]], grid: tuple[Fraction, ...]
) -> Fraction:
    """max(0, max over the 15 points of -sum eps n m (d dS + g dS^2 / 2 + v dsig x 100 + t))."""
    index, s_dn, s_up = grid
    moves = (-s_dn * index, -s_dn * index / 2, Fraction(0), s_up * index / 2, s_up * index)
    worst = Fraction(0)
    for d_s, scenario in itertools.product(moves, range(3)):
        total = Fraction(0)
        for one, (delta, gamma, vega, theta, sigma) in zip(legs, greeks, strict=True):
            d_sigma = (-Fraction(3, 10) * sigma, Fraction(0), max(sigma / 2, Fraction(1, 10)))
            change = delta * d_s + gamma * d_s * d_s / 2 + vega * d_sigma[scenario] * 100 + theta
            total += eps(one) * units(one) * change
        worst = max(worst, -total)
    return worst


def fees_of(n: int, fee: str = "0") -> tuple[LegFees, ...]:
    one = Decimal(fee)
    return tuple(LegFees(open_fee=one, close_fee=one, settle_fee=one) for _ in range(n))


# --- payoff and maximum loss ----------------------------------------------------------------------


@pytest.mark.parametrize("seed", SEEDS)
def test_payoff_premium_and_slope_match_the_oracle(seed: int) -> None:
    rng = rng_of(seed)
    legs = free_legs(rng)
    for x in ("0", "1", "49", "50", "77", "100.5", "150", "400"):
        assert Fraction(payoff(legs, Decimal(x))) == oracle_payoff(legs, Fraction(x))
    assert Fraction(net_premium(legs)) == oracle_premium(legs)
    assert Fraction(slope_at_infinity(legs)) == oracle_call_slope(legs)
    strikes = sorted({one.strike for one in legs})
    assert kink_prices(legs) == (Decimal(0), *strikes)


@pytest.mark.parametrize("kind", list(StructureKind))
def test_max_loss_of_every_kind_equals_brute_force(kind: StructureKind) -> None:
    rng = rng_of(f"kind-{kind}")
    for _ in range(10):
        legs = kind_legs(kind, rng)
        structure = Structure(kind=kind, legs=tuple(legs))
        assert Fraction(max_loss(structure)) == brute_force_max_loss(legs)
        assert max_loss(structure) == max_loss(legs)


@pytest.mark.parametrize("seed", range(40))
def test_max_loss_of_any_bounded_legs_equals_brute_force(seed: int) -> None:
    rng = rng_of(seed)
    legs = free_legs(rng)
    while oracle_call_slope(legs) < 0:
        legs = free_legs(rng)
    assert Fraction(max_loss(legs)) == brute_force_max_loss(legs)


def test_max_loss_counts_the_price_zero() -> None:
    """A short put loses most at an index of zero (M3-1): L* = n m K - n m P."""
    naked = [leg(S, P, 100, qty="2", premium="4")]
    assert max_loss(naked) == Decimal(192)
    ratio = [leg(L, P, 100, premium="9"), leg(S, P, 90, qty="3", premium="5")]
    assert max_loss(ratio) == Decimal(9 - 15 + 270 - 100)
    assert Fraction(max_loss(ratio)) == brute_force_max_loss(ratio)


@pytest.mark.parametrize(
    "kind", [StructureKind.CALL_CREDIT_SPREAD, StructureKind.PUT_CREDIT_SPREAD]
)
def test_a_credit_spread_loses_the_width_times_the_size_minus_the_credit(
    kind: StructureKind,
) -> None:
    rng = rng_of(f"credit-{kind}")
    for _ in range(20):
        legs = kind_legs(kind, rng)
        (short,) = [one for one in legs if one.side is S]
        (long,) = [one for one in legs if one.side is L]
        width = abs(Fraction(long.strike) - Fraction(short.strike))
        credit = units(short) * (Fraction(short.premium) - Fraction(long.premium))
        assert Fraction(max_loss(legs)) == units(short) * width - credit


def test_an_iron_condor_loses_its_wider_wing_minus_the_credit() -> None:
    rng = rng_of("condor")
    for _ in range(20):
        legs = sorted(kind_legs(StructureKind.IRON_CONDOR, rng), key=lambda one: one.strike)
        k1, k2, k3, k4 = (Fraction(one.strike) for one in legs)
        credit = -oracle_premium(legs)
        expected = units(legs[0]) * max(k2 - k1, k4 - k3) - credit
        assert Fraction(max_loss(legs)) == expected


def test_the_plan_examples_golden() -> None:
    credit = [leg(S, C, 100, qty="3", premium="6"), leg(L, C, 110, qty="3", premium="2")]
    assert max_loss(credit) == Decimal(18)
    condor = [
        leg(L, P, 80, qty="2", mult="0.1", premium="1"),
        leg(S, P, 90, qty="2", mult="0.1", premium="3"),
        leg(S, C, 110, qty="2", mult="0.1", premium="3"),
        leg(L, C, 120, qty="2", mult="0.1", premium="1"),
    ]
    assert net_premium(condor) == Decimal("-0.8")
    assert max_loss(condor) == Decimal("1.2")
    debit = [leg(L, C, 100, premium="6"), leg(S, C, 110, premium="3")]
    assert max_loss(debit) == Decimal(3)


@pytest.mark.parametrize("kind", sorted(LONG_PREMIUM_KINDS))
def test_a_long_premium_kind_loses_its_premium(kind: StructureKind) -> None:
    rng = rng_of(f"long-{kind}")
    for _ in range(10):
        legs = kind_legs(kind, rng)
        assert Fraction(max_loss(legs)) == oracle_premium(legs)


def test_a_net_short_call_is_unbounded() -> None:
    """The slope at infinity is the net call size; below zero nothing bounds the loss (M3-2)."""
    naked = [leg(S, C, 100, qty="2", mult="0.1", premium="5")]
    assert slope_at_infinity(naked) == Decimal("-0.2")
    assert slope_at_infinity([leg(L, C, 100)]) == Decimal(1)
    credit = [leg(S, C, 100), leg(L, C, 110)]
    assert slope_at_infinity(credit) == Decimal(0)
    with pytest.raises(ValueError, match="no maximum loss"):
        max_loss(naked)
    with pytest.raises(ValueError, match="no maximum loss"):
        remaining_max_loss(naked, [Decimal(5)])
    ratio = [leg(L, C, 100), leg(S, C, 110, qty="2")]
    assert admissible(StructureKind.CALL_DEBIT_SPREAD, ratio, UNLIMITED).refusals == (
        OptionRefusal.STRUCTURE_KIND_MISMATCH,
        OptionRefusal.STRUCTURE_UNBOUNDED,
    )
    assert admissible(StructureKind.CALL_CREDIT_SPREAD, credit, PLAN_TERMS).admitted


# --- shapes and admission -------------------------------------------------------------------------


@pytest.mark.parametrize("kind", list(StructureKind))
def test_every_kind_is_admitted_and_no_other_kind_takes_its_legs(kind: StructureKind) -> None:
    rng = rng_of(f"admit-{kind}")
    for _ in range(5):
        legs = kind_legs(kind, rng)
        assert classify(legs) is kind
        admission = admissible(kind, legs, PLAN_TERMS)
        assert admission.admitted
        assert admission.structure == Structure(kind=kind, legs=tuple(legs))
        for other in StructureKind:
            if other is not kind:
                refused = admissible(other, legs, UNLIMITED)
                assert refused.refusals == (OptionRefusal.STRUCTURE_KIND_MISMATCH,)
                with pytest.raises(ValueError, match="do not form"):
                    Structure(kind=other, legs=tuple(legs))


def test_the_order_of_the_legs_is_free() -> None:
    condor = [leg(L, P, 80), leg(S, P, 90), leg(S, C, 110), leg(L, C, 120)]
    for order in itertools.permutations(condor):
        assert classify(order) is StructureKind.IRON_CONDOR


@pytest.mark.parametrize(
    ("legs", "kind"),
    [
        ([leg(L, P, 90), leg(L, C, 100)], StructureKind.LONG_STRANGLE),
        ([leg(L, P, 100), leg(L, C, 100)], StructureKind.LONG_STRADDLE),
        ([leg(L, P, 110), leg(L, C, 100)], None),
        ([leg(L, C, 100), leg(S, C, 100)], None),
        ([leg(L, C, 100), leg(S, C, 110, qty="2")], None),
        ([leg(L, C, 100), leg(S, C, 110, mult="0.1")], None),
        ([leg(L, P, 80), leg(S, P, 100), leg(S, C, 100), leg(L, C, 120)], None),
        ([leg(L, P, 80), leg(S, C, 90), leg(S, P, 110), leg(L, C, 120)], None),
        ([leg(L, C, 100), leg(L, C, 100)], None),
        ([leg(S, C, 100)], None),
        ([leg(S, P, 100), leg(S, C, 100)], None),
        ([leg(L, C, 100), leg(L, P, 100), leg(L, C, 110)], None),
    ],
    ids=[
        "strangle",
        "straddle",
        "call-below-put",
        "same-strike-vertical",
        "ratio",
        "two-multipliers",
        "iron-butterfly",
        "crossed-condor",
        "duplicate",
        "naked-call",
        "short-straddle",
        "three-longs",
    ],
)
def test_the_shape_rules(legs: list[OptionLeg], kind: StructureKind | None) -> None:
    assert classify(legs) is kind


def test_calendars_and_diagonals_are_refused() -> None:
    """Two expiries are never one structure (M3-5)."""
    later = EXPIRY + 7 * 86_400 * NS_PER_S
    calendar = [leg(S, C, 100, premium="3"), leg(L, C, 100, premium="5", expiry_utc_ns=later)]
    diagonal = [leg(L, C, 100, premium="6"), leg(S, C, 110, premium="3", expiry_utc_ns=later)]
    for legs, kind in (
        (calendar, StructureKind.CALL_DEBIT_SPREAD),
        (diagonal, StructureKind.CALL_DEBIT_SPREAD),
    ):
        assert classify(legs) is None
        assert admissible(kind, legs, UNLIMITED).refusals == (
            OptionRefusal.STRUCTURE_MIXED,
            OptionRefusal.STRUCTURE_KIND_MISMATCH,
        )
        with pytest.raises(ValueError, match="share one underlying"):
            Structure(kind=kind, legs=tuple(legs))
        with pytest.raises(ValueError, match="share one underlying"):
            max_loss(legs)


def test_two_underlyings_or_two_assets_are_refused() -> None:
    mixed = [leg(L, C, 100), leg(S, C, 110, underlying="ETHUSD")]
    assets = [leg(L, C, 100), leg(S, C, 110, settlement_asset="USDC")]
    for legs in (mixed, assets):
        refused = admissible(StructureKind.CALL_DEBIT_SPREAD, legs, PLAN_TERMS)
        assert refused.refusals[:2] == (
            OptionRefusal.STRUCTURE_MIXED,
            OptionRefusal.STRUCTURE_KIND_MISMATCH,
        )


@pytest.mark.parametrize(
    ("legs", "plan", "unlimited"),
    [
        (
            [leg(S, C, 100, premium="5")],
            (
                OptionRefusal.STRUCTURE_KIND_MISMATCH,
                OptionRefusal.STRUCTURE_UNBOUNDED,
                OptionRefusal.SHORT_OPTION_REFUSED,
            ),
            (OptionRefusal.STRUCTURE_KIND_MISMATCH, OptionRefusal.STRUCTURE_UNBOUNDED),
        ),
        (
            [leg(S, P, 100, premium="5")],
            (OptionRefusal.STRUCTURE_KIND_MISMATCH, OptionRefusal.SHORT_OPTION_REFUSED),
            (OptionRefusal.STRUCTURE_KIND_MISMATCH,),
        ),
        (
            [leg(S, P, 90), leg(S, C, 110)],
            (
                OptionRefusal.STRUCTURE_KIND_MISMATCH,
                OptionRefusal.STRUCTURE_UNBOUNDED,
                OptionRefusal.SHORT_OPTION_REFUSED,
            ),
            (OptionRefusal.STRUCTURE_KIND_MISMATCH, OptionRefusal.STRUCTURE_UNBOUNDED),
        ),
        (
            [leg(L, P, 100), leg(S, P, 90, qty="2")],
            (OptionRefusal.STRUCTURE_KIND_MISMATCH, OptionRefusal.SHORT_OPTION_REFUSED),
            (OptionRefusal.STRUCTURE_KIND_MISMATCH,),
        ),
        (
            [leg(S, P, 100), leg(L, C, 110)],
            (OptionRefusal.STRUCTURE_KIND_MISMATCH, OptionRefusal.SHORT_OPTION_REFUSED),
            (OptionRefusal.STRUCTURE_KIND_MISMATCH,),
        ),
    ],
    ids=["naked-call", "naked-put", "short-strangle", "put-ratio", "put-covered-by-call"],
)
def test_a_naked_short_leg_is_refused_whatever_the_flags_say(
    legs: list[OptionLeg],
    plan: tuple[OptionRefusal, ...],
    unlimited: tuple[OptionRefusal, ...],
) -> None:
    """The flag lifts only SHORT_OPTION_REFUSED; no kind of the set admits the shape (FV-L11)."""
    for kind in StructureKind:
        assert admissible(kind, legs, PLAN_TERMS).refusals == plan
        assert admissible(kind, legs, UNLIMITED).refusals == unlimited
        assert admissible(kind, legs, UNLIMITED).structure is None


def test_a_naked_put_is_not_a_credit_spread() -> None:
    refused = admissible(StructureKind.PUT_CREDIT_SPREAD, [leg(S, P, 100)], PLAN_TERMS)
    assert not refused.admitted
    assert OptionRefusal.SHORT_OPTION_REFUSED in refused.refusals


def test_coin_settled_options_are_refused() -> None:
    coin = [leg(L, C, 100, premium="0.01", settlement_asset="BTC")]
    assert admissible(StructureKind.LONG_CALL, coin, PLAN_TERMS).refusals == (
        OptionRefusal.COIN_SETTLED_REFUSED,
    )
    assert admissible(StructureKind.LONG_CALL, coin, UNLIMITED).refusals == (
        OptionRefusal.COIN_SETTLED_UNMODELLED,
    )
    second = [leg(L, C, 100), leg(S, C, 110, settlement_asset="BTC")]
    assert admissible(StructureKind.CALL_DEBIT_SPREAD, second, PLAN_TERMS).refusals == (
        OptionRefusal.STRUCTURE_MIXED,
        OptionRefusal.STRUCTURE_KIND_MISMATCH,
        OptionRefusal.COIN_SETTLED_REFUSED,
    )
    assert admissible(StructureKind.CALL_DEBIT_SPREAD, second, UNLIMITED).refusals == (
        OptionRefusal.STRUCTURE_MIXED,
        OptionRefusal.STRUCTURE_KIND_MISMATCH,
        OptionRefusal.COIN_SETTLED_UNMODELLED,
    )
    for usd in ("USDT", "USDC", "USD", "USDG"):
        stable = [leg(L, C, 100, premium="2", settlement_asset=usd)]
        assert admissible(StructureKind.LONG_CALL, stable, PLAN_TERMS).admitted
    with pytest.raises(ValueError, match="coin-settled"):
        Structure(kind=StructureKind.LONG_CALL, legs=tuple(coin))
    with pytest.raises(ValueError, match="coin-settled"):
        max_loss(coin)
    with pytest.raises(ValueError, match="coin-settled"):
        greek_grid_loss(
            coin,
            [quote(coin[0].contract)],
            StressGrid(index=Decimal(100), s_dn=Decimal("0.3"), s_up=Decimal("0.3")),
        )


def test_an_admission_holds_a_structure_or_refusals() -> None:
    structure = Structure(kind=StructureKind.LONG_CALL, legs=(leg(L, C, 100),))
    with pytest.raises(ValueError, match="never both"):
        StructureAdmission(structure=structure, refusals=(OptionRefusal.STALE_GREEKS,))
    with pytest.raises(ValueError, match="never both"):
        StructureAdmission(structure=None, refusals=())
    with pytest.raises(ValueError, match="catalogue order"):
        StructureAdmission(
            structure=None,
            refusals=(OptionRefusal.STRUCTURE_UNBOUNDED, OptionRefusal.STRUCTURE_MIXED),
        )
    with pytest.raises(ValueError, match="catalogue order"):
        StructureAdmission(
            structure=None,
            refusals=(OptionRefusal.STRUCTURE_MIXED, OptionRefusal.STRUCTURE_MIXED),
        )
    with pytest.raises(ValueError, match="is a Structure"):
        StructureAdmission(structure=TEXT, refusals=())


# --- settlement asset -----------------------------------------------------------------------------


def test_settlement_classes() -> None:
    assert [settlement_class(name) for name in ("USDT", "USDC", "USD", "USDG", "BTC", "ETH")] == [
        SettlementClass.STABLE,
        SettlementClass.STABLE,
        SettlementClass.USD,
        SettlementClass.USD,
        SettlementClass.COIN,
        SettlementClass.COIN,
    ]
    for bad in ("", " USDT", 7):
        with pytest.raises(ValueError, match="non-empty name"):
            settlement_class(bad)  # type: ignore[arg-type]


@pytest.mark.parametrize("rate", ["0.97", "0.99", "1", "1.01", "1.2"])
def test_a_usd_loss_enters_the_book_through_conv(rate: str) -> None:
    amount = Decimal("123.456")
    expected = ceil_quantum(Fraction(amount) * max(Fraction(1), 1 / Fraction(rate)))
    assert Fraction(book_loss(amount, "USD", usdt_usd=Decimal(rate))) == expected
    assert book_loss(amount, "USDG", usdt_usd=Decimal(rate)) == book_loss(
        amount, "USD", usdt_usd=Decimal(rate)
    )
    assert book_loss(amount, "USDT", usdt_usd=Decimal(rate)) == amount


def test_conv_golden_and_refusals() -> None:
    assert book_loss(Decimal(99), "USD", usdt_usd=Decimal("0.99")) == Decimal(100)
    assert book_loss(Decimal(99), "USD", usdt_usd=Decimal("1.01")) == Decimal(99)
    assert book_loss(Decimal("1E-9"), "USDC", usdt_usd=None) == Decimal("1E-9")
    with pytest.raises(ValueError, match="USDT price in USD"):
        book_loss(Decimal(1), "USD", usdt_usd=None)
    with pytest.raises(ValueError, match="coin-settled"):
        book_loss(Decimal(1), "BTC", usdt_usd=Decimal(1))
    with pytest.raises(ValueError, match="must not be negative"):
        book_loss(Decimal(-1), "USDT", usdt_usd=None)
    with pytest.raises(ValueError, match="above zero"):
        book_loss(Decimal(1), "USDT", usdt_usd=Decimal(0))


# --- fees and the per-trade risk ------------------------------------------------------------------


def test_trade_fee_is_rate_times_index_times_size_capped_only_when_given() -> None:
    one = leg(L, C, 60_000, premium="100")
    assert trade_fee(one, fee_rate=Decimal("0.0003"), index=Decimal(60_000)) == Decimal(18)
    capped = trade_fee(
        one, fee_rate=Decimal("0.0003"), index=Decimal(60_000), premium_cap=Decimal("0.07")
    )
    assert capped == Decimal(7)
    small = leg(L, C, 60_000, qty="0.01", premium="100")
    assert trade_fee(small, fee_rate=Decimal("0.0005"), index=Decimal(60_000)) == Decimal("0.3")
    for mult, cap in (("10", "70"), ("0.1", "0.7")):
        sized = leg(L, C, 60_000, mult=mult, premium="100")
        assert trade_fee(
            sized, fee_rate=Decimal("0.0003"), index=Decimal(60_000), premium_cap=Decimal("0.07")
        ) == Decimal(cap)
    with pytest.raises(ValueError, match=r"lies in \[0, 1\]"):
        trade_fee(one, fee_rate=Decimal("1.5"), index=Decimal(1))


def test_fee_reserve_caps_only_the_open_fee() -> None:
    """The close premium is not known (a short leg bought back in the money costs more): the
    venue cap on the premium binds the open fee only; the close fee is rate x u x n x m."""
    spread = Structure(
        kind=StructureKind.CALL_DEBIT_SPREAD,
        legs=(
            leg(L, C, 60_000, mult="0.1", premium="100"),
            leg(S, C, 61_000, mult="0.1", premium="50"),
        ),
    )
    rates: dict[str, Any] = {
        "fee_rate": Decimal("0.0003"),
        "delivery_rate": Decimal("0.0003"),
        "index": Decimal(60_000),
    }
    assert fee_reserve(spread, premium_cap=Decimal("0.07"), **rates) == (
        LegFees(open_fee=Decimal("0.7"), close_fee=Decimal("1.8"), settle_fee=Decimal("1.86")),
        LegFees(open_fee=Decimal("0.35"), close_fee=Decimal("1.8"), settle_fee=Decimal("1.86")),
    )
    assert fee_reserve(spread, **rates) == (
        LegFees(open_fee=Decimal("1.8"), close_fee=Decimal("1.8"), settle_fee=Decimal("1.86")),
        LegFees(open_fee=Decimal("1.8"), close_fee=Decimal("1.8"), settle_fee=Decimal("1.86")),
    )


def test_the_settlement_reserve_binds_only_the_kinds_with_a_short_leg() -> None:
    credit = Structure(
        kind=StructureKind.CALL_CREDIT_SPREAD,
        legs=(leg(S, C, 100, qty="3"), leg(L, C, 110, qty="3")),
    )
    assert settle_fee_reserve(credit, delivery_rate=Decimal("0.0003")) == (
        Decimal("0.108"),
        Decimal("0.108"),
    )
    straddle = Structure(kind=StructureKind.LONG_STRADDLE, legs=(leg(L, C, 100), leg(L, P, 100)))
    assert settle_fee_reserve(straddle, delivery_rate=Decimal("0.0003")) == (
        Decimal(0),
        Decimal(0),
    )


def test_structure_risk_goldens() -> None:
    long_call = Structure(kind=StructureKind.LONG_CALL, legs=(leg(L, C, 100, premium="5"),))
    fees = fee_reserve(
        long_call, fee_rate=Decimal("0.0005"), delivery_rate=Decimal("0.0003"), index=Decimal(100)
    )
    assert fees == (
        LegFees(open_fee=Decimal("0.05"), close_fee=Decimal("0.05"), settle_fee=Decimal(0)),
    )
    assert structure_risk(long_call, fees) == Decimal("5.1")
    condor = Structure(
        kind=StructureKind.IRON_CONDOR,
        legs=(
            leg(L, P, 80, qty="2", mult="0.1", premium="1"),
            leg(S, P, 90, qty="2", mult="0.1", premium="3"),
            leg(S, C, 110, qty="2", mult="0.1", premium="3"),
            leg(L, C, 120, qty="2", mult="0.1", premium="1"),
        ),
    )
    fees = fee_reserve(
        condor, fee_rate=Decimal("0.0003"), delivery_rate=Decimal("0.0003"), index=Decimal(100)
    )
    assert {fee.total for fee in fees} == {Decimal("0.0216")}
    assert structure_risk(condor, fees) == Decimal("1.2864")


@pytest.mark.parametrize("kind", list(StructureKind))
def test_structure_risk_is_the_max_loss_plus_every_fee(kind: StructureKind) -> None:
    rng = rng_of(f"risk-{kind}")
    for _ in range(5):
        legs = tuple(kind_legs(kind, rng))
        structure = Structure(kind=kind, legs=legs)
        fees = fee_reserve(
            structure,
            fee_rate=Decimal("0.0005"),
            delivery_rate=Decimal("0.0003"),
            index=Decimal(100),
        )
        paid = sum((Fraction(fee.total) for fee in fees), Fraction(0))
        loss = max(brute_force_max_loss(legs), Fraction(0)) + paid
        assert Fraction(structure_risk(structure, fees)) == ceil_quantum(loss)
        settle = sum((Fraction(fee.settle_fee) for fee in fees), Fraction(0))
        assert (settle == 0) == (kind in LONG_PREMIUM_KINDS)


def test_a_negative_max_loss_is_reserved_as_zero() -> None:
    """A credit above the width (an arbitrage at the limit prices) reserves the fees only."""
    over = Structure(
        kind=StructureKind.CALL_CREDIT_SPREAD,
        legs=(leg(S, C, 100, premium="12"), leg(L, C, 110, premium="1")),
    )
    assert max_loss(over) == Decimal(-1)
    assert structure_risk(over, fees_of(2, "0.25")) == Decimal("1.5")
    assert structure_risk(over, fees_of(2)) == Decimal(0)


def test_a_usd_structure_risk_goes_through_conv() -> None:
    usd = Structure(
        kind=StructureKind.LONG_CALL, legs=(leg(L, C, 100, premium="49", settlement_asset="USD"),)
    )
    assert structure_risk(usd, fees_of(1, "0.5"), usdt_usd=Decimal("0.98")) == Decimal(
        "51.53061225"
    )
    with pytest.raises(ValueError, match="USDT price in USD"):
        structure_risk(usd, fees_of(1))
    stable = Structure(kind=StructureKind.LONG_CALL, legs=(leg(L, C, 100, premium="49"),))
    assert structure_risk(stable, fees_of(1, "0.5"), usdt_usd=Decimal("0.97")) == Decimal("50.5")
    assert structure_risk(stable, fees_of(1, "0.5")) == Decimal("50.5")


# --- legging --------------------------------------------------------------------------------------


def protector_index(legs: Sequence[OptionLeg], short: OptionLeg) -> int:
    """The long leg of the short leg's own type (7.5 (c): its protecting long leg)."""
    (index,) = [i for i, one in enumerate(legs) if one.kind is short.kind and one.side is L]
    return index


def fill_states(legs: Sequence[OptionLeg]) -> list[list[Decimal]]:
    """Every fill state with each leg at 0, n / 2 or n and each short leg filled at most as much
    as its protecting long leg."""
    states = []
    for picks in itertools.product(("0", "0.5", "1"), repeat=len(legs)):
        filled = [one.qty * Decimal(pick) for one, pick in zip(legs, picks, strict=True)]
        if all(
            one.side is L or amount <= filled[protector_index(legs, one)]
            for one, amount in zip(legs, filled, strict=True)
        ):
            states.append(filled)
    return states


def state_reserve(
    legs: Sequence[OptionLeg], filled: Sequence[Decimal], fees: Sequence[LegFees]
) -> Fraction:
    """max(brute-force max loss of the held quantities, 0) + each leg's fees in proportion to its
    filled share (a state that holds nothing reserves 0)."""
    held = [
        dataclasses.replace(one, qty=amount)
        for one, amount in zip(legs, filled, strict=True)
        if amount > 0
    ]
    if not held:
        return Fraction(0)
    share = sum(
        (
            Fraction(fee.total) * Fraction(amount) / Fraction(one.qty)
            for one, amount, fee in zip(legs, filled, fees, strict=True)
        ),
        Fraction(0),
    )
    return max(brute_force_max_loss(held), Fraction(0)) + share


def test_legging_reserve_covers_the_long_legs() -> None:
    """A debit spread's long leg costs more than the spread: legging reserves it (M3-3); a held
    leg carries all of its reserved fees (open 0.1, close 0.2, settlement 0.4)."""
    spread = Structure(
        kind=StructureKind.CALL_DEBIT_SPREAD,
        legs=(leg(L, C, 100, premium="6"), leg(S, C, 110, premium="3")),
    )
    fees = fees_of(2)
    assert structure_risk(spread, fees) == Decimal(3)
    half = [Decimal(1), Decimal(0)]
    assert legging_reserve(spread, half, fees) == Decimal(6)
    assert legging_reserve(spread, [Decimal(0), Decimal(0)], fees) == Decimal(6)
    assert legging_reserve(spread, [Decimal(1), Decimal(1)], fees) == Decimal(3)
    priced = (
        LegFees(open_fee=Decimal("0.1"), close_fee=Decimal("0.2"), settle_fee=Decimal("0.4")),
        LegFees(open_fee=Decimal("0.1"), close_fee=Decimal("0.2"), settle_fee=Decimal("0.4")),
    )
    assert legging_reserve(spread, half, priced) == Decimal("6.7")
    assert legging_reserve(spread, [Decimal(1), Decimal(1)], priced) == Decimal("4.4")


@pytest.mark.parametrize(("short_premium", "whole", "partial"), [("2", 8, 10), ("3", 6, 9)])
def test_an_iron_condor_legs_one_wing_at_a_time(
    short_premium: str, whole: int, partial: int
) -> None:
    """Long put 90 at 1, short put 100 and short call 110 at P, long call 120 at 1, n = m = 1.
    W_struct = 10 - (2 P - 2) = 12 - 2 P. The long legs, then the short put (the plan's order),
    with the short call not filled: the put wing loses 10 - (P - 1), the long call 1 more, so
    12 - P, above W_struct and above the plan's max(W_struct, long premiums 2)."""
    condor = Structure(
        kind=StructureKind.IRON_CONDOR,
        legs=(
            leg(L, P, 90, premium="1"),
            leg(S, P, 100, premium=short_premium),
            leg(S, C, 110, premium=short_premium),
            leg(L, C, 120, premium="1"),
        ),
    )
    fees = fees_of(4)
    assert structure_risk(condor, fees) == Decimal(whole)
    plan_order = [Decimal(1), Decimal(1), Decimal(0), Decimal(1)]
    assert Fraction(partial) == state_reserve(condor.legs, plan_order, fees)
    assert legging_reserve(condor, plan_order, fees) == Decimal(partial)
    assert legging_reserve(condor, [Decimal(0)] * 4, fees) == Decimal(partial)
    assert legging_reserve(condor, [Decimal(1)] * 4, fees) == Decimal(whole)


@pytest.mark.parametrize("kind", list(StructureKind))
def test_legging_reserve_is_the_largest_reserve_of_any_legging_state(kind: StructureKind) -> None:
    """Every fill state on the grid of shares 0, 1/2, 1 against the brute-force oracle: each
    partial state reserves the largest state reserve (corners included in the grid), never less
    than its own; the complete state reserves W_struct."""
    rng = rng_of(f"legging-states-{kind}")
    for _ in range(3):
        legs = tuple(kind_legs(kind, rng))
        structure = Structure(kind=kind, legs=legs)
        fees = fee_reserve(
            structure,
            fee_rate=Decimal("0.0005"),
            delivery_rate=Decimal("0.0003"),
            index=Decimal(100),
        )
        states = fill_states(legs)
        values = [state_reserve(legs, state, fees) for state in states]
        worst = ceil_quantum(max(values))
        for state, value in zip(states, values, strict=True):
            reserve = Fraction(legging_reserve(structure, state, fees))
            if state == [one.qty for one in legs]:
                assert reserve == Fraction(structure_risk(structure, fees))
            else:
                assert reserve == worst
                assert reserve >= value


@pytest.mark.parametrize("kind", list(StructureKind))
def test_legging_reserve_is_never_below_w_struct(kind: StructureKind) -> None:
    """Never below W_struct or the plan's long-leg term (open and close fees); equal to
    max(W_struct, long premiums + all their fees) for every kind but the condor; the same for
    every partial state, short legs filled or not."""
    rng = rng_of(f"legging-{kind}")
    for _ in range(5):
        structure = Structure(kind=kind, legs=tuple(kind_legs(kind, rng)))
        fees = fees_of(len(structure.legs), "0.01")
        whole = Fraction(structure_risk(structure, fees))
        longs = [(one, fee) for one, fee in zip(structure.legs, fees, strict=True) if one.side is L]
        plan = ceil_quantum(
            sum(
                (
                    units(one) * Fraction(one.premium) + Fraction(fee.open_fee + fee.close_fee)
                    for one, fee in longs
                ),
                Fraction(0),
            )
        )
        held = ceil_quantum(
            sum(
                (units(one) * Fraction(one.premium) + Fraction(fee.total) for one, fee in longs),
                Fraction(0),
            )
        )
        complete = [one.qty for one in structure.legs]
        reserves = set()
        for share, short_share in itertools.product(
            (Decimal(0), Decimal("0.5"), Decimal(1)), repeat=2
        ):
            filled = [
                one.qty * (share if one.side is L else min(share, short_share))
                for one in structure.legs
            ]
            if filled != complete:
                reserves.add(legging_reserve(structure, filled, fees))
        (reserve,) = reserves
        assert Fraction(reserve) >= max(whole, plan, held)
        if kind is not StructureKind.IRON_CONDOR:
            assert Fraction(reserve) == max(whole, held)
        assert legging_reserve(structure, complete, fees) == structure_risk(structure, fees)


def test_a_usd_legging_reserve_goes_through_conv() -> None:
    spread = Structure(
        kind=StructureKind.CALL_DEBIT_SPREAD,
        legs=(
            leg(L, C, 100, premium="6", settlement_asset="USD"),
            leg(S, C, 110, premium="3", settlement_asset="USD"),
        ),
    )
    half = [Decimal(1), Decimal(0)]
    expected = ceil_quantum(Fraction(6) / Fraction("0.98"))
    assert Fraction(legging_reserve(spread, half, fees_of(2), usdt_usd=Decimal("0.98"))) == expected
    assert legging_reserve(spread, half, fees_of(2), usdt_usd=Decimal("0.98")) == Decimal(
        "6.12244898"
    )
    assert legging_reserve(spread, half, fees_of(2), usdt_usd=Decimal("1.02")) == Decimal(6)
    with pytest.raises(ValueError, match="USDT price in USD"):
        legging_reserve(spread, half, fees_of(2))


def test_a_short_leg_never_fills_beyond_its_protector() -> None:
    condor = Structure(
        kind=StructureKind.IRON_CONDOR,
        legs=(leg(L, P, 80), leg(S, P, 90), leg(S, C, 110), leg(L, C, 120)),
    )
    filled = [Decimal("0.5"), Decimal(0), Decimal(0), Decimal(1)]
    assert short_leg_caps(condor, filled) == (Decimal(1), Decimal("0.5"), Decimal(1), Decimal(1))
    with pytest.raises(ValueError, match="beyond the long leg"):
        legging_reserve(condor, [Decimal("0.5"), Decimal(1), Decimal(0), Decimal(1)], fees_of(4))
    with pytest.raises(ValueError, match="above its quantity"):
        short_leg_caps(condor, [Decimal(2), Decimal(0), Decimal(0), Decimal(0)])
    with pytest.raises(ValueError, match="one Decimal per leg"):
        short_leg_caps(condor, [Decimal(0)])


# --- expiry ---------------------------------------------------------------------------------------


def test_the_entry_window_before_expiry() -> None:
    structure = Structure(kind=StructureKind.LONG_CALL, legs=(leg(L, C, 100),))
    edge = EXPIRY - 86_400 * NS_PER_S
    assert expiry_refusal(structure, now_utc_ns=edge, terms=PLAN_TERMS) is None
    assert (
        expiry_refusal(structure, now_utc_ns=edge + 1, terms=PLAN_TERMS)
        is OptionRefusal.EXPIRY_TOO_CLOSE
    )
    assert (
        expiry_refusal(structure, now_utc_ns=EXPIRY + 1, terms=PLAN_TERMS)
        is OptionRefusal.EXPIRY_TOO_CLOSE
    )


def test_a_structure_is_held_to_settlement_only_on_one_verified_price() -> None:
    single = Structure(kind=StructureKind.LONG_PUT, legs=(leg(L, P, 100),))
    spread = Structure(kind=StructureKind.PUT_CREDIT_SPREAD, legs=(leg(L, P, 90), leg(S, P, 100)))
    straddle = Structure(kind=StructureKind.LONG_STRADDLE, legs=(leg(L, P, 100), leg(L, C, 100)))
    early = EXPIRY - 7_200 * NS_PER_S
    assert hold_until_utc_ns(single, one_settlement_price=False, terms=PLAN_TERMS) == EXPIRY
    assert hold_until_utc_ns(spread, one_settlement_price=False, terms=PLAN_TERMS) == early
    assert hold_until_utc_ns(straddle, one_settlement_price=False, terms=PLAN_TERMS) == early
    assert hold_until_utc_ns(spread, one_settlement_price=True, terms=PLAN_TERMS) == EXPIRY


@pytest.mark.parametrize(
    ("x", "outcomes", "cash", "pnl"),
    [
        (100, ("EXPIRED", "EXPIRED", "EXPIRED", "EXPIRED"), 0, 4),
        (90, ("EXPIRED", "EXPIRED", "EXPIRED", "EXPIRED"), 0, 4),
        (85, ("EXPIRED", "ASSIGNED", "EXPIRED", "EXPIRED"), -5, -1),
        (70, ("EXERCISED", "ASSIGNED", "EXPIRED", "EXPIRED"), -10, -6),
        (125, ("EXPIRED", "EXPIRED", "ASSIGNED", "EXERCISED"), -10, -6),
        (0, ("EXERCISED", "ASSIGNED", "EXPIRED", "EXPIRED"), -10, -6),
    ],
)
def test_exercise_and_assignment_at_expiry(
    x: int, outcomes: tuple[str, ...], cash: int, pnl: int
) -> None:
    condor = Structure(
        kind=StructureKind.IRON_CONDOR,
        legs=(
            leg(L, P, 80, premium="1"),
            leg(S, P, 90, premium="3"),
            leg(S, C, 110, premium="3"),
            leg(L, C, 120, premium="1"),
        ),
    )
    settled = expiry_outcome(condor, Decimal(x))
    assert isinstance(settled, ExpiryOutcome)
    assert tuple(one.outcome for one in settled.legs) == tuple(LegOutcome(o) for o in outcomes)
    assert settled.cash == Decimal(cash) == payoff(condor, Decimal(x))
    assert settled.pnl == Decimal(pnl)
    assert settled.asset == "USDT"
    assert sum(one.cash for one in settled.legs) == settled.cash
    for one, kept in zip(settled.legs, condor.legs, strict=True):
        if one.outcome is LegOutcome.EXERCISED:
            assert one.cash > 0
            assert kept.side is L
        elif one.outcome is LegOutcome.ASSIGNED:
            assert one.cash < 0
            assert kept.side is S
        else:
            assert one.cash == 0


@pytest.mark.parametrize("seed", SEEDS)
def test_the_settlement_cash_is_the_payoff(seed: int) -> None:
    rng = rng_of(seed)
    legs = free_legs(rng)
    for x in (0, 60, 100, 133, 300):
        settled = expiry_outcome(legs, Decimal(x))
        assert Fraction(settled.cash) == oracle_payoff(legs, Fraction(x))
        assert Fraction(settled.pnl) == oracle_payoff(legs, Fraction(x)) - oracle_premium(legs)


# --- quotes, units, validation, freshness ---------------------------------------------------------


def test_the_greek_units_rows_are_all_unverified() -> None:
    """FV-L13: no venue row is trusted before FV12's fixtures verify it (U-FV-27)."""
    assert set(GREEK_UNITS) == set(GreekSource)
    assert all(not row.verified for row in GREEK_UNITS.values())
    assert "OKX_PA" not in {source.value for source in GreekSource}
    q = quote(contract(C, 100), units=GREEK_UNITS[GreekSource.BYBIT])
    assert greeks_refusals([q], now_utc_ns=NOW, use=GreekUse.ENTRY, terms=PLAN_TERMS) == (
        OptionRefusal.GREEK_UNITS_UNVERIFIED,
    )
    second = [quote(contract(C, 100)), q]
    assert greeks_refusals(second, now_utc_ns=NOW, use=GreekUse.ENTRY, terms=PLAN_TERMS) == (
        OptionRefusal.GREEK_UNITS_UNVERIFIED,
    )


@pytest.mark.parametrize("source", list(GreekSource))
def test_the_greek_kernels_refuse_an_unverified_units_row(source: GreekSource) -> None:
    """Assumed units never become a stress, delta or vega number (FV-L13): the kernels raise
    (FV10 maps it to RISK.CALC_FAILURE), here on the second quote of a spread."""
    legs = [leg(L, C, 100), leg(S, C, 110)]
    quotes = [quote(legs[0].contract), quote(legs[1].contract, units=GREEK_UNITS[source])]
    grid = StressGrid(index=Decimal(100), s_dn=Decimal("0.3"), s_up=Decimal("0.3"))
    kernels: tuple[Callable[[], Decimal], ...] = (
        lambda: greek_grid_loss(legs, quotes, grid),
        lambda: stress_loss(legs, quotes, grid, fees_of(2)),
        lambda: delta_equivalent(legs, quotes, Decimal(100)),
        lambda: net_vega(legs, quotes),
    )
    for call in kernels:
        with pytest.raises(ValueError, match="units row is not verified"):
            call()
    verified = [quote(legs[0].contract), quote(legs[1].contract)]
    assert net_vega(legs, verified) == Decimal(0)


@pytest.mark.parametrize(("use", "seconds"), [(GreekUse.ENTRY, 5), (GreekUse.STRESS, 30)])
def test_marks_iv_and_greeks_must_be_fresh(use: GreekUse, seconds: int) -> None:
    one = contract(C, 100)
    edge = NOW - seconds * NS_PER_S
    fresh = [quote(one, marks_utc_ns=edge, greeks_utc_ns=NOW)]
    assert greeks_refusals(fresh, now_utc_ns=NOW, use=use, terms=PLAN_TERMS) == ()
    for field in ("marks_utc_ns", "greeks_utc_ns"):
        old = [quote(one), quote(one, **{field: edge - 1})]
        assert greeks_refusals(old, now_utc_ns=NOW, use=use, terms=PLAN_TERMS) == (
            OptionRefusal.STALE_GREEKS,
        )
        future = [quote(one, **{field: NOW + 1})]
        assert greeks_refusals(future, now_utc_ns=NOW, use=use, terms=PLAN_TERMS) == (
            OptionRefusal.STALE_GREEKS,
        )
    both = [quote(one, units=dataclasses.replace(VERIFIED, verified=False), marks_utc_ns=0)]
    assert greeks_refusals(both, now_utc_ns=NOW, use=use, terms=PLAN_TERMS) == (
        OptionRefusal.GREEK_UNITS_UNVERIFIED,
        OptionRefusal.STALE_GREEKS,
    )


@pytest.mark.parametrize(
    ("of", "fields", "message"),
    [
        (contract(C, 100), {"delta": Decimal("1.01")}, "delta"),
        (contract(C, 100), {"delta": Decimal("-0.01")}, "delta"),
        (contract(P, 100), {"delta": Decimal("0.01")}, "delta"),
        (contract(P, 100), {"delta": Decimal("-1.01")}, "delta"),
        (contract(C, 100), {"gamma": Decimal("-0.001")}, "gamma and vega"),
        (contract(C, 100), {"vega": Decimal(-1)}, "gamma and vega"),
        (contract(C, 100), {"bid": Decimal(11)}, "bid is above the ask"),
        (contract(C, 100), {"bid_iv": Decimal("0.6")}, "bid IV is above"),
        (contract(C, 100), {"mark_iv": Decimal(0)}, "above zero"),
        (contract(C, 100), {"mark": Decimal(-1)}, "must not be negative"),
        (contract(C, 100), {"open_interest": Decimal(-1)}, "must not be negative"),
        (contract(C, 100), {"theta": Decimal("NaN")}, "finite Decimal"),
        (contract(C, 100), {"gamma": 0.001}, "finite Decimal"),
        (contract(C, 100), {"marks_utc_ns": True}, "integer"),
        (contract(C, 100), {"units": "BYBIT"}, "GreekUnits"),
    ],
)
def test_an_invalid_quote_is_refused_on_construction(
    of: OptionContract, fields: dict[str, Any], message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        quote(of, **fields)


def test_a_per_contract_delta_is_checked_in_the_normal_form() -> None:
    per_contract = dataclasses.replace(VERIFIED, per_contract=True)
    small = contract(C, 100, mult="0.01")
    assert quote(small, delta=Decimal("0.005"), units=per_contract).delta == Decimal("0.005")
    with pytest.raises(ValueError, match="delta"):
        quote(small, delta=Decimal("0.5"), units=per_contract)


def test_price_and_liquidity_rules() -> None:
    one = contract(C, 100)
    base = quote(one, mark=Decimal(100), bid=Decimal(98), ask=Decimal(102))
    buy: dict[str, Any] = {"side": Side.BUY, "qty": Decimal(1), "terms": PLAN_TERMS}
    sell: dict[str, Any] = {"side": Side.SELL, "qty": Decimal(1), "terms": PLAN_TERMS}
    assert quote_refusals(base, price=Decimal(102), **buy) == ()
    assert quote_refusals(base, price=Decimal("102.01"), **buy) == (
        OptionRefusal.PRICE_OUT_OF_BAND,
    )
    assert quote_refusals(base, price=Decimal(98), **sell) == ()
    assert quote_refusals(base, price=Decimal("97.99"), **sell) == (
        OptionRefusal.PRICE_OUT_OF_BAND,
    )
    wide = quote(one, mark=Decimal(100), bid=Decimal(90), ask=Decimal(110))
    assert quote_refusals(wide, price=Decimal(105), **buy) == (OptionRefusal.SPREAD_TOO_WIDE,)
    assert quote_refusals(wide, price=Decimal("105.01"), **buy)[0] is (
        OptionRefusal.PRICE_OUT_OF_BAND
    )
    assert quote_refusals(wide, price=Decimal(95), **sell) == (OptionRefusal.SPREAD_TOO_WIDE,)
    assert quote_refusals(wide, price=Decimal("94.99"), **sell)[0] is (
        OptionRefusal.PRICE_OUT_OF_BAND
    )
    edge = quote(one, mark=Decimal(100), bid=Decimal(95), ask=Decimal(105))
    assert quote_refusals(edge, price=Decimal(100), **buy) == ()
    past = quote(one, mark=Decimal(100), bid=Decimal("94.9"), ask=Decimal(105))
    assert quote_refusals(past, price=Decimal(100), **buy) == (OptionRefusal.SPREAD_TOO_WIDE,)
    none = quote(one, mark=Decimal(1), bid=Decimal(0), ask=Decimal(0))
    assert quote_refusals(none, price=Decimal(1), **sell) == (OptionRefusal.SPREAD_TOO_WIDE,)


def test_iv_spread_and_open_interest_rules() -> None:
    one = contract(C, 100)
    base = quote(one, bid_iv=Decimal("0.50"), ask_iv=Decimal("0.55"), open_interest=Decimal(1000))
    terms: dict[str, Any] = {"side": Side.BUY, "price": Decimal(10), "terms": PLAN_TERMS}
    assert quote_refusals(base, qty=Decimal(50), **terms) == ()
    assert quote_refusals(base, qty=Decimal("50.01"), **terms) == (
        OptionRefusal.OPEN_INTEREST_SHARE,
    )
    wide = quote(one, bid_iv=Decimal("0.50"), ask_iv=Decimal("0.5501"))
    assert quote_refusals(wide, qty=Decimal(1), **terms) == (OptionRefusal.IV_SPREAD_TOO_WIDE,)
    percent = dataclasses.replace(VERIFIED, iv_unit=Decimal("0.01"))
    in_points = quote(
        one, units=percent, mark_iv=Decimal(50), bid_iv=Decimal(50), ask_iv=Decimal(55)
    )
    assert quote_refusals(in_points, qty=Decimal(1), **terms) == ()
    with pytest.raises(ValueError, match="BUY or SELL"):
        quote_refusals(base, side=Side.UNKNOWN, price=Decimal(1), qty=Decimal(1), terms=PLAN_TERMS)


# --- stress, remaining loss, delta and vega -------------------------------------------------------

GOLDEN_GRID: Final = StressGrid(index=Decimal(60_000), s_dn=Decimal("0.2"), s_up=Decimal("0.2"))


def golden_call(**fields: Any) -> tuple[OptionLeg, OptionQuote]:
    one = leg(L, C, 60_000, premium="2500")
    return one, quote(
        one.contract,
        delta=Decimal("0.5"),
        gamma=Decimal("0.0001"),
        vega=Decimal(20),
        theta=Decimal(-30),
        mark_iv=Decimal("0.5"),
        **fields,
    )


def test_the_grid_golden() -> None:
    """Worst point dS = -6,000, dsigma = -0.15: -(-3,000 + 1,800 - 300 - 30) = 1,530."""
    assert GOLDEN_GRID.price_moves == (
        Decimal(-12_000),
        Decimal(-6_000),
        Decimal(0),
        Decimal(6_000),
        Decimal(12_000),
    )
    one, q = golden_call(mark=Decimal(2500), bid=Decimal(2490), ask=Decimal(2510))
    assert greek_grid_loss([one], [q], GOLDEN_GRID) == Decimal(1530)
    short = dataclasses.replace(one, side=S)
    assert greek_grid_loss([short], [q], GOLDEN_GRID) == Decimal(13_670)


def test_the_grid_is_capped_by_the_remaining_max_loss() -> None:
    """A long call cannot lose more than its mark value, whatever the Taylor grid says (M3-4)."""
    one, rich = golden_call(mark=Decimal(2500), bid=Decimal(2490), ask=Decimal(2510))
    _, cheap = golden_call(mark=Decimal(1000), bid=Decimal(990), ask=Decimal(1010))
    fees = (LegFees(open_fee=Decimal(0), close_fee=Decimal(3), settle_fee=Decimal(2)),)
    assert stress_loss([one], [rich], GOLDEN_GRID, fees) == Decimal(1535)
    assert remaining_max_loss([one], [cheap.mark]) == Decimal(1000)
    assert stress_loss([one], [cheap], GOLDEN_GRID, fees) == Decimal(1005)


def test_a_grid_where_every_point_gains_is_a_loss_of_zero() -> None:
    """A put credit spread whose only Greek is the short leg's theta -1 gains 1 at each of the 15
    points: the grid loss is 0 (never negative) and the stress loss is exactly the fees."""
    flat: dict[str, Any] = {"delta": Decimal(0), "gamma": Decimal(0), "vega": Decimal(0)}
    legs = [leg(L, P, 90), leg(S, P, 100)]
    quotes = [
        quote(legs[0].contract, theta=Decimal(0), **flat),
        quote(legs[1].contract, theta=Decimal(-1), **flat),
    ]
    grid = StressGrid(index=Decimal(100), s_dn=Decimal("0.3"), s_up=Decimal("0.3"))
    assert greek_grid_loss(legs, quotes, grid) == Decimal(0)
    fees = (
        LegFees(open_fee=Decimal(0), close_fee=Decimal(3), settle_fee=Decimal(2)),
        LegFees(open_fee=Decimal(0), close_fee=Decimal(1), settle_fee=Decimal(1)),
    )
    assert remaining_max_loss(legs, [q.mark for q in quotes]) == Decimal(10)
    assert stress_loss(legs, quotes, grid, fees) == Decimal(7)


@pytest.mark.parametrize(("sigma", "loss"), [("0.1", 10), ("0.4", 20)])
def test_the_up_iv_shock_has_a_floor_of_ten_points(sigma: str, loss: int) -> None:
    """A short call whose only Greek is vega 1 per IV point loses 100 x max(0.5 sigma, 0.10) at
    the up shock and gains at the down shock -0.3 sigma: the floor binds at sigma = 0.1."""
    short = leg(S, C, 100)
    q = quote(
        short.contract,
        delta=Decimal(0),
        gamma=Decimal(0),
        vega=Decimal(1),
        theta=Decimal(0),
        mark_iv=Decimal(sigma),
    )
    grid = StressGrid(index=Decimal(100), s_dn=Decimal("0.3"), s_up=Decimal("0.3"))
    assert greek_grid_loss([short], [q], grid) == Decimal(loss)


def test_the_grid_and_stress_of_a_usd_leg_go_through_conv() -> None:
    """The golden call settled in USD: 1,530 and 1,535 count x max(1, 1 / p) in the book."""
    one = leg(L, C, 60_000, premium="2500", settlement_asset="USD")
    q = quote(
        one.contract,
        delta=Decimal("0.5"),
        gamma=Decimal("0.0001"),
        vega=Decimal(20),
        theta=Decimal(-30),
        mark_iv=Decimal("0.5"),
        mark=Decimal(2500),
        bid=Decimal(2490),
        ask=Decimal(2510),
    )
    fees = (LegFees(open_fee=Decimal(0), close_fee=Decimal(3), settle_fee=Decimal(2)),)
    rate = Decimal("0.98")
    grid_loss = greek_grid_loss([one], [q], GOLDEN_GRID, usdt_usd=rate)
    assert Fraction(grid_loss) == ceil_quantum(Fraction(1530) / Fraction(rate))
    assert grid_loss == Decimal("1561.22448980")
    stressed = stress_loss([one], [q], GOLDEN_GRID, fees, usdt_usd=rate)
    assert Fraction(stressed) == ceil_quantum(Fraction(1535) / Fraction(rate))
    assert stressed == Decimal("1566.32653062")
    assert greek_grid_loss([one], [q], GOLDEN_GRID, usdt_usd=Decimal("1.02")) == Decimal(1530)
    with pytest.raises(ValueError, match="USDT price in USD"):
        greek_grid_loss([one], [q], GOLDEN_GRID)
    with pytest.raises(ValueError, match="USDT price in USD"):
        stress_loss([one], [q], GOLDEN_GRID, fees)


def test_the_normal_form_of_venue_units() -> None:
    """Per contract of 0.01 units, vega per 1.00 IV, theta per year, IV in points: 1,530."""
    venue = GreekUnits(
        per_contract=True,
        iv_unit=Decimal("0.01"),
        vega_iv_step=Decimal(1),
        theta_days=365,
        verified=True,
    )
    one = leg(L, C, 60_000, qty="100", mult="0.01", premium="2500")
    q = quote(
        one.contract,
        delta=Decimal("0.005"),
        gamma=Decimal("0.000001"),
        vega=Decimal(20),
        theta=Decimal("-109.5"),
        mark_iv=Decimal(50),
        bid_iv=Decimal(49),
        ask_iv=Decimal(51),
        units=venue,
    )
    assert greek_grid_loss([one], [q], GOLDEN_GRID) == Decimal(1530)
    assert delta_equivalent([one], [q], Decimal(60_000)) == Decimal(30_000)
    assert net_vega([one], [q]) == Decimal(20)


@pytest.mark.parametrize("seed", SEEDS)
def test_grid_loss_matches_the_oracle_and_stress_is_the_capped_minimum(seed: int) -> None:
    rng = rng_of(seed)
    for kind in StructureKind:
        legs = kind_legs(kind, rng)
        quotes = []
        greeks = []
        for one in legs:
            delta = Fraction(rng.randint(0, 100), 100) * (1 if one.kind is C else -1)
            gamma = Fraction(rng.randint(0, 50), 10_000)
            vega = Fraction(rng.randint(0, 40), 10)
            theta = Fraction(rng.randint(-50, 10), 10)
            sigma = Fraction(rng.randint(10, 150), 100)
            mark = Fraction(rng.randint(0, 400), 20)
            quotes.append(
                quote(
                    one.contract,
                    delta=Decimal(delta.numerator) / delta.denominator,
                    gamma=Decimal(gamma.numerator) / gamma.denominator,
                    vega=Decimal(vega.numerator) / vega.denominator,
                    theta=Decimal(theta.numerator) / theta.denominator,
                    mark_iv=Decimal(sigma.numerator) / sigma.denominator,
                    mark=Decimal(mark.numerator) / mark.denominator,
                    bid=Decimal(0),
                    ask=Decimal(100),
                    bid_iv=Decimal(0),
                    ask_iv=Decimal(2),
                )
            )
            greeks.append((delta, gamma, vega, theta, sigma))
        grid = StressGrid(index=Decimal(100), s_dn=Decimal("0.3"), s_up=Decimal("0.4"))
        expected = oracle_grid(legs, greeks, (Fraction(100), Fraction(3, 10), Fraction(4, 10)))
        assert Fraction(greek_grid_loss(legs, quotes, grid)) == ceil_quantum(expected)
        marks = [q.mark for q in quotes]
        lowest = min(oracle_payoff(legs, Fraction(x, 2)) for x in range(901))
        held = sum(
            (eps(o) * units(o) * Fraction(q.mark) for o, q in zip(legs, quotes, strict=True)),
            Fraction(0),
        )
        remaining = max(held - lowest, Fraction(0))
        assert Fraction(remaining_max_loss(legs, marks)) == remaining
        fees = fees_of(len(legs), "0.01")
        paid = Fraction(3 * len(legs), 100)
        stressed = Fraction(stress_loss(legs, quotes, grid, fees))
        assert stressed == ceil_quantum(min(expected, remaining) + paid)
        assert stressed <= ceil_quantum(remaining + paid)


def test_remaining_max_loss_goldens() -> None:
    assert remaining_max_loss([leg(L, C, 100, qty="2")], [Decimal(7)]) == Decimal(14)
    credit = [leg(S, C, 100), leg(L, C, 110)]
    assert remaining_max_loss(credit, [Decimal(6), Decimal(2)]) == Decimal(6)
    assert remaining_max_loss(credit, [Decimal(15), Decimal(2)]) == Decimal(0)
    with pytest.raises(ValueError, match="one Decimal per leg"):
        remaining_max_loss(credit, [Decimal(1)])


def test_delta_equivalent_and_net_vega() -> None:
    call, q = golden_call(mark=Decimal(2500), bid=Decimal(2490), ask=Decimal(2510))
    assert delta_equivalent([call], [q], Decimal(60_000)) == Decimal(30_000)
    short = dataclasses.replace(call, side=S)
    assert delta_equivalent([short], [q], Decimal(60_000)) == Decimal(-30_000)
    assert net_vega([call, short], [q, q]) == Decimal(0)
    third = dataclasses.replace(VERIFIED, vega_iv_step=Decimal("0.03"))
    odd = quote(call.contract, vega=Decimal(1), units=third)
    assert net_vega([call], [odd]) == Decimal("0.33333334")
    assert net_vega([short], [odd]) == Decimal("-0.33333334")
    put = leg(L, P, 100)
    fine_put = quote(put.contract, delta=Decimal("-0.123456789"))
    fine_call = quote(call.contract, delta=Decimal("0.123456789"))
    assert delta_equivalent([put], [fine_put], Decimal(1)) == Decimal("-0.12345679")
    assert delta_equivalent([call], [fine_call], Decimal(1)) == Decimal("0.12345679")
    assert delta_equivalent([short], [fine_call], Decimal(1)) == Decimal("-0.12345679")
    wrong = quote(contract(C, 110), vega=Decimal(1))
    with pytest.raises(ValueError, match="its leg's contract"):
        net_vega([call], [wrong])
    eth = leg(L, C, 100, underlying="ETHUSD")
    with pytest.raises(ValueError, match="one underlying and settlement asset"):
        net_vega([call, eth], [q, quote(eth.contract)])


# --- terms, types and the module's own rules ------------------------------------------------------


def test_plan_terms_are_the_7_9_defaults() -> None:
    plan = OptionTerms(
        short_uncovered_allowed=False,
        coin_settled_allowed=False,
        min_time_to_expiry_s=86_400,
        close_before_s=7_200,
        price_cap=Decimal("0.05"),
        max_rel_spread=Decimal("0.10"),
        max_iv_spread=Decimal("0.05"),
        max_oi_share=Decimal("0.05"),
        greeks_max_age_entry_s=5,
        greeks_max_age_stress_s=30,
    )
    assert plan == PLAN_TERMS
    for field, value in (
        ("price_cap", Decimal(1)),
        ("max_oi_share", Decimal("1.5")),
        ("max_rel_spread", Decimal(0)),
        ("short_uncovered_allowed", 0),
        ("greeks_max_age_entry_s", 0),
    ):
        changed: dict[str, Any] = {field: value}
        with pytest.raises(ValueError, match=field.split("_")[0]):
            dataclasses.replace(PLAN_TERMS, **changed)


TEXT: Any = "CALL"
"""A plain string where an enum member belongs (typed Any so the call type-checks)."""
NOTHING: Any = None
AS_LIST: Any = [leg(L, C, 100)]
ONE_CALL: Final = Structure(kind=StructureKind.LONG_CALL, legs=(leg(L, C, 100),))
ONE_SPREAD: Final = Structure(
    kind=StructureKind.CALL_DEBIT_SPREAD, legs=(leg(L, C, 100), leg(S, C, 110))
)


@pytest.mark.parametrize(
    ("build", "message"),
    [
        (lambda: contract(C, 100, expiry_utc_ns=True), "integer"),
        (lambda: contract(C, 0), "above zero"),
        (lambda: contract(C, 100, mult="-1"), "above zero"),
        (lambda: contract(C, 100, underlying=""), "non-empty name"),
        (lambda: contract(TEXT, 100), "OptionKind"),
        (lambda: leg(PositionDirection.FLAT, C, 100), "LONG or SHORT"),
        (lambda: leg(L, C, 100, qty="0"), "above zero"),
        (lambda: leg(L, C, 100, premium="-1"), "must not be negative"),
        (lambda: OptionLeg(contract=TEXT, side=L, qty=Decimal(1), premium=Decimal(0)), "contract"),
        (lambda: Structure(kind=StructureKind.LONG_CALL, legs=AS_LIST), "tuple"),
        (lambda: max_loss([]), "non-empty"),
        (lambda: payoff([leg(L, C, 100)], Decimal(-1)), "must not be negative"),
        (lambda: StressGrid(index=Decimal(1), s_dn=Decimal("1.1"), s_up=Decimal(1)), "down move"),
        (lambda: admissible(TEXT, [leg(L, C, 100)], PLAN_TERMS), "StructureKind"),
        (lambda: admissible(StructureKind.LONG_CALL, [leg(L, C, 100)], NOTHING), "OptionTerms"),
        (lambda: structure_risk(ONE_CALL, []), "one per leg"),
        (lambda: trade_fee(TEXT, fee_rate=Decimal(0), index=Decimal(1)), "OptionLeg"),
        (
            lambda: greeks_refusals([], now_utc_ns=NOW, use=GreekUse.ENTRY, terms=PLAN_TERMS),
            "non-empty",
        ),
        (lambda: expiry_refusal(ONE_CALL, now_utc_ns=-1, terms=PLAN_TERMS), "integer"),
        (
            lambda: hold_until_utc_ns(ONE_CALL, one_settlement_price=NOTHING, terms=PLAN_TERMS),
            "bool",
        ),
        (
            lambda: LegFees(open_fee=Decimal("-0.01"), close_fee=Decimal(0), settle_fee=Decimal(0)),
            "open_fee must not be negative",
        ),
        (
            lambda: StressGrid(index=Decimal(1), s_dn=Decimal("0.1"), s_up=Decimal("-0.1")),
            "up move must be above zero",
        ),
        (
            lambda: StressGrid(index=Decimal(1), s_dn=Decimal(0), s_up=Decimal("0.1")),
            "down move must be above zero",
        ),
        (lambda: dataclasses.replace(VERIFIED, iv_unit=Decimal(0)), "iv_unit must be above"),
        (
            lambda: dataclasses.replace(VERIFIED, vega_iv_step=Decimal(0)),
            "vega_iv_step must be above",
        ),
        (lambda: dataclasses.replace(VERIFIED, theta_days=0), "theta_days is an integer"),
        (
            lambda: dataclasses.replace(PLAN_TERMS, max_iv_spread=Decimal(0)),
            "max_iv_spread must be above",
        ),
        (
            lambda: remaining_max_loss([leg(L, C, 100)], [Decimal(-1)]),
            "mark must not be negative",
        ),
        (
            lambda: short_leg_caps(ONE_SPREAD, [Decimal(1), Decimal(-1)]),
            "filled quantity must not be negative",
        ),
    ],
)
def test_wrong_inputs_raise(build: Any, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        build()


_ALLOWED_IMPORTS: Final = frozenset(
    {
        "itertools",
        "math",
        "collections.abc",
        "dataclasses",
        "decimal",
        "enum",
        "fractions",
        "types",
        "typing",
        "trader_domain.clock",
        "trader_domain.exchange_models",
        "trader_domain.risk_money",
    }
)


def test_the_module_prices_nothing_and_imports_only_l0() -> None:
    """No pricer (C-FV8, FV3 Must NOT): math gives ceil only; imports are the standard library
    and trader_domain (AR-D-01)."""
    tree = ast.parse(Path(risk_options.__file__).read_text(encoding="utf-8"))
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom):
            imported.add(node.module or "")
    assert imported <= _ALLOWED_IMPORTS
    math_uses = {
        node.attr
        for node in ast.walk(tree)
        if isinstance(node, ast.Attribute)
        and isinstance(node.value, ast.Name)
        and node.value.id == "math"
    }
    assert math_uses == {"ceil"}
    names = {node.id.lower() for node in ast.walk(tree) if isinstance(node, ast.Name)} | {
        node.attr.lower() for node in ast.walk(tree) if isinstance(node, ast.Attribute)
    }
    assert not names & {"exp", "log", "log1p", "sqrt", "pow", "erf", "erfc", "cdf", "pdf", "norm"}
    assert not any("scholes" in name or "black" in name for name in names)
