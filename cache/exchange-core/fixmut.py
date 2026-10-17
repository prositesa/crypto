from pathlib import Path
p = Path(".cache/exchange-core/mutate.py")
lines = p.read_text(encoding="utf-8").splitlines(keepends=True)
out = []
for line in lines:
    if "must not be negative" in line:
        out.append('    ("trader_domain/exchange_models.py", "def _non_negative(value: Decimal) -> Decimal:\n    if value < 0:", "def _non_negative(value: Decimal) -> Decimal:\n    if False:"),\n')
        out.append('    ("trader_domain/exchange_models.py", "def _positive(value: Decimal) -> Decimal:\n    if value <= 0:", "def _positive(value: Decimal) -> Decimal:\n    if False:"),\n')
        out.append('    ("trader_domain/exchange_models.py", "or value != value.upper()", "or False"),\n')
        out.append('    ("trader_domain/exchange_models.py", "if _DECIMAL_TEXT.fullmatch(text) is None:", "if False:"),\n')
    else:
        out.append(line)
p.write_text("".join(out), encoding="utf-8", newline="\n")
