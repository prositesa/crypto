"""The DIFFERENTIAL test of SI6 against P4's fence (trader_domain.risk_ceilings, P4 R9).

Owner document: .cache/si-design/PLAN.md task SI6 (tests: "the DIFFERENTIAL test against P4's
fence (P4 R9 exists by then): the guard may only be stricter where 4.5 says so; G9g is MIRRORED
(6.A section 3), not a place where the guard may be stricter; G12 is not mirrored in decide() and
is checked against core's capped price separately") and 4.5 (P4's fence applies a 2% margin on the
guard's figures, so with that margin at 0 the two compute the same numbers).

Each rule is run on a grid by both sides with the margin at 0: equal numbers where the rule is
mirrored (W of G6, G6F's payment, G7's bound, G9g's exposure), and the same verdict for G4's form
(the guard never refuses a form the fence admits, and refuses every one the fence refuses).
"""

import math
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from itertools import product

import pytest

from tests.safebox import guard_support as gs
from trader_domain.exchange_models import MarginType, PositionDirection
from trader_domain.risk_ceilings import (
    FenceFormCase,
    FenceFundingCase,
    FenceGapCase,
    FenceLeg,
    FenceLeverageCase,
    FenceRiskCase,
    fence_form,
    fence_funding,
    fence_gap,
    fence_leverage,
    fence_risk,
)
from trader_domain.risk_intent import OrderKind
from trader_safebox.codes import GuardCode
from trader_safebox.guard.accounting import (
    GapPending,
    Leg,
    adverse_rate_exact,
    gap_terms,
    leverage_bound,
    w_exact_legs,
)
from trader_safebox.guard.money import Side
from trader_safebox.guard.rules import OrderType
from trader_safebox.wire import Venue

D = Decimal
QUANTUM = Fraction(D("0.00000001"))
FEE, SLIP = D("0.0005"), D("0.002")


def money_up(value: Fraction) -> Decimal:
    """The fence's money grid (8 places, toward +infinity)."""
    units = math.ceil(value / QUANTUM)
    return D(units) * D("0.00000001")


def _direction(side: Side) -> PositionDirection:
    return PositionDirection.LONG if side is Side.LONG else PositionDirection.SHORT


# --- G6: W of a position (linear, inverse, an ADD) ------------------------------------------------

W_CASES = [
    (Side.LONG, (("100", "0.5"),), "99", None),
    (Side.SHORT, (("100", "0.5"),), "101.3", None),
    (Side.LONG, (("100", "0.5"), ("102", "0.25")), "98.7", None),
    (Side.SHORT, (("61000", "3"),), "61500", "100"),  # inverse: 3 contracts of 100 USD
    (Side.LONG, (("61000", "2"), ("60500", "1")), "60000", "100"),
]


@pytest.mark.parametrize(("side", "legs", "stop", "contract"), W_CASES)
def test_w_of_g6_is_the_fences_loss_with_its_margin_at_zero(
    side: Side, legs: tuple[tuple[str, str], ...], stop: str, contract: str | None
) -> None:
    size = None if contract is None else D(contract)
    guard = w_exact_legs(
        tuple(Leg(price=D(p), size=D(q), contract_size=size) for p, q in legs),
        stop=D(stop),
        f_v=FEE,
        a=SLIP,
    )
    fence = fence_risk(
        FenceRiskCase(
            legs=tuple(
                FenceLeg(
                    side=_direction(side),
                    entry_price=D(p),
                    quantity=D(q),
                    contract_size=size,
                )
                for p, q in legs
            ),
            declared_stop=D(stop),
            fee_rate=FEE,
            slippage_allowance=SLIP,
            equity_guard_usd=D(1000),
            ceiling_fraction=D("0.01"),
            guard_step_fraction=D("0.01"),
            canary_cap_fraction=None,
            fence_margin=D(0),
            reserved_risk_usd=D(0),
            next_funding_usd=D(0),
        )
    )
    assert fence.loss_usd == money_up(guard)


# --- G6F: the next funding payment (side applied to each rate before max, QR2-01) ----------------


@pytest.mark.parametrize(
    ("side", "predicted", "last"),
    list(product((Side.LONG, Side.SHORT), ("0.0001", "-0.01", "0"), ("-0.001", "0.0003", "0"))),
)
def test_g6f_payment_and_adverse_rate_match_the_fence(
    side: Side, predicted: str, last: str
) -> None:
    notional = D("1234.5")
    rate = adverse_rate_exact(side, D(predicted), D(last))
    fence = fence_funding(
        FenceFundingCase(
            side=_direction(side),
            notional_usd=notional,
            predicted_rate=D(predicted),
            last_rate=D(last),
            core_funding_usd=D(0),
        )
    )
    assert Fraction(fence.adverse_rate) == rate
    assert fence.next_payment_usd == money_up(Fraction(notional) * rate)


