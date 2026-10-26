"""Native model copies before serialization; no JSON normalization of unchecked fields."""

from __future__ import annotations

from decimal import Decimal
from enum import Enum

from pydantic import BaseModel

from trader_domain.risk_book import RiskScope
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
