"""H2 order-book adversary: the HUB books (BookSynchroniser + TopCrossCheck + FrameIngest + decoder).

A model exchange (two symbols sharing one global id counter, 100 ms depth batches, real-time
bookTicker rows on the same connection) is encoded as REAL wire frames and fed through
BinanceStreamDecoder -> FrameIngest -> BookSynchroniser on a manual clock. The fake REST answers the
snapshot requests from the model (current, or lagging by a few updates), after a delay.

Property under attack: the book the store shows (active generation) is either not usable, or equals
the model at its last_update_id inside its frontier. Every usable-but-wrong interval is measured.
Also counted: desyncs per reason when NOTHING was injected (false positives of the top check).

Run: python -I -X utf8 hub_fuzz.py MODE SECONDS   (MODE: clean | faults)
"""

import bisect
import json
import random
import sys
import time
from collections import Counter, defaultdict
from decimal import Decimal as D

sys.path.insert(0, "C:/Users/NSDAA/CRYPTO/.cache/review/h2-ob/adv")
import _boot  # noqa: E402,F401
from tests.unit.marketdata.bookkit import ETH, BTC, PUBLIC, make_sync_world, ok  # noqa: E402
from trader.adapters.binance.parse_stream import BinanceStreamDecoder  # noqa: E402
from trader.marketdata.ingest import FrameIngest, IngestSource, LinkCounters  # noqa: E402
from trader.marketdata.link import LinkFailure, LinkFailureKind  # noqa: E402
from trader_domain.clock import NS_PER_MS  # noqa: E402
from trader_domain.order_book import BookState  # noqa: E402
from trader_domain.stream_seam import StreamFrame  # noqa: E402

SYMS = (BTC, ETH)
CENTER = {BTC: 1000, ETH: 3000}
USABLE = {BookState.SEEDED, BookState.SYNCED}


class Truth:
    def __init__(self, rng):
        self.rng = rng
        self.counter = rng.randint(10**9, 10**12)
        self.books = {}
        self.hist = {}
        self.last_u = {}
        for s in SYMS:
            c = CENTER[s]
            bids = {D(p): D(rng.randint(1, 9)) for p in range(c - 30, c)}
            asks = {D(p): D(rng.randint(1, 9)) for p in range(c + 1, c + 31)}
            self.books[s] = (bids, asks)
            self.hist[s] = ([self.counter], [(dict(bids), dict(asks))])
            self.last_u[s] = self.counter
        self.center = dict(CENTER)

    def top(self, s):
        b, a = self.books[s]
        pb = max(b)
        pa = min(a)
        return (pb, b[pb], pa, a[pa])

    def update(self, s):
        """One update; returns (id, touched (is_bid, price), top_changed)."""
        rng = self.rng
        self.counter += rng.randint(1, 40)
        uid = self.counter
        bids, asks = self.books[s]
        before = self.top(s)
        is_bid = rng.random() < 0.5
        side = bids if is_bid else asks
        if is_bid:
            high = int(min(asks)) - 1
            price = D(rng.randint(high - 40, high))
        else:
            low = int(max(bids)) + 1
            price = D(rng.randint(low, low + 40))
        if rng.random() < 0.35 and len(side) > 12:
            side.pop(price, None)
        else:
            side[price] = D(rng.randint(1, 9))
        ids, states = self.hist[s]
        ids.append(uid)
        states.append((dict(bids), dict(asks)))
        return uid, (is_bid, price), self.top(s) != before

    def state_at(self, s, uid):
        ids, states = self.hist[s]
        k = bisect.bisect_right(ids, uid) - 1
        return states[k] if k >= 0 else None


def depth_frame(s, first, last, prev, bids, asks, e_ms):
    data = {"e": "depthUpdate", "E": e_ms, "T": e_ms - 1, "s": s, "U": first, "u": last, "pu": prev,
            "b": [[str(p), str(q)] for p, q in bids], "a": [[str(p), str(q)] for p, q in asks], "st": 1}
    return json.dumps({"stream": f"{s.lower()}@depth@100ms", "data": data})


def ticker_frame(s, uid, top, e_ms):
    pb, qb, pa, qa = top
    data = {"e": "bookTicker", "u": uid, "s": s, "b": str(pb), "B": str(qb), "a": str(pa),
            "A": str(qa), "T": e_ms, "E": e_ms, "st": 1}
    return json.dumps({"stream": f"{s.lower()}@bookTicker", "data": data})


