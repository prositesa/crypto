"""Writes .cache/p4-impl/R3/mutations.json (the five mutations of plan task R3, then our own)."""
import json
from pathlib import Path

PARSER = "src/trader/adapters/binance/parse_instrument_risk.py"
INPUTS = "src/trader_domain/risk_inputs.py"
PORTS = "src/trader_domain/risk_ports.py"
T_PARSER = "tests/unit/adapters/binance/test_parse_instrument_risk.py"
T_INPUTS = "tests/unit/risk/test_inputs.py"

M = [
    ("R3-M1", "maintMarginPercent read: the liquidation fee taken from maintMarginPercent (plan R3)", PARSER,
     '        "liquidation_fee": _optional_decimal(obj, "liquidationFee", where),\n',
     '        "liquidation_fee": _optional_decimal(obj, "maintMarginPercent", where),\n', [T_PARSER]),
    ("R3-M1b", "maintMarginPercent read: a required read of maintMarginPercent added to the row (plan R3)", PARSER,
     '        "base_asset": _field(obj, "baseAsset", where),\n',
     '        "base_asset": _field(obj, "baseAsset", where) if _field(obj, "maintMarginPercent", where) else None,\n',
     [T_PARSER]),
    ("R3-M2", "MIN_NOTIONAL required on COIN-M (plan R3)", PARSER,
     '            None if coin_m else _filter_decimal(filters, "MIN_NOTIONAL", "notional", where)\n',
     '            _filter_decimal(filters, "MIN_NOTIONAL", "notional", where)\n', [T_PARSER]),
    ("R3-M3", "contract size defaulted to 100 (plan R3)", PARSER,
     '            Decimal(_integer(_field(obj, "contractSize", where), f"{where}.contractSize"))\n',
     '            Decimal(100)\n', [T_PARSER]),
    ("R3-M4", "market max qty taken from LOT_SIZE (plan R3)", PARSER,
     '        "market_max_qty": _filter_decimal(filters, "MARKET_LOT_SIZE", "maxQty", where),\n',
     '        "market_max_qty": _filter_decimal(filters, "LOT_SIZE", "maxQty", where),\n', [T_PARSER]),
    ("R3-M5", "SYNTHETIC admitted on LIVE: bracket_admissible returns True for the synthetic table (plan R3)", INPUTS,
     '        return book in SYNTHETIC_BRACKET_BOOKS\n', '        return True\n', [T_INPUTS]),
    ("R3-M5b", "SYNTHETIC admitted on LIVE: LIVE added to the synthetic books (plan R3)", INPUTS,
     'SYNTHETIC_BRACKET_BOOKS: Final = frozenset({RiskBook.BACKTEST, RiskBook.SIMULATION, RiskBook.PAPER})\n',
     'SYNTHETIC_BRACKET_BOOKS: Final = frozenset(RiskBook)\n', [T_INPUTS]),
    ("R3-M6", "liquidity proxy on PAPER (hand-off H-5, amendment 4)", INPUTS,
     'PROXY_LIQUIDITY_BOOKS: Final = frozenset({RiskBook.BACKTEST, RiskBook.SIMULATION})\n',
     'PROXY_LIQUIDITY_BOOKS: Final = frozenset({RiskBook.BACKTEST, RiskBook.SIMULATION, RiskBook.PAPER})\n',
     [T_INPUTS]),
    ("R3-M7", "the position control side blocks the other side (own)", INPUTS,
     '            return control == direction.value\n', '            return control != direction.value\n',
     [T_INPUTS, T_PARSER]),
    ("R3-M8", "an unknown position control text passes (own: UNKNOWN is never PASS)", INPUTS,
     '            return control == direction.value\n        return True\n',
     '            return control == direction.value\n        return False\n', [T_INPUTS]),
    ("R3-M9", "the depth band measured from the best bid instead of the mid (own)", INPUTS,
     '    mid = _ARITHMETIC.divide(_ARITHMETIC.add(best_bid, best_ask), _TWO)\n', '    mid = best_bid\n',
     [T_INPUTS]),
    ("R3-M10", "a COIN-M depth notional taken as price x contracts (own)", INPUTS,
     '            if contract_size is not None\n', '            if contract_size is None\n', [T_INPUTS]),
    ("R3-M11", "a band that is not reached called complete (own)", INPUTS,
     '        bid_complete=bid_edge or bids_whole,\n', '        bid_complete=True,\n', [T_INPUTS]),
    ("R3-M12", "the spread comparison counts the limit itself as too wide (own)", INPUTS,
     '        return width > _ARITHMETIC.multiply(limit_bps, _ARITHMETIC.add(ask, bid))\n',
     '        return width >= _ARITHMETIC.multiply(limit_bps, _ARITHMETIC.add(ask, bid))\n', [T_INPUTS]),
    ("R3-M13", "the oldest real bracket table wins (own)", INPUTS,
     '        key=lambda table: (-(table.as_of_utc_ns or 0), _SOURCE_RANK[table.source]),\n',
     '        key=lambda table: ((table.as_of_utc_ns or 0), _SOURCE_RANK[table.source]),\n', [T_INPUTS]),
    ("R3-M14", "a dry run may carry an executable approval (own)", PORTS,
     '            and not verdict.dry_run\n', '', [T_INPUTS]),
    ("R3-M15", "a contract size accepted on a USD-M spec (own)", INPUTS,
     '        if coin_m != (self.contract_size is not None):\n',
     '        if coin_m and self.contract_size is None:\n', [T_INPUTS]),
    ("R3-M16", "a delivery contract accepted without its delivery time (own)", INPUTS,
     '        if self.family.is_delivery and self.delivery_ms is None:\n',
     '        if self.family.is_delivery and self.delivery_ms is None and False:\n', [T_INPUTS]),
]

out = [
    {"id": i, "edit": e, "path": p, "old": o, "new": n, "tests": t}
    for i, e, p, o, n, t in M
]
target = Path(__file__).resolve().parent / "mutations.json"
target.write_text(json.dumps(out, indent=1), encoding="utf-8")
root = Path(__file__).resolve().parents[3]
for item in out:
    text = (root / item["path"]).read_text(encoding="utf-8")
    count = text.count(item["old"])
    print(item["id"], count)
