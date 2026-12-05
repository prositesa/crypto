"""Position management (L0): PM-1's liquidation facts bound to Phase 4's liquidation function,
and the recompute after a funding settlement (mutation M10-43).

Owner document: the Phase 10-11 plan of 2026-10-15 (.cache/p10-design/PLAN.md), task OP15: PM-1
    ("P4's liquidation function is injected; no second product formula"), the tests' isolated
    funding drift golden, mutation M10-43 ("no liquidation recompute after funding") and "Must
    NOT: compute liquidation with a second product formula"; the Phase 4 plan, AMENDMENTS 6 and
    7 (the liquidation lies at least B stop distances BEYOND the stop; isolated margin only).
Filled in: Phase 11 (AR-P-11), task OP15: the binding ``manage_eval`` names as not bound yet.

What is bound, and to what:

* The liquidation PRICE is ``risk_money.liquidation_price`` (Phase 4 task R4), called with the
  position's own margin inputs and ``cross=None`` (AMENDMENT 7: ISOLATED only). Nothing here
  evaluates a liquidation formula, a tier or a rounding: the price of ``LiquidationFacts`` is
  the ``price`` of that function's ``LiquidationEstimate``, unchanged.
* The BUFFER is Phase 4's futures rule: the liquidation price lies at least ``B`` stop distances
  beyond the stop, ``B`` being the buffer BEYOND the stop of ``risk_ceilings.fence_leverage``
  (``buffer_beyond_stop``, the guard's bound) and of ``risk_sizing.liquidation_requirement``
  (its first term ``(B + 1) x d_x`` from the entry), and the same B as the cash-margin law
  ``risk_cash.margin_buffer_ok`` ("the futures rule with the same B"). Phase 4 applies it with
  ``B = max(risk.limits.min_liq_buffer_ratio, the guard ceiling LIQ_BUFFER_MULT)``
  (``risk_evaluate``, ``risk_verify``); the caller passes that B as ``buffer_ratio``. PM-1 reads
  a price distance, so the buffer is ``B x d_stop`` with ``d_stop = |P_e - S_0|``, the distance
  of the stop fixed at entry (the R of ``manage_eval``): ``s (S - LP) >= B x d_stop`` is exactly
  ``margin_buffer_ok`` at the entry price (LP at least ``(B + 1) x d_stop`` from the entry). The
  distance stays the one of the entry stop when the stop is tightened later, so a tightening
  never shrinks the buffer (a buffer taken from the stop in force would fall to zero at
  break-even).
* The estimate's status is never turned into a price. PRICE gives facts. NONE (never
  liquidated), IMMEDIATE (under maintenance at every price) and CALC_FAILURE give NO facts: the
  reading carries the estimate so the caller sees which. PM-1 then holds with
  ``HoldNote.LIQUIDATION_UNKNOWN``; ``decide_manage`` has no input for IMMEDIATE, so the caller
  of an IMMEDIATE reading must act on the status itself (``LiquidationReading.immediate``).

The recompute after funding (M10-43): a funding settlement that moves the isolated wallet moves
the liquidation price, so the facts of the evaluation after it are computed again from the new
wallet (``liquidation_after_funding``), never carried over. Whether a venue debits funding from
the isolated wallet is NOT settled (plan section "Open", line 2429: the funding FAQ does not
name the margin mode and the user-data-stream page implies the isolated wallet moves; it stays
open until Phase 5 reads ``positionRisk`` before and after one funding time). So nothing here
derives the wallet change from a rate: ``wallet_delta`` is the measured change of the wallet the
Phase 4 row reads (negative when the position paid), supplied by the caller, and zero is a valid
answer. Management never adds margin (PM-1): the delta is a settlement the venue made, not an
action of the program.

No I/O, no clock, no float; every number is a Decimal and the one product made here is exact.
"""

from dataclasses import dataclass, replace
from decimal import Context, Decimal, DivisionByZero, Inexact, InvalidOperation, Overflow
from typing import Final

