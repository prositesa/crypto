"""Helpers of the Bybit parsers: decoding, the V5 envelope, strict numbers, rejected rows.

Owner document: the multi-venue plan of 2026-10-16 (.cache/mv-design/PLAN.md task MV7 and section
    5.1 law 12: every number with its source, "—" with a reason when missing); research/binance.md
    BX-DC-18 ("treat unknown enum values as UNKNOWN (never success), tolerate new fields"), applied
    to Bybit as to Binance; the LA-MV1 captures of 2026-10-15 (.cache/mv-design/fixtures/bybit).
Filled in: multi-venue task MV7, READ SIDE ONLY.

The rules every Bybit parser follows (the Binance parsers are the model; this package does not
import them, contract AR-MV-INDEP):

* The body is strict UTF-8 JSON; a JSON number with a fraction is a ``Decimal`` from the moment it
  is decoded and ``NaN`` or ``Infinity`` are refused. Bybit sends every price, size and rate as a
  decimal STRING (LIVE), and absent values as the EMPTY string, never null (LIVE: every REST tickers
  row has the same 32 keys). A number is read with the strict form ``-?[0-9]+(.[0-9]+)?`` (the sign
  only where the field may be negative): no exponent, no space, no non-ASCII digit, at most 64
  characters.
* An id or a time is a JSON integer or a string of ASCII digits (LIVE: ``launchTime``
  ``"1758175736000"``, ``fundingInterval`` 240, the book's ``u`` 8309092).
* The V5 envelope is ``{"retCode", "retMsg", "result", "retExtInfo", "time"}``; ``time`` is the
  venue's own clock in milliseconds when it built the answer. The read client has already checked
  ``retCode`` 0; a parser reads ``result`` and ``time`` and never ``retMsg`` (untrusted text).
* A ``ParseFailure`` names a LOCATION and a short reason, never a value, so it is safe to log.
* A bulk parser counts the rows it could not read and keeps at most three printable samples (G13).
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
"""Engineering bound, no document id: characters of one number text (LIVE 2026-10-15 the longest
was ``1792105608482621603``, the 19 digits of ``timeNano``)."""
INTEGER_TEXT_MAX_DIGITS: Final = 19
"""An integer sent as text has at most this many digits (an int64; ``timeNano`` has 19)."""
MAX_TEXT_CHARS: Final = 128
"""Engineering bound: characters of a short text field (a status word, a display name)."""
_FAILURE_TEXT_MAX_CHARS: Final = 80
_SAFE_LOCATION: Final = re.compile(r"[^A-Za-z0-9_.\[\]-]")
_PLAIN_NUMBER: Final = re.compile(r"[0-9]+(?:\.[0-9]+)?")
_PLAIN_SIGNED_NUMBER: Final = re.compile(r"-?[0-9]+(?:\.[0-9]+)?")

ENVELOPE_RESULT: Final = "result"
ENVELOPE_TIME: Final = "time"


class ParseFailure(Exception):  # noqa: N818 - a parse outcome, named for what it is
    """An answer does not have the shape the parser needs. Holds a location, never a value."""

    def __init__(self, location: str, reason: str) -> None:
        """Create the failure; both parts are reduced to safe characters and a short length."""
        self.location = _SAFE_LOCATION.sub("?", location)[:_FAILURE_TEXT_MAX_CHARS]
        self.reason = _SAFE_LOCATION.sub("?", reason)[:_FAILURE_TEXT_MAX_CHARS]
        super().__init__(f"{self.location}:{self.reason}")


class JsonError(ValueError):
    """The body is not JSON this code accepts. Holds no part of the body."""


def _refuse_constant(_: str) -> object:
    raise JsonError("NaN, Infinity and -Infinity are not JSON numbers")


def decode_json(body: bytes) -> object:
    """Decode a response body: strict UTF-8, numbers with a fraction as ``Decimal``.

    Raises:
        JsonError: not UTF-8, not JSON, nested too deeply, holding NaN or Infinity, or holding a
            number that ``Decimal`` cannot represent.
    """
    try:
        text = body.decode("utf-8")
        return json.loads(text, parse_float=Decimal, parse_constant=_refuse_constant)
    except (ValueError, RecursionError, ArithmeticError):
        raise JsonError("the body is not acceptable JSON") from None


def as_object(value: object, where: str) -> Mapping[str, object]:
    """``value`` as a JSON object.

    Raises:
        ParseFailure: it is not an object.
    """
    if not isinstance(value, dict):
        raise ParseFailure(where, "not_an_object")
    return value


def as_array(value: object, where: str) -> list[object]:
    """``value`` as a JSON array.

    Raises:
        ParseFailure: it is not an array.
    """
    if not isinstance(value, list):
        raise ParseFailure(where, "not_an_array")
    return value


def required(obj: Mapping[str, object], key: str) -> object:
    """``obj[key]``.

    Raises:
        ParseFailure: the key is missing.
    """
    try:
        return obj[key]
    except KeyError:
        raise ParseFailure(key, "missing") from None


def text_value(value: object, where: str, *, allow_empty: bool = False) -> str:
    """A JSON string of printable characters, at most ``MAX_TEXT_CHARS`` (CJK allowed).

    Raises:
        ParseFailure: not a string, empty (unless allowed), too long or not printable.
    """
    if not isinstance(value, str):
        raise ParseFailure(where, "not_text")
    if (not value and not allow_empty) or len(value) > MAX_TEXT_CHARS or not value.isprintable():
        raise ParseFailure(where, "bad_text")
    return value


def decimal_value(value: object, where: str, *, signed: bool = False) -> Decimal:
    """A decimal STRING in the strict form, as a finite ``Decimal`` inside the model bounds.

    Raises:
        ParseFailure: not a string, not the strict form, or out of range.
    """
    if not isinstance(value, str):
        raise ParseFailure(where, "not_a_decimal_string")
    pattern = _PLAIN_SIGNED_NUMBER if signed else _PLAIN_NUMBER
    if len(value) > MAX_DECIMAL_CHARS or not pattern.fullmatch(value):
        raise ParseFailure(where, "not_a_plain_number")
    number = Decimal(value)
    if (
        len(number.as_tuple().digits) > DECIMAL_MAX_DIGITS
        or abs(number.adjusted()) > DECIMAL_MAX_EXPONENT
    ):
        raise ParseFailure(where, "out_of_range")
    return number


def optional_decimal(
    obj: Mapping[str, object], key: str, *, signed: bool = False
) -> Decimal | None:
    """``obj[key]`` as a decimal, or None when the key is missing or the value is ``""``.

    Raises:
        ParseFailure: the value is present and is not a strict decimal string.
    """
    value = obj.get(key)
    if value is None or value == "":
        return None
    return decimal_value(value, key, signed=signed)


def integer_value(value: object, where: str) -> int:
    """An integer that Bybit sends as a JSON integer or as a string of ASCII digits (0 or more).

    Raises:
        ParseFailure: anything else (a float, a bool, a sign, a space, more than 19 digits).
    """
    if isinstance(value, bool):
        raise ParseFailure(where, "not_an_integer")
    if isinstance(value, int):
        number = value
    elif (
        isinstance(value, str)
        and value.isascii()
        and value.isdigit()
        and len(value) <= INTEGER_TEXT_MAX_DIGITS
    ):
        number = int(value)
    else:
        raise ParseFailure(where, "not_an_integer")
    if not 0 <= number <= MAX_INT64:
        raise ParseFailure(where, "out_of_range")
    return number


def optional_time_ms(obj: Mapping[str, object], key: str) -> int | None:
    """A time in milliseconds, or None when it is missing, ``""`` or 0 (Bybit's "not set": a
    perpetual has ``deliveryTime`` "0", a dated future ``nextFundingTime`` "0", LIVE).

    Raises:
        ParseFailure: the value is present and is not an integer.
    """
    value = obj.get(key)
    if value is None or value == "":
        return None
    number = integer_value(value, key)
    return number or None


def flag(value: object, where: str) -> bool:
    """A JSON boolean (Bybit sends ``isPreListing``, ``BT`` and ``confirm`` as booleans, LIVE).

    Raises:
        ParseFailure: anything else (no text and no number is guessed at).
    """
    if not isinstance(value, bool):
        raise ParseFailure(where, "not_a_boolean")
    return value


@dataclass(frozen=True, slots=True)
class Envelope:
    """The two parts of a V5 answer a parser reads: ``result`` and the venue time of the answer."""

    result: Mapping[str, object]
    venue_time_ms: int


def envelope(payload: object) -> Envelope:
    """``result`` (an object) and ``time`` (the venue's clock in ms) of a decoded V5 answer.

    Raises:
        ParseFailure: the answer is not an object, ``result`` is not an object or ``time`` is not
            a time.
    """
    body = as_object(payload, "answer")
    result = as_object(required(body, ENVELOPE_RESULT), ENVELOPE_RESULT)
    venue_time_ms = integer_value(required(body, ENVELOPE_TIME), ENVELOPE_TIME)
    return Envelope(result=result, venue_time_ms=venue_time_ms)


@dataclass(frozen=True, slots=True)
class Parsed[T]:
    """A parsed value with the rows that were left out of it (G13): a count and some samples."""

    value: T
    rejected: int = 0
    samples: tuple[str, ...] = ()


class Rejections:
    """Counts the rows a parser left out and keeps a few printable notes of them."""

    def __init__(self) -> None:
        """Start with nothing rejected."""
        self.count = 0
        self._samples: list[str] = []

    def note(self, name: str, failure: ParseFailure) -> None:
        """Count one row; keep a sample of it while there is room."""
        self.count += 1
        if len(self._samples) < MAX_SAMPLES:
            self._samples.append(safe_sample(f"{name}: {failure.location}:{failure.reason}"))

    @property
    def samples(self) -> tuple[str, ...]:
        """The samples kept so far."""
        return tuple(self._samples)


def row_name(row: object, index: int) -> str:
    """The ``symbol`` of a row when it is printable text, else ``row[<index>]``: a sample label."""
    if isinstance(row, dict):
        symbol = row.get("symbol")
        if isinstance(symbol, str) and symbol.isprintable() and 0 < len(symbol) <= MAX_TEXT_CHARS:
            return safe_sample(symbol)
    return f"row[{index}]"


__all__ = [
    "INTEGER_TEXT_MAX_DIGITS",
    "MAX_DECIMAL_CHARS",
    "MAX_TEXT_CHARS",
    "Envelope",
    "JsonError",
    "ParseFailure",
    "Parsed",
    "Rejections",
    "as_array",
    "as_object",
    "decimal_value",
    "decode_json",
    "envelope",
    "flag",
    "integer_value",
    "optional_decimal",
    "optional_time_ms",
    "required",
    "row_name",
    "text_value",
]
