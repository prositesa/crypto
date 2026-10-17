"""Perturb REAL captured streams (drop / duplicate / swap / replay) and check nothing wrong looks SYNCED."""
import os, random, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from replay import all_sources, to_delta, to_snapshot, oracle, restrict, frontier
from ref_book import RefBook
from trader_domain import order_book as ob

def run(symbol, snapshot, seq, k):
    real = ob.LocalOrderBook(symbol, 100_000, 10)
    ref = RefBook(symbol, 100_000, 10)
    trace = []
    for d in seq[:k]:
        real.buffer(d); ref.buffer(d)
    out = real.load_snapshot(snapshot); rout = ref.load_snapshot(snapshot)
    assert out.value == rout
    for d in seq[k:]:
        if real.state.value in ("EMPTY", "BUFFERING", "STALE_SNAPSHOT"):
            a = real.buffer(d).value; b = ref.buffer(d)
        else:
            a = real.apply(d).value; b = ref.apply(d)
        trace.append(a)
        assert a == b, (a, b)
    assert dict(real._bids.quantities) == ref.bids and dict(real._asks.quantities) == ref.asks
    return real, trace

rng = random.Random(7)
bad = 0; trials = 0; kinds = {}
for src in all_sources():
    rej = []
    deltas = [to_delta(d, rej) for _, d in src["events"]]
    label, body, limit, t = src["snaps"][0]
    snapshot = to_snapshot(body, limit)
    n = len(deltas)
    if n < 20:
        continue
    base_real, _ = run(src["symbol"], snapshot, deltas, 0)
    base_state = base_real.state.value
    for _ in range(120):
        kind = rng.choice(["drop", "dup", "swap", "replay", "dropreplay"])
        i = rng.randrange(3, n - 3)
        seq = list(deltas)
        if kind == "drop":
            del seq[i]
        elif kind == "dup":
            seq.insert(i + 1, seq[i])
        elif kind == "swap":
            seq[i], seq[i + 1] = seq[i + 1], seq[i]
        elif kind == "replay":
            seq.insert(i, seq[rng.randrange(0, i)])
        else:
            j = rng.randrange(0, i)
            del seq[i]
            seq.insert(i, seq[j])
        k = rng.choice([0, 1, 5, 20, n // 2])
        real, trace = run(src["symbol"], snapshot, seq, k)
        trials += 1
        kinds[kind] = kinds.get(kind, 0) + 1
        state = real.state.value
        # invariant: if SYNCED, content equals the truth (oracle on the ORIGINAL events) at last_update_id
        if state == "SYNCED":
            last = real.last_update_id
            upto = [d for d in deltas if d.last_id <= last]
            kind_o, ob_, oa_, olast, ok = oracle(snapshot, upto)
            if olast != last or dict(real._bids.quantities) != restrict(ob_, real._bids.frontier, True) or dict(real._asks.quantities) != restrict(oa_, real._asks.frontier, False):
                bad += 1
                print("WRONG SYNCED", src["name"], kind, i, k)
        if kind in ("drop", "swap", "dropreplay") and base_state == "SYNCED":
            # a dropped / swapped event inside the chain must end DESYNC unless it was before the join
            if state == "SYNCED" and kind == "drop" and deltas[i].last_id >= snapshot.last_update_id and k <= i:
                bad += 1
                print("MISSED DROP", src["name"], kind, i, k, state)
        if kind == "dup" and base_state == "SYNCED" and state != "SYNCED":
            bad += 1
            print("DUP broke the book", src["name"], i, k, state, trace[-3:])
print("trials", trials, kinds, "bad", bad)
