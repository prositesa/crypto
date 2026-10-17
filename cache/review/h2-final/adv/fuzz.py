"""Randomised differential fuzzing of LocalOrderBook against the reference RefBook (T4 adversary).

Two generators:
  exchange(seed): a simulated exchange (global non-contiguous ids, chained pu) with a ground-truth book;
      snapshots of every kind (after / inside / gap-id / initial), limits, thin sides, duplicates,
      replays, swaps, drops, events before the snapshot, hub resets after DESYNC.
      Besides the differential check there is a GROUND-TRUTH check: a SYNCED/SEEDED book must equal
      the true book at its last_update_id inside its frontier.
  chaos(seed): a tiny id/price universe with random garbage in every order, ids at int64 edges.

Usage: python -I -X utf8 fuzz.py exchange 0 1500    (mode, first seed, count)
"""

import os
import random
import sys
import time
import traceback
from decimal import Decimal
from fractions import Fraction

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ref_book import (  # noqa: E402
    BUFFERING_STATES,
    COUNTER_NAMES,
    RefBook,
    close,
    ref_depth_within,
    ref_walk,
)
from trader_domain import order_book as ob  # noqa: E402

SYMBOL = "FUZZUSDT"
MAX_ID = 2**63 - 1


class Mismatch(Exception):
    pass


def short(delta):
    return (
        f"E(U={delta.first_id},u={delta.last_id},pu={delta.prev_id},"
        f"b={[(str(p), str(q)) for p, q in delta.bids][:4]}{'+' if len(delta.bids) > 4 else ''},"
        f"a={[(str(p), str(q)) for p, q in delta.asks][:4]}{'+' if len(delta.asks) > 4 else ''},"
        f"{delta.symbol})"
    )


def short_snap(s):
    return (
        f"S(L={s.last_update_id},lim={s.requested_limit},nb={len(s.bids)},na={len(s.asks)},"
        f"b0={[(str(p), str(q)) for p, q in s.bids][:2]},a0={[(str(p), str(q)) for p, q in s.asks][:2]})"
    )


