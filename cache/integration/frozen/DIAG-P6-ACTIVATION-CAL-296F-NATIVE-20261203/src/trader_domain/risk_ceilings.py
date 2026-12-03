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
``fence_funding``, ``fence_leverage``) and ``paper_guard_facts`` are the independent R9
implementation (AMENDMENT 8 section 6). Nothing imports the safe box (contract AR-SB-02).

The venue dimension is ``venues.VenueId``: ``GuardFacts.venues`` and ``CeilingView.f_v`` are keyed
by it, the per-venue ladders carry a ``VenueId`` as their scope and the global fast ladder
``LadderScope.GLOBAL``. Kraken, the fourth venue of the safe box (si-design C25, 6.D), joins when
``VenueId`` gains it.
"""

import math
from collections.abc import Mapping
from dataclasses import dataclass, field, fields, is_dataclass, replace
from decimal import Context, Decimal, Inexact, InvalidOperation, Overflow
from enum import StrEnum
from fractions import Fraction
from hashlib import sha256
from types import MappingProxyType
from typing import Final

from trader_domain.exchange_models import MarginType, PositionDirection
from trader_domain.guard_wire import (
    B3Steps,
    CanaryFacts,
    CeilingKey,
    CeilingView,
    GlobalSteps,
    GuardCode,
    GuardFacts,
    HumanResume,
    Ladder,
    LadderScope,
    LadderStep,
    PermissionState,
    PositionFact,
    RegisteredAuthority,
    ReleaseSuspect,
    StepsPending,
    VenueGuardFacts,
    VenueSteps,
    VenueSwitch,
    VenueSwitchState,
    encode,
)
from trader_domain.paper_cash import (
    USD,
    PaperCashAmount,
    cash_fraction,
    cash_scalar,
    nav_dimensions,
    scalar400_exact,
)
from trader_domain.risk_inputs import (
    CanaryOtherVenues,
    CanarySource,
    GuardOrigin,
    GuardSource,
    NativePaperDataSource,
    NativePaperSource,
    NativePaperSourceV2,
)
from trader_domain.risk_intent import OrderKind, RiskBook
from trader_domain.risk_records import JsonObject, content_hash, plain_object
from trader_domain.venues import VenueId

__all__ = [
    "CeilingKey",
    "CeilingView",
    "FenceFormCase",
    "FenceFormFailure",
    "FenceFormResult",
    "FenceFundingCase",
    "FenceFundingResult",
    "FenceGapCase",
    "FenceGapResult",
    "FenceHeadroomCase",
    "FenceHeadroomResult",
    "FenceLeg",
    "FenceLeverageCase",
    "FenceLeverageResult",
    "FenceRiskCase",
    "FenceRiskResult",
    "GuardFacts",
    "Ladder",
    "LadderScope",
    "LadderStep",
    "PaperAccount",
    "PaperPendingEntry",
    "PaperPool",
    "PaperPosition",
    "PaperSteps",
    "PaperVenueAccount",
    "VenueGuardFacts",
    "fence_form",
    "fence_funding",
    "fence_gap",
    "fence_headroom",
    "fence_leverage",
    "fence_risk",
    "paper_guard_facts",
    "paper_guard_snapshot",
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
        raise TypeError(f"{name} must be a bool")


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
            raise TypeError("order_kind must be an OrderKind")
        if not isinstance(self.margin_type, MarginType):
            raise TypeError("margin_type must be a MarginType")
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
        _records(self.legs, FenceLeg, "legs")
        if not self.legs:
            raise ValueError("legs must be a nonempty tuple")
        first = self.legs[0]
        if any(
            (leg.side, leg.contract_size) != (first.side, first.contract_size) for leg in self.legs
        ):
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
    budget = min(fractions) * Fraction(case.equity_guard_usd) * (
        1 - Fraction(case.fence_margin)
    ) - Fraction(case.reserved_risk_usd)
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
        for name in (
            "loss_usd",
            "next_funding_usd",
            "reserved_risk_usd",
            "reserved_fast_usd",
            "collateral_increment_usd",
        ):
            _nonnegative(getattr(self, name), name)
        for name in ("daily_usd", "drawdown_usd", "total_usd", "fast_venue_usd", "fast_total_usd"):
            _decimal(getattr(self, name), name)
        for name in ("is_fast", "candidate_new_position", "canary_active"):
            _boolean(getattr(self, name), name)
        for name in (
            "open_count",
            "open_count_max",
            "reserved_new_positions",
            "canary_open_count",
            "canary_max_positions",
            "canary_reserved_new_positions",
        ):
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
    risk = _money(
        min(Fraction(case.daily_usd), Fraction(case.drawdown_usd), Fraction(case.total_usd))
        * factor
        - Fraction(case.reserved_risk_usd),
        up=False,
    )
    fast = _money(
        min(Fraction(case.fast_venue_usd), Fraction(case.fast_total_usd)) * factor
        - Fraction(case.reserved_fast_usd),
        up=False,
    )
    remaining = case.open_count_max - case.open_count - case.reserved_new_positions
    canary = case.canary_max_positions - case.canary_open_count - case.canary_reserved_new_positions
    count = int(case.candidate_new_position)
    allowed = (
        Fraction(case.loss_usd)
        + Fraction(case.next_funding_usd)
        + Fraction(case.collateral_increment_usd)
        <= Fraction(risk)
        and (not case.is_fast or case.loss_usd <= fast)
        and count <= remaining
        and (not case.canary_active or count <= canary)
    )
    return FenceHeadroomResult(
        allowed=allowed,
        risk_headroom_usd=risk,
        fast_headroom_usd=fast,
        positions_remaining=remaining,
        canary_positions_remaining=canary,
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
    exposure = _money(
        notional / case.target_leverage + _TWO * Fraction(case.fee_rate) * notional, up=True
    )
    budget = _money(
        Fraction(case.headroom_gap_usd) * (1 - Fraction(case.fence_margin))
        - Fraction(case.reserved_gap_usd),
        up=False,
    )
    return FenceGapResult(
        allowed=not case.gap_budget_on or exposure <= budget,
        exposure_usd=exposure,
        budget_usd=budget,
    )


PaperNumber = Decimal | PaperCashAmount


def _paper_cash_number(
    value: PaperNumber, name: str, dimensions: tuple[tuple[str, int], ...] | None = None
) -> Fraction:
    if type(value) is PaperCashAmount:
        checked = PaperCashAmount.model_validate(value, strict=True)
        if dimensions is not None and checked.dimensions != dimensions:
            raise ValueError(name + " has a foreign exact PAPER unit")
        return checked.fraction()
    return _decimal(value, name)


def _paper_cash_positive(
    value: PaperNumber, name: str, dimensions: tuple[tuple[str, int], ...]
) -> Fraction:
    number = _paper_cash_number(value, name, dimensions)
    if number <= 0:
        raise ValueError(name + " must be positive")
    return number


def _paper_cash_fraction(value: PaperNumber) -> Fraction:
    return cash_fraction(value)


def _paper_has_cash(account: "PaperVenueAccount") -> bool:
    return any(
        type(value) is PaperCashAmount
        for value in (
            account.day_start_equity_usd,
            account.hwm_nav,
            account.nav_units,
            account.reference_capital_usd,
            account.fast_realized_pnl_usd,
            *(p.wallet_balance for p in account.pools),
            *(p.margin_balance for p in account.pools),
        )
    )


def _paper_grid_fraction(value: Fraction, *, up: bool, exact: bool) -> Fraction:
    if not exact:
        return Fraction(_money(value, up=up))
    units = value / Fraction(_MONEY_QUANTUM)
    count = math.ceil(units) if up else math.floor(units)
    return count * Fraction(_MONEY_QUANTUM)


def _paper_wire_money(value: Fraction, *, up: bool, exact: bool) -> Decimal:
    if not exact:
        return _money(value, up=up)
    return scalar400_exact(_paper_grid_fraction(value, up=up, exact=True))


@dataclass(frozen=True, slots=True, kw_only=True)
class PaperPool:
    """A virtual margin pool, in its margin asset, valued at its own USD index.

    ``usd_price`` is one for stable USD pools and the index for coin pools. The
    balances come from the virtual ledger, never from a live GuardFacts record.
    """

    pool_id: str
    wallet_balance: PaperNumber
    margin_balance: PaperNumber
    usd_price: Decimal
    coin_collateral: bool = False

    def __post_init__(self) -> None:
        _label(self.pool_id)
        _paper_cash_number(self.wallet_balance, "wallet_balance")
        _paper_cash_number(self.margin_balance, "margin_balance")
        if (
            type(self.wallet_balance) is PaperCashAmount
            and type(self.margin_balance) is PaperCashAmount
            and self.wallet_balance.dimensions != self.margin_balance.dimensions
        ):
            raise ValueError("exact pool wallet/margin units differ")
        _positive(self.usd_price, "usd_price")
        _boolean(self.coin_collateral, "coin_collateral")


@dataclass(frozen=True, slots=True, kw_only=True)
class PaperPosition:
    """One virtual position's GR-1 close outcome and actual posted isolated margin.

    ``x_pos_usd`` is the virtual ledger's cash outcome at S* (or the mark after
    it crosses S*), net of exit fee and stop slippage. This is an ACCOUNTING input,
    not a core R7 stress estimate. Its producer must use the instrument's own
    settlement arithmetic. An uncovered position is instead charged its whole
    posted margin plus the guard's liquidation fee here. ``notional_usd`` is
    mark-valued linear notional, or n CS for inverse; no second coin conversion.
    """

    symbol: str
    pool_id: str
    side: PositionDirection
    notional_usd: Decimal
    x_pos_usd: Decimal
    isolated_margin_usd: Decimal
    s_star: Decimal
    whole_cover: bool
    leverage: int
    predicted_rate: Decimal
    last_rate: Decimal
    is_fast: bool = False
    inverse: bool = False
    liquidation_price: Decimal | None = None

    def __post_init__(self) -> None:
        _label(self.symbol)
        _label(self.pool_id)
        _side(self.side)
        for name in ("notional_usd", "isolated_margin_usd"):
            _nonnegative(getattr(self, name), name)
        _decimal(self.x_pos_usd, "x_pos_usd")
        _positive(self.s_star, "s_star")
        _integer(self.leverage, "leverage", 1)
        for name in ("predicted_rate", "last_rate"):
            _decimal(getattr(self, name), name)
        for name in ("whole_cover", "is_fast", "inverse"):
            _boolean(getattr(self, name), name)
        if self.liquidation_price is not None:
            _positive(self.liquidation_price, "liquidation_price")
        if (
            self.inverse
            and self.side is PositionDirection.LONG
            and not self.whole_cover
            and self.liquidation_price is None
        ):
            raise ValueError("an uncovered inverse long needs its liquidation price for K_p")


@dataclass(frozen=True, slots=True, kw_only=True)
class PaperPendingEntry:
    """A dispatched virtual pending entry; own undispatched reservations stay in R9.

    Linear quantity is BASE after contract multipliers. Inverse quantity is n
    contracts with USD face CS. ``leverage`` is the virtual leverage in force.
    """

    symbol: str
    pool_id: str
    leg: FenceLeg
    declared_stop: Decimal
    mark_price: Decimal
    leverage: int
    predicted_rate: Decimal
    last_rate: Decimal

    def __post_init__(self) -> None:
        _label(self.symbol)
        _label(self.pool_id)
        if not isinstance(self.leg, FenceLeg):
            raise TypeError("leg must be a FenceLeg")
        for name in ("declared_stop", "mark_price"):
            _positive(getattr(self, name), name)
        if (
            _side(self.leg.side) * (Fraction(self.leg.entry_price) - Fraction(self.declared_stop))
            <= 0
        ):
            raise ValueError("a pending entry's stop must lie on the loss side of its entry")
        _integer(self.leverage, "leverage", 1)
        for name in ("predicted_rate", "last_rate"):
            _decimal(getattr(self, name), name)


@dataclass(frozen=True, slots=True, kw_only=True)
class PaperVenueAccount:
    """One virtual venue and its OWN E_v-basis flow-adjusted NAV/day ledgers.

    The caller persists ``hwm_nav`` and ``nav_units`` on the E_v basis, and
    supplies day-start equity plus flows and reference capital plus flows.
    Never pass RiskState's marked-equity HWM in these fields.
    """

    venue: VenueId
    pools: tuple[PaperPool, ...]
    positions: tuple[PaperPosition, ...]
    pending_entries: tuple[PaperPendingEntry, ...]
    day_start_equity_usd: PaperNumber
    hwm_nav: PaperNumber
    nav_units: PaperNumber
    reference_capital_usd: PaperNumber
    fast_realized_pnl_usd: PaperNumber
    daily_latch: bool = False
    fast_latch: bool = False
    drawdown_rest_until_ns: int | None = None
    realized_day_pnl_usd: PaperNumber | None = None
    total_hwm_nav: PaperNumber | None = None
    total_latch: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.venue, VenueId):
            raise TypeError("venue must be a VenueId")
        _records(self.pools, PaperPool, "pools")
        _records(self.positions, PaperPosition, "positions")
        _records(self.pending_entries, PaperPendingEntry, "pending_entries")
        pool_ids = {pool.pool_id for pool in self.pools}
        if len(pool_ids) != len(self.pools):
            raise ValueError("a virtual margin pool repeats")
        if len({position.symbol for position in self.positions}) != len(self.positions):
            raise ValueError("a virtual position symbol repeats")
        commitments: tuple[PaperPosition | PaperPendingEntry, ...] = (
            *self.positions,
            *self.pending_entries,
        )
        if any(item.pool_id not in pool_ids for item in commitments):
            raise ValueError("a virtual position or pending entry refers to an unknown pool")
        for item in commitments:
            pool = next(pool for pool in self.pools if pool.pool_id == item.pool_id)
            inverse = (
                item.leg.contract_size is not None
                if isinstance(item, PaperPendingEntry)
                else item.inverse
            )
            if inverse and not pool.coin_collateral:
                raise ValueError("an inverse leg requires its coin collateral pool")
        if type(self.day_start_equity_usd) is PaperCashAmount:
            # A known bankrupt PAPER opening remains signed; its existing daily latch closes.
            _paper_cash_number(self.day_start_equity_usd, "day_start_equity_usd", USD)
        else:
            _nonnegative(self.day_start_equity_usd, "day_start_equity_usd")
        _paper_cash_positive(
            self.hwm_nav, "hwm_nav", tuple(sorted((("USD", 1), ("nav:" + self.venue.value, -1))))
        )
        _paper_cash_positive(self.nav_units, "nav_units", nav_dimensions(self.venue.value))
        _paper_cash_number(self.reference_capital_usd, "reference_capital_usd", USD)
        _paper_cash_number(self.fast_realized_pnl_usd, "fast_realized_pnl_usd", USD)
        _boolean(self.daily_latch, "daily_latch")
        _boolean(self.fast_latch, "fast_latch")
        _boolean(self.total_latch, "total_latch")
        if self.realized_day_pnl_usd is not None:
            _paper_cash_number(self.realized_day_pnl_usd, "realized_day_pnl_usd", USD)
        if self.total_hwm_nav is not None:
            _paper_cash_positive(
                self.total_hwm_nav,
                "total_hwm_nav",
                tuple(sorted((("USD", 1), ("nav:" + self.venue.value, -1)))),
            )
        if self.drawdown_rest_until_ns is not None:
            _integer(self.drawdown_rest_until_ns, "drawdown_rest_until_ns")


@dataclass(frozen=True, slots=True, kw_only=True)
class PaperAccount:
    """An explicitly non-live virtual book; this type cannot contain live facts."""

    book: RiskBook
    venues: tuple[PaperVenueAccount, ...]
    as_of_ns: int
    facts_seq: int
    registered_authorities: Mapping[str, RegisteredAuthority] = field(default_factory=dict)
    total_latch: bool = False
    fast_latch_total: bool = False

    def __post_init__(self) -> None:
        _require_type(self.book, RiskBook, "book")
        if self.book is RiskBook.LIVE:
            raise ValueError("paper guard facts require a BACKTEST, SIMULATION or PAPER account")
        _records(self.venues, PaperVenueAccount, "venues")
        if self.book is not RiskBook.PAPER and any(_paper_has_cash(venue) for venue in self.venues):
            raise ValueError("exact PAPER cash is refused outside the PAPER book")
        if len({venue.venue for venue in self.venues}) != len(self.venues):
            raise ValueError("a virtual venue repeats")
        _integer(self.as_of_ns, "as_of_ns")
        _integer(self.facts_seq, "facts_seq")
        for ref, authority in self.registered_authorities.items():
            _label(ref)
            _require_type(authority, RegisteredAuthority, "virtual registered authority")
        object.__setattr__(
            self, "registered_authorities", MappingProxyType(dict(self.registered_authorities))
        )
        _boolean(self.total_latch, "total_latch")
        _boolean(self.fast_latch_total, "fast_latch_total")


@dataclass(frozen=True, slots=True, kw_only=True)
class PaperSteps:
    """The mirror/offline guard steps, plus virtual reset-floor state when present."""

    venues: Mapping[VenueId, VenueSteps]
    fast: GlobalSteps
    pending: Mapping[VenueId, StepsPending] = field(default_factory=dict)
    b3: Mapping[VenueId, B3Steps] = field(default_factory=dict)
    fast_by_venue: Mapping[VenueId, GlobalSteps] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not isinstance(self.fast, GlobalSteps):
            raise TypeError("fast must be GlobalSteps")
        _share(self.fast.fast, "fast step")
        for venue, step in self.venues.items():
            _require_type(venue, VenueId, "venue steps key")
            _require_type(step, VenueSteps, "venue steps value")
            for name in ("risk_per_trade", "daily_loss", "drawdown"):
                _share(getattr(step, name), name)
        for name, record in (("pending", StepsPending), ("b3", B3Steps)):
            values = getattr(self, name)
            if any(
                venue not in self.venues or not isinstance(value, record)
                for venue, value in values.items()
            ):
                raise ValueError(f"{name} must refer to known venue steps")
        if not isinstance(self.fast_by_venue, Mapping):
            raise TypeError("fast_by_venue must be a venue mapping")
        if self.fast_by_venue and set(self.fast_by_venue) != set(self.venues):
            raise ValueError("fast_by_venue must exactly cover venue steps")
        for venue, own_fast in self.fast_by_venue.items():
            _require_type(venue, VenueId, "fast venue key")
            _require_type(own_fast, GlobalSteps, "fast venue value")
            _share(own_fast.fast, "fast venue step")
            if own_fast.last_up_ns is not None:
                _integer(own_fast.last_up_ns, "fast venue last_up_ns")
        for name in ("venues", "pending", "b3", "fast_by_venue"):
            object.__setattr__(self, name, MappingProxyType(dict(getattr(self, name))))

    def fast_for_venue(self, venue: VenueId) -> GlobalSteps:
        """An empty legacy map explicitly retains the former shared PAPER step."""
        if venue not in self.venues:
            raise ValueError("fast step requires a known venue")
        return self.fast_by_venue[venue] if self.fast_by_venue else self.fast


def _label(value: object) -> None:
    if not isinstance(value, str) or not value or not value.isprintable():
        raise ValueError("a virtual identifier must be nonempty printable text")


def _require_type(value: object, kind: type, name: str) -> None:
    if not isinstance(value, kind):
        raise TypeError(f"{name} must be {kind.__name__}")


def _records(value: object, kind: type, name: str) -> None:
    if not isinstance(value, tuple) or any(not isinstance(item, kind) for item in value):
        raise ValueError(f"{name} must be a tuple of {kind.__name__}")


def _ceiling_fraction(ceilings: CeilingView, key: CeilingKey) -> Fraction:
    return _share(ceilings.values[key], key.value)


def _pending_w(entry: PaperPendingEntry, fee: Fraction, slip: Fraction) -> Fraction:
    leg = entry.leg
    price, stop, size = (
        Fraction(leg.entry_price),
        Fraction(entry.declared_stop),
        Fraction(leg.quantity),
    )
    if leg.contract_size is None:
        return size * (abs(price - stop) + fee * (price + stop) + slip * stop)
    return (
        size
        * Fraction(leg.contract_size)
        * (abs(price - stop) / min(price, stop) + _TWO * fee + slip)
    )


def _pending_n(entry: PaperPendingEntry, *, at_mark: bool) -> Fraction:
    leg = entry.leg
    return Fraction(leg.quantity) * (
        Fraction(leg.contract_size)
        if leg.contract_size is not None
        else Fraction(entry.mark_price if at_mark else leg.entry_price)
    )


def _next_funding(
    side: PositionDirection, notional: Fraction, predicted: Decimal, last: Decimal
) -> Fraction:
    sign = _side(side)
    return notional * max(Fraction(0), sign * Fraction(predicted), sign * Fraction(last))


def _coin_pool_k(pool: PaperPool, account: PaperVenueAccount, slip: Fraction) -> Fraction:
    if not pool.coin_collateral:
        return Fraction(0)
    stops = [
        _paper_collateral_stop(position)
        for position in account.positions
        if position.pool_id == pool.pool_id
        and position.inverse
        and position.side is PositionDirection.LONG
    ]
    stops.extend(
        Fraction(entry.declared_stop)
        for entry in account.pending_entries
        if entry.pool_id == pool.pool_id
        and entry.leg.contract_size is not None
        and entry.leg.side is PositionDirection.LONG
    )
    if not stops:
        return Fraction(0)
    return (
        max(Fraction(0), _paper_cash_fraction(pool.wallet_balance))
        * max(Fraction(0), Fraction(pool.usd_price) - min(stops))
        * (1 + slip)
    )


def _paper_collateral_stop(position: PaperPosition) -> Fraction:
    stop = position.s_star if position.whole_cover else position.liquidation_price
    if stop is None:
        raise ValueError("an uncovered inverse long needs its liquidation price for K_p")
    return Fraction(stop)


@dataclass(frozen=True, slots=True)
class _PaperAmounts:
    equity: Fraction
    at_risk: Fraction
    fast_used: Fraction
    gap: Fraction
    funding: Fraction
    positions: tuple[PositionFact, ...]


def _paper_amounts(account: PaperVenueAccount, ceilings: CeilingView) -> _PaperAmounts:
    exact_cash = _paper_has_cash(account)
    fee = _share(ceilings.f_v[account.venue], "venue fee ceiling")
    slip = _share(ceilings.slippage_allowance, "slippage_allowance")
    equity = sum(
        (
            min(
                _paper_cash_fraction(pool.wallet_balance), _paper_cash_fraction(pool.margin_balance)
            )
            * Fraction(pool.usd_price)
            for pool in account.pools
        ),
        Fraction(0),
    )
    at_risk, funding, gap = Fraction(0), Fraction(0), Fraction(0)
    fast_used = max(Fraction(0), -_paper_cash_fraction(account.fast_realized_pnl_usd))
    positions: list[PositionFact] = []
    pool_losses = dict.fromkeys((pool.pool_id for pool in account.pools), Fraction(0))
    for position in account.positions:
        notional = Fraction(position.notional_usd)
        # No whole-cover credit is granted by a virtual ledger's optimistic X.
        x_pos = (
            Fraction(position.x_pos_usd)
            if position.whole_cover
            else -(Fraction(position.isolated_margin_usd) + _TWO * fee * notional)
        )
        x_pos = _paper_grid_fraction(x_pos, up=False, exact=exact_cash)
        loss = max(Fraction(0), -x_pos)
        pool_losses[position.pool_id] += loss
        if position.is_fast:
            fast_used += loss
        next_payment = _next_funding(
            position.side, notional, position.predicted_rate, position.last_rate
        )
        next_payment = _paper_grid_fraction(next_payment, up=True, exact=exact_cash)
        funding += next_payment
        gap += _paper_grid_fraction(
            Fraction(position.isolated_margin_usd) + _TWO * fee * notional,
            up=True,
            exact=exact_cash,
        )
        positions.append(
            PositionFact(
                symbol=position.symbol,
                s_star=position.s_star,
                whole_cover=position.whole_cover,
                x_pos_usd=_paper_wire_money(x_pos, up=False, exact=exact_cash),
                f_next_usd=_paper_wire_money(next_payment, up=True, exact=exact_cash),
            )
        )
    for pool in account.pools:
        unrealized = (
            _paper_cash_fraction(pool.margin_balance) - _paper_cash_fraction(pool.wallet_balance)
        ) * Fraction(pool.usd_price)
        at_risk += max(Fraction(0), pool_losses[pool.pool_id] + min(Fraction(0), unrealized))
        at_risk += _paper_grid_fraction(
            _coin_pool_k(pool, account, slip), up=True, exact=exact_cash
        )
    for entry in account.pending_entries:
        next_payment = _next_funding(
            entry.leg.side, _pending_n(entry, at_mark=True), entry.predicted_rate, entry.last_rate
        )
        next_payment = _paper_grid_fraction(next_payment, up=True, exact=exact_cash)
        at_risk += (
            _paper_grid_fraction(_pending_w(entry, fee, slip), up=True, exact=exact_cash)
            + next_payment
        )
        funding += next_payment
        notional = _pending_n(entry, at_mark=False)
        gap += _paper_grid_fraction(
            notional / entry.leverage + _TWO * fee * notional, up=True, exact=exact_cash
        )
    open_funding = sum((Fraction(position.f_next_usd) for position in positions), Fraction(0))
    # Round adverse amounts once per venue. Individual public funding figures are
    # rounded up, so their sum is the conservative public reservation.
    at_risk += open_funding
    return _PaperAmounts(equity, at_risk, fast_used, gap, funding, tuple(positions))


@dataclass(frozen=True, slots=True)
class _PaperVenueCalculation:
    step: VenueSteps
    day: Fraction
    equity: Fraction
    hwm_equity: Fraction
    rest_until: int | None
    daily_budget: Fraction
    drawdown_budget: Fraction
    daily_latch: bool
    fast_headroom: Fraction
    fast_latch: bool
    b3: B3Steps
    total_hwm_equity: Fraction | None
    total_budget: Fraction | None
    realized: Fraction | None
    ready: bool
    fast_step: Decimal


def _paper_venue_calculation(
    account: PaperVenueAccount,
    amounts: _PaperAmounts,
    ceilings: CeilingView,
    steps: PaperSteps,
    now_ns: int,
) -> _PaperVenueCalculation:
    step = steps.venues[account.venue]
    day = _paper_cash_fraction(account.day_start_equity_usd)
    daily = min(Fraction(step.daily_loss), _ceiling_fraction(ceilings, CeilingKey.DAILY_LOSS))
    drawdown = min(
        Fraction(step.drawdown), _ceiling_fraction(ceilings, CeilingKey.DRAWDOWN_FLATTEN)
    )
    equity = _paper_grid_fraction(amounts.equity, up=False, exact=_paper_has_cash(account))
    hwm_equity = max(
        _paper_cash_fraction(account.hwm_nav) * _paper_cash_fraction(account.nav_units), equity
    )
    rest_until = account.drawdown_rest_until_ns
    flat = not account.positions and not account.pending_entries
    below_drawdown = equity > (1 - drawdown) * hwm_equity
    if below_drawdown or not flat:
        rest_until = None
    elif rest_until is not None and rest_until <= now_ns:
        hwm_equity, rest_until = equity, None
    realized = (
        None
        if account.realized_day_pnl_usd is None
        else _paper_cash_fraction(account.realized_day_pnl_usd)
    )
    total_hwm_equity = (
        None
        if account.total_hwm_nav is None
        else max(
            _paper_cash_fraction(account.total_hwm_nav) * _paper_cash_fraction(account.nav_units),
            equity,
        )
    )
    total_budget = (
        None
        if total_hwm_equity is None
        else equity - (1 - _ceiling_fraction(ceilings, CeilingKey.TOTAL_LOSS)) * total_hwm_equity
    )
    daily_budget = Fraction(0) if realized is None else daily * day - max(Fraction(0), -realized)
    drawdown_budget = equity - (1 - drawdown) * hwm_equity
    daily_latch = account.daily_latch or daily_budget <= 0
    if drawdown_budget <= 0 and rest_until is None and flat:
        seconds = _nonnegative(ceilings.values[CeilingKey.DRAWDOWN_REST_S], "drawdown rest")
        if seconds.denominator != 1:
            raise ValueError("drawdown rest must be a whole count of seconds")
        rest_until = now_ns + int(seconds) * _NS_PER_SECOND
    fast_step = min(
        Fraction(steps.fast_for_venue(account.venue).fast),
        _ceiling_fraction(ceilings, CeilingKey.FAST_DAILY_LOSS),
    )
    fast_headroom = fast_step * day - amounts.fast_used
    fast_latch = account.fast_latch or fast_headroom <= 0
    b3 = steps.b3.get(account.venue, B3Steps(daily_loss=step.daily_loss, drawdown=step.drawdown))
    return _PaperVenueCalculation(
        step,
        day,
        equity,
        hwm_equity,
        rest_until,
        daily_budget,
        drawdown_budget,
        daily_latch,
        fast_headroom,
        fast_latch,
        b3,
        total_hwm_equity,
        total_budget,
        realized,
        realized is not None and total_hwm_equity is not None,
        scalar400_exact(fast_step),
    )


def _paper_venue_facts(
    account: PaperVenueAccount,
    amounts: _PaperAmounts,
    ceilings: CeilingView,
    steps: PaperSteps,
    canary: CanaryFacts,
    now_ns: int,
) -> VenueGuardFacts:
    calculation = _paper_venue_calculation(account, amounts, ceilings, steps, now_ns)
    return VenueGuardFacts(
        entry_blocked=(
            not calculation.ready
            or calculation.daily_latch
            or calculation.drawdown_budget <= 0
            or account.total_latch
            or (calculation.total_budget is not None and calculation.total_budget <= 0)
        ),
        block_reasons=(),
        unrestored=not calculation.ready,
        stale=False,
        equity_guard_usd=_paper_wire_money(
            calculation.equity, up=False, exact=_paper_has_cash(account)
        ),
        day_start_equity_usd=_paper_wire_money(
            calculation.day, up=False, exact=_paper_has_cash(account)
        ),
        hwm_nav=_paper_wire_money(
            calculation.hwm_equity / _paper_cash_fraction(account.nav_units),
            up=True,
            exact=_paper_has_cash(account),
        ),
        nav_units=cash_scalar(account.nav_units),
        open_at_risk_usd=_paper_wire_money(
            amounts.at_risk, up=True, exact=_paper_has_cash(account)
        ),
        pending_entries=len(account.pending_entries),
        headroom_daily_usd=_paper_wire_money(
            calculation.daily_budget - amounts.at_risk, up=False, exact=_paper_has_cash(account)
        ),
        headroom_drawdown_usd=_paper_wire_money(
            calculation.drawdown_budget - amounts.at_risk, up=False, exact=_paper_has_cash(account)
        ),
        daily_latch=calculation.daily_latch,
        drawdown_rest_until_ns=calculation.rest_until,
        fast_latch=calculation.fast_latch,
        headroom_fast_usd=_paper_wire_money(
            calculation.fast_headroom, up=False, exact=_paper_has_cash(account)
        ),
        withdrawal_permission=PermissionState.NOT_CONNECTED,
        permission_read_at_ns=None,
        venue_switch=VenueSwitch(state=VenueSwitchState.STARTED, reason="virtual account"),
        steps=calculation.step,
        steps_pending=steps.pending.get(account.venue, StepsPending(daily=None, drawdown=None)),
        b3_steps=calculation.b3,
        positions=amounts.positions,
        funding_reserve_usd=_paper_wire_money(
            amounts.funding, up=True, exact=_paper_has_cash(account)
        ),
        leverage_in_force=MappingProxyType(
            {position.symbol: position.leverage for position in account.positions}
        ),
        canary=canary,
        state_age_ms=0,
        total_hwm_nav=(
            None
            if calculation.total_hwm_equity is None
            else _paper_wire_money(
                calculation.total_hwm_equity / _paper_cash_fraction(account.nav_units),
                up=True,
                exact=_paper_has_cash(account),
            )
        ),
        total_latch=account.total_latch
        or (calculation.total_budget is not None and calculation.total_budget <= 0),
        headroom_total_usd=(
            None
            if calculation.total_budget is None
            else _paper_wire_money(
                calculation.total_budget - amounts.at_risk,
                up=False,
                exact=_paper_has_cash(account),
            )
        ),
        open_count=len(
            {item.symbol for item in account.positions}
            | {item.symbol for item in account.pending_entries}
        ),
        gap_exposure_usd=_paper_wire_money(amounts.gap, up=True, exact=_paper_has_cash(account)),
        headroom_gap_usd=(
            None
            if calculation.total_budget is None
            else _paper_wire_money(
                calculation.total_budget - amounts.gap, up=False, exact=_paper_has_cash(account)
            )
        ),
        realized_day_net_usd=(
            None
            if calculation.realized is None
            else _paper_wire_money(calculation.realized, up=False, exact=_paper_has_cash(account))
        ),
        fast_step=calculation.fast_step,
    )


def _paper_projection(value: object) -> object:
    """Complete semantic projection of the virtual producer's immutable records.

    MappingProxyType is deliberately traversed rather than deep-copied. The
    canonical encoder still rejects unsupported objects and nonfinite numbers;
    this projection never falls back to repr or drops an account field.
    """
    if type(value) is PaperCashAmount:
        return value.projection()
    if is_dataclass(value) and not isinstance(value, type):
        record = {item.name: _paper_projection(getattr(value, item.name)) for item in fields(value)}
        if isinstance(value, PaperVenueAccount):
            # Legacy cuts retain their exact projection; absent facts remain UNKNOWN.
            for name in ("realized_day_pnl_usd", "total_hwm_nav"):
                if getattr(value, name) is None:
                    record.pop(name)
            if not value.total_latch:
                record.pop("total_latch")
        if isinstance(value, PaperSteps) and not value.fast_by_venue:
            record.pop("fast_by_venue")
        return record
    if isinstance(value, Mapping):
        result: dict[str, object] = {}
        for key, item in value.items():
            name = key.value if isinstance(key, StrEnum) else key
            if not isinstance(name, str):
                raise TypeError("a virtual projection mapping key must be text")
            result[name] = _paper_projection(item)
        return result
    if isinstance(value, tuple):
        return tuple(_paper_projection(item) for item in value)
    return value


def paper_guard_snapshot(
    virtual_account: PaperAccount,
    ceilings: CeilingView,
    steps: PaperSteps,
    canary: CanaryFacts | Mapping[VenueId, CanaryFacts] | None,
    *,
    canary_source: CanarySource,
    canary_other_venues: CanaryOtherVenues | None,
) -> tuple[GuardFacts, GuardOrigin]:
    """Atomically bind virtual facts to their book and canonical ledger snapshot.

    The origin describes the producer, not a cryptographic attestation of it.
    Its hash covers the entire PaperAccount, whose ledger semantics differ from
    RiskInputs.accounts. Authenticated LIVE wire records never enter here.
    """
    if not isinstance(virtual_account, PaperAccount):
        raise TypeError("virtual_account must be an explicit PaperAccount")
    if (canary is None) != (canary_source is CanarySource.UNAVAILABLE):
        raise ValueError("the canary source must describe the supplied canary snapshot")
    venues = tuple(
        replace(
            venue,
            pools=tuple(sorted(venue.pools, key=lambda item: item.pool_id)),
            positions=tuple(sorted(venue.positions, key=lambda item: item.symbol)),
            pending_entries=tuple(
                sorted(
                    venue.pending_entries,
                    key=lambda item: (item.symbol, content_hash(_paper_projection(item))),
                )
            ),
        )
        for venue in sorted(virtual_account.venues, key=lambda item: item.venue.value)
    )
    account = replace(virtual_account, venues=venues)
    facts = paper_guard_facts(account, ceilings, steps, canary)
    origin = GuardOrigin(
        book=account.book,
        source=GuardSource.VIRTUAL_ACCOUNT,
        virtual_account_hash=content_hash(_paper_projection(account)),
        canary_source=canary_source,
        canary_other_venues=canary_other_venues,
    )
    return facts, origin


@dataclass(frozen=True, slots=True)
class _PaperEvaluation:
    amounts: Mapping[VenueId, _PaperAmounts]
    venues: Mapping[VenueId, _PaperVenueCalculation]
    total_equity: Fraction
    total_at_risk: Fraction
    reference: Fraction
    gap: Fraction
    day_equity: Fraction
    fast_used: Fraction
    pairs: frozenset[tuple[VenueId, str]]
    total_budget: Fraction
    fast_headroom: Fraction
    open_max: int
    exact_cash: bool
    total_latch: bool


def _paper_evaluate(
    virtual_account: PaperAccount, ceilings: CeilingView, steps: PaperSteps
) -> _PaperEvaluation:
    amount_rows: dict[VenueId, _PaperAmounts] = {}
    venue_rows: dict[VenueId, _PaperVenueCalculation] = {}
    total_equity, total_at_risk, reference, gap = (Fraction(0) for _ in range(4))
    day_equity, fast_used = Fraction(0), Fraction(0)
    pairs: set[tuple[VenueId, str]] = set()
    exact_cash = any(_paper_has_cash(v) for v in virtual_account.venues)
    total_budget, total_latch = Fraction(0), False
    for account in virtual_account.venues:
        amounts = _paper_amounts(account, ceilings)
        calculation = _paper_venue_calculation(
            account, amounts, ceilings, steps, virtual_account.as_of_ns
        )
        amount_rows[account.venue], venue_rows[account.venue] = amounts, calculation
        if calculation.total_budget is not None:
            total_budget += calculation.total_budget
            total_latch = total_latch or calculation.total_budget <= 0
        total_latch = total_latch or account.total_latch
        total_equity += calculation.equity
        total_at_risk += _paper_grid_fraction(amounts.at_risk, up=True, exact=exact_cash)
        reference += _paper_cash_fraction(account.reference_capital_usd)
        gap += _paper_grid_fraction(amounts.gap, up=True, exact=exact_cash)
        day_equity += _paper_cash_fraction(account.day_start_equity_usd)
        fast_used += _paper_grid_fraction(amounts.fast_used, up=True, exact=exact_cash)
        pairs.update((account.venue, position.symbol) for position in account.positions)
        pairs.update((account.venue, entry.symbol) for entry in account.pending_entries)
    fast_headroom = sum((row.fast_headroom for row in venue_rows.values()), Fraction(0))
    open_max = _nonnegative(ceilings.values[CeilingKey.OPEN_POSITIONS], "open positions ceiling")
    if open_max.denominator != 1:
        raise ValueError("the open-position ceiling must be a whole number")
    return _PaperEvaluation(
        MappingProxyType(amount_rows),
        MappingProxyType(venue_rows),
        total_equity,
        total_at_risk,
        reference,
        gap,
        day_equity,
        fast_used,
        frozenset(pairs),
        total_budget,
        fast_headroom,
        int(open_max),
        exact_cash,
        total_latch,
    )


@dataclass(frozen=True, slots=True)
class PaperVenueFinancialLatches:
    daily_latch: bool
    fast_latch: bool
    drawdown_rest_until_ns: int | None
    total_latch: bool = False


@dataclass(frozen=True, slots=True)
class PaperFinancialLatches:
    venues: Mapping[VenueId, PaperVenueFinancialLatches]
    total_latch: bool
    fast_latch_total: bool


def paper_financial_latches(
    virtual_account: PaperAccount, ceilings: CeilingView, steps: PaperSteps
) -> PaperFinancialLatches:
    """PAPER-only transactional status from the same GR1 calculation, no scalar/wire authority."""
    if type(virtual_account) is not PaperAccount or virtual_account.book is not RiskBook.PAPER:
        raise TypeError("native PAPER financial account required")
    _require_type(ceilings, CeilingView, "ceilings")
    _require_type(steps, PaperSteps, "steps")
    result = _paper_evaluate(virtual_account, ceilings, steps)
    return PaperFinancialLatches(
        MappingProxyType(
            {
                v: PaperVenueFinancialLatches(
                    c.daily_latch,
                    c.fast_latch,
                    c.rest_until,
                    next(row.total_latch for row in virtual_account.venues if row.venue is v)
                    or (c.total_budget is not None and c.total_budget <= 0),
                )
                for v, c in result.venues.items()
            }
        ),
        result.total_latch,
        any(row.fast_latch for row in result.venues.values()),
    )


def paper_guard_facts(
    virtual_account: PaperAccount,
    ceilings: CeilingView,
    steps: PaperSteps,
    canary: CanaryFacts | Mapping[VenueId, CanaryFacts] | None,
) -> GuardFacts:
    """GR-1 account facts of one virtual book; accepts no live GuardFacts input.

    The only safe-box state allowed across the non-live boundary is ``canary``.
    No live latch, count, switch, consent, withdrawal read or headroom is copied.
    X_pos comes from the virtual settlement ledger; E_v, A_v (including coin K),
    D_v, H_v, T, F_used, funding, counts and gap headroom are computed here.
    """
    if not isinstance(virtual_account, PaperAccount):
        raise TypeError("virtual_account must be an explicit PaperAccount")
    _require_type(ceilings, CeilingView, "ceilings")
    _require_type(steps, PaperSteps, "steps")
    inactive = CanaryFacts(
        active=False, evidence_venue=None, risk_cap_fraction=None, max_positions_per_venue=0
    )
    if canary is not None and not isinstance(canary, (CanaryFacts, Mapping)):
        raise ValueError("canary must be CanaryFacts, a per-venue map or None")
    evaluation = _paper_evaluate(virtual_account, ceilings, steps)
    venue_facts: dict[VenueId, VenueGuardFacts] = {}
    for account in virtual_account.venues:
        scope_canary = (
            canary.get(account.venue, inactive)
            if isinstance(canary, Mapping)
            else canary or inactive
        )
        if not isinstance(scope_canary, CanaryFacts):
            raise TypeError("a virtual venue canary must be CanaryFacts")
        venue_facts[account.venue] = _paper_venue_facts(
            account,
            evaluation.amounts[account.venue],
            ceilings,
            steps,
            scope_canary,
            virtual_account.as_of_ns,
        )
    return GuardFacts(
        venues=MappingProxyType(venue_facts),
        live_on=False,
        halt=False,
        total_latch=evaluation.total_latch,
        headroom_total_usd=_paper_wire_money(
            evaluation.total_budget - evaluation.total_at_risk,
            up=False,
            exact=evaluation.exact_cash,
        ),
        fast_latch_total=any(row.fast_latch for row in evaluation.venues.values()),
        headroom_fast_total_usd=_paper_wire_money(
            evaluation.fast_headroom, up=False, exact=evaluation.exact_cash
        ),
        sbox_unstable=False,
        open_count=len(evaluation.pairs),
        open_count_max=int(evaluation.open_max),
        steps=steps.fast,
        human_resumes=(),
        registered_authorities=virtual_account.registered_authorities,
        gap_exposure_usd=_paper_wire_money(evaluation.gap, up=True, exact=evaluation.exact_cash),
        headroom_gap_usd=_paper_wire_money(
            evaluation.total_budget - evaluation.gap, up=False, exact=evaluation.exact_cash
        ),
        gap_budget_on=ceilings.gap_budget_on,
        release_suspect=None,
        ceiling_set_sha256=ceilings.sha256,
        consent_id=None,
        facts_seq=virtual_account.facts_seq,
        as_of_ns=virtual_account.as_of_ns,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class _PaperNativeVenueFacts:
    """Native GR1 view: exact NAV operands never enter the SafeBox wire codec."""

    entry_blocked: bool
    block_reasons: tuple[GuardCode, ...]
    unrestored: bool
    stale: bool
    equity_guard_usd: Decimal
    day_start_equity_usd: Decimal
    hwm_nav: Fraction
    nav_units: Fraction
    open_at_risk_usd: Decimal
    pending_entries: int
    headroom_daily_usd: Decimal
    headroom_drawdown_usd: Decimal
    daily_latch: bool
    drawdown_rest_until_ns: int | None
    fast_latch: bool
    headroom_fast_usd: Decimal
    withdrawal_permission: PermissionState
    permission_read_at_ns: int | None
    venue_switch: VenueSwitch
    steps: VenueSteps
    steps_pending: StepsPending
    b3_steps: B3Steps
    positions: tuple[PositionFact, ...]
    funding_reserve_usd: Decimal
    leverage_in_force: Mapping[str, int]
    canary: CanaryFacts
    state_age_ms: int
    total_hwm_nav: Fraction | None = None
    total_latch: bool = False
    headroom_total_usd: Decimal | None = None
    open_count: int | None = None
    gap_exposure_usd: Decimal | None = None
    headroom_gap_usd: Decimal | None = None
    realized_day_net_usd: Decimal | None = None
    fast_step: Decimal | None = None


type PaperNativeVenueFacts = _PaperNativeVenueFacts


def _native_paper_venue_facts(
    account: PaperVenueAccount,
    amounts: _PaperAmounts,
    ceilings: CeilingView,
    steps: PaperSteps,
    canary: CanaryFacts,
    now_ns: int,
) -> _PaperNativeVenueFacts:
    calculation = _paper_venue_calculation(account, amounts, ceilings, steps, now_ns)
    return _PaperNativeVenueFacts(
        entry_blocked=(
            not calculation.ready
            or calculation.daily_latch
            or calculation.drawdown_budget <= 0
            or account.total_latch
            or (calculation.total_budget is not None and calculation.total_budget <= 0)
        ),
        block_reasons=(),
        unrestored=not calculation.ready,
        stale=False,
        equity_guard_usd=_paper_wire_money(
            calculation.equity, up=False, exact=_paper_has_cash(account)
        ),
        day_start_equity_usd=_paper_wire_money(
            calculation.day, up=False, exact=_paper_has_cash(account)
        ),
        hwm_nav=calculation.hwm_equity / _paper_cash_fraction(account.nav_units),
        nav_units=_paper_cash_fraction(account.nav_units),
        open_at_risk_usd=_paper_wire_money(
            amounts.at_risk, up=True, exact=_paper_has_cash(account)
        ),
        pending_entries=len(account.pending_entries),
        headroom_daily_usd=_paper_wire_money(
            calculation.daily_budget - amounts.at_risk, up=False, exact=_paper_has_cash(account)
        ),
        headroom_drawdown_usd=_paper_wire_money(
            calculation.drawdown_budget - amounts.at_risk, up=False, exact=_paper_has_cash(account)
        ),
        daily_latch=calculation.daily_latch,
        drawdown_rest_until_ns=calculation.rest_until,
        fast_latch=calculation.fast_latch,
        headroom_fast_usd=_paper_wire_money(
            calculation.fast_headroom, up=False, exact=_paper_has_cash(account)
        ),
        withdrawal_permission=PermissionState.NOT_CONNECTED,
        permission_read_at_ns=None,
        venue_switch=VenueSwitch(state=VenueSwitchState.STARTED, reason="virtual account"),
        steps=calculation.step,
        steps_pending=steps.pending.get(account.venue, StepsPending(daily=None, drawdown=None)),
        b3_steps=calculation.b3,
        positions=amounts.positions,
        funding_reserve_usd=_paper_wire_money(
            amounts.funding, up=True, exact=_paper_has_cash(account)
        ),
        leverage_in_force=MappingProxyType(
            {position.symbol: position.leverage for position in account.positions}
        ),
        canary=canary,
        state_age_ms=0,
        total_hwm_nav=(
            None
            if calculation.total_hwm_equity is None
            else calculation.total_hwm_equity / _paper_cash_fraction(account.nav_units)
        ),
        total_latch=account.total_latch
        or (calculation.total_budget is not None and calculation.total_budget <= 0),
        headroom_total_usd=(
            None
            if calculation.total_budget is None
            else _paper_wire_money(
                calculation.total_budget - amounts.at_risk,
                up=False,
                exact=_paper_has_cash(account),
            )
        ),
        open_count=len(
            {item.symbol for item in account.positions}
            | {item.symbol for item in account.pending_entries}
        ),
        gap_exposure_usd=_paper_wire_money(amounts.gap, up=True, exact=_paper_has_cash(account)),
        headroom_gap_usd=(
            None
            if calculation.total_budget is None
            else _paper_wire_money(
                calculation.total_budget - amounts.gap, up=False, exact=_paper_has_cash(account)
            )
        ),
        realized_day_net_usd=(
            None
            if calculation.realized is None
            else _paper_wire_money(calculation.realized, up=False, exact=_paper_has_cash(account))
        ),
        fast_step=calculation.fast_step,
    )


@dataclass(frozen=True, slots=True)
class PaperNativeGuardFacts:
    """Source-derived native PAPER GR1 facts, not a source/issuer certificate."""

    source: NativePaperDataSource
    canary: Mapping[VenueId, CanaryFacts] | None
    venues: Mapping[VenueId, _PaperNativeVenueFacts] = field(init=False)
    live_on: bool = field(init=False)
    halt: bool = field(init=False)
    total_latch: bool = field(init=False)
    headroom_total_usd: Decimal = field(init=False)
    fast_latch_total: bool = field(init=False)
    headroom_fast_total_usd: Decimal = field(init=False)
    sbox_unstable: bool = field(init=False)
    open_count: int = field(init=False)
    open_count_max: int = field(init=False)
    steps: GlobalSteps = field(init=False)
    human_resumes: tuple[HumanResume, ...] = field(init=False)
    registered_authorities: Mapping[str, RegisteredAuthority] = field(init=False)
    gap_exposure_usd: Decimal = field(init=False)
    headroom_gap_usd: Decimal = field(init=False)
    gap_budget_on: bool = field(init=False)
    release_suspect: ReleaseSuspect | None = field(init=False)
    ceiling_set_sha256: str = field(init=False)
    consent_id: str | None = field(init=False)
    facts_seq: int = field(init=False)
    as_of_ns: int = field(init=False)

    @property
    def virtual_account_hash(self) -> str:
        from trader_domain.paper_financial import (  # noqa: PLC0415 - pure source dependency
            native_paper_projection,
        )

        return content_hash(
            _paper_projection(native_paper_projection(self.source).cut.account_graph)
        )

    def __post_init__(self) -> None:
        from trader_domain.paper_financial import (  # noqa: PLC0415 - pure source dependency
            native_paper_projection,
        )

        if type(self.source) not in (NativePaperSource, NativePaperSourceV2):
            raise TypeError("native PAPER guard requires its exact same-cut source")
        projection = native_paper_projection(self.source)
        account, policy = projection.cut.account_graph, projection.policy
        canary = None if self.canary is None else dict(self.canary)
        if canary is not None and any(
            type(key) is not VenueId or type(value) is not CanaryFacts
            for key, value in canary.items()
        ):
            raise TypeError("native PAPER canary requires exact per-venue original facts")
        object.__setattr__(self, "source", projection.source)
        object.__setattr__(self, "canary", None if canary is None else MappingProxyType(canary))
        evaluation = _paper_evaluate(account, policy.ceilings, policy.steps)
        inactive = CanaryFacts(
            active=False, evidence_venue=None, risk_cap_fraction=None, max_positions_per_venue=0
        )
        venues = {
            row.venue: _native_paper_venue_facts(
                row,
                evaluation.amounts[row.venue],
                policy.ceilings,
                policy.steps,
                inactive if canary is None else canary.get(row.venue, inactive),
                account.as_of_ns,
            )
            for row in account.venues
        }
        values = {
            "venues": MappingProxyType(venues),
            "live_on": False,
            "halt": False,
            "total_latch": evaluation.total_latch,
            "headroom_total_usd": _paper_wire_money(
                evaluation.total_budget - evaluation.total_at_risk,
                up=False,
                exact=evaluation.exact_cash,
            ),
            "fast_latch_total": any(row.fast_latch for row in evaluation.venues.values()),
            "headroom_fast_total_usd": _paper_wire_money(
                evaluation.fast_headroom, up=False, exact=evaluation.exact_cash
            ),
            "sbox_unstable": False,
            "open_count": len(evaluation.pairs),
            "open_count_max": evaluation.open_max,
            "steps": policy.steps.fast,
            "human_resumes": (),
            "registered_authorities": account.registered_authorities,
            "gap_exposure_usd": _paper_wire_money(
                evaluation.gap, up=True, exact=evaluation.exact_cash
            ),
            "headroom_gap_usd": _paper_wire_money(
                evaluation.total_budget - evaluation.gap, up=False, exact=evaluation.exact_cash
            ),
            "gap_budget_on": policy.ceilings.gap_budget_on,
            "release_suspect": None,
            "ceiling_set_sha256": policy.ceilings.sha256,
            "consent_id": None,
            "facts_seq": account.facts_seq,
            "as_of_ns": account.as_of_ns,
        }
        for name, value in values.items():
            object.__setattr__(self, name, value)


def native_paper_guard_facts(
    source: NativePaperDataSource, canary: Mapping[VenueId, CanaryFacts] | None
) -> PaperNativeGuardFacts:
    """Recompute GR1 from one native PAPER source with explicit canary availability."""
    return PaperNativeGuardFacts(source, canary)


def native_guard_record(facts: PaperNativeGuardFacts) -> JsonObject:
    """Canonical source-driven operands of facts derived by PaperNativeGuardFacts itself.

    The facts were derived from this source and canary when they were constructed; no
    second derivation re-checks them against reflective in-process mutation
    (SIMPLIFY-SELF-TAMPER-FENCES-20261119). native_guard_from_record still rederives a
    stored record and refuses one that is not its canonical original.
    """
    if type(facts) is not PaperNativeGuardFacts:
        raise TypeError("an exact native PAPER guard is required")
    return plain_object(
        {
            "version": facts.source.version,
            "source": facts.source.model_dump(),
            "canary": None if facts.canary is None else _paper_projection(facts.canary),
        }
    )


def native_guard_from_record(record: JsonObject) -> PaperNativeGuardFacts:
    """Restore and rederive only the explicit native PAPER record version."""
    if (
        set(record) != {"version", "source", "canary"}
        or type(record["version"]) is not int
        or record["version"] not in (1, 2)
    ):
        raise ValueError("native PAPER guard record shape/version differs")
    source: NativePaperDataSource = (
        NativePaperSource.model_validate(record["source"], strict=True)
        if record["version"] == 1
        else NativePaperSourceV2.model_validate(record["source"], strict=True)
    )
    raw = record["canary"]
    canary = None
    if raw is not None:
        if type(raw) is not dict:
            raise ValueError("native PAPER canary record is not a per-venue object")
        canary = {}
        for key, value in raw.items():
            if type(value) is not dict or set(value) != {
                "active",
                "evidence_venue",
                "risk_cap_fraction",
                "max_positions_per_venue",
            }:
                raise ValueError("native PAPER canary shape differs")
            evidence, risk = value["evidence_venue"], value["risk_cap_fraction"]
            if risk is not None and type(risk) is not str:
                raise ValueError("native PAPER canary risk must retain canonical decimal text")
            active, count = value["active"], value["max_positions_per_venue"]
            if (
                type(active) is not bool
                or type(count) is not int
                or (evidence is not None and type(evidence) is not str)
            ):
                raise ValueError("native PAPER canary native field types differ")
            canary[VenueId(key)] = CanaryFacts(
                active=active,
                evidence_venue=None if evidence is None else VenueId(evidence),
                risk_cap_fraction=None if risk is None else Decimal(risk),
                max_positions_per_venue=count,
            )
    facts = native_paper_guard_facts(source, canary)
    if native_guard_record(facts) != record:
        raise ValueError("native PAPER guard record is not its canonical original")
    return facts


def guard_snapshot_hash(facts: GuardFacts | PaperNativeGuardFacts) -> str:
    """Keep the original wire hash; native PAPER uses its explicit source record."""
    if type(facts) is PaperNativeGuardFacts:
        return content_hash(native_guard_record(facts))
    return sha256(encode(facts)).hexdigest()
