"""The guard's economic checkpoints in the existing sbox.db FULL transaction owner.

The gate journal establishes actual order ownership. This store retains the independent
guard's current allocation/cursors, per-venue highs and holds, and exact day results. A
source event, its allocation, result deltas and chain receipt commit together. Readers never
infer zero from a missing checkpoint, and the current snapshot contains no history arrays.
"""

import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from types import MappingProxyType
from typing import TYPE_CHECKING

from trader_safebox.guard.accounting import ArmingDay
from trader_safebox.guard.latches import LatchMachine, VenueLatches
from trader_safebox.guard.nav import NavLedger
from trader_safebox.guard.steps import LadderEntry, LadderState
from trader_safebox.ledger import Ledger, LedgerKind, LedgerTransaction
from trader_safebox.wire import Ladder, Venue

if TYPE_CHECKING:
    from trader_safebox.guard.view import VenueRuntime

DAY_NS = 86_400_000_000_000
DIGEST_LENGTH = hashlib.sha256().digest_size * 2
_SCHEMA = (
    (
        "CREATE TABLE IF NOT EXISTS guard_economic_entry ("
        "venue TEXT NOT NULL, segment TEXT NOT NULL, symbol TEXT NOT NULL, "
        "client_id TEXT NOT NULL, arming INTEGER NOT NULL, ledger_seq INTEGER NOT NULL, "
        "PRIMARY KEY (venue,segment,symbol,client_id))"
    ),
    (
        "CREATE TABLE IF NOT EXISTS guard_economic_state ("
        "venue TEXT PRIMARY KEY, revision INTEGER NOT NULL, payload TEXT NOT NULL, "
        "sha256 TEXT NOT NULL, ledger_seq INTEGER NOT NULL)"
    ),
    (
        "CREATE TABLE IF NOT EXISTS guard_economic_event ("
        "venue TEXT NOT NULL, stream TEXT NOT NULL, source_id TEXT NOT NULL, "
        "sha256 TEXT NOT NULL, revision INTEGER NOT NULL, "
        "PRIMARY KEY (venue,stream,source_id))"
    ),
    (
        "CREATE TABLE IF NOT EXISTS guard_economic_day ("
        "venue TEXT NOT NULL, day INTEGER NOT NULL, closed_num TEXT NOT NULL, "
        "closed_den TEXT NOT NULL, fast_num TEXT NOT NULL, fast_den TEXT NOT NULL, "
        "PRIMARY KEY (venue,day))"
    ),
)
_ENTRY_RECEIPT = (
    "SELECT e.arming,l.kind,l.fields FROM guard_economic_entry AS e "
    "LEFT JOIN ledger AS l ON l.seq=e.ledger_seq "
    "WHERE e.venue=? AND e.segment=? AND e.symbol=? AND e.client_id=?"
)


class EconomicStateError(ValueError):
    """A missing, conflicting or unavailable guard result; risk increase stays held."""


class EconomicRevisionChangedError(EconomicStateError):
    """Another completed state precedes this proposal; retain it and recompute from it."""


@dataclass(frozen=True, slots=True, kw_only=True)
class SourceIdentity:
    stream: str
    source_id: str
    sha256: str

    def __post_init__(self) -> None:
        if not self.stream or not self.source_id:
            raise EconomicStateError("a source event has an identity")
        if len(self.sha256) != DIGEST_LENGTH or any(
            c not in "0123456789abcdef" for c in self.sha256
        ):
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


def control_of(
    item: "VenueRuntime", latches: LatchMachine, steps: LadderState
) -> dict[str, object]:
    """Capture immutable economic data under the runtime lock; no I/O occurs here."""
    nav = item.nav
    latch = latches.venues[item.venue]
    ladders = {
        ladder.value: {
            "index": entry.index,
            "last_up_ns": entry.last_up_ns,
            "pending": entry.pending,
            "before_reset": entry.before_reset,
            "deferred": entry.deferred,
        }
        for (venue, ladder), entry in steps.entries.items()
        if venue is item.venue
    }
    return {
        "nav": None
        if nav is None
        else {
            "units": str(nav.units),
            "hwm_nav": str(nav.hwm_nav),
            "total_hwm_nav": str(nav.total_hwm_nav),
        },
        "day_index": item.day_index,
        "day_start_usd": None if item.day_start_usd is None else str(item.day_start_usd),
        "day_complete": item.realized_day_net_usd is not None,
        "day_unbuilt": item.day_unbuilt,
        "source_pending": item.economic_source_pending,
        "last_fresh_ns": item.last_fresh_ns,
        "last_fresh_equity_usd": None
        if item.last_fresh_equity_usd is None
        else str(item.last_fresh_equity_usd),
        "reference_usd": None if item.reference_usd is None else str(item.reference_usd),
        "held_flow_usd": str(item.flows.held_usd),
        "latch": {
            "daily_until_ns": latch.daily_until_ns,
            "drawdown_until_ns": latch.drawdown_until_ns,
            "drawdown_flat_since_ns": latch.drawdown_flat_since_ns,
            "fast_until_ns": latch.fast_until_ns,
            "total": latch.total or latches.total,
        },
        "steps": ladders,
        "start_seq": item.economic_start_seq,
        "fast_day": {
            "realized": str(item.arming_day.realized_pnl_usd),
            "fees": str(item.arming_day.fees_usd),
            "funding": str(item.arming_day.funding_usd),
        },
    }


