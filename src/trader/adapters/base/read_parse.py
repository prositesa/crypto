"""MV17/MV18: strict field readers of the signed Bybit and OKX read answers.

Owner document: .cache/mv-design/PLAN.md tasks MV17 and MV18 (recon reads; a malformed answer is
    never data). Filled in: multi-venue tasks MV17 and MV18.

Every reader raises ``ReadShapeError`` on anything unexpected; the caller turns that into an
INDETERMINATE read for the WHOLE answer (never a partial snapshot). Numbers travel as text in both
venues' JSON; the empty text is "not reported" (None), never zero.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import (
    Context,
    Decimal,
    DecimalException,
    Inexact,
    InvalidOperation,
    Overflow,
    localcontext,
)
from typing import Final

from trader_domain.exchange_models import DECIMAL_MAX_DIGITS, DECIMAL_MAX_EXPONENT
from trader_domain.venue_models import OrderSide

_DECIMAL: Final = re.compile(r"-?(?:0|[1-9][0-9]{0,29})(?:\.[0-9]{1,30})?")
_INTEGER: Final = re.compile(r"(?:0|[1-9][0-9]{0,18})")
_EXACT_SUM: Final = Context(
    prec=2 * DECIMAL_MAX_DIGITS + 2 * DECIMAL_MAX_EXPONENT,
    traps=[Inexact, InvalidOperation, Overflow],
)


class ReadShapeError(ValueError):
    """The answer does not have the documented shape: the read is INDETERMINATE."""


def exact_sum(*values: Decimal) -> Decimal:
    """Add bounded venue fields exactly, independently of the caller's context.

    The coefficient/exponent bounds leave room for the cash components and a
    carry. A value outside that arithmetic contract is unknown, never rounded.
    """
    try:
        with localcontext(_EXACT_SUM):
            return sum(values, Decimal(0))
    except DecimalException:
        raise ReadShapeError("numeric_sum") from None


def mapping(value: object) -> Mapping[str, object]:
    if not isinstance(value, dict) or any(type(key) is not str for key in value):
        raise ReadShapeError("object expected")
    return value


def rows(value: object) -> list[Mapping[str, object]]:
    if not isinstance(value, list):
        raise ReadShapeError("list expected")
    return [mapping(item) for item in value]


def text(row: Mapping[str, object], name: str) -> str:
    value = row.get(name)
    if type(value) is not str:
        raise ReadShapeError(name)
    return value


def required_text(row: Mapping[str, object], name: str) -> str:
    value = text(row, name)
    if not value:
        raise ReadShapeError(name)
    return value


def optional_text(row: Mapping[str, object], name: str) -> str | None:
    value = row.get(name)
    if value is None or value == "":
        return None
    if type(value) is not str:
        raise ReadShapeError(name)
    return value


def decimal(row: Mapping[str, object], name: str) -> Decimal | None:
    """A decimal text field; "" or absent is None."""
    value = optional_text(row, name)
    if value is None:
        return None
    if _DECIMAL.fullmatch(value) is None:
        raise ReadShapeError(name)
    try:
        number = Decimal(value)
    except InvalidOperation:
        raise ReadShapeError(name) from None
    if not number.is_finite():
        raise ReadShapeError(name)
    return number


def required_decimal(row: Mapping[str, object], name: str) -> Decimal:
    value = decimal(row, name)
    if value is None:
        raise ReadShapeError(name)
    return value


def millis(row: Mapping[str, object], name: str) -> int | None:
    """An epoch-milliseconds field written as text (both venues); "" or absent is None."""
    value = optional_text(row, name)
    if value is None:
        return None
    if _INTEGER.fullmatch(value) is None:
        raise ReadShapeError(name)
    return int(value)


def required_millis(row: Mapping[str, object], name: str) -> int:
    value = millis(row, name)
    if value is None:
        raise ReadShapeError(name)
    return value


@dataclass(frozen=True, slots=True)
class FillFacts:
    """The facts of one fill that a venue's REST read and its private stream both carry.

    Each venue reads them with ONE function (``fill_facts`` of its ``recon_reads``) for both
    sources: the E9 start sequence overlaps them on purpose (buffer, FULL REST run, then drain), so
    one trade id regularly arrives both ways, and the OMS duplicate check compares exactly these
    facts (``_same_fill``: a difference is OMS_FILL_ID_CONFLICT, never a guess)."""

    trade_id: str
    order_id: str
    client_id: str | None
    side: OrderSide
    quantity: Decimal
    price: Decimal
    commission: Decimal | None
    commission_asset: str | None
    realized_pnl: Decimal | None
    time_ms: int


def flag(row: Mapping[str, object], name: str) -> bool | None:
    """A JSON boolean, or OKX's "true"/"false" text; absent is None."""
    value = row.get(name)
    if value is None or value == "":
        return None
    if type(value) is bool:
        return value
    if value in {"true", "false"}:
        return value == "true"
    raise ReadShapeError(name)


def whole(value: Decimal | None) -> int | None:
    """A leverage-like decimal that is a whole number at least 1, else None (not a guess)."""
    if value is None or value != value.to_integral_value() or value < 1:
        return None
    return int(value)
