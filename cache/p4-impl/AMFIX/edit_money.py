from pathlib import Path
p = Path("src/trader_domain/risk_money.py")
t = p.read_text(encoding="utf-8")
def rep(old, new):
    global t
    assert t.count(old) == 1, old[:70]
    t = t.replace(old, new)
rep('''    n_fund``, exact. Per contract of an inverse one: ``CS x L_u / P_e`` (the USD loss of one
    contract at the stop is exactly ``CS x |P_e - S_x| / P_e``), rounded up to ``MONEY_QUANTUM``.
    A fee rebate (a negative rate) counts as zero: a rebate never makes a size larger.''',
'''    n_fund``, exact. Per contract of an inverse one: ``CS x |P_e - S_x| / P_e + CS x (c_e + c_x +
    max(0, side x funding rate) n_fund)``, rounded up to ``MONEY_QUANTUM``: the USD loss of one
    contract at the stop is exactly ``CS x |P_e - S_x| / P_e``, and a COIN-M fee or funding
    payment is the rate on the contract's USD face ``CS`` (a coin amount ``CS x rate / price``
    worth ``CS x rate`` at that price), the same exit fee as task R7's book rows.
    A fee rebate (a negative rate) counts as zero: a rebate never makes a size larger.''')
rep('''    adverse_funding = max(_ZERO, sign * Fraction(costs.funding_rate))
    loss = (
        abs(entry - exit_price)
        + max(_ZERO, Fraction(costs.entry_fee_rate)) * entry
        + max(_ZERO, Fraction(costs.exit_fee_rate)) * exit_price
        + entry * adverse_funding * costs.funding_intervals
    )
    if cs is None:
        return _exact_decimal(loss)
    return _up(cs * loss / entry)''',
'''    adverse_funding = max(_ZERO, sign * Fraction(costs.funding_rate))
    entry_fee = max(_ZERO, Fraction(costs.entry_fee_rate))
    exit_fee = max(_ZERO, Fraction(costs.exit_fee_rate))
    carry = entry_fee + adverse_funding * costs.funding_intervals
    if cs is None:
        loss = abs(entry - exit_price) + carry * entry + exit_fee * exit_price
        return _exact_decimal(loss)
    return _up(cs * abs(entry - exit_price) / entry + cs * (carry + exit_fee))''')
p.write_bytes(t.encode("utf-8"))
