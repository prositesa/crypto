"""Settlement assets, the aggregate unit and the USD/USDT basis state (L0).

Owner document: the fourth-exchange plan of 2026-10-16 (.cache/kr-design/PLAN.md section 4.4
    "Money math across USD and USDT", rule 8 of section 5.1 and task KR1) and the Phase 4 plan's
    AMENDMENT 10 (.cache/p4-design/PLAN.md, "every aggregate sum passes through
    trader_domain.settlement.to_aggregate_unit").
Filled in: task KR1 of that plan (the vocabulary, the conversion and the basis state). Its task
    KR12 routes the aggregate sums through ``to_aggregate_unit``; nothing here sums a book.

The aggregate unit is USDT, so the venues settled in USDT stay byte-identical: a USDT amount is
returned exactly as given (a USDC amount too, the status quo the Phase 4 owners have not changed:
Phase 4 AMENDMENT 10, "USDC pools ... still count USDC as USDT"). Only a USD amount converts, with
``p`` the price of one USDT in USD (``SettlementQuote.usdt_usd``):

* ``conv(x)`` for equity is ``x x min(1, 1/p)``; for exposure and loss ``x x max(1, 1/p)``, so a
  move of ``p`` can only make the aggregate view more cautious (``FxRole``). The reference capital
  R (REFERENCE) and a deposit, withdrawal or activation (FLOW) take the EQUITY factor, so a flow is
  NAV-neutral (the multi-venue NavLedger law, plan check MVP-6).
* A quote older than ``risk.inv.settlement.quote_max_age_ms``, from the future, or missing, is not
  fresh: the factor is then the worse of the worst case within the basis limit ``b``
  (``risk.limits.settlement.max_usdt_usd_basis``) and the factor at ``p_last``, the last fresh
  quote: equity ``x x min(1/(1+b), min(1, 1/p_last))``, exposure and loss ``x x max(1/(1-b),
  max(1, 1/p_last))`` (with no ``p_last``, the worst case alone). This factor is for approvals and
  new-risk headroom only; trips and FLATTEN are judged at ``p_last`` (task KR12).
* A converted amount is rounded once to ``MONEY_QUANTUM``: down for EQUITY, REFERENCE and FLOW,
  up for EXPOSURE and LOSS (each toward caution, the house rule of ``risk_money``).

The basis state (``basis_state``) is the hysteresis of section 4.4, one level at a time. With
``d = |1 - p|`` at a fresh quote: EXTREME at ``d >= b``, TWO_LEG_BLOCKED at ``d >=
risk.limits.settlement.two_leg_max_basis``, else OK; a level is entered at once. A held level
clears only after ``risk.inv.settlement.clear_s`` of ``d`` below HALF its entering limit (EXTREME
below ``b / 2`` to TWO_LEG_BLOCKED, TWO_LEG_BLOCKED below ``two_leg_max_basis / 2`` to OK: 0.01 and
0.005 at the defaults); the clear clock restarts whenever ``d`` is at or above the half, and on a
stale quote. A stale or missing quote gives UNKNOWN for that call, and the held level is kept, so
UNKNOWN returns to the state held before staleness, with its hysteresis.

Rule 8 of the plan: no code adds an amount of one settlement asset to an amount of another except
through ``to_aggregate_unit``; the static rule SET-1 of tests/architecture/test_risk_static.py
holds every L0 risk and venue module to it (this module is the one place that may). No I/O, no
clock (the moment is ``now_ms``, given), no configuration value (``SettlementLimits.from_values``
reads each key by its exact name), no float: exact rationals inside.
"""

import math
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Context, Decimal, DivisionByZero, Inexact, InvalidOperation
from enum import StrEnum
from fractions import Fraction
from types import MappingProxyType
from typing import Annotated, Final, Self

from pydantic import BaseModel, ConfigDict, Field, StrictInt, StrictStr, model_validator

from trader_domain.contract_family import COIN_VALUE_QUANTUM
from trader_domain.market_models import MAX_INT64
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_records import ExactDecimal

__all__ = [
    "AGGREGATE_ASSET",
    "CLEAR_S_KEY",
    "MAX_BASIS_KEY",
    "MONEY_QUANTUM",
    "QUOTE_MAX_AGE_KEY",
    "SETTLEMENT_KEYS",
    "SETTLEMENT_LIMIT_KEYS",
    "SETTLEMENT_METHOD_KEYS",
    "TWO_LEG_MAX_BASIS_KEY",
    "BasisReading",
    "BasisState",
    "FxRole",
    "SettlementAsset",
    "SettlementLimits",
    "SettlementQuote",
    "basis_ordering_broken",
    "basis_state",
    "entry_code",
    "fx_factor",
    "quote_is_fresh",
    "to_aggregate_unit",
    "two_leg_code",
]


