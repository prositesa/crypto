from pathlib import Path

p = Path("tests/unit/domain/test_contract_family.py")
s = p.read_text(encoding="utf-8")
old = '    exact = Decimal(int("1" * 40) * int("9" * 40)).scaleb(-78)\n'
new = '    exact = Decimal(f"{int("1" * 40) * int("9" * 40)}E-78")  # a string is converted exactly\n'
assert s.count(old) == 1
p.write_text(s.replace(old, new, 1), encoding="utf-8", newline="\n")
