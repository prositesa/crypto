"""The guard's own NAV ledger per venue on E_v: HWM_g,v and U_g,v (QR-18, QR2-06).

Owner document: .cache/si-design/PLAN.md section 4.5 (GR-1 Notation "HWM_v": NAV_g,v = E_v /
    U_g,v; HWM_g,v = the running maximum of NAV_g,v at fresh reads; a flow F (deposit, withdrawal,
    activation) changes U_g,v by F / NAV_g,v and never changes NAV_g,v or the drawdown; MV 4.4
    flow rules but never MV's E_mark; when a drawdown rest ends, HWM_g,v is rebased to the current
    NAV_g,v) and task SI1 (the public name NavLedger, "the guard's own E_v-basis HWM_g and U_g").
Filled in: task SI1 of the SAFE BOX plan (the pure guard kernel).

The ledger is fed only E_v (``accounting.venue_equity``: min(wallet, margin balance) per pool),
never a margin balance and never core's marked equity, so unrealised profit raises neither E_v
nor HWM_g,v and an open winner can never drive H_v to zero. Rounding is in the guard's favour:
U_g,v and HWM_g,v round up (both enlarge the floor (1 - DD) x HWM x U, so H_v only shrinks).

Pure: no I/O, no clock, no import outside the standard library and this package.
"""

from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction

from trader_safebox.guard.accounting import PoolBalance, venue_equity
from trader_safebox.guard.money import (
    ONE,
    GuardInputError,
    down,
    positive,
    rational,
    up,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class NavLedger:
    """HWM_g,v and U_g,v of one venue (persisted by sbox; this type is immutable)."""

    units: Decimal
    hwm_nav: Decimal
    total_hwm_nav: Decimal

    def __post_init__(self) -> None:
        positive(self.units, "units")
        positive(self.hwm_nav, "hwm_nav")
        positive(self.total_hwm_nav, "total_hwm_nav")
        if self.total_hwm_nav < self.hwm_nav:
            raise GuardInputError("the total-loss high cannot be below the drawdown high")

    @classmethod
    def activate(cls, equity: Decimal) -> "NavLedger":
        """The venue's first activation: NAV 1, U = E_v (the activation is the first flow)."""
        return cls(
            units=up(positive(equity, "activation equity")),
            hwm_nav=Decimal(1),
            total_hwm_nav=Decimal(1),
        )

    def nav(self, equity: Decimal) -> Fraction:
        """NAV_g,v = E_v / U_g,v (exact)."""
        return rational(equity, "equity") / Fraction(self.units)

    def read(self, equity: Decimal) -> "NavLedger":
        """A fresh read: HWM_g,v becomes the running maximum of NAV_g,v."""
        nav = self.nav(equity)
        if nav <= Fraction(self.hwm_nav) and nav <= Fraction(self.total_hwm_nav):
            return self
        return NavLedger(
            units=self.units,
            hwm_nav=up(max(nav, Fraction(self.hwm_nav))),
            total_hwm_nav=up(max(nav, Fraction(self.total_hwm_nav))),
        )

    def flow(self, amount: Decimal, equity_before: Decimal) -> "NavLedger":
        """A flow F (a deposit > 0 or a withdrawal < 0) changes U_g,v by F / NAV_g,v at the NAV
        before the flow; NAV_g,v, HWM_g,v and the drawdown are unchanged."""
        nav = self.nav(equity_before)
        if nav <= 0:
            raise GuardInputError("a flow needs a positive NAV")
        units = Fraction(self.units) + rational(amount, "flow") / nav
        if units <= 0:
            raise GuardInputError("a flow cannot remove every unit")
        return NavLedger(units=up(units), hwm_nav=self.hwm_nav, total_hwm_nav=self.total_hwm_nav)

    def rebase(self, equity: Decimal) -> "NavLedger":
        """The end of a drawdown rest: HWM_g,v := the current NAV_g,v."""
        current = up(self.nav(equity))
        return NavLedger(
            units=self.units,
            hwm_nav=current,
            total_hwm_nav=max(current, self.total_hwm_nav),
        )

    def resume_total(self, equity: Decimal) -> "NavLedger":
        """His explicit resume rebases this venue's total-loss high and drawdown high."""
        current = up(self.nav(equity))
        return NavLedger(units=self.units, hwm_nav=current, total_hwm_nav=current)

    def hwm_equity(self) -> Decimal:
        """HWM_g,v x U_g,v, in USD (rounded up)."""
        return up(Fraction(self.hwm_nav) * Fraction(self.units))

    def total_hwm_equity(self) -> Decimal:
        """The flow-adjusted high reserved for the venue's human-only total-loss stop."""
        return up(Fraction(self.total_hwm_nav) * Fraction(self.units))

    def drawdown(self, equity: Decimal) -> Decimal:
        """The drawdown 1 - E_v / (HWM_g,v x U_g,v) (rounded up; at least 0)."""
        return up(max(Fraction(0), ONE - rational(equity, "equity") / Fraction(self.hwm_equity())))


def fresh_read(ledger: NavLedger, pools: tuple[PoolBalance, ...]) -> tuple[Decimal, NavLedger]:
    """A fresh read of a venue: E_v from its pools (min(wallet, margin balance) each, never the
    margin balance alone) and the ledger with HWM_g,v updated on that E_v."""
    equity = venue_equity(pools)
    return equity, ledger.read(equity)


def drawdown_floor(ledger: NavLedger, *, step: Decimal) -> Decimal:
    """(1 - DD_step) x HWM_g,v x U_g,v: the E_v below which the drawdown latch fires (up)."""
    share = rational(step, "drawdown step")
    if not 0 <= share <= 1:
        raise GuardInputError("drawdown step must lie in [0, 1]")
    return up((1 - share) * Fraction(ledger.hwm_equity()))


def equity_at_drawdown(ledger: NavLedger, drawdown: Decimal) -> Decimal:
    """E_v at a given drawdown of the ledger (test and B3 helper; rounded down)."""
    return down((1 - rational(drawdown, "drawdown")) * Fraction(ledger.hwm_equity()))
