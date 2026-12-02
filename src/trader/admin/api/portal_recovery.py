"""Read original audited recovery publications with their native cut and deadline."""

from __future__ import annotations

from typing import TYPE_CHECKING, Literal

from pydantic import ValidationError

from trader.store.audit_db import AuditIntegrityError
from trader.store.errors import StoreError
from trader.store.migrate import MigrationError
from trader.store.repos.portal_recovery import (
    PortalRecoveryLimitError,
    PortalRecoveryReadError,
    RecoveryReadCursor,
    RecoveryReadCut,
    RecoveryReadQuery,
)
from trader.store.writer_thread import WriterClosedError
from trader_domain.admin_wire import PORTAL_VERB_SPECS, PortalRefusalCode, PortalVerb
from trader_domain.health_wire import MAX_FRAME_BYTES, WireError
from trader_domain.portal_recovery_wire import (
    RecoveryAuditCutV2,
    RecoveryCursorV2,
    RecoveryObservationRowV2,
    RecoveryReadRefusedV2,
    RecoveryReadReplyV2,
    RecoveryReadRequestV2,
    RecoveryReadResponseV2,
    encode_recovery_reply,
    validate_recovery_response,
)
from trader_domain.recovery_record import RecoveryRecordError, decode_recovery_observation

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.store.repos.portal_recovery import PortalRecoveryRepository, RecoveryReadPage

type _Detail = Literal["SOURCE_UNAVAILABLE", "CURSOR_CHANGED", "LIMIT", "PEER_REFUSED"]
_CURSOR_ERRORS = frozenset(
    {
        "PORTAL_RECOVERY_CUT_UNAVAILABLE",
        "PORTAL_RECOVERY_CUT_CHANGED",
        "PORTAL_RECOVERY_OUTBOX_CUT_CHANGED",
        "PORTAL_RECOVERY_CURSOR_ROW_UNAVAILABLE",
        "PORTAL_RECOVERY_CURSOR_BINDING_CHANGED",
    }
)


def _refused(request: RecoveryReadRequestV2, detail: _Detail) -> RecoveryReadRefusedV2:
    code = {
        "SOURCE_UNAVAILABLE": PortalRefusalCode.UNAVAILABLE,
        "CURSOR_CHANGED": PortalRefusalCode.UNAVAILABLE,
        "LIMIT": PortalRefusalCode.LIMIT,
        "PEER_REFUSED": PortalRefusalCode.PEER_REFUSED,
    }[detail]
    return RecoveryReadRefusedV2(
        v=2,
        request_id=request.request_id,
        verb="refused",
        request_verb="recovery.observations",
        book="PAPER",
        code=code,
        detail=detail,
    )


def _cut(cut: RecoveryReadCut) -> RecoveryAuditCutV2:
    return RecoveryAuditCutV2(
        audit_sequence=cut.audit_sequence,
        row_hash=cut.row_hash,
        outbox_sequence=cut.outbox_sequence,
    )


def _cursor(cursor: RecoveryReadCursor | None) -> RecoveryCursorV2 | None:
    return (
        None
        if cursor is None
        else RecoveryCursorV2(
            cut=_cut(cursor.cut),
            after_outbox_sequence=cursor.after_outbox_sequence,
            after_audit_sequence=cursor.after_audit_sequence,
        )
    )


def _native_query(request: RecoveryReadRequestV2) -> RecoveryReadQuery:
    cursor = request.query.cursor
    return RecoveryReadQuery(
        limit=request.query.limit,
        cursor=None
        if cursor is None
        else RecoveryReadCursor(
            RecoveryReadCut(
                cursor.cut.audit_sequence, cursor.cut.row_hash, cursor.cut.outbox_sequence
            ),
            cursor.after_outbox_sequence,
            cursor.after_audit_sequence,
        ),
    )


def _projection(request: RecoveryReadRequestV2, page: RecoveryReadPage) -> RecoveryReadReplyV2:
    return RecoveryReadReplyV2(
        v=2,
        request_id=request.request_id,
        verb="recovery.observations",
        book="PAPER",
        query=request.query,
        as_of_utc_ns=page.as_of_utc_ns,
        cut=_cut(page.cut),
        rows=tuple(
            RecoveryObservationRowV2(
                outbox_sequence=row.outbox_sequence,
                event_id=row.event_id,
                audit_sequence=row.audit_sequence,
                audit_row_hash=row.audit_row_hash,
                audit_utc_ns=row.audit_utc_ns,
                outbox_utc_ns=row.outbox_utc_ns,
                payload_sha256=row.payload_sha256,
                observation=decode_recovery_observation(row.payload, max_bytes=MAX_FRAME_BYTES),
            )
            for row in page.rows
        ),
        next_cursor=_cursor(page.next_cursor),
    )


