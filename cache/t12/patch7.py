def edit(path, pairs):
    s = open(path, encoding="utf-8", newline="").read()
    for old, new in pairs:
        assert old in s, (path, old[:70])
        s = s.replace(old, new, 1)
    open(path, "w", encoding="utf-8", newline="").write(s)


edit(
    "src/trader/marketdata/__init__.py",
    [
        (
            "``rotation`` (make-before-break) and ``supervisor`` (the asyncio shell with an idempotent ``start``\nand ``stop``).\n",
            "``rotation`` (make-before-break) and ``supervisor`` (the asyncio shell with an idempotent ``start``\nand ``stop``). Task T12 added the local order books: ``book_sync`` (the synchronous\n``BookSynchroniser``: builds, keeps and withdraws the books of the watch set, per connection\ngeneration), ``resync`` (the hourly allowance, the backoff and the common cause rule), ``topcheck``\n(the late-binding cross-check of a book top with the ``bookTicker`` stream) and ``snapshots`` (the\nasyncio shell: the paced snapshot scheduler and the make-before-break hook of the books).\n",
        ),
    ],
)
print("ok")
