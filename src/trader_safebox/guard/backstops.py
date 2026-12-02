"""The backstops B1-B4, the per-position protection lock, the s_star table and attribution (SI6).

Owner document: .cache/si-design/PLAN.md section 4.5 ("Backstops", his switch default ON, Q6:
    B1 PROTECT_MISSING with triggers (a), (b) and (c) from sbox's own event view, ONE confirming
    signed read, no firing while a whole-position reduce-only close of sbox is in flight, the
    per-position protection lock (QR2-08), the stop price S*_pos (or the declared stop when no
    s_star row exists or S*_pos equals it, QR2-09), the mark-through and would-trigger close, the
    Binance closePosition form with the P5 C-22 fallback on -4137 or -4138 and the U8 uniqueness
    rule (one read, stand down or the quantity form, never the same form again); B2 FLATTEN at
    120 s, the band-edge IOC then a reduce-only MARKET from the second attempt (KRAKEN: an ioc on
    every attempt, re-priced from a fresh mark), never above the position quantity; B3
    FUNDING_GUARD's trim (accounting.b3_trim); B4 LIQ_BUFFER on two reads at least 10 s apart
    (cover.b4_breached and b4_stop), never margin or leverage; foreign positions never touched;
    "Attribution", QR2-07 and PC2-23), section 4.18 (sbox.db table s_star), section 6.D (the
    Kraken B1-B4 rows) and task SI6.
Filled in: task SI6 of the SAFE BOX plan.

The engine decides; the shell signs. Every ``Action`` is risk-reducing by construction: a
VALID_STOP (role gps) or a reduce-only order (gfl for closes, gfd for B3 trims) of one of OUR
positions, never above its quantity. Time is an input; the only I/O here is the s_star table.
"""

import sqlite3
import threading
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal
from enum import StrEnum
from fractions import Fraction
from pathlib import Path
from typing import Final, Protocol

from trader_safebox.guard.accounting import (
    HeldRisk,
    PoolTerms,
    TrimCandidate,
    TrimResult,
    b3_trim,
)
from trader_safebox.guard.cover import (
    GROWTH_GRACE_NS,
    Conditional,
    HeldPosition,
    b4_breached,
    b4_mark_through,
    b4_stop,
    cover,
    has_whole_cover,
    valid_stops,
)
from trader_safebox.guard.money import Side, at_or_tighter, exact_decimal
from trader_safebox.guard.rules import Role
from trader_safebox.wire import MarginMode, Venue

NS_PER_SECOND: Final = 1_000_000_000
B1_GRACE_NS: Final = GROWTH_GRACE_NS
"""10 s: equal to G14's window and the core's default verification window."""
B1_MARK_THROUGH_NS: Final = 15 * NS_PER_SECOND
VERIFY_DEADLINE_NS: Final = 5 * NS_PER_SECOND
"""Independent 5 s wait for an already in-flight safe-box placement or whole-position close."""
MAX_GAP_NS: Final = 2 * NS_PER_SECOND
"""gate.replace_stop's max_gap_ms: the lock ends with the placement UNKNOWN after it."""
B2_AFTER_NS: Final = 120 * NS_PER_SECOND
B2_EVERY_NS: Final = 5 * NS_PER_SECOND
B4_APART_NS: Final = 10 * NS_PER_SECOND
B4_LATCH_NS: Final = 60 * NS_PER_SECOND
"""How long a B4 action stays in flight without an answer (a later read then decides again)."""
BPS: Final = Decimal("0.0001")
B1_HOLDER: Final = "B1"
B4_HOLDER: Final = "B4"


class Backstop(StrEnum):
    B1 = "B1"
    B2 = "B2"
    B3 = "B3"
    B4 = "B4"


class Trigger(StrEnum):
    """What fired: B1's (a), (b), (c), listen-after-protect at start, or B2-B4."""

    B1_A = "B1_A"
    B1_B = "B1_B"
    B1_C = "B1_C"
    START = "START"
    REPLACE = "REPLACE"
    B2 = "B2"
    B3 = "B3"
    B4 = "B4"


class Attribution(StrEnum):
    """Who caused a firing (QR2-07, PC2-23); only S1 counts against the active release."""

    S1 = "S1"
    MARKET_BACKSTOP = "MARKET_BACKSTOP"
    GUARD_MODEL_DRIFT = "GUARD_MODEL_DRIFT"


class Form(StrEnum):
    """The order form of one action (the shell maps it to the venue's B1-B4 row)."""

    STOP_CLOSE_POSITION = "STOP_CLOSE_POSITION"
    """Binance algo STOP_MARKET closePosition=true, MARK_PRICE, priceProtect false."""
    STOP_QUANTITY = "STOP_QUANTITY"
    """A reduce-only quantity VALID_STOP (the Binance C-22 fallback, Bybit (a), the OKX algo, the
    Kraken stp)."""
    CLOSE_IOC = "CLOSE_IOC"
    """A band-edge reduce-only IOC (Kraken: the 6.D ioc collar)."""
    CLOSE_MARKET = "CLOSE_MARKET"
    """A reduce-only MARKET (never on Kraken, whose mkt is a 1%-protected IOC)."""


class StopStatus(StrEnum):
    """A stop's terminal report on sbox's own stream or in a signed response."""

    CANCELED = "CANCELED"
    EXPIRED = "EXPIRED"
    REJECTED = "REJECTED"
    TRIGGERED_NOT_FILLED = "TRIGGERED_NOT_FILLED"


class Answer(StrEnum):
    """The venue's answer to a backstop placement."""

    ACKED = "ACKED"
    WOULD_TRIGGER = "WOULD_TRIGGER"
    """Binance -2021, the Bybit and OKX trigger-direction errors, Kraken per 6.D."""
    CLOSE_POSITION_REFUSED = "CLOSE_POSITION_REFUSED"
    """Binance -4137 or -4138: definitive, fall back to reduceOnly with the quantity."""
    UNIQUENESS = "UNIQUENESS"
    """The U8 error: another closePosition stop already holds the side."""
    FAILED = "FAILED"
    """Definitively not placed (a venue refusal, busy, rate, a connect failure): the form may be
    sent again after the next confirming read."""
    UNKNOWN = "UNKNOWN"
    """Indeterminate delivery: stays in flight until its deadline, then a read decides."""
    UNCONFIRMED = "UNCONFIRMED"
    """A reply without a placement proof: wait for verification before resending."""


