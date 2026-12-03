"""Original Core FULL publication of native per-version/book/account use DATA.

This is the one P16 assignment source. Its original registration and stage are
joined before publication; neither a caller intent nor an assignment grants Risk.
No writer, queue, strategy definition or financial publication is created here.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import TYPE_CHECKING

from trader.store.audit_db import AuditContext, AuditHead, AuditIntegrityError, AuditLog
from trader.store.migrate import require_full
from trader_domain.canonical_json import canonical_bytes
from trader_domain.promotion_mode import StageUseSnapshot
from trader_domain.promotion_version_use import (
    VersionUseKey,
    VersionUseReference,
    VersionUseRegistration,
    VersionUseRequest,
)

if TYPE_CHECKING:
    from collections.abc import Callable
    from contextlib import AbstractContextManager

    from trader.store.connection import WriterConnection
    from trader.store.repos.promotion import PromotionRepository
    from trader.store.repos.strategy import StrategyRepository

ASSIGNMENT_ACTION = "PROMOTION_VERSION_USE_ASSIGNED"
_CONTEXT = AuditContext("SYSTEM", "PromotionVersionUse")


class VersionUseStoreError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class VersionUseUnavailable:
    reason: str


@dataclass(frozen=True, slots=True)
class StoredVersionUse:
    registration: VersionUseRegistration
    audit: AuditHead
    payload_sha256: str
    recorded_utc_ns: int

    @property
    def reference(self) -> VersionUseReference:
        return VersionUseReference(
            key=self.registration.request.key,
            audit_sequence=self.audit.sequence,
            payload_sha256=self.payload_sha256,
        )


class PromotionVersionUseRepository:
    def __init__(
        self,
        promotions: PromotionRepository,
        strategies: StrategyRepository,
        *,
        max_record_bytes: int,
        max_audit_rows: int,
        max_audit_bytes: int,
    ) -> None:
        if promotions.owner is not strategies.owner or promotions.clock is not strategies.clock:
            raise VersionUseStoreError("VERSION_USE_ORIGINAL_CORE_OWNER_REQUIRED")
        if any(
            type(bound) is not int or bound < 1
            for bound in (max_record_bytes, max_audit_rows, max_audit_bytes)
        ):
            raise VersionUseStoreError("VERSION_USE_READ_ALLOCATIONS_REQUIRED")
        self.promotions, self.strategies = promotions, strategies
        self.owner, self.clock = promotions.owner, promotions.clock
        self.max_record_bytes = max_record_bytes
        self.max_audit_rows, self.max_audit_bytes = max_audit_rows, max_audit_bytes

    def _deadline(self, deadline_ns: int) -> None:
        if type(deadline_ns) is not int or deadline_ns < 0:
            raise VersionUseStoreError("VERSION_USE_ORIGINAL_DEADLINE_REQUIRED")
        if self.clock.monotonic_ns() >= deadline_ns:
            raise TimeoutError("VERSION_USE_DEADLINE_ENDED")

    def _check(self, writer: WriterConnection, deadline_ns: int) -> None:
        writer.check_read_budget()
        self._deadline(deadline_ns)

    def _owned(self, writer: WriterConnection, deadline_ns: int) -> None:
        self._check(writer, deadline_ns)
        if not self.owner.audit_connection_is_owned(writer) or not writer.transaction_active:
            raise VersionUseStoreError("VERSION_USE_ORIGINAL_CALLER_FULL_REQUIRED")
        require_full(writer)

    def _budget(self, writer: WriterConnection, deadline_ns: int) -> AbstractContextManager[None]:
        if writer._active_read_budget() is not None:  # noqa: SLF001 -- Narrow, never retire the caller's physical SQL lease.
            return writer.narrow_read_budget(lambda: self._deadline(deadline_ns))
        return writer.read_budget(lambda: self._deadline(deadline_ns))

    def _audit(self, writer: WriterConnection, deadline_ns: int) -> AuditLog:
        return AuditLog(writer, self.clock, abort_check=lambda: self._check(writer, deadline_ns))

    def _prefix(self, writer: WriterConnection, deadline_ns: int) -> None:
        ((rows, size),) = writer.query(
            "SELECT COUNT(*),COALESCE(SUM(length(CAST(payload_json AS BLOB))),0) FROM audit_log"
        )
        if type(rows) is not int or type(size) is not int or min(rows, size) < 0:
            raise AuditIntegrityError("VERSION_USE_ORIGINAL_AUDIT_SIZE_REQUIRED")
        if rows > self.max_audit_rows or size > self.max_audit_bytes:
            raise VersionUseStoreError("VERSION_USE_AUDIT_ALLOCATION_LIMIT")
        self._audit(writer, deadline_ns).verify_new()

    def _stored(
        self, writer: WriterConnection, sequence: int, deadline_ns: int
    ) -> StoredVersionUse | None:
        rows = writer.query(
            "SELECT action,actor,component,input_ref,row_hash,payload_hash,ts_utc_ns,"
            "CASE WHEN typeof(payload_json)='text' AND length(CAST(payload_json AS BLOB)) "
            "BETWEEN 1 AND ? THEN payload_json END FROM audit_log WHERE seq=? LIMIT 1",
            (self.max_record_bytes, sequence),
        )
        if not rows or rows[0][0] != ASSIGNMENT_ACTION:
            return None
        action, actor, component, locator, row_hash, digest, recorded, raw = rows[0]
        if (
            (action, actor, component) != (ASSIGNMENT_ACTION, "SYSTEM", "PromotionVersionUse")
            or type(locator) is not str
            or type(row_hash) is not str
            or type(digest) is not str
            or type(recorded) is not int
            or recorded < 0
            or type(raw) is not str
        ):
            raise AuditIntegrityError("VERSION_USE_ORIGINAL_ASSIGNMENT_REQUIRED")
        payload = self._audit(writer, deadline_ns).payload(sequence)
        if type(payload) is not dict or set(payload) != {"version_use_registration"}:
            raise AuditIntegrityError("VERSION_USE_ORIGINAL_ASSIGNMENT_BODY_REQUIRED")
        registration = VersionUseRegistration.from_bytes(
            canonical_bytes(payload["version_use_registration"])
        )
        if locator != registration.assignment_id or canonical_bytes(payload).decode("ascii") != raw:
            raise AuditIntegrityError("VERSION_USE_ORIGINAL_ASSIGNMENT_BINDING_CHANGED")
        self._check(writer, deadline_ns)
        return StoredVersionUse(
            registration, AuditHead("core.db", sequence, row_hash), digest, recorded
        )

    def read_at_pending(
        self, writer: WriterConnection, *, audit_sequence: int, deadline_ns: int
    ) -> StoredVersionUse | None:
        self._owned(writer, deadline_ns)
        if type(audit_sequence) is not int or not 1 <= audit_sequence <= (1 << 63) - 1:
            raise VersionUseStoreError("VERSION_USE_SPECIFIC_AUDIT_REQUIRED")
        with self._budget(writer, deadline_ns):
            self._prefix(writer, deadline_ns)
            return self._stored(writer, audit_sequence, deadline_ns)

    def _existing(
        self, writer: WriterConnection, key: VersionUseKey, deadline_ns: int
    ) -> StoredVersionUse | None:
        rows = writer.query(
            "SELECT seq FROM audit_log WHERE action=? AND input_ref=? ORDER BY seq DESC LIMIT 1",
            (ASSIGNMENT_ACTION, key.assignment_id),
        )
        if not rows:
            return None
        sequence = rows[0][0]
        if type(sequence) is not int:
            raise AuditIntegrityError("VERSION_USE_ORIGINAL_ASSIGNMENT_SEQUENCE_REQUIRED")
        stored = self._stored(writer, sequence, deadline_ns)
        if stored is None or stored.registration.request.key != key:
            raise AuditIntegrityError("VERSION_USE_ORIGINAL_SCOPE_CHANGED")
        return stored

    def _stage(
        self,
        writer: WriterConnection,
        request: VersionUseRequest,
        source: StageUseSnapshot,
        deadline_ns: int,
    ) -> None:
        key = request.key
        current = self.promotions.capture_pending(
            writer, key.version_id, key.niche_id, deadline_ns=deadline_ns
        )
        state = current.state
        if state is None or (
            source.version_id,
            source.niche_id,
            source.stage,
            source.stage_entered_ns,
            source.revision,
            source.current_niche_revision,
        ) != (
            key.version_id,
            key.niche_id,
            state.stage,
            state.stage_entered_ns,
            current.revision,
            current.niche_revision,
        ):
            raise VersionUseStoreError("VERSION_USE_CURRENT_STAGE_CHANGED")
        rows = writer.query(
            "SELECT s.audit_seq,a.payload_hash,r.record_id FROM promotion_state s "
            "JOIN audit_log a ON a.seq=s.audit_seq "
            "JOIN promotion_record r ON r.audit_seq=s.audit_seq "
            "WHERE s.version_id=? AND s.revision=? LIMIT 1",
            (key.version_id, current.revision),
        )
        if rows != [(source.original_audit_sequence, source.payload_sha256, source.prm_record_id)]:
            raise AuditIntegrityError("VERSION_USE_ORIGINAL_STAGE_SOURCE_CHANGED")

    def register_pending(
        self,
        writer: WriterConnection,
        request: VersionUseRequest,
        *,
        stage_source: StageUseSnapshot,
        deadline_ns: int,
    ) -> StoredVersionUse:
        """Caller owns physical FULL; the returned row becomes durable with its COMMIT."""
        self._owned(writer, deadline_ns)
        with self._budget(writer, deadline_ns):
            self._prefix(writer, deadline_ns)
            self._stage(writer, request, stage_source, deadline_ns)
            native = self.strategies.read_pending(
                writer, version_id=request.key.version_id, deadline_ns=deadline_ns
            )
            if native is None:
                raise VersionUseStoreError("VERSION_USE_NATIVE_REGISTRATION_REQUIRED")
            prior = self._existing(writer, request.key, deadline_ns)
            if prior is not None:
                return prior
            original = native.registration
            ((digest,),) = writer.query(
                "SELECT payload_hash FROM audit_log WHERE seq=? LIMIT 1",
                (original.audit_sequence,),
            )
            if type(digest) is not str:
                raise AuditIntegrityError("VERSION_USE_NATIVE_REGISTRATION_HASH_REQUIRED")
            registration = VersionUseRegistration(
                request=request,
                stage_source=stage_source,
                strategy_audit_sequence=original.audit_sequence,
                strategy_payload_sha256=digest,
                strategy_content_sha256=original.content_sha256,
            )
            payload = {"version_use_registration": registration.model_dump(mode="python")}
            if len(canonical_bytes(payload)) > self.max_record_bytes:
                raise VersionUseStoreError("VERSION_USE_ASSIGNMENT_ALLOCATION_LIMIT")
            self._check(writer, deadline_ns)
        if writer._active_read_budget() is not None:  # noqa: SLF001 -- Do not bypass a caller's original read-only lease.
            raise VersionUseStoreError("VERSION_USE_WRITE_REQUIRES_RETIRED_READ_LEASE")
        receipt = self._audit(writer, deadline_ns).append_pending(
            ASSIGNMENT_ACTION, payload, _CONTEXT, input_ref=registration.assignment_id
        )
        with self._budget(writer, deadline_ns):
            result = self._stored(writer, receipt.sequence, deadline_ns)
        if result is None:
            raise AuditIntegrityError("VERSION_USE_ORIGINAL_APPENDED_ROW_REQUIRED")
        self._check(writer, deadline_ns)
        return result

    async def _run[T](self, operation: Callable[[WriterConnection], T]) -> T:
        task = asyncio.create_task(self.owner.run(operation))
        cancelled = False
        while True:
            try:
                result = await asyncio.shield(task)
            except asyncio.CancelledError:
                if task.cancelled():
                    raise
                cancelled = True
            else:
                if cancelled:
                    raise asyncio.CancelledError
                return result

    async def register(
        self, request: VersionUseRequest, *, deadline_ns: int
    ) -> StoredVersionUse | VersionUseUnavailable:
        self._deadline(deadline_ns)
        original = await self.promotions.stage_assignment(
            request.key.version_id, request.key.niche_id, deadline_ns=deadline_ns
        )
        if original is None:
            self._deadline(deadline_ns)
            return VersionUseUnavailable("ORIGINAL_STAGE_ASSIGNMENT_MISSING")
        source = StageUseSnapshot.model_validate(original.model_dump(mode="python"), strict=True)

        def operation(writer: WriterConnection) -> StoredVersionUse:
            self._deadline(deadline_ns)
            with writer.transaction():
                result = self.register_pending(
                    writer, request, stage_source=source, deadline_ns=deadline_ns
                )
                self._check(writer, deadline_ns)
            return result

        return await self._run(operation)

    async def read_at(self, *, audit_sequence: int, deadline_ns: int) -> StoredVersionUse | None:
        def operation(writer: WriterConnection) -> StoredVersionUse | None:
            self._deadline(deadline_ns)
            with writer.transaction():
                return self.read_at_pending(
                    writer, audit_sequence=audit_sequence, deadline_ns=deadline_ns
                )

        result = await self._run(operation)
        self._deadline(deadline_ns)
        return result
