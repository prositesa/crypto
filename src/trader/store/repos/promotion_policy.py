"""Selected native Settings rows/defaults on the one original FULL Core writer.

No bootstrap, caller Settings, native startup lifetime or global config census is
consulted. Only selected registered keys are read through the original row and
Settings validators. Publication is immutable AuditLog DATA, never permission.
"""

from __future__ import annotations

import asyncio
import hashlib
from dataclasses import dataclass
from typing import TYPE_CHECKING

from trader.config.errors import ConfigError
from trader.config.keys import default_registry
from trader.config.promotion_keys import MIN_N_FLOOR
from trader.config.registry import MAX_VALUE_JSON_CHARS, DefaultKind
from trader.config.rows import parse_row
from trader.config.settings import DEFAULT_VERSION, _check_row
from trader.config.vocab import KeyClass
from trader.store.audit_db import AuditContext, AuditHead, AuditIntegrityError, AuditLog
from trader.store.migrate import require_full
from trader.store.promotion_policy_records import (
    POLICY_ACTION,
    POLICY_COMPONENT,
    PolicyConfigurationReference,
    PolicyLaneIdentity,
    PolicyLaneProof,
    PolicyMember,
    PolicySemanticBundle,
    PolicyStateReference,
    PromotionPolicyArtifact,
    StoredPromotionPolicy,
    lane_digest,
    lane_values,
    policy_entries,
)
from trader.store.repos.configuration import _original_row
from trader.store.repos.promotion import PromotionRepository
from trader.store.repos.strategy import StrategyRepository
from trader.store.writer_thread import WriterThread
from trader_domain.canonical_json import loads_strict
from trader_domain.lab_retune_grid import RETUNE_GRID_POLICY
from trader_domain.promotion_models import (
    INT64_MAX,
    MAX_DOCUMENT_BYTES,
    PolicyEntry,
    PromotionState,
    PromotionUninitializedResult,
    SourceKind,
    SourceReference,
)

if TYPE_CHECKING:
    from collections.abc import Callable
    from contextlib import AbstractContextManager

    from trader.config.registry import AnyKey
    from trader.store.connection import WriterConnection
    from trader_domain.promo_pin import PolicyValue
    from trader_domain.promotion_models import PromotionResult

_EVALUATION_ENVELOPE_BYTES = 2 * MAX_DOCUMENT_BYTES + len(
    b'{"promotion_input":,"promotion_result":}'
)
_REGISTRATION_ENVELOPE_BYTES = MAX_DOCUMENT_BYTES + len(b'{"strategy_registration":}')


class PromotionPolicyError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class CurrentPromotionPolicy:
    """Current criterion equivalence to an original immutable snapshot, DATA only."""

    stored: StoredPromotionPolicy
    member: PolicyMember
    active_values: tuple[PolicyEntry, ...]
    producer_values: tuple[PolicyEntry, ...]
    observed_utc_ns: int


