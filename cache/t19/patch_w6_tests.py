from pathlib import Path

p = Path("tests/unit/domain/test_contract_family.py")
s = p.read_text(encoding="utf-8")
old = '''def test_a_product_of_two_forty_digit_numbers_is_exact() -> None:
    price = Decimal("1" * 40)
    qty = Decimal("9" * 40)
    exact = Decimal(int("1" * 40) * int("9" * 40))
    assert make_record().notional(price, qty) == exact
'''
new = '''def test_a_product_of_two_forty_digit_numbers_is_exact() -> None:
    """40 significant digits is the bound of the models; the leading digit is at position 0."""
    price = Decimal("1." + "1" * 39)
    qty = Decimal("9." + "9" * 39)
    exact = Decimal(int("1" * 40) * int("9" * 40)).scaleb(-78)
    assert make_record().notional(price, qty) == exact


def test_the_edges_of_the_supported_range_are_accepted() -> None:
    inverse = make_coin_m_record()
    assert inverse.coin_value(Decimal("1E-30"), Decimal("1E+30")) == Decimal(10) ** 62
    assert inverse.notional(Decimal("1E-30"), Decimal("1E+30")) == Decimal("1E+32")
    assert make_record().notional(Decimal("1E+30"), Decimal("1E-30")) == 1


@pytest.mark.parametrize(
    ("price", "qty"),
    [
        (Decimal("1E-31"), Decimal(1)),  # one position below the bound (wire finding W6)
        (Decimal("1E-200"), Decimal("1E+39")),
        (Decimal("1E-9999"), Decimal(1)),  # used to reach the quantize and raise InvalidOperation
        (Decimal("1E+31"), Decimal(1)),
        (Decimal(1), Decimal("1E+31")),
        (Decimal(1), Decimal("1E+9999")),
        (Decimal("1" * 41), Decimal(1)),  # 41 digits
        (Decimal(1), Decimal("1" * 41)),
    ],
)
def test_a_number_outside_the_supported_range_is_a_value_error_never_an_arithmetic_error(
    price: Decimal, qty: Decimal
) -> None:
    for record in (make_record(), make_coin_m_record()):
        with pytest.raises(ValueError, match="outside the supported range"):
            record.coin_value(price, qty)
        with pytest.raises(ValueError, match="outside the supported range"):
            record.notional(price, qty)
'''
assert s.count(old) == 1
p.write_text(s.replace(old, new, 1), encoding="utf-8", newline="\n")