class CoreStop(StrEnum):
    """What became of core's own VALID_STOP request within B1's 10 s (attribution of (a))."""

    NONE = "NONE"
    SENT = "SENT"
    VENUE_REJECTED = "VENUE_REJECTED"
    REFUSED_CATEGORICAL = "REFUSED_CATEGORICAL"


@dataclass(frozen=True, slots=True, kw_only=True)
class Action:
    """One risk-reducing order of a backstop, on one of our positions."""

    backstop: Backstop
    trigger: Trigger
    role: Role
    venue: Venue
    symbol: str
    closes: Side
    form: Form
    qty: Decimal | None
    """None only for STOP_CLOSE_POSITION (the whole position by the venue's flag)."""
    price: Decimal | None
    attribution: Attribution
    attempt: int = 1


@dataclass(frozen=True, slots=True, kw_only=True)
class ConfirmRead:
    """B1 asks for ONE signed read of the position and its open conditional orders."""

    venue: Venue
    symbol: str
    trigger: Trigger


Key = tuple[Venue, str]


# ---------------------------------------------------------------------------------------------
# The s_star table (sbox.db, 4.18) and the per-position protection lock (QR2-08)
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class StarProof:
    revision: int
    price: Decimal | None
    declared: Decimal | None


class StarProofConflictError(ValueError):
    """A later completed position proof precedes this proposed durable change."""


def _same_star_proof(expected: StarProof, current: StarProof) -> None:
    if expected != current:
        raise StarProofConflictError("a later position proof already committed")


class StarStore(Protocol):
    def get(self, venue: Venue, symbol: str) -> Decimal | None: ...

    def put(self, venue: Venue, symbol: str, price: Decimal) -> None: ...

    def drop(self, venue: Venue, symbol: str) -> None: ...

    def declare(self, venue: Venue, symbol: str, declared: Decimal) -> None: ...

    def declared(self, venue: Venue, symbol: str) -> Decimal | None: ...

    def known(self) -> tuple[Key, ...]: ...

    def proof(self, venue: Venue, symbol: str) -> StarProof: ...

    def refresh(self, venue: Venue, symbol: str) -> StarProof: ...

    def change(
        self,
        venue: Venue,
        symbol: str,
        expected: StarProof,
        *,
        price: Decimal | None,
        declared: Decimal | None,
    ) -> StarProof: ...


class MemoryStars:
    """An in-memory s_star table (tests and the emulated layout)."""

    def __init__(self, rows: Mapping[Key, Decimal] | None = None) -> None:
        self._rows: dict[Key, Decimal] = dict(rows or {})
        self._declared: dict[Key, Decimal] = {}
        self._revisions: dict[Key, int] = {}

    def get(self, venue: Venue, symbol: str) -> Decimal | None:
        return self._rows.get((venue, symbol))

    def put(self, venue: Venue, symbol: str, price: Decimal) -> None:
        previous = self.proof(venue, symbol)
        self.change(venue, symbol, previous, price=price, declared=previous.declared)

    def drop(self, venue: Venue, symbol: str) -> None:
        self.change(venue, symbol, self.proof(venue, symbol), price=None, declared=None)

    def declare(self, venue: Venue, symbol: str, declared: Decimal) -> None:
        previous = self.proof(venue, symbol)
        self.change(venue, symbol, previous, price=previous.price, declared=declared)

    def declared(self, venue: Venue, symbol: str) -> Decimal | None:
        return self._declared.get((venue, symbol))

    def known(self) -> tuple[Key, ...]:
        return tuple(sorted({*self._rows, *self._declared}))

    def proof(self, venue: Venue, symbol: str) -> StarProof:
        key = venue, symbol
        return StarProof(self._revisions.get(key, 0), self._rows.get(key), self._declared.get(key))

    def refresh(self, venue: Venue, symbol: str) -> StarProof:
        return self.proof(venue, symbol)

    def change(
        self,
        venue: Venue,
        symbol: str,
        expected: StarProof,
        *,
        price: Decimal | None,
        declared: Decimal | None,
    ) -> StarProof:
        if self.proof(venue, symbol) != expected:
            raise StarProofConflictError("position proof changed")
        key = venue, symbol
        if (price, declared) == (expected.price, expected.declared):
            return expected
        if price is None:
            self._rows.pop(key, None)
        else:
            self._rows[key] = price
        if declared is None:
            self._declared.pop(key, None)
        else:
            self._declared[key] = declared
        self._revisions[key] = expected.revision + 1
        return self.proof(venue, symbol)


_STAR_SCHEMA: Final = (
    "CREATE TABLE IF NOT EXISTS s_star (venue TEXT NOT NULL, symbol TEXT NOT NULL, "
    "price TEXT NOT NULL, PRIMARY KEY (venue, symbol))"
)
_OWN_SCHEMA: Final = (
    "CREATE TABLE IF NOT EXISTS own_position (venue TEXT NOT NULL, symbol TEXT NOT NULL, "
    "declared TEXT NOT NULL, PRIMARY KEY (venue, symbol))"
)
_STAR_REVISION_SCHEMA: Final = (
    "CREATE TABLE IF NOT EXISTS star_revision (venue TEXT NOT NULL, symbol TEXT NOT NULL, "
    "revision INTEGER NOT NULL, PRIMARY KEY (venue, symbol))"
)
"""Which open positions are OURS and their declared stop: a restart protects them (4.4 rule 5)
with the s_star row and counts them at the declared stop, never at a tighter S*_pos."""


