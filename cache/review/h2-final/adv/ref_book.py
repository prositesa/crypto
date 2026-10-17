"""Independent reference order book for the T4 adversary review.

Written from the PLAN text only (PHASE3-PLAN.md T4 rules 1-6, decision D2), not from order_book.py.
Plain dicts, plain loops, O(n) best price by max()/min(), exact Fractions in the measures.
Outcomes are plain strings so that the comparison does not depend on the module under test.
"""

from decimal import Decimal
from fractions import Fraction

BUFFERING_STATES = ("EMPTY", "BUFFERING", "STALE_SNAPSHOT")
USABLE_STATES = ("SEEDED", "SYNCED")

COUNTER_NAMES = (
    "events_buffered",
    "events_applied",
    "events_ignored_old",
    "events_dropped_old",
    "events_not_synced",
    "gaps",
    "crossed",
    "thin",
    "invalid_events",
    "buffer_overflows",
    "snapshots_loaded",
    "stale_snapshots",
    "refused_calls",
    "desyncs",
    "resets",
    "resync_limited",
    "unknown_level_removals",
    "levels_beyond_frontier",
)


def covers(event, snapshot_id):
    """The join rule: U <= L <= u, or pu == L (decision D2)."""
    return (event.first_id <= snapshot_id <= event.last_id) or event.prev_id == snapshot_id


def frontier_of(levels, limit):
    """Worst snapshot price when the side may be cut off, else None (known entirely)."""
    if not levels:
        return None
    if limit is not None and len(levels) < limit:
        return None
    return levels[-1][0]


class RefBook:
    """The reference. Every method returns the outcome as a string."""

    def __init__(self, symbol, max_buffer, min_levels):
        self.symbol = symbol
        self.max_buffer = max_buffer
        self.min_levels = min_levels
        self.state = "EMPTY"
        self.buf = []
        self.bids = {}
        self.asks = {}
        self.bid_frontier = None
        self.ask_frontier = None
        self.last = None
        self.c = dict.fromkeys(COUNTER_NAMES, 0)

    # --- helpers ---------------------------------------------------------------------------
    def _desync(self):
        self.state = "DESYNC"
        self.buf = []
        self.c["desyncs"] += 1

    def _integrity(self):
        if len(self.bids) < self.min_levels or len(self.asks) < self.min_levels:
            return "THIN"
        if max(self.bids) >= min(self.asks):
            return "CROSSED"
        return None

    def _count(self, fault):
        self.c["thin" if fault == "THIN" else "crossed"] += 1

    def _set(self, side, price, qty):
        book = self.bids if side == "bid" else self.asks
        frontier = self.bid_frontier if side == "bid" else self.ask_frontier
        if frontier is not None:
            beyond = price < frontier if side == "bid" else price > frontier
            if beyond:
                self.c["levels_beyond_frontier"] += 1
                return
        if qty == 0:
            if price in book:
                del book[price]
            else:
                self.c["unknown_level_removals"] += 1
        else:
            book[price] = qty

    def _commit(self, e):
        for p, q in e.bids:
            self._set("bid", p, q)
        for p, q in e.asks:
            self._set("ask", p, q)
        self.last = e.last_id
        self.c["events_applied"] += 1
        fault = self._integrity()
        if fault is None:
            return "APPLIED"
        self._count(fault)
        self._desync()
        return fault

    def _chained(self, e):
        if e.symbol != self.symbol:
            self.c["invalid_events"] += 1
            self._desync()
            return "INVALID"
        if e.last_id <= self.last:
            self.c["events_ignored_old"] += 1
            return "IGNORED_OLD"
        if e.prev_id != self.last:
            self.c["gaps"] += 1
            self._desync()
            return "GAP"
        return self._commit(e)

    # --- public ----------------------------------------------------------------------------
    def reset(self):
        self.buf = []
        self.bids = {}
        self.asks = {}
        self.bid_frontier = None
        self.ask_frontier = None
        self.last = None
        self.state = "EMPTY"
        self.c["resets"] += 1

    def mark_resync_limited(self):
        self.buf = []
        self.bids = {}
        self.asks = {}
        self.bid_frontier = None
        self.ask_frontier = None
        self.last = None
        self.state = "RESYNC_LIMITED"
        self.c["resync_limited"] += 1

    def buffer(self, e):
        if self.state not in BUFFERING_STATES:
            self.c["refused_calls"] += 1
            return self.state
        if e.symbol != self.symbol:
            self.c["invalid_events"] += 1
            self._desync()
            return self.state
        if len(self.buf) >= self.max_buffer:
            self.c["buffer_overflows"] += 1
            self._desync()
            return self.state
        self.buf.append(e)
        self.c["events_buffered"] += 1
        if self.state == "EMPTY":
            self.state = "BUFFERING"
        return self.state

    def load_snapshot(self, s):
        if self.state not in BUFFERING_STATES:
            self.c["refused_calls"] += 1
            return "INVALID"
        snap_id = s.last_update_id
        kept = []
        for e in self.buf:
            if e.last_id >= snap_id:
                kept.append(e)
        self.c["events_dropped_old"] += len(self.buf) - len(kept)
        self.buf = kept
        if kept and not covers(kept[0], snap_id):
            self.c["stale_snapshots"] += 1
            self.state = "STALE_SNAPSHOT"
            return "NEEDS_NEW_SNAPSHOT"
        # install
        self.bids = {p: q for p, q in s.bids}
        self.asks = {p: q for p, q in s.asks}
        self.bid_frontier = frontier_of(s.bids, s.requested_limit)
        self.ask_frontier = frontier_of(s.asks, s.requested_limit)
        self.last = snap_id
        self.c["snapshots_loaded"] += 1
        fault = self._integrity()
        if fault is not None:
            self._count(fault)
            self._desync()
            return "INVALID"
        if not kept:
            self.state = "SEEDED"
            return "SEEDED"
        self.state = "SYNCED"
        pending = list(self.buf)
        self.buf = []
        outcome = self._commit(pending[0])
        for e in pending[1:]:
            if outcome not in ("APPLIED", "IGNORED_OLD"):
                break
            outcome = self._chained(e)
        if outcome in ("APPLIED", "IGNORED_OLD"):
            return "SYNCED"
        return "GAP" if outcome == "GAP" else "INVALID"

    def apply(self, e):
        if self.state == "SYNCED":
            return self._chained(e)
        if self.state == "SEEDED":
            if e.symbol != self.symbol:
                self.c["invalid_events"] += 1
                self._desync()
                return "INVALID"
            if e.last_id < self.last:
                self.c["events_ignored_old"] += 1
                return "IGNORED_OLD"
            if not covers(e, self.last):
                self.c["gaps"] += 1
                self._desync()
                return "GAP"
            outcome = self._commit(e)
            if outcome == "APPLIED":
                self.state = "SYNCED"
            return outcome
        self.c["events_not_synced"] += 1
        return "NOT_SYNCED"

    # --- reads -----------------------------------------------------------------------------
    def usable(self):
        return self.state in USABLE_STATES and bool(self.bids) and bool(self.asks)

    def top(self):
        if not self.usable():
            return None
        b = max(self.bids)
        a = min(self.asks)
        return (b, self.bids[b], a, self.asks[a], self.last)

    def levels(self, side, count):
        book = self.bids if side == "bid" else self.asks
        prices = sorted(book, reverse=(side == "bid"))
        if count is not None:
            prices = prices[:count]
        return [(p, book[p]) for p in prices]

    def view(self, count):
        """(bids, asks, bid_frontier, ask_frontier, complete_bid, complete_ask, bps_bid, bps_ask)"""
        if not self.usable():
            return None
        out = []
        fronts = []
        for side in ("bid", "ask"):
            book = self.bids if side == "bid" else self.asks
            listed = self.levels(side, count)
            out.append(listed)
            if count is not None and len(book) > count:
                front = listed[-1][0]
            else:
                front = self.bid_frontier if side == "bid" else self.ask_frontier
            fronts.append(front)
        bps = []
        for listed, front in zip(out, fronts, strict=True):
            if front is None:
                bps.append(None)
            else:
                touch = listed[0][0]
                bps.append(abs(Fraction(touch) - Fraction(front)) * 10000 / Fraction(touch))
        return (
            out[0],
            out[1],
            fronts[0],
            fronts[1],
            fronts[0] is None,
            fronts[1] is None,
            bps[0],
            bps[1],
        )


