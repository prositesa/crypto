"""The guard's economic checkpoints in the existing sbox.db FULL transaction owner.

The gate journal establishes actual order ownership. This store retains the independent
guard's current allocation/cursors, per-venue highs and holds, and exact day results. A
source event, its allocation, result deltas and chain receipt commit together. Readers never
infer zero from a missing checkpoint, and the current snapshot contains no history arrays.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from fractions import Fraction
import hashlib
import json
from types import MappingProxyType

from trader_safebox.ledger import Ledger, LedgerKind, LedgerTransaction
from trader_safebox.wire import Venue

DAY_NS = 86_400_000_000_000
_SCHEMA = (
    "CREATE TABLE IF NOT EXISTS guard_economic_state ("
    "venue TEXT PRIMARY KEY, revision INTEGER NOT NULL, payload TEXT NOT NULL, "
    "sha256 TEXT NOT NULL, ledger_seq INTEGER NOT NULL)",
    "CREATE TABLE IF NOT EXISTS guard_economic_event ("
    "venue TEXT NOT NULL, stream TEXT NOT NULL, source_id TEXT NOT NULL, "
    "sha256 TEXT NOT NULL, revision INTEGER NOT NULL, "
    "PRIMARY KEY (venue,stream,source_id))",
    "CREATE TABLE IF NOT EXISTS guard_economic_day ("
    "venue TEXT NOT NULL, day INTEGER NOT NULL, closed_num TEXT NOT NULL, "
    "closed_den TEXT NOT NULL, fast_num TEXT NOT NULL, fast_den TEXT NOT NULL, "
    "PRIMARY KEY (venue,day))",
)


class EconomicStateError(ValueError):
    """A missing, conflicting or unavailable guard result; risk increase stays held."""


class EconomicRevisionChanged(EconomicStateError):
    """Another completed state precedes this proposal; retain it and recompute from it."""


@dataclass(frozen=True, slots=True, kw_only=True)
class SourceIdentity:
    stream: str
    source_id: str
    sha256: str

    def __post_init__(self) -> None:
        if not self.stream or not self.source_id:
            raise EconomicStateError("a source event has an identity")
        if len(self.sha256) != 64 or any(c not in "0123456789abcdef" for c in self.sha256):
            raise EconomicStateError("a source event has a canonical digest")


@dataclass(frozen=True, slots=True, kw_only=True)
class CashDelta:
    at_ns: int
    amount: Fraction

    def __post_init__(self) -> None:
        if type(self.at_ns) is not int or self.at_ns < 0 or type(self.amount) is not Fraction:
            raise EconomicStateError("a cash result has an exact amount and original time")


@dataclass(frozen=True, slots=True, kw_only=True)
class EconomicSnapshot:
    venue: Venue
    revision: int
    control: Mapping[str, object]
    allocator: Mapping[str, object] | None
    cursors: Mapping[str, object]
    sha256: str
    ledger_seq: int


def _canonical(value: object) -> str:
    try:
        return json.dumps(
            value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
        )
    except (TypeError, ValueError):
        raise EconomicStateError("guard state is not canonical data") from None


def _object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise EconomicStateError("guard state contains duplicate names")
    return result


def _refuse_number(_text: str) -> object:
    raise EconomicStateError("guard state amounts are exact strings")


def _load(text: str) -> dict[str, object]:
    try:
        value = json.loads(
            text,
            object_pairs_hook=_object,
            parse_float=_refuse_number,
            parse_constant=_refuse_number,
        )
    except (TypeError, ValueError):
        raise EconomicStateError("guard state cannot be decoded") from None
    if type(value) is not dict:
        raise EconomicStateError("guard state is an object")
    return value


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode("ascii")).hexdigest()


def _snapshot(venue: Venue, row: tuple[object, ...]) -> EconomicSnapshot:
    revision, payload, digest, sequence, kind, fields = row
    if (
        type(revision) is not int
        or revision < 1
        or type(payload) is not str
        or type(digest) is not str
        or type(sequence) is not int
        or kind != LedgerKind.GUARD_STATE
        or type(fields) is not str
    ):
        raise EconomicStateError("guard checkpoint is unavailable")
    if _hash(payload) != digest:
        raise EconomicStateError("guard checkpoint data differs")
    receipt = _load(fields)
    if receipt != {"venue": venue.value, "revision": revision, "sha256": digest}:
        raise EconomicStateError("guard checkpoint receipt differs")
    value = _load(payload)
    if set(value) != {"format", "control", "allocator", "cursors"} or value["format"] != 1:
        raise EconomicStateError("unknown guard checkpoint format")
    control, allocator, cursors = value["control"], value["allocator"], value["cursors"]
    if type(control) is not dict or type(cursors) is not dict:
        raise EconomicStateError("guard checkpoint control and cursors are objects")
    if allocator is not None and type(allocator) is not dict:
        raise EconomicStateError("guard checkpoint allocator is an object")
    return EconomicSnapshot(
        venue=venue,
        revision=revision,
        control=MappingProxyType(control),
        allocator=None if allocator is None else MappingProxyType(allocator),
        cursors=MappingProxyType(cursors),
        sha256=digest,
        ledger_seq=sequence,
    )


def _current(tx: LedgerTransaction, venue: Venue) -> EconomicSnapshot | None:
    rows = tx.rows(
        "SELECT g.revision,g.payload,g.sha256,g.ledger_seq,l.kind,l.fields "
        "FROM guard_economic_state AS g LEFT JOIN ledger AS l ON l.seq=g.ledger_seq "
        "WHERE g.venue=?",
        (venue.value,),
    )
    return None if not rows else _snapshot(venue, rows[0])


def _day(tx: LedgerTransaction, venue: Venue, day: int) -> tuple[Fraction, Fraction]:
    rows = tx.rows(
        "SELECT closed_num,closed_den,fast_num,fast_den FROM guard_economic_day "
        "WHERE venue=? AND day=?",
        (venue.value, day),
    )
    if not rows:
        return Fraction(0), Fraction(0)
    try:
        cn, cd, fn, fd = (int(str(item)) for item in rows[0])
        return Fraction(cn, cd), Fraction(fn, fd)
    except (ValueError, ZeroDivisionError):
        raise EconomicStateError("guard day result is unavailable") from None


class EconomicStore:
    """One guard store over the existing Ledger; its caller holds no runtime lock during I/O."""

    def __init__(self, ledger: Ledger) -> None:
        self._ledger = ledger
        with ledger.transaction() as tx:
            for statement in _SCHEMA:
                tx.change(statement)

    def load(self, venue: Venue) -> EconomicSnapshot | None:
        with self._ledger.transaction() as tx:
            return _current(tx, venue)

    def day_result(self, venue: Venue, day: int) -> tuple[Fraction, Fraction]:
        """Exact closed-net and FAST cash; valid only with a known complete checkpoint."""
        if type(day) is not int or day < 0:
            raise EconomicStateError("invalid UTC day")
        with self._ledger.transaction() as tx:
            if _current(tx, venue) is None:
                raise EconomicStateError("missing guard checkpoint")
            return _day(tx, venue, day)

    def seen(self, venue: Venue, event: SourceIdentity) -> bool:
        with self._ledger.transaction() as tx:
            return self._seen(tx, venue, event)

    @staticmethod
    def _seen(tx: LedgerTransaction, venue: Venue, event: SourceIdentity) -> bool:
        rows = tx.rows(
            "SELECT sha256 FROM guard_economic_event WHERE venue=? AND stream=? AND source_id=?",
            (venue.value, event.stream, event.source_id),
        )
        if rows and rows[0][0] != event.sha256:
            raise EconomicStateError("a completed source event changed")
        return bool(rows)

    def commit(
        self,
        venue: Venue,
        *,
        expected_revision: int,
        control: Mapping[str, object],
        allocator: Mapping[str, object] | None,
        cursors: Mapping[str, object],
        event: SourceIdentity | None = None,
        closes: tuple[CashDelta, ...] = (),
        fast_cash: tuple[CashDelta, ...] = (),
    ) -> EconomicSnapshot:
        """Retain one actual result plus its allocation and cursor atomically and durably."""
        if type(expected_revision) is not int or expected_revision < 0:
            raise EconomicStateError("invalid guard revision")
        if event is None and (closes or fast_cash):
            raise EconomicStateError("a cash result needs its source event")
        payload = _canonical(
            {
                "format": 1,
                "control": dict(control),
                "allocator": None if allocator is None else dict(allocator),
                "cursors": dict(cursors),
            }
        )
        digest = _hash(payload)
        with self._ledger.transaction() as tx:
            current = _current(tx, venue)
            if event is not None and self._seen(tx, venue, event):
                if current is None:
                    raise EconomicStateError("completed source event lost its checkpoint")
                return current
            revision = 0 if current is None else current.revision
            if revision != expected_revision:
                raise EconomicRevisionChanged("guard economic revision changed")
            if event is None and current is not None and digest == current.sha256:
                return current
            revision += 1
            days: dict[int, tuple[Fraction, Fraction]] = {}
            for delta in (*closes, *fast_cash):
                day = delta.at_ns // DAY_NS
                if day not in days:
                    days[day] = _day(tx, venue, day)
            for delta in closes:
                day = delta.at_ns // DAY_NS
                closed, fast = days[day]
                days[day] = closed + delta.amount, fast
            for delta in fast_cash:
                day = delta.at_ns // DAY_NS
                closed, fast = days[day]
                days[day] = closed, fast + delta.amount
            for day, (closed, fast) in days.items():
                tx.change(
                    "INSERT OR REPLACE INTO guard_economic_day "
                    "(venue,day,closed_num,closed_den,fast_num,fast_den) VALUES (?,?,?,?,?,?)",
                    (
                        venue.value, day, str(closed.numerator), str(closed.denominator),
                        str(fast.numerator), str(fast.denominator),
                    ),
                )
            sequence = tx.record(
                LedgerKind.GUARD_STATE,
                {"venue": venue.value, "revision": revision, "sha256": digest},
            )
            tx.change(
                "INSERT OR REPLACE INTO guard_economic_state "
                "(venue,revision,payload,sha256,ledger_seq) VALUES (?,?,?,?,?)",
                (venue.value, revision, payload, digest, sequence),
            )
            if event is not None:
                tx.change(
                    "INSERT INTO guard_economic_event "
                    "(venue,stream,source_id,sha256,revision) VALUES (?,?,?,?,?)",
                    (venue.value, event.stream, event.source_id, event.sha256, revision),
                )
        return EconomicSnapshot(
            venue=venue,
            revision=revision,
            control=MappingProxyType(dict(control)),
            allocator=None if allocator is None else MappingProxyType(dict(allocator)),
            cursors=MappingProxyType(dict(cursors)),
            sha256=digest,
            ledger_seq=sequence,
        )
