"""Shared strict record base for the learning (LE1/LE2) and lab records (pure L0).

Explicit caller facts describe reproducibility, never authentication or permission to trade.
No configuration defaults, host clocks, entropy, storage or strategy grammar live here.
This is the subset of Codex PR #28's BT1 module that LE1/LE2 import; the Phase 12 result
labels and contexts arrive with their own task and only append to this module.
"""

import hashlib
from decimal import Decimal
from typing import Annotated, Self

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StrictInt,
    StrictStr,
)

from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.exchange_models import to_decimal
from trader_domain.risk_records import ExactDecimal, plain_object

INT64_MAX = (1 << 63) - 1
MAX_REF_CHARS = 160
Ref = Annotated[StrictStr, Field(min_length=1, max_length=MAX_REF_CHARS)]
Nanoseconds = Annotated[StrictInt, Field(ge=0, le=INT64_MAX)]
RawDecimal = Annotated[ExactDecimal, AfterValidator(to_decimal)]
MAX_DECIMAL_TEXT_CHARS = 4096
"""Engineering allocation bound for one derived numeric text, not a money/value limit."""


def _record_decimal(value: Decimal) -> Decimal:
    if value == 0:
        return value
    sign, digits, exponent = value.as_tuple()
    if not isinstance(exponent, int):
        raise TypeError("record decimal must be finite")
    if exponent >= 0:
        size = sign + len(digits) + exponent
    elif len(digits) + exponent > 0:
        size = sign + len(digits) + 1
    else:
        size = sign + 2 - exponent
    if size > MAX_DECIMAL_TEXT_CHARS:
        raise ValueError("derived decimal text exceeds its allocation bound")
    return value


RecordDecimal = Annotated[ExactDecimal, AfterValidator(_record_decimal)]


class LabModel(BaseModel):
    """Strict frozen data, revalidated when reused; one existing canonical JSON encoder."""

    model_config = ConfigDict(
        strict=True,
        frozen=True,
        extra="forbid",
        validate_default=True,
        revalidate_instances="always",
        allow_inf_nan=False,
    )

    def canonical_bytes(self) -> bytes:
        """No serializer repair of a corrupt native model; Decimal stays exact text."""
        checked = type(self).model_validate(self)
        return canonical_bytes(plain_object(checked.model_dump(mode="python", warnings="error")))

    def digest(self) -> str:
        """Content identity only, not an authenticated source proof."""
        return hashlib.sha256(self.canonical_bytes()).hexdigest()

    @classmethod
    def from_bytes(cls, data: bytes) -> Self:
        """Reject duplicate keys/fractional JSON numbers before the typed JSON reader."""
        loads_strict(data)
        return cls.model_validate_json(data, strict=True)
