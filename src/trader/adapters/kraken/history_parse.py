"""Kraken authenticated history shapes; no transport, signer or account secrets.

Request/cash-leg selection and fee-inclusive balance arithmetic are adapted from
CCXT 4.5.94 krakenfutures.fetch_ledger/parse_ledger_entry (MIT, Copyright (c)
2017-present CCXT contributors). Account-history variants follow Kraken's
official account-history OpenAPI. Keep actual unknowns; never synthesize fills.
"""

import json
from collections.abc import Mapping
from datetime import UTC, datetime
from decimal import Decimal
from http import HTTPStatus
from typing import Final, Literal, overload

from trader.adapters.base.read_parse import ReadShapeError, mapping, required_decimal, required_text
from trader_domain.canonical_json import MAX_NESTING, CanonicalJsonError, nesting_depth
from trader_domain.exchange_models import (
    DECIMAL_MAX_DIGITS,
    DECIMAL_MAX_EXPONENT,
    AlgoStatus,
    OrderStatus,
)
from trader_domain.outcomes import ClassifiedOutcome, OutcomeClass

# Same engineering body ceiling as the native signed-read IPC frame, not an
# increase of its network or serialization limits (gate/conn.py).
MAX_HISTORY_BODY_BYTES: Final = 65_536


def _bad_constant(_value: str) -> object:
    raise CanonicalJsonError("non-finite JSON number")


