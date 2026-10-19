"""His ceilings, independent GR-1 fences and virtual-account guard facts (L0).

Owner document: .cache/si-design/PLAN.md section 6.A, the text of P4 AMENDMENT 8 (appended to
    .cache/p4-design/PLAN.md): section 2 "THE INTERFACE P4 CONSUMES" names ``CeilingKey`` (a
    closed StrEnum of exactly ten keys), ``CeilingView`` and ``GuardFacts`` (per venue and global)
    as L0 types in this module, mirrored from the safe-box wire with a parity test; task SI0 of the
    same plan adds ``VenueGuardFacts``, ``Ladder`` and ``LadderStep`` (with VenueId or GLOBAL).
Filled in: task SI0 of the SAFE BOX plan, before Phase 4 task R8 ("R8 starts only after task SI0
    of that plan has landed: trader_domain/guard_wire.py and risk_ceilings.py").

The wire types are defined once, in ``trader_domain.guard_wire`` (the L0 mirror of the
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

import math
from collections.abc import Mapping
from dataclasses import dataclass, field
from decimal import Context, Decimal, Inexact, InvalidOperation, Overflow
from enum import StrEnum
from fractions import Fraction
from types import MappingProxyType
from typing import Final

from trader_domain.exchange_models import MarginType, PositionDirection
from trader_domain.guard_wire import (
    B3Steps,
    CanaryFacts,
    CeilingKey,
    CeilingView,
    GuardFacts,
    GlobalSteps,
    Ladder,
    LadderScope,
    LadderStep,
    PermissionState,
    PositionFact,
    StepsPending,
    VenueGuardFacts,
    VenueSteps,
    VenueSwitch,
    VenueSwitchState,
)
from trader_domain.risk_intent import OrderKind, RiskBook
from trader_domain.venues import VenueId

__all__ = [
    "CeilingKey",
    "CeilingView",
    "GuardFacts",
    "Ladder",
    "LadderScope",
    "LadderStep",
    "VenueGuardFacts",
]

_MONEY_QUANTUM: Final = Decimal("0.00000001")
_EXACT: Final = Context(prec=400, traps=[Inexact, InvalidOperation, Overflow])
_TWO: Final = Fraction(2)
_HARD_LEVERAGE_MAX: Final = 50
_MIN_MAINTENANCE_RATE: Final = Decimal("0.005")
_NS_PER_SECOND: Final = 1_000_000_000


def _decimal(value: object, name: str) -> Fraction:
    if not isinstance(value, Decimal) or not value.is_finite():
        raise ValueError(f"{name} must be a finite Decimal")
    return Fraction(value)


def _nonnegative(value: object, name: str) -> Fraction:
    number = _decimal(value, name)
    if number < 0:
        raise ValueError(f"{name} must not be negative")
    return number


def _positive(value: object, name: str) -> Fraction:
    number = _decimal(value, name)
    if number <= 0:
        raise ValueError(f"{name} must be positive")
    return number


def _share(value: object, name: str) -> Fraction:
    number = _nonnegative(value, name)
    if number > 1:
        raise ValueError(f"{name} must lie in [0, 1]")
    return number


def _margin(value: object) -> Fraction:
    number = _share(value, "fence_margin")
    if number == 1:
        raise ValueError("fence_margin must be below one")
    return number


def _integer(value: object, name: str, minimum: int = 0) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < minimum:
        raise ValueError(f"{name} must be an integer of at least {minimum}")
    return value


def _boolean(value: object, name: str) -> None:
    if not isinstance(value, bool):
        raise ValueError(f"{name} must be a bool")


def _side(value: object) -> int:
    if not isinstance(value, PositionDirection) or value is PositionDirection.FLAT:
        raise ValueError("side must be LONG or SHORT")
    return 1 if value is PositionDirection.LONG else -1


def _money(value: Fraction, *, up: bool) -> Decimal:
    """Round a rational in USD on the money grid without the ambient Decimal context."""
    units = value / Fraction(_MONEY_QUANTUM)
    count = math.ceil(units) if up else math.floor(units)
    return _EXACT.multiply(Decimal(count), _MONEY_QUANTUM)


def _exact(value: Fraction) -> Decimal:
    return _EXACT.divide(Decimal(value.numerator), Decimal(value.denominator))


class FenceFormFailure(StrEnum):
    """G4 failures, in deterministic form/margin/entry/mark/attached-stop order."""

    LIMIT_REQUIRED = "LIMIT_REQUIRED"
    ISOLATED_REQUIRED = "ISOLATED_REQUIRED"
    STOP_ENTRY_SIDE = "STOP_ENTRY_SIDE"
    STOP_MARK_SIDE = "STOP_MARK_SIDE"
    ATTACHED_STOP_LOOSER = "ATTACHED_STOP_LOOSER"


@dataclass(frozen=True, slots=True, kw_only=True)
class FenceFormCase:
    side: PositionDirection
    entry_price: Decimal
    declared_stop: Decimal
    mark_price: Decimal
    order_kind: OrderKind
    margin_type: MarginType
    attached_stop: Decimal | None

    def __post_init__(self) -> None:
        _side(self.side)
        for name in ("entry_price", "declared_stop", "mark_price"):
            _positive(getattr(self, name), name)
        if not isinstance(self.order_kind, OrderKind):
            raise ValueError("order_kind must be an OrderKind")
        if not isinstance(self.margin_type, MarginType):
            raise ValueError("margin_type must be a MarginType")
        if self.attached_stop is not None:
            _positive(self.attached_stop, "attached_stop")


@dataclass(frozen=True, slots=True, kw_only=True)
class FenceFormResult:
    allowed: bool
    failures: tuple[FenceFormFailure, ...]


def fence_form(case: FenceFormCase) -> FenceFormResult:
    """G4: priced LIMIT, isolated, a strictly loss-side stop and no looser attachment."""
    failures: list[FenceFormFailure] = []
    sign = _side(case.side)
    stop = Fraction(case.declared_stop)
    if case.order_kind is not OrderKind.LIMIT:
        failures.append(FenceFormFailure.LIMIT_REQUIRED)
    if case.margin_type is not MarginType.ISOLATED:
        failures.append(FenceFormFailure.ISOLATED_REQUIRED)
    if sign * (Fraction(case.entry_price) - stop) <= 0:
        failures.append(FenceFormFailure.STOP_ENTRY_SIDE)
    if sign * (Fraction(case.mark_price) - stop) <= 0:
        failures.append(FenceFormFailure.STOP_MARK_SIDE)
    if case.attached_stop is not None and sign * (Fraction(case.attached_stop) - stop) < 0:
        failures.append(FenceFormFailure.ATTACHED_STOP_LOOSER)
    return FenceFormResult(allowed=not failures, failures=tuple(failures))


@dataclass(frozen=True, slots=True, kw_only=True)
class FenceLeg:
    """One GR-1 leg. Linear quantity is BASE after multipliers; inverse is contracts.

    ``contract_size`` is explicitly None for linear, or USD per inverse contract. An ADD
    supplies both held and candidate legs at their actual entries under its one declared stop.
    """

    side: PositionDirection
    entry_price: Decimal
    quantity: Decimal
    contract_size: Decimal | None

    def __post_init__(self) -> None:
        _side(self.side)
        _positive(self.entry_price, "entry_price")
        _positive(self.quantity, "quantity")
        if self.contract_size is not None:
            _positive(self.contract_size, "contract_size")


@dataclass(frozen=True, slots=True, kw_only=True)
class FenceRiskCase:
    legs: tuple[FenceLeg, ...]
    declared_stop: Decimal
    fee_rate: Decimal
    slippage_allowance: Decimal
    equity_guard_usd: Decimal
    ceiling_fraction: Decimal
    guard_step_fraction: Decimal
    canary_cap_fraction: Decimal | None
    fence_margin: Decimal
    reserved_risk_usd: Decimal
    next_funding_usd: Decimal

    def __post_init__(self) -> None:
        if not isinstance(self.legs, tuple) or not self.legs:
            raise ValueError("legs must be a nonempty tuple")
        if any(not isinstance(leg, FenceLeg) for leg in self.legs):
            raise ValueError("legs must contain only FenceLeg records")
        first = self.legs[0]
        if any((leg.side, leg.contract_size) != (first.side, first.contract_size)
               for leg in self.legs):
            raise ValueError("an ADD has one side and one contract size")
        _positive(self.declared_stop, "declared_stop")
        for name in ("fee_rate", "slippage_allowance", "ceiling_fraction", "guard_step_fraction"):
            _share(getattr(self, name), name)
        for name in ("equity_guard_usd", "reserved_risk_usd", "next_funding_usd"):
            _nonnegative(getattr(self, name), name)
        if self.canary_cap_fraction is not None:
            _share(self.canary_cap_fraction, "canary_cap_fraction")
        _margin(self.fence_margin)


@dataclass(frozen=True, slots=True, kw_only=True)
class FenceRiskResult:
    loss_usd: Decimal
    notional_usd: Decimal
    budget_usd: Decimal
    allowed: bool


def fence_risk(case: FenceRiskCase) -> FenceRiskResult:
    """G6/G6F/G16/G17: round summed W up, then compare W + next funding to the budget.

    ``reserved_risk_usd`` contains other OWN undispatched entries only. Held legs of this
    position belong in ``legs``; dispatched/published pending entries belong in GuardFacts.
    """
    stop = Fraction(case.declared_stop)
    fee = Fraction(case.fee_rate)
    slip = Fraction(case.slippage_allowance)
    loss, notional = Fraction(0), Fraction(0)
    for leg in case.legs:
        entry, quantity = Fraction(leg.entry_price), Fraction(leg.quantity)
        if leg.contract_size is None:
            loss += quantity * (abs(entry - stop) + fee * (entry + stop) + slip * stop)
            notional += quantity * entry
        else:
            usd = quantity * Fraction(leg.contract_size)
            loss += usd * (abs(entry - stop) / min(entry, stop) + _TWO * fee + slip)
            notional += usd
    fractions = [Fraction(case.ceiling_fraction), Fraction(case.guard_step_fraction)]
    if case.canary_cap_fraction is not None:
        fractions.append(Fraction(case.canary_cap_fraction))
    budget = (min(fractions) * Fraction(case.equity_guard_usd)
              * (1 - Fraction(case.fence_margin)) - Fraction(case.reserved_risk_usd))
    loss_usd, budget_usd = _money(loss, up=True), _money(budget, up=False)
    return FenceRiskResult(
        loss_usd=loss_usd,
        notional_usd=_money(notional, up=True),
        budget_usd=budget_usd,
        allowed=Fraction(loss_usd) + Fraction(case.next_funding_usd) <= Fraction(budget_usd),
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class FenceFundingCase:
    """Notional for funding is mark-valued USD, or n CS for inverse contracts."""

    side: PositionDirection
    notional_usd: Decimal
    predicted_rate: Decimal
    last_rate: Decimal
    core_funding_usd: Decimal

    def __post_init__(self) -> None:
        _side(self.side)
        _nonnegative(self.notional_usd, "notional_usd")
        _decimal(self.predicted_rate, "predicted_rate")
        _decimal(self.last_rate, "last_rate")
        _nonnegative(self.core_funding_usd, "core_funding_usd")


@dataclass(frozen=True, slots=True, kw_only=True)
class FenceFundingResult:
    adverse_rate: Decimal
    next_payment_usd: Decimal
    covered: bool


def fence_funding(case: FenceFundingCase) -> FenceFundingResult:
    """G6F: apply side BEFORE max; core's multi-print reserve must cover this one print."""
    sign = _side(case.side)
    rate = max(Fraction(0), sign * Fraction(case.predicted_rate), sign * Fraction(case.last_rate))
    payment = _money(Fraction(case.notional_usd) * rate, up=True)
    return FenceFundingResult(
        adverse_rate=_exact(rate),
        next_payment_usd=payment,
        covered=case.core_funding_usd >= payment,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class FenceLeverageCase:
    entry_price: Decimal
    declared_stop: Decimal
    buffer_beyond_stop: Decimal
    m_eff: Decimal
    guard_l_max: int
    ceiling_l_max: int
    target_leverage: int

    def __post_init__(self) -> None:
        for name in ("entry_price", "declared_stop", "m_eff"):
            _positive(getattr(self, name), name)
        if self.m_eff < _MIN_MAINTENANCE_RATE:
            raise ValueError("m_eff cannot fall below the guard's minimum maintenance rate")
        _nonnegative(self.buffer_beyond_stop, "buffer_beyond_stop")
        for name in ("guard_l_max", "ceiling_l_max", "target_leverage"):
            _integer(getattr(self, name), name, 1)


@dataclass(frozen=True, slots=True, kw_only=True)
class FenceLeverageResult:
    max_leverage: int
    allowed: bool


def fence_leverage(case: FenceLeverageCase) -> FenceLeverageResult:
    """Unified G7 bound: B is BEYOND the stop; tier m_eff and L_max come from the guard."""
    distance = abs(Fraction(case.entry_price) - Fraction(case.declared_stop)) / Fraction(
        case.entry_price
    )
    buffered = (1 + Fraction(case.buffer_beyond_stop)) * distance
    bound = 0 if buffered >= 1 else math.floor((1 - buffered) / (buffered + Fraction(case.m_eff)))
    maximum = min(bound, case.guard_l_max, case.ceiling_l_max, _HARD_LEVERAGE_MAX)
    return FenceLeverageResult(max_leverage=maximum, allowed=case.target_leverage <= maximum)


@dataclass(frozen=True, slots=True, kw_only=True)
class FenceHeadroomCase:
    """Published headrooms already subtract A_v; only OWN undispatched reserves go here.

    Distinct venue-symbol counts are discrete; ``fence_margin`` applies to money figures.
    A count reserve is one only when that reservation opens a distinct new pair.
    """

    loss_usd: Decimal
    next_funding_usd: Decimal
    daily_usd: Decimal
    drawdown_usd: Decimal
    total_usd: Decimal
    fast_venue_usd: Decimal
    fast_total_usd: Decimal
    fence_margin: Decimal
    reserved_risk_usd: Decimal
    reserved_fast_usd: Decimal
    is_fast: bool
    open_count: int
    open_count_max: int
    reserved_new_positions: int
    candidate_new_position: bool
    canary_active: bool
    canary_open_count: int
    canary_max_positions: int
    canary_reserved_new_positions: int
    collateral_increment_usd: Decimal = Decimal(0)

    def __post_init__(self) -> None:
        for name in ("loss_usd", "next_funding_usd", "reserved_risk_usd", "reserved_fast_usd",
                     "collateral_increment_usd"):
            _nonnegative(getattr(self, name), name)
        for name in ("daily_usd", "drawdown_usd", "total_usd", "fast_venue_usd", "fast_total_usd"):
            _decimal(getattr(self, name), name)
        for name in ("is_fast", "candidate_new_position", "canary_active"):
            _boolean(getattr(self, name), name)
        for name in ("open_count", "open_count_max", "reserved_new_positions", "canary_open_count",
                     "canary_max_positions", "canary_reserved_new_positions"):
            _integer(getattr(self, name), name)
        _margin(self.fence_margin)


@dataclass(frozen=True, slots=True, kw_only=True)
class FenceHeadroomResult:
    allowed: bool
    risk_headroom_usd: Decimal
    fast_headroom_usd: Decimal
    positions_remaining: int
    canary_positions_remaining: int


def fence_headroom(case: FenceHeadroomCase) -> FenceHeadroomResult:
    """G8/G9/G10/G16: intersect monetary headrooms and discrete open-position counts."""
    factor = 1 - Fraction(case.fence_margin)
    risk = _money(min(Fraction(case.daily_usd), Fraction(case.drawdown_usd), Fraction(case.total_usd))
                  * factor - Fraction(case.reserved_risk_usd), up=False)
    fast = _money(min(Fraction(case.fast_venue_usd), Fraction(case.fast_total_usd)) * factor
                  - Fraction(case.reserved_fast_usd), up=False)
    remaining = case.open_count_max - case.open_count - case.reserved_new_positions
    canary = case.canary_max_positions - case.canary_open_count - case.canary_reserved_new_positions
    count = int(case.candidate_new_position)
    allowed = (
        Fraction(case.loss_usd) + Fraction(case.next_funding_usd)
        + Fraction(case.collateral_increment_usd) <= Fraction(risk)
        and (not case.is_fast or case.loss_usd <= fast)
        and count <= remaining
        and (not case.canary_active or count <= canary)
    )
    return FenceHeadroomResult(
        allowed=allowed, risk_headroom_usd=risk, fast_headroom_usd=fast,
        positions_remaining=remaining, canary_positions_remaining=canary,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class FenceGapCase:
    notional_usd: Decimal
    target_leverage: int
    fee_rate: Decimal
    headroom_gap_usd: Decimal
    fence_margin: Decimal
    reserved_gap_usd: Decimal
    gap_budget_on: bool

    def __post_init__(self) -> None:
        for name in ("notional_usd", "reserved_gap_usd"):
            _nonnegative(getattr(self, name), name)
        _integer(self.target_leverage, "target_leverage", 1)
        _share(self.fee_rate, "fee_rate")
        _decimal(self.headroom_gap_usd, "headroom_gap_usd")
        _margin(self.fence_margin)
        _boolean(self.gap_budget_on, "gap_budget_on")


@dataclass(frozen=True, slots=True, kw_only=True)
class FenceGapResult:
    allowed: bool
    exposure_usd: Decimal
    budget_usd: Decimal


def fence_gap(case: FenceGapCase) -> FenceGapResult:
    """G9g at the chosen (held for ADD) leverage; reservations include margin PLUS fees."""
    notional = Fraction(case.notional_usd)
    exposure = _money(notional / case.target_leverage + _TWO * Fraction(case.fee_rate) * notional,
                      up=True)
    budget = _money(Fraction(case.headroom_gap_usd) * (1 - Fraction(case.fence_margin))
                   - Fraction(case.reserved_gap_usd), up=False)
    return FenceGapResult(
        allowed=not case.gap_budget_on or exposure <= budget,
        exposure_usd=exposure, budget_usd=budget,
    )


__all__ += [
    "FenceFormCase", "FenceFormFailure", "FenceFormResult", "FenceFundingCase",
    "FenceFundingResult", "FenceGapCase", "FenceGapResult", "FenceHeadroomCase",
    "FenceHeadroomResult", "FenceLeg", "FenceLeverageCase", "FenceLeverageResult",
    "FenceRiskCase", "FenceRiskResult", "fence_form", "fence_funding", "fence_gap",
    "fence_headroom", "fence_leverage", "fence_risk",
]
