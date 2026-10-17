from pathlib import Path

p = Path("src/trader_domain/market_models.py")
s = p.read_text(encoding="utf-8")
start = s.index("    funding 0: both are normal and are stored as they are. The converse does not hold")
end = s.index("    ``estimatedSettlePrice``; the stream's ``ap`` field")
new = """    funding 0: both are normal and are stored as they are. The converse does not hold: ``next_
    funding_ms == 0`` does NOT identify a delivery contract (LIVE 2026-10-10, wire finding W7: 51
    symbols had it in the arrays, 14 delivery contracts, 36 SETTLING perpetuals and one
    PENDING_TRADING perpetual). Among TRADING symbols only the delivery contracts have it; use
    ``ContractRecord.family`` and the status, never this field. ``estimated_settle`` is the REST
"""
s = s[:start] + new + s[end:]
p.write_text(s, encoding="utf-8", newline="\n")
