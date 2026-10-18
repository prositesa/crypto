from pathlib import Path
p = Path("tests/unit/risk/test_book.py")
t = p.read_text(encoding="utf-8")
def rep(old, new):
    global t
    assert t.count(old) == 1, old[:60]
    t = t.replace(old, new)
rep('''    # One unit: 100 / 5 margin plus 0.0005 x 100 fee = 20.05 USD; 1,000 / 20.05 = 49.875...
    assert pool.unit_use == Decimal("20.05")
    assert pool.max_quantity == Decimal("49.875")''',
'''    # One unit at leverage 1 (the leverage is chosen after the caps): the cost to open 100 (a LIMIT
    # long assumes its order price, no open loss) plus 0.0005 x 100 fee = 100.05 USD;
    # 1,000 / 100.05 = 9.995...
    assert pool.unit_use == Decimal("100.05")
    assert pool.max_quantity == Decimal("9.995")''')
rep('''        "max_stress_loss_fraction": (Fraction(LIMITS.max_stress_loss_fraction) * e - stress_used)
        / unit_stress,''',
'''        # The total stress cap takes one unit at its leverage-free bound |N| x s.
        "max_stress_loss_fraction": (Fraction(LIMITS.max_stress_loss_fraction) * e - stress_used)
        / (100 * Fraction(STRESS)),''')
rep('''        "available_balance": Fraction(EQUITY) / 20,''',
'''        # The pool takes one unit's cost to open at leverage 1.
        "available_balance": Fraction(EQUITY) / 100,''')
p.write_bytes(t.encode("utf-8"))