class SettlementAsset(StrEnum):
    """The assets a venue settles its futures in (plan 4.4). USDT is the aggregate unit."""

    USDT = "USDT"
    USDC = "USDC"
    USD = "USD"


AGGREGATE_ASSET: Final = SettlementAsset.USDT
"""The unit of every aggregate sum: the three USDT venues stay byte-identical (plan MVP-7)."""


class FxRole(StrEnum):
    """What a converted amount is, which fixes the side of caution of its factor (plan 4.4).

    EQUITY: an equity or a balance, ``min(1, 1/p)``. EXPOSURE: a notional or a price exposure,
    ``max(1, 1/p)``. LOSS: a loss or a requirement, ``max(1, 1/p)``. REFERENCE: the reference
    capital R, and FLOW: a deposit, a withdrawal or an activation, both at the EQUITY factor,
    so a flow
    changes R and E alike and never NAV, drawdown or R - E (plan MVP-6).
    """

    EQUITY = "EQUITY"
    EXPOSURE = "EXPOSURE"
    LOSS = "LOSS"
    REFERENCE = "REFERENCE"
    FLOW = "FLOW"


_DOWN_ROLES: Final = frozenset({FxRole.EQUITY, FxRole.REFERENCE, FxRole.FLOW})
"""The roles that take the EQUITY factor and are rounded down."""
_ONE_TO_ONE: Final = frozenset({SettlementAsset.USDT, SettlementAsset.USDC})
"""The assets counted 1:1 in the aggregate unit (USDC: the status quo, module docstring)."""

MONEY_QUANTUM: Final = COIN_VALUE_QUANTUM
"""A converted amount is kept to 8 decimals, the quantum of ``risk_money.MONEY_QUANTUM``."""

# --- the keys (their classes, defaults and ranges live in the configuration registry) ----------
MAX_BASIS_KEY: Final = "risk.limits.settlement.max_usdt_usd_basis"
"""The basis ``b`` at which the state is EXTREME and the worst case of a stale quote (class H)."""
TWO_LEG_MAX_BASIS_KEY: Final = "risk.limits.settlement.two_leg_max_basis"
"""The basis at which a new mixed two-leg plan is refused (TWO_LEG_BLOCKED; class H)."""
QUOTE_MAX_AGE_KEY: Final = "risk.inv.settlement.quote_max_age_ms"
"""The oldest quote that is fresh, in ms (class C)."""
CLEAR_S_KEY: Final = "risk.inv.settlement.clear_s"
"""How long the basis stays below the half of a held level before it clears one level (class C)."""
SETTLEMENT_LIMIT_KEYS: Final = (MAX_BASIS_KEY, TWO_LEG_MAX_BASIS_KEY)
"""The two hard limits (``risk.limits.settlement.*``), held outside the hashed limit set."""
SETTLEMENT_METHOD_KEYS: Final = (QUOTE_MAX_AGE_KEY, CLEAR_S_KEY)
"""The two method constants (``risk.inv.settlement.*``)."""
SETTLEMENT_KEYS: Final = MappingProxyType(
    {
        MAX_BASIS_KEY: "max_usdt_usd_basis",
        TWO_LEG_MAX_BASIS_KEY: "two_leg_max_basis",
        QUOTE_MAX_AGE_KEY: "quote_max_age_ms",
        CLEAR_S_KEY: "clear_s",
    }
)
"""Every settlement key and the ``SettlementLimits`` field that holds it."""

MAX_BASIS_LOW: Final = Decimal("0.005")
MAX_BASIS_HIGH: Final = Decimal("0.05")
"""The technical range of ``b`` (task KR1: 0.005 to 0.05)."""

_EXACT: Final = Context(prec=400, traps=[InvalidOperation, DivisionByZero, Inexact])
"""The context of the one rounding (traps ``Inexact``: a count of quanta is exact)."""
_ZERO: Final = Fraction(0)
_ONE: Final = Fraction(1)
_HALF: Final = Fraction(1, 2)
_MS_PER_S: Final = 1000


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)


class SettlementQuote(_Model):
    """The price of one USDT in USD (``usdt_usd``, above zero), where it was read (``source``, a
    short label such as the feed's name) and when (``as_of_ms``, ms UTC of the exchange-corrected
    clock)."""

    usdt_usd: ExactDecimal
    source: Annotated[StrictStr, Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_.:-]+$")]
    as_of_ms: Annotated[StrictInt, Field(ge=0, le=MAX_INT64)]

    @model_validator(mode="after")
    def _a_price(self) -> Self:
        if self.usdt_usd <= 0:
            raise ValueError("the USDT price in USD lies above zero")
        return self


