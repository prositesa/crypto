"""Hub-level truth fuzz (H2 order-book adversary): BookSynchroniser against a simulated exchange.

A simulated exchange keeps the TRUE book of each symbol (global non-contiguous update ids, batches of
micro updates per 100 ms tick, per-micro bookTicker rows, REST snapshots taken at any past moment).
The hub components (BookSynchroniser over the real state store, on a manual clock) are driven the way
the ingest path and the snapshot scheduler drive them.  After EVERY tick the invariants are checked:

  I1  every usable (SEEDED or SYNCED) book that is reported for a symbol equals the true book at ITS
      OWN last_update_id, inside its frontier, and holds nothing beyond the frontier;
  I2  the sorted price list of each side equals the sorted keys of its quantity map;
  I3  the state store shows the state and last id of the reported book;
  I4  (clean runs only) no GAP, TOP_MISMATCH, INVALID or ALIGN_FAILED desync ever happens;
  I5  (end of run, faults stopped) every book is usable again and sits at the true last batch id
      (or is rationed: resyncs in the window at the limit).

Corruption faults (top / deep, pu intact) taint the book objects that consumed them: tainted books are
exempt from I1 and are reported by outcome (caught / self-healed / still serving wrong).

Usage: python -X utf8 hubfuzz.py <mode> <first seed> <count>      (run from work/, PYTHONPATH=work/src)
Modes: clean, stream, rest, conn, all, corrupt
"""

import bisect
import os
import random
import sys
import time
import traceback
from decimal import Decimal

sys.path.insert(0, os.getcwd())

from tests.unit.marketdata.bookkit import (  # noqa: E402
    PUBLIC,
    SyncWorld,
    depth_event,
    failed,
    make_sync_world,
    ok,
    refusal,
)
from trader.marketdata.book_sync import BookTarget, SnapshotOutcome, SyncReason  # noqa: E402
from trader.marketdata.link import LinkFailure, LinkFailureKind  # noqa: E402
from trader_domain.contract_family import ContractVenue  # noqa: E402
from trader_domain.market_ports import MarketRestFault  # noqa: E402
from trader_domain.order_book import BookState, DepthSnapshot  # noqa: E402

TICK_NS = 100_000_000
DEPTH = 60


class Violation(Exception):
    pass


def D(x):
    return Decimal(str(x))


