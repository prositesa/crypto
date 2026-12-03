"""Native typed row operations: audit before effects, one FULL transaction, CAS and outbox."""

from __future__ import annotations

import hashlib
from decimal import Decimal
from enum import Enum
from typing import TYPE_CHECKING, Final

from trader.store.audit_db import AuditContext, AuditIntegrityError, now
from trader.store.audit_db import AuditLog as Audit
from trader.store.connection import WriterConnection
from trader.store.migrate import require_full
from trader.store.raw_read_admission import admit_raw_read
from trader.store.repos.models import ROW_TABLES, PaperFillRow, PaperOrderRow, Record
from trader_domain.canonical_json import canonical_bytes
from trader_domain.contract_family import ContractFamily, ContractVenue, decimal_text
from trader_domain.paper_money import (
    PAPER_MONEY_CODEC_FIELD,
    PaperMoneyCodec,
    paper_decimal_from_text,
    paper_decimal_text,
)
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_records import canonical_json, plain_object
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    from collections.abc import Mapping

    from trader.store.connection import ReaderConnection, Row, SqlValue
    from trader.store.writer_thread import WriterThread
    from trader_domain.clock import Clock


class RepositoryError(ValueError):
    """A native row or persisted effect is malformed."""


class RepositoryConflictError(RepositoryError):
    """A content id already names different bytes, or CAS did not own its revision."""


# The generic Repository is an ALLOW-LIST of observation, mirror and job rows that have
# no state machine or authority of their own. Every other table keeps its own writer and
# is refused here, fail closed for any table added later: trade_intent (IntentRepository),
# dispatch/order/order_event (DbJournal, OMS), protection_check (Guard), risk_* and
# scenario_set (P4 risk repositories), and phase_gate, live_authorization, config,
# ntc_window, security_event and system_state_log (future authenticated AdminApi/SysControl
# producers). An AuditContext actor string is never authority for those rows.
GENERIC_WRITE_TABLES: Final = frozenset(
    {
        "fill",
        "position",
        "account_snapshot",
        "income",
        "guard_job",
        "quarantine",
        # exchange_cursor also holds the MV-0 account seeds (repos/account_seed.py): cursor_id
        # "RECONCILED_ACCOUNT:<book>:<venue>", kind "RECONCILED_ACCOUNT_V<n>", symbol NULL and a
        # whole account in cursor_value. A reader of exchange read cursors (E13 userTrades)
        # selects by kind, never by (book, venue_id, venue) alone.
        "exchange_cursor",
        "reconciliation_run",
        "recon_finding",
        "trade",
        "trade_leg",
        "paper_order",
        "paper_fill",
        "paper_trade",
    }
)


def generic_table(record: Record) -> tuple[str, tuple[str, ...], bool]:
    """The row's table definition, only when no dedicated writer owns that table."""
    table, primary, append_only = ROW_TABLES[type(record)]
    if table not in GENERIC_WRITE_TABLES:
        raise RepositoryError("OWNED_WRITER_REQUIRED")
    return table, primary, append_only


def native[R: Record](record: R) -> R:
    cls = type(record)
    if cls not in ROW_TABLES or set(vars(record)) != set(cls.model_fields):
        raise RepositoryError("ROW_KIND_OR_FIELDS_REFUSED")
    if record.__pydantic_extra__ is not None or record.__pydantic_private__ is not None:
        raise RepositoryError("ROW_EXTRA_OR_PRIVATE_REFUSED")
    return cls.model_validate({name: vars(record)[name] for name in cls.model_fields}, strict=True)


def column_map(cls: type[Record]) -> dict[str, str]:
    if cls not in ROW_TABLES:
        raise RepositoryError("ROW_KIND_REFUSED")
    return {name: field.alias or name for name, field in cls.model_fields.items()}


def _codec_marker(value: object) -> str | None:
    if value is None:
        return None
    if type(value) is not PaperMoneyCodec:
        raise RepositoryError("PAPER_MONEY_CODEC_VERSION_REFUSED")
    return value.value


def _codec_class(cls: type[Record], money_codec: PaperMoneyCodec | None) -> None:
    marker = _codec_marker(money_codec)
    if marker is not None and cls not in {PaperOrderRow, PaperFillRow}:
        raise RepositoryError("PAPER_MONEY_CODEC_KIND_REFUSED")