def _integer(value: object, *, optional: bool = False) -> int | None:
    if optional and value is None:
        return None
    if type(value) is not int or value < 0:
        raise EconomicStateError("guard control integer is unavailable")
    return value


def _boolean(value: object) -> bool:
    if type(value) is not bool:
        raise EconomicStateError("guard control boolean is unavailable")
    return value


def _decimal(value: object, *, optional: bool = False) -> Decimal | None:
    if optional and value is None:
        return None
    if type(value) is not str:
        raise EconomicStateError("guard control amount is unavailable")
    try:
        result = Decimal(value)
    except InvalidOperation:
        raise EconomicStateError("guard control amount is unavailable") from None
    if not result.is_finite():
        raise EconomicStateError("guard control amount is unavailable")
    return result


def restore_control(
    item: "VenueRuntime",
    value: Mapping[str, object],
    latches: LatchMachine,
    steps: LadderState,
    *,
    closed_net: Fraction,
    fast_cash: Fraction,
) -> tuple[LatchMachine, LadderState]:
    """Decode a committed checkpoint before fresh reads can advance any high or clear a hold."""
    from dataclasses import replace  # noqa: PLC0415 - no view import or codec cycle

    from trader_safebox.guard.money import down  # noqa: PLC0415

    expected = {
        "nav",
        "day_index",
        "day_start_usd",
        "day_complete",
        "day_unbuilt",
        "last_fresh_ns",
        "last_fresh_equity_usd",
        "reference_usd",
        "held_flow_usd",
        "latch",
        "steps",
        "start_seq",
        "fast_day",
        "source_pending",
    }
    if set(value) != expected:
        raise EconomicStateError("guard control fields differ")
    nav = value["nav"]
    restored_nav = None
    if nav is not None:
        if type(nav) is not dict or set(nav) != {"units", "hwm_nav", "total_hwm_nav"}:
            raise EconomicStateError("guard NAV checkpoint is unavailable")
        restored_nav = NavLedger(
            units=_required_decimal(nav["units"]),
            hwm_nav=_required_decimal(nav["hwm_nav"]),
            total_hwm_nav=_required_decimal(nav["total_hwm_nav"]),
        )
    raw_latch, raw_steps = value["latch"], value["steps"]
    if type(raw_latch) is not dict or type(raw_steps) is not dict or set(raw_steps) != set(Ladder):
        raise EconomicStateError("guard latch or ladders are unavailable")
    if set(raw_latch) != {
        "daily_until_ns",
        "drawdown_until_ns",
        "drawdown_flat_since_ns",
        "fast_until_ns",
        "total",
    }:
        raise EconomicStateError("guard latch fields differ")
    latch = VenueLatches(
        daily_until_ns=_integer(raw_latch["daily_until_ns"], optional=True),
        drawdown_until_ns=_integer(raw_latch["drawdown_until_ns"], optional=True),
        drawdown_flat_since_ns=_integer(raw_latch["drawdown_flat_since_ns"], optional=True),
        fast_until_ns=_integer(raw_latch["fast_until_ns"], optional=True),
        total=_boolean(raw_latch["total"]),
    )
    entries = dict(steps.entries)
    for ladder in Ladder:
        raw = raw_steps[ladder.value]
        if type(raw) is not dict or set(raw) != {
            "index",
            "last_up_ns",
            "pending",
            "before_reset",
            "deferred",
        }:
            raise EconomicStateError("guard ladder fields differ")
        index = _required_integer(raw["index"])
        before = _integer(raw["before_reset"], optional=True)
        if index >= len(steps.specs.ladders[ladder].steps) or (
            before is not None and before >= len(steps.specs.ladders[ladder].steps)
        ):
            raise EconomicStateError("guard ladder index is unavailable")
        entries[item.venue, ladder] = LadderEntry(
            index=index,
            last_up_ns=_integer(raw["last_up_ns"], optional=True),
            pending=_boolean(raw["pending"]),
            before_reset=before,
            deferred=_boolean(raw["deferred"]),
        )
    raw_fast = value["fast_day"]
    if type(raw_fast) is not dict or set(raw_fast) != {"realized", "fees", "funding"}:
        raise EconomicStateError("guard FAST checkpoint is unavailable")
    restored_fast = ArmingDay(
        realized_pnl_usd=_required_decimal(raw_fast["realized"]),
        fees_usd=_required_decimal(raw_fast["fees"]),
        funding_usd=_required_decimal(raw_fast["funding"]),
    )
    item.nav = restored_nav
    item.day_index = _integer(value["day_index"], optional=True)
    item.day_start_usd = _decimal(value["day_start_usd"], optional=True)
    complete = _boolean(value["day_complete"])
    item.realized_day_net_usd = down(closed_net) if complete else None
    # FAST includes cash costs of positions still open. Never reconstruct it from closed-net.
    del fast_cash
    item.arming_day = restored_fast
    item.day_unbuilt = _boolean(value["day_unbuilt"])
    item.economic_source_pending = _boolean(value["source_pending"])
    item.last_fresh_ns = _integer(value["last_fresh_ns"], optional=True)
    item.last_fresh_equity_usd = _decimal(value["last_fresh_equity_usd"], optional=True)
    item.reference_usd = _decimal(value["reference_usd"], optional=True)
    item.flows.held_usd = _required_decimal(value["held_flow_usd"])
    item.economic_start_seq = _required_integer(value["start_seq"])
    venues = {**latches.venues, item.venue: latch}
    return replace(latches, venues=MappingProxyType(venues)), replace(
        steps, entries=MappingProxyType(entries)
    )


