from pathlib import Path


def patch(path, pairs):
    p = Path(path)
    s = p.read_text(encoding="utf-8")
    for old, new in pairs:
        assert s.count(old) == 1, (path, old[:60])
        s = s.replace(old, new, 1)
    p.write_text(s, encoding="utf-8", newline="\n")


patch("src/trader/marketdata/refresh.py", [(
    "dropped and counted (T9\n        concurrency review F3): its rows describe the market before the stall.",
    "dropped and counted\n        (chunk B concurrency review F3): its rows describe the market before the stall.")])
patch("src/trader/marketdata/reconcile.py", [(
    "stamp a fresh proof on pre-stall data (T9\n        concurrency review F3). The next pass reads again at once.",
    "stamp a fresh proof on pre-stall data\n        (chunk B concurrency review F3). The next pass reads again at once.")])
patch("src/trader/marketdata/book_sync.py", [(
    '"""A depth or book top sink raised for ``symbol``: withdraw its book (concurrency review F6).',
    '"""A depth or book top sink raised for ``symbol``: withdraw its book (concurrency F6).')])
patch("src/trader/marketdata/ingest.py", [
    ("    counts the exceptions that a depth or book top sink raised (a bug there, concurrency review F6): the\n    frame is lost, the link is not.",
     "    counts the exceptions that a depth or book top sink raised (a bug there, concurrency review\n    F6): the frame is lost, the link is not."),
    ("        (concurrency review F6), while the listener, the rate sink and the generation hook were already\n        isolated by the supervisor.",
     "        (concurrency review F6), while the listener, the rate sink and the generation hook were\n        already isolated by the supervisor."),
])
