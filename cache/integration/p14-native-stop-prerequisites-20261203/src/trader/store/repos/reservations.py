"""Native H1 transitions recorded atomically; never reconstruct admission authority from SQL.

A whole-book ledger revision is fenced by its append-only audit snapshot, not
independent venue ledgers. Every retained item/tombstone has explicit columns;
full native event/conflict evidence remains canonical data. No invented COIN-M
notional/loss conversion or decimal rounding is used.
"""

from __future__ import annotations

import hashlib
from dataclasses import fields, is_dataclass
from decimal import Decimal
from enum import Enum
from fractions import Fraction
from typing import TYPE_CHECKING

from trader.store.audit_db import AuditContext, now
from trader.store.audit_db import AuditLog as Audit
from trader.store.repos.base import (
    RepositoryConflictError,
    effect_hash,
    effect_key,
    insert_pending,
    load_row,
    sql_values,
)
from trader.store.repos.models import RiskReservationRow
from trader.store.repos.native import model_copy
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.contract_family import ContractVenue
from trader_domain.exchange_models import PositionDirection
from trader_domain.risk_book import RiskScope, ScopeKind
from trader_domain.risk_inputs import ReservationView
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_records import JsonObject, canonical_json, plain, plain_object
from trader_domain.risk_reservations import (
    OrderBinding,
    ReservationConflict,
    ReservationEvent,
    ReservationEventKind,
    ReservationFaultCode,
    ReservationItem,
    ReservationLedger,
    ReservationSpec,
)
from trader_domain.venues import InstrumentKey, VenueId

if TYPE_CHECKING:
    from trader.store.connection import WriterConnection
    from trader.store.writer_thread import WriterThread

_DATACLASSES = {
    OrderBinding,
    ReservationConflict,
    ReservationEvent,
    ReservationItem,
    ReservationLedger,
    ReservationSpec,
    RiskScope,
    InstrumentKey,
}


def ledger_copy(value: object) -> object:
    if type(value) is ReservationView:
        return model_copy(ReservationView, value)
    if type(value) in _DATACLASSES and is_dataclass(value) and not isinstance(value, type):
        return type(value)(
            **{field.name: ledger_copy(getattr(value, field.name)) for field in fields(value)}
        )
    if type(value) is tuple:
        return tuple(ledger_copy(item) for item in value)
    if isinstance(value, Enum) or type(value) in {str, int, bool, Decimal, Fraction, type(None)}:
        return value
    raise ValueError("reservation native value refused")


def _mapping(value: object, expected: set[str]) -> dict[str, object]:
    if (
        type(value) is not dict
        or set(value) != expected
        or any(type(key) is not str for key in value)
    ):
        raise ValueError("reservation snapshot shape refused")
    return value


def _text(value: object) -> str:
    if type(value) is not str:
        raise ValueError("reservation snapshot text refused")
    return value


def _integer(value: object) -> int:
    if type(value) is not int:
        raise ValueError("reservation snapshot integer refused")
    return value


def _optional_text(value: object) -> str | None:
    return None if value is None else _text(value)


def _optional_integer(value: object) -> int | None:
    return None if value is None else _integer(value)


def _fraction_from_data(value: object) -> Fraction | None:
    if value is None:
        return None
    data = _mapping(value, {"numerator", "denominator"})
    numerator, denominator = data["numerator"], data["denominator"]
    if type(numerator) is not str or type(denominator) is not str:
        raise ValueError("reservation fraction shape refused")
    return Fraction(int(numerator), int(denominator))


def _spec_from_data(value: object) -> ReservationSpec:
    data = _mapping(value, {"original", "scope"})
    original_data = _mapping(data["original"], set(ReservationView.model_fields))
    original = ReservationView.model_validate(
        {
            **original_data,
            "book": RiskBook(_text(original_data["book"])),
            "venue": ContractVenue(_text(original_data["venue"])),
            "direction": PositionDirection(_text(original_data["direction"])),
        },
        strict=True,
    )
    scope = _mapping(data["scope"], {"kind", "venue"})
    return ReservationSpec(
        original,
        RiskScope(
            ScopeKind(_text(scope["kind"])),
            None if scope["venue"] is None else VenueId(_text(scope["venue"])),
        ),
    )


def _binding_from_data(value: object) -> OrderBinding:
    data = _mapping(value, {"book", "key", "trade_ref", "client_order_id"})
    key = _mapping(data["key"], {"segment", "symbol"})
    return OrderBinding(
        RiskBook(_text(data["book"])),
        InstrumentKey(ContractVenue(_text(key["segment"])), _text(key["symbol"])),
        _optional_text(data["trade_ref"]),
        _text(data["client_order_id"]),
    )


