from pathlib import Path

path = Path("tests/unit/domain/test_order_book.py")
text = path.read_text(encoding="utf-8")
pairs = [
    ('    removals = (("101", "0"), ("102", "0"))\n    assert book.apply(make_delta(101, 110, 100, asks=removals)) is ApplyOutcome.APPLIED\n',
     '    removal = (("101", "0"),)  # four levels become three: still at the minimum, not THIN\n    assert book.apply(make_delta(101, 110, 100, asks=removal)) is ApplyOutcome.APPLIED\n'),
    ('    assert after.asks[0][0] == number("103")  # the touch moved two levels toward the frontier\n',
     '    assert after.asks[0][0] == number("102")  # the touch moved toward the frontier\n'),
    ('    assert after.known_depth_bps_ask == pytest.approx(10_000 / 103)  # (104 - 103) / 103\n',
     '    assert after.known_depth_bps_ask == pytest.approx(20_000 / 102)  # (104 - 102) / 102\n'),
]
for old, new in pairs:
    assert old in text, old
    text = text.replace(old, new)
path.write_text(text, encoding="utf-8")
