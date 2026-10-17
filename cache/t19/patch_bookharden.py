from pathlib import Path

p = Path("tests/unit/domain/test_order_book_hardening.py")
s = p.read_text(encoding="utf-8")


def rep(old, new):
    global s
    assert s.count(old) == 1, (s.count(old), old[:70])
    s = s.replace(old, new, 1)


rep(
    '''    with pytest.raises(ValueError, match="last_id"):
        DepthDelta("TESTUSDT", 2**63, 2**63, 1, 1, 1, (), ())
''',
    '''    with pytest.raises(ValueError, match="last_id"):
        DepthDelta("TESTUSDT", 2**63 - 1, 2**63, 1, 1, 1, (), ())
''',
)
rep(
    '''    for name, value in changes.items():
        if name == "bids":
            value = ((Decimal(97), Decimal(1)), (Decimal(98), Decimal(1)))
        object.__setattr__(snapshot, name, value)
''',
    '''    for name, value in changes.items():
        object.__setattr__(snapshot, name, value)
''',
)
rep(
    '''    ("bids in the wrong order", {"bids": (Decimal(98), Decimal(1)), }),
''',
    '''    ("bids in the wrong order", {"bids": ((Decimal(97), Decimal(1)), (Decimal(98), Decimal(1)))}),
''',
)
p.write_text(s, encoding="utf-8", newline="\n")
