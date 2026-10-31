"""The leverage bound of a virtual book: its own guard.leverage_bound (R11 batch 3, gap G1).

P4 AMENDMENT 8 section 3 (G7) and .cache/si-design/PLAN.md 4.4 (the verb guard.leverage_bound,
G7 row): for ONE order the safe box answers m_eff = max(m_min, MMR_t + c_v), with MMR_t the
maintenance rate of the tier the position falls into after the order (at its bound notional
Q x P x (1 + 1/L)) and c_v the taker-fee ceiling on OKX (and Kraken), 0 elsewhere; the sha256 of
the bracket table it used; and L_max, the G7 figure min(50, floor((1 - (B + 1) d) / ((B + 1) d +
m_eff))). LIVE reads that answer from the safe box only (SI9).

A PAPER, SIMULATION or BACKTEST book has no safe box. ``PaperLeverageBound`` is its virtual twin,
built from the paper facts its guard uses: the ceiling view its VirtualGuardSource (the
PaperGuardOwner) derives the facts with, the bracket table of its venue's BracketReader (the
reader the collector gives L0, chosen with the same ``best_bracket_table``, so the cited sha256 is
the table L0 sizes on) and one read of the owned exchange-corrected clock.

The port (``LeverageBoundSource``) names the instrument, not the order, so the twin answers for
the worst order the table admits and is never looser than the safe box for any order:

- m_eff is the HIGHEST maintenance rate of the table plus c_v, floored at max(m_min, 0.005). The
  safe box's MMR_t is one of those rates, so the G7 line L0 draws with this m_eff
  (risk_ceilings.fence_leverage) is never above the safe box's, and L0's own tier check (m_eff at
  least the chosen tier's rate, risk_evaluate ``_fence_leverage``) always holds.
- max_leverage is the order-free part of L_max: min(the LEVERAGE ceiling, 50). L0 draws the
  distance-dependent line itself with this m_eff, so it never chooses a leverage above the safe
  box's L_max for the same order.

The worst-tier m_eff is proposed decision D14 (a default for the user to confirm, beside D13): it
is never looser than LIVE, but stricter than the safe box for an order below the top tier. On the
synthetic USD-M crypto table (top rate .050, tier 0 .010) at B = 3: a 1.5% stop admits leverage 8
where tier 0 admits 13, and a stop wider than 11.875% is refused even at 1x (tier 0: 12.375%).
The alternative is an order-carrying LeverageBoundSource (SI9/P5), so that PAPER's m_eff is the
safe box's MMR_t of the order's own tier; until the port carries the order, no tier but the top
one is provably safe for every order.

A bound that cannot be derived (no ceiling view, no admissible table, no usable owned time, a
LEVERAGE ceiling below 1, an OKX instrument without its fee constant) raises
``PaperLeverageUnavailable``, a GuardUnavailable: the collector reads it as unknown and L0
closes the entry (CALC_FAILURE), never a favorable default. It reads only; it writes, reserves and
sends nothing.
"""

from decimal import Context, Decimal, Inexact, InvalidOperation, Overflow
from typing import Final

from trader.risk.inputs import DecisionClock, VirtualGuardSource
from trader_domain.guard_wire import CeilingKey, CeilingView
from trader_domain.risk_inputs import BracketTable, GuardLeverageBound, best_bracket_table
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_ports import BracketReader, GuardUnavailable
from trader_domain.risk_records import content_hash
from trader_domain.venues import InstrumentKey, VenueId

MAINTENANCE_FLOOR: Final = Decimal("0.005")
"""si-design G7: m_eff = max(0.005, MMR_t + c_v); L0 checks the same floor with m_min."""
LEVERAGE_MAX: Final = 50
"""G7: L <= 50, whatever the view (risk_ceilings ``fence_leverage`` applies it too)."""
FEE_IN_MAINTENANCE: Final = frozenset({VenueId.OKX})
"""The venues whose liquidation line includes the close fee: there c_v is the view's taker-fee
ceiling f_v (si-design G7; Kraken joins when it is a VenueId); c_v is 0 elsewhere."""
_EXACT: Final = Context(prec=400, traps=[Inexact, InvalidOperation, Overflow])