def run(mode, seconds, seed):
    rng = random.Random(seed)
    sw = make_sync_world(book_snapshot_limit=10)
    sync = sw.sync
    store = sw.world.store
    ingest = FrameIngest(BinanceStreamDecoder(), store, depth_sink=sync.on_depth,
                         book_top_sink=sync.on_book_top,
                         sink_failure=lambda kind, sym: sync.on_sink_failure(kind, sym))
    truth = Truth(rng)
    gen = 1
    counters = LinkCounters()
    src = IngestSource(PUBLIC, gen, "!bookTicker", frozenset({"!bookTicker"}), counters)
    seq = [0]
    sync.link_live(PUBLIC, gen)
    pending = []  # (due_ns, request, lag)
    faults = Counter()
    wrong = defaultdict(lambda: None)  # symbol -> start ns of a wrong usable interval
    episodes = []  # (symbol, duration_ms, cause)
    last_fault = {}
    held = []  # swapped frames waiting
    sent_u = {}  # symbol -> u of the newest depth frame that reached the ingest path (malformed too)
    behind = {}  # symbol -> (start ns, cause) of a usable book behind its own connection
    behind_eps = []
    usable_checks = 0
    t_end = time.time() + seconds
    window = 0
    e_ms = 1_791_600_000_000
    rot = {"src": None, "seq": 0, "gen": None, "since": 0}

    def deliver(text):
        d = json.loads(text)["data"]
        if d.get("e") == "depthUpdate":
            sent_u[d["s"]] = max(sent_u.get(d["s"], 0), d["u"])
        seq[0] += 1
        frame = StreamFrame(text, sw.now, sw.world.clock.now_utc_ns(), seq[0], len(text.encode("utf-8")))
        ingest.handle(frame, src)
        if rot["src"] is not None:
            rot["seq"] += 1
            frame2 = StreamFrame(text, sw.now, sw.world.clock.now_utc_ns(), rot["seq"], len(text.encode("utf-8")))
            ingest.handle(frame2, rot["src"])

    def check(tag):
        nonlocal usable_checks
        for s in SYMS:
            entry = sync._active_entry(s)  # noqa: SLF001
            book = None if entry is None else entry.reported()
            bad = False
            if book is not None and book.state in USABLE:
                usable_checks += 1
                st = truth.state_at(s, book.last_update_id)
                fb, fa = book._bids.frontier, book._asks.frontier  # noqa: SLF001
                view = book.view(None)
                if st is None or view is None:
                    bad = True
                else:
                    tb, ta = st
                    want_b = {p: q for p, q in tb.items() if fb is None or p >= fb}
                    want_a = {p: q for p, q in ta.items() if fa is None or p <= fa}
                    bad = dict(view.bids) != want_b or dict(view.asks) != want_a
                # a book that is right at its id but behind the exchange is not "wrong" here;
                # the stale-book interval is measured separately below
            lag = book is not None and book.state in USABLE and s in sent_u and (book.last_update_id or 0) < sent_u[s]
            if lag and s not in behind:
                behind[s] = (sw.now, last_fault.get(s))
            elif not lag and s in behind:
                start, why = behind.pop(s)
                behind_eps.append((s, (sw.now - start) // NS_PER_MS, why))
            if bad and wrong[s] is None:
                wrong[s] = (sw.now, tag)
            elif not bad and wrong[s] is not None:
                start, why = wrong[s]
                episodes.append((s, (sw.now - start) // NS_PER_MS, why, last_fault.get(s)))
                wrong[s] = None

    while time.time() < t_end:
        window += 1
        e_ms += 100
        # quiet stretches: ETH sometimes stops for several seconds
        quiet = {s: (rng.random() < 0.03) for s in SYMS}
        touched = {s: [] for s in SYMS}
        first = {}
        lastid = {}
        for _ in range(rng.randint(0, 12)):
            s = rng.choice(SYMS)
            if window % 97 < 40 and s == ETH:
                continue  # a long quiet period of ETH (4 s in every 9.7 s)
            uid, tp, changed = truth.update(s)
            first.setdefault(s, uid)
            lastid[s] = uid
            touched[s].append(tp)
            if changed:
                deliver(ticker_frame(s, uid, truth.top(s), e_ms))
        sw.advance(0.1)
        for s in SYMS:
            if s not in first:
                continue
            bids, asks = truth.books[s]
            bp = list(dict.fromkeys(p for b, p in touched[s] if b))
            ap = list(dict.fromkeys(p for b, p in touched[s] if not b))
            frame = depth_frame(s, first[s], lastid[s], truth.last_u[s],
                                [(p, bids.get(p, D(0))) for p in bp],
                                [(p, asks.get(p, D(0))) for p in ap], e_ms)
            truth.last_u[s] = lastid[s]
            r = rng.random() if mode == "faults" else 1.0
            if r < 0.004:
                faults["drop(malformed)"] += 1
                last_fault[s] = "drop"
                # a real malformed frame: the same price twice in one event
                data = json.loads(frame)
                lv = data["data"]["b"] or data["data"]["a"]
                lv.append(list(lv[0]))
                deliver(json.dumps(data))
            elif r < 0.008:
                faults["dup"] += 1
                last_fault[s] = "dup"
                deliver(frame)
                deliver(frame)
            elif r < 0.012:
                faults["swap"] += 1
                last_fault[s] = "swap"
                held.append(frame)
            else:
                deliver(frame)
                while held:
                    deliver(held.pop())
        check(f"w{window}")
        # snapshots
        for req in sync.poll(sw.now):
            lag = 0
            if mode == "faults" and rng.random() < 0.2:
                lag = rng.randint(1, 4)
            pending.append((sw.now + rng.randint(0, 6) * 100 * NS_PER_MS, req, lag))
        due = [p for p in pending if p[0] <= sw.now]
        pending[:] = [p for p in pending if p[0] > sw.now]
        for _, req, lag in due:
            ids, states = truth.hist[req.symbol]
            k = max(0, len(ids) - 1 - lag)
            if lag:
                faults["rest-lag"] += 1
                last_fault[req.symbol] = f"rest-lag{lag}"
            bids, asks = states[k]
            bl = tuple(sorted(bids.items(), reverse=True))[: req.limit]
            al = tuple(sorted(asks.items()))[: req.limit]
            from trader_domain.order_book import DepthSnapshot

            snap = DepthSnapshot(ids[k], e_ms, e_ms, bl, al, req.limit)
            sync.snapshot_arrived(req, ok(snap))
            check(f"snap {req.symbol}")
        if mode in ("rotate", "faults") and rot["src"] is None and rng.random() < 0.002:
            faults["rotation-begun"] += 1
            rot.update(src=IngestSource(PUBLIC, gen + 1, "!bookTicker", frozenset({"!bookTicker"}), LinkCounters()),
                       seq=0, gen=gen + 1, since=sw.now)
            sync.begin_generation(PUBLIC, gen + 1)
        elif rot["src"] is not None:
            state = sync.generation_state(PUBLIC, rot["gen"]).value
            if state == "READY":
                faults["rotation-committed"] += 1
                sync.commit_generation(PUBLIC, rot["gen"])
                src, gen, seq[0] = rot["src"], rot["gen"], rot["seq"]
                rot.update(src=None, gen=None)
                check("commit")
            elif state == "GONE" or sw.now - rot["since"] > 30 * 1_000_000_000:
                faults["rotation-discarded"] += 1
                sync.discard_generation(PUBLIC, rot["gen"])
                rot.update(src=None, gen=None)
        if mode == "faults" and rot["src"] is None and rng.random() < 0.0005:
            faults["reconnect"] += 1
            sync.link_lost(PUBLIC, gen, LinkFailure(LinkFailureKind.NETWORK, "fuzz"))
            gen += 1
            src = IngestSource(PUBLIC, gen, "!bookTicker", frozenset({"!bookTicker"}), counters)
            seq[0] = 0
            sent_u.clear()
            behind.clear()
            pending.clear()
            sync.link_live(PUBLIC, gen)
    c = sync.counters
    return dict(
        windows=window,
        sim_seconds=window / 10,
        usable_checks=usable_checks,
        faults=dict(faults),
        desyncs=dict(c.desyncs),
        builds_completed=c.builds_completed,
        proactive_refreshes=c.proactive_refreshes,
        tops_checked=c.book_tops_checked,
        resyncs_limited=c.resyncs_limited,
        malformed=counters.malformed,
        wrong_episodes=len(episodes),
        open_wrong={s: v for s, v in wrong.items() if v is not None},
        episodes_by_cause=Counter(e[3] for e in episodes),
        worst=sorted(episodes, key=lambda e: -e[1])[:8],
        behind_episodes=len(behind_eps),
        behind_by_cause=Counter(e[2] for e in behind_eps),
        behind_ms_max_by_cause={c: max(e[1] for e in behind_eps if e[2] == c) for c in {e[2] for e in behind_eps}},
        behind_worst=sorted(behind_eps, key=lambda e: -e[1])[:6],
    )


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "clean"
    seconds = float(sys.argv[2]) if len(sys.argv) > 2 else 30
    seed = int(sys.argv[3]) if len(sys.argv) > 3 else 7
    for k, v in run(mode, seconds, seed).items():
        print(f"{k}: {v}")