class SqliteStars:
    """sbox.db table s_star (WAL, synchronous=FULL): S*_pos survives a restart (QR2-09)."""

    def __init__(self, path: Path) -> None:
        self._lock = threading.Lock()
        self._cache_lock = threading.Lock()
        self._db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute("PRAGMA synchronous=FULL")
        self._db.execute(_STAR_SCHEMA)
        self._db.execute(_OWN_SCHEMA)
        self._db.execute(_STAR_REVISION_SCHEMA)
        rows = self._db.execute(
            "SELECT venue,symbol FROM s_star UNION SELECT venue,symbol FROM own_position "
            "UNION SELECT venue,symbol FROM star_revision"
        ).fetchall()
        self._proofs = {
            (Venue(str(v)), str(s)): self._read_proof(Venue(str(v)), str(s)) for v, s in rows
        }

    def close(self) -> None:
        with self._lock:
            self._db.close()

    def get(self, venue: Venue, symbol: str) -> Decimal | None:
        return self.proof(venue, symbol).price

    def put(self, venue: Venue, symbol: str, price: Decimal) -> None:
        previous = self.proof(venue, symbol)
        self.change(venue, symbol, previous, price=price, declared=previous.declared)

    def drop(self, venue: Venue, symbol: str) -> None:
        self.change(venue, symbol, self.proof(venue, symbol), price=None, declared=None)

    def declare(self, venue: Venue, symbol: str, declared: Decimal) -> None:
        previous = self.proof(venue, symbol)
        self.change(venue, symbol, previous, price=previous.price, declared=declared)

    def declared(self, venue: Venue, symbol: str) -> Decimal | None:
        return self.proof(venue, symbol).declared

    def known(self) -> tuple[Key, ...]:
        with self._cache_lock:
            return tuple(
                sorted(
                    key
                    for key, proof in self._proofs.items()
                    if proof.price is not None or proof.declared is not None
                )
            )

    def proof(self, venue: Venue, symbol: str) -> StarProof:
        with self._cache_lock:
            return self._proofs.get((venue, symbol), StarProof(0, None, None))

    def refresh(self, venue: Venue, symbol: str) -> StarProof:
        with self._lock:
            proof = self._read_proof(venue, symbol)
            with self._cache_lock:
                self._proofs[venue, symbol] = proof
            return proof

    def _read_proof(self, venue: Venue, symbol: str) -> StarProof:
        revision, price, declared = self._db.execute(
            "SELECT (SELECT revision FROM star_revision WHERE venue=?1 AND symbol=?2), "
            "(SELECT price FROM s_star WHERE venue=?1 AND symbol=?2), "
            "(SELECT declared FROM own_position WHERE venue=?1 AND symbol=?2)",
            (venue.value, symbol),
        ).fetchone()
        return StarProof(
            0 if revision is None else int(revision),
            None if price is None else Decimal(str(price)),
            None if declared is None else Decimal(str(declared)),
        )

    def change(
        self,
        venue: Venue,
        symbol: str,
        expected: StarProof,
        *,
        price: Decimal | None,
        declared: Decimal | None,
    ) -> StarProof:
        if (price, declared) == (expected.price, expected.declared):
            current = self.refresh(venue, symbol)
            _same_star_proof(expected, current)
            return current
        with self._lock:
            try:
                self._db.execute("BEGIN IMMEDIATE")
                current = self._read_proof(venue, symbol)
                if current != expected:
                    with self._cache_lock:
                        self._proofs[venue, symbol] = current
                _same_star_proof(expected, current)
                for delete_sql, insert_sql, value in (
                    (
                        "DELETE FROM s_star WHERE venue=? AND symbol=?",
                        "INSERT INTO s_star (venue,symbol,price) VALUES (?,?,?)",
                        price,
                    ),
                    (
                        "DELETE FROM own_position WHERE venue=? AND symbol=?",
                        "INSERT INTO own_position (venue,symbol,declared) VALUES (?,?,?)",
                        declared,
                    ),
                ):
                    self._db.execute(delete_sql, (venue.value, symbol))
                    if value is not None:
                        self._db.execute(insert_sql, (venue.value, symbol, str(value)))
                updated = StarProof(current.revision + 1, price, declared)
                self._db.execute(
                    "INSERT INTO star_revision (venue,symbol,revision) VALUES (?,?,?) "
                    "ON CONFLICT (venue,symbol) DO UPDATE SET revision=excluded.revision",
                    (venue.value, symbol, updated.revision),
                )
                self._db.execute("COMMIT")
            except BaseException:
                if self._db.in_transaction:
                    self._db.execute("ROLLBACK")
                raise
            with self._cache_lock:
                self._proofs[venue, symbol] = updated
            return updated


@dataclass(slots=True)
class _Lock:
    holder: str
    """"replace:<cancel_client_id>", "B1" or "B4"."""
    until_ns: int


class ProtectionLocks:
    """One lock per (venue, symbol) shared by gate.replace_stop, B1 and B4 (thread safe)."""

    def __init__(self) -> None:
        self._mutex = threading.Lock()
        self._held: dict[Key, _Lock] = {}

    def acquire(self, key: Key, holder: str, now_ns: int, *, hold_ns: int = MAX_GAP_NS) -> bool:
        with self._mutex:
            held = self._held.get(key)
            if held is not None and held.until_ns > now_ns and held.holder != holder:
                return False
            self._held[key] = _Lock(holder=holder, until_ns=now_ns + hold_ns)
            return True

    def release(self, key: Key, holder: str) -> None:
        with self._mutex:
            held = self._held.get(key)
            if held is not None and held.holder == holder:
                del self._held[key]

    def holder(self, key: Key, now_ns: int) -> str | None:
        with self._mutex:
            held = self._held.get(key)
            return None if held is None or held.until_ns <= now_ns else held.holder


def replace_holder(cancel_client_id: str) -> str:
    return "replace:" + cancel_client_id


# ---------------------------------------------------------------------------------------------
# B1 PROTECT_MISSING
# ---------------------------------------------------------------------------------------------


def same_exposure(original: HeldPosition, current: HeldPosition) -> bool:
    return (
        original.symbol == current.symbol
        and original.side is current.side
        and original.qty == current.qty
        and original.entry == current.entry
        and original.contract_size == current.contract_size
        and original.grew_at_ns == current.grew_at_ns
        and original.declared_stop == current.declared_stop
    )