class Sim:
    """The true book of one symbol and the exchange's emission."""

    def __init__(self, name, rng, rate):
        self.name = name
        self.rng = rng
        self.rate = rate  # expected micro updates per tick
        self.bids = {D("1000.0") - D("0.5") * k: Decimal(rng.randint(1, 9)) for k in range(DEPTH) if rng.random() < 0.9 or k < 8}
        self.asks = {D("1000.5") + D("0.5") * k: Decimal(rng.randint(1, 9)) for k in range(DEPTH) if rng.random() < 0.9 or k < 8}
        self.next_id = rng.randint(10**9, 10**12)
        self.ids = []
        self.states = []
        self.record()
        self.genesis_id = self.next_id
        self.last_batch_u = self.next_id  # pu of the first batch
        self.batches = []  # emitted batches (U, u, pu, bids, asks)
        self.pause_until = -1
        self.tick_index = 0

    def record(self):
        self.ids.append(self.next_id)
        self.states.append((dict(self.bids), dict(self.asks)))
        if len(self.ids) > 4000:
            del self.ids[:1000]
            del self.states[:1000]

    def state_at(self, update_id):
        index = bisect.bisect_right(self.ids, update_id) - 1
        if index < 0:
            return None
        return self.states[index]

    def top(self):
        bp = max(self.bids)
        ap = min(self.asks)
        return (bp, self.bids[bp]), (ap, self.asks[ap])

    def micro(self):
        rng = self.rng
        before = self.top()
        self.next_id += rng.randint(1, 40)
        touched = []
        for _ in range(rng.randint(1, 3)):
            is_bid = rng.random() < 0.5
            book = self.bids if is_bid else self.asks
            grid = [D("1000.0") - D("0.5") * k for k in range(DEPTH)] if is_bid else [D("1000.5") + D("0.5") * k for k in range(DEPTH)]
            # near the touch more often
            index = min(int(rng.expovariate(0.25)), DEPTH - 1)
            price = grid[index]
            action = rng.random()
            if action < 0.3 and len(book) > 9:
                book.pop(price, None)
                touched.append((is_bid, price))
            elif action < 0.4 and len(book) > 9:
                # remove the touch
                best = max(book) if is_bid else min(book)
                book.pop(best, None)
                touched.append((is_bid, best))
            else:
                book[price] = Decimal(rng.randint(1, 9))
                touched.append((is_bid, price))
        self.record()
        after = self.top()
        return self.next_id, touched, (before != after), after

    def tick(self):
        """Generate this tick's micro updates; return (micro list, batch or None)."""
        self.tick_index += 1
        micros = []
        count = 0
        if self.tick_index >= self.pause_until:
            lam = self.rate
            while self.rng.random() < lam / (1 + lam) and count < 12:
                count += 1
            if lam < 1 and self.rng.random() < lam:
                count = max(count, 1)
        for _ in range(count):
            micros.append(self.micro())
        if not micros:
            return micros, None
        first_id = micros[0][0]
        last_id = micros[-1][0]
        touched = {}
        for _, items, _, _ in micros:
            for is_bid, price in items:
                touched[(is_bid, price)] = True
        bids, asks = [], []
        for is_bid, price in touched:
            if is_bid:
                bids.append((price, self.bids.get(price, Decimal(0))))
            else:
                asks.append((price, self.asks.get(price, Decimal(0))))
        batch = (first_id, last_id, self.last_batch_u, tuple(bids), tuple(asks))
        self.last_batch_u = last_id
        self.batches.append(batch)
        if len(self.batches) > 200:
            del self.batches[:50]
        return micros, batch

    def snapshot_at(self, update_id, limit, hint_limit):
        state = self.state_at(update_id)
        if state is None:
            return None
        bids, asks = state
        bid_levels = tuple(sorted(bids.items(), reverse=True))[:limit]
        ask_levels = tuple(sorted(asks.items()))[:limit]
        return DepthSnapshot(
            last_update_id=update_id,
            event_ms=1_000,
            tx_ms=1_000,
            bids=bid_levels,
            asks=ask_levels,
            requested_limit=limit if hint_limit else None,
        )


