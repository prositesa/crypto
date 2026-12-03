"""Canonical LE1 native Decimal boundary required by parameter DATA."""

from decimal import Decimal


def native_decimal(value: Decimal) -> Decimal:
    """Finite native Decimal; official numeric text decoding belongs outside this kernel."""
    if type(value) is not Decimal:
        raise TypeError("learning arithmetic requires native Decimal, never float/bool/text")
    if not value.is_finite():
        raise ValueError("learning arithmetic requires finite Decimal")
    return value