@dataclass(frozen=True, slots=True)
class ProtectionReceipt:
    position: HeldPosition
    action: Action
    client_id: str
    answer: Answer
    until_ns: int


@dataclass(slots=True)
class Protected:
    """One position of ours under B1 and B4 (sbox's own event view)."""

    venue: Venue
    position: HeldPosition
    tick: Decimal
    signed_leverage: int | None = None
    signed_margin: MarginMode = MarginMode.ISOLATED
    venue_leverage: int | None = None
    venue_margin: MarginMode = MarginMode.ISOLATED
    close_until_ns: int | None = None
    pending: Trigger | None = None
    core_stop: CoreStop = CoreStop.NONE
    core_touched: set[str] = field(default_factory=set)
    """Stops core sent a request on (B1 (b) attribution)."""
    b1b_core: bool = False
    b1b_market: bool = False
    through_since_ns: int | None = None
    tried: set[Form] = field(default_factory=set)
    """Forms that may not be sent again until the position grows: the U8 uniqueness error and
    -4137/-4138 for closePosition. A FAILED placement is not here (it is sent again)."""
    placing_until_ns: int | None = None
    """A B1 stop placement in flight (or just ACKED and not yet in a read): no second one."""
    b4_first_ns: int | None = None
    b4_until_ns: int | None = None
    """A B4 action in flight until its answer (or B4_LATCH_NS)."""
    adds_blocked: bool = False
    receipt: ProtectionReceipt | None = None
    exposure_revision: int = 0

    @property
    def key(self) -> Key:
        return (self.venue, self.position.symbol)

    def observe(self, position: HeldPosition) -> None:
        if not same_exposure(self.position, position):
            self.exposure_revision += 1
            self.receipt = None
        self.position = position

    def dispatched(
        self, original: HeldPosition, action: Action, answer: Answer, client_id: str | None
    ) -> None:
        if client_id is None or not same_exposure(original, self.position):
            return
        if action.role is Role.GFL and answer is Answer.ACKED:
            until = self.close_until_ns
        elif action.backstop is Backstop.B1 and action.role is Role.GPS and answer is Answer.ACKED:
            until = self.placing_until_ns
        else:
            return
        if until is not None:
            self.receipt = ProtectionReceipt(original, action, client_id, answer, until)

    def dispatched_cover(self, position: HeldPosition, star: Decimal, now: int) -> bool:
        receipt = self.receipt
        if (
            receipt is None
            or receipt.answer is not Answer.ACKED
            or now >= receipt.until_ns
            or not same_exposure(receipt.position, position)
        ):
            return False
        action = receipt.action
        if action.role is Role.GFL:
            return self.close_until_ns == receipt.until_ns and action.qty == position.qty
        if (
            self.placing_until_ns != receipt.until_ns
            or action.price is None
            or not at_or_tighter(position.side, Fraction(action.price), Fraction(star))
            or any(order.client_id == receipt.client_id for order in position.stops)
        ):
            return False
        if action.form is Form.STOP_CLOSE_POSITION:
            return True
        observed = cover(position, star)
        return observed is None or (
            action.qty is not None and observed + Fraction(action.qty) >= Fraction(position.qty)
        )


def _through(side: Side, mark: Decimal, price: Decimal) -> bool:
    """The mark at or through ``price`` on the loss side (a stop there would trigger at once)."""
    return mark <= price if side is Side.LONG else mark >= price


class ReplaceEnd(StrEnum):
    """How gate.replace_stop ended (G14 (6))."""

    NEW_ACKED = "NEW_ACKED"
    ADOPTED = "ADOPTED"
    """The new placement got the U8 uniqueness error: B1's stop holds the side and is adopted."""
    WOULD_TRIGGER = "WOULD_TRIGGER"
    """The new placement failed with -2021: the gfl close is sent."""
    UNKNOWN = "UNKNOWN"


