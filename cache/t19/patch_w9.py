from pathlib import Path


def patch(path, pairs):
    p = Path(path)
    s = p.read_text(encoding="utf-8")
    for old, new in pairs:
        assert s.count(old) == 1, (path, s.count(old), old[:70])
        s = s.replace(old, new, 1)
    p.write_text(s, encoding="utf-8", newline="\n")


patch("tests/unit/binance_market/data/README.md", [("125,330 and 37,774 bytes on the wire", "125,333 and 37,777 bytes of text (the length of the committed frames)")])
patch("src/trader_domain/market_models.py", [(
    "  REST row; they are the same counter (33 of 33 rows). A REST row has one time, ``time``, which is",
    "  REST row; they are the same counter (equal in every case where the stream had emitted before the\n  REST read: 28 of 28 comparable rows of one capture). A REST row has one time, ``time``, which is")])
