"""OP15 PM-1 bound to Phase 4's liquidation function, and the recompute after funding (M10-43).

The standard trade is the long of ``support`` (entry 100.00, stop 98.00, 10 units, tick 0.01) on
a SYNTHETIC USD-M table (tier 1: notional below 50 000, maintenance rate 1 %, cum 0; tier 2: to
250 000, 2 %, cum 500) with Phase 4's B = 3, so PM-1's buffer is ``3 x 2.00 = 6.00``. Expected
prices are written out by hand from Binance's isolated USD-M formula and checked against
``_liquidation_oracle`` here (plain rationals in the formula's documented form, rounded by
``divmod``; plan law L10) and the restore levels against ``oracle.restore``:

* long, wallet 100: ``(1000 - 100) / 9.9 = 90.909...`` -> 90.91; the stop is 7.09 beyond it;
* long, wallet 89.2: exactly 92.00, the stop exactly 6.00 beyond it (the boundary);
* long, wallet 89 (a funding payment of 11): ``911 / 9.9 = 92.0202...`` -> 92.03, 5.97 beyond;
* short (stop 102.00), wallet 100: ``1100 / 10.1 = 108.9108...`` -> 108.91; wallet 90.8: exactly
  108.00; wallet 90 (a payment of 10): ``1090 / 10.1 = 107.9207...`` -> 107.92.

Mutations killed here: M10-43 (no liquidation recompute after funding: the stale variant of
``test_m10_43_...`` turns its check RED), a second buffer law (``test_the_buffer_is_phase_4s...``
compares PM-1 with ``risk_cash.margin_buffer_ok`` and a variant without B disagrees), a second
price formula (the spy test: the facts carry what Phase 4's function returned, nothing else).
"""

from collections.abc import Callable
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from typing import Any

import pytest

from tests.unit.position import oracle
from tests.unit.position.support import (
    ENTRY,
    QUANTITY,
    STOP,
    TICK,
    make_facts,
    make_filters,
    make_profile,
    make_short,
    make_state,
)
from trader_domain import manage_liquidation
from trader_domain.contract_family import ContractVenue
from trader_domain.exchange_models import PositionDirection
from trader_domain.manage_eval import decide_manage, stop_beyond_liquidation
from trader_domain.manage_liquidation import (
    FundingRecompute,
    LiquidationReading,
    MarginInputs,
    after_funding,
    liquidation_after_funding,
    liquidation_buffer,
    liquidation_reading,
    with_liquidation,
)
from trader_domain.manage_vocab import (
    ExitProfile,
    HoldNote,
    LiquidationFacts,
    ManageAction,
    ManageDecision,
    ManageFacts,
    ManageReason,
)
from trader_domain.risk_cash import margin_buffer_ok
from trader_domain.risk_inputs import BracketBasis, BracketSource, BracketTable, BracketTier
from trader_domain.risk_money import LiquidationEstimate, LiquidationStatus
from trader_domain.venues import MarginModel

D = Decimal
LONG = PositionDirection.LONG
SHORT = PositionDirection.SHORT
SHORT_STOP = D("102.00")
B = D(3)
BUFFER = D("6.00")
MMR_1 = D("0.01")


def _tier(floor: str, cap: str, rate: str, cum: str, leverage: int) -> BracketTier:
    return BracketTier(
        floor=D(floor), cap=D(cap), maint_margin_ratio=D(rate), cum=D(cum), max_leverage=leverage
    )


TABLE = BracketTable(
    symbol="BTCUSDT",
    venue=ContractVenue.USD_M,
    source=BracketSource.SYNTHETIC_PAPER,
    basis=BracketBasis.NOTIONAL,
    tiers=(_tier("0", "50000", "0.01", "0", 20), _tier("50000", "250000", "0.02", "500", 10)),
    as_of_utc_ns=None,
)


