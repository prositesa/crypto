def edit(path, pairs):
    s = open(path, encoding="utf-8", newline="").read()
    for old, new in pairs:
        assert old in s, (path, old[:70])
        s = s.replace(old, new, 1)
    open(path, "w", encoding="utf-8", newline="").write(s)


edit(
    "tests/unit/marketdata/test_book_sync_core.py",
    [
        (
            "    for index in range(4):\n        base = 106 + index * 10\n        world.feed(BTC, base, base + 4, base - 1, asks=deep)\n        world.tick(BTC, base + 5)\n    assert world.sync.counters.book_tops_checked == 4",
            "    last = 105\n    for _ in range(4):\n        world.feed(BTC, last + 1, last + 5, last, asks=deep)\n        last += 5\n        world.tick(BTC, last + 1)\n    assert world.sync.counters.book_tops_checked == 4",
        ),
    ],
)
print("ok")
