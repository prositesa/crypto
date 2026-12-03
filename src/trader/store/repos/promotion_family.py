"""Close an original complete cohort on the existing Core writer and AuditLog.

One bounded audit interval, beginning at actual member registrations, owns retry
and conflict lookup. The original plan/grid and every failed/unselected member
remain in the payload. This creates no second strategy registry or gate.
"""

from __future__ import annotations

import asyncio
import hashlib
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

from trader.store.audit_db import AuditContext, AuditHead, AuditIntegrityError, AuditLog
from trader.store.migrate import require_full
from trader.store.repos.promotion import PromotionRepository
from trader.store.repos.strategy import StrategyRepository
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.lab_retune_grid import RetuneGridPolicy
from trader_domain.lab_retune_grid_codec import decode_grid
from trader_domain.lab_retune_jobs import parameters_for_candidate
from trader_domain.lab_retune_plan_codec import decode_study_plan
from trader_domain.learn_adapt import ParamValue
from trader_domain.promotion_family import (
    ForwardCohortArtifact,
    ForwardCohortMember,
    ForwardCohortRequest,
    ForwardRegisteredMember,
)

if TYPE_CHECKING:
    from collections.abc import Callable
    from contextlib import AbstractContextManager

    from trader.store.connection import WriterConnection
    from trader.store.writer_thread import WriterThread
    from trader_domain.lab_spec import RegistrationSource

_ACTION: Final = "FORWARD_COHORT_REGISTERED_V1"
_COMPONENT = "PromotionForwardCohort"
_INT64_MAX = (1 << 63) - 1


class ForwardCohortError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class StoredForwardCohort:
    artifact: ForwardCohortArtifact
    audit: AuditHead
    payload_sha256: str
    published_utc_ns: int


