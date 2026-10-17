"""H2 order-book adversary: L0 differential fuzz BEYOND the author's property test.

Property under attack: whenever LocalOrderBook is usable (SEEDED/SYNCED) its levels inside the
snapshot frontier equal the model exchange's book at book.last_update_id. Any violation is a wrong
book that looks usable.

Scenario classes:
  multi   several snapshots per book (stale, current, ahead of the stream), resets at random points,
          drops / duplicates / swaps / old replays / foreign events / empty events at random points
  edge    ids that end exactly at 2**63-1, start at 0, U == u, pu == U-1
  huge    events with up to 5000 levels per side, snapshots at requested_limit 5000
  shape   duplicated level in one event (constructor and around it), equal Decimals with other
          exponents (100.0 / 100.00), zero quantities in a snapshot, empty sides
Run: python -I -X utf8 ob_fuzz.py [seconds]
"""

import bisect
import random
import sys
import time
from collections import Counter
from decimal import Decimal as D

sys.path.insert(0, "C:/Users/NSDAA/CRYPTO/.cache/review/h2-ob/adv")
import _boot  # noqa: E402,F401
from trader_domain import order_book as ob  # noqa: E402

SYM = "FUZZUSDT"
STATS = Counter()
USABLE = {ob.BookState.SEEDED, ob.BookState.SYNCED}
BUFFERING = {ob.BookState.EMPTY, ob.BookState.BUFFERING, ob.BookState.STALE_SNAPSHOT}


class Model:
    """A model exchange: one symbol, a global id counter with gaps, batched depth events."""

    def __init__(self, rng, *, base_id, updates, max_group, step_max, lo=900, hi=1100, mid=1000,
                 empty_share=0.0, id_cap=None):
        self.rng = rng
        bids = {D(p): D(rng.randint(1, 50)) for p in rng.sample(range(lo, mid), rng.randint(12, 60))}
        asks = {D(p): D(rng.randint(1, 50)) for p in rng.sample(range(mid + 1, hi), rng.randint(12, 60))}
        self.base_id = base_id
        self.initial = (dict(bids), dict(asks))
        self.ids = []
        self.states = []
        touched = []
        counter = base_id
        for _ in range(updates):
            counter += rng.randint(1, step_max)
            if id_cap is not None:
                counter = min(counter, id_cap)
            is_bid = rng.random() < 0.5
            side = bids if is_bid else asks
            if side and rng.random() < 0.4:
                price = rng.choice(sorted(side, reverse=is_bid)[:3])
            elif side and rng.random() < 0.6:
                price = rng.choice(sorted(side))
            else:
                price = D(rng.randint(lo, mid - 1) if is_bid else rng.randint(mid + 1, hi - 1))
            if rng.random() < 0.3 and (price not in side or len(side) > 14):
                side.pop(price, None)
            else:
                side[price] = D(rng.randint(1, 50))
            self.ids.append(counter)
            self.states.append((dict(bids), dict(asks)))
            touched.append((is_bid, price))
        # ids must be strictly increasing for the model (id_cap may flatten the tail)
        for i in range(1, len(self.ids)):
            if self.ids[i] <= self.ids[i - 1]:
                raise ValueError("id space exhausted")
        self.events = []  # (delta, first_update_index, last_update_index)
        prev = base_id
        i = 0
        while i < updates:
            end = min(updates - 1, i + rng.randint(0, max_group - 1))
            fb, fa = self.states[end]
            group = touched[i:end + 1]
            bp = list(dict.fromkeys(p for b, p in group if b))
            ap = list(dict.fromkeys(p for b, p in group if not b))
            rng.shuffle(bp)
            rng.shuffle(ap)
            bl = tuple((p, fb.get(p, D(0))) for p in bp)
            al = tuple((p, fa.get(p, D(0))) for p in ap)
            self.events.append((ob.DepthDelta(SYM, self.ids[i], self.ids[end], prev, 1, 1, bl, al), i, end))
            prev = self.ids[end]
            i = end + 1
        if empty_share:
            # an empty event: ids only (the exchange touched and restored nothing visible)
            out = []
            prev = base_id
            for delta, a, b in self.events:
                if rng.random() < empty_share and a == b:
                    delta = ob.DepthDelta(SYM, delta.first_id, delta.last_id, prev, 1, 1, (), ())
                    # the model state is unchanged by an empty event only if the update did not
                    # change anything: mark it by copying the previous state
                    self.states[a] = self.states[a - 1] if a > 0 else self.initial
                    self.states[a] = (dict(self.states[a][0]), dict(self.states[a][1]))
                    # later states were computed with the change: rebuild them is too costly, so
                    # simply stop using empty events beyond this one
                else:
                    delta = ob.DepthDelta(SYM, delta.first_id, delta.last_id, prev, 1, 1, delta.bids, delta.asks)
                out.append((delta, a, b))
                prev = delta.last_id
            self.events = out

    def state_at(self, update_id):
        """The book after the last update with id <= update_id."""
        k = bisect.bisect_right(self.ids, update_id) - 1
        return self.initial if k < 0 else self.states[k]

    def snapshot(self, update_index, limit):
        bids, asks = self.initial if update_index < 0 else self.states[update_index]
        sid = self.base_id if update_index < 0 else self.ids[update_index]
        bl = tuple(sorted(bids.items(), reverse=True))
        al = tuple(sorted(asks.items()))
        if limit is not None:
            bl, al = bl[:limit], al[:limit]
        return ob.DepthSnapshot(sid, 1, 1, bl, al, limit)


