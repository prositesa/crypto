from pathlib import Path
p = Path("src/trader_domain/exchange_models.py")
t = p.read_text(encoding="utf-8")
a = t.index("def _positive(value: Decimal)")
b = t.index("Amount = Annotated")
t = t[:a] + t[b:]
a = t.index("Positive = Annotated[")
b = t.index("TimeMs = Annotated")
t = t[:a] + t[b:]
p.write_text(t, encoding="utf-8", newline="\n")
