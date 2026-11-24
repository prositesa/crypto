"""G13 rate buckets and G18 IP-weight lanes, with their state (task SI5, gate/weight.py).

Owner document: .cache/si-design/PLAN.md 4.5 G13 (buckets per (venue, pool) mirroring the venue's
    own counters; core at most 50% of each pool, risk-increasing at most 35%; the SBOX tier 20%
    for B1-B4 and the guard; B1-B4 never refused; CANCEL_UNKNOWN keyed by (venue, segment, symbol,
    client id); CANCEL_TERMINAL; 3 cancels per client id a minute; more than 20 GUARD.RATE
    refusals of core on one venue within 60 s is rollback trigger S1), 4.5 G18 (the lanes GUARD,
    BACKSTOP, CORE_REDUCE and CORE; fapi and dapi one pool; the after-429 hold; 418 and Bybit 403
    alarms; BACKSTOP's frozen 120 a minute, beyond which sbox is SBOX_UNSTABLE), 6.D G13 and G18
    (Kraken: the derivatives pool 500 per 10 s, the history pool 100 per 10 min, the 600 s hold
    after a Cloudflare 429, 1015 or 403), QR2-10 and PC2-01.

The arithmetic of G18 is SI1's ``trader_safebox.guard.rules.weight_check``; this module keeps the
sliding sums, the last weight header and the after-429 hold that feed it. Every check is a pure
look (``check_*``); the caller charges (``charge``) only once every check of a request passed, so
a request refused anywhere costs nothing. gate.write takes G13 as one ``RateBook.reserve``: the
cancels-per-id cap and every bucket are checked and held under one lock, so two racing writes
can never both pass a check the first one's charge would fail (H1-D2). A held reservation is kept
outside the windowed entries (a held sum per bucket and a held count per cancelled id), so no
window prunes it however long its request waits (the 2,000 ms clock hold outlives the 1 s and 2 s
buckets); it becomes one entry at the send time when the request leaves (``commit``) and is
dropped when it never does (``release``), so the accounting equals one ``charge`` at the send.
gate.write and gate.read take G18 the same way, as one ``WeightBook.reserve``: the lane decision
and the hold are made under the WeightBook lock, the held weight is counted in every lane sum
(outside the windows, per lane) until ``commit`` moves it to the send time or ``release`` drops
it, so racing requests can never both pass the last share of a lane. The used weight is still
max(sbox's sliding sum of what it sent, the last fresh used-weight header); the held weight is
added after that max, since no header counts a request that has not left (``_used_weight``).
The after-429 hold is read exactly as before. OKX's order rows count
per (row, instId), as its DOC states (``g13_pool``); a request without its instId has no
bucket. Bucket values not pinned yet (the Bybit and OKX setting endpoints) are absent on purpose:
core is refused GUARD.RATE there until their DOC values are pinned (fail closed; SI5 verification
debt, settings only).
"""

import threading
from collections import deque
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from fractions import Fraction
from types import MappingProxyType
from typing import Final

from trader_safebox.codes import GuardCode
from trader_safebox.guard.rules import (
    BACKSTOP_LANE_MAX,
    GUARD_LANE_MAX,
    WEIGHT_POOLS,
    WINDOW_MS,
    Lane,
    WeightUse,
    weight_check,
)
from trader_safebox.wire import Venue

CORE_SHARE: Final = Fraction(1, 2)
CORE_RISK_INCREASING_SHARE: Final = Fraction(35, 100)
SBOX_SHARE: Final = Fraction(1, 5)
"""G13: core 50% (risk-increasing 35%, the last 15% risk-reducing only); the SBOX tier 20%."""
POOL_WINDOW_MS: Final[Mapping[Venue, int]] = MappingProxyType(
    {Venue.BINANCE: WINDOW_MS, Venue.BYBIT: 5_000}
)
"""G18: Binance fapi + dapi 2,400 a minute; Bybit 600 per 5 s (rules.WEIGHT_POOLS)."""
AFTER_429_PAD_MS: Final = 10_000
AFTER_429_DEFAULT_MS: Final = 60_000
KRAKEN_BLOCK_HOLD_MS: Final = 600_000
RATE_STORM_REFUSALS: Final = 20
CANCELS_PER_ID: Final = 3
USED_WEIGHT_HEADER: Final = "x-mbx-used-weight-1m"
RETRY_AFTER_HEADER: Final = "retry-after"
HTTP_TOO_MANY: Final = 429
HTTP_BANNED: Final = 418
HTTP_FORBIDDEN: Final = 403
_MS_PER_S: Final = 1_000
_MAX_HEADER_DIGITS: Final = 9