class Driver:
    """Feeds the same calls to the real book and to the reference and compares everything."""

    def __init__(self, max_buf, min_levels, *, measures=True):
        self.real = ob.LocalOrderBook(SYMBOL, max_buf, min_levels)
        self.ref = RefBook(SYMBOL, max_buf, min_levels)
        self.log = []
        self.prev_version = self.real.version
        self.prev_content = ({}, {})
        self.measures = measures
        self.rng = random.Random(12345)
        self.steps = 0
        self.joins = 0
        self.outcomes = {}

    # ------------------------------------------------------------------------------------
    def fail(self, text):
        tail = "\n    ".join(self.log[-14:])
        raise Mismatch(f"{text}\n  last ops:\n    {tail}")

    def call(self, name, arg=None):
        self.steps += 1
        if name == "buffer":
            self.log.append(f"buffer {short(arg)}")
            got = self.real.buffer(arg).value
            want = self.ref.buffer(arg)
        elif name == "apply":
            self.log.append(f"apply {short(arg)}")
            got = self.real.apply(arg).value
            want = self.ref.apply(arg)
        elif name == "snap":
            self.log.append(f"snap {short_snap(arg)}")
            got = self.real.load_snapshot(arg).value
            want = self.ref.load_snapshot(arg)
            if got in ("SYNCED", "SEEDED"):
                self.joins += 1
        elif name == "reset":
            self.log.append("reset")
            self.real.reset()
            self.ref.reset()
            got = want = "-"
        elif name == "limited":
            self.log.append("limited")
            self.real.mark_resync_limited()
            self.ref.mark_resync_limited()
            got = want = "-"
        else:
            raise AssertionError(name)
        self.outcomes[(name, got)] = self.outcomes.get((name, got), 0) + 1
        if got != want:
            self.fail(f"outcome of {name}: real {got} reference {want}")
        self.check()
        return got

    def hub_event(self, delta):
        if self.real.state.value in BUFFERING_STATES:
            return self.call("buffer", delta)
        return self.call("apply", delta)

    # ------------------------------------------------------------------------------------
    def check(self):
        real, ref = self.real, self.ref
        if real.state.value != ref.state:
            self.fail(f"state: real {real.state.value} reference {ref.state}")
        if real.last_update_id != ref.last:
            self.fail(f"last_update_id: real {real.last_update_id} reference {ref.last}")
        if real.buffered_events != len(ref.buf):
            self.fail(f"buffered: real {real.buffered_events} reference {len(ref.buf)}")
        # content (whatever the state) and internal list/dict agreement
        for side, rb, fb, rf, ff in (
            ("bids", real._bids, ref.bids, real._bids.frontier, ref.bid_frontier),  # noqa: SLF001
            ("asks", real._asks, ref.asks, real._asks.frontier, ref.ask_frontier),  # noqa: SLF001
        ):
            if rb.quantities != fb:
                self.fail(f"{side} content differs")
            if rf != ff:
                self.fail(f"{side} frontier: real {rf} reference {ff}")
            prices = rb.prices
            if any(prices[i] >= prices[i + 1] for i in range(len(prices) - 1)):
                self.fail(f"{side} price list not strictly ascending")
            if set(prices) != set(rb.quantities) or len(prices) != len(rb.quantities):
                self.fail(f"{side} price list and map disagree")
            for p in prices:
                if p <= 0 or rb.quantities[p] <= 0:
                    self.fail(f"{side} non-positive level {p} {rb.quantities[p]}")
        # counters
        counters = real.counters
        for name in COUNTER_NAMES:
            if getattr(counters, name) != ref.c[name]:
                self.fail(f"counter {name}: real {getattr(counters, name)} reference {ref.c[name]}")
        # version monotone, content change implies version change
        content = (dict(real._bids.quantities), dict(real._asks.quantities))  # noqa: SLF001
        if real.version < self.prev_version:
            self.fail("version went back")
        if content != self.prev_content and real.version == self.prev_version:
            self.fail("content changed without a version change")
        self.prev_version = real.version
        self.prev_content = content
        # reads
        top = real.top()
        want_top = ref.top()
        if (top is None) != (want_top is None):
            self.fail(f"top presence: real {top} reference {want_top}")
        if top is not None:
            got = (top.bid, top.bid_quantity, top.ask, top.ask_quantity, top.last_update_id)
            if got != want_top or top.version != real.version:
                self.fail(f"top: real {got} reference {want_top}")
        if not ref.usable():
            if real.view() is not None or real.view(3) is not None:
                self.fail("view offered although not usable")
            return
        for count in (None, 1, 2, 5, self.rng.randint(1, 9)):
            self.check_view(count)

    def check_view(self, count):
        real, ref = self.real, self.ref
        view = real.view(count)
        want = ref.view(count)
        if view is None:
            self.fail(f"view({count}) is None although usable")
        if view is not real.view(count):
            self.fail("view not cached for an unchanged book")
        if view.version != real.version or view.last_update_id != ref.last:
            self.fail("view version or last_update_id")
        if view.state.value != ref.state:
            self.fail(f"view.state {view.state.value} vs {ref.state}")
        if view.symbol != SYMBOL:
            self.fail("view symbol")
        bids, asks, bf, af, cb, ca, bps_b, bps_a = want
        if list(view.bids) != bids or list(view.asks) != asks:
            self.fail(f"view({count}) levels differ")
        if view.bid_frontier != bf or view.ask_frontier != af:
            self.fail(f"view({count}) frontier: real {view.bid_frontier}/{view.ask_frontier} ref {bf}/{af}")
        if view.complete_bid != cb or view.complete_ask != ca:
            self.fail(f"view({count}) completeness")
        for got_bps, want_bps, name in (
            (view.known_depth_bps_bid, bps_b, "bid"),
            (view.known_depth_bps_ask, bps_a, "ask"),
        ):
            if (got_bps is None) != (want_bps is None):
                self.fail(f"known_depth_bps_{name} presence")
            if got_bps is not None and abs(Fraction(got_bps) - want_bps) > want_bps / 10**12 + Fraction(1, 10**12):
                self.fail(f"known_depth_bps_{name}: {got_bps} vs {float(want_bps)}")
        if not self.measures:
            return
        for side, listed, front in (("bid", bids, bf), ("ask", asks, af)):
            enum_side = ob.BookSide.BID if side == "bid" else ob.BookSide.ASK
            for bps in (0, 1, Decimal("2.5"), 10, 25, Decimal("99.99"), 10000, self.rng.randint(0, 400)):
                got = ob.depth_within(view, enum_side, bps)
                wq, wn, wc = ref_depth_within(listed, front, side, bps)
                if not (close(got.quantity, wq) and close(got.notional, wn) and got.complete == wc):
                    self.fail(f"depth_within {side} {bps}: {got} vs {(float(wq), float(wn), wc)}")
            total = sum(Fraction(p) * Fraction(q) for p, q in listed)
            for note in (
                Decimal("0.0001"),
                Decimal(1),
                Decimal("123.456"),
                Decimal(str(float(total) / 2 + 1)),
                Decimal(str(float(total) * 1.5 + 1)),
            ):
                got = ob.walk_book(view, enum_side, note)
                avg, fn, fq, comp, cens = ref_walk(listed, front, note)
                ok = (
                    close(got.avg_price, avg)
                    and close(got.filled_notional, fn)
                    and close(got.filled_quantity, fq)
                    and got.complete == comp
                    and got.censored == cens
                )
                if not ok:
                    self.fail(f"walk_book {side} {note}: {got} vs {(avg and float(avg), float(fn), float(fq), comp, cens)}")


