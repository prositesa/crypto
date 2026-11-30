"""Explicit derived-PAPER persistence policy; exchange money keeps GL40/30.

User 2026-10-29: store the current Core400 computed Decimal without any further
rounding, within the existing1024-character canonical numeric SQL fields. This
is a lossless finite computed value, not an analytical rational result.
"""

import re
from decimal import Decimal
from enum import StrEnum
from typing import Final

from trader_domain.contract_family import decimal_text


class PaperMoneyCodec(StrEnum):
    DERIVED_V1 = "PAPER_DERIVED_DECIMAL_V1"


PAPER_MONEY_CODEC_FIELD: Final = "paper_money_codec"
PAPER_MONEY_MAX_DIGITS: Final = 400
PAPER_MONEY_MAX_TEXT: Final = 1024
_PLAIN: Final = re.compile(r"-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?", re.ASCII)


def paper_decimal_text(value: Decimal) -> str:
    """Exact canonical text, with a length proof before fixed-point allocation."""
    if type(value) is not Decimal or not value.is_finite():
        raise ValueError("derived PAPER money requires a finite native Decimal")
    parts = value.as_tuple()
    if not value:
        return "0"
    digits = list(parts.digits)
    exponent = int(parts.exponent)
    while digits[-1] == 0:
        digits.pop()
        exponent += 1
    if len(digits) > PAPER_MONEY_MAX_DIGITS:
        raise ValueError("derived PAPER money exceeds Core400 significant coefficient policy")
    point = len(digits) + exponent
    if exponent >= 0:
        length = point
    elif point > 0:
        length = len(digits) + 1
    else:
        length = 2 - exponent
    length += int(parts.sign)
    if length > PAPER_MONEY_MAX_TEXT:
        raise ValueError("derived PAPER money exceeds existing1024-character SQL field")
    text = decimal_text(value)
    if len(text) != length or _PLAIN.fullmatch(text) is None:
        raise ValueError("derived PAPER money canonical text changed")
    return text


def paper_decimal_from_text(text: str) -> Decimal:
    """Reject noncanonical, oversized, nonfinite or unknown textual forms."""
    if (
        type(text) is not str
        or not 0 < len(text) <= PAPER_MONEY_MAX_TEXT
        or _PLAIN.fullmatch(text) is None
    ):
        raise ValueError("derived PAPER money requires bounded canonical numeric text")
    value = Decimal(text)
    if paper_decimal_text(value) != text:
        raise ValueError("derived PAPER money text is not canonical")
    if not value:
        return Decimal(0)
    parts = value.as_tuple()
    digits = list(parts.digits)
    exponent = int(parts.exponent)
    while digits[-1] == 0:
        digits.pop()
        exponent += 1
    return Decimal((parts.sign, tuple(digits), exponent))
