"""Helpers shared by the response parsers: decoding, field access, validation, unknown values.

Owner document: research/binance.md BX-DC-18 ("treat unknown enum values as UNKNOWN (never success),
tolerate new fields"), EXECUTION.md 10 (a failed read is never an empty result).
Filled in: Phase 2 (AR-P-02).

Rules every parser built on this module follows:

* A number is a ``Decimal`` from the moment the JSON is decoded (``parse_float=Decimal``), so a
  JSON number never passes through a ``float``; ``NaN`` and ``Infinity`` are refused.
* A field that the model requires and the answer lacks is a ``ParseFailure``, never a default. A
  field the model treats as optional may be missing or an empty string.
* A field the answer has and the model does not know is dropped on purpose (new fields are
  tolerated); an enumeration VALUE the code does not know is recorded in ``ParseContext.unknown``
  and the model turns it into ``UNKNOWN`` (never a success).
* A ``ParseFailure`` names a LOCATION (a field name, an index) and a short reason. It never holds
  a value, so it is safe to log and to put in an exception: account data is SECURITY class S2.
"""

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from decimal import Decimal
from enum import StrEnum
from typing import Final

from pydantic import BaseModel, ValidationError

from trader.adapters.binance.models import UnknownEnumValue

UNKNOWN_VALUE_MAX_CHARS: Final = 64
"""An unknown enumeration value is kept at most this long (it is exchange text, untrusted)."""
UNKNOWN_VALUES_PER_RUN_MAX: Final = 256
"""Distinct unknown values kept from one parse run (a bound on memory, engineering)."""
INTEGER_TEXT_MAX_DIGITS: Final = 19
"""An id sent as text may have at most this many digits (the width of an int64)."""
_FAILURE_TEXT_MAX_CHARS: Final = 80
_SAFE_LOCATION: Final = re.compile(r"[^A-Za-z0-9_.\[\]-]")


class ParseFailure(Exception):  # noqa: N818 - a parse outcome, named for what it is
    """An answer does not have the shape the parser needs. Holds a location, never a value."""

    def __init__(self, location: str, reason: str) -> None:
        """Create the failure; both parts are reduced to safe characters and a short length."""
        self.location = _SAFE_LOCATION.sub("?", location)[:_FAILURE_TEXT_MAX_CHARS]
        self.reason = _SAFE_LOCATION.sub("?", reason)[:_FAILURE_TEXT_MAX_CHARS]
        super().__init__(f"{self.location}:{self.reason}")


@dataclass(slots=True)
class ParseContext:
    """What one parse run needs and collects: the time of the read and the unknown values met."""

    as_of_utc_ns: int
    unknown: list[UnknownEnumValue] = field(default_factory=list)

    def note_enum(self, field_name: str, raw: object, enum_type: type[StrEnum]) -> None:
        """Remember ``raw`` if it is text that ``enum_type`` does not list (BX-DC-18)."""
        if not isinstance(raw, str):
            return
        try:
            enum_type(raw.strip())
        except ValueError:
            printable = "".join(c if c.isprintable() else "?" for c in raw)
            entry = UnknownEnumValue(field_name, printable[:UNKNOWN_VALUE_MAX_CHARS])
            if entry not in self.unknown and len(self.unknown) < UNKNOWN_VALUES_PER_RUN_MAX:
                self.unknown.append(entry)


class JsonError(ValueError):
    """The body is not JSON this code accepts. Holds no part of the body."""


def _refuse_constant(_: str) -> object:
    raise JsonError("NaN, Infinity and -Infinity are not JSON numbers")


def _refuse_repeated_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    found = dict(pairs)
    if len(found) != len(pairs):
        raise JsonError("an object with a repeated key is not acceptable")
    return found


def decode_json(body: bytes) -> object:
    """Decode a response body: strict UTF-8, numbers with a fraction as ``Decimal``.

    Raises:
        JsonError: not UTF-8, not JSON, nested too deeply, holding NaN or Infinity, or holding a
            number that ``Decimal`` cannot represent (``1e9999999999999999999999`` makes
            ``Decimal`` raise ``decimal.InvalidOperation``, an ``ArithmeticError``, SAFE-02).
    """
    try:
        text = body.decode("utf-8")
        return json.loads(
            text,
            parse_float=Decimal,
            parse_constant=_refuse_constant,
            object_pairs_hook=_refuse_repeated_keys,
        )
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


def optional(obj: Mapping[str, object], key: str) -> object | None:
    """``obj[key]``, or None when the key is missing, null or an empty string."""
    value = obj.get(key)
    if value is None or (isinstance(value, str) and not value):
        return None
    return value


def text_tuple(obj: Mapping[str, object], key: str) -> tuple[str, ...]:
    """The array ``obj[key]`` as a tuple of text; a missing key is the empty tuple.

    Raises:
        ParseFailure: the value is not an array of text.
    """
    value = obj.get(key)
    if value is None:
        return ()
    items = as_array(value, key)
    if not all(isinstance(item, str) for item in items):
        raise ParseFailure(key, "not_text")
    return tuple(str(item) for item in items)


def as_flag(value: object, where: str) -> bool:
    """A JSON boolean, or the exact texts ``"true"`` and ``"false"`` (some fields use them).

    Raises:
        ParseFailure: anything else.
    """
    if isinstance(value, bool):
        return value
    if value == "true":
        return True
    if value == "false":
        return False
    raise ParseFailure(where, "not_a_flag")


def strict_flag(obj: Mapping[str, object], key: str) -> bool | None:
    """A boolean field that may be absent (None); a present value must be a JSON boolean.

    Raises:
        ParseFailure: the key is present and is not a JSON boolean (no text is guessed at).
    """
    value = optional(obj, key)
    if value is None:
        return None
    if not isinstance(value, bool):
        raise ParseFailure(key, "not_a_boolean")
    return value


def non_zero_or_none(value: object) -> object | None:
    """None for 0 (the exchange's "not set" in time fields such as ``goodTillDate``)."""
    if value is None or (isinstance(value, int) and not isinstance(value, bool) and value == 0):
        return None
    return value


def integer_value(value: object, where: str) -> int:
    """An integer that the exchange sends as a JSON integer or as a string of digits.

    Raises:
        ParseFailure: anything else (a float, a bool, text with a sign or a space).
    """
    if isinstance(value, bool):
        raise ParseFailure(where, "not_an_integer")
    if isinstance(value, int):
        return value
    if (
        isinstance(value, str)
        and value.isascii()
        and value.isdigit()
        and len(value) <= INTEGER_TEXT_MAX_DIGITS
    ):
        return int(value)
    raise ParseFailure(where, "not_an_integer")


def validated[M: BaseModel](model: type[M], data: Mapping[str, object], where: str) -> M:
    """Build ``model`` from ``data``; a validation error becomes a ``ParseFailure``.

    A value of None is left out, so a field the model defaults (or allows to be None) takes its
    default, and a REQUIRED field that is None is reported as missing.

    The failure names the FIRST offending field of the model and the error type, never the value.

    Raises:
        ParseFailure: ``data`` does not satisfy the model.
    """
    try:
        return model.model_validate({key: item for key, item in data.items() if item is not None})
    except ValidationError as error:
        first = error.errors(include_input=False, include_url=False, include_context=False)[0]
        location = ".".join(str(part) for part in first["loc"]) or where
        raise ParseFailure(f"{where}.{location}", str(first["type"])) from None