def _required_decimal(value: object) -> Decimal:
    result = _decimal(value)
    if result is None:
        raise EconomicStateError("guard control amount is missing")
    return result


def _required_integer(value: object) -> int:
    result = _integer(value)
    if result is None:
        raise EconomicStateError("guard control integer is missing")
    return result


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


def _apply_cash(
    tx: LedgerTransaction,
    venue: Venue,
    closes: tuple[CashDelta, ...],
    fast_cash: tuple[CashDelta, ...],
) -> None:
    days = {
        day: _day(tx, venue, day)
        for day in {delta.at_ns // DAY_NS for delta in (*closes, *fast_cash)}
    }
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
                venue.value,
                day,
                str(closed.numerator),
                str(closed.denominator),
                str(fast.numerator),
                str(fast.denominator),
            ),
        )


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

    def entry_signing(
        self,
        venue: Venue,
        segment: str,
        symbol: str,
        client_id: str,
        *,
        arming: bool,
        declared_stop: Decimal | None = None,
    ) -> None:
        """Persist original entry lineage through the existing guard hook before any signature."""
        if not all((segment, symbol, client_id)):
            raise EconomicStateError("an owned entry needs its original scope and lineage")
        if declared_stop is not None and (not declared_stop.is_finite() or declared_stop <= 0):
            raise EconomicStateError("an original declared stop must be positive")
        values = (venue.value, segment, symbol, client_id)
        fields: dict[str, str | bool] = {
            "venue": venue.value,
            "segment": segment,
            "symbol": symbol,
            "client_id": client_id,
            "arming": arming,
        }
        if declared_stop is not None:
            fields["declared_stop"] = str(declared_stop)
        with self._ledger.transaction() as tx:
            rows = tx.rows(_ENTRY_RECEIPT, values)
            if rows:
                if rows[0] != (int(arming), LedgerKind.GUARD_ENTRY, _canonical(fields)):
                    raise EconomicStateError("original entry lineage changed")
                return
            sequence = tx.record(LedgerKind.GUARD_ENTRY, fields)
            tx.change(
                "INSERT INTO guard_economic_entry "
                "(venue,segment,symbol,client_id,arming,ledger_seq) VALUES (?,?,?,?,?,?)",
                (*values, int(arming), sequence),
            )

    def entry_arming(self, venue: Venue, segment: str, symbol: str, client_id: str) -> bool | None:
        """The original committed entry lineage; a reducer inherits its actual owned inventory."""
        entry = self._entry_meta(venue, segment, symbol, client_id)
        return None if entry is None else entry[0]

    def entry_stop(self, venue: Venue, segment: str, symbol: str, client_id: str) -> Decimal | None:
        entry = self._entry_meta(venue, segment, symbol, client_id)
        return None if entry is None else entry[1]

    def entry_stops(self, venue: Venue, segment: str, symbol: str) -> tuple[Decimal, ...]:
        """Read retained declarations for this exact account scope, without venue history."""
        with self._ledger.transaction() as tx:
            rows = tx.rows(
                "SELECT e.client_id,e.arming,l.kind,l.fields FROM guard_economic_entry AS e "
                "LEFT JOIN ledger AS l ON l.seq=e.ledger_seq "
                "WHERE e.venue=? AND e.segment=? AND e.symbol=?",
                (venue.value, segment, symbol),
            )
        stops: list[Decimal] = []
        for client_id, arming, kind, fields in rows:
            if type(client_id) is not str or not client_id:
                raise EconomicStateError("original entry lineage is unavailable")
            _, declared = self._validated_entry(
                venue, segment, symbol, client_id, (arming, kind, fields)
            )
            if declared is not None:
                stops.append(declared)
        return tuple(stops)

    def _entry_meta(
        self, venue: Venue, segment: str, symbol: str, client_id: str
    ) -> tuple[bool, Decimal | None] | None:
        with self._ledger.transaction() as tx:
            rows = tx.rows(_ENTRY_RECEIPT, (venue.value, segment, symbol, client_id))
        if not rows:
            return None
        return self._validated_entry(venue, segment, symbol, client_id, rows[0])

    @staticmethod
    def _validated_entry(
        venue: Venue, segment: str, symbol: str, client_id: str, row: tuple[object, ...]
    ) -> tuple[bool, Decimal | None]:
        arming, kind, fields = row
        if (
            type(arming) is not int
            or arming not in (0, 1)
            or kind != LedgerKind.GUARD_ENTRY
            or type(fields) is not str
        ):
            raise EconomicStateError("original entry lineage is unavailable")
        expected = {
            "venue": venue.value,
            "segment": segment,
            "symbol": symbol,
            "client_id": client_id,
            "arming": bool(arming),
        }
        receipt = _load(fields)
        declared = (
            _required_decimal(receipt.pop("declared_stop")) if "declared_stop" in receipt else None
        )
        if receipt != expected:
            raise EconomicStateError("original entry lineage differs")
        if declared is not None and declared <= 0:
            raise EconomicStateError("original declared stop is unavailable")
        return bool(arming), declared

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

    def source_digest(self, venue: Venue, stream: str, source_id: str) -> str | None:
        """The original completed identity also retains lineage after a position becomes flat."""
        with self._ledger.transaction() as tx:
            rows = tx.rows(
                "SELECT sha256 FROM guard_economic_event "
                "WHERE venue=? AND stream=? AND source_id=?",
                (venue.value, stream, source_id),
            )
        if not rows:
            return None
        digest = rows[0][0]
        if type(digest) is not str:
            raise EconomicStateError("completed native source identity is unavailable")
        return digest

    @staticmethod
    def _seen(tx: LedgerTransaction, venue: Venue, event: SourceIdentity) -> bool:
        rows = tx.rows(
            "SELECT sha256 FROM guard_economic_event WHERE venue=? AND stream=? AND source_id=?",
            (venue.value, event.stream, event.source_id),
        )
        if rows and rows[0][0] != event.sha256:
            raise EconomicStateError("a completed source event changed")
        return bool(rows)

    def commit(  # noqa: PLR0913 - each atomic checkpoint input is explicit
        self,
        venue: Venue,
        *,
        expected_revision: int,
        control: Mapping[str, object],
        allocator: Mapping[str, object] | None,
        cursors: Mapping[str, object],
        event: SourceIdentity | None = None,
        events: tuple[SourceIdentity, ...] = (),
        closes: tuple[CashDelta, ...] = (),
        fast_cash: tuple[CashDelta, ...] = (),
    ) -> EconomicSnapshot:
        """Retain one actual result plus its allocation and cursor atomically and durably."""
        if type(expected_revision) is not int or expected_revision < 0:
            raise EconomicStateError("invalid guard revision")
        identities = ((event,) if event is not None else ()) + events
        if len({(item.stream, item.source_id) for item in identities}) != len(identities):
            raise EconomicStateError("a booking repeats its own source identity")
        if not identities and (closes or fast_cash):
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
            seen = tuple(self._seen(tx, venue, item) for item in identities)
            if seen and all(seen):
                if current is None:
                    raise EconomicStateError("completed source event lost its checkpoint")
                return current
            if any(seen):
                raise EconomicRevisionChangedError("part of the booking already completed")
            revision = 0 if current is None else current.revision
            if revision != expected_revision:
                raise EconomicRevisionChangedError("guard economic revision changed")
            if not identities and current is not None and digest == current.sha256:
                return current
            revision += 1
            _apply_cash(tx, venue, closes, fast_cash)
            sequence = tx.record(
                LedgerKind.GUARD_STATE,
                {"venue": venue.value, "revision": revision, "sha256": digest},
            )
            tx.change(
                "INSERT OR REPLACE INTO guard_economic_state "
                "(venue,revision,payload,sha256,ledger_seq) VALUES (?,?,?,?,?)",
                (venue.value, revision, payload, digest, sequence),
            )
            for source in identities:
                tx.change(
                    "INSERT INTO guard_economic_event "
                    "(venue,stream,source_id,sha256,revision) VALUES (?,?,?,?,?)",
                    (venue.value, source.stream, source.source_id, source.sha256, revision),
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