# =============================================================================================
# generator 1: simulated exchange with ground truth
# =============================================================================================

GRID_MID = 100_000


def price_of(index):
    return Decimal(index).scaleb(-1)


class Truth:
    def __init__(self, rng, n_events, side_levels):
        self.rng = rng
        self.bids = {}
        self.asks = {}
        idx = GRID_MID - 1
        for _ in range(side_levels):
            self.bids[idx] = self.qty()
            idx -= rng.choice((1, 1, 1, 2, 3))
        idx = GRID_MID + 1
        for _ in range(side_levels):
            self.asks[idx] = self.qty()
            idx += rng.choice((1, 1, 1, 2, 3))
        self.initial = (dict(self.bids), dict(self.asks))
        self.events = []
        self.states = []
        self.by_last = {}
        base = rng.choice((0, 5, 1000, 2**31 - 100, 2**40, 2**62, MAX_ID - 100_000 * 60))
        last = base + rng.randint(1, 50)
        self.first_prev = last
        for k in range(n_events):
            changes_b, changes_a = self.step()
            gap = rng.choice((0, 0, 1, 2, 5, 40))
            first = last + 1 + gap
            span = rng.choice((0, 0, 0, 1, 4, 30, 300))
            final = first + span
            if final > MAX_ID:
                break
            self.events.append(
                ob.DepthDelta(
                    symbol=SYMBOL,
                    first_id=first,
                    last_id=final,
                    prev_id=last,
                    event_ms=1_700_000_000_000 + k,
                    tx_ms=1_700_000_000_000 + k - 1,
                    bids=self.fmt_levels(changes_b),
                    asks=self.fmt_levels(changes_a),
                )
            )
            self.states.append((dict(self.bids), dict(self.asks)))
            self.by_last[final] = k
            last = final

    def qty(self):
        return Decimal(self.rng.randint(1, 5000)).scaleb(-3)

    def fmt_levels(self, changes):
        out = []
        for idx, qty in changes.items():
            places = self.rng.choice((1, 1, 2, 3, 5))
            price = price_of(idx).quantize(Decimal(1).scaleb(-places))
            if qty == 0:
                qty = self.rng.choice((Decimal(0), Decimal("0.000"), Decimal("0E-8"), Decimal("-0")))
            else:
                qty = qty.quantize(Decimal(1).scaleb(-self.rng.choice((3, 4, 6))))
            out.append((price, qty))
        self.rng.shuffle(out)
        return tuple(out)

    def step(self):
        rng = self.rng
        changes = ({}, {})
        for _ in range(rng.choice((1, 1, 2, 3, 5, 12, 40))):
            side = rng.randint(0, 1)
            book = self.bids if side == 0 else self.asks
            other = self.asks if side == 0 else self.bids
            roll = rng.random()
            if roll < 0.30 and book:
                idx = rng.choice(list(book))
            elif roll < 0.42 and book:
                idx = max(book) if side == 0 else min(book)
            elif roll < 0.55:
                idx = (GRID_MID - 1 - rng.randint(0, 450)) if side == 0 else (GRID_MID + 1 + rng.randint(0, 450))
            else:
                near = max(book) if side == 0 and book else min(book) if book else GRID_MID
                idx = near + rng.randint(-6, 6)
            qty = Decimal(0) if rng.random() < 0.35 else self.qty()
            if qty > 0 and other:
                if (side == 0 and idx >= min(other)) or (side == 1 and idx <= max(other)):
                    continue  # a real exchange never crosses
            if qty == 0 and len(book) <= 1:
                continue
            if qty == 0:
                book.pop(idx, None)
            else:
                book[idx] = qty
            changes[side][idx] = qty
        return changes


