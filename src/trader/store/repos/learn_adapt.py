"""Adaptation effects through the existing Core FULL writer and config pointer.

No connection, writer, scheduler or replacement pointer is created. A SYSTEM
publication requires the installed Core account's real process identity. HUMAN
commands remain unavailable until the original native ingress is composed.
"""

from __future__ import annotations

import asyncio
import os
import pwd
from dataclasses import dataclass
from hashlib import sha256
from typing import TYPE_CHECKING, Final

from pydantic import TypeAdapter

from trader.store.audit_db import AuditContext, AuditIntegrityError, AuditLog
from trader.store.migrate import require_full
from trader.store.repos.base import effect_hash, effect_key, insert_pending, outbox_pending
from trader.store.repos.configuration import _original_row
from trader.store.repos.learn_training import LearnTrainingRepository
from trader.store.repos.models import ConfigRow
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.learn_adapt import AdaptationSet, AdaptCandidate, RuleState, RuleVersion
from trader_domain.risk_records import canonical_json, content_hash, plain_object

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.store.audit_db import AuditHead
    from trader.store.connection import WriterConnection
    from trader.store.writer_thread import WriterThread
    from trader_domain.risk_records import JsonObject

ACTIVE_SET_KEY: Final = "adapt.active_set"
_RULE_VERSIONS: TypeAdapter[tuple[RuleVersion, ...]] = TypeAdapter(tuple[RuleVersion, ...])


class AdaptStoreError(ValueError):
    """No completed, coherent adaptation publication can be consumed."""


class AdaptConflictError(AdaptStoreError):
    """The original pointer, control or gate revision changed before publication."""


@dataclass(frozen=True, slots=True)
class GateRunRef:
    run_id: str
    revision: int
    state_hash: str


@dataclass(frozen=True, slots=True)
class AdaptSnapshot:
    manifest: AdaptationSet | None
    config_version: int
    event_sequence: int
    event_json: bytes | None
    rule_versions: tuple[RuleVersion, ...] = ()


@dataclass(frozen=True, slots=True)
class ScopedRollbackPublication:
    """Core's scoped materialization and the gate state acknowledged by that same effect."""

    manifest: AdaptationSet
    original_row: bytes
    event: JsonObject
    run_json: bytes
    epoch_key: str


@dataclass(frozen=True, slots=True)
class RuleVersionProvenance:
    """Specific original set/rule DATA; neither code availability nor native approval."""

    adapt_set_id: str
    manifest_sha256: str
    rule_version_id: str
    rule_version_json: bytes
    rule_version_sha256: str
    audit_sequence: int
    audit_record_hash: str
    recorded_utc_ns: int
    database_name: str = "core.db"


@dataclass(frozen=True, slots=True)
class RuleDefinitionReceipt:
    """Specific retained definition DATA; no activation or installed-code authority."""

    adapt_set_id: str
    manifest_sha256: str
    rule_versions_sha256: str
    source_ref: str
    source_sha256: str
    audit_sequence: int
    audit_record_hash: str
    recorded_utc_ns: int
    database_name: str = "core.db"


@dataclass(frozen=True, slots=True)
class _RuleDefinitionRequest:
    manifest: AdaptationSet
    rules: tuple[RuleVersion, ...]
    manifest_json: bytes
    rule_json: bytes
    source_ref: str
    source_json: bytes
    request_sha256: str


def require_native_core() -> None:
    """The image installs the fixed 'core' account; a request cannot supply its UID."""
    try:
        core = pwd.getpwnam("core")
    except KeyError as error:
        raise AdaptStoreError("ADAPT_NATIVE_CORE_ACCOUNT_UNAVAILABLE") from error
    if os.getuid() != core.pw_uid or os.geteuid() != core.pw_uid:
        raise AdaptStoreError("ADAPT_NATIVE_CORE_PROCESS_REQUIRED")


def _object(raw: str | bytes) -> JsonObject:
    value = loads_strict(raw.encode("utf-8") if isinstance(raw, str) else raw)
    if type(value) is not dict:
        raise AdaptStoreError("ADAPT_ORIGINAL_DOCUMENT_REQUIRED")
    return plain_object(value)


def _ordered_rules(
    manifest: AdaptationSet, rules: tuple[RuleVersion, ...]
) -> tuple[RuleVersion, ...]:
    """One self-contained immutable definition ancestry for this exact manifest."""
    by_id = {rule.rule_version_id: rule for rule in rules}
    if len(by_id) != len(rules):
        raise AdaptConflictError("ADAPT_RULE_VERSION_ID_REPEATED")
    for rule in rules:
        seen = {rule.rule_version_id}
        parent_id = rule.parent_rule_version_id
        while parent_id is not None:
            parent = by_id.get(parent_id)
            if parent is None:
                raise AdaptStoreError("ADAPT_RULE_VERSION_PARENT_UNAVAILABLE")
            if parent.lineage_id != rule.lineage_id:
                raise AdaptConflictError("ADAPT_RULE_VERSION_PARENT_LINEAGE_CHANGED")
            if parent_id in seen:
                raise AdaptConflictError("ADAPT_RULE_VERSION_PARENT_CYCLE")
            seen.add(parent_id)
            parent_id = parent.parent_rule_version_id
    references = [
        (binding.lineage_id, binding.rule_version_id) for binding in manifest.champions
    ] + [
        (binding.lineage_id, rule_id)
        for binding in manifest.challengers
        for rule_id in binding.rule_version_ids
    ]
    for lineage_id, rule_id in references:
        referenced = by_id.get(rule_id)
        if referenced is None:
            raise AdaptStoreError("ADAPT_MANIFEST_RULE_VERSION_UNAVAILABLE")
        if referenced.lineage_id != lineage_id:
            raise AdaptConflictError("ADAPT_MANIFEST_RULE_LINEAGE_CHANGED")
    return tuple(by_id[rule_id] for rule_id in sorted(by_id))


def _rule_bytes(rules: tuple[RuleVersion, ...]) -> bytes:
    return canonical_bytes([_object(rule.canonical_bytes()) for rule in rules])