class Drawer(StrEnum):
    """Who draws on a G13 pool: core, the guard's own requests (SBOX tier) or B1-B4 (SBOX tier,
    never refused)."""

    CORE = "CORE"
    GUARD = "GUARD"
    BACKSTOP = "BACKSTOP"


class WeightEvent(StrEnum):
    """What a response or a charge means beyond the lanes; the caller records and mails it."""

    HOLD_429 = "HOLD_429"
    BANNED_418 = "BANNED_418"
    FORBIDDEN_403 = "FORBIDDEN_403"
    BACKSTOP_OVER = "BACKSTOP_OVER"
    RATE_STORM = "RATE_STORM"


@dataclass(frozen=True, slots=True)
class Bucket:
    limit: int
    window_ms: int


_BINANCE_ORDERS: Final = ("BINANCE_ORDERS", (Bucket(300, 10_000), Bucket(1_200, 60_000)))
_KRAKEN_DERIVATIVES: Final = ("KRAKEN_DERIVATIVES", (Bucket(500, 10_000),))
KRAKEN_HISTORY: Final = ("KRAKEN_HISTORY", (Bucket(100, 600_000),))
"""6.D G13: the separate Kraken history pool (signed history reads, gate.read)."""


def _bybit(row: str) -> tuple[str, tuple[Bucket, ...]]:
    return (row, (Bucket(10, 1_000),))


G13_BUCKETS: Final[Mapping[str, tuple[str, tuple[Bucket, ...]]]] = MappingProxyType(
    {
        # Binance ORDERS: placements only; cancels and the settings are IP weight (G18).
        "BN-UM-ORDER-NEW": _BINANCE_ORDERS,
        "BN-UM-ORDER-AMEND": _BINANCE_ORDERS,
        "BN-UM-ALGO-NEW": _BINANCE_ORDERS,
        "BN-CM-ORDER-NEW": _BINANCE_ORDERS,
        "BN-CM-ORDER-AMEND": _BINANCE_ORDERS,
        "BN-CM-ALGO-NEW": _BINANCE_ORDERS,
        # Bybit per endpoint: create, amend, cancel; 10/s each per UID.
        "BY-ORDER-CREATE": _bybit("BY-ORDER-CREATE"),
        "BY-ORDER-AMEND": _bybit("BY-ORDER-AMEND"),
        "BY-ORDER-CANCEL": _bybit("BY-ORDER-CANCEL"),
        # Kraken: the documented derivatives pool of 500 cost per 10 s.
        "KR-W1": _KRAKEN_DERIVATIVES,
        "KR-W2": _KRAKEN_DERIVATIVES,
        "KR-W3": _KRAKEN_DERIVATIVES,
        "KR-W4": _KRAKEN_DERIVATIVES,
        "KR-W5": _KRAKEN_DERIVATIVES,
    }
)
OKX_DOC: Final = (
    "okx-docs-v5-en.txt sha256 bb863fc767303c52d6029a004b8b6ed9cbb8c82f3f1598d86e466f2456aaffbe"
)
"""Where the OKX values come from (.cache/mv-design/okx-v5): Place order :10715, Cancel order
:11318 and Amend order :11520, 60 requests per 2 s; Place algo order :16531 and Cancel algo order
:16895, 20 per 2 s; each "User ID + Instrument ID" (except Options)."""
OKX_BUCKETS: Final[Mapping[str, tuple[Bucket, ...]]] = MappingProxyType(
    {
        "OK-ORDER": (Bucket(60, 2_000),),
        "OK-AMEND": (Bucket(60, 2_000),),
        "OK-CANCEL": (Bucket(60, 2_000),),
        "OK-ALGO": (Bucket(20, 2_000),),
        "OK-CANCEL-ALGOS": (Bucket(20, 2_000),),
    }
)
OKX_INSTRUMENT_PARAM: Final = "instId"
G13_IP_ONLY: Final = frozenset(
    {
        "BN-UM-ORDER-CANCEL", "BN-UM-ALGO-CANCEL", "BN-UM-LEVERAGE", "BN-UM-MARGIN-TYPE",
        "BN-UM-LISTEN-KEY-NEW", "BN-UM-LISTEN-KEY-KEEP",
        "BN-CM-ORDER-CANCEL", "BN-CM-ALGO-CANCEL", "BN-CM-LEVERAGE", "BN-CM-MARGIN-TYPE",
        "BN-CM-LISTEN-KEY-NEW", "BN-CM-LISTEN-KEY-KEEP",
    }
)  # fmt: skip
"""Binance rows outside the ORDERS pool: costed by G18 alone (G13: "cancels and reads are IP
weight")."""
CANCEL_TERMINAL_STATES: Final = frozenset(
    {"FILLED", "CANCELED", "EXPIRED", "EXPIRED_IN_MATCH", "REJECTED"}
)
ALGO_TERMINAL_STATES: Final = frozenset({"CANCELED", "EXPIRED", "REJECTED", "FINISHED"})


