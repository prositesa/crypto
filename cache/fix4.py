from pathlib import Path
p = Path('tests/architecture/rules/scope.py')
s = p.read_text(encoding='utf-8')
old = '''        "the only module that speaks WebSocket; read-only public streams",
    ),
)  # fmt: skip
'''
new = '''        "the only module that speaks WebSocket; read-only public streams",
    ),
    # --- the production stream hosts: fixed in code, in the composition root of the market group ---
    Grant(
        "src/trader/admin/ctl/market_real_wiring.py", "SCOPE-URL",
        "literal 'wss://fstream.binance.com'",
        f"{_PHASE_3}; BX-ENV-01; AR-D-06",
        "the production USD-M stream host (BX-CFG-01: composition root only, no option)",
    ),
    Grant(
        "src/trader/admin/ctl/market_real_wiring.py", "SCOPE-URL",
        "literal 'wss://dstream.binance.com'",
        f"{_PHASE_3}; BX-ENV-01; AR-D-06",
        "the production COIN-M stream host (BX-CFG-01: composition root only, no option)",
    ),
)  # fmt: skip
'''
assert s.count(old) == 1
s = s.replace(old, new)
old2 = "field. Today: the single module that imports websockets (task T3). SCOPE-TRADE, SCOPE-CRED,"
new2 = "field. Today: the single module that imports websockets (task T3) and the two production\n# stream hosts of the market composition root (task T16). SCOPE-TRADE, SCOPE-CRED,"
assert s.count(old2) == 1
s = s.replace(old2, new2)
p.write_text(s, encoding='utf-8', newline='\n')
