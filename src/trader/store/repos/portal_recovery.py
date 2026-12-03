"""Bounded original Core recovery publications, without decoding Sys-layer DATA.

An empty page means only that this verified publication list is empty. The two
native cuts are pagination facts, never a recovery epoch, S11 receipt or readiness.
Source byte bounds precede native body decoding; a future transport must still
check its complete encoded frame, including its own envelope.
"""

from __future__ import annotations

import asyncio
from dataclasses import asdict, dataclass
from typing import TYPE_CHECKING, Final

from trader.store.audit_db import AuditIntegrityError, AuditLog, now
from trader.store.repos.events import read_events
from trader.store.writer_thread import WriterThread
from trader_domain.canonical_json import canonical_bytes
from trader_domain.health_wire import MAX_FRAME_BYTES
from trader_domain.portal_account_wire import ACCOUNT_PAGE_MAX
from trader_domain.risk_records import GENESIS_HASH, HASH_HEX_CHARS

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.store.connection import ReaderConnection

_KIND: Final = "RECOVERY_OBSERVATION"
_MAX_INT: Final = 2**63 - 1
RECOVERY_PAGE_MAX: Final = ACCOUNT_PAGE_MAX


class PortalRecoveryReadError(ValueError):
    """The original read owner, request or continuation is unavailable."""


class PortalRecoveryLimitError(PortalRecoveryReadError):
    """The complete requested source page exceeds its bound; nothing is truncated."""


def _nat(value: int) -> bool:
    return type(value) is int and 0 <= value <= _MAX_INT


def _hash(value: str) -> bool:
    return (
        type(value) is str
        and len(value) == HASH_HEX_CHARS
        and not set(value) - set("0123456789abcdef")
    )


@dataclass(frozen=True, slots=True)
class RecoveryReadCut:
    audit_sequence: int
    row_hash: str
    outbox_sequence: int

    def __post_init__(self) -> None:
        if (
            not _nat(self.audit_sequence)
            or not _nat(self.outbox_sequence)
            or not _hash(self.row_hash)
            or (self.audit_sequence == 0 and self.row_hash != GENESIS_HASH)
            or (self.audit_sequence == 0 and self.outbox_sequence != 0)
        ):
            raise PortalRecoveryReadError("PORTAL_RECOVERY_CUT_REFUSED")


@dataclass(frozen=True, slots=True)
class RecoveryReadCursor:
    cut: RecoveryReadCut
    after_outbox_sequence: int
    after_audit_sequence: int

    def __post_init__(self) -> None:
        if (
            type(self.cut) is not RecoveryReadCut
            or not _nat(self.after_outbox_sequence)
            or not 0 < self.after_outbox_sequence <= self.cut.outbox_sequence
            or not _nat(self.after_audit_sequence)
            or not 0 < self.after_audit_sequence <= self.cut.audit_sequence
        ):
            raise PortalRecoveryReadError("PORTAL_RECOVERY_CURSOR_REFUSED")


@dataclass(frozen=True, slots=True)
class RecoveryReadQuery:
    limit: int = RECOVERY_PAGE_MAX
    cursor: RecoveryReadCursor | None = None

    def __post_init__(self) -> None:
        if type(self.limit) is not int or not 1 <= self.limit <= RECOVERY_PAGE_MAX:
            raise PortalRecoveryReadError("PORTAL_RECOVERY_LIMIT_REFUSED")
        if self.cursor is not None and type(self.cursor) is not RecoveryReadCursor:
            raise PortalRecoveryReadError("PORTAL_RECOVERY_QUERY_CURSOR_REFUSED")


@dataclass(frozen=True, slots=True)
class RecoveryPublication:
    outbox_sequence: int
    event_id: str
    audit_sequence: int
    audit_row_hash: str
    audit_utc_ns: int
    outbox_utc_ns: int
    payload_sha256: str
    payload: bytes


@dataclass(frozen=True, slots=True)
class RecoveryReadPage:
    as_of_utc_ns: int
    cut: RecoveryReadCut
    rows: tuple[RecoveryPublication, ...]
    next_cursor: RecoveryReadCursor | None


@dataclass(frozen=True, slots=True)
class _Metadata:
    sequence: int
    event_id: str
    audit_sequence: int
    audit_hash: str
    audit_utc_ns: int
    outbox_utc_ns: int
    payload_hash: str
    payload_bytes: int


