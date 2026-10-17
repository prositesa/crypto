import json
import time
from decimal import Decimal
from pathlib import Path

from trader_domain.order_book import ApplyOutcome, DepthDelta, DepthSnapshot, LocalOrderBook

DATA = Path("C:/Users/NSDAA/CRYPTO/tests/unit/domain/data/ob_btcusdt_straddle.json")
fx = json.loads(DATA.read_text(encoding="utf-8"))


def lv(raw):
    return tuple((Decimal(p), Decimal(q)) for p, q in raw)


s = fx["snapshot"]
snap = DepthSnapshot(s["lastUpdateId"], s["E"], s["T"], lv(s["bids"]), lv(s["asks"]), 1000)
events = fx["events"]
t0 = time.perf_counter()
deltas = []
for _ in range(50):
    for e in events:
        deltas.append(
            DepthDelta(e["s"], e["U"], e["u"], e["pu"], e["E"], e["T"], lv(e["b"]), lv(e["a"]))
        )
t1 = time.perf_counter()
print("construct per event us", (t1 - t0) / len(deltas) * 1e6, "levels/event", sum(len(e["b"]) + len(e["a"]) for e in events) / len(events))
book = LocalOrderBook("BTCUSDT", 1000, 10)
book.load_snapshot(snap)
# apply the 20 captured events repeatedly: only the first pass chains, so measure one pass of fresh books
total = 0.0
n = 0
for _ in range(200):
    book = LocalOrderBook("BTCUSDT", 1000, 10)
    book.load_snapshot(snap)
    t = time.perf_counter()
    for d in deltas[:20]:
        out = book.apply(d)
        assert out in (ApplyOutcome.APPLIED, ApplyOutcome.IGNORED_OLD)
    total += time.perf_counter() - t
    n += 20
print("apply per event us", total / n * 1e6)
book = LocalOrderBook("BTCUSDT", 1000, 10)
book.load_snapshot(snap)
for d in deltas[:20]:
    book.apply(d)
t = time.perf_counter()
for _ in range(2000):
    book.top()
print("top() us", (time.perf_counter() - t) / 2000 * 1e6)
t = time.perf_counter()
for _ in range(200):
    book.view(None)
print("cached view() us", (time.perf_counter() - t) / 200 * 1e6)