class PromotionPolicyRepository:
    def __init__(
        self,
        owner: WriterThread,
        *,
        max_definition_bytes: int,
        max_audit_rows: int,
    ) -> None:
        if (
            type(owner) is not WriterThread
            or owner.schema.database_name != "core.db"
            or owner.settings.path.name != "core.db"
            or type(max_audit_rows) is not int
            or not 1 <= max_audit_rows <= INT64_MAX
        ):
            raise PromotionPolicyError("PROMOTION_POLICY_ORIGINAL_OWNER_AND_BOUND_REQUIRED")
        self.owner, self.clock = owner, owner.clock
        self.registry = default_registry()
        self.keys = tuple(
            sorted(
                (
                    key
                    for key in self.registry.keys
                    if key.name.startswith("promo.") or key.name == MIN_N_FLOOR
                ),
                key=lambda key: key.name,
            )
        )
        if any(
            key.cls is not (KeyClass.C if key.name == MIN_N_FLOOR else KeyClass.H)
            or key.secret_reference
            for key in self.keys
        ):
            raise PromotionPolicyError("PROMOTION_POLICY_SELECTED_REGISTRY_REQUIRED")
        self.max_audit_rows = max_audit_rows
        self.strategies = StrategyRepository(owner, max_definition_bytes=max_definition_bytes)
        self.promotions = PromotionRepository(owner)

    def _deadline(self, deadline_ns: int) -> None:
        if type(deadline_ns) is not int or deadline_ns < 0:
            raise PromotionPolicyError("PROMOTION_POLICY_ORIGINAL_DEADLINE_REQUIRED")
        if self.clock.monotonic_ns() >= deadline_ns:
            raise TimeoutError("PROMOTION_POLICY_ORIGINAL_DEADLINE_ENDED")

    def _check(self, writer: WriterConnection, deadline_ns: int) -> None:
        writer.check_read_budget()
        self._deadline(deadline_ns)

    def _owned(self, writer: WriterConnection, deadline_ns: int) -> None:
        self._check(writer, deadline_ns)
        if (
            not self.owner.audit_connection_is_owned(writer)
            or self.owner.clock is not self.clock
            or not writer.transaction_active
        ):
            raise PromotionPolicyError("PROMOTION_POLICY_ORIGINAL_FULL_REQUIRED")
        require_full(writer)

    def _budget(self, writer: WriterConnection, deadline_ns: int) -> AbstractContextManager[None]:
        if writer._active_read_budget() is not None:  # noqa: SLF001 -- Keep the caller's original physical lease.
            return writer.narrow_read_budget(lambda: self._deadline(deadline_ns))
        return writer.read_budget(lambda: self._deadline(deadline_ns))

    def _audit(self, writer: WriterConnection, deadline_ns: int) -> AuditLog:
        return AuditLog(writer, self.clock, abort_check=lambda: self._check(writer, deadline_ns))

    def _audit_header(
        self, writer: WriterConnection, sequence: int, bound: int, deadline_ns: int
    ) -> tuple[str, int]:
        self._check(writer, deadline_ns)
        rows = writer.query(
            "SELECT CASE WHEN typeof(payload_hash)='text' AND length(payload_hash)=64 "
            "THEN payload_hash END,ts_utc_ns,typeof(payload_json),"
            "length(CAST(payload_json AS BLOB)) FROM audit_log WHERE seq=? LIMIT 1",
            (sequence,),
        )
        if len(rows) != 1:
            raise AuditIntegrityError("PROMOTION_POLICY_ORIGINAL_AUDIT_MISSING")
        digest, timestamp, kind, length = rows[0]
        if (
            type(digest) is not str
            or type(timestamp) is not int
            or timestamp < 0
            or kind != "text"
            or type(length) is not int
            or not 1 <= length <= bound
        ):
            raise AuditIntegrityError("PROMOTION_POLICY_ORIGINAL_AUDIT_BOUND_REFUSED")
        return digest, timestamp

    def _configured(
        self, writer: WriterConnection, key: AnyKey, deadline_ns: int
    ) -> tuple[object | None, PolicyConfigurationReference]:
        self._check(writer, deadline_ns)
        rows = writer.query(
            "SELECT version,audit_seq,typeof(value_json),length(CAST(value_json AS BLOB)),"
            "length(CAST(class_tag AS BLOB)),length(CAST(actor AS BLOB)) "
            "FROM config WHERE key=? ORDER BY version DESC LIMIT 1",
            (key.name,),
        )
        if not rows:
            value = None
            if key.default.kind is DefaultKind.VALUE:
                # Same documented default and original strict codec as Settings.
                raw = self.registry.adapter(key).dump_json(
                    key.default.value, round_trip=True, warnings="error"
                )
                value = self.registry.parse_value(key, raw.decode("utf-8"))
            elif key.default.kind is DefaultKind.REQUIRED_NO_DEFAULT:
                raise PromotionPolicyError("PROMOTION_POLICY_REQUIRED_KEY_MISSING")
            return value, PolicyConfigurationReference(
                key=key.name,
                type_name=key.type_name,
                version=DEFAULT_VERSION,
                audit_sequence=None,
                payload_sha256=None,
            )
        version, sequence, kind, length, class_length, actor_length = rows[0]
        if (
            type(version) is not int
            or version < 1
            or type(sequence) is not int
            or sequence < 1
            or kind != "text"
            or type(length) is not int
            or not 1 <= length <= MAX_VALUE_JSON_CHARS
            or type(class_length) is not int
            or not 1 <= class_length <= MAX_DOCUMENT_BYTES
            or type(actor_length) is not int
            or not 1 <= actor_length <= MAX_DOCUMENT_BYTES
        ):
            raise PromotionPolicyError("PROMOTION_POLICY_SELECTED_ROW_BOUND_REFUSED")
        digest, _ = self._audit_header(writer, sequence, MAX_DOCUMENT_BYTES, deadline_ns)
        # Reuse the original materialized-row/audit/effect decoder, never rebuild it.
        raw = _original_row(writer, key.name, version, sequence, self.clock)
        decoded = loads_strict(raw)
        if type(decoded) is not dict:
            raise AuditIntegrityError("PROMOTION_POLICY_ORIGINAL_CONFIGURATION_REQUIRED")
        row = parse_row(decoded)
        issues = _check_row(key, self.registry.rule_for(key.name), row)
        if issues:
            raise ConfigError(issues)
        value = self.registry.parse_value(key, row.value_json)
        self._check(writer, deadline_ns)
        return value, PolicyConfigurationReference(
            key=key.name,
            type_name=key.type_name,
            version=version,
            audit_sequence=sequence,
            payload_sha256=digest,
        )

    def _selected(
        self, writer: WriterConnection, deadline_ns: int
    ) -> tuple[tuple[PolicyEntry, ...], int, tuple[PolicyConfigurationReference, ...]]:
        values: dict[str, PolicyValue] = {}
        sources = []
        floor: int | None = None
        for key in self.keys:
            value, source = self._configured(writer, key, deadline_ns)
            sources.append(source)
            if key.name == MIN_N_FLOOR:
                if type(value) is not int or value < 1:
                    raise PromotionPolicyError("PROMOTION_POLICY_ORIGINAL_FLOOR_REQUIRED")
                floor = value
            elif value is not None:
                # PolicyEntry keeps the native exact Decimal/int/bool/text types.
                entry = PolicyEntry.of(key.name, value)  # type: ignore[arg-type]
                values[key.name] = entry.native()
        if floor is None:
            raise PromotionPolicyError("PROMOTION_POLICY_ORIGINAL_FLOOR_REQUIRED")
        return policy_entries(values), floor, tuple(sources)

    def _state_preflight(
        self, writer: WriterConnection, member: PolicyMember, deadline_ns: int
    ) -> None:
        # The original capture decoder reads these two audit envelopes. Check
        # both bounds before it allocates either original payload.
        for sql, identity in (
            (
                (
                    "SELECT audit_seq FROM promotion_state WHERE version_id=? "
                    "ORDER BY revision DESC LIMIT 1"
                ),
                member.version_id,
            ),
            (
                (
                    "SELECT audit_seq FROM promotion_niche WHERE niche_id=? "
                    "ORDER BY revision DESC LIMIT 1"
                ),
                member.niche_id,
            ),
        ):
            self._check(writer, deadline_ns)
            rows = writer.query(sql, (identity,))
            if rows:
                ((sequence,),) = rows
                if type(sequence) is not int or sequence < 1:
                    raise AuditIntegrityError("PROMOTION_POLICY_STATE_AUDIT_REQUIRED")
                self._audit_header(writer, sequence, _EVALUATION_ENVELOPE_BYTES, deadline_ns)

    def _state_reference(
        self,
        writer: WriterConnection,
        member: PolicyMember,
        revision: int,
        original: PromotionResult | None,
        deadline_ns: int,
    ) -> PolicyStateReference | None:
        if revision == 0:
            if original is not None:
                raise AuditIntegrityError("PROMOTION_POLICY_ABSENT_STATE_MISMATCH")
            return None
        if original is None:
            raise AuditIntegrityError("PROMOTION_POLICY_ORIGINAL_STATE_REQUIRED")
        rows = writer.query(
            "SELECT s.audit_seq,CASE WHEN typeof(r.record_id)='text' AND "
            "length(CAST(r.record_id AS BLOB)) BETWEEN 1 AND 200 THEN r.record_id END "
            "FROM promotion_state s JOIN promotion_record r ON r.audit_seq=s.audit_seq "
            "WHERE s.version_id=? AND s.revision=? LIMIT 1",
            (member.version_id, revision),
        )
        expected = (original.audit_sequence, original.decision.record.record_id)
        if rows != [expected]:
            raise AuditIntegrityError("PROMOTION_POLICY_ORIGINAL_STATE_RECORD_MISMATCH")
        digest, _ = self._audit_header(
            writer, original.audit_sequence, _EVALUATION_ENVELOPE_BYTES, deadline_ns
        )
        return PolicyStateReference(
            revision=revision,
            audit_sequence=original.audit_sequence,
            payload_sha256=digest,
            record_id=original.decision.record.record_id,
        )

    def capture_pending(
        self,
        writer: WriterConnection,
        *,
        members: tuple[PolicyMember, ...],
        deadline_ns: int,
    ) -> PromotionPolicyArtifact:
        """Current selected Core DATA; ordered members are not family authority."""
        self._owned(writer, deadline_ns)
        if type(members) is not tuple or not 1 <= len(members) <= RETUNE_GRID_POLICY.max_candidates:
            raise PromotionPolicyError("PROMOTION_POLICY_BOUNDED_WHOLE_ROSTER_REQUIRED")
        # The strict bundle validates ordered, unique native identities below.
        empty_digest = "0" * 64
        with self._budget(writer, deadline_ns):
            head = self._audit(writer, deadline_ns).verify_new()
            selected, floor, configuration = self._selected(writer, deadline_ns)
            base = PolicySemanticBundle(
                settings_values=selected,
                min_n_floor=floor,
                lanes=tuple(
                    PolicyLaneIdentity(**member.model_dump(), effective_values_sha256=empty_digest)
                    for member in members
                ),
            )
            captured = self.clock.now_utc_ns()
            lanes, proofs = [], []
            for member in members:
                self._check(writer, deadline_ns)
                registered = self.strategies.read_pending(
                    writer, version_id=member.version_id, deadline_ns=deadline_ns
                )
                if registered is None:
                    raise PromotionPolicyError("PROMOTION_POLICY_NATIVE_REGISTRATION_REQUIRED")
                registration = registered.registration
                registration_hash, _ = self._audit_header(
                    writer,
                    registration.audit_sequence,
                    _REGISTRATION_ENVELOPE_BYTES,
                    deadline_ns,
                )
                self._state_preflight(writer, member, deadline_ns)
                # Original P16 decoder, without repeatedly capturing the entire
                # niche roster for each independent lane.
                context = self.promotions._capture_context(  # noqa: SLF001 -- Read-only reuse within the owning P16 implementation.
                    writer,
                    member.version_id,
                    member.niche_id,
                    deadline_ns,
                    include_participants=False,
                )
                state_ref = self._state_reference(
                    writer,
                    member,
                    context.snapshot.revision,
                    context.original_state_result,
                    deadline_ns,
                )
                lanes.append(
                    PolicyLaneIdentity(
                        **member.model_dump(),
                        effective_values_sha256=lane_digest(
                            lane_values(base, context.snapshot.state, captured)
                        ),
                    )
                )
                proofs.append(
                    PolicyLaneProof(
                        registration_audit_sequence=registration.audit_sequence,
                        registration_payload_sha256=registration_hash,
                        content_sha256=registration.content_sha256,
                        state=state_ref,
                    )
                )
            artifact = PromotionPolicyArtifact(
                action=POLICY_ACTION,
                semantic=base.model_copy(update={"lanes": tuple(lanes)}),
                configuration=configuration,
                lane_proofs=tuple(proofs),
                captured_utc_ns=captured,
                capture_audit_sequence=head.sequence,
                capture_audit_row_hash=head.row_hash,
            )
            artifact.canonical_bytes()
            self._check(writer, deadline_ns)
            return artifact

    def _read(
        self, writer: WriterConnection, sequence: int, deadline_ns: int
    ) -> StoredPromotionPolicy | None:
        self._check(writer, deadline_ns)
        rows = writer.query(
            "SELECT action,actor,component,input_ref,row_hash,payload_hash,ts_utc_ns,"
            "CASE WHEN typeof(payload_json)='text' AND length(CAST(payload_json AS BLOB)) "
            "BETWEEN 1 AND ? THEN payload_json END FROM audit_log WHERE seq=? LIMIT 1",
            (MAX_DOCUMENT_BYTES, sequence),
        )
        if not rows or rows[0][0] != POLICY_ACTION:
            return None
        action, actor, component, input_ref, row_hash, digest, timestamp, raw = rows[0]
        if (
            actor != "SYSTEM"
            or component != POLICY_COMPONENT
            or type(raw) is not str
            or type(row_hash) is not str
            or type(digest) is not str
            or type(timestamp) is not int
            or timestamp < 0
        ):
            raise AuditIntegrityError("PROMOTION_POLICY_ORIGINAL_PUBLICATION_REQUIRED")
        data = raw.encode("ascii")
        if hashlib.sha256(data).hexdigest() != digest:
            raise AuditIntegrityError("PROMOTION_POLICY_ORIGINAL_PAYLOAD_HASH_MISMATCH")
        artifact = PromotionPolicyArtifact.from_bytes(data)
        if artifact.action != action or artifact.semantic.policy_ref != input_ref:
            raise AuditIntegrityError("PROMOTION_POLICY_ORIGINAL_IDENTITY_MISMATCH")
        prefix = writer.query(
            "SELECT row_hash FROM audit_log WHERE seq=? LIMIT 1",
            (artifact.capture_audit_sequence,),
        )
        if artifact.capture_audit_sequence >= sequence or prefix != [
            (artifact.capture_audit_row_hash,)
        ]:
            raise AuditIntegrityError("PROMOTION_POLICY_ORIGINAL_CAPTURE_PREFIX_MISMATCH")
        self._check(writer, deadline_ns)
        return StoredPromotionPolicy(
            artifact, AuditHead("core.db", sequence, row_hash), digest, timestamp
        )

    def publish_pending(
        self,
        writer: WriterConnection,
        *,
        members: tuple[PolicyMember, ...],
        deadline_ns: int,
    ) -> StoredPromotionPolicy:
        self._owned(writer, deadline_ns)
        artifact = self.capture_pending(writer, members=members, deadline_ns=deadline_ns)
        audit = self._audit(writer, deadline_ns)
        lower = max(proof.registration_audit_sequence for proof in artifact.lane_proofs)
        upper = min(INT64_MAX, lower + self.max_audit_rows - 1)
        with self._budget(writer, deadline_ns):
            matches = writer.query(
                "SELECT seq FROM audit_log WHERE seq BETWEEN ? AND ? "
                "AND action=? AND input_ref=? ORDER BY seq LIMIT 2",
                (lower, upper, POLICY_ACTION, artifact.semantic.policy_ref),
            )
            if len(matches) > 1:
                raise AuditIntegrityError("PROMOTION_POLICY_DUPLICATE_SEMANTIC_PUBLICATION")
            if matches:
                ((sequence,),) = matches
                if type(sequence) is not int:
                    raise AuditIntegrityError("PROMOTION_POLICY_ORIGINAL_SEQUENCE_REQUIRED")
                saved = self._read(writer, sequence, deadline_ns)
                if saved is None or saved.artifact.semantic != artifact.semantic:
                    raise AuditIntegrityError("PROMOTION_POLICY_SEMANTIC_HASH_COLLISION")
                return saved
            if audit.head().sequence >= upper:
                raise PromotionPolicyError("PROMOTION_POLICY_SEARCH_ALLOCATION_EXHAUSTED")
            raw = artifact.canonical_bytes()
            self._check(writer, deadline_ns)
        if writer._active_read_budget() is not None:  # noqa: SLF001 -- Never remove a caller's read lease to gain write permission.
            raise PromotionPolicyError("PROMOTION_POLICY_WRITE_REQUIRES_RETIRED_READ_LEASE")
        head = audit.append_pending(
            POLICY_ACTION,
            artifact.model_dump(mode="python"),
            AuditContext("SYSTEM", POLICY_COMPONENT),
            input_ref=artifact.semantic.policy_ref,
        )
        digest, timestamp = self._audit_header(
            writer, head.sequence, MAX_DOCUMENT_BYTES, deadline_ns
        )
        if digest != hashlib.sha256(raw).hexdigest():
            raise AuditIntegrityError("PROMOTION_POLICY_COMMITTED_PAYLOAD_MISMATCH")
        self._check(writer, deadline_ns)
        return StoredPromotionPolicy(artifact, head, digest, timestamp)

    def read_pending(
        self,
        writer: WriterConnection,
        *,
        reference: SourceReference,
        deadline_ns: int,
    ) -> StoredPromotionPolicy | None:
        self._owned(writer, deadline_ns)
        if reference.kind is not SourceKind.POLICY:
            raise PromotionPolicyError("PROMOTION_POLICY_REFERENCE_REQUIRED")
        with self._budget(writer, deadline_ns):
            self._audit(writer, deadline_ns).verify_new()
            saved = self._read(writer, reference.audit_sequence, deadline_ns)
            if saved is not None and saved.reference != reference:
                raise AuditIntegrityError("PROMOTION_POLICY_ORIGINAL_REFERENCE_MISMATCH")
            self._check(writer, deadline_ns)
            return saved

    def _historical_state(
        self,
        writer: WriterConnection,
        member: PolicyMember,
        reference: PolicyStateReference | None,
        capture_audit_sequence: int,
        deadline_ns: int,
    ) -> PromotionState | None:
        if reference is None:
            self._check(writer, deadline_ns)
            if writer.query(
                "SELECT revision FROM promotion_state WHERE version_id=? AND audit_seq<=? "
                "ORDER BY revision DESC LIMIT 1",
                (member.version_id, capture_audit_sequence),
            ):
                raise AuditIntegrityError("PROMOTION_POLICY_ORIGINAL_NO_STATE_MISMATCH")
            return None
        self._check(writer, deadline_ns)
        rows = writer.query(
            "SELECT CASE WHEN typeof(s.state_json)='text' AND "
            "length(CAST(s.state_json AS BLOB)) BETWEEN 1 AND ? THEN s.state_json END,"
            "CASE WHEN typeof(r.operation_id)='text' AND length(CAST(r.operation_id AS BLOB)) "
            "BETWEEN 1 AND 200 THEN r.operation_id END,CASE WHEN typeof(r.record_id)='text' "
            "AND length(CAST(r.record_id AS BLOB)) BETWEEN 1 AND 200 THEN r.record_id END,"
            "typeof(r.result_json),length(CAST(r.result_json AS BLOB)) "
            "FROM promotion_state s JOIN promotion_record r ON r.audit_seq=s.audit_seq "
            "WHERE s.version_id=? AND s.revision=? AND s.audit_seq=? LIMIT 1",
            (MAX_DOCUMENT_BYTES, member.version_id, reference.revision, reference.audit_sequence),
        )
        if len(rows) != 1:
            raise AuditIntegrityError("PROMOTION_POLICY_HISTORICAL_STATE_MISSING")
        raw, operation_id, record_id, kind, length = rows[0]
        digest, _ = self._audit_header(
            writer, reference.audit_sequence, _EVALUATION_ENVELOPE_BYTES, deadline_ns
        )
        if (
            type(raw) is not str
            or type(operation_id) is not str
            or record_id != reference.record_id
            or digest != reference.payload_sha256
            or kind != "text"
            or type(length) is not int
            or not 1 <= length <= MAX_DOCUMENT_BYTES
        ):
            raise AuditIntegrityError("PROMOTION_POLICY_HISTORICAL_STATE_BINDING_MISMATCH")
        result = self.promotions.operation_pending(writer, operation_id, deadline_ns=deadline_ns)
        if result is None or isinstance(result, PromotionUninitializedResult):
            raise AuditIntegrityError("PROMOTION_POLICY_HISTORICAL_RESULT_REQUIRED")
        revision, state = self.promotions._original_state(  # noqa: SLF001 -- Reuse the original primary/participant decoder.
            result, member.version_id
        )
        if (
            revision != reference.revision
            or result.audit_sequence != reference.audit_sequence
            or result.decision.record.record_id != reference.record_id
            or state.niche_id != member.niche_id
            or state.canonical_bytes() != raw.encode("ascii")
        ):
            raise AuditIntegrityError("PROMOTION_POLICY_HISTORICAL_ORIGINAL_MISMATCH")
        self._check(writer, deadline_ns)
        return state

    def current_pending(
        self,
        writer: WriterConnection,
        *,
        reference: SourceReference,
        member: PolicyMember,
        deadline_ns: int,
    ) -> CurrentPromotionPolicy | None:
        """Read-only current semantic equality; changed H/pins/membership stays stale."""
        self._owned(writer, deadline_ns)
        with self._budget(writer, deadline_ns):
            saved = self.read_pending(writer, reference=reference, deadline_ns=deadline_ns)
            if saved is None:
                return None
            identities = tuple(
                PolicyMember(version_id=lane.version_id, niche_id=lane.niche_id)
                for lane in saved.artifact.semantic.lanes
            )
            if member not in identities:
                raise PromotionPolicyError("PROMOTION_POLICY_MEMBER_OUTSIDE_BUNDLE")
            current = self.capture_pending(writer, members=identities, deadline_ns=deadline_ns)
            if current.semantic != saved.artifact.semantic:
                return None
            index = identities.index(member)
            state = self._historical_state(
                writer,
                member,
                saved.artifact.lane_proofs[index].state,
                saved.artifact.capture_audit_sequence,
                deadline_ns,
            )
            values = lane_values(saved.artifact.semantic, state, saved.artifact.captured_utc_ns)
            if lane_digest(values) != saved.artifact.semantic.lanes[index].effective_values_sha256:
                raise AuditIntegrityError("PROMOTION_POLICY_ORIGINAL_LANE_DIGEST_MISMATCH")
            self._check(writer, deadline_ns)
            return CurrentPromotionPolicy(
                stored=saved,
                member=member,
                active_values=policy_entries(saved.artifact.semantic.active_values()),
                producer_values=values,
                observed_utc_ns=current.captured_utc_ns,
            )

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
        self, *, members: tuple[PolicyMember, ...], deadline_ns: int
    ) -> StoredPromotionPolicy:
        def operation(writer: WriterConnection) -> StoredPromotionPolicy:
            self._deadline(deadline_ns)
            with writer.transaction():
                result = self.publish_pending(writer, members=members, deadline_ns=deadline_ns)
                self._check(writer, deadline_ns)
            return result

        return await self._run(operation)

    async def read(
        self, *, reference: SourceReference, deadline_ns: int
    ) -> StoredPromotionPolicy | None:
        def operation(writer: WriterConnection) -> StoredPromotionPolicy | None:
            self._deadline(deadline_ns)
            with writer.transaction():
                return self.read_pending(writer, reference=reference, deadline_ns=deadline_ns)

        return await self._run(operation)

    async def current(
        self, *, reference: SourceReference, member: PolicyMember, deadline_ns: int
    ) -> CurrentPromotionPolicy | None:
        def operation(writer: WriterConnection) -> CurrentPromotionPolicy | None:
            self._deadline(deadline_ns)
            with writer.transaction():
                return self.current_pending(
                    writer, reference=reference, member=member, deadline_ns=deadline_ns
                )

        return await self._run(operation)