class ForwardCohortRepository:
    def __init__(
        self,
        owner: WriterThread,
        *,
        max_definition_bytes: int,
        max_payload_bytes: int,
        max_audit_rows: int,
    ) -> None:
        if owner.schema.database_name != "core.db" or any(
            type(value) is not int or not 1 <= value <= _INT64_MAX
            for value in (max_definition_bytes, max_payload_bytes, max_audit_rows)
        ):
            raise ForwardCohortError("FORWARD_COHORT_ORIGINAL_OWNER_AND_ALLOCATIONS_REQUIRED")
        self.owner, self.clock = owner, owner.clock
        self.max_payload_bytes, self.max_audit_rows = max_payload_bytes, max_audit_rows
        self.strategies = StrategyRepository(owner, max_definition_bytes=max_definition_bytes)

    def _deadline(self, deadline_ns: int) -> None:
        if type(deadline_ns) is not int or deadline_ns < 0:
            raise ForwardCohortError("FORWARD_COHORT_ORIGINAL_DEADLINE_REQUIRED")
        if self.clock.monotonic_ns() >= deadline_ns:
            raise TimeoutError("FORWARD_COHORT_ORIGINAL_DEADLINE_ENDED")

    def _check(self, writer: WriterConnection, deadline_ns: int) -> None:
        self._deadline(deadline_ns)
        writer.check_read_budget()

    def _owned(self, writer: WriterConnection) -> None:
        if not self.owner.audit_connection_is_owned(writer) or not writer.transaction_active:
            raise ForwardCohortError("FORWARD_COHORT_ORIGINAL_FULL_TRANSACTION_REQUIRED")
        require_full(writer)

    def _budget(self, writer: WriterConnection, deadline_ns: int) -> AbstractContextManager[None]:
        if writer._active_read_budget() is not None:  # noqa: SLF001 -- Preserve the caller's original physical lease.
            return writer.narrow_read_budget(lambda: self._deadline(deadline_ns))
        return writer.read_budget(lambda: self._deadline(deadline_ns))

    def _read(
        self, writer: WriterConnection, sequence: int, deadline_ns: int
    ) -> StoredForwardCohort | None:
        self._check(writer, deadline_ns)
        rows = writer.query(
            "SELECT action,actor,component,row_hash,payload_hash,ts_utc_ns,input_ref,"
            "CASE WHEN typeof(payload_json)='text' AND "
            "length(CAST(payload_json AS BLOB)) BETWEEN 1 AND ? THEN payload_json END "
            "FROM audit_log WHERE seq=? LIMIT 1",
            (self.max_payload_bytes, sequence),
        )
        if not rows:
            return None
        action, actor, component, row_hash, payload_hash, timestamp, input_ref, raw = rows[0]
        if action != _ACTION:
            return None
        if (
            actor != "SYSTEM"
            or component != _COMPONENT
            or type(raw) is not str
            or type(row_hash) is not str
            or type(payload_hash) is not str
            or type(timestamp) is not int
        ):
            raise AuditIntegrityError("FORWARD_COHORT_ORIGINAL_AUDIT_REQUIRED")
        data = raw.encode("ascii")
        if hashlib.sha256(data).hexdigest() != payload_hash:
            raise AuditIntegrityError("FORWARD_COHORT_PAYLOAD_HASH_MISMATCH")
        artifact = ForwardCohortArtifact.from_bytes(data)
        if artifact.canonical_bytes() != data or artifact.family_id != input_ref:
            raise AuditIntegrityError("FORWARD_COHORT_ORIGINAL_BYTES_REQUIRED")
        self._check(writer, deadline_ns)
        return StoredForwardCohort(
            artifact, AuditHead("core.db", sequence, row_hash), payload_hash, timestamp
        )

    def _members(
        self, writer: WriterConnection, request: ForwardCohortRequest, deadline_ns: int
    ) -> tuple[ForwardRegisteredMember, ...]:
        source = loads_strict(request.source.document_json.encode("ascii"))
        if type(source) is not dict:
            raise ForwardCohortError("FORWARD_COHORT_ORIGINAL_PLAN_REQUIRED")
        plan = decode_study_plan(canonical_bytes(source["plan"]), study_id=request.source.ref)
        grid_bytes = canonical_bytes(source["grid"])
        grid = decode_grid(
            grid_bytes,
            RetuneGridPolicy(
                max_params=plan.design.max_grid_params, max_candidates=plan.design.max_candidates
            ),
            grid_sha256=hashlib.sha256(grid_bytes).hexdigest(),
        )
        if tuple(candidate.candidate_id for candidate in grid.candidates) != plan.candidate_ids:
            raise ForwardCohortError("FORWARD_COHORT_ORIGINAL_GRID_ROSTER_MISMATCH")
        raw_baseline = source.get("baseline_parameters")
        baseline_parameters: tuple[ParamValue, ...] | None = None
        if raw_baseline is not None:
            if type(raw_baseline) is not list:
                raise ForwardCohortError("FORWARD_COHORT_ORIGINAL_BASELINE_PARAMETERS_REQUIRED")
            try:
                baseline_parameters = tuple(
                    ParamValue.from_bytes(canonical_bytes(item)) for item in raw_baseline
                )
            except (TypeError, ValueError) as error:
                raise ForwardCohortError(
                    "FORWARD_COHORT_ORIGINAL_BASELINE_PARAMETERS_REQUIRED"
                ) from error
        found: list[ForwardRegisteredMember] = []
        for member, candidate in zip(request.members, grid.candidates, strict=True):
            self._check(writer, deadline_ns)
            original = self.strategies.read_pending(
                writer, version_id=member.strategy_version_id, deadline_ns=deadline_ns
            )
            if original is None:
                raise ForwardCohortError("FORWARD_COHORT_MEMBER_NOT_REGISTERED")
            registration = original.registration
            body = loads_strict(original.definition_bytes)
            if type(body) is not dict or body.get("lineage_id") != plan.lineage_id:
                raise ForwardCohortError("FORWARD_COHORT_ORIGINAL_LINEAGE_MISMATCH")
            raw_values = body.get("param_values")
            if type(raw_values) is not list:
                raise ForwardCohortError("FORWARD_COHORT_ORIGINAL_PARAMETERS_REQUIRED")
            values = tuple(
                ParamValue.model_validate_json(canonical_bytes(item), strict=True)
                for item in raw_values
            )
            expected = parameters_for_candidate(candidate, baseline_parameters=baseline_parameters)
            selected = {item.name: item.value for item in values}
            if (
                values != expected
                if baseline_parameters is not None
                else any(selected.get(item.name) != item.value for item in expected)
            ):
                raise ForwardCohortError("FORWARD_COHORT_CANDIDATE_DEFINITION_MISMATCH")
            ((payload_hash,),) = writer.query(
                "SELECT payload_hash FROM audit_log WHERE seq=? AND action='STRATEGY_REGISTERED'",
                (registration.audit_sequence,),
            )
            if type(payload_hash) is not str:
                raise AuditIntegrityError("FORWARD_COHORT_MEMBER_AUDIT_REQUIRED")
            found.append(
                ForwardRegisteredMember(
                    candidate_id=member.candidate_id,
                    strategy_version_id=member.strategy_version_id,
                    content_sha256=registration.content_sha256,
                    registration_audit_sequence=registration.audit_sequence,
                    registration_payload_sha256=payload_hash,
                    registration_json=registration.canonical_bytes().decode("ascii"),
                )
            )
        return tuple(found)

    def publish_retune_pending(
        self,
        writer: WriterConnection,
        *,
        source: RegistrationSource,
        niche_id: str,
        policy_ref: str,
        champion_version_id: str | None,
        members: tuple[ForwardCohortMember, ...],
        deadline_ns: int,
    ) -> StoredForwardCohort:
        self._owned(writer)
        self._check(writer, deadline_ns)
        if len(source.canonical_bytes()) > self.max_payload_bytes:
            raise ForwardCohortError("FORWARD_COHORT_PAYLOAD_ALLOCATION_EXCEEDED")
        request = ForwardCohortRequest(
            source=source,
            niche_id=niche_id,
            policy_ref=policy_ref,
            champion_version_id=champion_version_id,
            members=members,
        )
        with self._budget(writer, deadline_ns):
            audit = AuditLog(
                writer, self.clock, abort_check=lambda: self._check(writer, deadline_ns)
            )
            audit.verify_new()
            registered = self._members(writer, request, deadline_ns)
            lower = max(member.registration_audit_sequence for member in registered)
            upper = min(_INT64_MAX, lower + self.max_audit_rows - 1)
            matches = writer.query(
                "SELECT seq FROM audit_log WHERE seq>=? AND seq<=? "
                "AND action=? AND input_ref=? ORDER BY seq LIMIT 2",
                (lower, upper, _ACTION, request.family_id),
            )
            if len(matches) > 1:
                raise AuditIntegrityError("FORWARD_COHORT_DUPLICATE_PUBLICATION")
            if matches:
                ((sequence,),) = matches
                if type(sequence) is not int:
                    raise AuditIntegrityError("FORWARD_COHORT_ORIGINAL_SEQUENCE_REQUIRED")
                saved = self._read(writer, sequence, deadline_ns)
                if saved is None or saved.artifact.request != request:
                    raise AuditIntegrityError("FORWARD_COHORT_ORIGINAL_REQUEST_MISMATCH")
                return saved
            snapshot = PromotionRepository(self.owner).capture_pending(
                writer,
                request.members[0].strategy_version_id,
                request.niche_id,
                deadline_ns=deadline_ns,
            )
            champion = None if snapshot.niche is None else snapshot.niche.champion_id
            if request.champion_version_id != champion:
                raise ForwardCohortError("FORWARD_COHORT_CURRENT_CHAMPION_MISMATCH")
            if audit.head().sequence >= upper:
                raise ForwardCohortError("FORWARD_COHORT_SEARCH_ALLOCATION_EXHAUSTED")
            artifact = ForwardCohortArtifact(
                action=_ACTION,
                family_id=request.family_id,
                request=request,
                registered_members=registered,
                registered_utc_ns=self.clock.now_utc_ns(),
            )
            raw = artifact.canonical_bytes()
            if len(raw) > self.max_payload_bytes:
                raise ForwardCohortError("FORWARD_COHORT_PAYLOAD_ALLOCATION_EXCEEDED")
            self._check(writer, deadline_ns)
        if writer._active_read_budget() is not None:  # noqa: SLF001 -- Never remove the caller's read lease to gain write authority.
            raise ForwardCohortError("FORWARD_COHORT_WRITE_REQUIRES_RETIRED_READ_LEASE")
        head = audit.append_pending(
            _ACTION,
            artifact.model_dump(mode="python"),
            AuditContext("SYSTEM", _COMPONENT),
            input_ref=request.family_id,
        )
        ((timestamp,),) = writer.query(
            "SELECT ts_utc_ns FROM audit_log WHERE seq=?", (head.sequence,)
        )
        if type(timestamp) is not int or not 0 <= timestamp <= _INT64_MAX:
            raise AuditIntegrityError("FORWARD_COHORT_ORIGINAL_AUDIT_TIME_REQUIRED")
        self._check(writer, deadline_ns)
        return StoredForwardCohort(artifact, head, hashlib.sha256(raw).hexdigest(), timestamp)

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

    async def publish_retune(
        self,
        *,
        source: RegistrationSource,
        niche_id: str,
        policy_ref: str,
        champion_version_id: str | None,
        members: tuple[ForwardCohortMember, ...],
        deadline_ns: int,
    ) -> StoredForwardCohort:
        def operation(writer: WriterConnection) -> StoredForwardCohort:
            self._check(writer, deadline_ns)
            with writer.transaction():
                result = self.publish_retune_pending(
                    writer,
                    source=source,
                    niche_id=niche_id,
                    policy_ref=policy_ref,
                    champion_version_id=champion_version_id,
                    members=members,
                    deadline_ns=deadline_ns,
                )
                self._check(writer, deadline_ns)
            return result

        return await self._run(operation)

    async def read_at(self, sequence: int, *, deadline_ns: int) -> StoredForwardCohort | None:
        if type(sequence) is not int or sequence < 1:
            raise ForwardCohortError("FORWARD_COHORT_ORIGINAL_SEQUENCE_REQUIRED")

        def operation(writer: WriterConnection) -> StoredForwardCohort | None:
            self._check(writer, deadline_ns)
            with writer.transaction():
                self._owned(writer)
                with self._budget(writer, deadline_ns):
                    AuditLog(
                        writer, self.clock, abort_check=lambda: self._check(writer, deadline_ns)
                    ).verify_new()
                    return self._read(writer, sequence, deadline_ns)

        return await self._run(operation)
