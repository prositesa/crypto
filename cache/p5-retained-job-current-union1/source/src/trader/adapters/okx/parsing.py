"""Strict financial numbers and the OKX public envelope (MV8, plan law12).

Prices, quantities and rates remain Decimal from decoding onward. Empty optional
fields mean unavailable; booleans, floats, exponents and unknown success codes do not.
Parse failures contain a safe location/reason, never a vendor value or message.
"""

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from typing import Final

from trader_domain.exchange_models import DECIMAL_MAX_DIGITS, DECIMAL_MAX_EXPONENT
from trader_domain.market_models import MAX_INT64, MAX_SAMPLES, safe_sample

MAX_DECIMAL_CHARS: Final = 64
MAX_TEXT_CHARS: Final = 128
MAX_INTEGER_DIGITS: Final = 19
_NUMBER: Final = re.compile(r"[0-9]+(?:\.[0-9]+)?")
_SIGNED: Final = re.compile(r"-?[0-9]+(?:\.[0-9]+)?")
_SAFE: Final = re.compile(r"[^A-Za-z0-9_.\[\]-]")


class ParseFailure(Exception):  # noqa: N818 - named parse outcome
    """A sanitized location and refusal reason, with no response data."""

    def __init__(self, location: str, reason: str) -> None:
        """Retain bounded printable diagnostic names."""
        self.location = _SAFE.sub("?", location)[:MAX_TEXT_CHARS]
        self.reason = _SAFE.sub("?", reason)[:MAX_TEXT_CHARS]
        super().__init__(f"{self.location}:{self.reason}")


class JsonError(ValueError):
    """The response is not strict UTF8 JSON."""


def _constant(_: str) -> object:
    raise JsonError("nonfinite JSON number")


def decode_json(body: bytes) -> object:
    """Decode fractional JSON numbers as Decimal, refusing nonfinite constants."""
    try:
        return json.loads(body.decode("utf-8"), parse_float=Decimal, parse_constant=_constant)
    except (ValueError, RecursionError, ArithmeticError):
        raise JsonError("unreadable JSON") from None


def as_object(value: object, where: str) -> Mapping[str, object]:
    """Require a JSON object."""
    if not isinstance(value, dict):
        raise ParseFailure(where, "not_an_object")
    return value


def as_array(value: object, where: str) -> list[object]:
    """Require a JSON array."""
    if not isinstance(value, list):
        raise ParseFailure(where, "not_an_array")
    return value


def required(row: Mapping[str, object], key: str) -> object:
    """Require presence without confusing empty, false or zero with missing."""
    if key not in row:
        raise ParseFailure(key, "missing")
    return row[key]


def unique_symbol(seen: set[str], symbol: str) -> None:
    """A duplicate id invalidates a complete snapshot rather than being skipped."""
    if symbol in seen:
        raise ParseFailure("data", "duplicate_symbol")
    seen.add(symbol)


def text_value(value: object, where: str, *, allow_empty: bool = False) -> str:
    """Read bounded printable text, preserving CJK display names."""
    if not isinstance(value, str) or len(value) > MAX_TEXT_CHARS:
        raise ParseFailure(where, "not_text")
    if (not value and not allow_empty) or (value and not value.isprintable()):
        raise ParseFailure(where, "bad_text")
    return value


def decimal_value(value: object, where: str, *, signed: bool = False) -> Decimal:
    """Read only a plain decimal STRING within the L0 numerical bounds."""
    pattern = _SIGNED if signed else _NUMBER
    if not isinstance(value, str) or len(value) > MAX_DECIMAL_CHARS or not pattern.fullmatch(value):
        raise ParseFailure(where, "not_a_plain_decimal_string")
    result = Decimal(value)
    if (
        len(result.as_tuple().digits) > DECIMAL_MAX_DIGITS
        or abs(result.adjusted()) > DECIMAL_MAX_EXPONENT
    ):
        raise ParseFailure(where, "out_of_range")
    return result


def optional_decimal(
    row: Mapping[str, object], key: str, *, signed: bool = False
) -> Decimal | None:
    """Missing or empty is unavailable; an explicit null remains malformed."""
    if key not in row or row[key] == "":
        return None
    return decimal_value(row[key], key, signed=signed)


def integer_value(value: object, where: str, *, minimum: int = 0) -> int:
    """Read an int64 integer or ASCII digit string, never a bool or a float."""
    if type(value) is int:
        result = value
    elif (
        isinstance(value, str)
        and value.isascii()
        and value.isdigit()
        and len(value) <= MAX_INTEGER_DIGITS
    ):
        result = int(value)
    else:
        raise ParseFailure(where, "not_an_integer")
    if not minimum <= result <= MAX_INT64:
        raise ParseFailure(where, "out_of_range")
    return result


def flag(value: object, where: str) -> bool:
    """Read an actual JSON boolean (price-limit enabled)."""
    if type(value) is not bool:
        raise ParseFailure(where, "not_a_boolean")
    return value


def envelope(payload: object) -> list[object]:
    """Only literal code '0' is success; data must be an array even when empty."""
    row = as_object(payload, "answer")
    if row.get("code") != "0":
        raise ParseFailure("code", "not_success")
    return as_array(required(row, "data"), "data")


@dataclass(frozen=True, slots=True)
class Parsed[T]:
    """A bulk value plus visible rejection diagnostics (plan G13)."""

    value: T
    rejected: int = 0
    samples: tuple[str, ...] = ()


class Rejections:
    """Bounded samples and an unbounded count of unreadable rows."""

    def __init__(self) -> None:
        """Start empty."""
        self.count = 0
        self._samples: list[str] = []

    def note(self, name: str, failure: ParseFailure) -> None:
        """Count every refusal while bounding diagnostic memory."""
        self.count += 1
        if len(self._samples) < MAX_SAMPLES:
            self._samples.append(safe_sample(f"{name}:{failure.location}:{failure.reason}"))

    @property
    def samples(self) -> tuple[str, ...]:
        """The immutable diagnostic projection."""
        return tuple(self._samples)
