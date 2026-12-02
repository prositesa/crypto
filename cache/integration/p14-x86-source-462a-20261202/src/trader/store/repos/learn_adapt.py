"""Adaptation effects through the existing Core FULL writer and config pointer.

No connection, writer, scheduler or replacement pointer is created. A SYSTEM
publication requires the installed Core account's real process identity. HUMAN
commands remain unavailable until the original native ingress is composed.
"""

from __future__ import annotations

import os
import pwd
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

from trader.store.audit_db import AuditContext, AuditIntegrityError, AuditLog
from trader.store.migrate import require_full
from trader.store.repos.base import effect_hash, effect_key, insert_pending, outbox_pending
from trader.store.repos.configuration import _original_row
from trader.store.repos.learn_training import LearnTrainingRepository
from trader.store.repos.models import ConfigRow
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.learn_adapt import AdaptationSet, AdaptCandidate, RuleState
from trader_domain.risk_records import canonical_json, content_hash, plain_object

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.store.audit_db import AuditHead
    from trader.store.connection import WriterConnection
    from trader.store.writer_thread import WriterThread
    from trader_domain.risk_records import JsonObject

ACTIVE_SET_KEY: Final = "adapt.active_set"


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

    def _set(self, writer: WriterConnection, set_id: str) -> AdaptationSet | None:
        rows = writer.query(
            "SELECT manifest_hash,manifest_json,audit_seq FROM learn_adapt_set "
            "WHERE adapt_set_id=?",
            (set_id,),
        )
        if not rows:
            return None
        digest, raw, sequence = rows[0]
        if type(digest) is not str or type(raw) is not str or type(sequence) is not int:
            raise AdaptStoreError("ADAPT_STORED_SET_SHAPE_REFUSED")
        manifest = AdaptationSet.from_bytes(raw.encode("utf-8"))
        original = AuditLog(writer, self.clock).payload(sequence).get("adaptation_set")
        if (
            manifest.adapt_set_id != set_id
            or manifest.digest() != digest
            or canonical_bytes(original) != manifest.canonical_bytes()
        ):
            raise AuditIntegrityError("ADAPT_SET_ORIGINAL_MISMATCH")
        return manifest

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
        manifest = self._set(writer, set_id)
        if manifest is None:
            raise AdaptStoreError("ADAPT_POINTER_SET_UNAVAILABLE")
        pointer_event = AuditLog(writer, self.clock).payload(audit_sequence).get("adaptation_event")
        if type(pointer_event) is not dict:
            raise AuditIntegrityError("ADAPT_POINTER_EVENT_UNAVAILABLE")
        self._human_event(writer, pointer_event)
        return AdaptSnapshot(manifest, version, event_sequence, event_raw)

    async def capture(self, *, deadline_ns: int) -> AdaptSnapshot:
        def operation(writer: WriterConnection) -> AdaptSnapshot:
            self._deadline(deadline_ns)
            with writer.transaction():
                result = self._capture(writer)
                self._deadline(deadline_ns)
                return result

        return await self.owner.run(operation)

    async def stored_set(self, set_id: str, *, deadline_ns: int) -> AdaptationSet | None:
        def operation(writer: WriterConnection) -> AdaptationSet | None:
            self._deadline(deadline_ns)
            with writer.transaction():
                self._owned(writer)
                AuditLog(writer, self.clock).verify_new()
                result = self._set(writer, set_id)
                self._deadline(deadline_ns)
                return result

        return await self.owner.run(operation)

    async def event(self, event_id: str, *, deadline_ns: int) -> JsonObject | None:
        def operation(writer: WriterConnection) -> JsonObject | None:
            self._deadline(deadline_ns)
            with writer.transaction():
                self._owned(writer)
                audit = AuditLog(writer, self.clock)
                audit.verify_new()
                rows = writer.query(
                    "SELECT event_json,audit_seq FROM learn_adapt_event WHERE event_id=?",
                    (event_id,),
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
                self._deadline(deadline_ns)
                return result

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
        rule_version_json: str | None,
    ) -> None:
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
        existing = self._set(writer, manifest.adapt_set_id)
        if existing is not None and existing.canonical_bytes() != manifest.canonical_bytes():
            raise AdaptConflictError("ADAPT_SET_ID_ALREADY_NAMES_OTHER_BYTES")
        payload = plain_object(
            {
                "configuration_row": original,
                "effects": {effect_key(native): effect_hash(native)},
                "adaptation_set": _object(manifest.canonical_bytes()),
                "adaptation_event": event,
            }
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
                    rule_version_json,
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
                    return current
                self._same(current, expected)
                if event.get("sequence") != current.event_sequence + 1:
                    raise AdaptConflictError("ADAPT_CONTROL_SEQUENCE_CHANGED")
                if _object(original_row).get("version") != current.config_version + 1:
                    raise AdaptConflictError("ADAPT_CONFIGURATION_VERSION_CHANGED")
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
                    rule_version_json=None
                    if candidate is None or candidate.new_rule_version is None
                    else candidate.new_rule_version.canonical_bytes().decode("utf-8"),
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
                    original_set = self._set(writer, restored.adapt_set_id)
                    if original_set != restored or original_row is None or current.manifest is None:
                        raise AdaptStoreError("ADAPT_RESTORE_ORIGINAL_UNAVAILABLE")
                    document = _object(original_row)
                    if document.get("actor") != {"kind": "HUMAN", "role": None, "episode_id": None}:
                        raise AdaptStoreError("ADAPT_RESTORE_REQUIRES_NATIVE_HUMAN")
                    if document.get("version") != current.config_version + 1:
                        raise AdaptConflictError("ADAPT_CONFIGURATION_VERSION_CHANGED")
                    self._publication_pending(
                        writer,
                        manifest=original_set,
                        original_row=original_row,
                        event=stored_event,
                        rule_version_json=None,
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