def _event_from_data(value: object) -> ReservationEvent:
    data = _mapping(value, {"kind", "event_id", "binding", "units", "evidence_sha256"})
    return ReservationEvent(
        ReservationEventKind(_text(data["kind"])),
        _text(data["event_id"]),
        _binding_from_data(data["binding"]),
        _fraction_from_data(data["units"]),
        _text(data["evidence_sha256"]),
    )


def _conflict_from_data(value: object) -> ReservationConflict:
    data = _mapping(
        value,
        {
            "reservation_id",
            "code",
            "event",
            "proposed_spec",
            "witnessed_lower_bound",
            "accepted_prefix_count",
        },
    )
    return ReservationConflict(
        _text(data["reservation_id"]),
        ReservationFaultCode(_text(data["code"])),
        None if data["event"] is None else _event_from_data(data["event"]),
        None if data["proposed_spec"] is None else _spec_from_data(data["proposed_spec"]),
        _fraction_from_data(data["witnessed_lower_bound"]),
        _optional_integer(data["accepted_prefix_count"]),
    )


def _item_from_data(value: object) -> ReservationItem:
    data = _mapping(value, {"spec", "binding", "events", "expired_at_ns", "conflicts"})
    if type(data["events"]) is not list or type(data["conflicts"]) is not list:
        raise ValueError("reservation history shape refused")
    return ReservationItem(
        _spec_from_data(data["spec"]),
        None if data["binding"] is None else _binding_from_data(data["binding"]),
        tuple(_event_from_data(event) for event in data["events"]),
        _optional_integer(data["expired_at_ns"]),
        tuple(_conflict_from_data(conflict) for conflict in data["conflicts"]),
    )


def ledger_from_data(value: object) -> ReservationLedger:
    """Rebuild a complete native ledger from its canonical snapshot, without defaults."""
    data = _mapping(value, {"book", "revision", "items"})
    if type(data["items"]) is not list:
        raise ValueError("reservation items shape refused")
    return ReservationLedger(
        RiskBook(_text(data["book"])),
        _integer(data["revision"]),
        tuple(_item_from_data(item) for item in data["items"]),
    )


def ledger_data(value: object) -> object:
    if type(value) in _DATACLASSES and is_dataclass(value) and not isinstance(value, type):
        return {field.name: ledger_data(getattr(value, field.name)) for field in fields(value)}
    if type(value) is Fraction:
        return {"numerator": str(value.numerator), "denominator": str(value.denominator)}
    if type(value) is tuple:
        return [ledger_data(item) for item in value]
    return plain(value)


def exact_decimal(value: Fraction) -> Decimal | None:
    denominator = value.denominator
    twos = fives = 0
    while denominator % 2 == 0:
        denominator //= 2
        twos += 1
    while denominator % 5 == 0:
        denominator //= 5
        fives += 1
    if denominator != 1:
        return None
    scale = max(twos, fives)
    numerator = value.numerator * 2 ** (scale - twos) * 5 ** (scale - fives)
    result = Decimal((int(numerator < 0), tuple(int(c) for c in str(abs(numerator))), -scale))
    canonical_bytes(result)
    return result


def _row(
    item: ReservationItem, ledger_revision: int, row_revision: int, timestamp: int
) -> RiskReservationRow:
    original = item.spec.original
    filled, retained = item.known_filled_units, item.retained_units
    data = canonical_json(ledger_data(item))
    return RiskReservationRow(
        reservation_id=original.reservation_id,
        intent_id=original.intent_id,
        book=original.book,
        venue_id=original.key.venue,
        venue=original.venue,
        symbol=original.symbol,
        client_id=None if item.binding is None else item.binding.client_order_id,
        quantity=original.quantity,
        filled_quantity=exact_decimal(filled),
        retained_quantity=exact_decimal(retained),
        worst_loss=None,
        notional=None,
        state=item.phase.value,
        valid_until_utc_ns=original.valid_until_utc_ns,
        ledger_revision=ledger_revision,
        entry_price=original.entry_price,
        stop_price=original.stop_price,
        margin=original.margin,
        margin_asset=original.margin_asset,
        direction=original.direction.value,
        trade_ref=original.trade_ref,
        scope_kind=item.spec.scope.kind.value,
        scope_venue_id=item.spec.scope.venue,
        filled_num=str(filled.numerator),
        filled_den=str(filled.denominator),
        retained_num=str(retained.numerator),
        retained_den=str(retained.denominator),
        reservation_json=data,
        reservation_hash=hashlib.sha256(data.encode("ascii")).hexdigest(),
        revision=row_revision,
        ts_utc_ns=timestamp,
    )


def last_snapshot(writer: WriterConnection, book: RiskBook) -> JsonObject | None:
    rows = writer.query(
        (
            "SELECT payload_json FROM audit_log WHERE action='RESERVATION_LEDG"
            "ER' AND book=? ORDER BY seq DESC LIMIT 1"
        ),
        (book.value,),
    )
    if not rows:
        return None
    return plain_object(loads_strict(str(rows[0][0]).encode("ascii")))


