from pathlib import Path

p = Path("src/trader_domain/market_models.py")
s = p.read_text(encoding="utf-8")
old = """    time) or ``nextFundingTime`` of the REST row. A delivery contract has funding rate 0 and next
    funding 0: both are normal and are stored as they are. ``estimated_settle`` is the REST"""
new = """    time) or ``nextFundingTime`` of the REST row. A delivery contract has funding rate 0 and next
    funding 0: both are normal and are stored as they are. The converse does not hold: ``next_
    funding_ms == 0`` does NOT identify a delivery contract (LIVE 2026-10-10, wire finding W7: 51
    symbols had it in the arrays, 14 delivery contracts, 36 SETTLING perpetuals and one
    PENDING_TRADING perpetual); use ``ContractRecord.family`` and the status. All of them but the
    delivery contracts are not TRADING and are excluded from scoring. ``estimated_settle`` is the REST"""
assert s.count(old) == 1
p.write_text(s.replace(old, new, 1), encoding="utf-8", newline="\n")
