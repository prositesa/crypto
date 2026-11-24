"""The Bybit, OKX and Kraken rows of the liquidation estimate (L0): how each venue's ISOLATED
margin and the tier of a position make the line whose root is the liquidation price.

Owner document: the multi-venue plan of 2026-10-16, section 4.4 "Liquidation estimates" (both rows
    are ESTIMATE until Phase 5 compares them with the venue's own ``liqPrice`` / ``liqPx`` within
    0.5% after every fill, hand-off H5-07); the Phase 4 plan of 2026-10-15, P4 AMENDMENT 5 (task
    R4: "R4 implements the Binance rows as planned and the Bybit and OKX rows of 4.4, marked
    ESTIMATE") and P4 AMENDMENT 10 (the KRAKEN_PF row); the Kraken plan of 2026-10-16
    (.cache/kr-design/PLAN.md section 4.4, "Kraken-specific risk rows", and task KR1).
Filled in: Phase 4 (AR-P-04), task R4; Kraken task KR1 added the KRAKEN_PF row
    (``kraken_isolated_line``) and ``isolated_line``, the one table that names the row of each
    margin model. ``risk_money.liquidation_price`` is the one caller: it finds the tier, solves the
    line, iterates and rounds to the tick exactly as for the other rows.

Every isolated LINEAR formula of the three venues has one shape. With ``Q`` the position in the
base asset, ``EP`` the entry price, ``side`` +1 for a long and -1 for a short, ``C`` the collateral
of the line and ``m`` its rate::

    LP = (Q x EP - side x C) / (Q x (1 - side x m))

* BYBIT_LINEAR (help centre, read through the bybit.kz mirror; ESTIMATE), the venue's own text:
  ``Long LP = [EP Q - EP Q / L - Extra / (1 - f) - MMded] / [Q - Q MMR]`` and ``Short LP = [EP Q +
  EP Q / L + Extra / (1 + f) + MMded] / [Q + Q MMR]``. So ``C = IM + Extra / (1 - side f) + MMded``
  and ``m = MMR``, where IM = EP Q / L is the position's isolated margin at open, Extra the margin
  added after it, f the taker fee rate and MMded the tier's maintenance deduction (its ``cum``).
  The tiers are the venue's risk limits, on a NOTIONAL basis. With no extra margin this is the
  USD-M formula with the isolated wallet IM.
* OKX_SWAP (help page "futures-pnl-calculation-rules"; ESTIMATE), the venue's own text:
  ``Long = (margin - ctVal n avgPx) / (ctVal n (mmr + f - 1))`` and ``Short = (margin + ctVal n
  avgPx) / (ctVal n (mmr + f + 1))``. So ``Q = ctVal x n`` (n contracts), ``C = margin`` and ``m =
  mmr + f``: the closing fee is part of the rate. The tiers are the venue's position tiers, on a
  QUANTITY basis in contracts, and they have NO maintenance deduction: a tier with a non-zero
  ``cum`` has no OKX line (the estimate is then CALC_FAILURE, never a guess).
* KRAKEN_PF (Kraken plan 4.4; ESTIMATE until P5 H5-07 compares it with the open_positions feed's
  liquidation_threshold within 0.5%): ``C = isolated margin + extra`` and ``m = mmr_band +
  f_taker``, so ``long LP = (Q EP - C) / (Q (1 - m))`` and ``short LP = (Q EP + C) / (Q (1 +
  m))``. The tiers are the instrument's margin levels on a USD NOTIONAL basis
  (``numNonContractUnits``; ``risk_money`` refuses a table of another basis for this row) and they
  have NO deduction: a tier with a non-zero ``cum`` has no Kraken line (CALC_FAILURE). Partial
  liquidation starts at maintenance (DOC Liquidation FAQ), so the line is conservative. COMPUTED
  golden: long 0.0006 BTC at 81,871.5, L 5, C 9.8246, m 0.0055 gives LP about 65,859.

All three are ISOLATED only (the program never uses cross margin on these venues, multi-venue
decision Q7). Exact rationals throughout; no I/O, no clock, no float.
"""

from collections.abc import Callable
from decimal import Decimal
from fractions import Fraction
from types import MappingProxyType
from typing import Final, Self

from pydantic import BaseModel, ConfigDict, model_validator

from trader_domain.exchange_models import PositionDirection
from trader_domain.risk_inputs import BracketTier
from trader_domain.risk_records import ExactDecimal
from trader_domain.venues import MarginModel

type TierLine = tuple[Fraction, Fraction]
"""The collateral ``C`` and the rate ``m`` of one tier's liquidation line, exactly."""