def keep_pending(  # noqa: C901, PLR0912 - fixed native contract checks in one atomic operation
    writer: WriterConnection,
    owner: WriterThread,
    ledger: ReservationLedger,
    expected_revision: int | None,
) -> None:
    if type(ledger) is not ReservationLedger:
        raise ValueError("native whole-book ledger required")
    previous = last_snapshot(writer, ledger.book)
    body = canonical_json(ledger_data(ledger))
    digest = hashlib.sha256(body.encode("ascii")).hexdigest()
    if previous is not None and previous.get("ledger_hash") == digest:
        return
    if previous is None:
        if expected_revision is not None:
            raise RepositoryConflictError("RESERVATION_LEDGER_UNKNOWN")
    elif previous.get("ledger_revision") != expected_revision:
        raise RepositoryConflictError("RESERVATION_LEDGER_CAS_LOST")
    if previous is not None and (
        type(expected_revision) is not int or ledger.revision <= expected_revision
    ):
        raise RepositoryConflictError("RESERVATION_LEDGER_SUCCESSOR_REFUSED")
    held_ids = {
        str(row[0])
        for row in writer.query(
            "SELECT reservation_id FROM risk_reservation WHERE book=?", (ledger.book.value,)
        )
    }
    current_ids = {item.spec.original.reservation_id for item in ledger.items}
    if not held_ids <= current_ids:
        raise RepositoryConflictError("RESERVATION_TOMBSTONE_CANNOT_DISAPPEAR")
    rows: list[tuple[RiskReservationRow, RiskReservationRow | None]] = []
    for item in ledger.items:
        old = load_row(
            writer, RiskReservationRow, (item.spec.original.reservation_id,), owner.clock
        )
        if old is not None and old.book is not ledger.book:
            raise RepositoryConflictError("RESERVATION_BOOK_COLLISION")
        if old is not None:
            before = plain_object(loads_strict(old.reservation_json.encode("ascii")))
            after = plain_object(ledger_data(item))
            if before["spec"] != after["spec"] or (
                before["binding"] is not None and before["binding"] != after["binding"]
            ):
                raise RepositoryConflictError("RESERVATION_ORIGINAL_BINDING_IMMUTABLE")
            for key in ("events", "conflicts"):
                prefix, proposed = before[key], after[key]
                if (
                    not isinstance(prefix, list)
                    or not isinstance(proposed, list)
                    or proposed[: len(prefix)] != prefix
                ):
                    raise RepositoryConflictError("RESERVATION_HISTORY_CANNOT_REGRESS")
            if (
                before["expired_at_ns"] is not None
                and before["expired_at_ns"] != after["expired_at_ns"]
            ):
                raise RepositoryConflictError("RESERVATION_EXPIRY_CANNOT_CLEAR")
        rows.append(
            (
                _row(
                    item, ledger.revision, 1 if old is None else old.revision + 1, now(owner.clock)
                ),
                old,
            )
        )
    context = AuditContext("SYSTEM", "risk.reservations", ledger.book)
    payload = {
        "ledger_revision": ledger.revision,
        "ledger_hash": digest,
        "ledger": ledger_data(ledger),
        "effects": {effect_key(row): effect_hash(row) for row, _ in rows},
    }
    head = Audit(writer, owner.clock).append_pending("RESERVATION_LEDGER", payload, context)
    for row, old in rows:
        if old is None:
            insert_pending(writer, row, head.sequence)
        else:
            values = sql_values(row)
            values.pop("reservation_id")
            values["audit_seq"] = head.sequence
            result = writer.execute(
                "UPDATE risk_reservation SET "  # noqa: S608 - identifiers are fixed source constants; values are bound
                + ",".join('"' + name + '"=?' for name in values)
                + " WHERE reservation_id=? AND revision=?",
                (*values.values(), row.reservation_id, old.revision),
            )
            if result.rowcount != 1:
                raise RepositoryConflictError("RESERVATION_ROW_CAS_LOST")


class ReservationRepository:
    def __init__(self, owner: WriterThread) -> None:
        self.owner = owner

    def keep(self, ledger: ReservationLedger, *, expected_revision: int | None) -> None:
        copied = ledger_copy(ledger)
        if type(copied) is not ReservationLedger:
            raise ValueError("native reservation ledger required")

        def write(writer: WriterConnection) -> None:
            with writer.transaction():
                keep_pending(writer, self.owner, copied, expected_revision)

        self.owner.call(write)

    def observation(self, book: RiskBook) -> JsonObject | None:
        if type(book) is not RiskBook:
            raise ValueError("native book required")
        return self.owner.call(lambda writer: last_snapshot(writer, book))
