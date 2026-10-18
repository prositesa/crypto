"""His ceilings and the ceiling guard's facts, as the risk engine reads them (L0, types only).

Owner document: .cache/si-design/PLAN.md section 6.A, the text of P4 AMENDMENT 8 (appended to
    .cache/p4-design/PLAN.md): section 2 "THE INTERFACE P4 CONSUMES" names ``CeilingKey`` (a
    closed StrEnum of exactly ten keys), ``CeilingView`` and ``GuardFacts`` (per venue and global)
    as L0 types in this module, mirrored from the safe-box wire with a parity test; task SI0 of the
    same plan adds ``VenueGuardFacts``, ``Ladder`` and ``LadderStep`` (with VenueId or GLOBAL).
Filled in: task SI0 of the SAFE BOX plan, before Phase 4 task R8 ("R8 starts only after task SI0
    of that plan has landed: trader_domain/guard_wire.py and risk_ceilings.py").

Types only. The types are defined once, in ``trader_domain.guard_wire`` (the L0 mirror of the
safe-box wire, kept equal to it by tests/safebox/test_wire_parity.py), and named here for the risk
engine, which reads them from ``CeilingSource`` and ``GuardFactsSource`` (task R9) and never
recomputes a guard figure. The pure fence functions (``fence_form``, ``fence_risk``,
``fence_funding``, ``fence_leverage``) and ``paper_guard_facts`` come with task R9 (AMENDMENT 8
section 6), not here. Nothing in this module imports the safe box (contract AR-SB-02).

The venue dimension is ``venues.VenueId``: ``GuardFacts.venues`` and ``CeilingView.f_v`` are keyed
by it, the per-venue ladders carry a ``VenueId`` as their scope and the global fast ladder
``LadderScope.GLOBAL``. Kraken, the fourth venue of the safe box (si-design C25, 6.D), joins when
``VenueId`` gains it.
"""

from trader_domain.guard_wire import (
    CeilingKey,
    CeilingView,
    GuardFacts,
    Ladder,
    LadderScope,
    LadderStep,
    VenueGuardFacts,
)

__all__ = [
    "CeilingKey",
    "CeilingView",
    "GuardFacts",
    "Ladder",
    "LadderScope",
    "LadderStep",
    "VenueGuardFacts",
]
