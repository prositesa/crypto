# Add AFTER original-source RED only: new helper does not exist on original kernel.
# Additional imports: from decimal import Inexact, localcontext
# Additional import: from trader_safebox.guard.money import exact_decimal

@pytest.mark.parametrize("value", [F(0), F(1), F(-3, 20), F(7, 8), F(1, 5**40), F(12345, 10**39)])
def test_exact_terminating_values_ignore_the_ambient_context(value: F) -> None:
    with localcontext() as context:
        context.prec = 3
        context.traps[Inexact] = True
        assert F(exact_decimal(value)) == value


@pytest.mark.parametrize("value", [F(1, 3), F(2, 7)])
def test_exact_decimal_refuses_nonterminating_denominators(value: F) -> None:
    with pytest.raises(GuardInputError, match="terminating"):
        exact_decimal(value)


@pytest.mark.parametrize("value", [D("0.1"), 1, True, 0.1])
def test_exact_decimal_requires_an_exact_fraction(value: object) -> None:
    with pytest.raises(GuardInputError, match="Fraction"):
        exact_decimal(value)  # type: ignore[arg-type]  # exact runtime type boundary