from trader_domain.exchange_models import DECIMAL_MAX_DIGITS, PositionDirection
from trader_domain.manage_eval import side_sign
from trader_domain.manage_vocab import LiquidationFacts, ManageFacts
from trader_domain.risk_inputs import BracketTable
from trader_domain.risk_money import LiquidationEstimate, LiquidationStatus, liquidation_price
from trader_domain.venue_liquidation import VenueMarginTerms
from trader_domain.venues import MarginModel

MIN_BUFFER_RATIO: Final = Decimal(1)
"""``buffer_ratio`` lies strictly above this: the technical range of
``risk.limits.min_liq_buffer_ratio`` (``risk_limits.BufferRatio``, above 1), and Phase 4 takes
the larger of that limit and the guard's ceiling, so its B is never at or below 1."""

_EXACT: Final = Context(
    prec=10 * DECIMAL_MAX_DIGITS, traps=[InvalidOperation, DivisionByZero, Overflow, Inexact]
)
"""The one Decimal context of this module, never the global one: it traps ``Inexact``, so the
buffer is the exact product or an error."""


def _decimal(value: object, what: str) -> Decimal:
    if not isinstance(value, Decimal) or not value.is_finite():
        raise ValueError(f"{what} must be a finite Decimal")
    return value


def _positive(value: object, what: str) -> Decimal:
    number = _decimal(value, what)
    if number <= 0:
        raise ValueError(f"{what} must be above zero")
    return number


def liquidation_buffer(
    *, side: PositionDirection, entry_price: Decimal, entry_stop: Decimal, buffer_ratio: Decimal
) -> Decimal:
    """PM-1's buffer as a price distance: ``B x |P_e - S_0|`` (Phase 4's futures rule, the module
    docstring), exactly.

    Raises:
        ValueError: a FLAT side, a price or a stop not above zero, a stop that is not on the loss
            side of the entry, a ``buffer_ratio`` not above ``MIN_BUFFER_RATIO``.
    """
    sign = side_sign(side)
    entry = _positive(entry_price, "the entry price")
    stop = _positive(entry_stop, "the entry stop")
    ratio = _decimal(buffer_ratio, "the buffer ratio")
    if ratio <= MIN_BUFFER_RATIO:
        raise ValueError("the buffer ratio lies above 1 (risk.limits.min_liq_buffer_ratio)")
    distance = _EXACT.multiply(Decimal(sign), _EXACT.subtract(entry, stop))
    if distance <= 0:
        raise ValueError("the entry stop lies on the loss side of the entry")
    return _EXACT.multiply(ratio, distance)