# --- G7: the one leverage line, B beyond the stop -----------------------------------------------


@pytest.mark.parametrize(
    ("entry", "stop", "buffer", "m_eff", "cap"),
    [
        ("100", "98", 3, "0.005", 50),
        ("100", "99.5", 3, "0.006", 50),
        ("100", "101", 2, "0.01", 20),
        ("61000", "60000", 3, "0.005", 50),
        ("100", "75", 3, "0.005", 50),  # (B + 1) d >= 1: no leverage at all
    ],
)
def test_g7_bound_is_the_fences_bound(
    entry: str, stop: str, buffer: int, m_eff: str, cap: int
) -> None:
    d = abs(D(entry) - D(stop)) / D(entry)
    guard = leverage_bound(d, D(m_eff), buffer_mult=buffer, cap=cap)
    for target in (1, 5, 11, 20, 50):
        fence = fence_leverage(
            FenceLeverageCase(
                entry_price=D(entry),
                declared_stop=D(stop),
                buffer_beyond_stop=D(buffer),
                m_eff=D(m_eff),
                guard_l_max=50,
                ceiling_l_max=cap,
                target_leverage=target,
            )
        )
        assert fence.max_leverage == guard
        assert fence.allowed == (target <= guard)  # never admits what the guard refuses


# --- G9g: MIRRORED, never a place where the guard may be stricter ---------------------------------


@pytest.mark.parametrize(
    ("notional", "leverage", "headroom"),
    [("500", 10, "56"), ("500", 10, "50.49"), ("1234.56", 7, "200"), ("50", 1, "50.05")],
)
def test_g9g_exposure_and_verdict_are_mirrored(notional: str, leverage: int, headroom: str) -> None:
    guard_exposure = gap_terms(
        held=(), pending=(GapPending(notional_usd=D(notional), leverage=leverage, f_v=FEE),)
    )
    fence = fence_gap(
        FenceGapCase(
            notional_usd=D(notional),
            target_leverage=leverage,
            fee_rate=FEE,
            headroom_gap_usd=D(headroom),
            fence_margin=D(0),
            reserved_gap_usd=D(0),
            gap_budget_on=True,
        )
    )
    exact = Fraction(D(notional)) / leverage + 2 * Fraction(FEE) * Fraction(D(notional))
    assert fence.exposure_usd == money_up(exact)
    assert Fraction(guard_exposure) >= exact > Fraction(guard_exposure) - QUANTUM
    assert fence.allowed == (Fraction(guard_exposure) <= Fraction(D(headroom)))


# --- G4: the form, through the guard's own rules.check ------------------------------------------

FORM_CASES = [
    # side, entry, stop, mark, LIMIT?
    (Side.LONG, "100", "99", "100", True),
    (Side.LONG, "100", "101", "100", True),  # stop on the wrong side of the entry
    (Side.LONG, "100", "99", "98.5", True),  # the mark already through the stop
    (Side.LONG, "100", "99", "100", False),  # MARKET entry
    (Side.SHORT, "100", "101", "100", True),
    (Side.SHORT, "100", "99.5", "100", True),
    (Side.SHORT, "100", "101", "101.5", True),
]
FORM_CODES = frozenset(
    {GuardCode.FORM, GuardCode.STOP_SIDE, GuardCode.STOP_SIDE_MARK, GuardCode.STOP_SIDE_RACE}
)


@pytest.mark.parametrize(("side", "entry", "stop", "mark", "limit"), FORM_CASES)
def test_g4_the_guard_refuses_exactly_the_forms_the_fence_refuses(
    side: Side, entry: str, stop: str, mark: str, limit: bool
) -> None:
    fence = fence_form(
        FenceFormCase(
            side=_direction(side),
            entry_price=D(entry),
            declared_stop=D(stop),
            mark_price=D(mark),
            order_kind=OrderKind.LIMIT if limit else OrderKind.MARKET,
            margin_type=MarginType.ISOLATED,
            attached_stop=None,
        )
    )
    request = replace(
        gs.entry(price=entry, size="0.01", side=side),
        order_type=OrderType.LIMIT if limit else OrderType.MARKET,
    )
    view = gs.view(gs.venue(Venue.BINANCE, mark=mark))
    decision = gs.run(request, view, env=gs.envelope(stop=stop))
    refused_form = decision.code in FORM_CODES
    assert refused_form == (not fence.allowed), (fence.failures, decision.code)


def test_g12_is_not_part_of_the_mirror() -> None:
    """G12's band is judged against core's capped price separately (6.A section 3): the fence
    has no band function, so a band refusal is never compared here."""
    import trader_domain.risk_ceilings as fence  # noqa: PLC0415

    assert not any(name.startswith("fence_band") for name in dir(fence))
