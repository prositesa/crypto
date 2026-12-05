"""Actual per-file transactional outbox consumption, at-least-once with cursor CAS."""

from __future__ import annotations

import hashlib
from copy import deepcopy
from dataclasses import dataclass
from typing import TYPE_CHECKING

from trader.store.audit_db import AuditContext, AuditIntegrityError, now
from trader.store.audit_db import AuditLog as Audit
from trader.store.connection import WriterConnection
from trader.store.raw_read_admission import admit_raw_read
from trader.store.repos.base import RepositoryConflictError
from trader_domain.canonical_json import loads_strict
from trader_domain.financial_job_scope import once_by_bytes_detached
from trader_domain.risk_records import JsonObject, canonical_json, plain_object

if TYPE_CHECKING:
    from collections.abc import Iterator

    from trader.store.connection import ReaderConnection
    from trader.store.writer_thread import WriterThread


MAX_EVENT_BATCH = 1000
MAX_CONSUMER_LENGTH = 128


@dataclass(frozen=True, slots=True)
class OutboxEvent:
    sequence: int
    event_id: str
    kind: str
    payload: JsonObject
    audit_sequence: int


def _outbox_payload(body: str) -> tuple[JsonObject, str]:
    raw = body.encode("ascii")

    def parse() -> tuple[JsonObject, str]:
        payload = plain_object(loads_strict(raw))
        if canonical_json(payload) != body:
            raise AuditIntegrityError("OUTBOX_PAYLOAD_CHANGED")
        return payload, hashlib.sha256(raw).hexdigest()

    return once_by_bytes_detached("store.outbox.payload", raw, parse, deepcopy)


def read_events(
    handle: ReaderConnection | WriterConnection, *, after: int, limit: int
) -> tuple[OutboxEvent, ...]:
    if (
        type(after) is not int
        or after < 0
        or type(limit) is not int
        or not 1 <= limit <= MAX_EVENT_BATCH
    ):
        raise ValueError("outbox read bounds refused")
    if isinstance(handle, WriterConnection):
        admit_raw_read(
            handle,
            lambda: (
                size
                for row in handle.query(
                    (
                        "SELECT "
                        'COALESCE(length(CAST("seq" AS BLOB)),0)'
                        ',COALESCE(length(CAST("event_id" AS BLOB)),0)'
                        ',COALESCE(length(CAST("kind" AS BLOB)),0)'
                        ',COALESCE(length(CAST("payload_json" AS BLOB)),0)'
                        ',COALESCE(length(CAST("payload_hash" AS BLOB)),0)'
                        ',COALESCE(length(CAST("audit_seq" AS BLOB)),0)'
                        " FROM event_outbox WHERE seq>? ORDER BY seq LIMIT ?"
                    ),
                    (after, limit),
                )
                for size in row
            ),
        )
    rows = handle.query(
        (
            "SELECT seq,event_id,kind,payload_json,payload_hash,audit_seq FROM"
            " event_outbox WHERE seq>? ORDER BY seq LIMIT ?"
        ),
        (after, limit),
    )
    result = []
    for sequence, event_id, kind, body, digest, audit_seq in rows:
        if (
            type(sequence) is not int
            or type(event_id) is not str
            or type(kind) is not str
            or type(body) is not str
            or type(audit_seq) is not int
        ):
            raise AuditIntegrityError("OUTBOX_ROW_CHANGED")
        payload, actual_digest = _outbox_payload(body)
        if actual_digest != digest:
            raise AuditIntegrityError("OUTBOX_PAYLOAD_CHANGED")
        if (
            hashlib.sha256(
                canonical_json(
                    {"kind": kind, "audit_seq": audit_seq, "payload_hash": digest}
                ).encode("ascii")
            ).hexdigest()
            != event_id
        ):
            raise AuditIntegrityError("OUTBOX_ID_CHANGED")
        if isinstance(handle, WriterConnection):

            def measure_lengths(audit_seq: int = audit_seq) -> Iterator[object]:
                return (
                    size
                    for row in handle.query(
                        (
                            "SELECT "
                            'COALESCE(length(CAST("payload_json" AS BLOB)),0)'
                            " FROM audit_log WHERE seq=?"
                        ),
                        (audit_seq,),
                    )
                    for size in row
                )

            admit_raw_read(handle, measure_lengths)
        audited = handle.query("SELECT payload_json FROM audit_log WHERE seq=?", (audit_seq,))
        if len(audited) != 1 or audited[0][0] != body:
            raise AuditIntegrityError("OUTBOX_AUDIT_BINDING_CHANGED")
        result.append(OutboxEvent(sequence, event_id, kind, payload, audit_seq))
    return tuple(result)