def true_levels(state_side, descending):
    return sorted(state_side.items(), key=lambda kv: kv[0], reverse=descending)


def make_snapshot(truth, rng, kind, j, limit, report):
    """Returns (snapshot, truth_index_or_None)."""
    ev = truth.events
    before = truth.initial if j == 0 else truth.states[j - 1]
    after = truth.states[j]
    if kind == "after":
        bids, asks, snap_id, tindex = after[0], after[1], ev[j].last_id, j
    elif kind == "initial":
        bids, asks, snap_id, tindex = truth.initial[0], truth.initial[1], ev[0].prev_id, -1
        j = 0
    elif kind == "gapid":
        low = ev[j].prev_id
        high = ev[j].first_id
        if high - low < 2:
            return None
        bids, asks, snap_id, tindex = before[0], before[1], rng.randint(low + 1, high - 1), j - 1
    elif kind == "inside":
        if ev[j].last_id == ev[j].first_id:
            return None
        snap_id = rng.randint(ev[j].first_id, ev[j].last_id - 1)
        bids, asks = dict(before[0]), dict(before[1])
        for p, q in ev[j].bids:
            if rng.random() < 0.5:
                idx = int(p.scaleb(1))
                if q == 0:
                    bids.pop(idx, None)
                else:
                    bids[idx] = q
        for p, q in ev[j].asks:
            if rng.random() < 0.5:
                idx = int(p.scaleb(1))
                if q == 0:
                    asks.pop(idx, None)
                else:
                    asks[idx] = q
        tindex = None
    else:
        raise AssertionError(kind)
    bid_levels = tuple((price_of(i), q) for i, q in true_levels(bids, True)[:limit])
    ask_levels = tuple((price_of(i), q) for i, q in true_levels(asks, False)[:limit])
    snap = ob.DepthSnapshot(
        last_update_id=snap_id,
        event_ms=1,
        tx_ms=1,
        bids=bid_levels,
        asks=ask_levels,
        requested_limit=limit if report == "exact" else None,
    )
    return snap, tindex


def restrict(state_side, frontier, is_bid):
    out = {}
    for idx, q in state_side.items():
        price = price_of(idx)
        if frontier is not None and (price < frontier if is_bid else price > frontier):
            continue
        out[price] = q
    return out


def truth_state(truth, tindex):
    if tindex == -1:
        return truth.initial
    return truth.states[tindex]


