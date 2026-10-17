from pathlib import Path

p = Path("tests/unit/binance_market/test_parse_market_rest_rejections.py")
s = p.read_text(encoding="utf-8")
old = "    MAX_DECIMAL_CHARS,\n    parse_book_tickers_all,"
new = "    MAX_DECIMAL_CHARS,\n    _decimal,\n    _integer,\n    parse_book_tickers_all,"
assert s.count(old) == 1
p.write_text(s.replace(old, new, 1), encoding="utf-8", newline="\n")
