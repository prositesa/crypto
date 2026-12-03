"""Canonical LE2 numeric input alias required by parameter DATA."""

from decimal import Decimal
from typing import Annotated

from pydantic import BeforeValidator, ValidationInfo

from trader_domain.lab_vocab import RawDecimal
from trader_domain.learn_stats import native_decimal


def _native_number(value: object, info: ValidationInfo) -> object:
    if info.mode == "python":
        if type(value) is not Decimal:
            raise ValueError("native learning values require Decimal, never numeric text")
        return native_decimal(value)
    return value


LearningRawDecimal = Annotated[RawDecimal, BeforeValidator(_native_number)]