_SIGNS: Final = {PositionDirection.LONG: 1, PositionDirection.SHORT: -1}


class VenueMarginTerms(BaseModel):
    """What only the Bybit, OKX and Kraken rows read (multi-venue plan 4.4; Kraken plan 4.4).

    ``taker_fee_rate`` is the f of the three formulas: the venue's taker rate of the account, from
    the fee source of the venue, never a default (RK-43). A taker fee is never a rebate, so it lies
    in [0, 1). ``extra_margin`` is the margin added to the position after its open (Bybit's Extra;
    for OKX and Kraken a part of the position's margin): zero for every estimate before a fill,
    because the program never adds margin to a position (hand-off H5-07).
    """

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    taker_fee_rate: ExactDecimal
    extra_margin: ExactDecimal

    @model_validator(mode="after")
    def _ranges(self) -> Self:
        if not Decimal(0) <= self.taker_fee_rate < 1:
            raise ValueError("a taker fee rate lies in [0, 1)")
        if self.extra_margin < 0:
            raise ValueError("the extra margin is zero or more")
        return self


def _sign(side: object) -> int:
    if not isinstance(side, PositionDirection) or side not in _SIGNS:
        raise ValueError("a side is LONG or SHORT")
    return _SIGNS[side]


def bybit_isolated_line(
    side: PositionDirection, margin: Fraction, tier: BracketTier, terms: VenueMarginTerms
) -> TierLine:
    """The BYBIT_LINEAR line of ``tier`` (ESTIMATE): ``C = margin + Extra / (1 - side f) + MMded``
    and ``m = MMR``, with ``margin`` the position's isolated margin at open (IM = EP Q / L).

    Raises:
        ValueError: ``side`` is FLAT.
    """
    sign = _sign(side)
    fee = Fraction(terms.taker_fee_rate)
    collateral = margin + Fraction(terms.extra_margin) / (1 - sign * fee) + Fraction(tier.cum)
    return collateral, Fraction(tier.maint_margin_ratio)


def okx_isolated_line(
    side: PositionDirection, margin: Fraction, tier: BracketTier, terms: VenueMarginTerms
) -> TierLine | None:
    """The OKX_SWAP line of ``tier`` (ESTIMATE): ``C = margin + extra margin`` and ``m = mmr + f``;
    None when the tier carries a maintenance deduction, which the OKX formula does not have.

    Raises:
        ValueError: ``side`` is FLAT.
    """
    _sign(side)
    if tier.cum != 0:
        return None
    collateral = margin + Fraction(terms.extra_margin)
    return collateral, Fraction(tier.maint_margin_ratio) + Fraction(terms.taker_fee_rate)


def kraken_isolated_line(
    side: PositionDirection, margin: Fraction, tier: BracketTier, terms: VenueMarginTerms
) -> TierLine | None:
    """The KRAKEN_PF line of ``tier`` (ESTIMATE, Kraken plan 4.4): ``C = margin + extra margin``
    and ``m = mmr + f``, with ``margin`` the position's isolated margin at open (EP Q / L) and f
    the taker fee rate; None when the tier carries a maintenance deduction, which Kraken's margin
    levels do not have.

    Raises:
        ValueError: ``side`` is FLAT.
    """
    _sign(side)
    if tier.cum != 0:
        return None
    collateral = margin + Fraction(terms.extra_margin)
    return collateral, Fraction(tier.maint_margin_ratio) + Fraction(terms.taker_fee_rate)


type _Line = Callable[[PositionDirection, Fraction, BracketTier, VenueMarginTerms], TierLine | None]

_LINES: Final[MappingProxyType[MarginModel, _Line]] = MappingProxyType(
    {
        MarginModel.BYBIT_LINEAR: bybit_isolated_line,
        MarginModel.OKX_SWAP: okx_isolated_line,
        MarginModel.KRAKEN_PF: kraken_isolated_line,
    }
)
"""The isolated line of each margin model that has a venue row here (the Binance rows are
``risk_money``'s own)."""
LINE_MODELS: Final = frozenset(_LINES)
"""The margin models whose line lives here."""


def isolated_line(
    model: MarginModel,
    side: PositionDirection,
    margin: Fraction,
    tier: BracketTier,
    terms: VenueMarginTerms,
) -> TierLine | None:
    """The line of ``tier`` on the row of ``model`` (``_LINES``); None when the row cannot use the
    tier.

    Raises:
        ValueError: ``model`` has no venue row here, or ``side`` is FLAT.
    """
    line = _LINES.get(model)
    if line is None:
        raise ValueError(f"no venue liquidation row for {model}")
    return line(side, margin, tier, terms)
