from pathlib import Path

p = Path("src/trader_domain/contract_family.py")
s = p.read_text(encoding="utf-8")
old = '''def _check_price_and_quantity(price: Decimal, qty: Decimal) -> None:
    price_value: object = price
    qty_value: object = qty
    if not isinstance(price_value, Decimal) or not price_value.is_finite() or price_value <= 0:
        raise ValueError("price must be a finite Decimal above zero")
    if not isinstance(qty_value, Decimal) or not qty_value.is_finite() or qty_value < 0:
        raise ValueError("quantity must be a finite Decimal, zero or more")
'''
new = '''def _in_range(value: Decimal) -> bool:
    """True when ``value`` is inside the bounds every number of the models obeys (40 digits and an
    exponent of at most 30), so that the exact arithmetic below can never run out of precision."""
    return (
        len(value.as_tuple().digits) <= DECIMAL_MAX_DIGITS
        and abs(value.adjusted()) <= DECIMAL_MAX_EXPONENT
    )


def _check_price_and_quantity(price: Decimal, qty: Decimal) -> None:
    price_value: object = price
    qty_value: object = qty
    if not isinstance(price_value, Decimal) or not price_value.is_finite() or price_value <= 0:
        raise ValueError("price must be a finite Decimal above zero")
    if not isinstance(qty_value, Decimal) or not qty_value.is_finite() or qty_value < 0:
        raise ValueError("quantity must be a finite Decimal, zero or more")
    # A finite number outside the bounds used to reach the quantize of ``coin_value`` and raise
    # decimal.InvalidOperation instead of the documented ValueError (wire finding W6).
    if not (_in_range(price_value) and _in_range(qty_value)):
        raise ValueError("price or quantity is outside the supported range")
'''
assert s.count(old) == 1
s = s.replace(old, new, 1)
old = "    DECIMAL_MAX_DIGITS,\n    Asset,"
new = "    DECIMAL_MAX_DIGITS,\n    DECIMAL_MAX_EXPONENT,\n    Asset,"
assert s.count(old) == 1
s = s.replace(old, new, 1)
p.write_text(s, encoding="utf-8", newline="\n")
