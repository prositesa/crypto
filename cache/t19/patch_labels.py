from pathlib import Path

for path, pairs in {
    "src/trader/marketdata/book_sync.py": [("(T9 review F6)", "(concurrency review F6)")],
    "src/trader/marketdata/ingest.py": [
        ("a bug there, T9 review F6)", "a bug there, concurrency review F6)"),
        ("(T9 review F6), while", "(concurrency review F6), while"),
    ],
}.items():
    p = Path(path)
    s = p.read_text(encoding="utf-8")
    for old, new in pairs:
        assert s.count(old) == 1, (path, old)
        s = s.replace(old, new, 1)
    p.write_text(s, encoding="utf-8", newline="\n")

for path in ("src/trader/marketdata/refresh.py", "src/trader/marketdata/reconcile.py"):
    p = Path(path)
    s = p.read_text(encoding="utf-8")
    assert "T9 concurrency review" in s
    s = s.replace("T9\n        concurrency review F3", "concurrency\n        review F3")
    s = s.replace("T9 concurrency review F3", "concurrency review F3")
    p.write_text(s, encoding="utf-8", newline="\n")
