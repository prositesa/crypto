"""One native per-version interval publication on the original Core FULL writer.

No timer, queue, writer, stage transition or persistence counter is created here.
The caller supplies a current original policy reference, member and immutable H.
Each due call emits at most one event; elapsed intervals are never replayed as
catch-up counts. The original desk remains the only counter/effect consumer.
"""

from __future__ import annotations

import asyncio
import hashlib
from dataclasses import dataclass
from decimal import Decimal
from typing import TYPE_CHECKING, Literal

from trader.store.audit_db import AuditContext, AuditHead, AuditIntegrityError, AuditLog, now
from trader.store.migrate import require_full
from trader.store.promotion_policy_records import PolicyMember
from trader.store.repos.base import outbox_pending
from trader.store.repos.events import OutboxEvent, read_events
from trader_domain.canonical_json import canonical_sha256, content_id, loads_strict
from trader_domain.promo_pin import counts_toward_persistence
from trader_domain.promo_stage import Stage
from trader_domain.risk_records import JsonObject, canonical_json, plain_object

if TYPE_CHECKING:
    from contextlib import AbstractContextManager

    from trader.store.connection import WriterConnection
    from trader.store.repos.promotion_policy import PromotionPolicyRepository
    from trader_domain.promotion_models import SourceReference

INTERVAL_ACTION = "LEARN_EVAL_INTERVAL_PUBLISHED"
INTERVAL_KIND = "EVAL_INTERVAL"
INTERVAL_FORMAT = "learn-eval-interval.v1"
_COMPONENT = "LearningSchedule"
_HASH_HEX_BYTES = 2 * hashlib.sha256().digest_size
_CONTEXT = AuditContext("SYSTEM", _COMPONENT)


class LearningScheduleError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class StoredEvaluationInterval:
    """Original event and specific Core audit metadata; no promotion permission."""

    event: OutboxEvent
    audit: AuditHead
    payload_sha256: str
    recorded_utc_ns: int
    artifact_id: str
    payload_bytes: bytes


@dataclass(frozen=True, slots=True)
class EvaluationIntervalUnavailable:
    reason: Literal["CURRENT_POLICY_UNAVAILABLE", "STATE_UNINITIALIZED", "RETIRED"]


@dataclass(frozen=True, slots=True)
class EvaluationIntervalNotDue:
    anchor_utc_ns: int
    captured_utc_ns: int


type EvaluationIntervalPublication = (
    StoredEvaluationInterval | EvaluationIntervalUnavailable | EvaluationIntervalNotDue
)


@dataclass(frozen=True, slots=True)
class _ScheduleSource:
    document: JsonObject
    stage_entered_ns: int
    previous_counted_ns: int | None
    interval_s: Decimal