def _codec_record(record: Record, money_codec: PaperMoneyCodec | None) -> None:
    _codec_class(type(record), money_codec)
    if money_codec is not None and getattr(record, "book", None) is not RiskBook.PAPER:
        raise RepositoryError("PAPER_MONEY_CODEC_BOOK_REFUSED")


def _stored_codec(
    payload: Mapping[str, object], requested: PaperMoneyCodec | None
) -> PaperMoneyCodec | None:
    if PAPER_MONEY_CODEC_FIELD not in payload:
        return None  # Only an ABSENT marker is the original legacy representation.
    marker = payload[PAPER_MONEY_CODEC_FIELD]
    if type(marker) is not str or marker != PaperMoneyCodec.DERIVED_V1.value:
        raise RepositoryError("PAPER_MONEY_CODEC_VERSION_REFUSED")
    if requested is not PaperMoneyCodec.DERIVED_V1:
        raise RepositoryError("PAPER_MONEY_CODEC_CONTEXT_REQUIRED")
    return PaperMoneyCodec.DERIVED_V1


def record_plain(
    record: Record, *, money_codec: PaperMoneyCodec | None = None
) -> Mapping[str, object]:
    """Original plain row, or explicit derived-PAPER text under its versioned domain."""
    checked = native(record)
    _codec_record(checked, money_codec)
    if money_codec is None:
        return plain_object(checked)
    values: dict[str, object] = {}
    for name in type(checked).model_fields:
        value = getattr(checked, name)
        values[name] = paper_decimal_text(value) if type(value) is Decimal else value
    return plain_object(values)


def codec_payload(
    payload: Mapping[str, object], money_codec: PaperMoneyCodec | None
) -> dict[str, object]:
    """The verified audit payload explicitly binds the selected row representation."""
    marker = _codec_marker(money_codec)
    if marker is None:
        return dict(payload)
    return {**payload, PAPER_MONEY_CODEC_FIELD: marker}


def sql_values(
    record: Record, *, money_codec: PaperMoneyCodec | None = None
) -> dict[str, SqlValue]:
    checked = native(record)
    _codec_record(checked, money_codec)
    result: dict[str, SqlValue] = {}
    for name, column in column_map(type(checked)).items():
        value = getattr(checked, name)
        if type(value) is Decimal:
            if money_codec is None:
                canonical_bytes(value)
                result[column] = decimal_text(value)
            else:
                result[column] = paper_decimal_text(value)
        elif isinstance(value, Enum):
            result[column] = str(value.value)
        elif type(value) is bool:
            result[column] = int(value)
        elif value is None or type(value) in {int, str, bytes}:
            result[column] = value
        else:
            raise RepositoryError("ROW_VALUE_REFUSED")
    return result


def effect_hash(record: Record, *, money_codec: PaperMoneyCodec | None = None) -> str:
    if money_codec is None:
        return hashlib.sha256(canonical_json(native(record)).encode("ascii")).hexdigest()
    plain = record_plain(record, money_codec=money_codec)
    # Identical <=40 values retain their original canonical effect preimage/hash.
    # The verified audit payload, not a silent numeric exception, binds the codec version.
    return hashlib.sha256(canonical_json(plain).encode("ascii")).hexdigest()


def effect_key(record: Record, *, money_codec: PaperMoneyCodec | None = None) -> str:
    _codec_class(type(record), money_codec)
    table, primary, _ = ROW_TABLES[type(record)]
    values = sql_values(record, money_codec=money_codec)
    return canonical_json((table, tuple(values[name] for name in primary)))