def _metadata(values: tuple[object, ...], cut: RecoveryReadCut) -> _Metadata:
    sequence, event, audit_seq, digest, audit_at, outbox_at, payload_hash, size, *context = values
    if (
        not isinstance(sequence, int)
        or not _nat(sequence)
        or not 0 < sequence <= cut.outbox_sequence
        or not isinstance(audit_seq, int)
        or not _nat(audit_seq)
        or not 0 < audit_seq <= cut.audit_sequence
        or not isinstance(event, str)
        or not _hash(event)
        or not isinstance(digest, str)
        or not _hash(digest)
        or not isinstance(payload_hash, str)
        or not _hash(payload_hash)
        or not isinstance(audit_at, int)
        or not _nat(audit_at)
        or not isinstance(outbox_at, int)
        or not _nat(outbox_at)
        or type(size) is not int
        or size <= 0
        or context
        != [
            _KIND,
            "PAPER",
            None,
            None,
            "Core",
            "recovery",
            "PAPER",
            _KIND,
            None,
            None,
            None,
            None,
            None,
            None,
            None,
            None,
        ]
    ):
        raise AuditIntegrityError("PORTAL_RECOVERY_PUBLICATION_CONTEXT_CHANGED")
    return _Metadata(sequence, event, audit_seq, digest, audit_at, outbox_at, payload_hash, size)


_SELECT: Final = (
    "SELECT e.seq,e.event_id,e.audit_seq,a.row_hash,a.ts_utc_ns,e.ts_utc_ns,"
    "e.payload_hash,length(CAST(e.payload_json AS BLOB)),e.kind,e.book,e.venue_id,e.symbol,"
    "a.actor,a.component,a.book,a.action,a.user,a.ai_provider,a.ai_model,a.input_ref,"
    "a.decision,a.risk_result,a.execution_result,a.risk_record_hash "
    "FROM event_outbox AS e LEFT JOIN audit_log AS a ON a.seq=e.audit_seq "
)


async def _settled[T](task: asyncio.Task[T]) -> T:
    try:
        return await asyncio.shield(task)
    except asyncio.CancelledError as cancelled:
        # Keep the SAME admitted task alive until its original physical cleanup.
        while not task.done():
            try:
                await asyncio.shield(task)
            except asyncio.CancelledError:
                continue
            except BaseException:  # noqa: BLE001 -- Retrieve every exact child error below.
                break
        try:
            task.result()
        except asyncio.CancelledError:
            raise cancelled from None
        except BaseException as error:  # noqa: BLE001 -- Preserve original cancellation and late failure.
            raise BaseExceptionGroup(
                "recovery read cancellation and original snapshot failure", [cancelled, error]
            ) from None
        raise


