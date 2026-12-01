"""PROPERTY FILE 3, bound part: PP-1 "after funding" with Phase 4's real liquidation function.

PP-1 (plan OP15: "the stop never lies beyond liquidation with the buffer, after entry, partials,
funding and bracket changes") is checked here on the facts ``manage_facts.funding_recomputed``
assembles, against a truth computed independently by this test: Phase 4's
``risk_money.liquidation_price`` called directly on the settled wallet (wallet + the measured
change). After any funding settlement of an isolated position:

* a price exists exactly when the assembler gives facts, and those facts carry that price and the
  B stop distances of the entry stop; otherwise the result is the unknown with the status's
  reason, and the settled margin inputs are the ones in force either way;
* the stop in force after the decision lies beyond the TRUE liquidation price by the buffer, or
  the decision closes and no admissible restore exists (the oracle's restore, gap floor and
  admissibility, as in ``test_position_properties``).

Inputs are built by construction (nothing is filtered): a long or short of 1 to 1,000 units on
the SYNTHETIC two-tier USD-M table of ``test_liquidation_binding`` (a notional beyond its last cap
is Phase 4's CALC_FAILURE), any wallet from 1/1000 to 1.1 of the notional, a payment of up to 1.2
of it or a credit of up to 0.3 (a short that pays its whole notional is IMMEDIATE), B in
{1.5, 2, 3}, and a mark strictly on the profit side of both the entry stop and the true
liquidation price. The book of the cluster
binding is one real P4 book holding the position's side (its facts are not the subject here).
The control: the same check on a known case is RED with the M10-43 mutant (no recompute).
"""

from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from typing import Final

import pytest
from hypothesis import currently_in_test_context, event, given
from hypothesis import strategies as st

from tests.unit.position import oracle
from tests.unit.position.support import (
    FILL_NS,
    HOUR_NS,
    TICK,
    make_filters,
    make_profile,
    make_state,
)
from tests.unit.position.test_cluster_binding import Leg, book_of, ranks
from tests.unit.position.test_liquidation_binding import TABLE
from tests.unit.risk.book_support import LIMITS
from trader_domain import manage_facts
from trader_domain.exchange_models import PositionDirection
from trader_domain.manage_eval import decide_manage, stop_beyond_liquidation
from trader_domain.manage_facts import (
    BookInputs,
    FactsUnknown,
    FactsUnknownReason,
    MarketObservation,
    funding_recomputed,
)
from trader_domain.manage_liquidation import (
    FundingRecompute,
    MarginInputs,
    after_funding,
    liquidation_reading,
)
from trader_domain.manage_vocab import LiquidationFacts, ManageAction, ManageFacts
from trader_domain.risk_money import LiquidationEstimate, LiquidationStatus, liquidation_price
from trader_domain.venues import MarginModel

D = Decimal
LONG = PositionDirection.LONG
SHORT = PositionDirection.SHORT
STEP: Final = D("0.001")
RATIOS: Final = (D("1.5"), D(2), D(3))
BOOKS: Final = {
    side: BookInputs(
        metrics=book_of((leg,)), limits=LIMITS, remaining_r=ranks((leg,)), auto_reduce=False
    )
    for side, leg in (
        (LONG, Leg("BTC", D("10.000"), stop=D("98.00"))),
        (SHORT, Leg("BTC", D("10.000"), side=SHORT, stop=D("102.00"))),
    )
}
INSTRUMENT: Final = Leg("BTC", D(1)).instrument
STATUS_REASON: Final = {
    LiquidationStatus.NONE: FactsUnknownReason.LIQUIDATION_NONE,
    LiquidationStatus.IMMEDIATE: FactsUnknownReason.LIQUIDATION_IMMEDIATE,
    LiquidationStatus.CALC_FAILURE: FactsUnknownReason.LIQUIDATION_CALC_FAILURE,
}
"""Written out here (not read from the module) so a remapped reason is RED."""


@dataclass(frozen=True, slots=True)
class Case:
    """One settlement: the margin inputs before it, the measured wallet change and the mark."""

    margin: MarginInputs
    delta: Decimal
    mark: Decimal


def _price(ticks: int) -> Decimal:
    return D(ticks) * TICK


def true_estimate(margin: MarginInputs, delta: Decimal) -> LiquidationEstimate:
    """Phase 4's function on the settled wallet, called by the test itself."""
    return liquidation_price(
        margin.table,
        model=margin.model,
        side=margin.side,
        quantity=margin.quantity,
        entry_price=margin.entry_price,
        wallet=margin.isolated_wallet + delta,
        contract_size=None,
        contract_value=None,
        tick=margin.tick,
        cross=None,
        venue_terms=None,
    )