def _unique(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise CanonicalJsonError("duplicate JSON key")
    return result


def _json_decimal(text: str) -> Decimal:
    value = Decimal(text)
    parts = value.as_tuple()
    exponent = parts.exponent
    if (
        not value.is_finite()
        or not isinstance(exponent, int)
        or len(parts.digits) > DECIMAL_MAX_DIGITS
        or abs(exponent) > DECIMAL_MAX_EXPONENT
    ):
        raise CanonicalJsonError("Kraken numeric domain bound")
    return value


def _json_integer(text: str) -> int:
    if len(text.lstrip("-")) > DECIMAL_MAX_DIGITS:
        raise CanonicalJsonError("Kraken integer domain bound")
    return int(text)


def decode_kraken_json(data: bytes) -> object:
    """Keep fractional JSON numbers exact; reject duplicates/non-finite/deep input."""
    if len(data) > MAX_HISTORY_BODY_BYTES or data.startswith(b"\xef\xbb\xbf"):
        raise CanonicalJsonError("signed history body bound or BOM")
    text = data.decode("utf-8")
    if nesting_depth(text) > MAX_NESTING:
        raise CanonicalJsonError("history body nesting")
    try:
        return json.loads(
            text,
            parse_int=_json_integer,
            parse_float=_json_decimal,
            parse_constant=_bad_constant,
            object_pairs_hook=_unique,
        )
    except (ValueError, RecursionError) as error:
        raise CanonicalJsonError("invalid Kraken JSON") from error


@overload
def number(
    row: Mapping[str, object], field: str, *, optional: Literal[False] = False
) -> Decimal: ...


@overload
def number(row: Mapping[str, object], field: str, *, optional: Literal[True]) -> Decimal | None: ...


def number(row: Mapping[str, object], field: str, *, optional: bool = False) -> Decimal | None:
    value = row.get(field)
    if value is None or value == "":
        if optional:
            return None
        raise ReadShapeError(field)
    if type(value) not in {str, int, Decimal}:
        raise ReadShapeError(field)
    text = format(value, "f") if isinstance(value, Decimal) else str(value)
    return required_decimal({field: text}, field)


def natural(row: Mapping[str, object], field: str) -> int:
    value = row.get(field)
    if type(value) is str and value.isascii() and value.isdigit():
        value = int(value)
    if type(value) is not int or not 0 <= value <= (1 << 63) - 1:
        raise ReadShapeError(field)
    return value


def date_ms(row: Mapping[str, object], field: str) -> int:
    text = required_text(row, field)
    try:
        stamp = datetime.fromisoformat(text)
    except ValueError as error:
        raise ReadShapeError(field) from error
    if stamp.tzinfo is None:
        raise ReadShapeError(field)
    elapsed = stamp.astimezone(UTC) - datetime(1970, 1, 1, tzinfo=UTC)
    value = elapsed.days * 86_400_000 + elapsed.seconds * 1000 + elapsed.microseconds // 1000
    if value < 0:
        raise ReadShapeError(field)
    return value


def classify_kraken_history(  # noqa: PLR0911 - each independent native result keeps its classification
    http_status: int, body: str
) -> ClassifiedOutcome:
    if http_status in {403, 429}:
        return ClassifiedOutcome(OutcomeClass.RATE_LIMITED, "kraken:history_rate", http_status)
    if http_status == HTTPStatus.UNAUTHORIZED:
        return ClassifiedOutcome(OutcomeClass.AUTH_OR_CLOCK, "kraken:history_auth", http_status)
    try:
        payload = decode_kraken_json(body.encode("utf-8"))
    except (CanonicalJsonError, UnicodeError):
        return ClassifiedOutcome(OutcomeClass.INDETERMINATE, "read:kraken_shape", http_status)
    if http_status != HTTPStatus.OK or not isinstance(payload, dict):
        return ClassifiedOutcome(OutcomeClass.INDETERMINATE, "kraken:history_response", http_status)
    if any(name in payload for name in ("error", "errors")):
        error = payload.get("error")
        if type(error) is str and error in {
            "authenticationError",
            "nonceBelowThreshold",
            "nonceDuplicate",
        }:
            return ClassifiedOutcome(OutcomeClass.AUTH_OR_CLOCK, "kraken:history_auth", http_status)
        return ClassifiedOutcome(OutcomeClass.INDETERMINATE, "kraken:history_error", http_status)
    if (
        isinstance(payload.get("accountUid"), str)
        and payload["accountUid"]
        and (isinstance(payload.get("logs"), list) or isinstance(payload.get("elements"), list))
    ):
        return ClassifiedOutcome(OutcomeClass.ACCEPTED, "kraken:private_history", http_status)
    return ClassifiedOutcome(OutcomeClass.INDETERMINATE, "kraken:history_envelope", http_status)


def execution(row: Mapping[str, object]) -> Mapping[str, object]:
    event = mapping(row.get("event"))
    return mapping(mapping(event.get("execution")).get("execution"))


_ORDER_EVENT: Final = {
    "OrderPlaced": ("order", OrderStatus.NEW),
    "OrderUpdated": ("newOrder", OrderStatus.NEW),
    "OrderCancelled": ("order", OrderStatus.CANCELED),
    "OrderRejected": ("order", OrderStatus.REJECTED),
    "OrderEditRejected": ("oldOrder", OrderStatus.UNKNOWN),
}
_TRIGGER_EVENT: Final = {
    "OrderTriggerPlaced": ("order", AlgoStatus.NEW),
    "OrderTriggerUpdated": ("newOrderTrigger", AlgoStatus.NEW),
    "OrderTriggerCancelled": ("order", AlgoStatus.CANCELED),
    "OrderTriggerActivated": ("order", AlgoStatus.TRIGGERED),
    "OrderTriggerEditRejected": ("oldOrderTrigger", AlgoStatus.UNKNOWN),
}


def order_event(row: Mapping[str, object]) -> tuple[Mapping[str, object], OrderStatus]:
    event = mapping(row.get("event"))
    if len(event) != 1:
        raise ReadShapeError("order_event")
    name = next(iter(event))
    if name not in _ORDER_EVENT:
        raise ReadShapeError("unknown_order_event")
    field, status = _ORDER_EVENT[name]
    return mapping(mapping(event[name]).get(field)), status


def trigger_event(row: Mapping[str, object]) -> tuple[Mapping[str, object], AlgoStatus]:
    event = mapping(row.get("event"))
    if len(event) != 1:
        raise ReadShapeError("trigger_event")
    name = next(iter(event))
    if name not in _TRIGGER_EVENT:
        raise ReadShapeError("unknown_trigger_event")
    field, status = _TRIGGER_EVENT[name]
    return mapping(mapping(event[name]).get(field)), status