def run_exchange(seed, tamper, stats, clean=False):
    rng = random.Random(seed)
    side_levels = rng.choice((2, 4, 8, 20, 60, 150, 300))
    truth = Truth(rng, rng.randint(15, 90), side_levels)
    n = len(truth.events)
    if n < 6:
        return None
    min_levels = rng.choice((1, 1, 2, 3, 5))
    max_buf = rng.choice((1, 2, 4, 10, 50, 1000, 1000))
    if clean:
        min_levels = rng.choice((1, 2, 3))
        max_buf = rng.choice((20, 100, 1000))
    driver = Driver(max_buf, min_levels)
    start = rng.randint(0, n // 2)
    # delivery timeline: indices into truth.events, perturbed
    timeline = []
    i = start
    while i < n:
        if tamper and rng.random() < 0.05:
            i += 1  # drop
            continue
        timeline.append(i)
        if tamper and rng.random() < 0.06:
            timeline.append(i)  # duplicate right after
        if tamper and rng.random() < 0.05 and timeline and len(timeline) > 3:
            timeline.append(rng.choice(timeline[:-1]))  # replay of an earlier event
        if tamper and rng.random() < 0.04:
            if len(timeline) >= 2:
                timeline[-1], timeline[-2] = timeline[-2], timeline[-1]  # swap
        i += 1
    if not timeline:
        return None
    pending = []  # (due_t, center_index)
    first_snaps = sorted(rng.sample(range(len(timeline) + 1), k=min(len(timeline) + 1, rng.randint(1, 3))))
    for t in first_snaps:
        pending.append((t, None))
    last_snapshot_tindex = [None]
    snapshot_kind_ok = [False]

    def deliver_snapshot(center):
        if center is None:
            center = timeline[min(len(timeline) - 1, max(0, t_now[0]))]
        for _ in range(8):
            kind = rng.choice(("after", "after", "after", "inside", "inside", "gapid", "initial"))
            if clean and driver.real.state.value not in BUFFERING_STATES:
                return
            j = min(n - 1, max(0, center + rng.randint(-6, 6)))
            if rng.random() < 0.08:
                j = rng.randint(0, n - 1)
            if kind == "initial":
                j = 0
            limit = rng.choice((1, 2, 3, 5, 10, 10, 20, 50, 100, 500, 1000, 1000))
            if clean:
                limit = rng.choice((5, 10, 20, 50, 100, 500, 1000))
            report = rng.choice(("exact", "exact", "exact", "none"))
            made = make_snapshot(truth, rng, kind, j, limit, report)
            if made is None:
                continue
            snap, tindex = made
            stats["snap_" + kind] = stats.get("snap_" + kind, 0) + 1
            was = driver.real.state.value
            outcome = driver.call("snap", snap)
            if was in BUFFERING_STATES and outcome in ("SEEDED", "SYNCED"):
                last_snapshot_tindex[0] = tindex
            return
        return

    t_now = [0]
    for t, idx in enumerate(timeline):
        t_now[0] = t
        for entry in [p for p in pending if p[0] <= t]:
            pending.remove(entry)
            deliver_snapshot(entry[1] if entry[1] is not None else idx)
        roll = rng.random()
        if clean:
            roll = 1.0 if rng.random() > 0.01 else 0.0
        event = truth.events[idx]
        if roll < 0.02:
            event = ob.DepthDelta(
                symbol="OTHERUSDT",
                first_id=event.first_id,
                last_id=event.last_id,
                prev_id=event.prev_id,
                event_ms=event.event_ms,
                tx_ms=event.tx_ms,
                bids=event.bids,
                asks=event.asks,
            )
            driver.hub_event(event)
        elif roll < 0.035:
            driver.call("apply", event)  # misuse in whichever state
        elif roll < 0.05:
            driver.call("buffer", event)  # misuse in whichever state
        else:
            driver.hub_event(event)
        truth_check(driver, truth, last_snapshot_tindex, stats)
        state = driver.real.state.value
        if state in ("DESYNC", "RESYNC_LIMITED") and rng.random() < 0.85:
            if state == "RESYNC_LIMITED" or rng.random() < 0.9:
                driver.call("reset")
            pending.append((t + rng.randint(0, 4), idx))
        elif state == "STALE_SNAPSHOT" and rng.random() < 0.7:
            pending.append((t + rng.randint(0, 3), idx + rng.randint(1, 6)))
        elif rng.random() < 0.004:
            driver.call("limited")
        elif rng.random() < 0.006:
            driver.call("reset")
            pending.append((t + rng.randint(0, 3), idx))
    stats["final_" + driver.real.state.value] = stats.get("final_" + driver.real.state.value, 0) + 1
    for key, value in driver.outcomes.items():
        stats["o_" + key[0] + "_" + key[1]] = stats.get("o_" + key[0] + "_" + key[1], 0) + value
    return driver


def truth_check(driver, truth, last_snapshot_tindex, stats):
    real = driver.real
    state = real.state.value
    if state == "SYNCED":
        k = truth.by_last.get(real.last_update_id)
        if k is None:
            driver.fail(f"SYNCED with last_update_id {real.last_update_id} that is no event end")
        tindex = k
    elif state == "SEEDED":
        tindex = last_snapshot_tindex[0]
        if tindex is None:
            return
    else:
        return
    bids, asks = truth_state(truth, tindex)
    want_b = restrict(bids, real._bids.frontier, True)  # noqa: SLF001
    want_a = restrict(asks, real._asks.frontier, False)  # noqa: SLF001
    if real._bids.quantities != want_b or real._asks.quantities != want_a:  # noqa: SLF001
        driver.fail(f"GROUND TRUTH differs in state {state} at truth index {tindex}")
    stats["truth_checks_" + state] = stats.get("truth_checks_" + state, 0) + 1


# =============================================================================================
# generator 2: chaos in a tiny universe
# =============================================================================================


def run_chaos(seed, stats):
    rng = random.Random(seed)
    base = rng.choice((0, 3, 1000, 2**31 - 8, 2**32 - 8, 2**53 - 8, MAX_ID - 80))
    span = min(60, MAX_ID - base)
    min_levels = rng.choice((1, 1, 2, 3))
    max_buf = rng.choice((1, 2, 3, 6, 50))
    driver = Driver(max_buf, min_levels)
    prices = [Decimal(p) for p in (1, 2, 3, 4, 5, 6, 7, 8)]
    profile = seed % 3  # 0: mostly plausible, 1: noisy, 2: very noisy
    chained_p = (0.85, 0.6, 0.3)[profile]
    valid_snapshot_p = (0.9, 0.7, 0.4)[profile]

    def px(p):
        return p.quantize(Decimal(1).scaleb(-rng.choice((0, 1, 2, 4))))

    def rand_levels(zero_ok, count):
        chosen = rng.sample(prices, k=min(count, len(prices)))
        out = []
        for p in chosen:
            if zero_ok and rng.random() < 0.4:
                q = rng.choice((Decimal(0), Decimal("0.0"), Decimal("-0")))
            else:
                q = Decimal(rng.randint(1, 9))
            out.append((px(p), q))
        return tuple(out)

    last_u = [base + rng.randint(0, 5)]

    def rand_event(symbol=SYMBOL):
        chained = rng.random() < chained_p
        if chained:
            pu = last_u[0]
            u0 = pu + 1 + rng.choice((0, 0, 1, 3))
        else:
            u0 = base + rng.randint(1, span)
            pu = max(0, u0 - 1 - rng.choice((0, 0, 1, 4, 9)))
            if rng.random() < 0.2:
                pu = max(0, u0 - 1)
        u1 = u0 + rng.choice((0, 0, 1, 5, 20))
        u0 = min(u0, MAX_ID)
        u1 = min(u1, MAX_ID)
        if pu >= u0:
            pu = u0 - 1
        if pu < 0:
            return None
        if chained:
            last_u[0] = u1
        return ob.DepthDelta(
            symbol=symbol,
            first_id=u0,
            last_id=u1,
            prev_id=pu,
            event_ms=5,
            tx_ms=5,
            bids=rand_levels(True, rng.choice((0, 1, 2, 3))),
            asks=rand_levels(True, rng.choice((0, 1, 2, 3))),
        )

    def rand_snapshot():
        # allow crossed and thin books on purpose
        nb = rng.choice((0, 1, 2, 3, 4, 5)) if profile else rng.choice((2, 3, 3, 4, 5))
        na = rng.choice((0, 1, 2, 3, 4, 5)) if profile else rng.choice((2, 3, 3, 4, 5))
        if rng.random() < valid_snapshot_p:
            mid = rng.randint(3, 5)
            bidp = sorted((p for p in prices if p <= mid), reverse=True)[:nb]
            askp = sorted(p for p in prices if p > mid)[:na]
        else:
            bidp = sorted(rng.sample(prices, k=nb), reverse=True)
            askp = sorted(rng.sample(prices, k=na))
        limit = rng.choice((None, None, 1, 2, 3, 5, 8))
        if limit is not None and max(len(bidp), len(askp)) > limit:
            limit = max(len(bidp), len(askp))
        snap_id = rng.choice((last_u[0], last_u[0] - rng.randint(0, 3), last_u[0] - rng.randint(0, 6), base + rng.randint(0, span)))
        snap_id = max(0, min(MAX_ID, snap_id))
        return ob.DepthSnapshot(
            last_update_id=snap_id,
            event_ms=1,
            tx_ms=1,
            bids=tuple((px(p), Decimal(rng.randint(1, 9))) for p in bidp),
            asks=tuple((px(p), Decimal(rng.randint(1, 9))) for p in askp),
            requested_limit=limit,
        )

    for _ in range(rng.randint(20, 160)):
        roll = rng.random()
        if roll < 0.45:
            event = rand_event()
            if event is not None:
                driver.hub_event(event)
        elif roll < 0.52:
            event = rand_event()
            if event is not None:
                driver.call("buffer", event)
        elif roll < 0.58:
            event = rand_event()
            if event is not None:
                driver.call("apply", event)
        elif roll < 0.86:
            driver.call("snap", rand_snapshot())
        elif roll < 0.90:
            event = rand_event("OTHERUSDT")
            if event is not None:
                driver.hub_event(event)
        elif roll < 0.95:
            driver.call("reset")
        elif roll < 0.96:
            driver.call("limited")
        else:
            if driver.real.state.value in ("DESYNC", "STALE_SNAPSHOT"):
                driver.call("reset")
        if driver.real.state.value in ("DESYNC", "RESYNC_LIMITED") and rng.random() < 0.5:
            driver.call("reset")
    stats["final_" + driver.real.state.value] = stats.get("final_" + driver.real.state.value, 0) + 1
    for key, value in driver.outcomes.items():
        stats["o_" + key[0] + "_" + key[1]] = stats.get("o_" + key[0] + "_" + key[1], 0) + value
    return driver


# =============================================================================================


def main():
    mode = sys.argv[1]
    first = int(sys.argv[2])
    count = int(sys.argv[3])
    stats = {}
    failures = []
    started = time.perf_counter()
    steps = 0
    sequences = 0
    for seed in range(first, first + count):
        try:
            if mode == "exchange":
                driver = run_exchange(seed, tamper=False, stats=stats)
            elif mode == "exchange_tamper":
                driver = run_exchange(seed, tamper=True, stats=stats)
            elif mode == "clean":
                driver = run_exchange(seed, tamper=False, stats=stats, clean=True)
            elif mode == "clean_tamper":
                driver = run_exchange(seed, tamper=True, stats=stats, clean=True)
            elif mode == "chaos":
                driver = run_chaos(seed, stats)
            else:
                raise SystemExit("mode")
            if driver is not None:
                steps += driver.steps
                sequences += 1
        except Mismatch as exc:
            failures.append((seed, str(exc)))
        except Exception:  # noqa: BLE001
            failures.append((seed, traceback.format_exc()))
    elapsed = time.perf_counter() - started
    print(f"mode={mode} seeds={first}..{first + count - 1} sequences={sequences} steps={steps} failures={len(failures)} in {elapsed:.1f}s")
    for seed, text in failures[:3]:
        print(f"--- seed {seed}\n{text[:2500]}")
    if os.environ.get("FUZZ_STATS"):
        for key in sorted(stats):
            print(f"  {key}: {stats[key]}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