def _decode[R: Record](
    cls: type[R], row: Row, *, money_codec: PaperMoneyCodec | None = None
) -> tuple[R, int]:
    _codec_class(cls, money_codec)
    names = tuple(cls.model_fields)
    if len(row) != len(names) + 1 or type(row[-1]) is not int:
        raise RepositoryError("ROW_SHAPE_CHANGED")
    values: dict[str, object] = dict(zip(names, row[:-1], strict=True))
    enums = {
        "book": RiskBook,
        "venue_id": VenueId,
        "scope_venue_id": VenueId,
        "venue": ContractVenue,
        "family": ContractFamily,
    }
    for name, value in tuple(values.items()):
        if value is None:
            continue
        if name in cls.money_fields:
            if type(value) is not str:
                raise RepositoryError("DECIMAL_COLUMN_CHANGED")
            if money_codec is None:
                amount = Decimal(value)
                canonical_bytes(amount)
                if decimal_text(amount) != value:
                    raise RepositoryError("DECIMAL_COLUMN_NOT_CANONICAL")
            else:
                amount = paper_decimal_from_text(value)
            values[name] = amount
        elif name in cls.flag_fields:
            if type(value) is not int or value not in {0, 1}:
                raise RepositoryError("FLAG_COLUMN_CHANGED")
            values[name] = bool(value)
        elif name in enums:
            if type(value) is not str:
                raise RepositoryError("ENUM_COLUMN_CHANGED")
            values[name] = enums[name](value)
    record = cls.model_validate(values, strict=True)
    _codec_record(record, money_codec)
    return record, row[-1]


def load_row[R: Record](
    handle: WriterConnection | ReaderConnection,
    cls: type[R],
    key: tuple[SqlValue, ...],
    clock: Clock,
    *,
    verify_effect: bool = True,
    money_codec: PaperMoneyCodec | None = None,
) -> R | None:
    """Read a row under a verified explicit version or the original legacy codec.

    The default verified path refuses marked rows without an explicit context.
    verify_effect=False with the default context is deliberately an unverified
    legacy <=40 read: it does not inspect audit/version or gain400 permission.
    """
    validate_class_home(handle, cls)
    _codec_class(cls, money_codec)
    table, primary, _ = ROW_TABLES[cls]
    if len(primary) != len(key):
        raise RepositoryError("ROW_KEY_REFUSED")
    columns = tuple(column_map(cls).values())
    sql = (
        "SELECT "  # noqa: S608 - identifiers are fixed source constants; values are bound
        + ",".join('"' + name + '"' for name in columns)
        + ',audit_seq FROM "'
        + table
        + '" WHERE '
        + " AND ".join('"' + name + '"=?' for name in primary)
    )
    if isinstance(handle, WriterConnection):
        admit_raw_read(
            handle,
            lambda: (
                size
                for row in handle.query(
                    "SELECT "  # noqa: S608 -- Original model/table constants; bound key values.
                    + ",".join(
                        'COALESCE(length(CAST("' + name + '" AS BLOB)),0)'
                        for name in (*columns, "audit_seq")
                    )
                    + ' FROM "'
                    + table
                    + '" WHERE '
                    + " AND ".join('"' + name + '"=?' for name in primary),
                    key,
                )
                for size in row
            ),
        )
    rows = handle.query(sql, key)
    if not rows:
        return None
    if len(rows) != 1:
        raise RepositoryError("ROW_KEY_NOT_UNIQUE")
    if len(rows[0]) != len(cls.model_fields) + 1 or type(rows[0][-1]) is not int:
        raise RepositoryError("ROW_SHAPE_CHANGED")
    sequence = rows[0][-1]
    payload = (
        Audit(handle, clock).payload(sequence) if verify_effect or money_codec is not None else {}
    )
    stored = _stored_codec(payload, money_codec)
    record, sequence = _decode(cls, rows[0], money_codec=stored)
    _codec_record(record, money_codec)
    if verify_effect:
        expected_hash = payload.get("effect_hash") if payload.get("table") == table else None
        effects = payload.get("effects")
        if expected_hash is None and isinstance(effects, dict):
            expected_hash = effects.get(effect_key(record, money_codec=stored))
        if expected_hash != effect_hash(record, money_codec=stored):
            raise AuditIntegrityError("MATERIALIZED_EFFECT_CHANGED")
    return record