@st.composite
def cases(draw: st.DrawFn) -> Case:
    long = draw(st.booleans())
    sign = 1 if long else -1
    entry_ticks = draw(st.integers(5_000, 40_000))
    risk_ticks = draw(st.integers(10, entry_ticks // 20))
    stop_ticks = entry_ticks - sign * risk_ticks
    quantity = D(draw(st.integers(1_000, 1_000_000))) * STEP
    notional = quantity * _price(entry_ticks)
    wallet = notional * D(draw(st.integers(1, 1_100))) / 1_000
    delta = notional * D(draw(st.integers(-1_200, 300))) / 1_000
    margin = MarginInputs(
        table=TABLE,
        model=MarginModel.BINANCE_USDM,
        side=LONG if long else SHORT,
        quantity=quantity,
        entry_price=_price(entry_ticks),
        isolated_wallet=wallet,
        contract_size=None,
        contract_value=None,
        tick=TICK,
        venue_terms=None,
        entry_stop=_price(stop_ticks),
        buffer_ratio=draw(st.sampled_from(RATIOS)),
    )
    # the mark: strictly on the profit side of the entry stop and of the true liquidation price
    base = stop_ticks
    truth = true_estimate(margin, delta).price
    if truth is not None:
        lp_ticks = int(truth / TICK)
        base = max(base, lp_ticks) if long else min(base, lp_ticks)
    reach = 8 * risk_ticks if long else min(8 * risk_ticks, base - 1)
    mark_ticks = base + sign * draw(st.integers(1, reach))
    return Case(margin=margin, delta=delta, mark=_price(mark_ticks))


def _label(name: str) -> None:
    """A Hypothesis statistics label of the branch taken (shown with --hypothesis-show-statistics),
    so the run proves every branch is reached; nothing outside a Hypothesis test."""
    if currently_in_test_context():
        event(name)


def _observation(mark: Decimal) -> MarketObservation:
    return MarketObservation(
        now_ns=FILL_NS + HOUR_NS,
        mark=mark,
        atr=D("1.5"),
        spread=D("0.0001"),
        cost_rt=D("0.0012"),
        bar_closed=True,
        invalidation=(),
        funding=None,
        session_close_ns=None,
        session_close_weekend=False,
        btc_shock_down=False,
        entry_working=False,
    )


def check_pp1_after_funding(case: Case) -> None:
    margin = case.margin
    assembly = funding_recomputed(
        _observation(case.mark),
        instrument=INSTRUMENT,
        side=margin.side,
        margin=margin,
        wallet_delta=case.delta,
        book=BOOKS[margin.side],
    )
    assert assembly.inputs.isolated_wallet == margin.isolated_wallet + case.delta
    truth = true_estimate(margin, case.delta)
    if truth.price is None:
        assert isinstance(assembly.facts, FactsUnknown)
        assert assembly.facts.reasons == (STATUS_REASON[truth.status],)
        _label(f"unknown {truth.status.value}")
        return
    facts = assembly.facts
    assert isinstance(facts, ManageFacts), facts
    distance = abs(margin.entry_price - margin.entry_stop)
    buffer = margin.buffer_ratio * distance
    assert facts.liquidation == LiquidationFacts(price=truth.price, buffer=buffer)
    profile = make_profile(
        side=margin.side,
        entry_price=margin.entry_price,
        stop=margin.entry_stop,
        quantity=margin.quantity,
    )
    decision = decide_manage(profile, make_state(profile), facts, make_filters())
    long = margin.side is LONG
    if stop_beyond_liquidation(margin.side, decision.stop_after, truth.price, buffer):
        _label("beyond, restored" if decision.stop_after != margin.entry_stop else "beyond")
        return
    _label("inside, closed")
    assert ManageAction.CLOSE in decision.action_set()
    restore = oracle.restore(Fraction(truth.price), Fraction(buffer), Fraction(TICK), long=long)
    mark = Fraction(case.mark)
    floor = oracle.gap_floor(mark, Fraction(facts.atr), Fraction(facts.spread))
    assert restore <= 0 or not oracle.admissible(restore, mark, floor, long=long)


@given(cases())
def test_pp1_after_funding_the_stop_keeps_the_buffer_of_the_true_liquidation(case: Case) -> None:
    check_pp1_after_funding(case)


KNOWN: Final = Case(
    margin=MarginInputs(
        table=TABLE,
        model=MarginModel.BINANCE_USDM,
        side=LONG,
        quantity=D("10.000"),
        entry_price=D("100.00"),
        isolated_wallet=D(100),
        contract_size=None,
        contract_value=None,
        tick=TICK,
        venue_terms=None,
        entry_stop=D("98.00"),
        buffer_ratio=D(3),
    ),
    delta=D(-11),
    mark=D("100.00"),
)
"""The long of ``test_liquidation_binding``: 90.91 before, 92.03 after a payment of 11."""


def _stale(inputs: MarginInputs, *, wallet_delta: Decimal) -> FundingRecompute:
    return FundingRecompute(
        inputs=after_funding(inputs, wallet_delta=wallet_delta),
        reading=liquidation_reading(inputs),
    )


def test_the_known_case_holds_and_the_m10_43_mutant_turns_it_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    check_pp1_after_funding(KNOWN)
    monkeypatch.setattr(manage_facts, "liquidation_after_funding", _stale)
    with pytest.raises(AssertionError):
        check_pp1_after_funding(KNOWN)