def basis_ordering_broken(values: Mapping[str, object]) -> bool:
    """True when the two-leg basis limit exceeds the EXTREME basis limit (key name -> value; task
    KR1: "at most the first"): the one definition the registry and ``SettlementLimits`` apply. A
    rule whose keys do not both hold finite Decimals is not judged here (the registry checks the
    types first)."""
    two_leg, extreme = values.get(TWO_LEG_MAX_BASIS_KEY), values.get(MAX_BASIS_KEY)
    if not isinstance(two_leg, Decimal) or not isinstance(extreme, Decimal):
        return False
    if not two_leg.is_finite() or not extreme.is_finite():
        return False
    return two_leg > extreme


class SettlementLimits(_Model):
    """The four settlement values (``SETTLEMENT_KEYS``), from the composition root.

    ``max_usdt_usd_basis`` is ``b`` (0.005 to 0.05); ``two_leg_max_basis`` lies in (0, 0.05] and is
    at most ``b`` (the registry refuses the same contradiction); ``quote_max_age_ms`` and
    ``clear_s`` are whole numbers of at least 1.
    """

    max_usdt_usd_basis: ExactDecimal
    two_leg_max_basis: ExactDecimal
    quote_max_age_ms: Annotated[StrictInt, Field(ge=1, le=MAX_INT64)]
    clear_s: Annotated[StrictInt, Field(ge=1, le=MAX_INT64)]

    @model_validator(mode="after")
    def _ranges(self) -> Self:
        if not MAX_BASIS_LOW <= self.max_usdt_usd_basis <= MAX_BASIS_HIGH:
            raise ValueError("max_usdt_usd_basis lies in [0.005, 0.05]")
        if not 0 < self.two_leg_max_basis <= MAX_BASIS_HIGH:
            raise ValueError("two_leg_max_basis lies in (0, 0.05]")
        if basis_ordering_broken(
            {MAX_BASIS_KEY: self.max_usdt_usd_basis, TWO_LEG_MAX_BASIS_KEY: self.two_leg_max_basis}
        ):
            raise ValueError("two_leg_max_basis must not exceed max_usdt_usd_basis")
        return self

    @classmethod
    def from_values(cls, values: Mapping[str, object]) -> Self:
        """The limits from registry values (key name -> value), each read by its exact name;
        other keys are ignored.

        Raises:
            ValueError: a settlement key is missing (nothing is defaulted) or a value is out of
                range.
        """
        missing = [key for key in SETTLEMENT_KEYS if key not in values]
        if missing:
            raise ValueError("settlement keys missing: " + ", ".join(missing))
        return cls.model_validate({field: values[key] for key, field in SETTLEMENT_KEYS.items()})


# ---------------------------------------------------------------------------------------------
# The conversion
# ---------------------------------------------------------------------------------------------