class LearnScheduleRepository:
    def __init__(
        self,
        policies: PromotionPolicyRepository,
        *,
        max_event_bytes: int,
        max_source_bytes: int,
        max_audit_rows: int,
        max_audit_bytes: int,
    ) -> None:
        if any(
            type(bound) is not int or bound < 1
            for bound in (max_event_bytes, max_source_bytes, max_audit_rows, max_audit_bytes)
        ):
            raise LearningScheduleError("LEARNING_SCHEDULE_ALLOCATIONS_REQUIRED")
        self.policies, self.owner, self.clock = policies, policies.owner, policies.clock
        if self.owner.schema.database_name != "core.db" or self.owner.clock is not self.clock:
            raise LearningScheduleError("LEARNING_SCHEDULE_ORIGINAL_CORE_REQUIRED")
        self.max_event_bytes, self.max_source_bytes = max_event_bytes, max_source_bytes
        self.max_audit_rows, self.max_audit_bytes = max_audit_rows, max_audit_bytes

    def _deadline(self, deadline_ns: int) -> None:
        if type(deadline_ns) is not int or deadline_ns < 0:
            raise LearningScheduleError("LEARNING_SCHEDULE_ORIGINAL_DEADLINE_REQUIRED")
        if self.clock.monotonic_ns() >= deadline_ns:
            raise TimeoutError("LEARNING_SCHEDULE_DEADLINE_ENDED")

    def _check(self, writer: WriterConnection, deadline_ns: int) -> None:
        writer.check_read_budget()
        self._deadline(deadline_ns)

    def _owned(self, writer: WriterConnection, deadline_ns: int) -> None:
        self._check(writer, deadline_ns)
        if not self.owner.audit_connection_is_owned(writer) or not writer.transaction_active:
            raise LearningScheduleError("LEARNING_SCHEDULE_CALLER_FULL_REQUIRED")
        require_full(writer)

    def _budget(self, writer: WriterConnection, deadline_ns: int) -> AbstractContextManager[None]:
        if writer._active_read_budget() is not None:  # noqa: SLF001 -- Narrow the caller's original physical SQL lease.
            return writer.narrow_read_budget(lambda: self._deadline(deadline_ns))
        return writer.read_budget(lambda: self._deadline(deadline_ns))

    def _audit(self, writer: WriterConnection, deadline_ns: int) -> AuditLog:
        return AuditLog(writer, self.clock, abort_check=lambda: self._check(writer, deadline_ns))

    def _prefix(self, writer: WriterConnection, deadline_ns: int) -> AuditHead:
        self._check(writer, deadline_ns)
        ((rows, size),) = writer.query(
            "SELECT COUNT(*),COALESCE(SUM(length(CAST(payload_json AS BLOB))),0) FROM audit_log"
        )
        if type(rows) is not int or type(size) is not int or min(rows, size) < 0:
            raise AuditIntegrityError("LEARNING_SCHEDULE_AUDIT_SIZE_INVALID")
        if rows > self.max_audit_rows or size > self.max_audit_bytes:
            raise LearningScheduleError("LEARNING_SCHEDULE_AUDIT_ALLOCATION_LIMIT")
        return self._audit(writer, deadline_ns).verify_new()

    def _body(
        self,
        writer: WriterConnection,
        payload: JsonObject,
        sequence: int,
    ) -> str:
        source_names = (
            "member",
            "policy_source",
            "policy_members",
            "current_lane_proofs",
            "snapshot",
        )
        names = {
            *source_names,
            "format",
            "source_binding_sha256",
            "source_cut",
            "captured_utc_ns",
            "anchor_utc_ns",
            "interval_s",
            "prior_publication",
            "artifact_id",
        }
        if set(payload) != names or canonical_sha256(
            {name: payload[name] for name in source_names}
        ) != payload.get("source_binding_sha256"):
            raise AuditIntegrityError("LEARNING_SCHEDULE_ORIGINAL_SOURCE_BINDING_CHANGED")
        artifact = payload.get("artifact_id")
        base = {name: value for name, value in payload.items() if name != "artifact_id"}
        if type(artifact) is not str or artifact != content_id("lei_", base):
            raise AuditIntegrityError("LEARNING_SCHEDULE_ORIGINAL_ARTIFACT_CHANGED")
        cut = payload.get("source_cut")
        if type(cut) is not dict or set(cut) != {"database_name", "sequence", "row_hash"}:
            raise AuditIntegrityError("LEARNING_SCHEDULE_SOURCE_CUT_REQUIRED")
        cut_sequence, cut_hash = cut["sequence"], cut["row_hash"]
        if (
            cut["database_name"] != "core.db"
            or type(cut_sequence) is not int
            or not 0 < cut_sequence < sequence
            or type(cut_hash) is not str
            or writer.query("SELECT row_hash FROM audit_log WHERE seq=? LIMIT 1", (cut_sequence,))
            != [(cut_hash,)]
        ):
            raise AuditIntegrityError("LEARNING_SCHEDULE_SOURCE_PREFIX_CHANGED")
        captured, anchor, interval = (
            payload.get(name) for name in ("captured_utc_ns", "anchor_utc_ns", "interval_s")
        )
        if (
            type(captured) is not int
            or type(anchor) is not int
            or min(captured, anchor) < 0
            or captured < anchor
            or type(interval) is not str
        ):
            raise AuditIntegrityError("LEARNING_SCHEDULE_ORIGINAL_INTERVAL_REQUIRED")
        if not counts_toward_persistence(anchor, captured, Decimal(interval)):
            raise AuditIntegrityError("LEARNING_SCHEDULE_UNEARNED_INTERVAL")
        return artifact

    def _stored(
        self, writer: WriterConnection, sequence: int, deadline_ns: int
    ) -> StoredEvaluationInterval:
        self._check(writer, deadline_ns)
        rows = writer.query(
            "SELECT action,actor,component,input_ref,row_hash,payload_hash,ts_utc_ns,"
            "CASE WHEN typeof(payload_json)='text' AND length(CAST(payload_json AS BLOB)) "
            "BETWEEN 1 AND ? THEN payload_json END FROM audit_log WHERE seq=? LIMIT 1",
            (self.max_event_bytes, sequence),
        )
        if len(rows) != 1:
            raise AuditIntegrityError("LEARNING_SCHEDULE_PUBLICATION_MISSING")
        action, actor, component, locator, row_hash, digest, timestamp, raw = rows[0]
        if (
            (action, actor, component) != (INTERVAL_ACTION, "SYSTEM", _COMPONENT)
            or type(locator) is not str
            or type(row_hash) is not str
            or type(digest) is not str
            or type(timestamp) is not int
            or timestamp < 0
            or type(raw) is not str
        ):
            raise AuditIntegrityError("LEARNING_SCHEDULE_ORIGINAL_PUBLICATION_REQUIRED")
        payload = plain_object(loads_strict(raw.encode("ascii")))
        member = payload.get("member")
        if (
            payload.get("format") != INTERVAL_FORMAT
            or type(member) is not dict
            or locator != content_id("lsi_", member)
            or canonical_json(payload) != raw
            or hashlib.sha256(raw.encode("ascii")).hexdigest() != digest
        ):
            raise AuditIntegrityError("LEARNING_SCHEDULE_PUBLICATION_BINDING_CHANGED")
        artifact = self._body(writer, payload, sequence)
        links = writer.query(
            "SELECT seq,typeof(payload_json),length(CAST(payload_json AS BLOB)),"
            "length(CAST(event_id AS BLOB)),length(CAST(kind AS BLOB)),"
            "length(CAST(payload_hash AS BLOB)) FROM event_outbox "
            "WHERE audit_seq=? ORDER BY seq LIMIT 2",
            (sequence,),
        )
        if len(links) != 1:
            raise AuditIntegrityError("LEARNING_SCHEDULE_ORIGINAL_EVENT_REQUIRED")
        event_sequence, kind, size, id_size, kind_size, hash_size = links[0]
        if (
            type(event_sequence) is not int
            or kind != "text"
            or type(size) is not int
            or not 1 <= size <= self.max_event_bytes
            or id_size != _HASH_HEX_BYTES
            or kind_size != len(INTERVAL_KIND)
            or hash_size != _HASH_HEX_BYTES
        ):
            raise AuditIntegrityError("LEARNING_SCHEDULE_ORIGINAL_EVENT_SIZE_INVALID")
        events = read_events(writer, after=event_sequence - 1, limit=1)
        if (
            len(events) != 1
            or events[0].audit_sequence != sequence
            or events[0].kind != INTERVAL_KIND
            or events[0].payload != payload
        ):
            raise AuditIntegrityError("LEARNING_SCHEDULE_ORIGINAL_EVENT_BINDING_CHANGED")
        self._check(writer, deadline_ns)
        return StoredEvaluationInterval(
            events[0],
            AuditHead("core.db", sequence, row_hash),
            digest,
            timestamp,
            artifact,
            raw.encode("ascii"),
        )

    def read_at_pending(
        self,
        writer: WriterConnection,
        *,
        audit_sequence: int,
        deadline_ns: int,
    ) -> StoredEvaluationInterval | None:
        """Specific original interval audit DATA inside the caller's same FULL."""
        self._owned(writer, deadline_ns)
        if type(audit_sequence) is not int or not 1 <= audit_sequence <= (1 << 63) - 1:
            raise LearningScheduleError("LEARNING_SCHEDULE_SPECIFIC_AUDIT_REQUIRED")
        with self._budget(writer, deadline_ns):
            self._prefix(writer, deadline_ns)
            rows = writer.query(
                "SELECT action FROM audit_log WHERE seq=? LIMIT 1", (audit_sequence,)
            )
            if not rows or rows[0][0] != INTERVAL_ACTION:
                return None
            return self._stored(writer, audit_sequence, deadline_ns)

    def read_pending(
        self, writer: WriterConnection, *, event: OutboxEvent, deadline_ns: int
    ) -> StoredEvaluationInterval | None:
        """Historical DATA only; it grants no current-stage equivalence."""
        self._owned(writer, deadline_ns)
        if event.kind != INTERVAL_KIND:
            return None
        saved = self.read_at_pending(
            writer, audit_sequence=event.audit_sequence, deadline_ns=deadline_ns
        )
        if saved is not None and saved.event != event:
            raise AuditIntegrityError("LEARNING_SCHEDULE_DELIVERED_EVENT_CHANGED")
        self._check(writer, deadline_ns)
        return saved

    def _source(
        self,
        writer: WriterConnection,
        reference: SourceReference,
        member: PolicyMember,
        deadline_ns: int,
    ) -> _ScheduleSource | EvaluationIntervalUnavailable:
        # Resource-only metadata before the original state decoders. Charge the
        # complete retained state table, never an invented financial subset.
        ((state_bytes,),) = writer.query(
            "SELECT COALESCE(SUM(length(CAST(state_json AS BLOB))),0) FROM promotion_state"
        )
        if type(state_bytes) is not int or state_bytes < 0:
            raise AuditIntegrityError("LEARNING_SCHEDULE_STATE_SIZE_INVALID")
        if state_bytes > self.max_source_bytes:
            raise LearningScheduleError("LEARNING_SCHEDULE_SOURCE_ALLOCATION_LIMIT")
        current = self.policies.current_pending(
            writer, reference=reference, member=member, deadline_ns=deadline_ns
        )
        if current is None:
            return EvaluationIntervalUnavailable("CURRENT_POLICY_UNAVAILABLE")
        identities = tuple(
            PolicyMember(version_id=lane.version_id, niche_id=lane.niche_id)
            for lane in current.stored.artifact.semantic.lanes
        )
        fresh = self.policies.capture_pending(writer, members=identities, deadline_ns=deadline_ns)
        if fresh.semantic != current.stored.artifact.semantic:
            return EvaluationIntervalUnavailable("CURRENT_POLICY_UNAVAILABLE")
        selected = self.policies.promotions.capture_pending(
            writer, member.version_id, member.niche_id, deadline_ns=deadline_ns
        )
        if selected.state is None:
            return EvaluationIntervalUnavailable("STATE_UNINITIALIZED")
        state = selected.state
        if state.stage is Stage.RETIRED:
            return EvaluationIntervalUnavailable("RETIRED")
        values = {entry.key: entry.native() for entry in current.producer_values}
        interval = values.get("promo.eval_interval_s")
        if type(interval) is not Decimal:
            raise LearningScheduleError("LEARNING_SCHEDULE_NATIVE_INTERVAL_REQUIRED")
        document = plain_object(
            {
                "member": member.model_dump(mode="python"),
                "policy_source": current.stored.reference.model_dump(mode="python"),
                "policy_members": tuple(
                    lane.model_dump(mode="python")
                    for lane in current.stored.artifact.semantic.lanes
                ),
                "current_lane_proofs": tuple(
                    proof.model_dump(mode="python") for proof in fresh.lane_proofs
                ),
                "snapshot": selected.model_dump(mode="python"),
            }
        )
        return _ScheduleSource(
            document, state.stage_entered_ns, state.previous_counted_ns, interval
        )

    def _previous(
        self,
        writer: WriterConnection,
        locator: str,
        deadline_ns: int,
    ) -> StoredEvaluationInterval | None:
        rows = writer.query(
            "SELECT seq FROM audit_log WHERE action=? AND input_ref=? ORDER BY seq DESC LIMIT 1",
            (INTERVAL_ACTION, locator),
        )
        if not rows:
            return None
        sequence = rows[0][0]
        if type(sequence) is not int:
            raise AuditIntegrityError("LEARNING_SCHEDULE_PRIOR_SEQUENCE_REQUIRED")
        return self._stored(writer, sequence, deadline_ns)

    def publish_pending(
        self,
        writer: WriterConnection,
        *,
        reference: SourceReference,
        member: PolicyMember,
        deadline_ns: int,
    ) -> EvaluationIntervalPublication:
        self._owned(writer, deadline_ns)
        with self._budget(writer, deadline_ns):
            self._prefix(writer, deadline_ns)
            source = self._source(writer, reference, member, deadline_ns)
            if isinstance(source, EvaluationIntervalUnavailable):
                return source
            binding = canonical_sha256(source.document)
            locator = content_id("lsi_", member.model_dump(mode="python"))
            previous = self._previous(writer, locator, deadline_ns)
            captured = now(self.clock)
            anchor = max(source.stage_entered_ns, source.previous_counted_ns or 0)
            if previous is not None:
                prior_capture = previous.event.payload.get("captured_utc_ns")
                if type(prior_capture) is not int or prior_capture < 0:
                    raise AuditIntegrityError("LEARNING_SCHEDULE_PRIOR_CAPTURE_REQUIRED")
                anchor = max(anchor, prior_capture)
            # Validate the original interval even while raw Core UTC steps back.
            counts_toward_persistence(anchor, anchor, source.interval_s)
            due = captured >= anchor and counts_toward_persistence(
                anchor, captured, source.interval_s
            )
            if not due:
                if previous is not None and (
                    previous.event.payload.get("source_binding_sha256") == binding
                ):
                    return previous
                return EvaluationIntervalNotDue(anchor, captured)
            head = self._prefix(writer, deadline_ns)
            raw_payload: dict[str, object] = {
                "format": INTERVAL_FORMAT,
                **source.document,
                "source_binding_sha256": binding,
                "source_cut": {
                    "database_name": head.database_name,
                    "sequence": head.sequence,
                    "row_hash": head.row_hash,
                },
                "captured_utc_ns": captured,
                "anchor_utc_ns": anchor,
                "interval_s": str(source.interval_s),
                "prior_publication": None
                if previous is None
                else {
                    "audit_sequence": previous.audit.sequence,
                    "audit_record_hash": previous.audit.row_hash,
                    "event_id": previous.event.event_id,
                },
            }
            # Only already-observed source facts enter this identity. No field
            # from this new audit append exists yet, and the ID excludes itself.
            raw_payload["artifact_id"] = content_id("lei_", raw_payload)
            payload = plain_object(raw_payload)
            if len(canonical_json(payload).encode("ascii")) > self.max_event_bytes:
                raise LearningScheduleError("LEARNING_SCHEDULE_EVENT_ALLOCATION_LIMIT")
            self._check(writer, deadline_ns)
        if writer._active_read_budget() is not None:  # noqa: SLF001 -- Never retire a caller lease to acquire write permission.
            raise LearningScheduleError("LEARNING_SCHEDULE_WRITE_REQUIRES_RETIRED_READ_LEASE")
        audit = self._audit(writer, deadline_ns)
        published = audit.append_pending(INTERVAL_ACTION, payload, _CONTEXT, input_ref=locator)
        outbox_pending(writer, self.clock, _CONTEXT, INTERVAL_KIND, payload, published.sequence)
        self._check(writer, deadline_ns)
        with self._budget(writer, deadline_ns):
            result = self._stored(writer, published.sequence, deadline_ns)
        self._check(writer, deadline_ns)
        return result

    async def publish(
        self, *, reference: SourceReference, member: PolicyMember, deadline_ns: int
    ) -> EvaluationIntervalPublication:
        def operation(writer: WriterConnection) -> EvaluationIntervalPublication:
            self._deadline(deadline_ns)
            with writer.transaction():
                result = self.publish_pending(
                    writer, reference=reference, member=member, deadline_ns=deadline_ns
                )
                self._check(writer, deadline_ns)
            return result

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
                # A fresh read decision must still fit the original horizon
                # after actual FULL cleanup. A completed publication retains
                # its durable receipt even when physical COMMIT crossed H.
                if not isinstance(result, StoredEvaluationInterval):
                    self._deadline(deadline_ns)
                return result

    async def read_at(
        self,
        *,
        audit_sequence: int,
        deadline_ns: int,
    ) -> StoredEvaluationInterval | None:
        """Retain one original native read; fresh DATA must still fit SAME H."""

        def operation(writer: WriterConnection) -> StoredEvaluationInterval | None:
            self._deadline(deadline_ns)
            with writer.transaction():
                result = self.read_at_pending(
                    writer, audit_sequence=audit_sequence, deadline_ns=deadline_ns
                )
                self._check(writer, deadline_ns)
            return result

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
                self._deadline(deadline_ns)
                return result
