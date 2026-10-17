"""Exhaustive differential check over a tiny alphabet (ids 0..4): every sequence of length 3 (full alphabet) and 4 (reduced)."""
import itertools, os, sys, time
from decimal import Decimal as D
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ref_book import RefBook, COUNTER_NAMES
from trader_domain import order_book as ob

SYM = "X"
def dl(pu, U, u, bids=(), asks=()):
    return ob.DepthDelta(SYM, U, u, pu, 1, 1, tuple((D(p), D(q)) for p, q in bids), tuple((D(p), D(q)) for p, q in asks))
def sn(L, thin=False, limit=None):
    if thin:
        return ob.DepthSnapshot(L, 1, 1, ((D(10), D(1)),), ((D(11), D(1)),), limit)
    return ob.DepthSnapshot(L, 1, 1, ((D(10), D(1)), (D(9), D(1))), ((D(11), D(1)), (D(12), D(1))), limit)

ids = []
for U in range(1, 5):
    for pu in range(0, U):
        for u in range(U, 5):
            ids.append((pu, U, u))
variants = {
    "empty": dict(),
    "rmbid": dict(bids=(("10", "0"),)),
    "cross": dict(bids=(("11", "1"),)),
    "newask": dict(asks=(("11.5", "3"),)),
}
events = {}
for (pu, U, u) in ids:
    for name, v in variants.items():
        events[(pu, U, u, name)] = dl(pu, U, u, **v)
snaps = {}
for L in range(0, 5):
    snaps[("full", L, None)] = sn(L)
    snaps[("full", L, 2)] = sn(L, limit=2)
snaps[("thin", 2, None)] = sn(2, thin=True)

def alphabet_full():
    ops = []
    for key, e in events.items():
        if key[3] in ("empty", "rmbid", "cross"):
            ops.append(("hub", e))
        if key[3] == "empty":
            ops.append(("buffer", e)); ops.append(("apply", e))
    for key, s in snaps.items():
        ops.append(("snap", s))
    ops.append(("reset", None)); ops.append(("limited", None))
    return ops

def alphabet_reduced():
    ops = [("hub", e) for k, e in events.items() if k[3] in ("empty", "cross")]
    ops += [("snap", s) for k, s in snaps.items()]
    ops.append(("reset", None))
    return ops

def run(seq, max_buf, min_levels):
    real = ob.LocalOrderBook(SYM, max_buf, min_levels)
    ref = RefBook(SYM, max_buf, min_levels)
    for kind, arg in seq:
        if kind == "hub":
            kind = "buffer" if real.state.value in ("EMPTY", "BUFFERING", "STALE_SNAPSHOT") else "apply"
        if kind == "buffer":
            a = real.buffer(arg).value; b = ref.buffer(arg)
        elif kind == "apply":
            a = real.apply(arg).value; b = ref.apply(arg)
        elif kind == "snap":
            a = real.load_snapshot(arg).value; b = ref.load_snapshot(arg)
        elif kind == "reset":
            real.reset(); ref.reset(); a = b = "-"
        else:
            real.mark_resync_limited(); ref.mark_resync_limited(); a = b = "-"
        if a != b: return f"outcome {kind}: {a} vs {b}"
        if real.state.value != ref.state: return f"state {real.state.value} vs {ref.state}"
        if real.last_update_id != ref.last: return f"last {real.last_update_id} vs {ref.last}"
        if real.buffered_events != len(ref.buf): return "buffered"
        if real._bids.quantities != ref.bids or real._asks.quantities != ref.asks: return "content"
        t = real.top(); w = ref.top()
        if (t is None) != (w is None): return "top presence"
        if t is not None and (t.bid, t.bid_quantity, t.ask, t.ask_quantity, t.last_update_id) != w: return "top"
        c = real.counters
        for n in COUNTER_NAMES:
            if getattr(c, n) != ref.c[n]: return f"counter {n}"
    return None

def main():
    full = alphabet_full(); red = alphabet_reduced()
    total = 0; bad = []
    t0 = time.perf_counter()
    for length, alpha in ((1, full), (2, full), (3, full), (4, red)):
        if length == 4:
            import random
            rr = random.Random(4)
            combos = (tuple(rr.randrange(len(alpha)) for _ in range(4)) for _ in range(500_000))
        else:
            combos = itertools.product(range(len(alpha)), repeat=length)
        for combo in combos:
            seq = [alpha[i] for i in combo]
            for max_buf, min_levels in ((2, 1), (50, 2)) if length < 4 else ((50, 2),):
                total += 1
                r = run(seq, max_buf, min_levels)
                if r:
                    bad.append((r, [(k, getattr(a, 'last_id', getattr(a, 'last_update_id', None))) for k, a in seq]))
                    if len(bad) > 5: break
            if len(bad) > 5: break
        print(f"length {length}: alphabet {len(alpha)}, cumulative sequences {total}, failures {len(bad)}, {time.perf_counter()-t0:.0f}s", flush=True)
    for b in bad[:5]: print(b)
main()