def _time(value: object, what: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or not 0 <= value <= MAX_INT64:
        raise ValueError(f"{what} is an integer number of ms, 0 or more")
    return value


def _limits(value: object) -> SettlementLimits:
    if not isinstance(value, SettlementLimits):
        raise TypeError("the settlement limits are a SettlementLimits")
    return value


def _quote(value: object) -> SettlementQuote | None:
    if value is not None and not isinstance(value, SettlementQuote):
        raise ValueError("a quote is a SettlementQuote or None")
    return value


def _price(value: object, what: str) -> Fraction | None:
    if value is None:
        return None
    if not isinstance(value, Decimal) or not value.is_finite() or value <= 0:
        raise ValueError(f"{what} is a finite Decimal above zero")
    return Fraction(value)


def quote_is_fresh(quote: SettlementQuote | None, now_ms: int, limits: SettlementLimits) -> bool:
    """True when ``quote`` is no older than ``quote_max_age_ms`` at ``now_ms`` (a quote from the
    future, or none, is not fresh).

    Raises:
        ValueError: an argument of the wrong kind.
    """
    known = _quote(quote)
    now = _time(now_ms, "now")
    maximum = _limits(limits).quote_max_age_ms
    return known is not None and 0 <= now - known.as_of_ms <= maximum


def fx_factor(
    asset: SettlementAsset,
    role: FxRole,
    quote: SettlementQuote | None,
    p_last: Decimal | None,
    now_ms: int,
    limits: SettlementLimits,
) -> Fraction:
    """The exact factor that takes an amount of ``asset`` in ``role`` to the aggregate unit (module
    docstring): 1 for USDT and USDC; for USD, ``min(1, 1/p)`` (EQUITY, REFERENCE, FLOW) or ``max(1,
    1/p)`` (EXPOSURE, LOSS) at a fresh quote, and at a stale or missing one the worse of the worst
    case within ``b`` and the factor at ``p_last``.

    Raises:
        ValueError: an asset, a role, a quote, a price, a moment or limits of the wrong kind.
    """
    if not isinstance(asset, SettlementAsset):
        raise TypeError("an asset is a SettlementAsset")
    if not isinstance(role, FxRole):
        raise TypeError("a role is an FxRole")
    known = _quote(quote)
    last = _price(p_last, "p_last")
    settled = _limits(limits)
    fresh = quote_is_fresh(known, now_ms, settled)
    if asset in _ONE_TO_ONE:
        return _ONE
    down = role in _DOWN_ROLES
    if fresh and known is not None:
        inverse = _ONE / Fraction(known.usdt_usd)
        return min(_ONE, inverse) if down else max(_ONE, inverse)
    basis = Fraction(settled.max_usdt_usd_basis)
    if down:
        worst = _ONE / (_ONE + basis)
        return worst if last is None else min(worst, _ONE, _ONE / last)
    worst = _ONE / (_ONE - basis)
    return worst if last is None else max(worst, _ONE, _ONE / last)


def _snap(value: Fraction, *, down: bool) -> Decimal:
    """``value`` as a whole number of ``MONEY_QUANTUM``, rounded down or up, exactly."""
    count = value / Fraction(MONEY_QUANTUM)
    whole = math.floor(count) if down else math.ceil(count)
    return _EXACT.multiply(Decimal(whole), MONEY_QUANTUM)


def _amount(value: object) -> Decimal:
    if not isinstance(value, Decimal) or not value.is_finite():
        raise ValueError("an amount is a finite Decimal")
    return value


def to_aggregate_unit(
    amount: Decimal,
    asset: SettlementAsset,
    role: FxRole,
    quote: SettlementQuote | None,
    p_last: Decimal | None,
    now_ms: int,
    limits: SettlementLimits,
) -> Decimal:
    """``amount`` of ``asset`` in the aggregate unit (USDT), as ``role`` (module docstring).

    A USDT or USDC amount is returned exactly as given (no rounding: the USDT venues stay
    byte-identical). A USD amount is ``amount x fx_factor(...)``, rounded once to
    ``MONEY_QUANTUM``: down (toward minus infinity) for EQUITY, REFERENCE and FLOW, up for
    EXPOSURE and LOSS.

    Raises:
        ValueError: ``amount`` is not a finite Decimal, or as ``fx_factor``.
    """
    amount = _amount(amount)
    factor = fx_factor(asset, role, quote, p_last, now_ms, limits)
    if asset in _ONE_TO_ONE:
        return amount
    return _snap(Fraction(amount) * factor, down=role in _DOWN_ROLES)


# ---------------------------------------------------------------------------------------------
# The basis state (hysteresis, one level at a time)
# ---------------------------------------------------------------------------------------------


class BasisState(StrEnum):
    """The state of the USD/USDT basis (plan 4.4). OK: none. TWO_LEG_BLOCKED: no new plan that
    mixes USD and USDT legs. EXTREME: also no new entry on a USD-settled venue. UNKNOWN: the quote
    is stale or missing (the worst case converts, the entries of a USD-settled venue wait)."""

    OK = "OK"
    TWO_LEG_BLOCKED = "TWO_LEG_BLOCKED"
    EXTREME = "EXTREME"
    UNKNOWN = "UNKNOWN"


_RANK: Final = MappingProxyType(
    {BasisState.OK: 0, BasisState.TWO_LEG_BLOCKED: 1, BasisState.EXTREME: 2}
)
"""The order of the held levels (UNKNOWN is never held)."""
_BELOW: Final = MappingProxyType(
    {BasisState.EXTREME: BasisState.TWO_LEG_BLOCKED, BasisState.TWO_LEG_BLOCKED: BasisState.OK}
)
"""The level a held level clears to: one level at a time."""


@dataclass(frozen=True, slots=True)
class BasisReading:
    """One reading of the basis state.

    ``state`` is what the engine acts on now (UNKNOWN while the quote is stale or missing);
    ``held`` the level the hysteresis holds (never UNKNOWN), which the next call takes as
    ``previous``; ``since_ms`` the start of the clear clock of ``held`` (None while it does not
    run), which the next call takes as ``since_ms``.
    """

    state: BasisState
    held: BasisState
    since_ms: int | None


def _entering(level: BasisState, limits: SettlementLimits) -> Fraction:
    """The basis at which ``level`` is entered (``b`` for EXTREME, the two-leg limit else)."""
    if level is BasisState.EXTREME:
        return Fraction(limits.max_usdt_usd_basis)
    return Fraction(limits.two_leg_max_basis)


def _level_of(distance: Fraction, limits: SettlementLimits) -> BasisState:
    if distance >= Fraction(limits.max_usdt_usd_basis):
        return BasisState.EXTREME
    if distance >= Fraction(limits.two_leg_max_basis):
        return BasisState.TWO_LEG_BLOCKED
    return BasisState.OK


def _held_level(value: object) -> BasisState:
    if not isinstance(value, BasisState) or value not in _RANK:
        raise ValueError("the held level is OK, TWO_LEG_BLOCKED or EXTREME")
    return value


def basis_state(
    quote: SettlementQuote | None,
    now_ms: int,
    limits: SettlementLimits,
    previous: BasisState,
    since_ms: int | None,
) -> BasisReading:
    """The basis state at ``now_ms`` after the held level ``previous`` and its clear clock
    ``since_ms`` (module docstring; start with OK and None).

    A stale or missing quote: UNKNOWN, ``previous`` still held, the clock stopped. A fresh quote
    whose level ``_level_of(|1 - p|)`` is at or above ``previous``: that level, held, clock
    stopped. Below a held level: while ``|1 - p|`` is at or above half the held level's entering
    limit the clock stops; below it the clock runs from ``since_ms`` (or starts now), and once it
    has run ``clear_s`` the held level clears ONE level, whose own clock starts now when ``|1 -
    p|`` is already below its half.

    Raises:
        ValueError: ``previous`` is UNKNOWN or not a BasisState, ``since_ms`` is after
            ``now_ms``, or an argument of the wrong kind.
    """
    previous = _held_level(previous)
    now = _time(now_ms, "now")
    if since_ms is not None and _time(since_ms, "the clear clock") > now:
        raise ValueError("the clear clock starts no later than now")
    settled = _limits(limits)
    known = _quote(quote)
    if known is None or not quote_is_fresh(known, now, settled):
        return BasisReading(BasisState.UNKNOWN, previous, None)
    distance = abs(_ONE - Fraction(known.usdt_usd))
    level = _level_of(distance, settled)
    if _RANK[level] >= _RANK[previous]:
        return BasisReading(level, level, None)
    if distance >= _entering(previous, settled) * _HALF:
        return BasisReading(previous, previous, None)
    start = now if since_ms is None else since_ms
    if now - start < settled.clear_s * _MS_PER_S:
        return BasisReading(previous, previous, start)
    cleared = _BELOW[previous]
    runs = cleared is not BasisState.OK and distance < _entering(cleared, settled) * _HALF
    return BasisReading(cleared, cleared, now if runs else None)


def entry_code(state: BasisState | None) -> RiskCode | None:
    """The refusal of a NEW entry on a USD-settled venue under the basis ``state`` (plan 4.4
    table): EXTREME gives ``RISK.SETTLEMENT_BASIS_EXTREME``, UNKNOWN or no state
    ``NTC.SETTLEMENT_FX_UNKNOWN``, OK and TWO_LEG_BLOCKED none. A USDT-settled venue and a risk
    reduction never ask (the caller's rule, INV-20; task KR12 applies it).

    Raises:
        ValueError: ``state`` is neither a BasisState nor None.
    """
    if state is not None and not isinstance(state, BasisState):
        raise ValueError("a basis state is a BasisState or None")
    if state is None or state is BasisState.UNKNOWN:
        return RiskCode.SETTLEMENT_FX_UNKNOWN
    if state is BasisState.EXTREME:
        return RiskCode.SETTLEMENT_BASIS_EXTREME
    return None


def two_leg_code(state: BasisState | None) -> RiskCode | None:
    """The refusal of a NEW two-leg plan that mixes USD and USDT legs under the basis ``state``
    (plan 4.4 table): TWO_LEG_BLOCKED and EXTREME give ``NTC.SETTLEMENT_BASIS_TWO_LEG``, UNKNOWN or
    no state ``NTC.SETTLEMENT_FX_UNKNOWN``, OK none (tasks KR12 and KR13 apply it).

    Raises:
        ValueError: ``state`` is neither a BasisState nor None.
    """
    if state is not None and not isinstance(state, BasisState):
        raise ValueError("a basis state is a BasisState or None")
    if state is None or state is BasisState.UNKNOWN:
        return RiskCode.SETTLEMENT_FX_UNKNOWN
    if state is BasisState.OK:
        return None
    return RiskCode.SETTLEMENT_BASIS_TWO_LEG
