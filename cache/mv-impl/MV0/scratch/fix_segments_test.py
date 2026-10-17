from pathlib import Path
p = Path("tests/unit/domain/test_contract_segments.py")
t = p.read_text(encoding="utf-8")
subs = [
('''_DIGITS: Final = st.integers(min_value=1, max_value=10**40 - 1)
_EXPONENTS: Final = st.integers(min_value=-18, max_value=8)


def _decimal(digits: int, exponent: int) -> Decimal:
    return Decimal(digits).scaleb(exponent)


@given(
    q=_DIGITS, qe=_EXPONENTS, v=_DIGITS, ve=_EXPONENTS, p=_DIGITS, pe=_EXPONENTS,
)  # fmt: skip
def test_the_okx_notional_is_exact_for_every_number_of_forty_digits(
    q: int, qe: int, v: int, ve: int, p: int, pe: int
) -> None:
    """The product of three numbers of 40 digits is never rounded (``_TRIPLE_ARITHMETIC``)."""
    qty, value, price = _decimal(q, qe), _decimal(v, ve), _decimal(p, pe)
''', '''_DIGITS: Final = st.integers(min_value=1, max_value=10**40 - 1)
_LEADING: Final = st.integers(min_value=-20, max_value=20)


@st.composite
def _numbers(draw: st.DrawFn) -> Decimal:
    """A positive Decimal of 1 to 40 digits whose leading digit is at 10**-20 to 10**20 (inside the
    bounds of the models); built from text, so no context rounds it."""
    digits = draw(_DIGITS)
    exponent = draw(_LEADING) - (len(str(digits)) - 1)
    return Decimal(f"{digits}E{exponent}")


@given(qty=_numbers(), value=_numbers(), price=_numbers())
def test_the_okx_notional_is_exact_for_every_number_of_forty_digits(
    qty: Decimal, value: Decimal, price: Decimal
) -> None:
    """The product of three numbers of 40 digits is never rounded (``_TRIPLE_ARITHMETIC``)."""
'''),
]
for old, new in subs:
    assert t.count(old) == 1, old[:50]
    t = t.replace(old, new)
p.write_text(t, encoding="utf-8", newline="\n")