class PortalRecoveryReadApi:
    def __init__(
        self,
        repository: PortalRecoveryRepository,
        *,
        integrity: Callable[[str], None] | None = None,
    ) -> None:
        if integrity is not None and not callable(integrity):
            raise TypeError("the original integrity observer must be callable")
        self.repository, self._integrity = repository, integrity
        self._clock = repository.owner.clock

    def _within(self, admitted: int, deadline_ns: int) -> bool:
        finished = self._clock.monotonic_ns()
        return type(finished) is int and admitted <= finished < deadline_ns

    async def handle(
        self, uid: int, request: RecoveryReadRequestV2, *, deadline_ns: int
    ) -> RecoveryReadResponseV2:
        try:
            peers = PORTAL_VERB_SPECS[PortalVerb("recovery.observations")].peers
        except ValueError:
            # A missing shared registration cannot grant access to this new read.
            return _refused(request, "SOURCE_UNAVAILABLE")
        if type(uid) is not int or uid not in peers:
            return _refused(request, "PEER_REFUSED")
        admitted = self._clock.monotonic_ns()
        if (
            type(admitted) is not int
            or admitted < 0
            or type(deadline_ns) is not int
            or not admitted < deadline_ns <= 2**63 - 1
        ):
            return _refused(request, "SOURCE_UNAVAILABLE")
        reply = await self._read(request, deadline_ns=deadline_ns)
        return (
            reply
            if self._within(admitted, deadline_ns)
            else _refused(request, "SOURCE_UNAVAILABLE")
        )

    async def _read(
        self, request: RecoveryReadRequestV2, *, deadline_ns: int
    ) -> RecoveryReadResponseV2:
        try:
            page = await self.repository.read(_native_query(request), deadline_ns=deadline_ns)
            reply = _projection(request, page)
            validate_recovery_response(request, reply)
        except BaseExceptionGroup as failures:
            if failures.subgroup(AuditIntegrityError) is not None and self._integrity is not None:
                try:
                    self._integrity(request.verb)
                except BaseException as observer_error:  # noqa: BLE001 -- Preserve the original group and observer failure.
                    raise BaseExceptionGroup(
                        "recovery read and integrity observer failures", [failures, observer_error]
                    ) from None
            raise
        except AuditIntegrityError:
            if self._integrity is not None:
                self._integrity(request.verb)
            return _refused(request, "SOURCE_UNAVAILABLE")
        except PortalRecoveryLimitError:
            return _refused(request, "LIMIT")
        except PortalRecoveryReadError as error:
            return _refused(
                request,
                "CURSOR_CHANGED"
                if request.query.cursor is not None and str(error) in _CURSOR_ERRORS
                else "SOURCE_UNAVAILABLE",
            )
        except (
            TimeoutError,
            StoreError,
            MigrationError,
            WriterClosedError,
            ValidationError,
            RecoveryRecordError,
            WireError,
        ):
            return _refused(request, "SOURCE_UNAVAILABLE")
        try:
            encode_recovery_reply(reply)
        except WireError:
            return _refused(request, "LIMIT")
        return reply


class PortalRecoveryDispatcher:
    def __init__(self, api: PortalRecoveryReadApi, *, request_wait_ns: int) -> None:
        if type(request_wait_ns) is not int or not 0 < request_wait_ns <= 2**63 - 1:
            raise ValueError("the original registered finite recovery read wait is required")
        self._api = api
        self._clock = api.repository.owner.clock
        self._wait_ns = request_wait_ns
        self._closed = False

    def close(self) -> None:
        self._closed = True

    async def handle_recovery_v2(
        self, uid: int, request: RecoveryReadRequestV2
    ) -> RecoveryReadResponseV2:
        if self._closed:
            return _refused(request, "SOURCE_UNAVAILABLE")
        admitted = self._clock.monotonic_ns()
        if type(admitted) is not int or admitted < 0:
            return _refused(request, "SOURCE_UNAVAILABLE")
        deadline = admitted + self._wait_ns
        reply = await self._api.handle(uid, request, deadline_ns=deadline)
        finished = self._clock.monotonic_ns()
        if type(finished) is int and admitted <= finished < deadline and not self._closed:
            return reply
        return _refused(request, "SOURCE_UNAVAILABLE")
