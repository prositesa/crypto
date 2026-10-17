import json, time, tracemalloc
from trader.adapters.binance.parsing import ParseContext, decode_json
from trader.adapters.binance.parse_market import parse_exchange_info, parse_book_tickers

CAP16 = 16 * 1024 * 1024
CAP4 = 4 * 1024 * 1024

def measure(label, body, parse):
    tracemalloc.start()
    t = time.perf_counter()
    try:
        payload = decode_json(body)
        parse(payload)
        outcome = "parsed"
    except Exception as exc:  # noqa
        outcome = type(exc).__name__ + ":" + str(exc)[:60]
    elapsed = time.perf_counter() - t
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    print(f"{label}: body={len(body)/1e6:.1f} MB peak={peak/1e6:.0f} MB time={elapsed:.1f}s -> {outcome}")

ctx = lambda: ParseContext(as_of_utc_ns=1)
# (a) exchangeInfo, one valid-looking-but-unparseable non-TRADING entry repeated up to the 16 MiB cap
entry = b'{"symbol":"AAAAAAAAAA","status":"BREAK"},'
n = CAP16 // len(entry) - 10
body = b'{"rateLimits":[],"symbols":[' + entry * n + b'{"symbol":"A","status":"BREAK"}]}'
measure("exchangeInfo skipped entries", body, lambda p: parse_exchange_info(p, ctx()))
# (b) exchangeInfo, deep list of empty objects
body = b'{"symbols":[' + b'{},' * (CAP16 // 3 - 10) + b'{}]}'
measure("exchangeInfo empty objects", body, lambda p: parse_exchange_info(p, ctx()))
# (c) bookTicker 4 MiB of empty objects
body = b'[' + b'{},' * (CAP4 // 3 - 10) + b'{}]'
measure("bookTicker empty objects", body, lambda p: parse_book_tickers(p, 1))
# (d) bookTicker 4 MiB of rows with a bad symbol (each becomes a note, capped at 256)
row = b'{"symbol":"","bidPrice":"1","bidQty":"1","askPrice":"1","askQty":"1","time":1},'
body = b'[' + row * (CAP4 // len(row) - 10) + row[:-1] + b']'
measure("bookTicker unparseable rows", body, lambda p: parse_book_tickers(p, 1))
# (e) deep nesting
body = b'[' * 100000 + b']' * 100000
measure("deep nesting 200 kB", body, lambda p: None)
