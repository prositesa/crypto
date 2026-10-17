from pathlib import Path

p = Path("tests/unit/ctl/test_market_render.py")
s = p.read_text(encoding="utf-8")


def sub(old: str, new: str, count: int = 1) -> None:
    global s
    assert s.count(old) == count, (old, s.count(old))
    s = s.replace(old, new)


sub(
    "    table = render.symbols_block(facts, show_all=False)\n    rows = table[1:-1]\n    assert len(rows) == MAX_ROWS\n",
    "    table = render.symbols_block(facts, show_all=False)\n    rows = [line for line in table[1:-1] if not line.startswith(CONTINUATION)]\n    assert len(rows) == MAX_ROWS\n",
)
sub(
    "    table = render.symbols_block(facts, show_all=True)\n    assert len(table) == 1 + len(scored_names(facts))\n",
    "    table = render.symbols_block(facts, show_all=True)\n    rows = [line for line in table[1:] if not line.startswith(CONTINUATION)]\n    assert len(rows) == len(scored_names(facts))\n",
)
sub(
    '    row = next(r for r in render.symbols_block(facts, show_all=False) if "BTCUSD_PERP" in r)\n    cells = row.split()\n',
    '    block = render.symbols_block(facts, show_all=False)\n    row = next(r for r in block if "BTCUSD_PERP" in r)\n    cells = row.split()\n',
)
sub('    assert "reference" in row\n', '    assert "reference" in " ".join(block)\n')
sub(
    "CHINESE = (",
    'CONTINUATION = " " * 6\n"""A line that continues the note of the row above it starts with this."""\nCHINESE = (',
)
p.write_text(s, encoding="utf-8", newline="\n")
