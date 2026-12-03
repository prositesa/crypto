"""Immutable strategy registration on the original Core FULL writer.

Raw definition bytes stay with their P10 owner format; this repository defines no
strategy grammar or hash preimage. The audited registration binds their full SHA.
Actual registration issuance additionally requires the original P10 definition
and P14 public same-writer RuleVersion source; no caller model substitutes for it.
"""

from __future__ import annotations

import asyncio
import hashlib
from dataclasses import dataclass
from typing import TYPE_CHECKING

from trader.store.audit_db import AuditContext, AuditIntegrityError, AuditLog
from trader.store.migrate import require_full
from trader.store.repos.learn_adapt import LearnAdaptRepository
from trader.store.writer_thread import WriterThread
from trader_domain.canonical_json import canonical_bytes, canonical_sha256
from trader_domain.learn_adapt import RuleVersion
from trader_domain.promotion_catalogue_port import CatalogueBudgetError
from trader_domain.promotion_models import INT64_MAX, MAX_DOCUMENT_BYTES
from trader_domain.strategy_registration import (
    RegisteredRuleSource,
    StrategyRegistration,
    StrategyRegistrationReceipt,
)

if TYPE_CHECKING:
    from collections.abc import Callable
    from contextlib import AbstractContextManager

    from trader.store.connection import WriterConnection
    from trader_domain.strategy_definition import CodeRuleDefinition


class StrategyStoreError(ValueError):
    """A native immutable registration or its required original source is unavailable."""


class StrategyCollisionError(StrategyStoreError):
    """An immutable strategy identifier already names different full content."""