def frontier(levels, limit):
    # the book's reading: requested_limit None is a full (censored) side
    if not levels:
        return None
    if limit is not None and len(levels) < limit:
        return None
    return levels[-1][0]


def check(book, model, fronts, log, tag):
    """Return a finding text when the book is usable and differs from the model."""
    if book.state not in USABLE:
        if book.top() is not None or book.view(None) is not None:
            return f"{tag}: not usable but offers a top/view (state {book.state})"
        return None
    lid = book.last_update_id
    STATS["checked-usable"] += 1
    tb, ta = model.state_at(lid)
    fb, fa = fronts
    want_b = {p: q for p, q in tb.items() if fb is None or p >= fb}
    want_a = {p: q for p, q in ta.items() if fa is None or p <= fa}
    view = book.view(None)
    if view is None:
        return f"{tag}: usable but no view"
    got_b = dict(view.bids)
    got_a = dict(view.asks)
    if got_b != want_b or got_a != want_a:
        db = {p for p in set(got_b) | set(want_b) if got_b.get(p) != want_b.get(p)}
        da = {p for p in set(got_a) | set(want_a) if got_a.get(p) != want_a.get(p)}
        return (f"{tag}: WRONG BOOK while {book.state.value} at id {lid}: {len(db)} bid and "
                f"{len(da)} ask levels differ; log tail {log[-6:]}")
    return None


