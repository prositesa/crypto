"""Immutable strategy registration on the original Core FULL writer.

Raw definition bytes stay with their P10 owner format; this repository defines no
strategy grammar or hash preimage. The audited registration binds their full SHA.
Actual registration issuance additionally requires the original P10 definition
and P14 public same-writer RuleVersion source; no caller model substitutes for it.
"""

from __future__ import annotations

import asyncio
import hashlib
from typing import TYPE_CHECKING

from trader.learn.promote.models import INT64_MAX, MAX_DOCUMENT_BYTES
from trader.learn.promote.strategy_registration import (
    StrategyRegistration,
    StrategyRegistrationReceipt,
)
from trader.store.audit_db import AuditContext, AuditIntegrityError, AuditLog
from trader.store.migrate import require_full
from trader.store.writer_thread import WriterThread
from trader_domain.canonical_json import canonical_bytes

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.store.connection import WriterConnection


class StrategyStoreError(ValueError):
    """A native immutable registration or its required original source is unavailable."""


class StrategyCollisionError(StrategyStoreError):
    """An immutable strategy identifier already names different full content."""


class StrategyRepository:
    def __init__(self, owner: WriterThread, *, max_definition_bytes: int) -> None:
        if (
            type(owner) is not WriterThread
            or owner.schema.database_name != "core.db"
            or owner.settings.path.name != "core.db"
        ):
            raise StrategyStoreError("STRATEGY_ORIGINAL_CORE_OWNER_REQUIRED")
        if type(max_definition_bytes) is not int or not 1 <= max_definition_bytes <= INT64_MAX:
            raise StrategyStoreError("STRATEGY_DEFINITION_READ_BOUND_REQUIRED")
        self.owner, self.clock = owner, owner.clock
        self.max_definition_bytes = max_definition_bytes

    def _deadline(self, deadline_ns: int) -> None:
        if type(deadline_ns) is not int or deadline_ns < 0:
            raise StrategyStoreError("STRATEGY_ORIGINAL_DEADLINE_REQUIRED")
        if self.clock.monotonic_ns() >= deadline_ns:
            raise TimeoutError("STRATEGY_ORIGINAL_DEADLINE_ENDED")

    def _owned(self, writer: WriterConnection) -> None:
        if not self.owner.audit_connection_is_owned(writer) or self.owner.clock is not self.clock:
            raise StrategyStoreError("STRATEGY_WRITER_NOT_OWNED")
        require_full(writer)

    def _audit(self, writer: WriterConnection, deadline_ns: int) -> AuditLog:
        return AuditLog(writer, self.clock, abort_check=lambda: self._deadline(deadline_ns))

    async def _run[T](self, operation: Callable[[WriterConnection], T]) -> T:
        # A cancellation does not abandon an already admitted native commit.
        # Keep that single job retained until it completes; immutable lookup can
        # recover its completed result under the same identifier afterwards.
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

    def _read(
        self, writer: WriterConnection, version_id: str, deadline_ns: int
    ) -> tuple[StrategyRegistration, bytes] | None:
        self._deadline(deadline_ns)
        rows = writer.query(
            "SELECT content_sha256,CASE WHEN typeof(definition_bytes)='blob' "
            "AND length(definition_bytes) BETWEEN 1 AND ? THEN definition_bytes END,"
            "CASE WHEN typeof(registration_json)='text' "
            "AND length(CAST(registration_json AS BLOB)) BETWEEN 1 AND ? "
            "THEN registration_json END,audit_seq FROM strategy_version "
            "WHERE strategy_version_id=? LIMIT 2",
            (self.max_definition_bytes, MAX_DOCUMENT_BYTES, version_id),
        )
        if not rows:
            return None
        if len(rows) != 1:
            raise AuditIntegrityError("STRATEGY_REGISTRATION_NOT_UNIQUE")
        digest, definition, raw, sequence = rows[0]
        if type(definition) is not bytes:
            raise StrategyStoreError("STRATEGY_DEFINITION_SIZE_OR_STORAGE_REFUSED")
        if type(raw) is not str:
            raise StrategyStoreError("STRATEGY_METADATA_SIZE_OR_STORAGE_REFUSED")
        registration = StrategyRegistration.from_bytes(raw.encode("ascii"))
        if (
            registration.strategy_version_id != version_id
            or type(sequence) is not int
            or registration.audit_sequence != sequence
            or registration.content_sha256 != digest
        ):
            raise AuditIntegrityError("STRATEGY_REGISTRATION_IDENTITY_MISMATCH")
        self._deadline(deadline_ns)
        if hashlib.sha256(definition).hexdigest() != registration.content_sha256:
            raise AuditIntegrityError("STRATEGY_DEFINITION_FULL_HASH_MISMATCH")
        original = self._audit(writer, deadline_ns).payload(sequence).get("strategy_registration")
        if canonical_bytes(original) != registration.canonical_bytes():
            raise AuditIntegrityError("STRATEGY_REGISTRATION_ORIGINAL_MISMATCH")
        source = registration.rule_source
        header = writer.query(
            "SELECT ts_utc_ns FROM audit_log WHERE seq=? AND database_name=? "
            "AND row_hash=? LIMIT 1",
            (source.original_audit_sequence, source.database_name, source.original_record_hash),
        )
        if header != [(source.original_utc_ns,)]:
            raise AuditIntegrityError("STRATEGY_RULE_SOURCE_ORIGINAL_MISMATCH")
        self._deadline(deadline_ns)
        return registration, definition

    def read_pending(
        self, writer: WriterConnection, *, version_id: str, deadline_ns: int
    ) -> StrategyRegistrationReceipt | None:
        """Public native read within the caller's existing original FULL transaction."""
        self._deadline(deadline_ns)
        self._owned(writer)
        if not writer.transaction_active:
            raise StrategyStoreError("STRATEGY_ORIGINAL_TRANSACTION_REQUIRED")
        self._audit(writer, deadline_ns).verify_new()
        stored = self._read(writer, version_id, deadline_ns)
        self._deadline(deadline_ns)
        if stored is None:
            return None
        return StrategyRegistrationReceipt(*stored)

    def _persist_pending(
        self,
        writer: WriterConnection,
        registration: StrategyRegistration,
        definition: bytes,
        deadline_ns: int,
    ) -> None:
        """The registrar's one native unit; original sources are bound before this call."""
        self._deadline(deadline_ns)
        self._owned(writer)
        if not writer.transaction_active:
            raise StrategyStoreError("STRATEGY_ORIGINAL_TRANSACTION_REQUIRED")
        if type(definition) is not bytes or not 0 < len(definition) <= self.max_definition_bytes:
            raise StrategyStoreError("STRATEGY_DEFINITION_SIZE_OR_STORAGE_REFUSED")
        if hashlib.sha256(definition).hexdigest() != registration.content_sha256:
            raise AuditIntegrityError("STRATEGY_DEFINITION_FULL_HASH_MISMATCH")
        metadata = registration.canonical_bytes()
        audit = self._audit(writer, deadline_ns).append_pending(
            "STRATEGY_REGISTERED",
            {"strategy_registration": registration.model_dump(mode="python")},
            AuditContext("SYSTEM", "StrategyRegistrar"),
            input_ref=registration.strategy_version_id,
        )
        if audit.sequence != registration.audit_sequence:
            raise AuditIntegrityError("STRATEGY_REGISTRATION_AUDIT_SEQUENCE_MISMATCH")
        writer.execute(
            "INSERT INTO strategy_version(strategy_version_id,content_sha256,definition_bytes,"
            "registration_json,audit_seq) VALUES(?,?,?,?,?)",
            (
                registration.strategy_version_id,
                registration.content_sha256,
                definition,
                metadata.decode("ascii"),
                audit.sequence,
            ),
        )
        self._deadline(deadline_ns)

    async def read(
        self, version_id: str, *, deadline_ns: int
    ) -> StrategyRegistrationReceipt | None:
        """Read exact stored content; a missing registration remains missing."""

        def operation(writer: WriterConnection) -> StrategyRegistrationReceipt | None:
            self._deadline(deadline_ns)
            self._owned(writer)
            with writer.transaction():
                return self.read_pending(writer, version_id=version_id, deadline_ns=deadline_ns)

        return await self._run(operation)
