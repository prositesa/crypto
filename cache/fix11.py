from pathlib import Path

p = Path("tests/unit/ctl/test_market_render.py")
s = p.read_text(encoding="utf-8")


def sub(old: str, new: str, count: int = 1) -> None:
    global s
    assert s.count(old) == count, (old, s.count(old))
    s = s.replace(old, new)


sub(
    '    text = "\n".join(render.feeds_block(replace(facts, connections=connections)))\n    assert "2 reconnects',
    '    block = render.feeds_block(replace(facts, connections=connections))\n    text = " ".join(" ".join(block).split())\n    assert "2 reconnects',
)
sub('"FAILED: 1 of 3 checks failed (1 WARN, 1 FAIL, 1 UNKNOWN)."', '"FAILED: 1 of 3 checks failed (0 PASS, 1 WARN, 1 FAIL, 1 UNKNOWN)."')
p.write_text(s, encoding="utf-8", newline="\n")