def _inputs(side: PositionDirection = LONG, wallet: str = "100", **changes: Any) -> MarginInputs:
    base = MarginInputs(
        table=TABLE,
        model=MarginModel.BINANCE_USDM,
        side=side,
        quantity=QUANTITY,
        entry_price=ENTRY,
        isolated_wallet=D(wallet),
        contract_size=None,
        contract_value=None,
        tick=TICK,
        venue_terms=None,
        entry_stop=STOP if side is LONG else SHORT_STOP,
        buffer_ratio=B,
    )
    return replace(base, **changes)


def _liquidation_oracle(
    side: PositionDirection, wallet: str, *, quantity: str, rate: str, cum: str, tick: Decimal
) -> Decimal:
    """Binance's isolated USD-M price in its documented form, ``(WB + cum - side Q EP) / (Q MMR -
    side Q)``, in plain rationals, then the neighbouring tick toward the entry by ``divmod``."""
    sign = 1 if side is LONG else -1
    size = Fraction(D(quantity))
    exact = (Fraction(D(wallet)) + Fraction(D(cum)) - sign * size * Fraction(ENTRY)) / (
        size * Fraction(D(rate)) - sign * size
    )
    whole, rest = divmod(exact, Fraction(tick))
    ticks = whole + 1 if rest and side is LONG else whole
    return D(ticks) * tick


def _decide(
    profile: ExitProfile, facts: ManageFacts, reading: LiquidationReading
) -> ManageDecision:
    return decide_manage(
        profile, make_state(profile), with_liquidation(facts, reading), make_filters()
    )


def _only(decision: ManageDecision) -> tuple[ManageAction, ManageReason, Decimal | None]:
    assert len(decision.steps) == 1, decision.steps
    step = decision.steps[0]
    return step.action, step.reason, step.stop if step.stop is not None else step.quantity


def _profile(side: PositionDirection) -> ExitProfile:
    return make_profile() if side is LONG else make_short()


# --- the price is Phase 4's, the buffer is B stop distances ------------------------------------


@pytest.mark.parametrize(
    ("side", "wallet", "price"),
    [
        (LONG, "100", "90.91"),
        (LONG, "89.2", "92.00"),
        (LONG, "89", "92.03"),
        (SHORT, "100", "108.91"),
        (SHORT, "90.8", "108.00"),
        (SHORT, "90", "107.92"),
    ],
)
def test_the_facts_carry_phase_4s_price_and_b_stop_distances(
    side: PositionDirection, wallet: str, price: str
) -> None:
    reading = liquidation_reading(_inputs(side, wallet))
    assert reading.estimate.status is LiquidationStatus.PRICE
    assert reading.estimate.tier_index == 0
    assert reading.facts == LiquidationFacts(price=D(price), buffer=BUFFER)
    assert D(price) == _liquidation_oracle(
        side, wallet, quantity="10", rate="0.01", cum="0", tick=TICK
    )
    assert not reading.immediate


def test_a_larger_position_is_priced_on_its_own_tier() -> None:
    """600 units are a notional of 60 000 (tier 2: 2 %, cum 500): ``(60000 - 6000 - 500) / 588 =
    90.986...`` -> 90.99, a price Phase 4's tier search finds and nothing here could."""
    reading = liquidation_reading(_inputs(wallet="6000", quantity=D("600.000")))
    assert reading.estimate.tier_index == 1
    assert reading.facts == LiquidationFacts(price=D("90.99"), buffer=BUFFER)
    assert D("90.99") == _liquidation_oracle(
        LONG, "6000", quantity="600", rate="0.02", cum="500", tick=TICK
    )