class Run:
    def __init__(self, seed, mode):
        self.seed = seed
        self.mode = mode
        self.rng = random.Random(seed)
        rng = self.rng
        self.limit = rng.choice([10, 20, 20, 1000, 1000])
        symbols = ["AAAUSDT", "BBBUSDT", "CCCUSDT"][: rng.choice([1, 2, 3])]
        from tests.unit.marketdata.bookkit import universe_world, MANY

        names = list(MANY[: len(symbols)])
        targets = [(name, ContractVenue.USD_M, PUBLIC) for name in names]
        overrides = {"book_snapshot_limit": self.limit}
        if mode in ("stream", "all", "conn", "corrupt", "rest"):
            overrides["book_max_resyncs_per_hour"] = rng.choice([3, 6, 6, 20])
        self.world = universe_world(targets, **overrides)
        self.names = names
        rates = [rng.choice([0.05, 0.3, 1.5, 3.0]) for _ in names]
        self.sims = {name: Sim(name, random.Random(seed * 1000 + i), rate) for i, (name, rate) in enumerate(zip(names, rates, strict=True))}
        self.gen = 1
        self.link_up = False
        self.outage_until = -1
        self.pending = []  # (due_tick, kind, payload)
        self.held = {name: [] for name in names}
        self.rest_requests = []  # (due tick, request, capture micro index plan)
        self.tick_no = 0
        self.faults = 0
        self.taint = {}  # id(book) -> (kind, symbol, tick)
        self.stats = {}
        self.fault_p = {"clean": 0.0, "rest": 0.0, "stream": 0.03, "conn": 0.01, "all": 0.03, "corrupt": 0.0}[mode]
        self.rest_faulty = mode in ("rest", "all", "conn", "stream", "corrupt")
        self.conn_events = mode in ("conn", "all")
        self.corrupt = mode in ("corrupt",)
        self.rotation = None
        self.snapshots_served = 0
        self.log = []
        self.faults_off_at = None

    def bump(self, key, n=1):
        self.stats[key] = self.stats.get(key, 0) + n

    def note(self, text):
        self.log.append(f"t{self.tick_no}: {text}")
        if len(self.log) > 40:
            del self.log[:10]

    def fail(self, text):
        tail = "\n    ".join(self.log[-25:])
        raise Violation(f"seed {self.seed} mode {self.mode} limit {self.limit} tick {self.tick_no}: {text}\n  recent:\n    {tail}")

    # -- delivery ------------------------------------------------------------------------
    def deliver(self, name, batch, generation):
        first, last, prev, bids, asks = batch
        self.world.feed(name, first, last, prev, bids=bids, asks=asks, generation=generation)

    def deliver_to_hub(self, name, batch):
        """Deliver to the live generations (both during a rotation)."""
        if not self.link_up:
            return
        gens = [self.gen]
        if self.rotation is not None:
            gens.append(self.rotation["gen"])
        for generation in gens:
            self.deliver(name, batch, generation)

    def corrupted(self, batch, kind):
        first, last, prev, bids, asks = batch
        if kind == "top" and bids:
            # change the quantity of the touched bid with the highest price
            items = sorted(bids, reverse=True)
            price, qty = items[0]
            new = qty + Decimal(1) if qty > 0 else Decimal(1)
            bids = tuple((p, (new if p == price else q)) for p, q in bids)
        elif kind == "top_ghost":
            ghost = D("1000.25")
            bids = tuple(bids) + ((ghost, Decimal(7)),)
        elif kind == "deep":
            ghost = D("1000.0") - D("0.5") * 12
            bids = tuple((p, q) for p, q in bids if p != ghost) + ((ghost, Decimal(55)),)
        return (first, last, prev, bids, asks)

    def emit_batch(self, name, batch, micros):
        """Apply the stream faults of the simulation to one batch and deliver."""
        rng = self.rng
        sim = self.sims[name]
        # tickers first (real time): one per micro that changed the top
        if self.link_up:
            for micro_id, _, changed, top in micros:
                if changed:
                    (bp, bq), (ap, aq) = top
                    gens = [self.gen] + ([self.rotation["gen"]] if self.rotation is not None else [])
                    for generation in gens:
                        self.world.tick(name, micro_id, bid=(bp, bq), ask=(ap, aq), generation=generation)
        faults_on = self.faults_off_at is None or self.tick_no < self.faults_off_at
        fault = None
        if faults_on and self.fault_p and rng.random() < self.fault_p:
            fault = rng.choice(["drop", "dup", "swap", "hold", "replay", "stale_pu", "reorder_levels"])
        if faults_on and self.corrupt and rng.random() < 0.01:
            fault = rng.choice(["corrupt_top", "corrupt_ghost", "corrupt_deep"])
        held = self.held[name]
        if fault == "drop":
            self.bump("f_drop")
            self.note(f"{name} drop batch u={batch[1]}")
            return
        if fault == "hold":
            self.bump("f_hold")
            held.append(batch)
            self.note(f"{name} hold batch u={batch[1]}")
            if len(held) < rng.randint(2, 12):
                return
            self.note(f"{name} release {len(held)} held")
            for item in held:
                self.deliver_to_hub(name, item)
            held.clear()
            return
        if held:
            held.append(batch)
            if len(held) < rng.randint(2, 12):
                return
            self.note(f"{name} release {len(held)} held")
            for item in held:
                self.deliver_to_hub(name, item)
            held.clear()
            return
        if fault == "swap":
            self.bump("f_swap")
            self.pending.append((self.tick_no + 1, "swap", (name, batch)))
            self.note(f"{name} swap batch u={batch[1]} later")
            return
        if fault == "dup":
            self.bump("f_dup")
            self.note(f"{name} dup batch u={batch[1]}")
            self.deliver_to_hub(name, batch)
            self.deliver_to_hub(name, batch)
            return
        if fault == "replay" and len(sim.batches) > 3:
            old = rng.choice(sim.batches[:-1])
            self.bump("f_replay")
            self.note(f"{name} replay old batch u={old[1]} then batch u={batch[1]}")
            self.deliver_to_hub(name, batch)
            self.deliver_to_hub(name, old)
            return
        if fault in ("corrupt_top", "corrupt_ghost", "corrupt_deep"):
            kind = {"corrupt_top": "top", "corrupt_ghost": "top_ghost", "corrupt_deep": "deep"}[fault]
            bad = self.corrupted(batch, kind)
            self.bump("f_" + fault)
            self.note(f"{name} {fault} batch u={batch[1]}")
            self.mark_taint(name, kind)
            self.deliver_to_hub(name, bad)
            return
        self.deliver_to_hub(name, batch)

    def mark_taint(self, name, kind):
        entry = self.world.sync._active_entry(name)
        books = []
        for generation in self.world.sync._generations.values():
            item = generation.entries.get(name)
            if item is not None:
                if item.serving is not None:
                    books.append(item.serving)
                if item.build is not None:
                    books.append(item.build.book)
        for book in books:
            self.taint[id(book)] = (kind, name, self.tick_no, book)

    # -- rest ----------------------------------------------------------------------------
    def serve_requests(self):
        rng = self.rng
        world = self.world
        for request in world.poll():
            sim = self.sims[request.symbol]
            delay = rng.choice([1, 2, 3, 5, 10, 30]) if rng.random() < 0.9 else rng.choice([100, 700])
            # capture: at some micro index between the request moment and the answer moment
            latest = sim.ids[-1]
            self.rest_requests.append([self.tick_no + delay, request, latest, self.tick_no])
            self.bump("rest_requests")
        due = [item for item in self.rest_requests if item[0] <= self.tick_no]
        self.rest_requests = [item for item in self.rest_requests if item[0] > self.tick_no]
        for _, request, id_at_request, tick_at_request in due:
            sim = self.sims[request.symbol]
            if self.rest_faulty and rng.random() < 0.12:
                kind = rng.choice(["timeout", "refused", "stale", "dup_old"])
                if kind == "timeout":
                    world.sync.snapshot_arrived(request, failed(MarketRestFault.TIMEOUT))
                    self.note(f"rest timeout {request.symbol}")
                    continue
                if kind == "refused":
                    world.sync.snapshot_arrived(request, failed(MarketRestFault.THROTTLED, retry_after_ns=3_000_000_000))
                    self.note(f"rest 429 {request.symbol}")
                    continue
                if kind == "stale":
                    # an older snapshot than the request moment (a cache)
                    cut = max(0, len(sim.ids) - rng.randint(5, 60))
                    update_id = sim.ids[min(cut, len(sim.ids) - 1)]
                    snap = sim.snapshot_at(update_id, request.limit, rng.random() < 0.5)
                    self.note(f"rest stale snapshot L={update_id} for {request.symbol}")
                    if snap is not None:
                        world.sync.snapshot_arrived(request, ok(snap))
                    continue
            # capture anywhere between the request moment and now (state history by id)
            upper = len(sim.ids) - 1
            lower_ids = sim.ids
            index_request = bisect.bisect_right(lower_ids, id_at_request) - 1
            index = rng.randint(max(0, min(index_request, upper)), upper)
            update_id = sim.ids[index]
            snap = sim.snapshot_at(update_id, request.limit, rng.random() < 0.6)
            if snap is None:
                continue
            self.snapshots_served += 1
            self.note(f"rest answers {request.symbol} L={update_id} (latest {sim.ids[-1]}) attempt {request.attempt}")
            world.sync.snapshot_arrived(request, ok(snap))
            if self.rest_faulty and rng.random() < 0.05:
                self.note("rest duplicate answer")
                world.sync.snapshot_arrived(request, ok(snap))

    # -- connection ----------------------------------------------------------------------
    def connection_events(self):
        rng = self.rng
        sync = self.world.sync
        if not self.link_up and self.tick_no >= self.outage_until:
            self.gen += 1 if self.tick_no > 1 else 0
            sync.link_live(PUBLIC, self.gen)
            self.link_up = True
            self.note(f"link live gen {self.gen}")
        if self.conn_events and self.link_up and self.rotation is None and rng.random() < 0.004:
            if rng.random() < 0.5:
                self.note("link lost")
                sync.link_lost(PUBLIC, self.gen, LinkFailure(LinkFailureKind.NETWORK, "x"))
                self.link_up = False
                self.outage_until = self.tick_no + rng.randint(1, 40)
                for name in self.names:
                    self.held[name].clear()
                self.bump("c_lost")
            else:
                new_gen = self.gen + 1
                state = sync.begin_generation(PUBLIC, new_gen)
                self.rotation = {"gen": new_gen, "since": self.tick_no}
                self.note(f"rotation begin gen {new_gen} state {state}")
                self.bump("c_rotation")
        if self.rotation is not None:
            state = sync.generation_state(PUBLIC, self.rotation["gen"])
            age = self.tick_no - self.rotation["since"]
            if state.value == "READY" and rng.random() < 0.5:
                self.note(f"rotation commit gen {self.rotation['gen']}")
                sync.commit_generation(PUBLIC, self.rotation["gen"])
                self.gen = self.rotation["gen"]
                self.rotation = None
                self.bump("c_commit")
            elif age > 400 or state.value == "GONE":
                self.note(f"rotation discard gen {self.rotation['gen']}")
                sync.discard_generation(PUBLIC, self.rotation["gen"])
                self.rotation = None
                self.bump("c_discard")
        if self.conn_events and self.link_up and rng.random() < 0.0007:
            self.note("restart_books (invalidate_all)")
            sync.restart_books()
            self.bump("c_restart_books")

    # -- one tick ------------------------------------------------------------------------
    def step(self):
        self.tick_no += 1
        world = self.world
        self.connection_events()
        for due_tick, kind, payload in [p for p in self.pending if p[0] <= self.tick_no]:
            if kind == "swap":
                name, batch = payload
                self.note(f"{name} swapped batch u={batch[1]} arrives")
                self.deliver_to_hub(name, batch)
        self.pending = [p for p in self.pending if p[0] > self.tick_no]
        for name in self.names:
            sim = self.sims[name]
            if self.rng.random() < 0.003 and self.fault_p:
                sim.pause_until = sim.tick_index + self.rng.randint(5, 600)
            micros, batch = sim.tick()
            if batch is not None:
                self.emit_batch(name, batch, micros)
        world.advance(0.1)
        self.serve_requests()
        self.check()

    # -- invariants ----------------------------------------------------------------------
    def check(self):
        sync = self.world.sync
        store = self.world.world.store
        for name in self.names:
            entry = sync._active_entry(name)
            book = None if entry is None else entry.reported()
            snapshot = store.snapshot(name)
            if book is None:
                continue
            # I3: store consistency (only for the reported book of the active generation)
            attached = store._meta[name].book
            if attached is not book and attached is not None:
                # the store may hold the previous object only transiently; report it as a fact
                self.bump("i3_store_not_reported_book")
            if attached is book and snapshot is not None:
                if snapshot.book_state is not book.state:
                    self.fail(f"I3 store state {snapshot.book_state} but book {book.state} for {name}")
                expected = book.last_update_id if book.is_usable else None
                if snapshot.book_last_update_id != expected:
                    self.fail(f"I3 store id {snapshot.book_last_update_id} but book {expected} for {name}")
            if not book.is_usable:
                continue
            tainted = self.taint.get(id(book))
            self.check_content(name, book, tainted)
        for generation in sync._generations.values():
            for name, entry in generation.entries.items():
                if entry.serving is not None and entry.serving.is_usable and (generation.number, name) != (None, None):
                    tainted = self.taint.get(id(entry.serving))
                    self.check_content(name, entry.serving, tainted, where=f"gen{generation.number}")

    def check_content(self, name, book, tainted, where="active"):
        sim = self.sims[name]
        last = book.last_update_id
        state = sim.state_at(last)
        if state is None:
            self.bump("skip_old_history")
            return
        bids_true, asks_true = state
        for side_name, side, truth in (("bid", book._bids, bids_true), ("ask", book._asks, asks_true)):
            if side.prices != sorted(side.quantities):
                self.fail(f"I2 price list of {side_name} differs from keys in {name}")
            frontier = side.frontier
            if frontier is None:
                expected = dict(truth)
            elif side_name == "bid":
                expected = {p: q for p, q in truth.items() if p >= frontier}
            else:
                expected = {p: q for p, q in truth.items() if p <= frontier}
            if side.quantities != expected:
                if tainted is not None:
                    self.bump("tainted_wrong_while_usable")
                    return
                missing = {p: q for p, q in expected.items() if side.quantities.get(p) != q}
                extra = {p: q for p, q in side.quantities.items() if p not in expected}
                self.fail(
                    f"I1 {where} book of {name} state {book.state.value} last_id {last} differs from truth on the {side_name} side: "
                    f"differing {dict(list(missing.items())[:4])} extra {dict(list(extra.items())[:4])} frontier {frontier}"
                )

    def finish(self):
        """Stop the faults, heal the world, and check I5 / I4."""
        rng = self.rng
        self.faults_off_at = 0
        self.fault_p = 0.0
        self.corrupt = False
        self.rest_faulty = False
        self.conn_events = False
        # complete any rotation, bring the link up, release held events
        for name in self.names:
            self.held[name].clear()
        for _ in range(900):
            if self.rotation is not None:
                self.world.sync.discard_generation(PUBLIC, self.rotation["gen"])
                self.rotation = None
            for name in self.names:
                self.sims[name].pause_until = -1
            self.step()
        if self.mode in ("clean",):
            self.check_clean_counters()
        # I5
        sync = self.world.sync
        for name in self.names:
            entry = sync._active_entry(name)
            book = None if entry is None else entry.reported()
            sim = self.sims[name]
            window = sync.resync_policy.in_window(name, self.world.now)
            limited = sync.resync_policy.limited_until(name, self.world.now)
            if book is None or not book.is_usable:
                if limited is None and window < self.world.settings.book_max_resyncs_per_hour:
                    self.fail(f"I5 book of {name} not usable after healing: {None if book is None else book.state} window {window} limited {limited}")
                self.bump("end_not_usable_but_rationed")
                continue
            if book.last_update_id != sim.last_batch_u:
                tainted = self.taint.get(id(book))
                if tainted is None:
                    self.fail(f"I5 book of {name} at {book.last_update_id} but exchange at {sim.last_batch_u} after healing (state {book.state})")
            tainted = self.taint.get(id(book))
            if tainted is not None:
                self.bump(f"end_tainted_{tainted[0]}_still_serving")

    def check_clean_counters(self):
        counters = self.world.sync.counters
        bad = {k: v for k, v in counters.desyncs.items() if k in ("GAP", "TOP_MISMATCH", "INVALID", "ALIGN_FAILED", "CROSSED")}
        if bad:
            self.fail(f"I4 clean run desynced {bad}")