def g13_pool(row_id: str, params: Mapping[str, str]) -> tuple[str, tuple[Bucket, ...]] | None:
    """The G13 pool of one request: OKX per (row, instId), every other row by its row id."""
    okx = OKX_BUCKETS.get(row_id)
    if okx is None:
        return G13_BUCKETS.get(row_id)
    instrument = params.get(OKX_INSTRUMENT_PARAM)
    if not instrument:
        return None
    return (f"{row_id}|{instrument}", okx)


def _window_sum(entries: deque[tuple[int, int]], now_ms: int, window_ms: int) -> int:
    """Prune and sum one deque that is only ever summed over ``window_ms``."""
    while entries and entries[0][0] <= now_ms - window_ms:
        entries.popleft()
    return sum(cost for _, cost in entries)


def _sum_within(entries: deque[tuple[int, int]], now_ms: int, window_ms: int) -> int:
    """Sum the last ``window_ms`` without removing anything (a lane is summed over two windows)."""
    return sum(cost for at_ms, cost in entries if at_ms > now_ms - window_ms)


def _prune(entries: deque[tuple[int, int]], now_ms: int) -> None:
    """Drop what no lane window can see any more (WINDOW_MS is every lane's longest window)."""
    while entries and entries[0][0] <= now_ms - WINDOW_MS:
        entries.popleft()


def _retry_after(entries: deque[tuple[int, int]], now_ms: int, window_ms: int) -> int:
    return max(1, entries[0][0] + window_ms - now_ms) if entries else window_ms


# ---------------------------------------------------------------------------------------------
# G18
# ---------------------------------------------------------------------------------------------


def _used_weight(sent: int, header: int | None, held: int) -> int:
    """G18's used weight (4.5): max(sbox's sliding sum of what it sent, the last fresh used-weight
    header), plus what is held. A held request has not left yet, so no header can count it: it is
    added after the max, never folded into it (inside the max, a header above sbox's own sum would
    hide every hold, and racing requests could again both pass the last share of a lane)."""
    return (sent if header is None else max(sent, header)) + held


class _Pool:
    __slots__ = ("header", "held", "hold_until_ms", "lanes")

    def __init__(self) -> None:
        self.lanes: dict[Lane, deque[tuple[int, int]]] = {lane: deque() for lane in Lane}
        self.held: dict[Lane, int] = {}
        """The weight reserved and not yet sent or released, per lane (never pruned)."""
        self.header: tuple[int, int] | None = None
        self.hold_until_ms: int | None = None


class WeightReservation:
    """The G18 weight one request holds from its decision until it is sent or not (H1-D2's
    G18 sibling).

    Held under the WeightBook lock, outside every window; ``WeightBook.commit`` turns it into the
    lane entry of a charge at the send time, ``WeightBook.release`` drops it (zero bytes left).
    Settled once: a later commit or release is a no-op."""

    __slots__ = ("cost", "lane", "settled", "venue")

    def __init__(self, venue: Venue, lane: Lane, cost: int) -> None:
        self.venue = venue
        self.lane = lane
        self.cost = cost
        self.settled = False


