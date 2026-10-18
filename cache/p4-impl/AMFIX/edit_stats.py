from pathlib import Path
p = Path("src/trader_domain/risk_stats.py")
t = p.read_text(encoding="utf-8")
def rep(old, new):
    global t
    assert t.count(old) == 1, old[:70]
    t = t.replace(old, new)
rep('''    """Per day, ``max(-0.99, z x sigma_now)`` with ``z = r_t / sigma_(t-1)`` (the EWMA sigma known
    the day before, floored at the coin's sigma floor); empty for too short a series."""''',
'''    """Per day, ``max(-0.99, z x sigma_now)`` with ``z = r_t / sigma_(t-1)``, the EWMA sigma known
    the day before as it is (plan R5: the family floors apply to the volatility estimate, not to
    this denominator; a floor there would shrink the scenario of a jump after a calm spell); empty
    for too short a series.

    Raises:
        StatsError: CALC_FAILURE for a zero ``sigma_(t-1)`` (a flat stretch of the 1d series has
            no z), STATS_UNAVAILABLE for a 1d series that is not usable.
    """''')
rep('''    lowest, scale = float(sigma_floor(item.family, method)), float(sigma)
    moves: dict[int, Decimal] = {}''', '''    scale = float(sigma)
    moves: dict[int, Decimal] = {}''')
rep('''        z = returns[index - 1] / max(math.sqrt(known), lowest)
''', '''        if known <= 0:
            raise _failure(f"the 1d EWMA sigma of {item.coin} is zero: no z")
        z = returns[index - 1] / math.sqrt(known)
''')
p.write_bytes(t.encode("utf-8"))