class B1Engine:
    """B1's triggers, its one confirming read, its placement forms and the attribution."""

    def __init__(self, stars: StarStore, locks: ProtectionLocks, *, enabled: bool = True) -> None:
        self._stars = stars
        self._locks = locks
        self.enabled = enabled
        self._positions: dict[Key, Protected] = {}

    # --- the event view ------------------------------------------------------------------------

    def track(self, item: Protected, *, persist: bool = True) -> None:
        """An open position of OURS (foreign positions are never tracked, P5 N11). It is
        recorded with its declared stop beside the s_star table, so a restart knows the
        position is ours and where B1 protects it (listen after protect, QR2-09)."""
        if self._stars.declared(*item.key) is None:
            if not persist:
                raise StarProofConflictError("position declaration has not committed")
            self._stars.declare(*item.key, item.position.declared_stop)
        self._positions[item.key] = item

    def stars(self) -> StarStore:
        return self._stars

    @property
    def locks(self) -> ProtectionLocks:
        """The ONE per-position protection lock gate.replace_stop shares (QR2-08)."""
        return self._locks

    def tracked_keys(self) -> tuple[Key, ...]:
        return tuple(self._positions)

    def refresh(self, key: Key, position: HeldPosition) -> None:
        """A fresh read of the position (no growth): its terms, S*_pos kept."""
        item = self._positions.get(key)
        if item is not None:
            item.observe(replace(position, s_star=self.star(key)))

    def forget(self, key: Key, *, persist: bool = True) -> None:
        """The position is flat: its s_star row goes with it."""
        if persist:
            self._stars.drop(*key)
        elif self._stars.get(*key) is not None or self._stars.declared(*key) is not None:
            raise StarProofConflictError("flat position proof has not committed")
        self._positions.pop(key, None)

    def get(self, key: Key) -> Protected | None:
        return self._positions.get(key)

    def star(self, key: Key) -> Decimal:
        """S*_pos: the s_star row, else the declared stop (QR2-09)."""
        item = self._positions[key]
        row = self._stars.get(*key)
        return item.position.declared_stop if row is None else row

    def set_star(self, key: Key, price: Decimal, *, persist: bool = True) -> None:
        item = self._positions[key]
        if persist:
            self._stars.put(*key, price)
        elif self._stars.get(*key) != price:
            raise StarProofConflictError("stop proof has not committed")
        item.position = replace(item.position, s_star=price)

    def grew(self, key: Key, position: HeldPosition) -> None:
        """A fill that grew the position (its first fill, an ADD, a TWAP slice, a partial)."""
        item = self._positions[key]
        item.observe(replace(position, s_star=self.star(key)))
        item.core_stop = CoreStop.NONE
        item.tried.clear()

    def stops(self, key: Key, stops: tuple[Conditional, ...]) -> None:
        item = self._positions[key]
        item.position = replace(item.position, stops=stops)

    def core_stop(self, key: Key, outcome: CoreStop, client_id: str | None = None) -> None:
        """Core's own VALID_STOP request on the position (attribution of (a) and (b))."""
        item = self._positions[key]
        if outcome is not CoreStop.NONE:
            item.core_stop = outcome
        if client_id is not None:
            item.core_touched.add(client_id)

    def close_sent(self, key: Key, now_ns: int) -> None:
        """A whole-position reduce-only close signed by sbox is in flight."""
        self._positions[key].receipt = None
        self._positions[key].close_until_ns = now_ns + VERIFY_DEADLINE_NS

    def stop_event(
        self, key: Key, client_id: str, status: StopStatus, now_ns: int
    ) -> ConfirmRead | None:
        """Trigger (b): a stop giving cover reports CANCELED, EXPIRED, REJECTED or triggered but
        not filled while the position is open. Under a replace's lock the CANCELED of the
        replace's own cancel_client_id does not fire; every other report still does."""
        item = self._positions.get(key)
        if item is None or not self.enabled:
            return None
        gives_cover = any(order.client_id == client_id for order in valid_stops(item.position))
        if item.receipt is not None and item.receipt.client_id == client_id:
            item.receipt = None
            item.placing_until_ns = None
            gives_cover = True
        if not gives_cover:
            return None
        holder = self._locks.holder(key, now_ns)
        own = holder == replace_holder(client_id) and status is StopStatus.CANCELED
        item.position = replace(
            item.position,
            stops=tuple(order for order in item.position.stops if order.client_id != client_id),
        )
        if own:
            return None
        if status is StopStatus.TRIGGERED_NOT_FILLED:
            item.b1b_market = True
        elif client_id in item.core_touched:
            item.b1b_core = True
        else:
            item.b1b_market = True
        item.pending = Trigger.B1_B
        return ConfirmRead(venue=key[0], symbol=key[1], trigger=Trigger.B1_B)

    def mark(self, key: Key, mark: Decimal, now_ns: int) -> ConfirmRead | None:
        """Trigger (c): the guard's mark through S*_pos for 15 s with the position open."""
        item = self._positions.get(key)
        if item is None:
            return None
        item.position = replace(item.position, mark=mark)
        if not _through(item.position.side, mark, self.star(key)):
            item.through_since_ns = None
            return None
        if item.through_since_ns is None:
            item.through_since_ns = now_ns
        if not self.enabled or item.pending is not None or self._in_flight(item, now_ns):
            return None  # ONE confirming read at a time; a close of ours is already in flight
        if now_ns - item.through_since_ns >= B1_MARK_THROUGH_NS:
            item.pending = Trigger.B1_C
            return ConfirmRead(venue=key[0], symbol=key[1], trigger=Trigger.B1_C)
        return None

    def poll(self, now_ns: int) -> tuple[ConfirmRead, ...]:
        """Trigger (a): 10 s after the last growth the cover at or tighter than S*_pos is short."""
        reads: list[ConfirmRead] = []
        for key, item in self._positions.items():
            if not self.enabled or item.pending is not None:
                continue
            if now_ns - item.position.grew_at_ns < B1_GRACE_NS:
                continue
            if not self._covered(item, now_ns):
                item.pending = Trigger.B1_A
                reads.append(ConfirmRead(venue=key[0], symbol=key[1], trigger=Trigger.B1_A))
        return tuple(reads)

    def listen_after_protect(self, key: Key) -> ConfirmRead:
        """4.4 rule 5 at start: a position with no live cover is protected at once (at S*_pos
        from the s_star row, which survives the restart)."""
        self._positions[key].pending = Trigger.START
        return ConfirmRead(venue=key[0], symbol=key[1], trigger=Trigger.START)

    def replace_ended(self, key: Key, now_ns: int) -> ConfirmRead | None:
        """The replace's lock ended (new stop ACKED, the gfl close sent, or max_gap passed): B1
        re-runs its cover check at once with ONE read sent after the placement's answer."""
        item = self._positions.get(key)
        if item is None:
            return None
        del now_ns
        item.pending = item.pending or Trigger.REPLACE
        return ConfirmRead(venue=key[0], symbol=key[1], trigger=item.pending)

    def replace_finished(
        self,
        key: Key,
        *,
        cancel_client_id: str,
        end: ReplaceEnd,
        new_stop: Conditional | None,
        now_ns: int,
        persist_star: bool = True,
    ) -> tuple[Action | ConfirmRead, ...]:
        """The end of a replace that held the position's lock (QR2-08): S*_pos moves to the new
        stop when it was ACKED or adopted with whole cover, -2021 sends the gfl close, and B1
        re-runs its cover check with ONE read sent after the placement's answer."""
        self._locks.release(key, replace_holder(cancel_client_id))
        item = self._positions.get(key)
        if item is None:
            return ()
        if end is ReplaceEnd.WOULD_TRIGGER:
            if self._in_flight(item, now_ns):
                return ()
            return (self._close(item, Trigger.REPLACE, Attribution.MARKET_BACKSTOP, now_ns),)
        if end in {ReplaceEnd.NEW_ACKED, ReplaceEnd.ADOPTED} and new_stop is not None:
            gone = {new_stop.client_id}
            if end is ReplaceEnd.NEW_ACKED:
                gone.add(cancel_client_id)  # its cancel was sent: a late CANCELED never fires
            kept = tuple(o for o in item.position.stops if o.client_id not in gone)
            item.position = replace(item.position, stops=(*kept, new_stop))
            trigger = self.replacement_star(
                key, cancel_client_id=cancel_client_id, end=end, new_stop=new_stop
            )
            if trigger is not None:
                self.set_star(key, trigger, persist=persist_star)
        read = self.replace_ended(key, now_ns)
        return () if read is None else (read,)

    def replacement_star(
        self, key: Key, *, cancel_client_id: str, end: ReplaceEnd, new_stop: Conditional | None
    ) -> Decimal | None:
        """The pure price proof the shell can commit before applying a completed replacement."""
        item = self._positions.get(key)
        if (
            item is None
            or end not in {ReplaceEnd.NEW_ACKED, ReplaceEnd.ADOPTED}
            or new_stop is None
        ):
            return None
        gone = {new_stop.client_id}
        if end is ReplaceEnd.NEW_ACKED:
            gone.add(cancel_client_id)
        kept = tuple(order for order in item.position.stops if order.client_id not in gone)
        position = replace(item.position, stops=(*kept, new_stop))
        trigger = new_stop.trigger
        if trigger is None or trigger <= 0 or not has_whole_cover(position, trigger):
            return None
        return (
            trigger
            if at_or_tighter(position.side, Fraction(trigger), Fraction(position.declared_stop))
            else None
        )

    def _in_flight(self, item: Protected, now_ns: int) -> bool:
        return item.close_until_ns is not None and now_ns < item.close_until_ns

    def _covered(self, item: Protected, now_ns: int) -> bool:
        if self._in_flight(item, now_ns):
            return True
        return has_whole_cover(item.position, self.star(item.key))

    # --- the confirming read and the action ----------------------------------------------------

    def confirmed(
        self, key: Key, position: HeldPosition | None, now_ns: int, *, persist_star: bool = True
    ) -> tuple[Action, ...]:
        """The ONE signed read of the position and its open conditionals arrived."""
        item = self._positions.get(key)
        if item is None:
            return ()
        trigger, item.pending = item.pending, None
        if position is None:
            self.forget(key, persist=persist_star)
            return ()
        item.observe(replace(position, s_star=self.star(key)))
        quiet = (
            trigger is None
            or not self.enabled
            or self._in_flight(item, now_ns)
            or position.whole_close_in_flight
        )
        if quiet or trigger is None:
            return ()
        if self._locks.holder(key, now_ns) not in {None, B1_HOLDER}:
            item.pending = trigger  # the lock's end re-runs the check (replace_ended)
            return ()
        action = self._act(item, trigger, now_ns)
        return () if action is None else (action,)

    def _act(self, item: Protected, trigger: Trigger, now_ns: int) -> Action | None:
        """B1's action after a confirming read: a reduce-only close, the stop, or nothing."""
        star = self.star(item.key)
        side = item.position.side
        through = _through(side, item.position.mark, star)
        whole = has_whole_cover(item.position, star)
        if trigger is Trigger.B1_C:
            if not through:
                item.through_since_ns = None
                return None
            return self._close(item, trigger, self._attr_c(item, whole=whole), now_ns)
        if whole:
            item.placing_until_ns = None  # the read shows the cover: nothing is in flight
            return None  # stand down: not a firing (no URGENT e-mail, no S1)
        attribution = self._attribution(item, trigger)
        if through:
            return self._close(item, trigger, attribution, now_ns)
        return self._stop(item, trigger, star, attribution, now_ns)

    @staticmethod
    def _uncovered(item: Protected, star: Decimal) -> Decimal:
        """The quantity the VALID_STOPs at or tighter than S*_pos leave uncovered."""
        quantity = cover(item.position, star)
        if quantity is None:
            return Decimal(0)
        return exact_decimal(max(Fraction(0), Fraction(item.position.qty) - quantity))

    def _stop(
        self,
        item: Protected,
        trigger: Trigger,
        star: Decimal,
        attribution: Attribution,
        now_ns: int,
    ) -> Action | None:
        """The B1 stop at ``star``; None while a B1 placement is in flight (never a duplicate)
        or once every form of the venue was ruled out since the last growth (B1 never resends
        the same form after a uniqueness error)."""
        if item.placing_until_ns is not None and now_ns < item.placing_until_ns:
            return None
        venue = item.venue
        if venue is Venue.BINANCE and Form.STOP_CLOSE_POSITION not in item.tried:
            form, qty = Form.STOP_CLOSE_POSITION, None
        elif venue is Venue.BINANCE:
            form, qty = Form.STOP_QUANTITY, item.position.qty  # C-22: abs(positionAmt)
        else:
            form, qty = Form.STOP_QUANTITY, self._uncovered(item, star)
        if form in item.tried:
            return None
        item.receipt = None
        item.placing_until_ns = now_ns + VERIFY_DEADLINE_NS
        self._locks.acquire(item.key, B1_HOLDER, now_ns, hold_ns=VERIFY_DEADLINE_NS)
        return Action(
            backstop=Backstop.B1,
            trigger=trigger,
            role=Role.GPS,
            venue=venue,
            symbol=item.position.symbol,
            closes=item.position.side,
            form=form,
            qty=qty,
            price=star,
            attribution=attribution,
        )

    def _close(
        self, item: Protected, trigger: Trigger, attribution: Attribution, now_ns: int
    ) -> Action:
        """The whole-position reduce-only close, marked in flight as it is created (no second
        close and no B1 firing until its answer or protect.verify_deadline_ms)."""
        kraken = item.venue is Venue.KRAKEN
        item.receipt = None
        item.close_until_ns = now_ns + VERIFY_DEADLINE_NS
        item.placing_until_ns = None
        self._locks.acquire(item.key, B1_HOLDER, now_ns, hold_ns=VERIFY_DEADLINE_NS)
        return Action(
            backstop=Backstop.B1,
            trigger=trigger,
            role=Role.GFL,
            venue=item.venue,
            symbol=item.position.symbol,
            closes=item.position.side,
            form=Form.CLOSE_IOC if kraken else Form.CLOSE_MARKET,
            qty=item.position.qty,
            price=None,
            attribution=attribution,
        )

    @staticmethod
    def _attribution(item: Protected, trigger: Trigger) -> Attribution:
        if trigger is Trigger.B1_B:
            return (
                Attribution.S1
                if item.b1b_core and not item.b1b_market
                else (Attribution.MARKET_BACKSTOP)
            )
        if trigger is Trigger.B1_A:
            if item.core_stop in {CoreStop.NONE, CoreStop.REFUSED_CATEGORICAL}:
                return Attribution.S1
            return Attribution.MARKET_BACKSTOP
        return Attribution.MARKET_BACKSTOP

    def _attr_c(self, item: Protected, *, whole: bool) -> Attribution:
        if whole:
            return Attribution.MARKET_BACKSTOP
        return self._attribution(item, Trigger.B1_A)

    def answered(  # noqa: PLR0911 - one outcome per answer of the venue
        self, key: Key, action: Action, answer: Answer, now_ns: int
    ) -> tuple[Action | ConfirmRead, ...]:
        """The venue's answer to a B1 placement."""
        item = self._positions.get(key)
        if item is None:
            return ()
        close = action.form in {Form.CLOSE_MARKET, Form.CLOSE_IOC}
        if answer in {Answer.UNKNOWN, Answer.UNCONFIRMED}:
            return ()  # in flight until its deadline; the next confirming read decides
        self._locks.release(key, B1_HOLDER)
        if answer is Answer.ACKED:
            if close and item.close_until_ns is None:
                self.close_sent(key, now_ns)
            # A stop stays in flight until a read shows it (or the deadline): no duplicate.
            item.b1b_core = item.b1b_market = False
            return ()
        if close:
            item.close_until_ns = None  # a definitive refusal: the close is not in flight
            return ()
        item.placing_until_ns = None
        if answer is Answer.WOULD_TRIGGER:
            if self._in_flight(item, now_ns):
                return ()
            return (self._close(item, action.trigger, action.attribution, now_ns),)
        if answer is Answer.CLOSE_POSITION_REFUSED:
            item.tried.add(Form.STOP_CLOSE_POSITION)  # definitive: reduceOnly with the quantity
            stop = self._stop(item, action.trigger, self.star(key), action.attribution, now_ns)
            return () if stop is None else (stop,)
        if answer is Answer.UNIQUENESS:
            item.tried.add(action.form)  # never the same form again (U8)
            item.pending = action.trigger  # one read: stand down, or the quantity form
            return (ConfirmRead(venue=key[0], symbol=key[1], trigger=action.trigger),)
        return ()  # FAILED: not placed; the next confirming read places the same form again

    # --- B4 on the same position (the lock, the latch, S*_pos moved to S') --------------------

    def b4(
        self, key: Key, *, liquidation_price: Decimal | None, buffer_mult: int, now_ns: int
    ) -> Action | None:
        """One sbox read for B4 under the position's protection lock (QR2-08)."""
        item = self._positions.get(key)
        if item is None:
            return None
        if self._locks.holder(key, now_ns) not in {None, B4_HOLDER}:
            return None  # a replace or B1 holds the position: the next read decides
        action = b4_read(
            item,
            liquidation_price=liquidation_price,
            buffer_mult=buffer_mult,
            now_ns=now_ns,
            star=self.star(key),
            enabled=self.enabled,
        )
        if action is not None:
            self._locks.acquire(key, B4_HOLDER, now_ns, hold_ns=VERIFY_DEADLINE_NS)
            if action.role is Role.GFL:
                item.receipt = None
                item.close_until_ns = now_ns + VERIFY_DEADLINE_NS
        return action

    def b4_answered(
        self, key: Key, action: Action, answer: Answer, now_ns: int, *, persist_star: bool = True
    ) -> None:
        """The venue's answer to a B4 action: an ACKED stop moves S*_pos to S'."""
        item = self._positions.get(key)
        if item is None or answer in {Answer.UNKNOWN, Answer.UNCONFIRMED}:
            return
        self._locks.release(key, B4_HOLDER)
        item.b4_until_ns = None
        item.b4_first_ns = None
        close = action.form in {Form.CLOSE_MARKET, Form.CLOSE_IOC}
        if answer is Answer.ACKED and close:
            if item.close_until_ns is None:
                self.close_sent(key, now_ns)
        elif answer is Answer.ACKED and action.price is not None:
            self.set_star(key, action.price, persist=persist_star)
        elif close:
            item.close_until_ns = None


