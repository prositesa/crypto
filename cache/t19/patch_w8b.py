from pathlib import Path

p = Path("tests/unit/domain/test_contract_family.py")
s = p.read_text(encoding="utf-8")
old = "out/41_CM_trades). Two of them exclude rounding (0.3107076881 and 0.0012089793) and two exclude\n    a ceiling, so cutting at the 8th decimal is the only rule that fits all four (wire finding W8).\n"
new = "out/41_CM_trades). Two of them exclude rounding (0.3107076881 and 0.0012089793) and all four\n    exclude a ceiling, so cutting at the 8th decimal is the only rule that fits all four (wire\n    finding W8).\n"
assert s.count(old) == 1
p.write_text(s.replace(old, new, 1), encoding="utf-8", newline="\n")