@dataclass(frozen=True, slots=True, kw_only=True)
class MarginInputs:
    """The margin inputs of one open ISOLATED position, as ``risk_money.liquidation_price`` takes
    them, plus what the buffer needs.

    ``table``, ``model``, ``side``, ``quantity``, ``entry_price``, ``contract_size``,
    ``contract_value``, ``tick`` and ``venue_terms`` are that function's arguments of the same
    name and are checked by it. ``isolated_wallet`` is its ``wallet``: the isolated wallet of the
    position on the Binance rows, the isolated margin on the venue rows; it is the value a
    funding settlement changes. ``entry_stop`` is the stop fixed at entry (``ExitProfile.stop``)
    and ``buffer_ratio`` Phase 4's B (``liquidation_buffer``).
    """

    table: BracketTable
    model: MarginModel
    side: PositionDirection
    quantity: Decimal
    entry_price: Decimal
    isolated_wallet: Decimal
    contract_size: Decimal | None
    contract_value: Decimal | None
    tick: Decimal
    venue_terms: VenueMarginTerms | None
    entry_stop: Decimal
    buffer_ratio: Decimal

    def __post_init__(self) -> None:
        """The wallet a finite Decimal and the buffer computable; Phase 4's function checks the
        rest when it is called."""
        _decimal(self.isolated_wallet, "the isolated wallet")
        liquidation_buffer(
            side=self.side,
            entry_price=self.entry_price,
            entry_stop=self.entry_stop,
            buffer_ratio=self.buffer_ratio,
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class LiquidationReading:
    """One reading of the binding: Phase 4's ``estimate`` and the PM-1 ``facts`` made of it, which
    exist exactly when the estimate has a price."""

    estimate: LiquidationEstimate
    facts: LiquidationFacts | None

    def __post_init__(self) -> None:
        """Facts exactly for a PRICE, carrying that price."""
        estimate: object = self.estimate
        if not isinstance(estimate, LiquidationEstimate):
            raise TypeError("the estimate is a LiquidationEstimate")
        if (self.facts is not None) != (self.estimate.status is LiquidationStatus.PRICE):
            raise ValueError("liquidation facts exist exactly for the PRICE status")
        if self.facts is not None and self.facts.price != self.estimate.price:
            raise ValueError("the liquidation facts carry the estimate's price")

    @property
    def immediate(self) -> bool:
        """True when the position is under maintenance at every price: no PM-1 facts exist for it,
        the caller acts on this."""
        return self.estimate.status is LiquidationStatus.IMMEDIATE


def liquidation_reading(inputs: MarginInputs) -> LiquidationReading:
    """The PM-1 facts of an open isolated position: the price of ``risk_money.liquidation_price``
    and the buffer ``B x d_stop``; no facts when the estimate has no price (NONE, IMMEDIATE,
    CALC_FAILURE: never a price made up here).

    Raises:
        ValueError: what ``risk_money.liquidation_price`` refuses in its arguments.
    """
    estimate = liquidation_price(
        inputs.table,
        model=inputs.model,
        side=inputs.side,
        quantity=inputs.quantity,
        entry_price=inputs.entry_price,
        wallet=inputs.isolated_wallet,
        contract_size=inputs.contract_size,
        contract_value=inputs.contract_value,
        tick=inputs.tick,
        cross=None,
        venue_terms=inputs.venue_terms,
    )
    if estimate.price is None:
        return LiquidationReading(estimate=estimate, facts=None)
    buffer = liquidation_buffer(
        side=inputs.side,
        entry_price=inputs.entry_price,
        entry_stop=inputs.entry_stop,
        buffer_ratio=inputs.buffer_ratio,
    )
    return LiquidationReading(
        estimate=estimate, facts=LiquidationFacts(price=estimate.price, buffer=buffer)
    )


def after_funding(inputs: MarginInputs, *, wallet_delta: Decimal) -> MarginInputs:
    """The margin inputs after a funding settlement changed the isolated wallet by
    ``wallet_delta`` (negative when the position paid; zero when the venue took the funding from
    elsewhere), exactly. Nothing else changes: a settlement is not a fill.

    Raises:
        ValueError: ``wallet_delta`` is not a finite Decimal.
    """
    delta = _decimal(wallet_delta, "the wallet change")
    return replace(inputs, isolated_wallet=_EXACT.add(inputs.isolated_wallet, delta))


@dataclass(frozen=True, slots=True, kw_only=True)
class FundingRecompute:
    """What a funding settlement leaves: the margin ``inputs`` in force after it and the fresh
    ``reading`` computed from them."""

    inputs: MarginInputs
    reading: LiquidationReading


def liquidation_after_funding(inputs: MarginInputs, *, wallet_delta: Decimal) -> FundingRecompute:
    """M10-43: the liquidation facts after a funding settlement, computed again by Phase 4's
    function from the changed wallet; the reading of before the settlement is never reused.

    Raises:
        ValueError: as ``after_funding`` and ``liquidation_reading``.
    """
    settled = after_funding(inputs, wallet_delta=wallet_delta)
    return FundingRecompute(inputs=settled, reading=liquidation_reading(settled))


def with_liquidation(facts: ManageFacts, reading: LiquidationReading) -> ManageFacts:
    """``facts`` with the liquidation facts of ``reading`` (None when the estimate has no price),
    so the next ``decide_manage`` evaluates PM-1 on this reading."""
    return replace(facts, liquidation=reading.facts)
