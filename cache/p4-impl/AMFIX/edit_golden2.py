from pathlib import Path
p = Path("tests/unit/risk/test_risk_math_golden.py")
t = p.read_text(encoding="utf-8")
def rep(old, new):
    global t
    assert t.count(old) == 1, old[:70]
    t = t.replace(old, new)
rep('''def test_the_inverse_loss_per_contract_is_the_linear_loss_per_unit_of_price_times_cs() -> None:
    terms = costs(entry_fee="0.0005", exit_fee="0.0005", funding="0.0001", intervals=3)
    linear = loss_per_unit(
        side=SHORT,
        entry_price=Decimal(4_000),
        stop_price=Decimal(4_100),
        stop_slippage=Decimal("1.5"),
        costs=terms,
        contract_size=None,
    )
    inverse = loss_per_unit(''', '''def test_the_inverse_loss_per_contract_is_the_move_over_the_entry_plus_rates_on_the_face() -> None:
    terms = costs(entry_fee="0.0005", exit_fee="0.0005", funding="0.0001", intervals=3)
    inverse = loss_per_unit(''')
rep('''        contract_size=captured_spec("ETHUSD_PERP").contract_size,
    )
    assert Fraction(inverse) == ceil_to(
        Fraction(10) * Fraction(linear) / 4_000, Fraction(MONEY_QUANTUM)
    )
''', '''        contract_size=captured_spec("ETHUSD_PERP").contract_size,
    )
    # the short's stop 4,100 slips 2 x 1.5 to 4,103; fees and the adverse funding (a short pays a
    # negative rate only, so none here) are rates on the contract's USD face of 10
    face = Fraction(10)
    move = face * (Fraction(4_103) - 4_000) / 4_000
    assert Fraction(inverse) == ceil_to(move + face * Fraction("0.001"), Fraction(MONEY_QUANTUM))


def test_the_inverse_exit_fee_is_the_rate_on_the_contract_face() -> None:
    # review A-math F3: 100 USD contracts, long 100,000 stopped at 90,000, exit fee 0.05%: the move
    # costs 100 x 10,000 / 100,000 = 10 USD, the exit fee 100 x 0.0005 = 0.05 USD (the coin fee
    # 100 x 0.0005 / 90,000 BTC is worth 0.05 USD at the exit), 10.05 in all
    for side, stop in ((LONG, Decimal(90_000)), (SHORT, Decimal(110_000))):
        loss = loss_per_unit(
            side=side,
            entry_price=Decimal(100_000),
            stop_price=stop,
            stop_slippage=Decimal(0),
            costs=costs(exit_fee="0.0005"),
            contract_size=Decimal(100),
        )
        assert loss == Decimal("10.05")
''')
p.write_bytes(t.encode("utf-8"))