class PortalRecoveryRepository:
    def __init__(self, owner: WriterThread, *, timeout_ms: int) -> None:
        if (
            type(owner) is not WriterThread
            or owner.settings.path.name != "core.db"
            or owner.schema.database_name != "core.db"
            or type(timeout_ms) is not int
            or not 0 < timeout_ms <= _MAX_INT
        ):
            raise PortalRecoveryReadError("PORTAL_RECOVERY_CORE_OWNER_AND_WAIT_REQUIRED")
        self.owner, self._clock, self._timeout_ms = owner, owner.clock, timeout_ms

    def _deadline(self, deadline_ns: int) -> None:
        moment = self._clock.monotonic_ns()
        if (
            not _nat(deadline_ns)
            or not _nat(moment)
            or self.owner.closed
            or self.owner.clock is not self._clock
            or moment >= deadline_ns
        ):
            raise TimeoutError("PORTAL_RECOVERY_ORIGINAL_DEADLINE_EXPIRED")

    @staticmethod
    def _cut(
        reader: ReaderConnection, audit: AuditLog, query: RecoveryReadQuery
    ) -> RecoveryReadCut:
        head = audit.verify_new()
        tip = reader.query("SELECT COALESCE(MAX(seq),0) FROM event_outbox")[0][0]
        if type(tip) is not int or not _nat(tip):
            raise AuditIntegrityError("PORTAL_RECOVERY_OUTBOX_HEAD_CHANGED")
        current = RecoveryReadCut(head.sequence, head.row_hash, tip)
        if query.cursor is None:
            return current
        cut = query.cursor.cut
        if cut.audit_sequence > head.sequence or cut.outbox_sequence > tip:
            raise PortalRecoveryReadError("PORTAL_RECOVERY_CUT_UNAVAILABLE")
        original = (
            [(GENESIS_HASH,)]
            if cut.audit_sequence == 0
            else reader.query("SELECT row_hash FROM audit_log WHERE seq=?", (cut.audit_sequence,))
        )
        if original != [(cut.row_hash,)]:
            raise PortalRecoveryReadError("PORTAL_RECOVERY_CUT_CHANGED")
        if cut.outbox_sequence:
            boundary = reader.query(
                "SELECT audit_seq FROM event_outbox WHERE seq=?", (cut.outbox_sequence,)
            )
            if (
                len(boundary) != 1
                or type(boundary[0][0]) is not int
                or not 0 < boundary[0][0] <= cut.audit_sequence
            ):
                raise PortalRecoveryReadError("PORTAL_RECOVERY_OUTBOX_CUT_CHANGED")
        return cut

    @staticmethod
    def _load(reader: ReaderConnection, meta: _Metadata) -> RecoveryPublication:
        events = read_events(reader, after=meta.sequence - 1, limit=1)
        if len(events) != 1:
            raise AuditIntegrityError("PORTAL_RECOVERY_OUTBOX_MISSING")
        event = events[0]
        if (
            event.sequence != meta.sequence
            or event.event_id != meta.event_id
            or event.kind != _KIND
            or event.audit_sequence != meta.audit_sequence
        ):
            raise AuditIntegrityError("PORTAL_RECOVERY_OUTBOX_ASSOCIATION_CHANGED")
        # read_events already proved that these canonical bytes are the exact stored body.
        payload = canonical_bytes(event.payload)
        if len(payload) != meta.payload_bytes:
            raise AuditIntegrityError("PORTAL_RECOVERY_PAYLOAD_SIZE_CHANGED")
        return RecoveryPublication(
            meta.sequence,
            meta.event_id,
            meta.audit_sequence,
            meta.audit_hash,
            meta.audit_utc_ns,
            meta.outbox_utc_ns,
            meta.payload_hash,
            payload,
        )

    async def read(self, query: RecoveryReadQuery, *, deadline_ns: int) -> RecoveryReadPage:
        if type(query) is not RecoveryReadQuery:
            raise PortalRecoveryReadError("PORTAL_RECOVERY_QUERY_REFUSED")
        self._deadline(deadline_ns)

        def read(reader: ReaderConnection, original_check: Callable[[], None]) -> RecoveryReadPage:
            def check() -> None:
                original_check()
                self._deadline(deadline_ns)

            check()
            if reader.settings != self.owner.settings:
                raise PortalRecoveryReadError("PORTAL_RECOVERY_ORIGINAL_OWNER_CHANGED")
            audit = AuditLog(reader, self._clock, abort_check=check)
            cut = self._cut(reader, audit, query)
            check()
            after = 0
            if query.cursor is not None:
                cursor = query.cursor
                anchor = reader.query(_SELECT + "WHERE e.seq=?", (cursor.after_outbox_sequence,))
                if len(anchor) != 1:
                    raise PortalRecoveryReadError("PORTAL_RECOVERY_CURSOR_ROW_UNAVAILABLE")
                meta = _metadata(anchor[0], cut)
                if meta.audit_sequence != cursor.after_audit_sequence:
                    raise PortalRecoveryReadError("PORTAL_RECOVERY_CURSOR_BINDING_CHANGED")
                if meta.payload_bytes > MAX_FRAME_BYTES:
                    raise PortalRecoveryLimitError("PORTAL_RECOVERY_LIMIT")
                self._load(reader, meta)
                check()
                after = cursor.after_outbox_sequence
            selected = reader.query(
                _SELECT + "WHERE e.kind=? AND e.seq>? AND e.seq<=? AND e.audit_seq<=? "
                "ORDER BY e.seq LIMIT ?",
                (_KIND, after, cut.outbox_sequence, cut.audit_sequence, query.limit + 1),
            )
            check()
            metadata = tuple(_metadata(row, cut) for row in selected[: query.limit])
            continuation = None
            if len(selected) > query.limit:
                last = metadata[-1]
                continuation = RecoveryReadCursor(cut, last.sequence, last.audit_sequence)
            at = now(self._clock)
            # Charge actual native reference metadata plus stored payload byte lengths.
            # This is a source-page bound, not an invented future transport envelope.
            reference_bytes = canonical_bytes(
                {
                    "as_of_utc_ns": at,
                    "cut": asdict(cut),
                    "rows": tuple(asdict(row) for row in metadata),
                    "next_cursor": None if continuation is None else asdict(continuation),
                }
            )
            if len(reference_bytes) + sum(row.payload_bytes for row in metadata) > MAX_FRAME_BYTES:
                raise PortalRecoveryLimitError("PORTAL_RECOVERY_LIMIT")
            rows = []
            for meta in metadata:
                check()
                rows.append(self._load(reader, meta))
                check()
            page = RecoveryReadPage(at, cut, tuple(rows), continuation)
            check()
            return page

        task = asyncio.create_task(
            self.owner.read_snapshot(
                read, timeout_ms=self._timeout_ms, not_after_ns=deadline_ns
            ),
            name="portal-recovery-original-snapshot",
        )
        result = await _settled(task)
        self._deadline(deadline_ns)
        return result