class LearnAdaptRepository:
    """One repository on the actual existing Core WriterThread."""

    def __init__(self, owner: WriterThread) -> None:
        if owner.schema.database_name != "core.db":
            raise AdaptStoreError("ADAPT_CORE_STORE_REQUIRED")
        self.owner, self.clock = owner, owner.clock

    def _deadline(self, deadline_ns: int) -> None:
        if type(deadline_ns) is not int or self.clock.monotonic_ns() >= deadline_ns:
            raise TimeoutError("ADAPT_ORIGINAL_DEADLINE_ENDED")

    def _owned(self, writer: WriterConnection) -> None:
        if not self.owner.audit_connection_is_owned(writer):
            raise AdaptStoreError("ADAPT_WRITER_NOT_OWNED")
        require_full(writer)

    def _set_record(
        self, writer: WriterConnection, set_id: str
    ) -> tuple[AdaptationSet, tuple[RuleVersion, ...]] | None:
        rows = writer.query(
            "SELECT manifest_hash,manifest_json,rule_version_json,audit_seq FROM learn_adapt_set "
            "WHERE adapt_set_id=?",
            (set_id,),
        )
        if not rows:
            return None
        digest, raw, rule_json, sequence = rows[0]
        if type(digest) is not str or type(raw) is not str or type(sequence) is not int:
            raise AdaptStoreError("ADAPT_STORED_SET_SHAPE_REFUSED")
        manifest = AdaptationSet.from_bytes(raw.encode("utf-8"))
        payload = AuditLog(writer, self.clock).payload(sequence)
        original = payload.get("adaptation_set")
        if (
            manifest.adapt_set_id != set_id
            or manifest.digest() != digest
            or canonical_bytes(original) != manifest.canonical_bytes()
        ):
            raise AuditIntegrityError("ADAPT_SET_ORIGINAL_MISMATCH")
        if "rule_versions" not in payload:
            if "rule_versions_sha256" in payload:
                raise AuditIntegrityError("ADAPT_RULE_VERSIONS_ORIGINAL_UNAVAILABLE")
            # Older NULL/scalar cells were not bound to an original rule payload.
            # They remain unavailable rather than becoming registered definitions.
            return manifest, ()
        if type(rule_json) is not str or type(payload.get("rule_versions")) is not list:
            raise AuditIntegrityError("ADAPT_RULE_VERSIONS_ORIGINAL_UNAVAILABLE")
        encoded = rule_json.encode("utf-8")
        if (
            canonical_bytes(payload["rule_versions"]) != encoded
            or payload.get("rule_versions_sha256") != sha256(encoded).hexdigest()
            or canonical_bytes(loads_strict(encoded)) != encoded
        ):
            raise AuditIntegrityError("ADAPT_RULE_VERSIONS_ORIGINAL_MISMATCH")
        rules = _RULE_VERSIONS.validate_json(encoded, strict=True)
        if _ordered_rules(manifest, rules) != rules:
            raise AuditIntegrityError("ADAPT_RULE_VERSIONS_NOT_CANONICAL")
        return manifest, rules

    def _set(self, writer: WriterConnection, set_id: str) -> AdaptationSet | None:
        record = self._set_record(writer, set_id)
        return None if record is None else record[0]

    def _rule_set_ids(self, writer: WriterConnection, rule_ids: tuple[str, ...]) -> tuple[str, ...]:
        if not rule_ids:
            return ()
        rows = writer.query(
            "SELECT DISTINCT s.adapt_set_id FROM learn_adapt_set AS s "
            "JOIN audit_log AS a ON a.seq=s.audit_seq "
            "JOIN json_each(a.payload_json,'$.rule_versions') AS r "
            "WHERE json_extract(r.value,'$.rule_version_id') IN "
            "(SELECT value FROM json_each(?)) ORDER BY s.adapt_set_id",
            (canonical_bytes(rule_ids).decode("utf-8"),),
        )
        result: list[str] = []
        for row in rows:
            if type(row[0]) is not str:
                raise AuditIntegrityError("ADAPT_RULE_VERSION_SET_REFERENCE_INVALID")
            result.append(row[0])
        return tuple(result)

    def _immutable_rules(self, writer: WriterConnection, rules: tuple[RuleVersion, ...]) -> None:
        requested = {rule.rule_version_id: rule for rule in rules}
        for set_id in self._rule_set_ids(writer, tuple(requested)):
            previous = self._set_record(writer, set_id)
            if previous is None:
                raise AuditIntegrityError("ADAPT_RULE_VERSION_SET_UNAVAILABLE")
            for rule in previous[1]:
                candidate = requested.get(rule.rule_version_id)
                if candidate is not None and candidate.canonical_bytes() != rule.canonical_bytes():
                    raise AdaptConflictError("ADAPT_RULE_VERSION_ID_ALREADY_NAMES_OTHER_BYTES")

    def _human_event(self, writer: WriterConnection, event: JsonObject) -> None:
        """Recover the original native command audit join, including its requested effect."""
        if event.get("kind") not in {"FREEZE", "RESTORE", "UNDO"}:
            return
        sequence, request = event.get("authorization_audit_seq"), event.get("human_request")
        if type(sequence) is not int or type(request) is not dict:
            raise AuditIntegrityError("ADAPT_HUMAN_COMMAND_ORIGINAL_UNAVAILABLE")
        original_event = {
            key: value
            for key, value in event.items()
            if key not in {"authorization_audit_seq", "human_request"}
        }
        metadata = writer.query("SELECT actor FROM audit_log WHERE seq=?", (sequence,))
        original = AuditLog(writer, self.clock).payload(sequence)
        if (
            metadata != [("HUMAN",)]
            or request.get("event") != original_event
            or original.get("learn_adapt_command") != request
        ):
            raise AuditIntegrityError("ADAPT_HUMAN_COMMAND_ORIGINAL_MISMATCH")

    def _capture(self, writer: WriterConnection) -> AdaptSnapshot:
        self._owned(writer)
        AuditLog(writer, self.clock).verify_new()
        events = writer.query(
            "SELECT sequence,event_json,audit_seq FROM learn_adapt_event "
            "ORDER BY sequence DESC LIMIT 1"
        )
        event_sequence, event_raw = 0, None
        if events:
            sequence, raw, audit_sequence = events[0]
            if type(sequence) is not int or type(raw) is not str or type(audit_sequence) is not int:
                raise AdaptStoreError("ADAPT_CONTROL_SHAPE_REFUSED")
            payload = AuditLog(writer, self.clock).payload(audit_sequence)
            event = _object(raw)
            if canonical_bytes(payload.get("adaptation_event")) != canonical_bytes(event):
                raise AuditIntegrityError("ADAPT_EVENT_ORIGINAL_MISMATCH")
            self._human_event(writer, event)
            event_sequence, event_raw = sequence, raw.encode("utf-8")
        rows = writer.query(
            "SELECT version,audit_seq FROM config WHERE key=? ORDER BY version DESC LIMIT 1",
            (ACTIVE_SET_KEY,),
        )
        if not rows:
            return AdaptSnapshot(None, 0, event_sequence, event_raw)
        version, audit_sequence = rows[0]
        if type(version) is not int or type(audit_sequence) is not int:
            raise AdaptStoreError("ADAPT_POINTER_SHAPE_REFUSED")
        document = _object(
            _original_row(writer, ACTIVE_SET_KEY, version, audit_sequence, self.clock)
        )
        value_json = document.get("value_json")
        if document.get("key_class") != "S" or type(value_json) is not str:
            raise AdaptStoreError("ADAPT_CLASS_S_POINTER_REQUIRED")
        set_id = loads_strict(value_json.encode("utf-8"))
        if type(set_id) is not str:
            raise AdaptStoreError("ADAPT_POINTER_VALUE_REFUSED")
        record = self._set_record(writer, set_id)
        if record is None:
            raise AdaptStoreError("ADAPT_POINTER_SET_UNAVAILABLE")
        manifest, rules = record
        pointer_event = AuditLog(writer, self.clock).payload(audit_sequence).get("adaptation_event")
        if type(pointer_event) is not dict:
            raise AuditIntegrityError("ADAPT_POINTER_EVENT_UNAVAILABLE")
        self._human_event(writer, pointer_event)
        return AdaptSnapshot(manifest, version, event_sequence, event_raw, rules)

    def capture_pending(self, writer: WriterConnection, *, deadline_ns: int) -> AdaptSnapshot:
        """Read the original current state inside the caller's SAME Core FULL unit."""
        self._deadline(deadline_ns)
        self._owned(writer)
        if not writer.transaction_active:
            raise AdaptStoreError("ADAPT_CAPTURE_CALLER_TRANSACTION_REQUIRED")
        budget = (
            writer.narrow_read_budget(lambda: self._deadline(deadline_ns))
            if writer._active_read_budget() is not None  # noqa: SLF001 -- Keep the caller's actual physical lease/token.
            else writer.read_budget(lambda: self._deadline(deadline_ns))
        )
        with budget:
            check = writer.check_read_budget
            check()
            AuditLog(writer, self.clock, abort_check=check).verify_new()
            check()
            result = self._capture(writer)
            check()
            return result

    async def capture(self, *, deadline_ns: int) -> AdaptSnapshot:
        def operation(writer: WriterConnection) -> AdaptSnapshot:
            self._deadline(deadline_ns)
            with writer.transaction():
                result = self._capture(writer)
                self._deadline(deadline_ns)
                return result

        return await self.owner.run(operation)

    async def stored_set(self, set_id: str, *, deadline_ns: int) -> AdaptationSet | None:
        record = await self.read_set(set_id, deadline_ns=deadline_ns)
        return None if record is None else record[0]

    async def read_set(
        self, set_id: str, *, deadline_ns: int
    ) -> tuple[AdaptationSet, tuple[RuleVersion, ...]] | None:
        def operation(
            writer: WriterConnection,
        ) -> tuple[AdaptationSet, tuple[RuleVersion, ...]] | None:
            self._deadline(deadline_ns)
            with writer.transaction():
                self._owned(writer)
                AuditLog(writer, self.clock).verify_new()
                result = self._set_record(writer, set_id)
                self._deadline(deadline_ns)
                return result

        return await self.owner.run(operation)

    async def stored_rule_version(
        self, rule_id: str, *, set_id: str | None = None, deadline_ns: int
    ) -> RuleVersion | None:
        def operation(writer: WriterConnection) -> RuleVersion | None:
            self._deadline(deadline_ns)
            with writer.transaction():
                self._owned(writer)
                AuditLog(writer, self.clock).verify_new()
                set_ids = (
                    (set_id,) if set_id is not None else self._rule_set_ids(writer, (rule_id,))
                )
                result = None
                for original_id in set_ids:
                    self._deadline(deadline_ns)
                    original = self._set_record(writer, original_id)
                    if original is None:
                        continue
                    for rule in original[1]:
                        if rule.rule_version_id != rule_id:
                            continue
                        if result is not None and (
                            result.canonical_bytes() != rule.canonical_bytes()
                        ):
                            raise AuditIntegrityError("ADAPT_RULE_VERSION_ORIGINALS_DISAGREE")
                        result = rule
                self._deadline(deadline_ns)
                return result

        return await self.owner.run(operation)

    @staticmethod
    def _definition_request(
        manifest: AdaptationSet,
        rule_versions: tuple[RuleVersion, ...],
        source_ref: str,
        source_json: bytes,
    ) -> _RuleDefinitionRequest:
        # This is an intake allocation bound, not a statistical or trading default.
        maximum_source_bytes, maximum_source_ref_chars = 1024 * 1024, 160
        if type(source_ref) is not str or not 1 <= len(source_ref) <= maximum_source_ref_chars:
            raise AdaptStoreError("ADAPT_DEFINITION_SOURCE_REF_REQUIRED")
        if type(source_json) is not bytes or len(source_json) > maximum_source_bytes:
            raise AdaptStoreError("ADAPT_DEFINITION_SOURCE_BYTES_REQUIRED")
        source = _object(source_json)
        if canonical_bytes(source) != source_json:
            raise AdaptStoreError("ADAPT_DEFINITION_CANONICAL_SOURCE_REQUIRED")
        rules = _ordered_rules(manifest, rule_versions)
        manifest_json, rule_json = manifest.canonical_bytes(), _rule_bytes(rules)
        request = {
            "adapt_set_id": manifest.adapt_set_id,
            "manifest_sha256": sha256(manifest_json).hexdigest(),
            "rule_versions_sha256": sha256(rule_json).hexdigest(),
            "source_ref": source_ref,
            "source_sha256": sha256(source_json).hexdigest(),
        }
        return _RuleDefinitionRequest(
            manifest,
            rules,
            manifest_json,
            rule_json,
            source_ref,
            source_json,
            sha256(canonical_bytes(request)).hexdigest(),
        )

    def _definition_completed(
        self, writer: WriterConnection, request: _RuleDefinitionRequest
    ) -> RuleDefinitionReceipt | None:
        # Exact immutable set identity makes this receipt lookup indexed. A
        # completed request is recoverable even after its operation horizon.
        rows = writer.query(
            "SELECT s.audit_seq,a.action,a.row_hash,a.ts_utc_ns FROM learn_adapt_set AS s "
            "JOIN audit_log AS a ON a.seq=s.audit_seq WHERE s.adapt_set_id=?",
            (request.manifest.adapt_set_id,),
        )
        if not rows:
            return None
        sequence, action, row_hash, recorded = rows[0]
        if type(sequence) is not int or type(row_hash) is not str or type(recorded) is not int:
            raise AuditIntegrityError("ADAPT_DEFINITION_ORIGINAL_AUDIT_INVALID")
        audit = AuditLog(writer, self.clock)
        audit.verify_new()
        existing = self._set_record(writer, request.manifest.adapt_set_id)
        if existing is None or (
            existing[0].canonical_bytes() != request.manifest_json
            or _rule_bytes(existing[1]) != request.rule_json
        ):
            raise AdaptConflictError("ADAPT_DEFINITION_SET_CONTENT_CONFLICT")
        payload = audit.payload(sequence)
        if (
            action != "RULE_DEFINITIONS_RETAINED"
            or payload.get("request_sha256") != request.request_sha256
            or payload.get("source_ref") != request.source_ref
            or payload.get("source_sha256") != sha256(request.source_json).hexdigest()
            or canonical_bytes(payload.get("original_source")) != request.source_json
        ):
            raise AdaptConflictError("ADAPT_DEFINITION_SET_SOURCE_CONFLICT")
        return RuleDefinitionReceipt(
            adapt_set_id=request.manifest.adapt_set_id,
            manifest_sha256=request.manifest.digest(),
            rule_versions_sha256=sha256(request.rule_json).hexdigest(),
            source_ref=request.source_ref,
            source_sha256=sha256(request.source_json).hexdigest(),
            audit_sequence=sequence,
            audit_record_hash=row_hash,
            recorded_utc_ns=recorded,
        )

    def _retain_definition_pending(
        self,
        writer: WriterConnection,
        request: _RuleDefinitionRequest,
        deadline_ns: int,
    ) -> RuleDefinitionReceipt:
        self._owned(writer)
        if not writer.transaction_active:
            raise AdaptStoreError("ADAPT_DEFINITION_CALLER_TRANSACTION_REQUIRED")
        completed = self._definition_completed(writer, request)
        if completed is not None:
            return completed
        self._deadline(deadline_ns)
        if writer._active_read_budget() is not None:  # noqa: SLF001 -- A DATA write cannot end or replace the caller's read-only lease.
            raise AdaptStoreError("ADAPT_DEFINITION_WRITE_REQUIRES_READ_LEASE_END")

        def check() -> None:
            writer.check_read_budget()
            self._deadline(deadline_ns)

        # Restore this read-only lease before any INSERT or enclosing rollback.
        with writer.read_budget(lambda: self._deadline(deadline_ns)):
            AuditLog(writer, self.clock, abort_check=check).verify_new()
            self._immutable_rules(writer, request.rules)
            check()
        self._deadline(deadline_ns)
        payload = plain_object(
            {
                "request_sha256": request.request_sha256,
                "source_ref": request.source_ref,
                "source_sha256": sha256(request.source_json).hexdigest(),
                "original_source": _object(request.source_json),
                "adaptation_set": _object(request.manifest_json),
                "rule_versions": loads_strict(request.rule_json),
                "rule_versions_sha256": sha256(request.rule_json).hexdigest(),
            }
        )
        context = AuditContext("SYSTEM", "learn.rule_definitions")
        audit = AuditLog(writer, self.clock).append_pending(
            "RULE_DEFINITIONS_RETAINED", payload, context, input_ref=request.source_ref
        )
        writer.execute(
            "INSERT INTO learn_adapt_set(adapt_set_id,manifest_hash,manifest_json,"
            "rule_version_json,audit_seq) VALUES(?,?,?,?,?)",
            (
                request.manifest.adapt_set_id,
                request.manifest.digest(),
                request.manifest_json.decode("ascii"),
                request.rule_json.decode("ascii"),
                audit.sequence,
            ),
        )
        outbox_pending(
            writer, self.clock, context, "RULE_DEFINITIONS_RETAINED", payload, audit.sequence
        )
        # Specific original row metadata, never the later global audit head.
        (recorded,) = writer.query("SELECT ts_utc_ns FROM audit_log WHERE seq=?", (audit.sequence,))
        if type(recorded[0]) is not int:
            raise AuditIntegrityError("ADAPT_DEFINITION_ORIGINAL_AUDIT_INVALID")
        receipt = RuleDefinitionReceipt(
            adapt_set_id=request.manifest.adapt_set_id,
            manifest_sha256=request.manifest.digest(),
            rule_versions_sha256=sha256(request.rule_json).hexdigest(),
            source_ref=request.source_ref,
            source_sha256=sha256(request.source_json).hexdigest(),
            audit_sequence=audit.sequence,
            audit_record_hash=audit.row_hash,
            recorded_utc_ns=recorded[0],
        )
        self._deadline(deadline_ns)
        return receipt

    def retain_definition_set_pending(
        self,
        writer: WriterConnection,
        manifest: AdaptationSet,
        rule_versions: tuple[RuleVersion, ...],
        *,
        source_ref: str,
        source_json: bytes,
        deadline_ns: int,
    ) -> RuleDefinitionReceipt:
        """Append DATA in the caller's FULL; the caller must finish that commit.

        The pending receipt is DATA until the caller's original Writer job
        completes. No configuration pointer, control event or Book is changed.
        """
        if type(deadline_ns) is not int or deadline_ns < 0:
            raise AdaptStoreError("ADAPT_ORIGINAL_DEADLINE_REQUIRED")
        request = self._definition_request(manifest, rule_versions, source_ref, source_json)
        return self._retain_definition_pending(writer, request, deadline_ns)

    async def retain_definition_set(
        self,
        manifest: AdaptationSet,
        rule_versions: tuple[RuleVersion, ...],
        *,
        source_ref: str,
        source_json: bytes,
        deadline_ns: int,
    ) -> RuleDefinitionReceipt:
        """Retain original LAB definition DATA in one FULL, without activating it."""
        if type(deadline_ns) is not int or deadline_ns < 0:
            raise AdaptStoreError("ADAPT_ORIGINAL_DEADLINE_REQUIRED")
        request = self._definition_request(manifest, rule_versions, source_ref, source_json)

        def operation(writer: WriterConnection) -> RuleDefinitionReceipt:
            self._owned(writer)
            # Completed immutable requests do not spend a renewed horizon.
            completed = self._definition_completed(writer, request)
            if completed is not None:
                return completed
            self._deadline(deadline_ns)
            with writer.transaction():
                return self._retain_definition_pending(writer, request, deadline_ns)

        task = asyncio.create_task(self.owner.run(operation), name="retain-rule-definitions")
        try:
            return await asyncio.shield(task)
        except asyncio.CancelledError as cancelled:
            while not task.done():
                try:
                    await asyncio.shield(task)
                except asyncio.CancelledError:
                    continue
                except BaseException:  # noqa: BLE001 -- Retrieve the same original job's exact failure below.
                    break
            try:
                task.result()
            except asyncio.CancelledError:
                raise cancelled from None
            except BaseException as error:  # noqa: BLE001 -- Preserve original commit failure beside cancellation.
                raise BaseExceptionGroup(
                    "rule definition cancellation and durable write failure", [cancelled, error]
                ) from None
            raise

    def rule_version_provenance_pending(
        self,
        writer: WriterConnection,
        *,
        set_id: str,
        rule_id: str,
        deadline_ns: int,
    ) -> RuleVersionProvenance | None:
        """Read one original definition inside the caller's same owned FULL transaction.

        No Writer job or transaction is opened. If the caller already owns a
        physical read lease, it remains in place; the registrar must retain its
        original deadline on that lease. The additional checks never renew it.
        """
        self._deadline(deadline_ns)
        self._owned(writer)
        if not writer.transaction_active:
            raise AdaptStoreError("ADAPT_RULE_PROVENANCE_CALLER_TRANSACTION_REQUIRED")
        if type(set_id) is not str or not set_id or type(rule_id) is not str or not rule_id:
            raise AdaptStoreError("ADAPT_RULE_PROVENANCE_IDS_REQUIRED")

        def check() -> None:
            writer.check_read_budget()
            self._deadline(deadline_ns)

        budget = (
            writer.narrow_read_budget(lambda: self._deadline(deadline_ns))
            if writer._active_read_budget() is not None  # noqa: SLF001 -- Preserve the same Writer's caller lease; never replace its physical budget.
            else writer.read_budget(lambda: self._deadline(deadline_ns))
        )
        with budget:
            check()
            AuditLog(writer, self.clock, abort_check=check).verify_new()
            original = self._set_record(writer, set_id)
            check()
            if original is None:
                return None
            manifest, rules = original
            rule = next((item for item in rules if item.rule_version_id == rule_id), None)
            check()
            if rule is None:
                return None
            rows = writer.query(
                "SELECT s.audit_seq,a.row_hash,a.ts_utc_ns FROM learn_adapt_set AS s "
                "JOIN audit_log AS a ON a.seq=s.audit_seq WHERE s.adapt_set_id=?",
                (set_id,),
            )
            if not rows:
                raise AuditIntegrityError("ADAPT_RULE_PROVENANCE_ORIGINAL_AUDIT_UNAVAILABLE")
            sequence, row_hash, utc_ns = rows[0]
            if type(sequence) is not int or type(row_hash) is not str or type(utc_ns) is not int:
                raise AuditIntegrityError("ADAPT_RULE_PROVENANCE_ORIGINAL_AUDIT_INVALID")
            body = rule.canonical_bytes()
            result = RuleVersionProvenance(
                adapt_set_id=manifest.adapt_set_id,
                manifest_sha256=manifest.digest(),
                rule_version_id=rule.rule_version_id,
                rule_version_json=body,
                rule_version_sha256=sha256(body).hexdigest(),
                audit_sequence=sequence,
                audit_record_hash=row_hash,
                recorded_utc_ns=utc_ns,
            )
            check()
            return result

    def event_pending(self, writer: WriterConnection, event_id: str) -> JsonObject | None:
        """Read the original effect on the caller's existing owned FULL transaction."""
        self._owned(writer)
        if not writer.transaction_active:
            raise AdaptStoreError("ADAPT_EVENT_TRANSACTION_REQUIRED")
        audit = AuditLog(writer, self.clock)
        audit.verify_new()
        rows = writer.query(
            "SELECT event_json,audit_seq FROM learn_adapt_event WHERE event_id=?", (event_id,)
        )
        if not rows:
            return None
        raw, sequence = rows[0]
        if type(raw) is not str or type(sequence) is not int:
            raise AdaptStoreError("ADAPT_EVENT_SHAPE_REFUSED")
        result = _object(raw)
        if audit.payload(sequence).get("adaptation_event") != result:
            raise AuditIntegrityError("ADAPT_EVENT_ORIGINAL_MISMATCH")
        self._human_event(writer, result)
        return result

    def rollback_acks_pending(
        self, writer: WriterConnection, action_digest: str
    ) -> tuple[JsonObject, ...]:
        """Existing audited adaptation events are the receipts; no second ledger is made."""
        self._owned(writer)
        rows = writer.query(
            "SELECT event_id FROM learn_adapt_event WHERE "
            "json_extract(event_json,'$.rollback_ack.action_digest')=? ORDER BY sequence",
            (action_digest,),
        )
        result = []
        for (event_id,) in rows:
            if type(event_id) is not str:
                raise AdaptStoreError("ADAPT_EVENT_SHAPE_REFUSED")
            event = self.event_pending(writer, event_id)
            if event is not None:
                result.append(event)
        return tuple(result)

    def rollback_input_pending(self, writer: WriterConnection, input_id: str) -> bytes:
        self._owned(writer)
        if not writer.transaction_active:
            raise AdaptStoreError("ADAPT_ROLLBACK_TRANSACTION_REQUIRED")
        raw = LearnTrainingRepository(self.owner).gate_input_pending(writer, input_id)
        sequence = writer.query(
            "SELECT audit_seq FROM learn_gate_input WHERE input_id=?", (input_id,)
        )[0][0]
        if type(sequence) is not int:
            raise AuditIntegrityError("ADAPT_ROLLBACK_INPUT_INVALID")
        payload = AuditLog(writer, self.clock).payload(sequence)
        document = _object(raw)
        if (
            payload.get("source_event_id") != document.get("source_event_id")
            or payload.get("source_sha256") != document.get("source_sha256")
            or sha256(canonical_bytes(payload.get("original_source"))).hexdigest()
            != document.get("source_sha256")
        ):
            raise AuditIntegrityError("ADAPT_ROLLBACK_ORIGINAL_SOURCE_MISMATCH")
        return raw

    def set_pending(
        self, writer: WriterConnection, set_id: str
    ) -> tuple[AdaptationSet, tuple[RuleVersion, ...]] | None:
        self._owned(writer)
        if not writer.transaction_active:
            raise AdaptStoreError("ADAPT_SET_TRANSACTION_REQUIRED")
        return self._set_record(writer, set_id)

    async def event(self, event_id: str, *, deadline_ns: int) -> JsonObject | None:
        def operation(writer: WriterConnection) -> JsonObject | None:
            self._deadline(deadline_ns)
            with writer.transaction():
                result = self.event_pending(writer, event_id)
                self._deadline(deadline_ns)
                return result

        return await self.owner.run(operation)

    def scoped_rollback_pending(
        self,
        writer: WriterConnection,
        *,
        expected: AdaptSnapshot,
        gate: GateRunRef,
        event_id: str,
        prepare: Callable[[WriterConnection, AdaptSnapshot, bytes], ScopedRollbackPublication],
        deadline_ns: int,
    ) -> None:
        self._owned(writer)
        if not writer.transaction_active:
            raise AdaptStoreError("ADAPT_ROLLBACK_TRANSACTION_REQUIRED")
        self._deadline(deadline_ns)
        training = LearnTrainingRepository(self.owner)
        AuditLog(writer, self.clock).verify_new()
        request = plain_object(
            {
                "event_id": event_id,
                "run_id": gate.run_id,
                "revision": gate.revision,
                "state_hash": gate.state_hash,
            }
        )
        request_hash = content_hash(request)
        prior = training._gate_operation(writer, event_id)  # noqa: SLF001 -- Same Store-owned operation decoder.
        if prior is not None:
            if prior[0] != request_hash or self.event_pending(writer, event_id) is None:
                raise AdaptConflictError("ADAPT_ROLLBACK_OPERATION_REUSED")
            return
        current = self._capture(writer)
        self._same(current, expected)
        raw = self.gate_pending(writer, gate)
        publication = prepare(writer, current, raw)
        event = publication.event
        before_control = _object(current.event_json or b"{}").get("control")
        after_control = event.get("control")
        cause = f"rollback-pending:{gate.run_id}"
        if type(before_control) is not dict or type(after_control) is not dict:
            raise AdaptStoreError("ADAPT_ROLLBACK_CONTROL_UNAVAILABLE")
        old_holds, new_holds = before_control.get("safe_holds"), after_control.get("safe_holds")
        if (
            type(old_holds) is not list
            or type(new_holds) is not list
            or any(type(item) is not str for item in (*old_holds, *new_holds))
            or set(old_holds) - {cause} != set(new_holds) - {cause}
            or before_control | {"safe_holds": new_holds} != after_control
        ):
            raise AdaptConflictError("ADAPT_ROLLBACK_CONTROL_CHANGED")
        if (
            event.get("event_id") != event_id
            or event.get("sequence") != current.event_sequence + 1
            or _object(publication.original_row).get("actor")
            != {"kind": "SYSTEM", "role": None, "episode_id": None}
            or _object(publication.original_row).get("version") != current.config_version + 1
        ):
            raise AdaptConflictError("ADAPT_ROLLBACK_PUBLICATION_CHANGED")
        epoch = training._gate_state(writer, publication.epoch_key, epoch=True)  # noqa: SLF001 -- Same original epoch CAS, unchanged budget.
        if epoch is None:
            raise AdaptStoreError("ADAPT_ROLLBACK_EPOCH_UNAVAILABLE")
        result = canonical_bytes(
            {
                "operation_id": event_id,
                "run_revision": gate.revision + 1,
                "epoch_revision": epoch[0] + 1,
                "run": loads_strict(publication.run_json),
                "epoch": loads_strict(epoch[1]),
            }
        )
        self._publication_pending(
            writer,
            manifest=publication.manifest,
            original_row=publication.original_row,
            event=event,
            rule_versions=current.rule_versions,
        )
        training.gate_commit_pending(
            writer,
            operation_id=event_id,
            request_sha256=request_hash,
            run_id=gate.run_id,
            expected_run_revision=gate.revision,
            run_json=publication.run_json,
            epoch_key=publication.epoch_key,
            expected_epoch_revision=epoch[0],
            epoch_json=epoch[1],
            result_json=result,
        )
        self._deadline(deadline_ns)

    async def scoped_rollback(
        self,
        *,
        expected: AdaptSnapshot,
        gate: GateRunRef,
        event_id: str,
        prepare: Callable[[WriterConnection, AdaptSnapshot, bytes], ScopedRollbackPublication],
        deadline_ns: int,
    ) -> AdaptSnapshot:
        def operation(writer: WriterConnection) -> AdaptSnapshot:
            require_native_core()
            with writer.transaction():
                self.scoped_rollback_pending(
                    writer,
                    expected=expected,
                    gate=gate,
                    event_id=event_id,
                    prepare=prepare,
                    deadline_ns=deadline_ns,
                )
            return self._capture(writer)

        return await self.owner.run(operation)

    def _same(self, current: AdaptSnapshot, expected: AdaptSnapshot) -> None:
        before = None if current.manifest is None else current.manifest.digest()
        wanted = None if expected.manifest is None else expected.manifest.digest()
        if (current.config_version, current.event_sequence, before) != (
            expected.config_version,
            expected.event_sequence,
            wanted,
        ):
            raise AdaptConflictError("ADAPT_POINTER_OR_CONTROL_CHANGED")

    def gate_pending(self, writer: WriterConnection, gate: GateRunRef) -> bytes:
        self._owned(writer)
        if not writer.transaction_active:
            raise AdaptStoreError("ADAPT_GATE_TRANSACTION_REQUIRED")
        stored = LearnTrainingRepository(self.owner)._gate_state(  # noqa: SLF001 -- Existing Store-owned atomic row decoder, no second reader.
            writer, gate.run_id, epoch=False
        )
        if stored is None:
            raise AdaptStoreError("ADAPT_GATE_STATE_UNAVAILABLE")
        revision, raw = stored
        if revision != gate.revision or content_hash(_object(raw)) != gate.state_hash:
            raise AdaptConflictError("ADAPT_GATE_REVISION_CHANGED")
        return raw

    def original_gate_pending(self, writer: WriterConnection, gate: GateRunRef) -> bytes:
        """The immutable admitted revision named by an original applied effect."""
        self._owned(writer)
        if not writer.transaction_active:
            raise AdaptStoreError("ADAPT_GATE_TRANSACTION_REQUIRED")
        rows = writer.query(
            "SELECT state_json,audit_seq FROM learn_gate_state WHERE run_id=? AND revision=?",
            (gate.run_id, gate.revision),
        )
        if not rows:
            raise AdaptStoreError("ADAPT_ORIGINAL_GATE_UNAVAILABLE")
        body, sequence = rows[0]
        if type(body) is not str or type(sequence) is not int:
            raise AuditIntegrityError("ADAPT_ORIGINAL_GATE_INVALID")
        payload = AuditLog(writer, self.clock).payload(sequence)
        if (
            payload.get("run_id") != gate.run_id
            or payload.get("run_revision") != gate.revision
            or canonical_bytes(payload.get("run")) != body.encode("ascii")
            or content_hash(_object(body)) != gate.state_hash
        ):
            raise AuditIntegrityError("ADAPT_ORIGINAL_GATE_AUDIT_MISMATCH")
        return body.encode("ascii")

    async def gate_state(self, gate: GateRunRef, *, deadline_ns: int) -> bytes:
        def operation(writer: WriterConnection) -> bytes:
            self._deadline(deadline_ns)
            with writer.transaction():
                self._owned(writer)
                AuditLog(writer, self.clock).verify_new()
                result = self.gate_pending(writer, gate)
                self._deadline(deadline_ns)
                return result

        return await self.owner.run(operation)

    def _publication_pending(
        self,
        writer: WriterConnection,
        *,
        manifest: AdaptationSet,
        original_row: bytes,
        event: JsonObject,
        rule_version_json: str | None = None,
        rule_versions: tuple[RuleVersion, ...] | None = None,
    ) -> None:
        if rule_version_json is not None:
            raise AdaptStoreError("ADAPT_ORIGINAL_RULE_VERSION_TUPLE_REQUIRED")
        rules = None if rule_versions is None else _ordered_rules(manifest, rule_versions)
        rules_json = None if rules is None else _rule_bytes(rules)
        if rules is not None:
            self._immutable_rules(writer, rules)
        original = _object(original_row)
        actor = original.get("actor")
        value_json = original.get("value_json")
        version, timestamp = original.get("version"), original.get("ts_utc_ns")
        sequence = event.get("sequence")
        if (
            original.get("key") != ACTIVE_SET_KEY
            or original.get("key_class") != "S"
            or type(actor) is not dict
            or actor.get("kind") not in {"SYSTEM", "HUMAN"}
            or type(value_json) is not str
            or type(version) is not int
            or type(timestamp) is not int
            or type(sequence) is not int
            or loads_strict(value_json.encode("utf-8")) != manifest.adapt_set_id
        ):
            raise AdaptStoreError("ADAPT_ORIGINAL_SYSTEM_POINTER_REFUSED")
        native = ConfigRow(
            key=ACTIVE_SET_KEY,
            version=version,
            class_tag="S",
            value_json=value_json,
            value_hash=content_hash(manifest.adapt_set_id),
            actor=str(actor["kind"]),
            ts_utc_ns=timestamp,
        )
        existing = self._set_record(writer, manifest.adapt_set_id)
        if existing is not None:
            if existing[0].canonical_bytes() != manifest.canonical_bytes():
                raise AdaptConflictError("ADAPT_SET_ID_ALREADY_NAMES_OTHER_BYTES")
            if rules is None or existing[1] != rules:
                raise AdaptConflictError("ADAPT_SET_RULE_VERSIONS_CHANGED")
        payload = plain_object(
            {
                "configuration_row": original,
                "effects": {effect_key(native): effect_hash(native)},
                "adaptation_set": _object(manifest.canonical_bytes()),
                "adaptation_event": event,
            }
        )
        if rules_json is not None:
            payload.update(
                plain_object(
                    {
                        "rule_versions": loads_strict(rules_json),
                        "rule_versions_sha256": sha256(rules_json).hexdigest(),
                    }
                )
            )
        audit = AuditLog(writer, self.clock).append_pending(
            "ADAPT_ACTIVATED",
            payload,
            AuditContext(str(actor["kind"]), "AdaptActivator"),
            input_ref=str(event["event_id"]),
        )
        if existing is None:
            writer.execute(
                "INSERT INTO learn_adapt_set(adapt_set_id,manifest_hash,manifest_json,"
                "rule_version_json,audit_seq) VALUES(?,?,?,?,?)",
                (
                    manifest.adapt_set_id,
                    manifest.digest(),
                    manifest.canonical_bytes().decode("utf-8"),
                    None if rules_json is None else rules_json.decode("utf-8"),
                    audit.sequence,
                ),
            )
        writer.execute(
            "INSERT INTO learn_adapt_event(event_id,sequence,kind,event_json,audit_seq) "
            "VALUES(?,?,?,?,?)",
            (
                str(event["event_id"]),
                sequence,
                str(event["kind"]),
                canonical_json(event),
                audit.sequence,
            ),
        )
        insert_pending(writer, native, audit.sequence)
        outbox_pending(
            writer,
            self.clock,
            AuditContext(str(actor["kind"]), "AdaptActivator"),
            "ADAPT_ACTIVATED",
            event,
            audit.sequence,
        )

    def _publication_rules(
        self,
        current: AdaptSnapshot,
        manifest: AdaptationSet,
        candidate: AdaptCandidate | None,
        supplied: tuple[RuleVersion, ...] | None,
    ) -> tuple[RuleVersion, ...]:
        if current.manifest is None:
            if supplied is None:
                raise AdaptStoreError("ADAPT_ORIGINAL_RULE_VERSIONS_UNAVAILABLE")
            return _ordered_rules(manifest, supplied)
        if candidate is None:
            raise AdaptStoreError("ADAPT_ORIGINAL_CANDIDATE_REQUIRED")
        if supplied is not None and supplied != current.rule_versions:
            raise AdaptConflictError("ADAPT_CALLER_RULE_VERSION_REPLACEMENT_REFUSED")
        if not current.rule_versions:
            raise AdaptStoreError("ADAPT_ORIGINAL_RULE_VERSIONS_UNAVAILABLE")
        rules = current.rule_versions
        generated = candidate.new_rule_version
        if generated is not None:
            existing = next(
                (rule for rule in rules if rule.rule_version_id == generated.rule_version_id),
                None,
            )
            if existing is not None and existing.canonical_bytes() != generated.canonical_bytes():
                raise AdaptConflictError("ADAPT_RULE_VERSION_ID_ALREADY_NAMES_OTHER_BYTES")
            if existing is None:
                rules = (*rules, generated)
        return _ordered_rules(manifest, rules)

    async def publish(  # noqa: C901, PLR0913 -- One original FULL transaction keeps publication inputs and CAS together.
        self,
        *,
        expected: AdaptSnapshot,
        manifest: AdaptationSet,
        original_row: bytes,
        event: JsonObject,
        candidate: AdaptCandidate | None,
        gate: GateRunRef | None,
        final_check: Callable[[WriterConnection, AdaptSnapshot], None] | None,
        deadline_ns: int,
        rule_versions: tuple[RuleVersion, ...] | None = None,
    ) -> AdaptSnapshot:
        def operation(writer: WriterConnection) -> AdaptSnapshot:  # noqa: C901, PLR0912 -- Keep audit, materialization and commit in one failure-visible unit.
            require_native_core()
            self._deadline(deadline_ns)
            with writer.transaction():
                current = self._capture(writer)
                original = _object(original_row)
                if original.get("actor") != {"kind": "SYSTEM", "role": None, "episode_id": None}:
                    raise AdaptStoreError("ADAPT_SYSTEM_CALLER_REQUIRED")
                # An identical completed request is recovered, never emitted twice.
                replay = writer.query(
                    "SELECT event_json FROM learn_adapt_event WHERE event_id=?",
                    (str(event["event_id"]),),
                )
                if replay:
                    if replay != [(canonical_json(event),)]:
                        raise AdaptConflictError("ADAPT_OPERATION_ID_REUSED")
                    original_set = self._set_record(writer, manifest.adapt_set_id)
                    if original_set is None or original_set[0] != manifest:
                        raise AdaptConflictError("ADAPT_OPERATION_MANIFEST_CHANGED")
                    if rule_versions is not None and (
                        _ordered_rules(manifest, rule_versions) != original_set[1]
                    ):
                        raise AdaptConflictError("ADAPT_OPERATION_RULE_VERSIONS_CHANGED")
                    if (
                        candidate is not None
                        and candidate.new_rule_version is not None
                        and (candidate.new_rule_version not in original_set[1])
                    ):
                        raise AdaptConflictError("ADAPT_OPERATION_RULE_VERSIONS_CHANGED")
                    return current
                self._same(current, expected)
                if event.get("sequence") != current.event_sequence + 1:
                    raise AdaptConflictError("ADAPT_CONTROL_SEQUENCE_CHANGED")
                if _object(original_row).get("version") != current.config_version + 1:
                    raise AdaptConflictError("ADAPT_CONFIGURATION_VERSION_CHANGED")
                publication_rules = self._publication_rules(
                    current, manifest, candidate, rule_versions
                )
                if current.manifest is None:
                    if (
                        candidate is not None
                        or gate is not None
                        or manifest.parent_ads_id is not None
                    ):
                        raise AdaptStoreError("ADAPT_GENESIS_REQUIRED")
                    if any(cell.state is not RuleState.PROBATION for cell in manifest.cells):
                        raise AdaptStoreError("ADAPT_GENESIS_STARTS_IN_PROBATION")
                elif candidate is None:
                    raise AdaptStoreError("ADAPT_ORIGINAL_CANDIDATE_REQUIRED")
                else:
                    record = candidate.record
                    if (
                        record.before_hash != current.manifest.digest()
                        or record.after_hash != manifest.digest()
                        or candidate.manifest != manifest
                    ):
                        raise AdaptConflictError("ADAPT_CANDIDATE_SOURCE_CHANGED")
                    if gate is None:
                        raise AdaptStoreError("ADAPT_DURABLE_GATE_REQUIRED")
                    self.gate_pending(writer, gate)
                    if final_check is None:
                        raise AdaptStoreError("ADAPT_CURRENT_GATE_RECHECK_REQUIRED")
                    final_check(writer, current)
                    previous = _object(current.event_json or b"{}")
                    if event.get("control") != previous.get("control"):
                        raise AdaptConflictError("ADAPT_ACTIVATION_CANNOT_CHANGE_CONTROL")
                self._publication_pending(
                    writer,
                    manifest=manifest,
                    original_row=original_row,
                    event=event,
                    rule_versions=publication_rules,
                )
                self._deadline(deadline_ns)
            # This call cannot return until WriterConnection's real COMMIT finished.
            return self._capture(writer)

        return await self.owner.run(operation)

    async def control(  # noqa: C901, PLR0915 -- One authenticated command and its exact atomic effect.
        self,
        *,
        expected: AdaptSnapshot,
        event: JsonObject,
        restored: AdaptationSet | None,
        original_row: bytes | None,
        human_pending: Callable[[WriterConnection, bytes], AuditHead] | None,
        deadline_ns: int,
    ) -> AdaptSnapshot:
        """Persist restrictive SYSTEM alarms or an original authenticated HUMAN command.

        human_pending is the native ingress operation, not a boolean. It must
        authenticate the actual peer/confirmation and append its original command
        audit row on this writer; an unavailable ingress cannot release a hold.
        """

        def operation(writer: WriterConnection) -> AdaptSnapshot:  # noqa: C901, PLR0912, PLR0915 -- Preserve the original authorization/rollback transaction.
            require_native_core()
            self._deadline(deadline_ns)
            with writer.transaction():
                current = self._capture(writer)
                prior = writer.query(
                    "SELECT event_json FROM learn_adapt_event WHERE event_id=?",
                    (str(event["event_id"]),),
                )
                if prior:
                    prior_json = prior[0][0]
                    if type(prior_json) is not str:
                        raise AdaptStoreError("ADAPT_EVENT_SHAPE_REFUSED")
                    original_event = _object(prior_json)
                    original_event.pop("human_request", None)
                    original_event.pop("authorization_audit_seq", None)
                    if original_event != event:
                        raise AdaptConflictError("ADAPT_OPERATION_ID_REUSED")
                    return current
                self._same(current, expected)
                sequence = current.event_sequence + 1
                if event.get("sequence") != sequence:
                    raise AdaptConflictError("ADAPT_CONTROL_SEQUENCE_CHANGED")
                old = _object(current.event_json or b"{}")
                kind = event.get("kind")
                actor = "SYSTEM"
                stored_event = dict(event)
                if kind == "SAFE_HOLD":
                    before_control, after_control = old.get("control"), event.get("control")
                    if type(before_control) is not dict or type(after_control) is not dict:
                        raise AdaptStoreError("ADAPT_CONTROL_UNAVAILABLE")
                    before_holds, after_holds = (
                        before_control.get("safe_holds"),
                        after_control.get("safe_holds"),
                    )
                    if (
                        type(before_holds) is not list
                        or type(after_holds) is not list
                        or not set(before_holds) < set(after_holds)
                        or (before_control | {"safe_holds": after_holds}) != after_control
                        or restored is not None
                        or original_row is not None
                    ):
                        raise AdaptStoreError("ADAPT_SYSTEM_CONTROL_ONLY_RESTRICTS")
                else:
                    if human_pending is None:
                        raise AdaptStoreError("ADAPT_NATIVE_HUMAN_INGRESS_UNAVAILABLE")
                    command = event.get("command")
                    if type(command) is not dict:
                        raise AdaptStoreError("ADAPT_ORIGINAL_HUMAN_COMMAND_REQUIRED")
                    request = plain_object(
                        {
                            "event": event,
                            "target_set_id": None if restored is None else restored.adapt_set_id,
                        }
                    )
                    authorization = human_pending(writer, canonical_bytes(request))
                    original = AuditLog(writer, self.clock).payload(authorization.sequence)
                    metadata = writer.query(
                        "SELECT actor FROM audit_log WHERE seq=?",
                        (authorization.sequence,),
                    )
                    if metadata != [("HUMAN",)] or original.get("learn_adapt_command") != request:
                        raise AdaptStoreError("ADAPT_NATIVE_HUMAN_COMMAND_NOT_BOUND")
                    actor = "HUMAN"
                    stored_event["human_request"] = request
                    stored_event["authorization_audit_seq"] = authorization.sequence
                if restored is not None:
                    original_set = self._set_record(writer, restored.adapt_set_id)
                    if (
                        original_set is None
                        or original_set[0] != restored
                        or original_row is None
                        or current.manifest is None
                    ):
                        raise AdaptStoreError("ADAPT_RESTORE_ORIGINAL_UNAVAILABLE")
                    document = _object(original_row)
                    if document.get("actor") != {"kind": "HUMAN", "role": None, "episode_id": None}:
                        raise AdaptStoreError("ADAPT_RESTORE_REQUIRES_NATIVE_HUMAN")
                    if document.get("version") != current.config_version + 1:
                        raise AdaptConflictError("ADAPT_CONFIGURATION_VERSION_CHANGED")
                    self._publication_pending(
                        writer,
                        manifest=original_set[0],
                        original_row=original_row,
                        event=stored_event,
                        rule_versions=original_set[1],
                    )
                else:
                    audit = AuditLog(writer, self.clock).append_pending(
                        "ADAPT_CONTROL",
                        {"adaptation_event": stored_event},
                        AuditContext(actor, "AdaptActivator"),
                        input_ref=str(event["event_id"]),
                    )
                    writer.execute(
                        "INSERT INTO learn_adapt_event(event_id,sequence,kind,event_json,audit_seq)"
                        " VALUES(?,?,?,?,?)",
                        (
                            str(event["event_id"]),
                            sequence,
                            str(kind),
                            canonical_json(stored_event),
                            audit.sequence,
                        ),
                    )
                    outbox_pending(
                        writer,
                        self.clock,
                        AuditContext(actor, "AdaptActivator"),
                        "ADAPT_CONTROL",
                        stored_event,
                        audit.sequence,
                    )
                self._deadline(deadline_ns)
            return self._capture(writer)

        return await self.owner.run(operation)