@dataclass(frozen=True, slots=True)
class _RegistrationContent:
    definition: CodeRuleDefinition
    body: bytes
    sha256: str
    version_id: str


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
        return AuditLog(writer, self.clock, abort_check=lambda: self._check(writer, deadline_ns))

    def _check(self, writer: WriterConnection, deadline_ns: int) -> None:
        writer.check_read_budget()
        self._deadline(deadline_ns)

    def _read_budget(
        self, writer: WriterConnection, deadline_ns: int
    ) -> AbstractContextManager[None]:
        # Reuse an original caller's physical lease instead of replacing it.
        if writer._active_read_budget() is not None:  # noqa: SLF001 -- Same Writer lease, as in the original RuleVersion reader.
            return writer.narrow_read_budget(lambda: self._deadline(deadline_ns))
        return writer.read_budget(lambda: self._deadline(deadline_ns))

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
        # The metadata's envelope has one fixed member. Bound its original SQL
        # allocation before AuditLog decodes it, retaining that original decoder.
        bound = MAX_DOCUMENT_BYTES + len(b'{"strategy_registration":}')
        envelope = writer.query(
            "SELECT length(CAST(payload_json AS BLOB)) FROM audit_log "
            "WHERE seq=? AND action='STRATEGY_REGISTERED' LIMIT 1",
            (sequence,),
        )
        if not envelope or type(envelope[0][0]) is not int or not 0 < envelope[0][0] <= bound:
            raise AuditIntegrityError("STRATEGY_REGISTRATION_ORIGINAL_SIZE_OR_ACTION_REFUSED")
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
        with self._read_budget(writer, deadline_ns):
            self._audit(writer, deadline_ns).verify_new()
            stored = self._read(writer, version_id, deadline_ns)
            self._check(writer, deadline_ns)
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

    def _content(self, definition: CodeRuleDefinition, deadline_ns: int) -> _RegistrationContent:
        self._deadline(deadline_ns)
        body = definition.content_bytes()
        if type(body) is not bytes or not 0 < len(body) <= self.max_definition_bytes:
            raise StrategyStoreError("STRATEGY_DEFINITION_SIZE_OR_STORAGE_REFUSED")
        digest = hashlib.sha256(body).hexdigest()
        if digest != definition.content_sha256():
            raise StrategyStoreError("STRATEGY_ORIGINAL_DEFINITION_FULL_HASH_MISMATCH")
        version_id = f"{definition.strategy_id}@v{definition.major}.{definition.minor}#{digest[:8]}"
        self._deadline(deadline_ns)
        return _RegistrationContent(definition, body, digest, version_id)

    @staticmethod
    def _bind_rule(definition: CodeRuleDefinition, rule: RuleVersion) -> None:
        # This is P10's actual numeric-registration hash, not the complete
        # strategy content hash. It binds every declared bound/grid/default;
        # categorical n remains in the separately matched complete params.
        registrations = tuple(spec.model_dump() for spec in definition.param_specs)
        if canonical_sha256(registrations) != rule.spec_hash:
            raise StrategyStoreError("STRATEGY_ORIGINAL_RULE_REGISTRATIONS_MISMATCH")
        # Code availability/side/timeframe are not asserted by a RuleVersion.
        # Bind the remaining fields these actual contracts share.
        shared = (
            "rule_version_id",
            "lineage_id",
            "change_class",
            "objective_ref",
            "setup_ref",
            "universe_ref",
            "hypothesis_ref",
            "risk_plan_ref",
            "invalidation_ref",
        )
        if any(getattr(definition, name) != getattr(rule, name) for name in shared):
            raise StrategyStoreError("STRATEGY_ORIGINAL_RULE_DEFINITION_MISMATCH")
        if definition.param_values != rule.params:
            raise StrategyStoreError("STRATEGY_ORIGINAL_RULE_PARAMETERS_MISMATCH")

    def register_pending(
        self,
        writer: WriterConnection,
        definition: CodeRuleDefinition,
        *,
        adapt_set_id: str,
        parent_strategy_version_id: str | None,
        deadline_ns: int,
    ) -> StrategyRegistrationReceipt:
        """Issue on the caller's original FULL unit, without another job or transaction.

        Only the native reader supplies publication provenance. A new issue needs
        its read lease retired before writing; a caller's existing read lease may
        serve an immutable replay, but is never removed or expanded here.
        """
        self._deadline(deadline_ns)
        self._owned(writer)
        if not writer.transaction_active:
            raise StrategyStoreError("STRATEGY_ORIGINAL_TRANSACTION_REQUIRED")
        content = self._content(definition, deadline_ns)
        with self._read_budget(writer, deadline_ns):
            audit = self._audit(writer, deadline_ns)
            audit.verify_new()
            stored = self._read(writer, content.version_id, deadline_ns)
            if stored is not None:
                registration, body = stored
                if registration.content_sha256 != content.sha256 or body != content.body:
                    raise StrategyCollisionError("STRATEGY_SHORT_ID_FULL_HASH_COLLISION")
                # Identity/content replay returns the original receipt before
                # consulting any later RuleVersion, set, parent or release.
                self._check(writer, deadline_ns)
                return StrategyRegistrationReceipt(registration, body)
            provenance = LearnAdaptRepository(self.owner).rule_version_provenance_pending(
                writer,
                set_id=adapt_set_id,
                rule_id=definition.rule_version_id,
                deadline_ns=deadline_ns,
            )
            if provenance is None:
                raise StrategyStoreError("STRATEGY_ORIGINAL_RULE_PUBLICATION_UNAVAILABLE")
            if provenance.database_name != "core.db":
                raise StrategyStoreError("STRATEGY_ORIGINAL_CORE_SOURCE_REQUIRED")
            rule = RuleVersion.from_bytes(provenance.rule_version_json)
            self._bind_rule(definition, rule)
            if parent_strategy_version_id is not None:
                parent = self._read(writer, parent_strategy_version_id, deadline_ns)
                if parent is None:
                    raise StrategyStoreError("STRATEGY_REGISTERED_PARENT_UNAVAILABLE")
                parent_registration, _ = parent
                if (
                    parent_registration.strategy_id != definition.strategy_id
                    or parent_registration.rule_source.rule_version_id
                    != rule.parent_rule_version_id
                ):
                    raise StrategyStoreError("STRATEGY_ORIGINAL_RULE_PARENT_MISMATCH")
            source = RegisteredRuleSource(
                rule_version_id=provenance.rule_version_id,
                adapt_set_id=provenance.adapt_set_id,
                manifest_sha256=provenance.manifest_sha256,
                original_audit_sequence=provenance.audit_sequence,
                original_record_hash=provenance.audit_record_hash,
                original_utc_ns=provenance.recorded_utc_ns,
                rule_version_sha256=provenance.rule_version_sha256,
                database_name="core.db",
            )
            registration = StrategyRegistration(
                strategy_version_id=content.version_id,
                strategy_id=definition.strategy_id,
                major=definition.major,
                minor=definition.minor,
                content_sha256=content.sha256,
                parent_strategy_version_id=parent_strategy_version_id,
                rule_source=source,
                registered_utc_ns=self.clock.now_utc_ns(),
                origin_stage="LAB",
                audit_sequence=audit.head().sequence + 1,
            )
            self._check(writer, deadline_ns)
        if writer._active_read_budget() is not None:  # noqa: SLF001 -- Never retire the caller's original physical lease to gain writes.
            raise StrategyStoreError("STRATEGY_ISSUANCE_REQUIRES_RETIRED_READ_BUDGET")
        self._persist_pending(writer, registration, content.body, deadline_ns)
        self._deadline(deadline_ns)
        return StrategyRegistrationReceipt(registration, content.body)

    async def register(
        self,
        definition: CodeRuleDefinition,
        *,
        adapt_set_id: str,
        parent_strategy_version_id: str | None,
        deadline_ns: int,
    ) -> StrategyRegistrationReceipt:
        """Mint the native immutable LAB-origin ID from the two original producers.

        The saved receipt is returned only after the original FULL commit. This
        grants no current stage, policy, family, account or trading authority.
        """

        def operation(writer: WriterConnection) -> StrategyRegistrationReceipt:
            self._deadline(deadline_ns)
            self._owned(writer)
            with writer.transaction():
                result = self.register_pending(
                    writer,
                    definition,
                    adapt_set_id=adapt_set_id,
                    parent_strategy_version_id=parent_strategy_version_id,
                    deadline_ns=deadline_ns,
                )
            self._deadline(deadline_ns)
            return result

        return await self._run(operation)

    async def read(
        self, version_id: str, *, deadline_ns: int
    ) -> StrategyRegistrationReceipt | None:
        """Read exact stored content; a missing registration remains missing."""

        def operation(writer: WriterConnection) -> StrategyRegistrationReceipt | None:
            self._deadline(deadline_ns)
            self._owned(writer)
            with writer.transaction():
                result = self.read_pending(writer, version_id=version_id, deadline_ns=deadline_ns)
            self._deadline(deadline_ns)
            return result

        return await self._run(operation)

    def _registration(
        self,
        writer: WriterConnection,
        version_id: str,
        digest: object,
        raw: str,
        sequence: object,
        deadline_ns: int,
    ) -> StrategyRegistration:
        registration = StrategyRegistration.from_bytes(raw.encode("ascii"))
        if (
            registration.strategy_version_id != version_id
            or type(sequence) is not int
            or registration.audit_sequence != sequence
            or registration.content_sha256 != digest
        ):
            raise AuditIntegrityError("STRATEGY_REGISTRATION_IDENTITY_MISMATCH")
        # The metadata's envelope has one fixed member. Bound its original SQL
        # allocation before AuditLog decodes it, retaining that original decoder.
        bound = MAX_DOCUMENT_BYTES + len(b'{"strategy_registration":}')
        envelope = writer.query(
            "SELECT length(CAST(payload_json AS BLOB)) FROM audit_log "
            "WHERE seq=? AND action='STRATEGY_REGISTERED' LIMIT 1",
            (sequence,),
        )
        if not envelope or type(envelope[0][0]) is not int or not 0 < envelope[0][0] <= bound:
            raise AuditIntegrityError("STRATEGY_REGISTRATION_ORIGINAL_SIZE_OR_ACTION_REFUSED")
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
        return registration

    def metadata_pending(
        self,
        writer: WriterConnection,
        *,
        version_id: str,
        audit_cut: int,
        max_bytes: int,
        deadline_ns: int,
    ) -> StrategyRegistration | None:
        """Read original registration metadata, without allocating definition bytes.

        The stored definition must remain a nonempty BLOB. The full-definition
        byte grant and SHA verification remain the original read_pending contract.
        This DATA projection makes no assertion about executable code.
        """
        self._deadline(deadline_ns)
        if not self.owner.audit_connection_is_owned(writer) or self.owner.clock is not self.clock:
            raise StrategyStoreError("STRATEGY_WRITER_NOT_OWNED")
        with self._read_budget(writer, deadline_ns):
            self._owned(writer)
            if not writer.transaction_active:
                raise StrategyStoreError("STRATEGY_ORIGINAL_TRANSACTION_REQUIRED")
            if type(audit_cut) is not int or not 0 <= audit_cut <= INT64_MAX:
                raise StrategyStoreError("STRATEGY_AUDIT_CUT_REQUIRED")
            if type(max_bytes) is not int or not 1 <= max_bytes <= INT64_MAX:
                raise StrategyStoreError("STRATEGY_METADATA_READ_BOUND_REQUIRED")
            self._audit(writer, deadline_ns).verify_new()
            headers = writer.query(
                "SELECT length(CAST(s.registration_json AS BLOB)),"
                "length(CAST(a.payload_json AS BLOB)),typeof(s.definition_bytes),"
                "length(s.definition_bytes) FROM strategy_version s "
                "JOIN audit_log a ON a.seq=s.audit_seq "
                "WHERE s.strategy_version_id=? AND s.audit_seq<=? LIMIT 1",
                (version_id, audit_cut),
            )
            if not headers:
                return None
            metadata_size, envelope_size, definition_type, definition_size = headers[0]
            if (
                type(metadata_size) is not int
                or not 0 < metadata_size <= MAX_DOCUMENT_BYTES
                or type(envelope_size) is not int
                or not 0 < envelope_size <= MAX_DOCUMENT_BYTES + len(b'{"strategy_registration":}')
            ):
                raise AuditIntegrityError("STRATEGY_REGISTRATION_ORIGINAL_SIZE_OR_ACTION_REFUSED")
            if metadata_size + envelope_size > max_bytes:
                raise CatalogueBudgetError("STRATEGY_METADATA_READ_BUDGET_EXCEEDED")
            if (
                definition_type != "blob"
                or type(definition_size) is not int
                or definition_size <= 0
            ):
                raise StrategyStoreError("STRATEGY_DEFINITION_SIZE_OR_STORAGE_REFUSED")
            rows = writer.query(
                "SELECT content_sha256,registration_json,audit_seq FROM strategy_version "
                "WHERE strategy_version_id=? AND audit_seq<=? LIMIT 1",
                (version_id, audit_cut),
            )
            digest, raw, sequence = rows[0]
            if type(raw) is not str:
                raise StrategyStoreError("STRATEGY_METADATA_SIZE_OR_STORAGE_REFUSED")
            registration = self._registration(
                writer, version_id, digest, raw, sequence, deadline_ns
            )
            self._check(writer, deadline_ns)
            return registration