class PaperLeverageUnavailable(GuardUnavailable):
    """No virtual leverage bound can be derived now; the entry it would serve stays closed."""


def _serves(value: object, port: type) -> bool:
    """True when ``value`` has every method of the runtime-checkable Protocol ``port``."""
    return isinstance(value, port)


def virtual_m_eff(table: BracketTable, view: CeilingView, venue: VenueId) -> Decimal:
    """The m_eff of ``table`` for the worst order it admits: its highest maintenance rate plus
    c_v of ``venue``, floored at max(``view.m_min``, 0.005).

    Raises:
        PaperLeverageUnavailable: an OKX table and a view without OKX's fee constant.
    """
    fee = Decimal(0)
    if venue in FEE_IN_MAINTENANCE:
        ceiling_fee = view.f_v.get(venue)
        if type(ceiling_fee) is not Decimal:
            raise PaperLeverageUnavailable("the ceiling view has no fee constant for this venue")
        fee = ceiling_fee
    highest = max(tier.maint_margin_ratio for tier in table.tiers)
    return max(view.m_min, MAINTENANCE_FLOOR, _EXACT.add(highest, fee))


class PaperLeverageBound:
    """LeverageBoundSource of one non-LIVE book over its virtual guard's ceilings, its venue's
    brackets and the owned clock (module docstring)."""

    def __init__(
        self,
        book: RiskBook,
        *,
        guard: VirtualGuardSource,
        brackets: BracketReader,
        clock: DecisionClock,
    ) -> None:
        if type(book) is not RiskBook or book is RiskBook.LIVE:
            raise TypeError("a virtual leverage bound serves one non-LIVE book")
        if not (
            _serves(guard, VirtualGuardSource)
            and _serves(brackets, BracketReader)
            and _serves(clock, DecisionClock)
        ):
            raise TypeError("the bound reads the book's virtual guard, brackets and owned clock")
        self._book = book
        self._guard = guard
        self._brackets = brackets
        self._clock = clock

    def leverage_bound(self, key: InstrumentKey) -> GuardLeverageBound:
        """The bound of ``key`` now: the guard's view and the table read first, then one read
        of the owned clock, which stamps it (the collector judges its age at its pin).

        Raises:
            TypeError: ``key`` is not an InstrumentKey.
            PaperLeverageUnavailable (GuardUnavailable): no bound can be derived now.
        """
        if type(key) is not InstrumentKey:
            raise TypeError("key must be an InstrumentKey")
        view = self._guard.ceilings()
        if type(view) is not CeilingView:
            raise PaperLeverageUnavailable("the virtual guard answered no ceiling view")
        try:
            table = best_bracket_table(self._book, self._brackets.bracket_tables(key))
        except ValueError as exc:
            raise PaperLeverageUnavailable("the brackets answered several instruments") from exc
        if table is None or table.key != key:
            raise PaperLeverageUnavailable("no admissible bracket table of this instrument")
        cap = view.values[CeilingKey.LEVERAGE]
        if type(cap) is not Decimal or not cap.is_finite() or cap < 1:
            raise PaperLeverageUnavailable("the LEVERAGE ceiling admits no leverage")
        m_eff = virtual_m_eff(table, view, key.venue)
        now = self._clock.now_utc_ns()
        if type(now) is not int or now < 0:
            raise PaperLeverageUnavailable("no owned exchange-corrected time")
        try:
            return GuardLeverageBound(
                symbol=key.symbol,
                venue=key.segment,
                m_eff=m_eff,
                bracket_sha256=content_hash(table),
                max_leverage=min(int(cap), LEVERAGE_MAX),
                as_of_utc_ns=now,
            )
        except ValueError as exc:
            raise PaperLeverageUnavailable("the derived bound is out of its range") from exc