# --- exact measures on a view (Fractions) -----------------------------------------------------


def ref_depth_within(listed, frontier, side, bps):
    """(quantity, notional, complete) with exact arithmetic. ``listed`` is best first."""
    if not listed:
        return (Fraction(0), Fraction(0), frontier is None)
    touch = Fraction(listed[0][0])
    offset = touch * Fraction(bps) / 10000
    edge = touch - offset if side == "bid" else touch + offset
    qty = Fraction(0)
    notional = Fraction(0)
    for p, q in listed:
        fp = Fraction(p)
        if side == "bid" and fp < edge:
            break
        if side == "ask" and fp > edge:
            break
        qty += Fraction(q)
        notional += fp * Fraction(q)
    if frontier is None:
        complete = True
    elif side == "bid":
        complete = not (edge < Fraction(frontier))
    else:
        complete = not (edge > Fraction(frontier))
    return (qty, notional, complete)


def ref_walk(listed, frontier, notional):
    """(avg_price|None, filled_notional, filled_quantity, complete, censored), exact."""
    remaining = Fraction(notional)
    filled_n = Fraction(0)
    filled_q = Fraction(0)
    for p, q in listed:
        fp = Fraction(p)
        fq = Fraction(q)
        if fp * fq >= remaining:
            filled_q += remaining / fp
            filled_n += remaining
            remaining = Fraction(0)
            break
        filled_q += fq
        filled_n += fp * fq
        remaining -= fp * fq
    avg = filled_n / filled_q if filled_q > 0 else None
    complete = remaining == 0
    censored = (not complete) and frontier is not None
    return (avg, filled_n, filled_q, complete, censored)


def close(decimal_value, fraction_value, rel=Fraction(1, 10**25)):
    """A 40-digit Decimal result against the exact Fraction."""
    if decimal_value is None or fraction_value is None:
        return decimal_value is None and fraction_value is None
    exact = Fraction(decimal_value)
    if exact == fraction_value:
        return True
    scale = max(abs(fraction_value), Fraction(1, 10**30))
    return abs(exact - fraction_value) <= scale * rel


assert Decimal  # keep the import used for readers of the file
