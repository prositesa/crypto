"""Native rollback/MAJOR policy custody on the one original Core FULL writer.

Registry defaults keep their original version zero and absent per-key audit. A
separate native snapshot audit names that selected DATA; it never authenticates a
HUMAN. The existing P16 owner supplies effective lane values and LR44 pins. This
repository owns no detector, stage transition, financial effect or configuration.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from decimal import Decimal
from hashlib import sha256
from typing import TYPE_CHECKING, Final, Literal, cast

from pydantic import StrictInt, StrictStr, TypeAdapter

from trader.config.keys import LEARN_ROLLBACK_POLICY_KEYS, default_registry
from trader.learn.gate.major import major_policy_from_values
from trader.learn.promote.models import SourceReference  # noqa: TC001 -- Pydantic resolves the stored native field.
from trader.learn.promote.policy_source import PolicyMember  # noqa: TC001 -- Pydantic resolves the stored native field.
from trader.store.audit_db import AuditContext, AuditHead, AuditIntegrityError, AuditLog
from trader.store.migrate import require_full
from trader.store.repos.configuration import NativeConfigurationRepository
from trader_domain.canonical_json import canonical_bytes
from trader_domain.lab_vocab import INT64_MAX, LabModel, Ref
from trader_domain.learn_monitor_policy import (
    MonitorPolicyPacket,
    MonitorPolicySourceRef,
    freeze_monitor_policy,
)
from trader_domain.risk_records import Sha256Hex  # noqa: TC001 -- Native stored model annotation.

if TYPE_CHECKING:
    from collections.abc import Callable
    from contextlib import AbstractContextManager

    from trader.config.registry import Key
    from trader.learn.promote.models import PolicyEntry
    from trader.store.connection import WriterConnection
    from trader.store.repos.configuration import SelectedConfigurationValue
    from trader.store.repos.promotion_policy import (
        CurrentPromotionPolicy,
        PromotionPolicyRepository,
    )
    from trader.store.writer_thread import WriterThread
    from trader_domain.learn_rollback import MajorPolicy

_ROLLBACK_ACTION: Final = "LEARN_ROLLBACK_POLICY_V1"
_PACKET_ACTION: Final = "LEARN_MONITOR_POLICY_V1"
_CONTEXT = AuditContext("SYSTEM", "LearnMonitorPolicy")
_REF = TypeAdapter(Ref)


class MonitorPolicyStoreError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class MonitorPolicyLimits:
    """Explicit original caller allocation; no policy or guessed default values."""

    max_value_bytes: int
    max_document_bytes: int
    max_selected_bytes: int
    max_audit_rows: int
    max_audit_bytes: int

    def __post_init__(self) -> None:
        if any(
            type(value) is not int or value < 1
            for value in (
                self.max_value_bytes,
                self.max_document_bytes,
                self.max_selected_bytes,
                self.max_audit_rows,
                self.max_audit_bytes,
            )
        ):
            raise MonitorPolicyStoreError("MONITOR_POLICY_EXPLICIT_ALLOCATIONS_REQUIRED")
        if self.max_audit_rows >= INT64_MAX:
            raise MonitorPolicyStoreError("MONITOR_POLICY_SQL_ROW_BOUND_REQUIRED")


class _RollbackSnapshot(LabModel):
    action: Literal["LEARN_ROLLBACK_POLICY_V1"]
    selected_values_json: StrictStr
    selected_values_sha256: Sha256Hex
    captured_utc_ns: StrictInt
    capture_audit_sequence: StrictInt
    capture_audit_record_hash: Sha256Hex


class MonitorPolicyPublication(LabModel):
    action: Literal["LEARN_MONITOR_POLICY_V1"]
    request_ref: Ref
    member: PolicyMember
    member_ref: Ref
    promotion_reference: SourceReference
    rollback_snapshot: MonitorPolicySourceRef
    packet: MonitorPolicyPacket


@dataclass(frozen=True, slots=True)
class StoredMonitorPolicy:
    publication: MonitorPolicyPublication
    audit: AuditHead
    payload_sha256: str
    published_utc_ns: int


class _SelectedSettings:
    def __init__(self, selected: tuple[SelectedConfigurationValue, ...]) -> None:
        registry = default_registry()
        self.values = {
            item.key: registry.parse_value(
                registry.resolve(item.key), item.value_json.decode("utf-8")
            )
            for item in selected
        }

    def get[T](self, key: Key[T]) -> T:
        return cast("T", self.values[key.name])


def _selection_json(selected: tuple[SelectedConfigurationValue, ...]) -> str:
    return canonical_bytes(
        tuple(
            {
                "key": item.key,
                "class": item.key_class.value,
                "type_name": item.type_name,
                "version": item.version,
                "value_json": item.value_json.decode("utf-8"),
                "original_row_json": None
                if item.original_row_json is None
                else item.original_row_json.decode("utf-8"),
                "audit": None
                if item.audit is None
                else {
                    "database_name": item.audit.database_name,
                    "sequence": item.audit.sequence,
                    "row_hash": item.audit.row_hash,
                    "utc_ns": item.audit.utc_ns,
                    "payload_sha256": item.audit.payload_sha256,
                },
            }
            for item in selected
        )
    ).decode("ascii")


def _member_ref(member: PolicyMember) -> str:
    return "monitor-policy:" + sha256(member.canonical_bytes()).hexdigest()


def major_policy_from_native_entries(
    entries: tuple[PolicyEntry, ...], *, policy_hash: str
) -> MajorPolicy:
    """Lossless whole-value projection, without native source or default authority.

    PolicyEntry retains original native integers. Convert only the three MAJOR
    duration coordinates; Decimal values retain their original quantum. Missing
    keys and other native types still fail in the original policy decoder.
    """
    values = {entry.key: entry.native() for entry in entries}
    for name in (
        "promo.demote.exec_incidents.window_days",
        "promo.demote.aal.max_hours",
        "promo.demote.dq.max_hours",
    ):
        value = values.get(name)
        if type(value) is int:
            values[name] = Decimal(value)
    return major_policy_from_values(values, policy_hash=policy_hash)


class LearnMonitorPolicyRepository:
    """Concrete original source join; constructing it publishes nothing."""

    def __init__(
        self,
        owner: WriterThread,
        promotions: PromotionPolicyRepository,
        *,
        limits: MonitorPolicyLimits,
    ) -> None:
        if owner is not promotions.owner or owner.schema.database_name != "core.db":
            raise MonitorPolicyStoreError("MONITOR_POLICY_SAME_ORIGINAL_CORE_OWNER_REQUIRED")
        self.owner, self.clock, self.promotions, self.limits = (
            owner,
            owner.clock,
            promotions,
            limits,
        )
        self.configuration = NativeConfigurationRepository(owner)
        self._completed: StoredMonitorPolicy | None = None

    def _owned(self, writer: WriterConnection) -> None:
        if not self.owner.audit_connection_is_owned(writer) or not writer.transaction_active:
            raise MonitorPolicyStoreError("MONITOR_POLICY_ORIGINAL_CALLER_FULL_REQUIRED")
        writer.check_read_budget()
        require_full(writer)

    @staticmethod
    def _deadline_value(deadline_ns: int) -> None:
        if type(deadline_ns) is not int or deadline_ns < 0:
            raise MonitorPolicyStoreError("MONITOR_POLICY_ORIGINAL_DEADLINE_REQUIRED")

    def _deadline(self, deadline_ns: int) -> None:
        self._deadline_value(deadline_ns)
        if self.clock.monotonic_ns() >= deadline_ns:
            raise TimeoutError("MONITOR_POLICY_DEADLINE_ENDED")

    def _check(self, writer: WriterConnection, deadline_ns: int) -> None:
        writer.check_read_budget()
        self._deadline(deadline_ns)

    def _budget(self, writer: WriterConnection, deadline_ns: int) -> AbstractContextManager[None]:
        def check() -> None:
            self._deadline(deadline_ns)

        if writer._active_read_budget() is not None:  # noqa: SLF001 -- Preserve and narrow the original caller lease.
            return writer.narrow_read_budget(check)
        return writer.read_budget(check)

    def _audit(self, writer: WriterConnection, deadline_ns: int) -> AuditLog:
        return AuditLog(writer, self.clock, abort_check=lambda: self._check(writer, deadline_ns))

    def _preflight(self, writer: WriterConnection) -> None:
        # The extra row proves exhaustion without scanning an oversized history;
        # this also bounds the expired completed-receipt lookup's original SQL.
        ((count, size),) = writer.query(
            "SELECT COUNT(*),COALESCE(SUM(payload_bytes),0) FROM ("
            "SELECT length(CAST(payload_json AS BLOB)) AS payload_bytes FROM audit_log "
            "ORDER BY seq LIMIT ?)",
            (self.limits.max_audit_rows + 1,),
        )
        if (
            type(count) is not int
            or type(size) is not int
            or count > self.limits.max_audit_rows
            or size > self.limits.max_audit_bytes
        ):
            raise MonitorPolicyStoreError("MONITOR_POLICY_AUDIT_ALLOCATION_EXHAUSTED")

    def _selected(
        self, writer: WriterConnection, deadline_ns: int
    ) -> tuple[SelectedConfigurationValue, ...]:
        return self.configuration.selected_pending(
            writer,
            names=tuple(key.name for key in LEARN_ROLLBACK_POLICY_KEYS.all),
            deadline_ns=deadline_ns,
            max_names=8,
            max_value_bytes=self.limits.max_value_bytes,
            max_document_bytes=self.limits.max_document_bytes,
            max_total_bytes=self.limits.max_selected_bytes,
            max_audit_rows=self.limits.max_audit_rows,
            max_audit_bytes=self.limits.max_audit_bytes,
        )

    def _header(
        self, writer: WriterConnection, sequence: int, action: str
    ) -> tuple[bytes, AuditHead, str, int]:
        writer.check_read_budget()
        rows = writer.query(
            "SELECT action,actor,component,row_hash,payload_hash,ts_utc_ns,CASE WHEN "
            "typeof(payload_json)='text' AND length(CAST(payload_json AS BLOB)) BETWEEN 1 "
            "AND ? THEN payload_json END FROM audit_log WHERE seq=? LIMIT 1",
            (self.limits.max_document_bytes, sequence),
        )
        if len(rows) != 1:
            raise AuditIntegrityError("MONITOR_POLICY_ORIGINAL_AUDIT_MISSING")
        actual, actor, component, row_hash, digest, utc_ns, text = rows[0]
        if (
            actual != action
            or actor != _CONTEXT.actor
            or component != _CONTEXT.component
            or type(row_hash) is not str
            or type(digest) is not str
            or type(utc_ns) is not int
            or utc_ns < 0
            or type(text) is not str
        ):
            raise AuditIntegrityError("MONITOR_POLICY_ORIGINAL_AUDIT_REFUSED")
        raw = text.encode("ascii")
        if sha256(raw).hexdigest() != digest:
            raise AuditIntegrityError("MONITOR_POLICY_ORIGINAL_PAYLOAD_MISMATCH")
        return raw, AuditHead("core.db", sequence, row_hash), digest, utc_ns

    def _read(self, writer: WriterConnection, sequence: int) -> StoredMonitorPolicy:
        raw, head, digest, utc_ns = self._header(writer, sequence, _PACKET_ACTION)
        publication = MonitorPolicyPublication.from_bytes(raw)
        if publication.member_ref != _member_ref(publication.member):
            raise AuditIntegrityError("MONITOR_POLICY_ORIGINAL_MEMBER_MISMATCH")
        if writer.query("SELECT input_ref FROM audit_log WHERE seq=?", (sequence,)) != [
            (publication.request_ref,)
        ]:
            raise AuditIntegrityError("MONITOR_POLICY_ORIGINAL_REQUEST_MISMATCH")
        if publication.rollback_snapshot not in publication.packet.sources:
            raise AuditIntegrityError("MONITOR_POLICY_ORIGINAL_ROLLBACK_SOURCE_MISMATCH")
        return StoredMonitorPolicy(publication, head, digest, utc_ns)

    @staticmethod
    def _sequence(value: object) -> int:
        if type(value) is not int or value < 1:
            raise AuditIntegrityError("MONITOR_POLICY_ORIGINAL_SEQUENCE_REQUIRED")
        return value

    def _completed_pending(
        self, writer: WriterConnection, request_ref: str
    ) -> StoredMonitorPolicy | None:
        # REAL: the caller has already bounded this immutable audit prefix. New
        # work uses its original physical horizon; expired receipt replay keeps
        # the existing parent's callback and never creates a replacement horizon.
        writer.check_read_budget()
        rows = writer.query(
            "SELECT seq FROM audit_log WHERE action=? AND component=? AND input_ref=? "
            "ORDER BY seq LIMIT 2",
            (_PACKET_ACTION, _CONTEXT.component, request_ref),
        )
        if len(rows) > 1:
            raise AuditIntegrityError("MONITOR_POLICY_DUPLICATE_REQUEST")
        return None if not rows else self._read(writer, self._sequence(rows[0][0]))

    @staticmethod
    def _same_request(
        stored: StoredMonitorPolicy, promotion_reference: SourceReference, member: PolicyMember
    ) -> None:
        if (
            stored.publication.promotion_reference != promotion_reference
            or stored.publication.member != member
        ):
            raise MonitorPolicyStoreError("MONITOR_POLICY_REQUEST_CONFLICT")

    def _snapshot(
        self, writer: WriterConnection, sequence: int
    ) -> tuple[_RollbackSnapshot, MonitorPolicySourceRef]:
        raw, head, digest, _utc = self._header(writer, sequence, _ROLLBACK_ACTION)
        snapshot = _RollbackSnapshot.from_bytes(raw)
        if (
            sha256(snapshot.selected_values_json.encode("ascii")).hexdigest()
            != snapshot.selected_values_sha256
        ):
            raise AuditIntegrityError("MONITOR_POLICY_ROLLBACK_SNAPSHOT_MISMATCH")
        if (
            snapshot.capture_audit_sequence < 1
            or snapshot.capture_audit_sequence >= sequence
            or writer.query(
                "SELECT row_hash FROM audit_log WHERE seq=?", (snapshot.capture_audit_sequence,)
            )
            != [(snapshot.capture_audit_record_hash,)]
            or writer.query("SELECT input_ref FROM audit_log WHERE seq=?", (sequence,))
            != [(snapshot.selected_values_sha256,)]
        ):
            raise AuditIntegrityError("MONITOR_POLICY_ROLLBACK_CAPTURE_PREFIX_MISMATCH")
        return snapshot, MonitorPolicySourceRef(
            source_ref="rollback-policy:" + snapshot.selected_values_sha256,
            source_sha256=digest,
            database_name="core.db",
            audit_sequence=head.sequence,
            audit_record_hash=head.row_hash,
            source_revision=None,
        )

    def _packet(
        self,
        selected: tuple[SelectedConfigurationValue, ...],
        rollback_source: MonitorPolicySourceRef,
        current: CurrentPromotionPolicy,
    ) -> MonitorPolicyPacket:
        stored = current.stored
        promotion_source = MonitorPolicySourceRef(
            source_ref=stored.artifact.semantic.policy_ref,
            source_sha256=stored.payload_sha256,
            database_name="core.db",
            audit_sequence=stored.audit.sequence,
            audit_record_hash=stored.audit.row_hash,
            source_revision=None,
        )
        placeholder = "0" * 64
        rollback = LEARN_ROLLBACK_POLICY_KEYS.project(
            _SelectedSettings(selected), policy_hash=placeholder
        )
        major = major_policy_from_native_entries(current.producer_values, policy_hash=placeholder)
        return freeze_monitor_policy(
            rollback,
            major,
            sources=tuple(
                sorted((rollback_source, promotion_source), key=lambda source: source.source_ref)
            ),
        )

    def publish_pending(
        self,
        writer: WriterConnection,
        *,
        request_ref: str,
        promotion_reference: SourceReference,
        member: PolicyMember,
        deadline_ns: int,
    ) -> StoredMonitorPolicy:
        self._owned(writer)
        request_ref = _REF.validate_python(request_ref, strict=True)
        self._deadline_value(deadline_ns)
        if self.clock.monotonic_ns() >= deadline_ns:
            # Completed original receipts remain retrievable after their write
            # horizon. The existing parent check remains installed, and the
            # native row/byte bounds apply before this read-only lookup.
            self._preflight(writer)
            completed = self._completed_pending(writer, request_ref)
        else:
            with self._budget(writer, deadline_ns):
                self._preflight(writer)
                completed = self._completed_pending(writer, request_ref)
                self._check(writer, deadline_ns)
        if completed is not None:
            self._same_request(completed, promotion_reference, member)
            return completed
        self._deadline(deadline_ns)
        with self._budget(writer, deadline_ns):
            self._preflight(writer)
            audit = self._audit(writer, deadline_ns)
            head = audit.verify_new()
            current = self.promotions.current_pending(
                writer, reference=promotion_reference, member=member, deadline_ns=deadline_ns
            )
            if current is None:
                raise MonitorPolicyStoreError("MONITOR_POLICY_CURRENT_PROMOTION_SOURCE_REQUIRED")
            selected = self._selected(writer, deadline_ns)
            selected_json = _selection_json(selected)
            selected_sha = sha256(selected_json.encode("ascii")).hexdigest()
            snapshot = _RollbackSnapshot(
                action=_ROLLBACK_ACTION,
                selected_values_json=selected_json,
                selected_values_sha256=selected_sha,
                captured_utc_ns=self.clock.now_utc_ns(),
                capture_audit_sequence=head.sequence,
                capture_audit_record_hash=head.row_hash,
            )
            if len(snapshot.canonical_bytes()) > self.limits.max_document_bytes:
                raise MonitorPolicyStoreError("MONITOR_POLICY_SNAPSHOT_BYTE_BOUND")
            rows = writer.query(
                "SELECT seq FROM audit_log WHERE action=? AND component=? AND input_ref=? "
                "ORDER BY seq LIMIT 2",
                (_ROLLBACK_ACTION, _CONTEXT.component, selected_sha),
            )
            if len(rows) > 1:
                raise AuditIntegrityError("MONITOR_POLICY_DUPLICATE_SELECTED_SNAPSHOT")
            retained = None if not rows else self._snapshot(writer, self._sequence(rows[0][0]))
            if retained is not None and retained[0].selected_values_json != selected_json:
                raise AuditIntegrityError("MONITOR_POLICY_SELECTED_SNAPSHOT_COLLISION")
            self._check(writer, deadline_ns)
        if writer._active_read_budget() is not None:  # noqa: SLF001 -- No retirement of a caller lease to acquire write access.
            raise MonitorPolicyStoreError("MONITOR_POLICY_WRITE_REQUIRES_RETIRED_READ_LEASE")
        if retained is None:
            snapshot_head = audit.append_pending(
                _ROLLBACK_ACTION, snapshot.model_dump(mode="json"), _CONTEXT, input_ref=selected_sha
            )
            retained = self._snapshot(writer, snapshot_head.sequence)
        packet = self._packet(selected, retained[1], current)
        publication = MonitorPolicyPublication(
            action=_PACKET_ACTION,
            request_ref=request_ref,
            member=member,
            member_ref=_member_ref(member),
            promotion_reference=promotion_reference,
            rollback_snapshot=retained[1],
            packet=packet,
        )
        if len(publication.canonical_bytes()) > self.limits.max_document_bytes:
            raise MonitorPolicyStoreError("MONITOR_POLICY_PACKET_BYTE_BOUND")
        self._check(writer, deadline_ns)
        published = audit.append_pending(
            _PACKET_ACTION, publication.model_dump(mode="json"), _CONTEXT, input_ref=request_ref
        )
        result = self._read(writer, published.sequence)
        self._check(writer, deadline_ns)
        return result

    def current_pending(
        self, writer: WriterConnection, *, member: PolicyMember, deadline_ns: int
    ) -> StoredMonitorPolicy | None:
        self._owned(writer)
        self._deadline(deadline_ns)
        with self._budget(writer, deadline_ns):
            self._preflight(writer)
            self._audit(writer, deadline_ns).verify_new()
            rows = writer.query(
                "SELECT seq FROM audit_log WHERE action=? AND component=? "
                "AND json_extract(payload_json,'$.member_ref')=? ORDER BY seq DESC LIMIT 1",
                (_PACKET_ACTION, _CONTEXT.component, _member_ref(member)),
            )
            if not rows:
                return None
            stored = self._read(writer, self._sequence(rows[0][0]))
            original, source = self._snapshot(
                writer, stored.publication.rollback_snapshot.audit_sequence
            )
            if source != stored.publication.rollback_snapshot:
                raise AuditIntegrityError("MONITOR_POLICY_SNAPSHOT_SOURCE_MISMATCH")
            selected = self._selected(writer, deadline_ns)
            if _selection_json(selected) != original.selected_values_json:
                return None
            current = self.promotions.current_pending(
                writer,
                reference=stored.publication.promotion_reference,
                member=member,
                deadline_ns=deadline_ns,
            )
            if current is None:
                return None
            if (
                self._packet(selected, source, current).canonical_bytes()
                != stored.publication.packet.canonical_bytes()
            ):
                raise AuditIntegrityError("MONITOR_POLICY_ORIGINAL_PACKET_MISMATCH")
            self._check(writer, deadline_ns)
            return stored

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

    async def publish(
        self,
        *,
        request_ref: str,
        promotion_reference: SourceReference,
        member: PolicyMember,
        deadline_ns: int,
    ) -> StoredMonitorPolicy:
        self._deadline_value(deadline_ns)
        request_ref = _REF.validate_python(request_ref, strict=True)
        completed = self._completed
        if completed is not None and completed.publication.request_ref == request_ref:
            self._same_request(completed, promotion_reference, member)
            return completed

        def operation(writer: WriterConnection) -> StoredMonitorPolicy:
            with writer.transaction():
                result = self.publish_pending(
                    writer,
                    request_ref=request_ref,
                    promotion_reference=promotion_reference,
                    member=member,
                    deadline_ns=deadline_ns,
                )
            return result  # noqa: RET504 -- The original FULL has committed before returning its receipt.

        async def install() -> StoredMonitorPolicy:
            result = await self.owner.run(operation)
            self._completed = result
            return result

        task = asyncio.create_task(install())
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

    async def current(
        self, *, member: PolicyMember, deadline_ns: int
    ) -> StoredMonitorPolicy | None:
        def operation(writer: WriterConnection) -> StoredMonitorPolicy | None:
            with writer.transaction():
                return self.current_pending(writer, member=member, deadline_ns=deadline_ns)

        result = await self._run(operation)
        self._deadline(deadline_ns)
        return result
