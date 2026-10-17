"""Check the performance claims of the plan (best prices not O(n) per event)."""
import gc, random, statistics, sys, time
from decimal import Decimal as D
from trader_domain import order_book as ob

SYM = "PERFUSDT"

def build(n_side, limit=None):
    bids = tuple((D(1_000_000 - i), D(1)) for i in range(n_side))
    asks = tuple((D(1_000_001 + i), D(1)) for i in range(n_side))
    b = ob.LocalOrderBook(SYM, 1000, 10)
    assert b.load_snapshot(ob.DepthSnapshot(100, 1, 1, bids, asks, limit)).value == "SEEDED"
    return b

def grow(book, target, last):
    """Grow a book with frontier None far beyond the snapshot size by events of 5000 levels."""
    i = 0
    while len(book._bids.prices) < target:
        bids = tuple((D(900_000 - i * 5000 - j), D(2)) for j in range(5000))
        asks = tuple((D(1_100_000 + i * 5000 + j), D(2)) for j in range(5000))
        last_new = last + 1
        out = book.apply(ob.DepthDelta(SYM, last_new, last_new, last, 1, 1, bids, asks))
        assert out.value in ("APPLIED",), out
        last = last_new
        i += 1
    return last

def time_apply(book, last, n_events, touch_best):
    rng = random.Random(1)
    events = []
    cur = last
    for k in range(n_events):
        levels_b = []; levels_a = []
        for _ in range(20):
            if touch_best:
                # near the touch: bids just below 1_000_000, asks just above (insert at FRONT of the ask list)
                levels_b.append((D(999_000 - rng.randint(0, 900)) if False else D(999_999 - rng.randint(0, 900)), D(rng.randint(0, 3))))
                levels_a.append((D(1_000_001 + rng.randint(0, 900)), D(rng.randint(0, 3))))
            else:
                levels_b.append((D(900_000 - 5000 * 2 - rng.randint(0, 1000)), D(rng.randint(0, 3))))
                levels_a.append((D(1_100_000 + 5000 * 2 + rng.randint(0, 1000)), D(rng.randint(0, 3))))
        # unique prices
        bb = tuple({p: (p, q) for p, q in levels_b}.values())
        aa = tuple({p: (p, q) for p, q in levels_a}.values())
        events.append(ob.DepthDelta(SYM, cur + 1, cur + 1, cur, 1, 1, bb, aa))
        cur += 1
    gc.disable()
    t0 = time.perf_counter()
    outcomes = {}
    for e in events:
        o = book.apply(e).value
        outcomes[o] = outcomes.get(o, 0) + 1
    dt = time.perf_counter() - t0
    gc.enable()
    return dt / n_events * 1e6, outcomes, cur

print("size/side  apply(40 levels near touch) us   apply(40 levels deep) us    top() ns    view(25) us   view(None) us(first)  view cached ns")
for n in (100, 1000, 4000, 20_000, 100_000, 400_000):
    book = build(min(n, 4000), 4001)
    last = 100
    if n > 5000:
        last = grow(book, n, last)
    # touch events then deep events
    us_touch, o1, last = time_apply(book, last, 300, True)
    us_deep, o2, last = time_apply(book, last, 300, False)
    t0 = time.perf_counter()
    for _ in range(20000):
        book.top()
    top_ns = (time.perf_counter() - t0) / 20000 * 1e9
    t0 = time.perf_counter()
    v = book.view(25)
    v25_us = (time.perf_counter() - t0) * 1e6
    t0 = time.perf_counter()
    book.apply(ob.DepthDelta(SYM, last + 1, last + 1, last, 1, 1, (), ()))
    vn = book.view(None)
    vn_us = (time.perf_counter() - t0) * 1e6
    t0 = time.perf_counter()
    for _ in range(20000):
        book.view(None)
    cached_ns = (time.perf_counter() - t0) / 20000 * 1e9
    print(f"{len(book._bids.prices):9d}  {us_touch:14.1f} {str(o1)[:28]:28} {us_deep:10.1f}   {top_ns:9.0f}   {v25_us:9.1f}   {vn_us:12.1f}   {cached_ns:10.0f}")

# snapshot load and buffer replay
for n_lev in (1000, 5000):
    bids = tuple((D(1_000_000 - i), D(1)) for i in range(n_lev)); asks = tuple((D(1_000_001 + i), D(1)) for i in range(n_lev))
    snap = ob.DepthSnapshot(100, 1, 1, bids, asks, n_lev)
    t0 = time.perf_counter()
    for _ in range(50):
        b = ob.LocalOrderBook(SYM, 10, 10); b.load_snapshot(snap)
    print(f"load_snapshot {n_lev} levels/side: {(time.perf_counter()-t0)/50*1e3:.2f} ms")
for n_buf in (1000, 10_000, 100_000):
    b = ob.LocalOrderBook(SYM, 10**9, 10)
    cur = 100
    t0 = time.perf_counter()
    for k in range(n_buf):
        b.buffer(ob.DepthDelta(SYM, cur + 1, cur + 1, cur, 1, 1, ((D(999_990 - k % 8), D(k % 5)),), ((D(1_000_010 + k % 8), D(k % 5)),)))
        cur += 1
    t_buf = time.perf_counter() - t0
    bids = tuple((D(1_000_000 - i), D(1)) for i in range(1000)); asks = tuple((D(1_000_001 + i), D(1)) for i in range(1000))
    t0 = time.perf_counter()
    out = b.load_snapshot(ob.DepthSnapshot(100, 1, 1, bids, asks, 1000))
    t_join = time.perf_counter() - t0
    print(f"buffer {n_buf} events: {t_buf*1e3:.0f} ms ({t_buf/n_buf*1e6:.1f} us/event); join+replay: {t_join*1e3:.0f} ms ({t_join/n_buf*1e6:.1f} us/event) -> {out.value}")
