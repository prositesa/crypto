"""Native model copies before serialization; no JSON normalization of unchecked fields."""

from __future__ import annotations

from decimal import Decimal
from enum import Enum
from types import UnionType
from typing import Annotated, Union, get_args, get_origin

from pydantic import BaseModel

from trader_domain.canonical_json import canonical_bytes
from trader_domain.contract_family import decimal_text
from trader_domain.risk_book import RiskScope
from trader_domain.risk_intent import TradeIntent, parse_intent_json
from trader_domain.risk_records import canonical_json
from trader_domain.venues import InstrumentKey

MAX_DEPTH = 32


def python_tree(value: object, depth: int = 0) -> object:  # noqa: PLR0911 - fixed native contract checks in one atomic operation
    if depth > MAX_DEPTH:
        raise ValueError("repository model nesting refused")
    if type(value) is InstrumentKey:
        return InstrumentKey(value.segment, value.symbol)
    if type(value) is RiskScope:
        return RiskScope(value.kind, value.venue)
    if isinstance(value, BaseModel):
        cls = type(value)
        if (
            set(vars(value)) != set(cls.model_fields)
            or value.__pydantic_extra__ is not None
            or value.__pydantic_private__ is not None
        ):
            raise ValueError("repository native fields/extra/private refused")
        return {name: python_tree(vars(value)[name], depth + 1) for name in cls.model_fields}
    if type(value) is dict:
        if any(type(key) is not str for key in value):
            raise ValueError("repository mapping keys refused")
        return {key: python_tree(item, depth + 1) for key, item in value.items()}
    if type(value) is tuple:
        return tuple(python_tree(item, depth + 1) for item in value)
    if type(value) is list:
        return [python_tree(item, depth + 1) for item in value]
    if isinstance(value, Enum) or type(value) in {Decimal, str, int, bool, bytes, type(None)}:
        return value
    raise ValueError("repository native value refused")


def model_copy[M: BaseModel](cls: type[M], value: object) -> M:
    if type(value) is not cls:
        raise ValueError("repository native model kind refused")
    return cls.model_validate(python_tree(value), strict=True)


def _intent_field(value: object, annotation: object, depth: int) -> object:
    """Check native output kinds BEFORE deriving the asymmetric intent wire input.

    Numeric/shape/bounds rules remain the public intent parser's responsibility.
    Removing a wire BeforeValidator by accepting strings here would silently repair
    unchecked native objects, so Decimal fields accept exactly native Decimal.
    """
    if depth > MAX_DEPTH:
        raise ValueError("repository intent nesting refused")
    origin, arguments = get_origin(annotation), get_args(annotation)
    if origin is Annotated:
        annotation = arguments[0]
        origin, arguments = get_origin(annotation), get_args(annotation)
    if origin in {Union, UnionType}:
        return _intent_optional(value, arguments, depth)
    if origin is tuple:
        if type(value) is not tuple or arguments[1:] != (Ellipsis,):
            raise ValueError("repository intent native tuple refused")
        return [_intent_field(item, arguments[0], depth + 1) for item in value]
    if isinstance(annotation, type) and issubclass(annotation, BaseModel):
        return _intent_model(value, annotation, depth + 1)
    if annotation is Decimal:
        if type(value) is not Decimal:
            raise ValueError("repository intent native Decimal required")
        canonical_bytes(value)
        return decimal_text(value)
    if isinstance(annotation, type) and issubclass(annotation, Enum):
        if type(value) is not annotation:
            raise ValueError("repository intent native enum required")
        return value.value
    if annotation in {str, int, bool, type(None)} and type(value) is annotation:
        return value
    raise ValueError("repository intent native scalar refused")


def _intent_optional(value: object, arguments: tuple[object, ...], depth: int) -> object:
    choices = tuple(item for item in arguments if item is not type(None))
    if value is None and type(None) in arguments:
        return None
    if len(choices) != 1:
        raise ValueError("repository intent native union refused")
    return _intent_field(value, choices[0], depth + 1)


def _intent_model(value: object, cls: type[BaseModel], depth: int) -> dict[str, object]:
    if type(value) is not cls or not isinstance(value, BaseModel):
        raise ValueError("repository intent native model kind refused")
    # Existing envelope/nesting guard, before any serialization or Decimal projection.
    python_tree(value)
    snapshot = vars(value).copy()
    return {
        name: _intent_field(snapshot[name], info.annotation, depth + 1)
        for name, info in cls.model_fields.items()
    }


def intent_copy(value: object) -> TradeIntent:
    """Fresh public validation of a strictly checked native intent, never JSON repair."""
    wire = _intent_model(value, TradeIntent, 0)
    return parse_intent_json(canonical_json(wire))