def run(seed, mode, ticks):
    runner = Run(seed, mode)
    runner.world.sync.link_live(PUBLIC, runner.gen)
    runner.link_up = True
    for _ in range(ticks):
        runner.step()
    runner.finish()
    return runner


def main():
    mode = sys.argv[1]
    first = int(sys.argv[2])
    count = int(sys.argv[3])
    ticks = int(sys.argv[4]) if len(sys.argv) > 4 else 2400
    failures = []
    stats = {}
    started = time.perf_counter()
    for seed in range(first, first + count):
        try:
            runner = run(seed, mode, ticks)
            for key, value in runner.stats.items():
                stats[key] = stats.get(key, 0) + value
            counters = runner.world.sync.counters
            for key, value in counters.desyncs.items():
                stats["desync_" + key] = stats.get("desync_" + key, 0) + value
            stats["snapshots_requested"] = stats.get("snapshots_requested", 0) + counters.snapshots_requested
            stats["builds_failed"] = stats.get("builds_failed", 0) + counters.builds_failed
            stats["resyncs_limited"] = stats.get("resyncs_limited", 0) + counters.resyncs_limited
            stats["proactive_refreshes"] = stats.get("proactive_refreshes", 0) + counters.proactive_refreshes
            stats["common_cause"] = stats.get("common_cause", 0) + counters.common_cause_events
            stats["events_applied"] = stats.get("events_applied", 0) + counters.events_applied
        except Violation as exc:
            failures.append((seed, str(exc)))
        except Exception:  # noqa: BLE001
            failures.append((seed, traceback.format_exc()))
    elapsed = time.perf_counter() - started
    print(f"mode={mode} seeds={first}..{first + count - 1} ticks={ticks} failures={len(failures)} in {elapsed:.1f}s")
    for key in sorted(stats):
        print(f"  {key}: {stats[key]}")
    for seed, text in failures[:4]:
        print(f"--- seed {seed}\n{text[:3500]}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
