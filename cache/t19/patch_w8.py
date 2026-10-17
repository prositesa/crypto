from pathlib import Path

p = Path("tests/unit/domain/test_contract_family.py")
s = p.read_text(encoding="utf-8")
old = '''        (1, "82714.3", "0.00120898"),  # exact 0.0012089807...
    ],
)'''
new = '''        (1, "82714.3", "0.00120898"),  # exact 0.0012089807...
        (1, "82714.4", "0.00120897"),  # exact 0.0012089793...: rounding would give ...98 (out/41)
    ],
)'''
assert s.count(old) == 1
s = s.replace(old, new, 1)
old = '    """LIVE 2026-10-10, COIN-M BTCUSD_PERP trades: 3 of 3 ``baseQty`` values (coinm out/20)."""'
new = '''    """LIVE 2026-10-10, COIN-M BTCUSD_PERP trades: 4 of 4 ``baseQty`` values (coinm out/20 and
    out/41_CM_trades). Two of them exclude rounding (0.3107076881 and 0.0012089793) and two exclude
    a ceiling, so cutting at the 8th decimal is the only rule that fits all four (wire finding W8).
    """'''
assert s.count(old) == 1
s = s.replace(old, new, 1)
p.write_text(s, encoding="utf-8", newline="\n")
