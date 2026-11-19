"""Old-versus-new tables for the strict typed dispatch shortcuts and the Decimal identity.

``_typed`` gained three exact shortcuts and ``_same_native`` compares exact Decimals by their
text (repair 4). The original bodies are kept here verbatim as the oracle; every row must give
the same result (value and identity) or the same exception type and message. This qualifies
the two pure functions only, never a copy, currentness or ENTRY.
"""

from decimal import Decimal
from types import UnionType
from typing import (
    Annotated,
    Any,
    Generic,
    Literal,
    TypeAliasType,
    Union,
    cast,
    get_args,
    get_origin,
)

import pytest

from tests.unit.domain.test_checked_market_copy import _instrument
from trader_domain import market_source as source
from trader_domain.contract_family import ContractVenue
from trader_domain.market_models import DataSource, SessionType
from trader_domain.venues import InstrumentKey

_VARIADIC = 2

# The subject enum members of the table rows, pinned to their literal values.
assert DataSource.STREAM.value == "STREAM"
assert SessionType.NO_TRADING.value == "NO_TRADING"

type _Alias = int
type _UnionAlias = int | str


def _old_typed(value: object, annotation: object) -> object:  # noqa: C901, PLR0911
    """The original ``_typed`` body before repair 4, recursing into itself."""
    if isinstance(annotation, TypeAliasType):
        return _old_typed(value, annotation.__value__)
    origin, args = get_origin(annotation), get_args(annotation)
    if origin is Annotated:
        return _old_typed(value, args[0])
    if origin in (UnionType, Union):
        for alternative in args:
            try:
                return _old_typed(value, alternative)
            except (TypeError, ValueError):
                continue
        raise TypeError("a native original field has the wrong union member")
    if origin is Literal:
        if any(type(value) is type(item) and value == item for item in args):
            return value
        raise TypeError("an original literal field changed")
    if origin is tuple:
        if type(value) is not tuple:
            raise TypeError("an exact original tuple is required")
        if len(args) == _VARIADIC and args[1] is Ellipsis:
            return tuple(_old_typed(item, args[0]) for item in value)
        if len(value) != len(args):
            raise ValueError("an original tuple has the wrong arity")
        return tuple(_old_typed(item, kind) for item, kind in zip(value, args, strict=True))
    if not isinstance(annotation, type) or type(value) is not annotation:
        raise TypeError("an exact original native field type is required")
    return source._clone(value)


def _outcome(function: Any, value: object, annotation: object) -> tuple[str, object]:
    try:
        return ("value", function(value, annotation))
    except (TypeError, ValueError) as error:
        return (type(error).__name__, str(error))


_RECORD = _instrument().snapshot.record
_KEY = InstrumentKey(ContractVenue.USD_M, "BTCUSDT")

_ROWS: tuple[tuple[str, object, object], ...] = (
    ("alias", 3, _Alias),
    ("alias-wrong", "3", _Alias),
    ("union-alias", "a", _UnionAlias),
    ("annotated", 3, Annotated[int, "meta"]),
    ("annotated-wrong", 3.5, Annotated[int, "meta"]),
    ("literal", "a", Literal["a", 1]),
    ("literal-type", True, Literal[1]),
    ("literal-wrong", "b", Literal["a", 1]),
    ("union-first", 1, int | str),
    ("union-second", "x", int | str),
    ("union-none", None, int | None),
    ("union-wrong", 1.5, int | str),
    ("union-bool", True, int | str),
    ("typing-union", "x", Union[int, str]),  # noqa: UP007 - the typing spelling is the subject
    ("union-order", 1, str | int),
    ("tuple-fixed", (1, "a"), tuple[int, str]),
    ("tuple-arity", (1,), tuple[int, str]),
    ("tuple-member", (1, 2), tuple[int, str]),
    ("tuple-variadic", (1, 2, 3), tuple[int, ...]),
    ("tuple-variadic-wrong", (1, "2"), tuple[int, ...]),
    ("tuple-not-tuple", [1], tuple[int, ...]),
    ("tuple-bare", (1, 2), tuple),
    ("tuple-bare-wrong", [1, 2], tuple),
    ("generic", 1, Generic),
    ("int", 7, int),
    ("int-bool", True, int),
    ("bool", False, bool),
    ("str", "s", str),
    ("str-int", 1, str),
    ("none", None, type(None)),
    ("none-wrong", None, int),
    ("decimal", Decimal("1.50"), Decimal),
    ("decimal-int", 1, Decimal),
    ("float", 1.5, float),
    ("float-nan", float("nan"), float),
    ("enum", DataSource.STREAM, DataSource),
    ("enum-wrong", SessionType.NO_TRADING, DataSource),
    ("enum-str", "STREAM", DataSource),
    ("dataclass", _KEY, InstrumentKey),
    ("dataclass-wrong", _KEY, DataSource),
    ("pydantic", _RECORD, type(_RECORD)),
    ("pydantic-wrong", _KEY, type(_RECORD)),
    ("unsupported", object(), object),
)


@pytest.mark.parametrize(
    ("value", "annotation"), [row[1:] for row in _ROWS], ids=[row[0] for row in _ROWS]
)
def test_typed_shortcuts_give_the_original_result_or_the_original_error(
    value: object, annotation: object
) -> None:
    old, new = _outcome(_old_typed, value, annotation), _outcome(source._typed, value, annotation)
    assert old[0] == new[0]
    if old[0] != "value":
        assert old == new
        return
    assert source._same_native(old[1], new[1])
    assert type(old[1]) is type(new[1])
    # Immutable natives are returned unchanged by both; copies are fresh in both.
    assert (old[1] is value) == (new[1] is value)


def _old_same_decimal(left: Decimal, right: Decimal) -> bool:
    return left.as_tuple() == right.as_tuple()


_DECIMALS = (
    "0",
    "-0",
    "0E-7",
    "0.0000000",
    "1",
    "1.0",
    "1.00",
    "100",
    "1E+2",
    "1.0E+2",
    "-1.5",
    "65000.10",
    "65000.1",
    "NaN",
    "-NaN",
    "NaN123",
    "NaN0123",
    "sNaN",
    "sNaN1",
    "sNaN2",
    "-sNaN1",
    "Infinity",
    "-Infinity",
    "1E-1000",
    "123456789012345678901234567890.123456789",
)


@pytest.mark.parametrize("left", _DECIMALS)
@pytest.mark.parametrize("right", _DECIMALS)
def test_decimal_text_is_the_same_identity_as_the_original_tuple(left: str, right: str) -> None:
    first, second = Decimal(left), Decimal(right)
    assert source._same_native(first, second) is _old_same_decimal(first, second)
    built = Decimal(cast("Any", first.as_tuple()))
    assert source._same_native(first, built) is _old_same_decimal(first, built)