# ---------------------------------------------------------------------------------------------
# B2 FLATTEN
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class Open:
    """One of our open positions as B2 and B3 see it (sbox's own view)."""

    venue: Venue
    symbol: str
    side: Side
    qty: Decimal
    notional_usd: Decimal
    mark: Decimal
    tick: Decimal


def band_edge(side: Side, mark: Decimal, band_bps: Decimal, tick: Decimal) -> Decimal:
    """The band-edge price of a reduce-only IOC closing a ``side`` position: a SELL at mark x
    (1 - band) rounded down to the tick, a BUY at mark x (1 + band) rounded up."""
    band = band_bps * BPS
    if side is Side.LONG:
        raw = mark * (1 - band)
        return (raw / tick).to_integral_value(rounding=ROUND_FLOOR) * tick
    raw = mark * (1 + band)
    return (raw / tick).to_integral_value(rounding=ROUND_CEILING) * tick


@dataclass(slots=True)
class B2Flatten:
    """B2: our positions still open 120 s after a drawdown or total latch are closed, largest
    notional first, every 5 s until flat."""

    enabled: bool = True
    latched_at_ns: int | None = None
    scope: frozenset[Venue] = frozenset()
    attempts: dict[Key, int] = field(default_factory=dict)
    last_round_ns: int | None = None
    core_closed: set[Key] = field(default_factory=set)

    def latch(self, venues: frozenset[Venue], at_ns: int) -> None:
        """A drawdown latch (its venue) or the total latch (every venue) fired."""
        if self.latched_at_ns is None:
            self.latched_at_ns = at_ns
        self.scope = self.scope | venues

    def core_close(self, key: Key) -> None:
        """Core sent a reduce-only close for the remaining quantity (B2 attribution)."""
        self.core_closed.add(key)

    def due(self, now_ns: int) -> bool:
        if not self.enabled or self.latched_at_ns is None:
            return False
        if now_ns - self.latched_at_ns < B2_AFTER_NS:
            return False
        return self.last_round_ns is None or now_ns - self.last_round_ns >= B2_EVERY_NS

    def round(
        self, positions: tuple[Open, ...], now_ns: int, band_bps: Decimal
    ) -> tuple[Action, ...]:
        """One round of closes over OUR positions on the latched venues (foreign ones are not
        in ``positions``): attempt 1 is the band-edge IOC, then a reduce-only MARKET (KRAKEN: an
        ioc on every attempt, re-priced from the fresh mark)."""
        if not self.due(now_ns):
            return ()
        self.last_round_ns = now_ns
        mine = [p for p in positions if p.venue in self.scope and p.qty > 0]
        if not mine:
            self.latched_at_ns, self.scope = None, frozenset()
            self.attempts.clear()
            return ()
        actions: list[Action] = []
        for item in sorted(mine, key=lambda p: (-p.notional_usd, p.venue, p.symbol)):
            key = (item.venue, item.symbol)
            attempt = self.attempts.get(key, 0) + 1
            self.attempts[key] = attempt
            ioc = attempt == 1 or item.venue is Venue.KRAKEN
            actions.append(
                Action(
                    backstop=Backstop.B2,
                    trigger=Trigger.B2,
                    role=Role.GFL,
                    venue=item.venue,
                    symbol=item.symbol,
                    closes=item.side,
                    form=Form.CLOSE_IOC if ioc else Form.CLOSE_MARKET,
                    qty=item.qty,
                    price=band_edge(item.side, item.mark, band_bps, item.tick) if ioc else None,
                    attribution=(
                        Attribution.MARKET_BACKSTOP if key in self.core_closed else Attribution.S1
                    ),
                    attempt=attempt,
                )
            )
        return tuple(actions)


