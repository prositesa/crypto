"""H1r LIVE: REST mid versus mark for a few symbols (public GET only, few requests)."""
import json, sys, time, urllib.request
from decimal import Decimal
def get(url):
    t = time.time()
    with urllib.request.urlopen(url, timeout=10) as r:
        body = json.loads(r.read().decode("utf-8"), parse_float=Decimal)
        return body, r.headers.get("x-mbx-used-weight-1m"), time.time() - t
syms = sys.argv[1].split(",")
rounds = int(sys.argv[2])
for k in range(rounds):
    for s in syms:
        bt, w1, rt1 = get(f"https://fapi.binance.com/fapi/v1/ticker/bookTicker?symbol={s}")
        pi, w2, rt2 = get(f"https://fapi.binance.com/fapi/v1/premiumIndex?symbol={s}")
        bid, ask = Decimal(bt["bidPrice"]), Decimal(bt["askPrice"])
        mid = (bid + ask) / 2
        mark, index = Decimal(pi["markPrice"]), Decimal(pi["indexPrice"])
        dev = abs(mid - mark) / mark * 10000
        spread = (ask - bid) / mid * 10000
        age_ms = int(pi["time"]) - int(bt["time"])
        print(f"{s:20s} bid {bid} ask {ask} spread {spread:.1f}bps mid {mid} mark {mark} index {index} |mid-mark| {dev:.1f} bps  |mid-index| {abs(mid-index)/index*10000:.1f} bps  book.time-mark.time {-age_ms} ms  weight {w2}")
    if k + 1 < rounds:
        time.sleep(5)