class Outbox:
    def __init__(self, owner: WriterThread) -> None:
        self.owner = owner

    def read(self, *, after: int, limit: int) -> tuple[OutboxEvent, ...]:
        return self.owner.call(lambda writer: read_events(writer, after=after, limit=limit))

    def cursor(self, consumer: str) -> tuple[int, int] | None:
        def read(writer: WriterConnection) -> tuple[int, int] | None:
            rows = writer.query(
                "SELECT last_seq,revision FROM event_cursor WHERE consumer=?", (consumer,)
            )
            if not rows:
                return None
            sequence, revision = rows[0]
            if type(sequence) is not int or type(revision) is not int:
                raise AuditIntegrityError("CURSOR_ROW_CHANGED")
            return sequence, revision

        return self.owner.call(read)

    def acknowledge(
        self, consumer: str, *, through: int, expected_revision: int | None
    ) -> tuple[int, int]:
        if type(consumer) is not str or not consumer or len(consumer) > MAX_CONSUMER_LENGTH:
            raise ValueError("consumer identity refused")
        if (
            type(through) is not int
            or through < 1
            or (
                expected_revision is not None
                and (type(expected_revision) is not int or expected_revision < 1)
            )
        ):
            raise ValueError("cursor bounds refused")

        def write(writer: WriterConnection) -> tuple[int, int]:
            with writer.transaction():
                previous = self.cursor(consumer)
                if previous is not None and previous[0] == through:
                    return previous
                if (previous is None and expected_revision is not None) or (
                    previous is not None and previous[1] != expected_revision
                ):
                    raise RepositoryConflictError("CURSOR_CAS_LOST")
                start = 0 if previous is None else previous[0]
                if through <= start:
                    raise RepositoryConflictError("CURSOR_CANNOT_REGRESS")
                count = writer.query(
                    "SELECT COUNT(*) FROM event_outbox WHERE seq>? AND seq<=?", (start, through)
                )[0][0]
                if count != through - start:
                    raise RepositoryConflictError("CURSOR_CANNOT_SKIP_MISSING_EVENT")
                revision = 1 if previous is None else previous[1] + 1
                head = Audit(writer, self.owner.clock).append_pending(
                    "OUTBOX_ACK",
                    {"consumer": consumer, "through": through, "revision": revision},
                    AuditContext("SYSTEM", "outbox.cursor"),
                )
                if previous is None:
                    writer.execute(
                        (
                            "INSERT INTO event_cursor(consumer,last_seq,revision,ts_utc_ns,aud"
                            "it_seq) VALUES(?,?,?,?,?)"
                        ),
                        (consumer, through, revision, now(self.owner.clock), head.sequence),
                    )
                else:
                    result = writer.execute(
                        (
                            "UPDATE event_cursor SET last_seq=?,revision=?,ts_utc_ns=?,audit_s"
                            "eq=? WHERE consumer=? AND revision=?"
                        ),
                        (
                            through,
                            revision,
                            now(self.owner.clock),
                            head.sequence,
                            consumer,
                            expected_revision,
                        ),
                    )
                    if result.rowcount != 1:
                        raise RepositoryConflictError("CURSOR_CAS_LOST")
                return through, revision

        return self.owner.call(write)