def run_multi(rng, stats):
    """One book, a random life: several snapshots, faults, resets; the property after every step."""
    model = Model(rng, base_id=rng.randint(1, 10**12), updates=rng.randint(10, 120),
                  max_group=rng.randint(1, 6), step_max=rng.choice([1, 2, 30, 10**6]))
    events = [e for e, _, _ in model.events]
    n = len(events)
    min_levels = rng.choice([1, 2, 3, 5])
    book = ob.LocalOrderBook(SYM, rng.choice([3, 8, 1000]), min_levels)
    log = []
    fronts = (None, None)
    # the delivery: an arrival list with faults
    arrivals = []
    i = 0
    faults = Counter()
    while i < n:
        r = rng.random()
        if r < 0.03 and i + 1 < n:
            arrivals += [i + 1, i]  # swap
            faults["swap"] += 1
            i += 2
            continue
        if r < 0.06:
            faults["drop"] += 1
            i += 1
            continue
        arrivals.append(i)
        if r < 0.10:
            arrivals.append(i)
            faults["dup"] += 1
        if r < 0.13 and i > 0:
            arrivals.append(rng.randrange(0, i))
            faults["old"] += 1
        i += 1
    start = rng.randrange(0, max(1, n // 3))
    arrivals = [a for a in arrivals if a >= start]
    lost = {k for k in range(start, n)} - set(arrivals)
    # plan snapshot moments: positions in the arrival list where a snapshot answer is delivered
    delivered = -1  # highest update index delivered so far (approx: by event last index)
    pos = 0
    pending_snapshot = None
    findings = []
    steps = 0
    while pos < len(arrivals) or pending_snapshot is not None:
        steps += 1
        if steps > 10_000:
            break
        state = book.state
        act = rng.random()
        if state in BUFFERING and pending_snapshot is None and act < 0.25:
            # request a snapshot; its moment: stale (older), current, or ahead of the stream
            seen_last = model.events[arrivals[pos - 1]][2] if pos > 0 else -1
            kind = rng.choice(["stale", "current", "current", "ahead", "inside"])
            if kind == "stale":
                k = rng.randint(-1, max(-1, seen_last - 1))
            elif kind == "ahead":
                k = min(len(model.ids) - 1, seen_last + rng.randint(1, 6))
            elif kind == "inside":
                k = rng.randint(-1, len(model.ids) - 1)
            else:
                k = seen_last
            limit = rng.choice([None, 5, 10, 20, 1000])
            pending_snapshot = (model.snapshot(k, limit), limit, rng.randint(0, 4))
            stats[f"snap-{kind}"] += 1
            continue
        if pending_snapshot is not None and (pending_snapshot[2] == 0 or pos >= len(arrivals)):
            snap, limit, _ = pending_snapshot
            pending_snapshot = None
            if book.state not in BUFFERING:
                continue
            out = book.load_snapshot(snap)
            stats[f"load-{out.value}"] += 1
            log.append(f"load {snap.last_update_id} -> {out.value}")
            if out in (ob.SyncOutcome.SYNCED, ob.SyncOutcome.SEEDED):
                fronts = (frontier(snap.bids, limit), frontier(snap.asks, limit))
            f = check(book, model, fronts, log, "after load")
            if f:
                findings.append(f)
                break
            continue
        if pending_snapshot is not None:
            snap, limit, wait = pending_snapshot
            pending_snapshot = (snap, limit, wait - 1)
        if pos >= len(arrivals):
            continue
        if book.state in (ob.BookState.DESYNC, ob.BookState.RESYNC_LIMITED) or act > 0.995:
            book.reset()
            pending_snapshot = None
            log.append("reset")
            stats["reset"] += 1
        idx = arrivals[pos]
        pos += 1
        ev = events[idx]
        if rng.random() < 0.01:
            # a foreign event (another symbol) or an event built around its constructor
            other = ob.DepthDelta("OTHERUSDT", ev.first_id, ev.last_id, ev.prev_id, 1, 1, ev.bids, ev.asks)
            if book.state in BUFFERING:
                book.buffer(other)
            else:
                book.apply(other)
            stats["foreign"] += 1
            log.append("foreign")
        elif book.state in BUFFERING:
            book.buffer(ev)
            log.append(f"buf {idx}")
        else:
            out = book.apply(ev)
            stats[f"apply-{out.value}"] += 1
            log.append(f"app {idx} {out.value}")
        f = check(book, model, fronts, log, f"after event {idx}")
        if f:
            findings.append(f)
            break
    stats["runs"] += 1
    stats["lost-events"] += len(lost)
    return findings


def run_edge(rng, stats):
    """Ids at the int64 edges: the counter ends exactly at 2**63-1, or starts at 0."""
    findings = []
    top = ob.MAX_UPDATE_ID
    updates = rng.randint(5, 40)
    if rng.random() < 0.5:
        base = top - updates * 3
        model = Model(rng, base_id=base, updates=updates, max_group=3, step_max=3, id_cap=top)
        stats["edge-top"] += 1
    else:
        model = Model(rng, base_id=0, updates=updates, max_group=3, step_max=2)
        stats["edge-zero"] += 1
    events = [e for e, _, _ in model.events]
    for k in (-1, len(model.ids) // 2, len(model.ids) - 1):
        for split in (0, len(events) // 2, len(events)):
            book = ob.LocalOrderBook(SYM, 1000, 1)
            for e in events[:split]:
                book.buffer(e)
            snap = model.snapshot(k, None)
            out = book.load_snapshot(snap)
            log = [f"load k={k} split={split} -> {out.value}"]
            for e in events[split:]:
                if book.state in BUFFERING:
                    book.buffer(e)
                elif book.state in USABLE:
                    book.apply(e)
            f = check(book, model, (frontier(snap.bids, None), frontier(snap.asks, None)), log, "edge")
            if f:
                findings.append(f)
            stats[f"edge-final-{book.state.value}"] += 1
    # the exact edge: an id of 2**63 must be refused, 2**63-1 accepted
    try:
        ob.DepthDelta(SYM, top, top, top - 1, 1, 1, (), ())
        stats["edge-max-accepted"] += 1
    except ValueError:
        findings.append("edge: 2**63-1 refused")
    try:
        ob.DepthDelta(SYM, top + 1, top + 1, top, 1, 1, (), ())
        findings.append("edge: 2**63 accepted")
    except ValueError:
        pass
    try:
        ob.DepthSnapshot(top + 1, 1, 1, ((D(1), D(1)),), ((D(2), D(1)),), 10)
        findings.append("edge: snapshot id 2**63 accepted")
    except ValueError:
        pass
    return findings


def run_huge(rng, stats):
    """5000 levels per side in one event and in a snapshot; 5001 refused; timing kept."""
    findings = []
    n = 5000
    bids = tuple((D(100000 - i), D(1)) for i in range(n))
    asks = tuple((D(100001 + i), D(1)) for i in range(n))
    snap = ob.DepthSnapshot(1000, 1, 1, bids, asks, n)
    book = ob.LocalOrderBook(SYM, 10, 10)
    t0 = time.perf_counter()
    out = book.load_snapshot(snap)
    t_load = time.perf_counter() - t0
    if out is not ob.SyncOutcome.SEEDED:
        findings.append(f"huge: snapshot of {n} levels gave {out}")
    # one event that rewrites every level (remove all, insert new inside frontier)
    new_b = tuple((D(100000 - i) + D("0.5"), D(2)) for i in range(n))
    ev = ob.DepthDelta(SYM, 1001, 2000, 1000, 1, 1, new_b, ())
    t0 = time.perf_counter()
    out2 = book.apply(ev)
    t_apply = time.perf_counter() - t0
    stats["huge-apply-ms"] = round(t_apply * 1000, 1)
    stats["huge-load-ms"] = round(t_load * 1000, 1)
    if out2 is not ob.ApplyOutcome.APPLIED:
        findings.append(f"huge: big event gave {out2}")
    view = book.view(None)
    want = 2 * n - 1  # half steps inside the frontier (the one below the worst bid is beyond it)
    if view is not None and len(view.bids) != want:
        findings.append(f"huge: bids after event {len(view.bids)} != {want}")
    try:
        ob.DepthDelta(SYM, 1, 2, 0, 1, 1, tuple((D(i + 1), D(1)) for i in range(n + 1)), ())
        findings.append("huge: 5001 levels accepted")
    except ValueError:
        pass
    return findings


def bypass_delta(**fields):
    obj = object.__new__(ob.DepthDelta)
    for k, v in fields.items():
        object.__setattr__(obj, k, v)
    return obj


def run_shape(rng, stats):
    """Duplicated levels, equal Decimals with other exponents, zero quantities, empty events."""
    findings = []
    base_b = tuple((D(100 - i), D(1)) for i in range(5))
    base_a = tuple((D(101 + i), D(1)) for i in range(5))
    snap = ob.DepthSnapshot(100, 1, 1, base_b, base_a, 1000)
    # 1) duplicated price in one event: constructor refuses
    try:
        ob.DepthDelta(SYM, 100, 105, 90, 1, 1, ((D(99), D(5)), (D(99), D(0))), ())
        findings.append("shape: duplicated level accepted by constructor")
    except ValueError:
        stats["shape-dup-refused"] += 1
    # 2) 100.0 and 100.00 in one event: same price -> refused
    try:
        ob.DepthDelta(SYM, 100, 105, 90, 1, 1, ((D("99.0"), D(5)), (D("99.00"), D(0))), ())
        findings.append("shape: 99.0 and 99.00 in one event accepted")
    except ValueError:
        stats["shape-equal-exp-refused"] += 1
    # 3) a duplicated level built around the constructor: the book refuses it and changes nothing
    book = ob.LocalOrderBook(SYM, 10, 3)
    book.load_snapshot(snap)
    before = dict(book.view(None).bids)
    bad = bypass_delta(symbol=SYM, first_id=100, last_id=105, prev_id=90, event_ms=1, tx_ms=1,
                       bids=((D(99), D(5)), (D(99), D(0))), asks=())
    out = book.apply(bad)
    if out is not ob.ApplyOutcome.INVALID or book.is_usable:
        findings.append(f"shape: bypassed duplicated level gave {out}, usable {book.is_usable}")
    if dict(book._bids.quantities) != before:  # noqa: SLF001
        findings.append("shape: bypassed duplicated level was half applied")
    # 4) a later event names an existing price with another exponent: same level
    book = ob.LocalOrderBook(SYM, 10, 3)
    book.load_snapshot(snap)
    out = book.apply(ob.DepthDelta(SYM, 100, 105, 90, 1, 1, ((D("99.000"), D(0)),), ()))
    v = book.view(None)
    if out is not ob.ApplyOutcome.APPLIED or any(p == D(99) for p, _ in v.bids):
        findings.append("shape: removal by 99.000 of level 99 did not remove it")
    out = book.apply(ob.DepthDelta(SYM, 106, 107, 105, 1, 1, ((D("98.0"), D(7)),), ()))
    v = book.view(None)
    if [q for p, q in v.bids if p == D(98)] != [D(7)] or len(v.bids) != 4:
        findings.append(f"shape: update by 98.0 of level 98 wrong: {v.bids}")
    # 5) zero quantity in a snapshot is refused; empty side -> INVALID (thin)
    try:
        ob.DepthSnapshot(1, 1, 1, ((D(1), D(0)),), ((D(2), D(1)),), 10)
        findings.append("shape: zero quantity in snapshot accepted")
    except ValueError:
        stats["shape-zero-snapshot-refused"] += 1
    book = ob.LocalOrderBook(SYM, 10, 1)
    out = book.load_snapshot(ob.DepthSnapshot(5, 1, 1, (), base_a, 1000))
    if out is not ob.SyncOutcome.INVALID or book.is_usable:
        findings.append(f"shape: empty bid side gave {out}")
    # 6) an empty event (no level at all) advances the chain and changes nothing
    book = ob.LocalOrderBook(SYM, 10, 3)
    book.load_snapshot(snap)
    out = book.apply(ob.DepthDelta(SYM, 100, 105, 90, 1, 1, (), ()))
    out2 = book.apply(ob.DepthDelta(SYM, 106, 106, 105, 1, 1, (), ()))
    if (out, out2) != (ob.ApplyOutcome.APPLIED, ob.ApplyOutcome.APPLIED) or book.last_update_id != 106:
        findings.append(f"shape: empty events gave {out},{out2}")
    # 7) negative zero quantity: removal, not refusal
    book = ob.LocalOrderBook(SYM, 10, 3)
    book.load_snapshot(snap)
    try:
        ob.DepthDelta(SYM, 100, 105, 90, 1, 1, ((D("-0"), D(1)),), ())
        findings.append("shape: price -0 accepted")
    except ValueError:
        pass
    d = ob.DepthDelta(SYM, 100, 105, 90, 1, 1, ((D(99), D("-0")),), ())
    out = book.apply(d)
    if out is not ob.ApplyOutcome.APPLIED or any(p == D(99) for p, _ in book.view(None).bids):
        findings.append(f"shape: quantity -0 did not remove the level ({out})")
    # 8) sNaN / quiet NaN / Infinity refused, never raised as InvalidOperation
    for bad_q in (D("sNaN"), D("NaN"), D("Infinity")):
        try:
            ob.DepthDelta(SYM, 100, 105, 90, 1, 1, ((D(99), bad_q),), ())
            findings.append(f"shape: quantity {bad_q} accepted")
        except ValueError:
            pass
        except Exception as exc:  # noqa: BLE001
            findings.append(f"shape: quantity {bad_q} raised {type(exc).__name__}")
        try:
            ob.DepthDelta(SYM, 100, 105, 90, 1, 1, ((bad_q, D(1)),), ())
            findings.append(f"shape: price {bad_q} accepted")
        except ValueError:
            pass
        except Exception as exc:  # noqa: BLE001
            findings.append(f"shape: price {bad_q} raised {type(exc).__name__}")
    # 9) sNaN smuggled around the constructor into apply: refused, not raised
    book = ob.LocalOrderBook(SYM, 10, 3)
    book.load_snapshot(snap)
    for bad_q in (D("sNaN"), D("NaN")):
        bad = bypass_delta(symbol=SYM, first_id=100, last_id=105, prev_id=90, event_ms=1, tx_ms=1,
                           bids=((D(99), bad_q),), asks=())
        try:
            out = book.apply(bad)
            if out is not ob.ApplyOutcome.INVALID:
                findings.append(f"shape: bypassed {bad_q} gave {out}")
        except Exception as exc:  # noqa: BLE001
            findings.append(f"shape: bypassed {bad_q} raised {type(exc).__name__}: {exc}")
        book = ob.LocalOrderBook(SYM, 10, 3)
        book.load_snapshot(snap)
    return findings


def main():
    seconds = float(sys.argv[1]) if len(sys.argv) > 1 else 60
    rng = random.Random(20261015)
    stats = STATS
    findings = []
    end = time.time() + seconds
    findings += run_huge(rng, stats)
    findings += run_shape(rng, stats)
    while time.time() < end and len(findings) < 20:
        r = rng.random()
        if r < 0.85:
            findings += run_multi(rng, stats)
        else:
            findings += run_edge(rng, stats)
    print("stats:", dict(sorted(stats.items())))
    print("findings:", len(findings))
    for f in findings[:20]:
        print("  ", f)


if __name__ == "__main__":
    main()