def test_the_facts_are_exactly_what_the_injected_function_returns(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """No second product formula: with Phase 4's function replaced by a recorder, the facts carry
    the recorder's price (one no formula of this trade gives) and the call is ISOLATED."""
    calls: list[tuple[BracketTable, dict[str, Any]]] = []
    answer = LiquidationEstimate(
        status=LiquidationStatus.PRICE, price=D("77.77"), tier_index=0, iterations=1
    )

    def recorder(table: BracketTable, **arguments: Any) -> LiquidationEstimate:
        calls.append((table, arguments))
        return answer

    monkeypatch.setattr(manage_liquidation, "liquidation_price", recorder)
    inputs = _inputs()
    reading = liquidation_reading(inputs)
    assert reading.estimate is answer
    assert reading.facts == LiquidationFacts(price=D("77.77"), buffer=BUFFER)
    assert calls == [
        (
            TABLE,
            {
                "model": MarginModel.BINANCE_USDM,
                "side": LONG,
                "quantity": QUANTITY,
                "entry_price": ENTRY,
                "wallet": D("100"),
                "contract_size": None,
                "contract_value": None,
                "tick": TICK,
                "cross": None,
                "venue_terms": None,
            },
        )
    ]


def _buffer_law(*, side: PositionDirection, stop: Decimal) -> Decimal:
    return liquidation_buffer(side=side, entry_price=ENTRY, entry_stop=stop, buffer_ratio=B)


def _buffer_without_b(*, side: PositionDirection, stop: Decimal) -> Decimal:
    return ENTRY - stop if side is LONG else stop - ENTRY


def _disagreements(
    buffer_of: Callable[..., Decimal],
) -> list[tuple[PositionDirection, Decimal, Decimal]]:
    """Where PM-1 with ``buffer_of`` and Phase 4's ``margin_buffer_ok`` (B = 3, at the entry
    price) differ, over liquidation prices one tick apart around the boundary, two stops a side."""
    found = []
    for side, stops, centre in (
        (LONG, (D("98.00"), D("99.50")), (D("92.00"), D("98.00"))),
        (SHORT, (D("102.00"), D("100.50")), (D("108.00"), D("102.00"))),
    ):
        for stop, middle in zip(stops, centre, strict=True):
            for offset in range(-30, 31):
                price = middle + offset * TICK
                ours = stop_beyond_liquidation(side, stop, price, buffer_of(side=side, stop=stop))
                phase_4 = margin_buffer_ok(
                    side=side, price=ENTRY, stop=stop, liquidation_price=price, buffer=B
                )
                if ours != (phase_4 is None):
                    found.append((side, stop, price))
    return found


def test_the_buffer_is_phase_4s_law_at_the_entry_price() -> None:
    """PM-1 with ``B x d_stop`` decides as ``margin_buffer_ok`` does at every price of the grid,
    the exact boundary included; a buffer of one stop distance (B dropped) does not."""
    assert _buffer_law(side=LONG, stop=STOP) == BUFFER
    assert _buffer_law(side=SHORT, stop=SHORT_STOP) == BUFFER
    assert _buffer_law(side=LONG, stop=D("99.50")) == D("1.50")
    assert _disagreements(_buffer_law) == []
    wrong = _disagreements(_buffer_without_b)
    assert (LONG, D("98.00"), D("92.01")) in wrong
    assert (SHORT, D("102.00"), D("107.99")) in wrong


# --- PM-1 on the bound facts: the exact boundary -----------------------------------------------


@pytest.mark.parametrize(
    ("side", "at", "inside", "price", "restored"),
    [
        (LONG, "89.2", "89.19", "92.01", "98.01"),
        (SHORT, "90.8", "90.79", "107.99", "101.99"),
    ],
)
def test_the_stop_exactly_at_the_buffer_holds_and_one_tick_inside_is_restored(
    side: PositionDirection, at: str, inside: str, price: str, restored: str
) -> None:
    profile = _profile(side)
    on_boundary = _decide(profile, make_facts(), liquidation_reading(_inputs(side, at)))
    assert on_boundary.is_hold
    assert HoldNote.LIQUIDATION_UNKNOWN not in on_boundary.notes
    reading = liquidation_reading(_inputs(side, inside))
    assert reading.facts == LiquidationFacts(price=D(price), buffer=BUFFER)
    assert _only(_decide(profile, make_facts(), reading)) == (
        ManageAction.TIGHTEN_STOP,
        ManageReason.LIQUIDATION_BUFFER,
        D(restored),
    )
    assert Fraction(D(restored)) == oracle.restore(
        Fraction(D(price)), Fraction(BUFFER), Fraction(TICK), long=side is LONG
    )


# --- an estimate without a price is never a price ----------------------------------------------


@pytest.mark.parametrize(
    ("status", "inputs"),
    [
        # 600 units are 60 000, at the cap of a one-tier table: no tier
        (
            LiquidationStatus.CALC_FAILURE,
            _inputs(
                quantity=D("600.000"),
                wallet="6000",
                table=TABLE.model_copy(update={"tiers": TABLE.tiers[:1]}),
            ),
        ),
        # a wallet of the whole notional: a 1x long is never liquidated
        (LiquidationStatus.NONE, _inputs(wallet="1000")),
        # a short whose wallet has lost the whole notional: under maintenance at every price
        (LiquidationStatus.IMMEDIATE, _inputs(SHORT, "-1000")),
    ],
)
def test_an_estimate_without_a_price_gives_no_facts(
    status: LiquidationStatus, inputs: MarginInputs
) -> None:
    reading = liquidation_reading(inputs)
    assert reading.estimate.status is status
    assert reading.estimate.price is None
    assert reading.facts is None
    assert reading.immediate is (status is LiquidationStatus.IMMEDIATE)
    stale = make_facts(liquidation=LiquidationFacts(price=D("90.91"), buffer=BUFFER))
    assert with_liquidation(stale, reading).liquidation is None
    decision = _decide(_profile(inputs.side), stale, reading)
    assert decision.is_hold
    assert decision.notes == (HoldNote.LIQUIDATION_UNKNOWN,)


def test_a_reading_is_refused_when_its_facts_and_estimate_disagree() -> None:
    priced = liquidation_reading(_inputs())
    failed = liquidation_reading(_inputs(wallet="1000"))
    assert priced.facts is not None
    with pytest.raises(ValueError, match="exactly for the PRICE status"):
        LiquidationReading(estimate=failed.estimate, facts=priced.facts)
    with pytest.raises(ValueError, match="exactly for the PRICE status"):
        LiquidationReading(estimate=priced.estimate, facts=None)
    with pytest.raises(ValueError, match="carry the estimate's price"):
        LiquidationReading(estimate=priced.estimate, facts=replace(priced.facts, price=D("90.92")))


# --- the recompute after funding (M10-43) ------------------------------------------------------

Recompute = Callable[..., FundingRecompute]


def _stale_after_funding(inputs: MarginInputs, *, wallet_delta: Decimal) -> FundingRecompute:
    """The M10-43 mutant: the wallet is settled but the reading of before the settlement stays."""
    return FundingRecompute(
        inputs=after_funding(inputs, wallet_delta=wallet_delta),
        reading=liquidation_reading(inputs),
    )


def _funding_moves_the_stop(
    recompute: Recompute,
    side: PositionDirection,
    *,
    paid: str,
    price: str,
    mark: str,
    expected: tuple[ManageAction, Decimal],
) -> None:
    """Before the payment PM-1 holds; after it the liquidation price ``price`` is inside the
    buffer and the decision at ``mark`` is ``expected``."""
    profile = _profile(side)
    facts = make_facts(mark=D(mark))
    before = _inputs(side)
    assert _decide(profile, facts, liquidation_reading(before)).is_hold
    settled = recompute(before, wallet_delta=-D(paid))
    assert settled.inputs.isolated_wallet == D("100") - D(paid)
    assert settled.reading.facts == LiquidationFacts(price=D(price), buffer=BUFFER)
    action, level = expected
    assert _only(_decide(profile, facts, settled.reading)) == (
        action,
        ManageReason.LIQUIDATION_BUFFER,
        level,
    )


FUNDING_ROWS = [
    # long: 90.91 -> 92.03 (5.97 beyond): the first safe tick is 92.03 + 6.00 = 98.03
    (LONG, "11", "92.03", "100.00", (ManageAction.TIGHTEN_STOP, D("98.03"))),
    # the same payment with the mark at 98.30: 98.03 is nearer than the gap floor, so CLOSE
    (LONG, "11", "92.03", "98.30", (ManageAction.CLOSE, D("10.000"))),
    # short: 108.91 -> 107.92 (5.92 beyond): the first safe tick is 107.92 - 6.00 = 101.92
    (SHORT, "10", "107.92", "100.00", (ManageAction.TIGHTEN_STOP, D("101.92"))),
    (SHORT, "10", "107.92", "101.70", (ManageAction.CLOSE, D("10.000"))),
]


@pytest.mark.parametrize(("side", "paid", "price", "mark", "expected"), FUNDING_ROWS)
def test_a_funding_payment_that_moves_the_liquidation_price_tightens_or_closes(
    side: PositionDirection,
    paid: str,
    price: str,
    mark: str,
    expected: tuple[ManageAction, Decimal],
) -> None:
    _funding_moves_the_stop(
        liquidation_after_funding, side, paid=paid, price=price, mark=mark, expected=expected
    )
    if expected[0] is ManageAction.TIGHTEN_STOP:
        assert Fraction(expected[1]) == oracle.restore(
            Fraction(D(price)), Fraction(BUFFER), Fraction(TICK), long=side is LONG
        )


@pytest.mark.parametrize(("side", "paid", "price", "mark", "expected"), FUNDING_ROWS)
def test_m10_43_a_variant_without_the_recompute_fails_the_same_check(
    side: PositionDirection,
    paid: str,
    price: str,
    mark: str,
    expected: tuple[ManageAction, Decimal],
) -> None:
    """The control of M10-43: the same check, run on a variant that keeps the reading of before
    the settlement, is RED (the stale price 90.91 or 108.91 is still beyond the buffer)."""
    with pytest.raises(AssertionError):
        _funding_moves_the_stop(
            _stale_after_funding, side, paid=paid, price=price, mark=mark, expected=expected
        )


def test_a_settlement_changes_the_wallet_only_and_exactly() -> None:
    before = _inputs()
    assert after_funding(before, wallet_delta=D("-0.00000001")) == replace(
        before, isolated_wallet=D("99.99999999")
    )
    # funding taken from elsewhere (the open question of plan line 2429): nothing moves
    untouched = liquidation_after_funding(before, wallet_delta=D(0))
    assert untouched.inputs == before
    assert untouched.reading == liquidation_reading(before)
    # funding received moves the liquidation price away: (1000 - 111) / 9.9 = 89.79...
    received = liquidation_after_funding(before, wallet_delta=D(11))
    assert received.reading.facts == LiquidationFacts(price=D("89.80"), buffer=BUFFER)
    assert D("89.80") == _liquidation_oracle(
        LONG, "111", quantity="10", rate="0.01", cum="0", tick=TICK
    )
    # a second settlement starts from the first one's inputs
    twice = liquidation_after_funding(
        liquidation_after_funding(before, wallet_delta=D(-5)).inputs, wallet_delta=D(-6)
    )
    assert twice == liquidation_after_funding(before, wallet_delta=D(-11))


# --- refusals ----------------------------------------------------------------------------------


@pytest.mark.parametrize("delta", [D("NaN"), D("Infinity"), 1, "1", None])
def test_a_wallet_change_is_a_finite_decimal(delta: Any) -> None:
    with pytest.raises(ValueError, match="the wallet change must be a finite Decimal"):
        after_funding(_inputs(), wallet_delta=delta)


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"buffer_ratio": D(1)}, r"the buffer ratio lies above 1"),
        ({"buffer_ratio": D("NaN")}, r"the buffer ratio must be a finite Decimal"),
        ({"entry_stop": D("100.00")}, r"lies on the loss side of the entry"),
        ({"entry_stop": D("102.00")}, r"lies on the loss side of the entry"),
        ({"entry_stop": D(0)}, r"the entry stop must be above zero"),
        ({"side": PositionDirection.FLAT}, r"a side is LONG or SHORT"),
        ({"isolated_wallet": D("Infinity")}, r"the isolated wallet must be a finite Decimal"),
    ],
)
def test_margin_inputs_refuse_what_the_buffer_cannot_be_made_of(
    changes: dict[str, Any], message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        _inputs(**changes)


def test_what_phase_4_refuses_is_refused_not_estimated() -> None:
    """The remaining arguments are Phase 4's to check: a USD-M position with a contract size."""
    with pytest.raises(ValueError, match="BINANCE_USDM has no contract size"):
        liquidation_reading(_inputs(contract_size=D(100)))