class WeightBook:
    """G18 per venue IP pool (Binance fapi and dapi are one pool: keyed by the venue)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._pools = {venue: _Pool() for venue in Venue}

    def _use(self, venue: Venue, now_ms: int) -> WeightUse:
        """The lane sums the decisions read (the caller holds the lock); a held reservation
        counts on top of the used weight, so a racer sees what an admitted request will send."""
        pool = self._pools[venue]
        window = POOL_WINDOW_MS.get(venue, WINDOW_MS)
        for entries in pool.lanes.values():
            _prune(entries, now_ms)
        sent = sum(_sum_within(entries, now_ms, window) for entries in pool.lanes.values())
        header = pool.header
        fresh = None if header is None or now_ms - header[1] >= WINDOW_MS else header[0]
        total = _used_weight(sent, fresh, sum(pool.held.values()))
        reduce = _sum_within(pool.lanes[Lane.CORE_REDUCE], now_ms, WINDOW_MS)
        reduce += pool.held.get(Lane.CORE_REDUCE, 0)
        return WeightUse(used=total, core_reduce_used=reduce, hold_until_ms=pool.hold_until_ms)

    def check(
        self, venue: Venue, lane: Lane, cost: int, *, now_ms: int, open_entry_cancel: bool
    ) -> tuple[GuardCode | None, int | None]:
        """G18 for one request: GUARD.WEIGHT with retry_after_ms, or (None, None)."""
        with self._lock:
            return self._decide(
                venue, lane, cost, now_ms=now_ms, open_entry_cancel=open_entry_cancel
            )

    def reserve(
        self,
        venue: Venue,
        lane: Lane,
        cost: int,
        *,
        now_ms: int,
        open_entry_cancel: bool,
        refusable: bool = True,
    ) -> WeightReservation | tuple[GuardCode, int | None]:
        """G18 checked and held as one decision; GUARD.WEIGHT with retry_after_ms holds nothing.

        ``refusable`` False: a request G18 costs and never refuses (core's reduce-only
        placements and risk-reducing amends) is held without a check. A racing request sees what
        an admitted one holds, so no lane share can be exceeded by concurrent requests (si-design
        4.5 G18, ATK-05: independent of the sender's concurrency)."""
        with self._lock:
            if refusable:
                code, retry = self._decide(
                    venue, lane, cost, now_ms=now_ms, open_entry_cancel=open_entry_cancel
                )
                if code is not None:
                    return code, retry
            reservation = WeightReservation(venue, lane, cost)
            self._hold(reservation, 1)
        return reservation

    def _hold(self, reservation: WeightReservation, sign: int) -> None:
        """Add (1) or drop (-1) a reservation's held weight; the caller holds the lock."""
        held = self._pools[reservation.venue].held
        amount = held.get(reservation.lane, 0) + sign * reservation.cost
        if amount:
            held[reservation.lane] = amount
        else:
            held.pop(reservation.lane, None)

    def commit(self, reservation: WeightReservation, *, now_ms: int) -> tuple[WeightEvent, ...]:
        """The request leaves now: its held weight counts from ``now_ms`` (as ``charge``)."""
        with self._lock:
            if reservation.settled:
                return ()
            reservation.settled = True
            self._hold(reservation, -1)
            return self._append(reservation.venue, reservation.lane, reservation.cost, now_ms)

    def release(self, reservation: WeightReservation) -> None:
        """The request was never sent (zero bytes): it costs nothing, as if never checked."""
        with self._lock:
            if reservation.settled:
                return
            reservation.settled = True
            self._hold(reservation, -1)

    def _decide(
        self, venue: Venue, lane: Lane, cost: int, *, now_ms: int, open_entry_cancel: bool
    ) -> tuple[GuardCode | None, int | None]:
        """G18's decision for one request; the caller holds the lock."""
        use = self._use(venue, now_ms)
        hold = use.hold_until_ms
        if (
            venue not in WEIGHT_POOLS
            and lane is Lane.CORE
            and hold is not None
            and now_ms < hold
            and not open_entry_cancel
        ):
            # Kraken and OKX carry no IP pool here; the after-429 rule refuses their CORE lane
            # only (6.D G18), never core's cancels or its reduce-only placements.
            return GuardCode.WEIGHT, hold - now_ms
        return weight_check(
            venue=venue,
            lane=lane,
            cost=cost,
            use=use,
            now_ms=now_ms,
            open_entry_cancel=open_entry_cancel,
        )

    def charge(
        self, venue: Venue, lane: Lane, cost: int, *, now_ms: int
    ) -> tuple[WeightEvent, ...]:
        """Count a request that leaves; BACKSTOP beyond its frozen cap is SBOX_UNSTABLE."""
        with self._lock:
            return self._append(venue, lane, cost, now_ms)

    def _append(self, venue: Venue, lane: Lane, cost: int, now_ms: int) -> tuple[WeightEvent, ...]:
        """One sent request's lane entry; the caller holds the lock."""
        entries = self._pools[venue].lanes[lane]
        entries.append((now_ms, cost))
        _prune(entries, now_ms)
        if (
            lane is Lane.BACKSTOP
            and venue is Venue.BINANCE
            and _sum_within(entries, now_ms, WINDOW_MS) > BACKSTOP_LANE_MAX
        ):
            return (WeightEvent.BACKSTOP_OVER,)
        return ()

    def guard_room(self, venue: Venue, *, now_ms: int) -> int:
        """What the GUARD lane may still draw this minute on Binance (at most 240)."""
        with self._lock:
            pool = self._pools[venue]
            entries = pool.lanes[Lane.GUARD]
            _prune(entries, now_ms)
            used = _sum_within(entries, now_ms, WINDOW_MS) + pool.held.get(Lane.GUARD, 0)
        return max(0, GUARD_LANE_MAX - used)

    def hold_ms(self, venue: Venue, *, now_ms: int) -> int:
        """What is left of ``venue``'s after-429 hold (0 when there is none).

        During a hold the GUARD lane keeps only the guard's positionRisk and openAlgoOrders reads
        of held symbols (G18); sbox's other own requests on that pool wait for its end.
        """
        with self._lock:
            hold = self._pools[venue].hold_until_ms
        return 0 if hold is None else max(0, hold - now_ms)

    def note_response(
        self, venue: Venue, *, status: int, headers: Mapping[str, str], now_ms: int
    ) -> tuple[WeightEvent, ...]:
        """The used-weight header and the 429 / 418 / 403 handling of G18 (6.D for Kraken)."""
        lowered = {name.lower(): value for name, value in headers.items()}
        events: list[WeightEvent] = []
        with self._lock:
            pool = self._pools[venue]
            used = _header_int(lowered.get(USED_WEIGHT_HEADER))
            if venue is Venue.BINANCE and used is not None:
                pool.header = (used, now_ms)
            blocked = status in {HTTP_TOO_MANY, HTTP_BANNED} or (
                status == HTTP_FORBIDDEN and venue in {Venue.BYBIT, Venue.KRAKEN}
            )
            if blocked:
                retry = _header_int(lowered.get(RETRY_AFTER_HEADER))
                hold = (
                    AFTER_429_DEFAULT_MS if retry is None else retry * _MS_PER_S + AFTER_429_PAD_MS
                )
                if venue is Venue.KRAKEN:
                    hold = max(KRAKEN_BLOCK_HOLD_MS, hold)
                pool.hold_until_ms = max(pool.hold_until_ms or 0, now_ms + hold)
                events.append(WeightEvent.HOLD_429)
            if status == HTTP_BANNED:
                events.append(WeightEvent.BANNED_418)
            if status == HTTP_FORBIDDEN and venue in {Venue.BYBIT, Venue.KRAKEN}:
                events.append(WeightEvent.FORBIDDEN_403)
        return tuple(events)


def _header_int(value: str | None) -> int | None:
    if value is None or not value.isascii() or not value.isdigit():
        return None
    if len(value) > _MAX_HEADER_DIGITS:
        return None
    return int(value)


# ---------------------------------------------------------------------------------------------
# G13
# ---------------------------------------------------------------------------------------------


class Reservation:
    """The G13 share one gate.write holds from its check until it is sent or not (H1-D2).

    Held at the check under the RateBook lock, outside every window; ``RateBook.commit`` turns it
    into the entries of a charge at the send time, ``RateBook.release`` drops it (zero bytes
    left). Settled once: a later commit or release is a no-op."""

    __slots__ = ("cancel_of", "cost", "draws", "settled")

    def __init__(
        self,
        draws: tuple[tuple[str, int, Drawer], ...],
        cost: int,
        cancel_of: tuple[Venue, str] | None,
    ) -> None:
        self.draws = draws
        self.cost = cost
        self.cancel_of = cancel_of
        self.settled = False


class RateBook:
    """G13 buckets per (venue, pool), core's tiers, the cancels per id and the rate storm."""

    def __init__(self) -> None:
        # Reentrant: ``reserve`` runs ``check`` and ``check_cancel_rate`` (which a subclass may
        # override) inside the one decision it holds the lock for.
        self._lock = threading.RLock()
        self._draws: dict[tuple[str, int, Drawer], deque[tuple[int, int]]] = {}
        self._cancels: dict[tuple[Venue, str], deque[tuple[int, int]]] = {}
        self._held: dict[tuple[str, int, Drawer], int] = {}
        """The cost reserved and not yet sent or released, per bucket (never pruned by a window)."""
        self._held_cancels: dict[tuple[Venue, str], int] = {}
        """The cancels reserved and not yet sent or released, per (venue, client id)."""
        self._refusals: dict[Venue, deque[tuple[int, int]]] = {venue: deque() for venue in Venue}
        self._storm_at: dict[Venue, int] = {}

    def _entries(self, pool: str, bucket: int, drawer: Drawer) -> deque[tuple[int, int]]:
        return self._draws.setdefault((pool, bucket, drawer), deque())

    def check(
        self,
        row_id: str,
        cost: int,
        *,
        drawer: Drawer,
        risk_increasing: bool,
        now_ms: int,
        pool: tuple[str, tuple[Bucket, ...]] | None = None,
    ) -> tuple[GuardCode | None, int | None]:
        """G13 for one request: GUARD.RATE with retry_after_ms, or (None, None)."""
        if drawer is Drawer.BACKSTOP:
            return None, None
        chosen = pool if pool is not None else G13_BUCKETS.get(row_id)
        if chosen is None:
            if row_id in G13_IP_ONLY:
                return None, None
            return GuardCode.RATE, WINDOW_MS
        name, buckets = chosen
        if drawer is Drawer.CORE:
            share = CORE_RISK_INCREASING_SHARE if risk_increasing else CORE_SHARE
        else:
            share = SBOX_SHARE
        with self._lock:
            for index, bucket in enumerate(buckets):
                entries = self._entries(name, index, drawer)
                used = _window_sum(entries, now_ms, bucket.window_ms)
                used += self._held.get((name, index, drawer), 0)
                if used + cost > share * bucket.limit:
                    return GuardCode.RATE, _retry_after(entries, now_ms, bucket.window_ms)
        return None, None

    def check_cancel_rate(
        self, venue: Venue, client_id: str, *, now_ms: int
    ) -> tuple[GuardCode | None, int | None]:
        """At most 3 cancels per client id a minute (the held ones included)."""
        with self._lock:
            entries = self._cancels.setdefault((venue, client_id), deque())
            used = _window_sum(entries, now_ms, WINDOW_MS)
            used += self._held_cancels.get((venue, client_id), 0)
            if used + 1 > CANCELS_PER_ID:
                return GuardCode.RATE, _retry_after(entries, now_ms, WINDOW_MS)
        return None, None

    def charge(
        self,
        row_id: str,
        cost: int,
        *,
        drawer: Drawer,
        now_ms: int,
        cancel_of: tuple[Venue, str] | None = None,
        pool: tuple[str, tuple[Bucket, ...]] | None = None,
    ) -> None:
        """Count a request that leaves (B1-B4 included: never refused, always counted)."""
        chosen = pool if pool is not None else G13_BUCKETS.get(row_id)
        with self._lock:
            if chosen is not None:
                tier = Drawer.GUARD if drawer is Drawer.BACKSTOP else drawer
                for index in range(len(chosen[1])):
                    self._entries(chosen[0], index, tier).append((now_ms, cost))
            if cancel_of is not None:
                self._cancels.setdefault(cancel_of, deque()).append((now_ms, 1))

    def reserve(
        self,
        row_id: str,
        cost: int,
        *,
        drawer: Drawer,
        risk_increasing: bool,
        now_ms: int,
        pool: tuple[str, tuple[Bucket, ...]] | None = None,
        cancel_of: tuple[Venue, str] | None = None,
    ) -> Reservation | tuple[GuardCode, int | None]:
        """G13 checked and booked as one decision: the cancels of ``cancel_of`` (at most 3 a
        minute), then every bucket of the request; GUARD.RATE with retry_after_ms holds nothing.

        A racing request sees what an admitted one holds, so neither the per-id cap nor a
        bucket share can be exceeded by concurrent gate.write threads (si-design 4.5 G13)."""
        chosen = pool if pool is not None else G13_BUCKETS.get(row_id)
        tier = Drawer.GUARD if drawer is Drawer.BACKSTOP else drawer
        draws = (
            ()
            if chosen is None
            else tuple((chosen[0], index, tier) for index in range(len(chosen[1])))
        )
        with self._lock:
            if cancel_of is not None:
                code, retry = self.check_cancel_rate(cancel_of[0], cancel_of[1], now_ms=now_ms)
                if code is not None:
                    return code, retry
            code, retry = self.check(
                row_id,
                cost,
                drawer=drawer,
                risk_increasing=risk_increasing,
                now_ms=now_ms,
                pool=pool,
            )
            if code is not None:
                return code, retry
            reservation = Reservation(draws, cost, cancel_of)
            self._hold(reservation, 1)
        return reservation

    def _hold(self, reservation: Reservation, sign: int) -> None:
        """Add (1) or drop (-1) a reservation's held share; the caller holds the lock."""
        for draw in reservation.draws:
            held = self._held.get(draw, 0) + sign * reservation.cost
            if held:
                self._held[draw] = held
            else:
                self._held.pop(draw, None)
        if reservation.cancel_of is not None:
            count = self._held_cancels.get(reservation.cancel_of, 0) + sign
            if count:
                self._held_cancels[reservation.cancel_of] = count
            else:
                self._held_cancels.pop(reservation.cancel_of, None)

    def commit(self, reservation: Reservation, *, now_ms: int) -> None:
        """The request leaves now: its held share counts from ``now_ms`` (as ``charge``)."""
        with self._lock:
            if reservation.settled:
                return
            reservation.settled = True
            self._hold(reservation, -1)
            for name, index, tier in reservation.draws:
                self._entries(name, index, tier).append((now_ms, reservation.cost))
            if reservation.cancel_of is not None:
                self._cancels.setdefault(reservation.cancel_of, deque()).append((now_ms, 1))

    def release(self, reservation: Reservation) -> None:
        """The request was never sent (zero bytes): it costs nothing, as if never checked."""
        with self._lock:
            if reservation.settled:
                return
            reservation.settled = True
            self._hold(reservation, -1)

    def note_core_refusal(self, venue: Venue, *, now_ms: int) -> tuple[WeightEvent, ...]:
        """A GUARD.RATE refusal of core; more than 20 on one venue within 60 s is trigger S1."""
        with self._lock:
            entries = self._refusals[venue]
            entries.append((now_ms, 1))
            count = _window_sum(entries, now_ms, WINDOW_MS)
            last = self._storm_at.get(venue)
            if count > RATE_STORM_REFUSALS and (last is None or now_ms - last >= WINDOW_MS):
                self._storm_at[venue] = now_ms
                return (WeightEvent.RATE_STORM,)
        return ()


def cancel_terminal(state: str | None, *, algo: bool) -> bool:
    """True when sbox's own view shows the id's last state terminal (never TRIGGERING/TRIGGERED)."""
    if state is None:
        return False
    return state in (ALGO_TERMINAL_STATES if algo else CANCEL_TERMINAL_STATES)
