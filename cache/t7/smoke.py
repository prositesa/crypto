import collections, sys, time
sys.path.insert(0, ".")
from inventory_lib import iter_texts
from trader.adapters.binance.parse_stream import BinanceStreamDecoder
from trader_domain.market_ports import MalformedFrame, UnknownEvent
dec = BinanceStreamDecoder()
c = collections.Counter(); bad = collections.Counter(); ex = {}
t0 = time.perf_counter(); n = 0
for src, t, text in iter_texts():
    n += 1
    r = dec.decode(text)
    kind = type(r).__name__
    c[(src, kind)] += 1
    if isinstance(r, MalformedFrame):
        bad[(src, r.reason)] += 1; ex.setdefault((src, r.reason), (r.stream, r.sample))
print("frames", n, "seconds", round(time.perf_counter() - t0, 1))
for k, v in sorted(c.items()): print(v, k)
print("MALFORMED")
for k, v in bad.items(): print(v, k, ex[k])