# ---------------------------------------------------------------------------------------------
# B3 FUNDING_GUARD
# ---------------------------------------------------------------------------------------------


def b3_actions(  # noqa: PLR0913 - the fit's terms, each named by the plan
    *,
    positions: Mapping[str, Open],
    candidates: tuple[TrimCandidate, ...],
    pools: tuple[PoolTerms, ...],
    other_held: tuple[HeldRisk, ...],
    budget: Decimal,
    f_v: Decimal,
    a: Decimal,
    band_bps: Decimal,
    enabled: bool = True,
) -> tuple[tuple[Action, ...], TrimResult | None]:
    """B3's trims as band-edge reduce-only IOCs (role gfd); never S1 (QR2-07). ``positions``
    maps each candidate key to its position."""
    if not enabled:
        return (), None
    result = b3_trim(
        candidates=candidates, pools=pools, other_held=other_held, budget=budget, f_v=f_v, a=a
    )
    actions = []
    for trim in result.trims:
        item = positions[trim.key]
        qty = min(trim.qty, item.qty)
        actions.append(
            Action(
                backstop=Backstop.B3,
                trigger=Trigger.B3,
                role=Role.GFD,
                venue=item.venue,
                symbol=item.symbol,
                closes=item.side,
                form=Form.CLOSE_IOC,
                qty=qty,
                price=band_edge(item.side, item.mark, band_bps, item.tick),
                attribution=Attribution.MARKET_BACKSTOP,
            )
        )
    return tuple(actions), result


