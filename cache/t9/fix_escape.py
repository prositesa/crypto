from pathlib import Path

path = Path("C:/Users/NSDAA/CRYPTO/tests/unit/domain/test_market_quality.py")
text = path.read_text(encoding="utf-8")
old = '{"evidence": (("' + chr(0xE9) + '", 1),)},'
new = '{"evidence": (("' + "\\" + "u00e9" + '", 1),)},'
assert text.count(old) == 1
path.write_text(text.replace(old, new), encoding="utf-8", newline="\n")
