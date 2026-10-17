from pathlib import Path

p = Path("tests/unit/config/test_market_data_keys.py")
s = p.read_text(encoding="utf-8")


def rep(old, new):
    global s
    assert s.count(old) == 1, (s.count(old), old[:70])
    s = s.replace(old, new, 1)


rep(
    '''    rows = [
        int_row(low, default_of(high) + 10),
        int_row(high, default_of(high) + 20 + room_of(low)),
    ]
    settings = build_settings(valid_bootstrap(), rows)
''',
    '''    rows = [
        int_row(low, default_of(high) + 10),
        int_row(high, default_of(high) + 20 + room_of(low)),
    ]
    if low is k.DATA_VERIFY_INTERVAL_S:  # a book lives longer than the proofs that verify it
        rows.append(int_row(k.BOOK_VERIFY_MAX_AGE_S, default_of(high) + 40 + room_of(low)))
    settings = build_settings(valid_bootstrap(), rows)
''',
)
rep(
    '''    rows = [int_row(k.DATA_VERIFY_INTERVAL_S, 179), int_row(k.DATA_VERIFY_MAX_AGE_S, 200)]
    assert build_settings(valid_bootstrap(), rows).values["data.verify_interval_s"] == 179
''',
    '''    rows = [
        int_row(k.DATA_VERIFY_INTERVAL_S, 179),
        int_row(k.DATA_VERIFY_MAX_AGE_S, 200),
        int_row(k.BOOK_VERIFY_MAX_AGE_S, 200),  # and the books outlive the proofs too
    ]
    assert build_settings(valid_bootstrap(), rows).values["data.verify_interval_s"] == 179
''',
)
p.write_text(s, encoding="utf-8", newline="\n")
