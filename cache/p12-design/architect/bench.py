"""Scratch micro-benchmark for the Phase 12 design (architect). Not product code."""
import hashlib, heapq, json, sys, time
from decimal import Decimal, Context, ROUND_DOWN
from pathlib import Path

ROOT = Path(sys.argv[1])
rows = json.loads((ROOT / "BTCUSDT-120d.json").read_text(encoding="utf-8"))
n = len(rows)
text_rows = [(int(r[0]), repr(r[1]), repr(r[2]), repr(r[3])) for r in rows]

# 1) Decimal parse of 3 fields per bar
t0 = time.perf_counter()
dec = [(t, Decimal(o), Decimal(c), Decimal(v)) for t, o, c, v in text_rows]
t1 = time.perf_counter()
print(f"decimal parse: {n/(t1-t0):,.0f} bars/s")

# 2) fixed-point int parse (tick 0.1) of same
t0 = time.perf_counter()
ints = [(t, int(round(float(o) * 10)), int(round(float(c) * 10)), int(round(float(v) * 1000))) for t, o, c, v in text_rows]
t1 = time.perf_counter()
print(f"int parse: {n/(t1-t0):,.0f} bars/s")

# 3) event loop: merge 10 copies of the stream through a heap, a Decimal rule per bar
ctx = Context(prec=34)
streams = 10
def gen(k):
    for t, o, c, v in dec:
        yield (t, k, o, c, v)
t0 = time.perf_counter()
heap = []
its = [gen(k) for k in range(streams)]
for k, it in enumerate(its):
    first = next(it); heapq.heappush(heap, first)
count = 0; signals = 0
open_h = [None] * streams
clock_ns = 0
while heap:
    t, k, o, c, v = heapq.heappop(heap)
    clock_ns = t * 1_000_000  # injected clock advance
    m = (t // 60_000) % 60
    if m == 0:
        open_h[k] = o
    elif m == 55 and open_h[k] is not None:
        r = ctx.divide(c - open_h[k], open_h[k])
        if abs(r) > Decimal("0.002"):
            signals += 1
    count += 1
    try:
        heapq.heappush(heap, next(its[k]))
    except StopIteration:
        pass
t1 = time.perf_counter()
print(f"heap merge + Decimal rule: {count/(t1-t0):,.0f} events/s over {streams} streams ({count} events, {signals} signals)")

# 4) Decimal fill arithmetic per simulated fill (VWAP walk 5 levels, fee, round down)
step = Decimal("0.001"); fee = Decimal("0.0005")
levels = [(Decimal("82000.1") + Decimal(i) / 10, Decimal("0.5")) for i in range(5)]
t0 = time.perf_counter()
fills = 20000
for _ in range(fills):
    want = Decimal("1.2345").quantize(step, rounding=ROUND_DOWN)
    got = Decimal(0); cost = Decimal(0)
    for p, q in levels:
        take = min(q, want - got)
        cost += p * take; got += take
        if got >= want: break
    vwap = ctx.divide(cost, got); f = cost * fee
t1 = time.perf_counter()
print(f"decimal 5-level fill: {fills/(t1-t0):,.0f} fills/s")

# 5) canonical json + sha256 of a trade record list
recs = [{"t": str(t), "o": str(o), "c": str(c)} for t, o, c, v in dec[:100000]]
t0 = time.perf_counter()
b = json.dumps(recs, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
h = hashlib.sha256(b).hexdigest()
t1 = time.perf_counter()
print(f"canonical json+sha256: {len(b)/(t1-t0)/1e6:,.1f} MB/s ({len(b)/1e6:.1f} MB)")
print("bytes per Decimal bar tuple (sys.getsizeof shallow):", sys.getsizeof(dec[0]) + sum(sys.getsizeof(x) for x in dec[0]))