def outbox_pending(
    writer: WriterConnection,
    clock: Clock,
    context: AuditContext,
    kind: str,
    payload: object,
    audit_sequence: int,
) -> str:
    if type(kind) is not str or not kind or not kind.replace("_", "").isalnum():
        raise RepositoryError("OUTBOX_KIND_REFUSED")
    body = canonical_json(payload)
    digest = hashlib.sha256(body.encode("ascii")).hexdigest()
    event_id = hashlib.sha256(
        canonical_json({"kind": kind, "audit_seq": audit_sequence, "payload_hash": digest}).encode(
            "ascii"
        )
    ).hexdigest()
    sequence = writer.query("SELECT COALESCE(MAX(seq),0)+1 FROM event_outbox")[0][0]
    writer.execute(
        (
            "INSERT INTO event_outbox(seq,event_id,kind,book,venue_id,symbol,t"
            "s_utc_ns,payload_json,payload_hash,audit_seq) VALUES(?,?,?,?,?,?,"
            "?,?,?,?)"
        ),
        (
            sequence,
            event_id,
            kind,
            None if context.book is None else context.book.value,
            None,
            None,
            now(clock),
            body,
            digest,
            audit_sequence,
        ),
    )
    return event_id


def insert_pending(
    writer: WriterConnection,
    record: Record,
    sequence: int,
    *,
    money_codec: PaperMoneyCodec | None = None,
) -> None:
    validate_home(writer, record)
    table = ROW_TABLES[type(record)][0]
    values = sql_values(record, money_codec=money_codec)
    values["audit_seq"] = sequence
    writer.execute(
        'INSERT INTO "'
        + table
        + '"('
        + ",".join('"' + name + '"' for name in values)
        + ") VALUES("
        + ",".join("?" for _ in values)
        + ")",
        tuple(values.values()),
    )


def validate_class_home(handle: WriterConnection | ReaderConnection, cls: type[Record]) -> None:
    if cls not in ROW_TABLES:
        raise RepositoryError("ROW_KIND_REFUSED")
    table = ROW_TABLES[cls][0]
    expected = "paper.db" if table.startswith("paper_") else "core.db"
    if handle.settings.path.name != expected:
        raise RepositoryError("ROW_DATABASE_HOME_REFUSED")


def validate_home(handle: WriterConnection | ReaderConnection, record: Record) -> None:
    validate_class_home(handle, type(record))


def revision_of(record: Record) -> int:
    value = vars(record).get("revision")
    if type(value) is not int or value < 1:
        raise RepositoryError("ROW_REVISION_REQUIRED")
    return value


def replace_pending(
    writer: WriterConnection,
    record: Record,
    previous: Record,
    clock: Clock,
    context: AuditContext,
    action: str,
    *,
    money_codec: PaperMoneyCodec | None = None,
) -> int:
    validate_home(writer, record)
    table, primary, append_only = ROW_TABLES[type(record)]
    if append_only or type(previous) is not type(record):
        raise RepositoryError("ROW_UPDATE_KIND_REFUSED")
    if revision_of(record) != revision_of(previous) + 1:
        raise RepositoryError("ROW_UPDATE_SUCCESSOR_REFUSED")
    values = sql_values(record, money_codec=money_codec)
    key = tuple(values[name] for name in primary)
    payload: dict[str, object] = {
        "table": table,
        "key": key,
        "after": record_plain(record, money_codec=money_codec),
        "effect_hash": effect_hash(record, money_codec=money_codec),
        "before_hash": effect_hash(previous, money_codec=money_codec),
    }
    head = Audit(writer, clock).append_pending(action, codec_payload(payload, money_codec), context)
    changed = {name: value for name, value in values.items() if name not in primary}
    changed["audit_seq"] = head.sequence
    result = writer.execute(
        'UPDATE "'  # noqa: S608 - identifiers are fixed source constants; values are bound
        + table
        + '" SET '
        + ",".join('"' + name + '"=?' for name in changed)
        + " WHERE "
        + " AND ".join('"' + name + '"=?' for name in primary)
        + " AND revision=?",
        (*changed.values(), *key, revision_of(previous)),
    )
    if result.rowcount != 1:
        raise RepositoryConflictError("CAS_LOST")
    return head.sequence