# ---------------------------------------------------------------------------------------------
# B4 LIQ_BUFFER
# ---------------------------------------------------------------------------------------------


def b4_read(  # noqa: PLR0911 - one answer per step of B4's order
    item: Protected,
    *,
    liquidation_price: Decimal | None,
    buffer_mult: int,
    now_ns: int,
    star: Decimal,
    enabled: bool = True,
) -> Action | None:
    """One sbox read for B4: it fires on two breached reads at least 10 s apart, blocks adds on
    the symbol and places a VALID_STOP at S' (role gps) when S' is tighter than S*_pos, or a
    reduce-only close when the mark is already through S'. Never margin, never leverage."""
    position = replace(item.position, s_star=star)
    if item.b4_until_ns is not None and now_ns < item.b4_until_ns:
        return None  # one action at a time: in flight until its answer
    if not enabled or liquidation_price is None or liquidation_price <= 0:
        item.b4_first_ns = None
        return None
    if not b4_breached(position, liquidation_price=liquidation_price, buffer_mult=buffer_mult):
        item.b4_first_ns = None
        return None
    if item.b4_first_ns is None:
        item.b4_first_ns = now_ns
        return None
    if now_ns - item.b4_first_ns < B4_APART_NS:
        return None
    item.adds_blocked = True
    drift = (
        item.venue_leverage is not None
        and item.signed_leverage is not None
        and item.venue_leverage != item.signed_leverage
    ) or item.venue_margin is not item.signed_margin
    attribution = Attribution.S1 if drift else Attribution.GUARD_MODEL_DRIFT
    price = b4_stop(
        position, liquidation_price=liquidation_price, buffer_mult=buffer_mult, tick=item.tick
    )
    if price is None:
        return None
    through = b4_mark_through(position, price)
    item.b4_first_ns = None  # a later firing needs two new breached reads 10 s apart
    item.b4_until_ns = now_ns + B4_LATCH_NS
    close = Form.CLOSE_IOC if item.venue is Venue.KRAKEN else Form.CLOSE_MARKET
    return Action(
        backstop=Backstop.B4,
        trigger=Trigger.B4,
        role=Role.GFL if through else Role.GPS,
        venue=item.venue,
        symbol=position.symbol,
        closes=position.side,
        form=close if through else Form.STOP_QUANTITY,
        qty=position.qty,
        price=None if through else price,
        attribution=attribution,
    )


ActionSink = Callable[[Action], None]