class Repository:
    def __init__(
        self,
        owner: WriterThread,
        context: AuditContext,
        *,
        money_codec: PaperMoneyCodec | None = None,
    ) -> None:
        marker = _codec_marker(money_codec)
        if marker is not None and (
            context.book is not RiskBook.PAPER or owner.settings.path.name != "paper.db"
        ):
            raise RepositoryError("PAPER_MONEY_CODEC_HOME_REFUSED")
        self.owner, self.clock, self.context = owner, owner.clock, context
        self.money_codec = money_codec

    def get[R: Record](self, cls: type[R], *key: SqlValue) -> R | None:
        return self.owner.call(
            lambda writer: load_row(writer, cls, key, self.clock, money_codec=self.money_codec)
        )

    def insert[R: Record](self, proposed: R, *, event_kind: str | None) -> R:
        record = native(proposed)
        table, primary, _ = generic_table(record)
        if getattr(record, "book", self.context.book) is not self.context.book:
            raise RepositoryError("ROW_AUDIT_BOOK_REFUSED")
        values = sql_values(record, money_codec=self.money_codec)
        key = tuple(values[name] for name in primary)

        def apply(writer: WriterConnection) -> R:
            require_full(writer)
            with writer.transaction():
                prior = load_row(
                    writer, type(record), key, self.clock, money_codec=self.money_codec
                )
                if prior is not None:
                    if prior != record:
                        raise RepositoryConflictError("ROW_CONTENT_CONFLICT")
                    return prior
                payload: dict[str, object] = {
                    "table": table,
                    "key": key,
                    "after": record_plain(record, money_codec=self.money_codec),
                    "effect_hash": effect_hash(record, money_codec=self.money_codec),
                }
                payload = codec_payload(payload, self.money_codec)
                audit = Audit(writer, self.clock).append_pending(
                    "ROW_INSERT", payload, self.context
                )
                insert_pending(writer, record, audit.sequence, money_codec=self.money_codec)
                if event_kind is not None:
                    outbox_pending(
                        writer, self.clock, self.context, event_kind, payload, audit.sequence
                    )
            return record

        return self.owner.call(apply)

    def replace[R: Record](
        self, proposed: R, *, expected_revision: int, event_kind: str | None
    ) -> R:
        record = native(proposed)
        table, primary, append_only = generic_table(record)
        if getattr(record, "book", self.context.book) is not self.context.book:
            raise RepositoryError("ROW_AUDIT_BOOK_REFUSED")
        if append_only:
            raise RepositoryError("ROW_NOT_MUTABLE_HERE")
        if type(expected_revision) is not int or expected_revision < 1:
            raise RepositoryError("CAS_REVISION_REFUSED")
        if getattr(record, "revision", None) != expected_revision + 1:
            raise RepositoryError("CAS_SUCCESSOR_REFUSED")
        values = sql_values(record, money_codec=self.money_codec)
        key = tuple(values[name] for name in primary)

        def apply(writer: WriterConnection) -> R:
            require_full(writer)
            with writer.transaction():
                validate_home(writer, record)
                prior = load_row(
                    writer, type(record), key, self.clock, money_codec=self.money_codec
                )
                if prior is None:
                    raise RepositoryConflictError("CAS_ROW_MISSING")
                if prior == record:
                    return prior
                payload: dict[str, object] = {
                    "table": table,
                    "key": key,
                    "expected_revision": expected_revision,
                    "before_hash": effect_hash(prior, money_codec=self.money_codec),
                    "after": record_plain(record, money_codec=self.money_codec),
                    "effect_hash": effect_hash(record, money_codec=self.money_codec),
                }
                payload = codec_payload(payload, self.money_codec)
                audit = Audit(writer, self.clock).append_pending(
                    "ROW_REPLACE", payload, self.context
                )
                changed = {name: value for name, value in values.items() if name not in primary}
                changed["audit_seq"] = audit.sequence
                sql = (
                    'UPDATE "'  # noqa: S608 - identifiers are fixed source constants; values are bound
                    + table
                    + '" SET '
                    + ",".join('"' + name + '"=?' for name in changed)
                    + " WHERE "
                    + " AND ".join('"' + name + '"=?' for name in primary)
                    + " AND revision=?"
                )
                result = writer.execute(sql, (*changed.values(), *key, expected_revision))
                if result.rowcount != 1:
                    raise RepositoryConflictError("CAS_LOST")
                if event_kind is not None:
                    outbox_pending(
                        writer, self.clock, self.context, event_kind, payload, audit.sequence
                    )
            return record

        return self.owner.call(apply)
