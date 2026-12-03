"""Promotion records on the original FULL Core writer; one atomic niche/version CAS.

No database, thread, detector, gate authority or background task is created here.
The Core desk supplies a synchronous local evaluator, which decodes the original
source documents loaded below. A reference or saved result never authorizes LIVE.
"""

from __future__ import annotations

import asyncio
import inspect
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Literal

from trader.store.audit_db import AuditContext, AuditHead, AuditIntegrityError, AuditLog, now
from trader.store.migrate import require_full
from trader.store.promotion_catalogue import (
    CatalogueAfter,
    CatalogueBudgetError,
    CatalogueItem,
    CatalogueOrigin,
    CataloguePage,
)
from trader.store.repos.base import outbox_pending
from trader.store.repos.learn_schedule import LearnScheduleRepository
from trader.store.repos.strategy import StrategyRepository
from trader.store.writer_thread import WriterThread
from trader_domain.canonical_json import CONTENT_ID_CHARS, canonical_bytes, canonical_sha256
from trader_domain.notify_model import EventKind, delivery_key, rule_for, sanitize_fields
from trader_domain.promo_desk import DeskVerdict, EvaluationTrigger
from trader_domain.promo_stage import Stage, canonical_stage, rung_index
from trader_domain.promotion_catalogue_port import CatalogueCursorError
from trader_domain.promotion_models import (
    INT64_MAX,
    MAX_DOCUMENT_BYTES,
    CoreAuditOwnerSource,
    CoreEvaluationContext,
    CorePromotionEvaluation,
    CorePromotionUnavailable,
    CoreUninitializedPromotionResult,
    ObserveStartInput,
    ObserveStartResult,
    PromotionBundleDecision,
    PromotionBundleResult,
    PromotionCommand,
    PromotionDecision,
    PromotionEvaluation,
    PromotionInput,
    PromotionMonitorInput,
    PromotionMonitorResult,
    PromotionMonitorUninitializedResult,
    PromotionNiche,
    PromotionParticipantSnapshot,
    PromotionResult,
    PromotionSnapshot,
    PromotionStageAssignment,
    PromotionState,
    PromotionUnavailable,
    PromotionUninitializedResult,
    SourceDocument,
    SourceKind,
    StoredPromotionCommand,
    StoredPromotionResult,
    UninitializedPromotionResult,
    decode_promotion_input,
    decode_promotion_result,
)
from trader_domain.risk_records import GENESIS_HASH

if TYPE_CHECKING:
    from contextlib import AbstractContextManager

    from trader.store.connection import WriterConnection
    from trader.store.repos.learn_schedule import StoredEvaluationInterval

type PromotionEvaluator = Callable[
    [WriterConnection, PromotionSnapshot, PromotionInput, tuple[SourceDocument, ...]],
    PromotionDecision | PromotionBundleDecision | PromotionUnavailable,
]
type ObserveStartEvaluator = Callable[
    [WriterConnection, PromotionSnapshot, ObserveStartInput, tuple[SourceDocument, ...]],
    PromotionDecision | PromotionUnavailable,
]
type _CommandEvaluator = Callable[
    [WriterConnection, PromotionSnapshot, StoredPromotionCommand, tuple[SourceDocument, ...]],
    PromotionDecision | PromotionBundleDecision | PromotionUnavailable,
]
type MonitorEvaluator = Callable[
    [WriterConnection, PromotionSnapshot, PromotionMonitorInput],
    PromotionDecision | PromotionUnavailable,
]
_AUDIT_CONTEXT = AuditContext("SYSTEM", "PromotionDesk")
_SHA256_HEX_CHARS = 64
_PROMOTION_RECORD_ID_CHARS = len("prm_") + CONTENT_ID_CHARS
_EVALUATION_ENVELOPE_BYTES = 2 * MAX_DOCUMENT_BYTES + len(
    b'{"promotion_input":,"promotion_result":}'
)


@dataclass(frozen=True, slots=True)
class _SourceHeader:
    action: str
    actor: str


@dataclass(frozen=True, slots=True)
class _CaptureContext:
    snapshot: PromotionSnapshot
    original_state_result: PromotionResult | None


@dataclass(frozen=True, slots=True)
class _OperationContext:
    request: StoredPromotionCommand
    result: StoredPromotionResult


@dataclass(frozen=True, slots=True)
class CurrentPromotionCommand:
    """Current state origin and separate original command context, without a grant."""

    snapshot: PromotionSnapshot
    state_origin: CatalogueOrigin
    command_origin: CatalogueOrigin | None


@dataclass(frozen=True, slots=True)
class PromotionApprovalAssessment:
    """Current original HOLD DATA for a derived display, never a HUMAN approval.

    The original objects and operation identity remain unchanged. No new time,
    display, policy hash, effect operation or authority is invented by this read.
    """

    request: PromotionCommand
    result: PromotionResult
    snapshot: PromotionSnapshot
    audit_sequence: int
    payload_sha256: str
    database_name: Literal["core.db"] = "core.db"


@dataclass(frozen=True, slots=True)
class PromotionMonitorEnrollment:
    """Read-only original PROMOTE source and its actual current capture.

    This creates no monitor registration or policy. The original result retains
    its registered version/niche revisions; current may include later HOLD or
    demotion effects. Audit coordinates and UTC are read only after publication.
    """

    request: PromotionCommand
    result: PromotionResult
    current: PromotionSnapshot
    audit_sequence: int
    payload_sha256: str
    audit_record_hash: str
    promoted_utc_ns: int
    policy_packet: None = None


class PromotionStoreError(ValueError):
    """A native record, its original input or its required ownership is unavailable."""


class PromotionCatalogueUnavailableError(PromotionStoreError):
    """The catalogue's required native registrar is unavailable."""


class PromotionConflictError(PromotionStoreError):
    """The recorded operation, version or niche changed; no overwrite took place."""


def _text(raw: object) -> str:
    if type(raw) is not str:
        raise PromotionStoreError("PROMOTION_STORED_TEXT_REQUIRED")
    return raw


def _sequence(raw: object) -> int:
    if type(raw) is not int or raw < 1:
        raise PromotionStoreError("PROMOTION_STORED_SEQUENCE_REQUIRED")
    return raw


@dataclass(slots=True)
class _CatalogueRead:
    cut: AuditHead
    remaining: int
    charged: set[tuple[str, int]] = field(default_factory=set)
    origins: dict[int, CatalogueOrigin] = field(default_factory=dict)
    max_origin_records: int | None = None

    def reserve(self, kind: str, sequence: int, size: object, bound: int) -> None:
        if type(size) is not int or not 0 < size <= bound:
            raise AuditIntegrityError("PROMOTION_CATALOGUE_SOURCE_SIZE_REFUSED")
        key = kind, sequence
        if key in self.charged:
            return
        if size > self.remaining:
            raise CatalogueBudgetError("PROMOTION_CATALOGUE_SOURCE_BUDGET_EXCEEDED")
        self.remaining -= size
        self.charged.add(key)


class PromotionRepository:
    def __init__(
        self, owner: WriterThread, *, strategies: StrategyRepository | None = None
    ) -> None:
        if (
            type(owner) is not WriterThread
            or owner.schema.database_name != "core.db"
            or owner.settings.path.name != "core.db"
        ):
            raise PromotionStoreError("PROMOTION_ORIGINAL_CORE_OWNER_REQUIRED")
        self.owner, self.clock = owner, owner.clock
        if strategies is not None and (
            type(strategies) is not StrategyRepository
            or strategies.owner is not owner
            or strategies.clock is not self.clock
        ):
            raise PromotionStoreError("PROMOTION_CATALOGUE_ORIGINAL_REGISTRAR_REQUIRED")
        self.strategies = strategies

    def _deadline(self, deadline_ns: int) -> None:
        if type(deadline_ns) is not int or deadline_ns < 0:
            raise PromotionStoreError("PROMOTION_ORIGINAL_DEADLINE_REQUIRED")
        if self.clock.monotonic_ns() >= deadline_ns:
            raise TimeoutError("PROMOTION_ORIGINAL_DEADLINE_ENDED")

    def _owned(self, writer: WriterConnection) -> None:
        if not self.owner.audit_connection_is_owned(writer) or self.owner.clock is not self.clock:
            raise PromotionStoreError("PROMOTION_WRITER_NOT_OWNED")
        require_full(writer)

    def _audit(self, writer: WriterConnection, deadline_ns: int) -> AuditLog:
        return AuditLog(
            writer, self.clock, abort_check=lambda: self._read_check(writer, deadline_ns)
        )

    def _read_check(self, writer: WriterConnection, deadline_ns: int) -> None:
        writer.check_read_budget()
        self._deadline(deadline_ns)

    def _read_budget(
        self, writer: WriterConnection, deadline_ns: int
    ) -> AbstractContextManager[None]:
        if writer._active_read_budget() is not None:  # noqa: SLF001 -- Preserve this original Writer's caller lease and admission check.
            return writer.narrow_read_budget(lambda: self._deadline(deadline_ns))
        return writer.read_budget(lambda: self._deadline(deadline_ns))

    async def _run[T](self, operation: Callable[[WriterConnection], T]) -> T:
        # The original writer may already be committing when its caller is cancelled.
        # Drain the one admitted job before propagating cancellation; durable operation
        # lookup then recovers its result. Do not cancel/re-submit the financial job.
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

    def _result(
        self, writer: WriterConnection, operation_id: str, deadline_ns: int
    ) -> StoredPromotionResult | None:
        context = self._result_context(writer, operation_id, deadline_ns)
        return None if context is None else context.result

    def _result_context(
        self, writer: WriterConnection, operation_id: str, deadline_ns: int
    ) -> _OperationContext | None:
        rows = writer.query(
            "SELECT result_json,audit_seq FROM promotion_record WHERE operation_id=? LIMIT 1",
            (operation_id,),
        )
        if not rows:
            return None
        raw, sequence = rows[0]
        result = decode_promotion_result(_text(raw).encode("ascii"))
        if result.audit_sequence != _sequence(sequence) or result.operation_id != operation_id:
            raise AuditIntegrityError("PROMOTION_OPERATION_IDENTITY_MISMATCH")
        original = self._audit(writer, deadline_ns).payload(result.audit_sequence)
        if canonical_bytes(original.get("promotion_result")) != result.canonical_bytes():
            raise AuditIntegrityError("PROMOTION_OPERATION_ORIGINAL_MISMATCH")
        input_document = original.get("promotion_input")
        raw_input = canonical_bytes(input_document)
        original_input: StoredPromotionCommand = (
            PromotionMonitorInput.from_bytes(raw_input)
            if type(input_document) is dict and input_document.get("kind") == "PROMOTION_MONITOR_V1"
            else decode_promotion_input(raw_input)
        )
        if result.input_id != original_input.input_id or (
            isinstance(result, PromotionUninitializedResult)
            and (
                result.version_id != original_input.version_id
                or result.niche_id != original_input.niche_id
            )
        ):
            raise AuditIntegrityError("PROMOTION_OPERATION_ORIGINAL_INPUT_MISMATCH")
        self._read_check(writer, deadline_ns)
        return _OperationContext(original_input, result)

    def _capture(
        self, writer: WriterConnection, version_id: str, niche_id: str, deadline_ns: int
    ) -> PromotionSnapshot:
        return self._capture_context(writer, version_id, niche_id, deadline_ns).snapshot

    @staticmethod
    def _original_state(result: PromotionResult, version_id: str) -> tuple[int, PromotionState]:
        if result.decision.state.version_id == version_id:
            return result.revision, result.decision.state
        if isinstance(result, PromotionBundleResult):
            matches = tuple(
                change
                for change in result.decision.participants
                if change.state.version_id == version_id
            )
            if len(matches) == 1:
                return matches[0].revision, matches[0].state
        raise AuditIntegrityError("PROMOTION_STATE_ORIGINAL_VERSION_MISMATCH")

    def _participant_snapshots(
        self,
        writer: WriterConnection,
        version_id: str,
        niche_id: str,
        niche: PromotionNiche | None,
        requested: tuple[str, ...],
        deadline_ns: int,
        catalogue: _CatalogueRead | None = None,
    ) -> tuple[PromotionParticipantSnapshot, ...]:
        identities = set(requested)
        if niche is not None:
            identities.update(niche.challenger_ids)
            if niche.champion_id is not None:
                identities.add(niche.champion_id)
        identities.discard(version_id)
        participants = []
        for identity in sorted(identities):
            self._deadline(deadline_ns)
            member = self._capture_context(
                writer,
                identity,
                niche_id,
                deadline_ns,
                include_participants=False,
                catalogue=catalogue,
            ).snapshot
            participants.append(
                PromotionParticipantSnapshot(
                    version_id=identity, revision=member.revision, state=member.state
                )
            )
        return tuple(participants)

    def _capture_result(
        self,
        writer: WriterConnection,
        sequence: int,
        deadline_ns: int,
        *,
        kind: Literal["STATE", "NICHE"],
        known_result: PromotionResult | None,
        catalogue: _CatalogueRead | None,
    ) -> PromotionResult:
        if catalogue is not None:
            result: StoredPromotionResult = self._catalogue_origin(
                writer, sequence, catalogue, deadline_ns
            ).result
        elif known_result is not None and known_result.audit_sequence == sequence:
            result = known_result
        else:
            original = self._audit(writer, deadline_ns).payload(sequence).get("promotion_result")
            if type(original) is not dict:
                raise AuditIntegrityError(f"PROMOTION_{kind}_ORIGINAL_UNAVAILABLE")
            result = decode_promotion_result(canonical_bytes(original))
        if isinstance(result, PromotionUninitializedResult):
            raise AuditIntegrityError(f"PROMOTION_UNINITIALIZED_RESULT_HAS_{kind}")
        return result

    def _capture_context(  # noqa: PLR0913 -- Existing capture options plus optional fixed-cut read context.
        self,
        writer: WriterConnection,
        version_id: str,
        niche_id: str,
        deadline_ns: int,
        *,
        include_participants: bool = True,
        requested_participants: tuple[str, ...] = (),
        known_result: PromotionResult | None = None,
        catalogue: _CatalogueRead | None = None,
    ) -> _CaptureContext:
        cut = INT64_MAX if catalogue is None else catalogue.cut.sequence
        if catalogue is not None:
            self._catalogue_capture_headers(writer, version_id, niche_id, catalogue)
        states = writer.query(
            "SELECT revision,CASE WHEN typeof(state_json)='text' AND "
            "length(CAST(state_json AS BLOB)) BETWEEN 1 AND ? THEN state_json END,"
            "audit_seq FROM promotion_state "
            "WHERE version_id=? AND audit_seq<=? ORDER BY revision DESC LIMIT 1",
            (MAX_DOCUMENT_BYTES, version_id, cut),
        )
        niches = writer.query(
            "SELECT revision,CASE WHEN typeof(niche_json)='text' AND "
            "length(CAST(niche_json AS BLOB)) BETWEEN 1 AND ? THEN niche_json END,"
            "audit_seq FROM promotion_niche "
            "WHERE niche_id=? AND audit_seq<=? ORDER BY revision DESC LIMIT 1",
            (MAX_DOCUMENT_BYTES, niche_id, cut),
        )
        state: PromotionState | None = None
        niche: PromotionNiche | None = None
        state_result: PromotionResult | None = None
        revision = niche_revision = 0
        if states:
            stored_revision, raw, sequence = states[0]
            revision = _sequence(stored_revision)
            state = PromotionState.from_bytes(_text(raw).encode("ascii"))
            result = self._capture_result(
                writer,
                _sequence(sequence),
                deadline_ns,
                kind="STATE",
                known_result=known_result,
                catalogue=catalogue,
            )
            original_revision, original_state = self._original_state(result, version_id)
            if (
                original_revision != revision
                or result.audit_sequence != sequence
                or original_state != state
                or state.version_id != version_id
                or state.niche_id != niche_id
            ):
                raise AuditIntegrityError("PROMOTION_STATE_ORIGINAL_MISMATCH")
            state_result = result
        if niches:
            stored_revision, raw, sequence = niches[0]
            niche_revision = _sequence(stored_revision)
            niche = PromotionNiche.from_bytes(_text(raw).encode("ascii"))
            result = self._capture_result(
                writer,
                _sequence(sequence),
                deadline_ns,
                kind="NICHE",
                known_result=state_result,
                catalogue=catalogue,
            )
            if (
                result.niche_revision != niche_revision
                or result.audit_sequence != sequence
                or result.decision.niche != niche
                or niche.niche_id != niche_id
            ):
                raise AuditIntegrityError("PROMOTION_NICHE_ORIGINAL_MISMATCH")
        participants = (
            self._participant_snapshots(
                writer, version_id, niche_id, niche, requested_participants, deadline_ns, catalogue
            )
            if include_participants
            else ()
        )
        return _CaptureContext(
            PromotionSnapshot(
                revision=revision,
                niche_revision=niche_revision,
                state=state,
                niche=niche,
                participants=participants,
            ),
            state_result,
        )

    def _catalogue_capture_headers(
        self,
        writer: WriterConnection,
        version_id: str,
        niche_id: str,
        read: _CatalogueRead,
    ) -> None:
        for kind, rows in (
            (
                "state",
                writer.query(
                    "SELECT audit_seq,length(CAST(state_json AS BLOB)),typeof(state_json) "
                    "FROM promotion_state WHERE version_id=? AND audit_seq<=? "
                    "ORDER BY revision DESC LIMIT 1",
                    (version_id, read.cut.sequence),
                ),
            ),
            (
                "niche",
                writer.query(
                    "SELECT audit_seq,length(CAST(niche_json AS BLOB)),typeof(niche_json) "
                    "FROM promotion_niche WHERE niche_id=? AND audit_seq<=? "
                    "ORDER BY revision DESC LIMIT 1",
                    (niche_id, read.cut.sequence),
                ),
            ),
        ):
            if rows:
                sequence, size, storage = rows[0]
                if storage != "text":
                    raise AuditIntegrityError("PROMOTION_CATALOGUE_SOURCE_STORAGE_REFUSED")
                # State is keyed by version; several bundle members can share one audit.
                key = kind if kind == "niche" else "state:" + version_id
                read.reserve(key, _sequence(sequence), size, MAX_DOCUMENT_BYTES)

    def _catalogue_origin(
        self,
        writer: WriterConnection,
        sequence: int,
        read: _CatalogueRead,
        deadline_ns: int,
    ) -> CatalogueOrigin:
        if sequence in read.origins:
            return read.origins[sequence]
        if read.max_origin_records is not None and len(read.origins) >= read.max_origin_records:
            raise CatalogueBudgetError("PROMOTION_CURRENT_COMMAND_RECORD_ALLOCATION_LIMIT")
        if sequence > read.cut.sequence:
            raise AuditIntegrityError("PROMOTION_CATALOGUE_ORIGIN_AFTER_CUT")
        headers = writer.query(
            "SELECT length(CAST(r.input_json AS BLOB)),length(CAST(r.result_json AS BLOB)),"
            "length(CAST(a.payload_json AS BLOB)),a.payload_hash,a.row_hash "
            "FROM promotion_record r JOIN audit_log a ON a.seq=r.audit_seq "
            "WHERE r.audit_seq=? LIMIT 1",
            (sequence,),
        )
        if not headers:
            raise AuditIntegrityError("PROMOTION_CATALOGUE_ORIGIN_MISSING")
        input_size, result_size, envelope_size, digest, row_hash = headers[0]
        read.reserve("input", sequence, input_size, MAX_DOCUMENT_BYTES)
        read.reserve("result", sequence, result_size, MAX_DOCUMENT_BYTES)
        read.reserve("audit", sequence, envelope_size, _EVALUATION_ENVELOPE_BYTES)
        if type(digest) is not str or type(row_hash) is not str:
            raise AuditIntegrityError("PROMOTION_CATALOGUE_ORIGIN_HASH_REQUIRED")
        metadata = self._approval_record(writer, sequence, digest)
        if metadata is None:
            raise AuditIntegrityError("PROMOTION_CATALOGUE_ORIGIN_MISSING")
        operation_id, record_id, version_id, raw_input = metadata
        context = self._result_context(writer, operation_id, deadline_ns)
        if context is None or (
            context.result.audit_sequence != sequence
            or (
                context.result.record_id
                if isinstance(context.result, PromotionUninitializedResult)
                else context.result.decision.record.record_id
            )
            != record_id
            or context.request.version_id != version_id
            or context.request.canonical_bytes() != raw_input.encode("ascii")
        ):
            raise AuditIntegrityError("PROMOTION_CATALOGUE_ORIGIN_IDENTITY_MISMATCH")
        origin = CatalogueOrigin(sequence, digest, row_hash, context.request, context.result)
        read.origins[sequence] = origin
        return origin

    def _catalogue_item(
        self,
        writer: WriterConnection,
        version_id: str,
        cut: AuditHead,
        max_bytes: int,
        deadline_ns: int,
    ) -> CatalogueItem:
        strategies = self.strategies
        if strategies is None:
            raise PromotionCatalogueUnavailableError("PROMOTION_CATALOGUE_REGISTRAR_MISSING")
        read = _CatalogueRead(cut, max_bytes)
        headers = writer.query(
            "SELECT s.audit_seq,length(CAST(s.registration_json AS BLOB)),"
            "length(CAST(a.payload_json AS BLOB)) FROM strategy_version s "
            "JOIN audit_log a ON a.seq=s.audit_seq "
            "WHERE s.strategy_version_id=? AND s.audit_seq<=? LIMIT 1",
            (version_id, cut.sequence),
        )
        if not headers:
            raise AuditIntegrityError("PROMOTION_CATALOGUE_REGISTRATION_MISSING")
        sequence, metadata_size, envelope_size = headers[0]
        read.reserve("registration", _sequence(sequence), metadata_size, MAX_DOCUMENT_BYTES)
        read.reserve(
            "audit",
            _sequence(sequence),
            envelope_size,
            MAX_DOCUMENT_BYTES + len(b'{"strategy_registration":}'),
        )
        registration = strategies.metadata_pending(
            writer,
            version_id=version_id,
            audit_cut=cut.sequence,
            max_bytes=max_bytes,
            deadline_ns=deadline_ns,
        )
        if registration is None:
            raise AuditIntegrityError("PROMOTION_CATALOGUE_REGISTRATION_MISSING")
        assessments = writer.query(
            "SELECT audit_seq FROM promotion_record WHERE version_id=? AND audit_seq<=? "
            "ORDER BY audit_seq DESC LIMIT 1",
            (version_id, cut.sequence),
        )
        primary = (
            self._catalogue_origin(writer, _sequence(assessments[0][0]), read, deadline_ns)
            if assessments
            else None
        )
        if primary is None:
            snapshot = PromotionSnapshot(
                revision=0, niche_revision=0, state=None, niche=None, participants=()
            )
            state_origin = None
        else:
            request = primary.request
            requested = (
                request.candidate_ids if not isinstance(request, PromotionMonitorInput) else ()
            )
            context = self._capture_context(
                writer,
                version_id,
                request.niche_id,
                deadline_ns,
                requested_participants=requested,
                catalogue=read,
            )
            snapshot = context.snapshot
            state_origin = (
                None
                if context.original_state_result is None
                else read.origins[context.original_state_result.audit_sequence]
            )
        self._read_check(writer, deadline_ns)
        return CatalogueItem(
            registration,
            snapshot,
            primary,
            state_origin,
            tuple(read.origins[key] for key in sorted(read.origins)),
        )

    def _catalogue_cut(
        self,
        writer: WriterConnection,
        cut: AuditHead | None,
        after: CatalogueAfter | None,
        deadline_ns: int,
    ) -> tuple[AuditHead, int]:
        head = self._audit(writer, deadline_ns).verify_new()
        selected = head if cut is None else cut
        if (
            type(selected) is not AuditHead
            or selected.database_name != "core.db"
            or type(selected.sequence) is not int
            or not 0 <= selected.sequence <= head.sequence
            or type(selected.row_hash) is not str
        ):
            raise CatalogueCursorError("PROMOTION_CATALOGUE_AUDIT_CUT_REQUIRED")
        expected = (
            [(GENESIS_HASH,)]
            if selected.sequence == 0
            else writer.query(
                "SELECT row_hash FROM audit_log WHERE seq=? LIMIT 1", (selected.sequence,)
            )
        )
        if expected != [(selected.row_hash,)]:
            if cut is None:
                raise AuditIntegrityError("PROMOTION_CATALOGUE_AUDIT_CUT_MISMATCH")
            raise CatalogueCursorError("PROMOTION_CATALOGUE_AUDIT_CUT_MISMATCH")
        start = 0
        if after is not None:
            start = after.registration_audit_sequence
            if type(start) is not int or not 1 <= start <= selected.sequence:
                raise CatalogueCursorError("PROMOTION_CATALOGUE_CURSOR_REQUIRED")
            cursor = writer.query(
                "SELECT CASE WHEN strategy_version_id=? THEN 1 ELSE 0 END "
                "FROM strategy_version WHERE audit_seq=? LIMIT 1",
                (after.version_id, start),
            )
            if cursor != [(1,)]:
                raise CatalogueCursorError("PROMOTION_CATALOGUE_CURSOR_MISMATCH")
        return selected, start

    @staticmethod
    def _catalogue_page_bound(
        page: CataloguePage, max_bytes: int, *, reserve_end: bool = False
    ) -> None:
        size = len(page.canonical_bytes())
        if reserve_end:
            finished = CataloguePage(page.cut, page.items, page.next_after, has_more=False)
            size = max(size, len(finished.canonical_bytes()))
        if size > max_bytes:
            raise CatalogueBudgetError("PROMOTION_CATALOGUE_PAGE_BUDGET_EXCEEDED")

    @staticmethod
    def _catalogue_identity(writer: WriterConnection, sequence: int, max_bytes: int) -> str:
        headers = writer.query(
            "SELECT typeof(strategy_version_id),length(CAST(strategy_version_id AS BLOB)) "
            "FROM strategy_version WHERE audit_seq=? LIMIT 1",
            (sequence,),
        )
        if not headers or headers[0][0] != "text":
            raise AuditIntegrityError("PROMOTION_CATALOGUE_REGISTRATION_ID_REQUIRED")
        size = headers[0][1]
        if type(size) is not int or not 0 < size <= MAX_DOCUMENT_BYTES:
            raise AuditIntegrityError("PROMOTION_CATALOGUE_REGISTRATION_ID_REQUIRED")
        if size > max_bytes:
            raise CatalogueBudgetError("PROMOTION_CATALOGUE_ID_BUDGET_EXCEEDED")
        return _text(
            writer.query(
                "SELECT strategy_version_id FROM strategy_version WHERE audit_seq=? LIMIT 1",
                (sequence,),
            )[0][0]
        )

    @staticmethod
    def _catalogue_next(writer: WriterConnection, after: int, cut: int) -> int | None:
        rows = writer.query(
            "SELECT audit_seq FROM strategy_version WHERE audit_seq>? AND audit_seq<=? "
            "ORDER BY audit_seq LIMIT 1",
            (after, cut),
        )
        return None if not rows else _sequence(rows[0][0])

    def _catalogue_page(
        self,
        writer: WriterConnection,
        *,
        selected: AuditHead,
        start: int,
        after: CatalogueAfter | None,
        limit: int,
        max_bytes: int,
        deadline_ns: int,
    ) -> CataloguePage:
        # UNIQUE audit_seq is the existing selector index. Fetch one header
        # at a time: an arbitrarily large caller limit never allocates a roster.
        items: list[CatalogueItem] = []
        cursor_after = after
        position = start
        more = False
        while len(items) < limit:
            sequence = self._catalogue_next(writer, position, selected.sequence)
            if sequence is None:
                break
            self._read_check(writer, deadline_ns)
            previous = CataloguePage(selected, tuple(items), cursor_after, has_more=True)
            remaining = max_bytes - len(previous.canonical_bytes())
            try:
                version = self._catalogue_identity(writer, sequence, remaining)
                candidate_cursor = CatalogueAfter(sequence, version)
                item = self._catalogue_item(writer, version, selected, remaining, deadline_ns)
                candidate_page = CataloguePage(
                    selected, (*items, item), candidate_cursor, has_more=True
                )
                self._catalogue_page_bound(candidate_page, max_bytes, reserve_end=True)
            except CatalogueBudgetError:
                if not items:
                    raise
                more = True
                break
            items.append(item)
            cursor_after = candidate_cursor
            position = sequence
        else:
            more = self._catalogue_next(writer, position, selected.sequence) is not None
        page = CataloguePage(selected, tuple(items), cursor_after, more)
        self._catalogue_page_bound(page, max_bytes)
        self._read_check(writer, deadline_ns)
        return page

    async def catalogue(
        self,
        *,
        cut: AuditHead | None,
        after: CatalogueAfter | None,
        limit: int,
        max_bytes: int,
        deadline_ns: int,
    ) -> CataloguePage:
        """Complete native DATA at a fixed audit cut, ordered by registration.

        max_bytes bounds the canonical page and each selected item's cumulative
        unique original body allocations (metadata, state, records and envelopes).
        Definition BLOBs are never loaded. A short page resumes after its last
        emitted registration, without omitting an oversized or corrupt next item.
        """
        if type(limit) is not int or not 1 <= limit < INT64_MAX:
            raise CatalogueCursorError("PROMOTION_CATALOGUE_LIMIT_REQUIRED")
        if type(max_bytes) is not int or not 1 <= max_bytes <= INT64_MAX:
            raise CatalogueCursorError("PROMOTION_CATALOGUE_BYTE_BOUND_REQUIRED")
        if after is not None and (cut is None or type(after) is not CatalogueAfter):
            raise CatalogueCursorError("PROMOTION_CATALOGUE_CUT_CURSOR_REQUIRED")

        def operation(writer: WriterConnection) -> CataloguePage:
            self._deadline(deadline_ns)
            self._owned(writer)
            if self.strategies is None:
                raise PromotionCatalogueUnavailableError("PROMOTION_CATALOGUE_REGISTRAR_MISSING")
            with writer.transaction(), self._read_budget(writer, deadline_ns):
                selected, start = self._catalogue_cut(writer, cut, after, deadline_ns)
                return self._catalogue_page(
                    writer,
                    selected=selected,
                    start=start,
                    after=after,
                    limit=limit,
                    max_bytes=max_bytes,
                    deadline_ns=deadline_ns,
                )

        return await self._run(operation)

    async def capture(
        self, version_id: str, niche_id: str, *, deadline_ns: int
    ) -> PromotionSnapshot:
        def operation(writer: WriterConnection) -> PromotionSnapshot:
            with writer.transaction():
                return self.capture_pending(writer, version_id, niche_id, deadline_ns=deadline_ns)

        return await self._run(operation)

    def _pending(self, writer: WriterConnection, deadline_ns: int) -> None:
        self._deadline(deadline_ns)
        self._owned(writer)
        if not writer.transaction_active:
            raise PromotionStoreError("PROMOTION_CALLER_FULL_TRANSACTION_REQUIRED")
        self._audit(writer, deadline_ns).verify_new()

    def _current_command_parent(
        self, writer: WriterConnection, origin: CatalogueOrigin, version_id: str
    ) -> tuple[int, int | None] | None:
        request = origin.request
        expected_revision: int | None = None
        if isinstance(request, PromotionMonitorInput):
            rows = writer.query(
                "SELECT audit_seq FROM promotion_record WHERE operation_id=? LIMIT 1",
                (request.promotion_operation_id,),
            )
        elif isinstance(origin.result, PromotionBundleResult):
            changes = tuple(
                change
                for change in origin.result.decision.participants
                if change.state.version_id == version_id
            )
            if len(changes) != 1:
                return None
            expected_revision = changes[0].expected_revision
            rows = writer.query(
                "SELECT audit_seq FROM promotion_state WHERE version_id=? AND revision=? LIMIT 1",
                (version_id, expected_revision),
            )
        else:
            return None
        return None if not rows else (_sequence(rows[0][0]), expected_revision)

    def _current_command_origin(
        self,
        writer: WriterConnection,
        state_origin: CatalogueOrigin,
        version_id: str,
        niche_id: str,
        read: _CatalogueRead,
        deadline_ns: int,
    ) -> CatalogueOrigin | None:
        origin = state_origin
        seen: set[int] = set()
        while True:
            self._read_check(writer, deadline_ns)
            if origin.audit_sequence in seen:
                raise AuditIntegrityError("PROMOTION_CURRENT_COMMAND_ANCESTRY_CYCLE")
            seen.add(origin.audit_sequence)
            request = origin.request
            if request.niche_id != niche_id:
                raise AuditIntegrityError("PROMOTION_CURRENT_COMMAND_NICHE_MISMATCH")
            if (
                not isinstance(request, PromotionMonitorInput)
                and version_id in request.candidate_ids
            ):
                return origin
            parent = self._current_command_parent(writer, origin, version_id)
            if parent is None:
                return None
            sequence, expected_revision = parent
            if sequence >= origin.audit_sequence:
                raise AuditIntegrityError("PROMOTION_CURRENT_COMMAND_REFERENCE_NOT_PRIOR")
            origin = self._catalogue_origin(writer, sequence, read, deadline_ns)
            if expected_revision is not None:
                if not isinstance(origin.result, PromotionResult):
                    raise AuditIntegrityError("PROMOTION_CURRENT_COMMAND_PRIOR_STATE_REQUIRED")
                revision, state = self._original_state(origin.result, version_id)
                if revision != expected_revision or state.niche_id != niche_id:
                    raise AuditIntegrityError("PROMOTION_CURRENT_COMMAND_PRIOR_REVISION_CHANGED")

    def current_command_pending(
        self,
        writer: WriterConnection,
        version_id: str,
        niche_id: str,
        *,
        max_origin_records: int,
        max_origin_bytes: int,
        deadline_ns: int,
    ) -> CurrentPromotionCommand | None:
        """Read exact current state and finite reference-linked command ancestry.

        No latest-command scan, job, transaction, source fact or stage is created.
        The same caller FULL/read lease and immutable deadline remain installed.
        """
        self._deadline(deadline_ns)
        self._owned(writer)
        if not writer.transaction_active:
            raise PromotionStoreError("PROMOTION_CALLER_FULL_TRANSACTION_REQUIRED")
        if (
            type(max_origin_records) is not int
            or not 0 <= max_origin_records <= INT64_MAX
            or type(max_origin_bytes) is not int
            or not 1 <= max_origin_bytes <= INT64_MAX
        ):
            raise PromotionStoreError("PROMOTION_CURRENT_COMMAND_ALLOCATIONS_REQUIRED")
        with self._read_budget(writer, deadline_ns):
            cut = self._audit(writer, deadline_ns).verify_new()
            read = _CatalogueRead(cut, max_origin_bytes, max_origin_records=max_origin_records)
            captured = self._capture_context(
                writer,
                version_id,
                niche_id,
                deadline_ns,
                include_participants=False,
                catalogue=read,
            )
            original = captured.original_state_result
            if captured.snapshot.state is None:
                self._read_check(writer, deadline_ns)
                return None
            if original is None:
                raise AuditIntegrityError("PROMOTION_CURRENT_COMMAND_STATE_ORIGIN_MISSING")
            state_origin = self._catalogue_origin(
                writer, original.audit_sequence, read, deadline_ns
            )
            command = self._current_command_origin(
                writer, state_origin, version_id, niche_id, read, deadline_ns
            )
            self._read_check(writer, deadline_ns)
            return CurrentPromotionCommand(captured.snapshot, state_origin, command)

    def capture_pending(
        self, writer: WriterConnection, version_id: str, niche_id: str, *, deadline_ns: int
    ) -> PromotionSnapshot:
        """Read on the admitted original caller FULL; no job, transaction or I/O is opened."""
        self._pending(writer, deadline_ns)
        snapshot = self._capture(writer, version_id, niche_id, deadline_ns)
        self._deadline(deadline_ns)
        return snapshot

    async def stage_assignment(
        self, version_id: str, niche_id: str, *, deadline_ns: int
    ) -> PromotionStageAssignment | None:
        """Read the original mode/cut on the same FULL Core owner, without effects.

        This is a source artifact for the actual producer. It grants no account,
        twin, health, paper result or LIVE authority, and invents no missing stage.
        """

        def operation(writer: WriterConnection) -> PromotionStageAssignment | None:
            self._deadline(deadline_ns)
            self._owned(writer)
            with writer.transaction():
                self._audit(writer, deadline_ns).verify_new()
                captured = self._capture_context(writer, version_id, niche_id, deadline_ns)
                snapshot, original = captured.snapshot, captured.original_state_result
                state = snapshot.state
                if state is None:
                    self._deadline(deadline_ns)
                    return None
                if original is None or snapshot.niche is None:
                    raise AuditIntegrityError("PROMOTION_ASSIGNMENT_ORIGINAL_UNAVAILABLE")
                self._deadline(deadline_ns)
                rows = writer.query(
                    "SELECT s.audit_seq,a.seq,CASE WHEN typeof(a.payload_hash)='text' "
                    "AND length(CAST(a.payload_hash AS BLOB))=? THEN a.payload_hash END,"
                    "r.audit_seq,CASE WHEN typeof(r.record_id)='text' "
                    "AND length(CAST(r.record_id AS BLOB))=? THEN r.record_id END,r.version_id "
                    "FROM promotion_state AS s LEFT JOIN audit_log AS a ON a.seq=s.audit_seq "
                    "LEFT JOIN promotion_record AS r ON r.audit_seq=s.audit_seq "
                    "WHERE s.version_id=? AND s.revision=? LIMIT 2",
                    (
                        _SHA256_HEX_CHARS,
                        _PROMOTION_RECORD_ID_CHARS,
                        state.version_id,
                        snapshot.revision,
                    ),
                )
                if len(rows) != 1:
                    raise AuditIntegrityError("PROMOTION_ASSIGNMENT_METADATA_UNAVAILABLE")
                (
                    state_sequence,
                    audit_sequence,
                    payload_hash,
                    record_sequence,
                    record_id,
                    primary_version_id,
                ) = rows[0]
                if (
                    state_sequence != original.audit_sequence
                    or audit_sequence != original.audit_sequence
                    or record_sequence != original.audit_sequence
                    or type(payload_hash) is not str
                    or type(record_id) is not str
                    or record_id != original.decision.record.record_id
                    or primary_version_id != original.decision.state.version_id
                ):
                    raise AuditIntegrityError("PROMOTION_ASSIGNMENT_ORIGINAL_METADATA_MISMATCH")
                assignment = PromotionStageAssignment(
                    version_id=state.version_id,
                    niche_id=state.niche_id,
                    stage=state.stage,
                    stage_entered_ns=state.stage_entered_ns,
                    revision=snapshot.revision,
                    current_niche_revision=snapshot.niche_revision,
                    original_audit_sequence=original.audit_sequence,
                    payload_sha256=payload_hash,
                    prm_record_id=record_id,
                    observed_utc_ns=now(self.clock),
                )
                self._deadline(deadline_ns)
                return assignment

        return await self._run(operation)

    async def operation(
        self, operation_id: str, *, deadline_ns: int
    ) -> StoredPromotionResult | None:
        def operation(writer: WriterConnection) -> StoredPromotionResult | None:
            self._deadline(deadline_ns)
            self._owned(writer)
            with writer.transaction():
                return self.operation_pending(writer, operation_id, deadline_ns=deadline_ns)

        return await self._run(operation)

    def operation_pending(
        self, writer: WriterConnection, operation_id: str, *, deadline_ns: int
    ) -> StoredPromotionResult | None:
        """Recover an original result within the same admitted caller FULL."""
        self._pending(writer, deadline_ns)
        result = self._result(writer, operation_id, deadline_ns)
        self._deadline(deadline_ns)
        return result

    def enrollment_pending(
        self, writer: WriterConnection, operation_id: str, *, deadline_ns: int
    ) -> PromotionMonitorEnrollment | None:
        """Read an original actual PROMOTE inside the caller's same owned FULL.

        The source remains historical after later state revisions. No policy,
        pending action, effect ACK, job or transaction is created by this read.
        """
        self._deadline(deadline_ns)
        self._owned(writer)
        if not writer.transaction_active:
            raise PromotionStoreError("PROMOTION_CALLER_FULL_TRANSACTION_REQUIRED")
        with self._read_budget(writer, deadline_ns):
            self._read_check(writer, deadline_ns)
            rows = writer.query(
                "SELECT r.audit_seq,a.seq,a.database_name,"
                "CASE WHEN typeof(a.payload_hash)='text' "
                "AND length(CAST(a.payload_hash AS BLOB))=? THEN a.payload_hash END,"
                "CASE WHEN typeof(a.row_hash)='text' "
                "AND length(CAST(a.row_hash AS BLOB))=? THEN a.row_hash END,"
                "a.ts_utc_ns FROM promotion_record r LEFT JOIN audit_log a ON a.seq=r.audit_seq "
                "WHERE r.operation_id=? LIMIT 2",
                (_SHA256_HEX_CHARS, _SHA256_HEX_CHARS, operation_id),
            )
            if not rows:
                self._read_check(writer, deadline_ns)
                return None
            if len(rows) != 1:
                raise AuditIntegrityError("PROMOTION_MONITOR_ORIGINAL_NOT_UNIQUE")
            sequence, audit_sequence, database, digest, record_hash, timestamp = rows[0]
            if (
                type(sequence) is not int
                or not 1 <= sequence <= INT64_MAX
                or audit_sequence != sequence
                or database != "core.db"
                or type(digest) is not str
                or type(record_hash) is not str
                or type(timestamp) is not int
                or not 0 <= timestamp <= INT64_MAX
            ):
                raise AuditIntegrityError("PROMOTION_MONITOR_ORIGINAL_METADATA_REQUIRED")
            if any(character not in "0123456789abcdef" for character in digest + record_hash):
                raise AuditIntegrityError("PROMOTION_MONITOR_ORIGINAL_HASH_REQUIRED")
            bounded = self._approval_record(writer, sequence, digest)
            if bounded is None:
                raise AuditIntegrityError("PROMOTION_MONITOR_ORIGINAL_RECORD_REQUIRED")
            saved_operation, record_id, version_id, raw_input = bounded
            self._read_check(writer, deadline_ns)
            self._audit(writer, deadline_ns).verify_new()
            context = self._result_context(writer, operation_id, deadline_ns)
            if context is None:
                raise AuditIntegrityError("PROMOTION_MONITOR_ORIGINAL_RESULT_REQUIRED")
            request, result = context.request, context.result
            original_record_id = (
                result.record_id
                if isinstance(result, PromotionUninitializedResult)
                else result.decision.record.record_id
            )
            if (
                saved_operation != operation_id
                or record_id != original_record_id
                or version_id != request.version_id
                or result.audit_sequence != sequence
                or request.canonical_bytes().decode("ascii") != raw_input
            ):
                raise AuditIntegrityError("PROMOTION_MONITOR_ORIGINAL_IDENTITY_MISMATCH")
            if isinstance(request, PromotionMonitorInput):
                return None
            if not isinstance(result, PromotionResult) or (
                result.decision.record.verdict is not DeskVerdict.PROMOTE
            ):
                self._read_check(writer, deadline_ns)
                return None
            if (
                result.decision.state.version_id != request.version_id
                or result.decision.state.niche_id != request.niche_id
                or result.decision.record.policy_ref != request.policy_ref
                or result.decision.record.evidence_snapshot_id != request.evidence_snapshot_id
                or result.decision.record.trigger is not request.trigger
            ):
                raise AuditIntegrityError("PROMOTION_MONITOR_PROMOTE_INPUT_MISMATCH")
            current = self._capture_context(
                writer,
                request.version_id,
                request.niche_id,
                deadline_ns,
                requested_participants=request.candidate_ids,
            ).snapshot
            self._read_check(writer, deadline_ns)
            return PromotionMonitorEnrollment(
                request, result, current, sequence, digest, record_hash, timestamp
            )

    async def enrollment(
        self, operation_id: str, *, deadline_ns: int
    ) -> PromotionMonitorEnrollment | None:
        """Matching original-owner read job; cancellation retains native cleanup."""

        def operation(writer: WriterConnection) -> PromotionMonitorEnrollment | None:
            self._deadline(deadline_ns)
            self._owned(writer)
            with writer.transaction():
                return self.enrollment_pending(writer, operation_id, deadline_ns=deadline_ns)

        return await self._run(operation)

    def _approval_record(
        self,
        writer: WriterConnection,
        audit_sequence: int,
        payload_sha256: str,
    ) -> tuple[str, str, str, str] | None:
        # audit_seq is UNIQUE on promotion_record; seq is the audit primary key.
        # Return no document before its actual SQL byte bound is established.
        rows = writer.query(
            "SELECT CASE WHEN typeof(r.operation_id)='text' AND "
            "length(CAST(r.operation_id AS BLOB)) BETWEEN 1 AND 200 THEN r.operation_id END,"
            "CASE WHEN typeof(r.record_id)='text' AND length(CAST(r.record_id AS BLOB))=? "
            "THEN r.record_id END,CASE WHEN typeof(r.version_id)='text' AND "
            "length(CAST(r.version_id AS BLOB)) BETWEEN 1 AND ? THEN r.version_id END,"
            "CASE WHEN typeof(r.input_json)='text' AND "
            "length(CAST(r.input_json AS BLOB)) BETWEEN 1 AND ? THEN r.input_json END,"
            "a.seq,CASE WHEN a.action='PROMOTION_EVALUATED' AND a.actor='SYSTEM' "
            "AND a.component='PromotionDesk' THEN 1 ELSE 0 END,"
            "CASE WHEN typeof(a.payload_hash)='text' "
            "AND length(CAST(a.payload_hash AS BLOB))=? THEN a.payload_hash END,"
            "CASE WHEN typeof(r.result_json)='text' AND "
            "length(CAST(r.result_json AS BLOB)) BETWEEN 1 AND ? AND "
            "typeof(a.payload_json)='text' AND length(CAST(a.payload_json AS BLOB)) "
            "BETWEEN 1 AND ? THEN 1 ELSE 0 END FROM promotion_record AS r "
            "LEFT JOIN audit_log AS a ON a.seq=r.audit_seq WHERE r.audit_seq=? LIMIT 2",
            (
                _PROMOTION_RECORD_ID_CHARS,
                MAX_DOCUMENT_BYTES,
                MAX_DOCUMENT_BYTES,
                _SHA256_HEX_CHARS,
                MAX_DOCUMENT_BYTES,
                _EVALUATION_ENVELOPE_BYTES,
                audit_sequence,
            ),
        )
        if not rows:
            return None
        if len(rows) != 1:
            raise AuditIntegrityError("PROMOTION_APPROVAL_ORIGINAL_NOT_UNIQUE")
        (
            operation_id,
            record_id,
            version_id,
            raw_input,
            sequence,
            original_header,
            digest,
            bounded,
        ) = rows[0]
        if (sequence, original_header) != (audit_sequence, 1):
            raise AuditIntegrityError("PROMOTION_APPROVAL_ORIGINAL_HEADER_MISMATCH")
        if bounded != 1 or any(
            type(value) is not str
            for value in (operation_id, record_id, version_id, raw_input, digest)
        ):
            raise AuditIntegrityError("PROMOTION_APPROVAL_ORIGINAL_SIZE_OR_METADATA_REFUSED")
        if digest != payload_sha256:
            return None
        return _text(operation_id), _text(record_id), _text(version_id), _text(raw_input)

    @staticmethod
    def _approval_current(writer: WriterConnection, result: PromotionResult) -> bool:
        state = result.decision.state
        versions = writer.query(
            "SELECT revision,audit_seq FROM promotion_state "
            "WHERE version_id=? ORDER BY revision DESC LIMIT 1",
            (state.version_id,),
        )
        niches = writer.query(
            "SELECT revision,audit_seq FROM promotion_niche "
            "WHERE niche_id=? ORDER BY revision DESC LIMIT 1",
            (state.niche_id,),
        )
        if not versions or not niches:
            return False
        if (versions[0][0], niches[0][0]) != (result.revision, result.niche_revision):
            return False
        if (versions[0][1], niches[0][1]) != (result.audit_sequence, result.audit_sequence):
            raise AuditIntegrityError("PROMOTION_APPROVAL_CURRENT_ORIGINAL_MISMATCH")
        return True

    def approval_assessment_pending(
        self,
        writer: WriterConnection,
        *,
        audit_sequence: int,
        payload_sha256: str,
        deadline_ns: int,
    ) -> PromotionApprovalAssessment | None:
        """Read the exact current original APPROVAL_PENDING HOLD in caller FULL.

        This creates no record, approval, job or transaction. Another committed
        version/niche revision makes the old assessment unavailable. An existing
        caller read lease and its admission check remain installed throughout.
        """
        self._deadline(deadline_ns)
        self._owned(writer)
        if not writer.transaction_active:
            raise PromotionStoreError("PROMOTION_CALLER_FULL_TRANSACTION_REQUIRED")
        if type(audit_sequence) is not int or not 1 <= audit_sequence <= INT64_MAX:
            raise PromotionStoreError("PROMOTION_APPROVAL_ORIGINAL_REFERENCE_REQUIRED")
        if (
            type(payload_sha256) is not str
            or len(payload_sha256) != _SHA256_HEX_CHARS
            or any(character not in "0123456789abcdef" for character in payload_sha256)
        ):
            raise PromotionStoreError("PROMOTION_APPROVAL_ORIGINAL_REFERENCE_REQUIRED")
        with self._read_budget(writer, deadline_ns):
            header = self._approval_record(writer, audit_sequence, payload_sha256)
            self._read_check(writer, deadline_ns)
            if header is None:
                return None
            self._audit(writer, deadline_ns).verify_new()
            operation_id, record_id, version_id, raw_input = header
            context = self._result_context(writer, operation_id, deadline_ns)
            if context is None:
                raise AuditIntegrityError("PROMOTION_APPROVAL_ORIGINAL_RESULT_UNAVAILABLE")
            request, result = context.request, context.result
            if request.canonical_bytes().decode("ascii") != raw_input:
                raise AuditIntegrityError("PROMOTION_APPROVAL_ORIGINAL_INPUT_MISMATCH")
            if not isinstance(result, PromotionResult) or isinstance(
                request, PromotionMonitorInput
            ):
                return None
            record, state = result.decision.record, result.decision.state
            if (
                result.audit_sequence != audit_sequence
                or record.record_id != record_id
                or state.version_id != version_id
                or state.version_id != request.version_id
                or state.niche_id != request.niche_id
            ):
                raise AuditIntegrityError("PROMOTION_APPROVAL_ORIGINAL_IDENTITY_MISMATCH")
            if record.verdict is not DeskVerdict.HOLD or record.reason != "APPROVAL_PENDING":
                return None
            if not self._approval_current(writer, result):
                self._read_check(writer, deadline_ns)
                return None
            snapshot = self._capture_context(
                writer,
                state.version_id,
                state.niche_id,
                deadline_ns,
                known_result=result,
            ).snapshot
            if (
                snapshot.revision != result.revision
                or snapshot.niche_revision != result.niche_revision
                or snapshot.state != state
                or snapshot.niche != result.decision.niche
            ):
                raise AuditIntegrityError("PROMOTION_APPROVAL_CURRENT_STATE_MISMATCH")
            self._read_check(writer, deadline_ns)
            return PromotionApprovalAssessment(
                request, result, snapshot, audit_sequence, payload_sha256
            )

    async def approval_assessment(
        self, *, audit_sequence: int, payload_sha256: str, deadline_ns: int
    ) -> PromotionApprovalAssessment | None:
        """Matching original-owner read for GET; no assessment or audit row is created."""

        def operation(writer: WriterConnection) -> PromotionApprovalAssessment | None:
            self._deadline(deadline_ns)
            self._owned(writer)
            with writer.transaction():
                result = self.approval_assessment_pending(
                    writer,
                    audit_sequence=audit_sequence,
                    payload_sha256=payload_sha256,
                    deadline_ns=deadline_ns,
                )
            self._deadline(deadline_ns)
            return result

        return await self._run(operation)

    def _source_headers(
        self,
        writer: WriterConnection,
        request: StoredPromotionCommand,
        deadline_ns: int,
        interval_source: LearnScheduleRepository | None = None,
    ) -> tuple[_SourceHeader, ...]:
        """Reject oversized selected sources before audit verification can decode them."""
        result: list[_SourceHeader] = []
        for reference in request.sources:
            self._deadline(deadline_ns)
            native_interval = (
                reference.kind is SourceKind.EVAL_INTERVAL and interval_source is not None
            )
            bound = (
                interval_source.max_event_bytes
                if native_interval and interval_source is not None
                else MAX_DOCUMENT_BYTES
            )
            rows = writer.query(
                "SELECT action,actor,ts_utc_ns,CASE WHEN typeof(payload_json)='text' "
                "AND length(CAST(payload_json AS BLOB)) BETWEEN 1 AND ? THEN 1 ELSE 0 END,"
                "payload_hash FROM audit_log WHERE seq=? LIMIT 1",
                (bound, reference.audit_sequence),
            )
            if not rows:
                raise PromotionStoreError("PROMOTION_ORIGINAL_SOURCE_UNAVAILABLE")
            action, actor, recorded_ns, bounded, digest = rows[0]
            if bounded != 1:
                raise PromotionStoreError("PROMOTION_ORIGINAL_SOURCE_SIZE_REFUSED")
            if type(recorded_ns) is not int or recorded_ns > request.recorded_ns:
                raise PromotionStoreError("PROMOTION_SOURCE_NOT_AVAILABLE_AS_OF")
            if native_interval and digest != reference.payload_sha256:
                raise AuditIntegrityError("PROMOTION_ORIGINAL_SOURCE_HASH_MISMATCH")
            result.append(_SourceHeader(_text(action), _text(actor)))
        return tuple(result)

    def _native_interval_pending(
        self,
        writer: WriterConnection,
        request: StoredPromotionCommand,
        source: LearnScheduleRepository | None,
        deadline_ns: int,
    ) -> StoredEvaluationInterval | None:
        if source is None or request.trigger is not EvaluationTrigger.EVAL_INTERVAL:
            return None
        references = tuple(ref for ref in request.sources if ref.kind is SourceKind.EVAL_INTERVAL)
        if len(references) != 1:
            return None
        reference = references[0]
        stored = source.read_at_pending(
            writer, audit_sequence=reference.audit_sequence, deadline_ns=deadline_ns
        )
        if stored is None:
            return None
        if (
            reference.artifact_id != stored.artifact_id
            or reference.payload_sha256 != stored.payload_sha256
            or request.recorded_ns < stored.recorded_utc_ns
            or stored.event.payload.get("member")
            != {"version_id": request.version_id, "niche_id": request.niche_id}
        ):
            raise PromotionStoreError("PROMOTION_ORIGINAL_INTERVAL_BINDING_MISMATCH")
        self._read_check(writer, deadline_ns)
        return stored

    def _sources(
        self,
        writer: WriterConnection,
        request: StoredPromotionCommand,
        deadline_ns: int,
        headers: tuple[_SourceHeader, ...],
        interval_source: LearnScheduleRepository | None = None,
    ) -> tuple[SourceDocument, ...]:
        audit = self._audit(writer, deadline_ns)
        result: list[SourceDocument] = []
        for reference, header in zip(request.sources, headers, strict=True):
            self._deadline(deadline_ns)
            if reference.kind is SourceKind.EVAL_INTERVAL and interval_source is not None:
                # Original header/hash/time/chain were checked. The actual native
                # owner decodes this body within its own declared allocation.
                continue
            payload = audit.payload(reference.audit_sequence)
            self._deadline(deadline_ns)
            if canonical_sha256(payload) != reference.payload_sha256:
                raise AuditIntegrityError("PROMOTION_ORIGINAL_SOURCE_HASH_MISMATCH")
            result.append(
                SourceDocument(
                    reference=reference,
                    action=header.action,
                    actor=header.actor,
                    payload_json=canonical_bytes(payload).decode("ascii"),
                )
            )
        return tuple(result)

    def _current_context(
        self, writer: WriterConnection, context: CoreEvaluationContext, deadline_ns: int
    ) -> None:
        """Bind current receipts to original Core sources, independently of historical as-of."""
        if context.deadline_ns != deadline_ns:
            raise PromotionStoreError("PROMOTION_CONTEXT_DEADLINE_MISMATCH")
        audit = self._audit(writer, deadline_ns)
        for current in context.current_owners:
            self._deadline(deadline_ns)
            if not isinstance(current.source, CoreAuditOwnerSource):
                continue
            reference = current.source.reference
            rows = writer.query(
                "SELECT CASE WHEN typeof(payload_json)='text' AND "
                "length(CAST(payload_json AS BLOB)) BETWEEN 1 AND ? THEN 1 ELSE 0 END "
                "FROM audit_log WHERE seq=? LIMIT 1",
                (MAX_DOCUMENT_BYTES, reference.audit_sequence),
            )
            if rows != [(1,)]:
                raise PromotionStoreError("PROMOTION_CURRENT_OWNER_ORIGINAL_SOURCE_UNAVAILABLE")
        audit.verify_new()
        for current in context.current_owners:
            self._deadline(deadline_ns)
            if not isinstance(current.source, CoreAuditOwnerSource):
                continue
            reference = current.source.reference
            original = audit.payload(reference.audit_sequence)
            if canonical_sha256(original) != reference.payload_sha256:
                raise AuditIntegrityError("PROMOTION_CURRENT_OWNER_ORIGINAL_HASH_MISMATCH")
        self._deadline(deadline_ns)

    def _monitor_context(
        self, writer: WriterConnection, record: PromotionEvaluation, deadline_ns: int
    ) -> None:
        metadata = record.monitor
        if metadata is None:
            raise PromotionStoreError("PROMOTION_MONITOR_METADATA_REQUIRED")
        with self._read_budget(writer, deadline_ns):
            references: list[tuple[int, str, str | None]] = []
            if metadata.policy_packet is not None:
                references.extend(
                    (source.audit_sequence, source.source_sha256, source.audit_record_hash)
                    for source in metadata.policy_packet.sources
                )
            if isinstance(metadata.source, CoreAuditOwnerSource):
                reference = metadata.source.reference
                references.append((reference.audit_sequence, reference.payload_sha256, None))
            for sequence, digest, row_hash in references:
                self._read_check(writer, deadline_ns)
                rows = writer.query(
                    "SELECT payload_hash,row_hash,CASE WHEN typeof(payload_json)='text' AND "
                    "length(CAST(payload_json AS BLOB)) BETWEEN 1 AND ? THEN 1 ELSE 0 END "
                    "FROM audit_log WHERE seq=? AND database_name='core.db' LIMIT 1",
                    (MAX_DOCUMENT_BYTES, sequence),
                )
                if (
                    len(rows) != 1
                    or rows[0][0] != digest
                    or rows[0][2] != 1
                    or (row_hash is not None and rows[0][1] != row_hash)
                ):
                    raise AuditIntegrityError("PROMOTION_MONITOR_ORIGINAL_SOURCE_MISMATCH")
            self._audit(writer, deadline_ns).verify_new()
            self._read_check(writer, deadline_ns)

    @staticmethod
    def _same(snapshot: PromotionSnapshot, *, revision: int, niche_revision: int) -> None:
        if type(revision) is not int or type(niche_revision) is not int:
            raise PromotionStoreError("PROMOTION_EXPECTED_REVISION_REQUIRED")
        if (snapshot.revision, snapshot.niche_revision) != (revision, niche_revision):
            raise PromotionConflictError("PROMOTION_VERSION_OR_NICHE_CHANGED")

    @staticmethod
    def _monitor_decision(
        request: StoredPromotionCommand, snapshot: PromotionSnapshot, decision: PromotionDecision
    ) -> None:
        record, state = decision.record, decision.state
        if isinstance(request, PromotionMonitorInput):
            if snapshot.state is None or snapshot.niche is None:
                raise PromotionStoreError("PROMOTION_MONITOR_ORIGINAL_STATE_REQUIRED")
            unchanged = state.model_copy(
                update={
                    "monitor_registration": snapshot.state.monitor_registration,
                    "pending_effects": snapshot.state.pending_effects,
                }
            )
            if (
                unchanged != snapshot.state
                or decision.niche != snapshot.niche
                or record.verdict is not DeskVerdict.HOLD
                or record.monitor is None
                or record.monitor.operation != request.operation
                or record.requested_stage is not state.stage
                or isinstance(decision, PromotionBundleDecision)
                or state.pending_effects[: len(snapshot.state.pending_effects)]
                != snapshot.state.pending_effects
                or (
                    request.operation != "OBSERVE"
                    and state.pending_effects != snapshot.state.pending_effects
                )
                or (
                    request.operation != "REGISTER"
                    and state.monitor_registration != snapshot.state.monitor_registration
                )
            ):
                raise PromotionStoreError("PROMOTION_MONITOR_ONLY_NATIVE_METADATA_ALLOWED")
        elif (
            record.monitor is not None
            or (
                snapshot.state is not None
                and (snapshot.state.monitor_registration, snapshot.state.pending_effects)
                != (state.monitor_registration, state.pending_effects)
            )
            or (
                snapshot.state is None
                and (state.monitor_registration is not None or state.pending_effects)
            )
        ):
            raise PromotionStoreError("PROMOTION_MONITOR_PENDING_MUST_BE_PRESERVED")

    @staticmethod
    def _decision(
        request: StoredPromotionCommand, snapshot: PromotionSnapshot, decision: PromotionDecision
    ) -> None:
        record, state = decision.record, decision.state
        PromotionRepository._monitor_decision(request, snapshot, decision)
        if (
            state.version_id != request.version_id
            or state.niche_id != request.niche_id
            or record.policy_ref != request.policy_ref
            or record.trigger is not request.trigger
            or record.evidence_snapshot_id != request.evidence_snapshot_id
            or (
                snapshot.state is not None
                and canonical_stage(record.from_stage) is not canonical_stage(snapshot.state.stage)
            )
        ):
            raise PromotionStoreError("PROMOTION_DECISION_INPUT_MISMATCH")
        if record.verdict in (DeskVerdict.HOLD, DeskVerdict.REJECT) and (
            snapshot.state is not None
            and canonical_stage(state.stage) is not canonical_stage(snapshot.state.stage)
        ):
            raise PromotionStoreError("PROMOTION_HELD_STAGE_CHANGED")
        if record.policy_ref != state.policy_ref and (
            snapshot.state is None
            or state
            not in (
                snapshot.state,
                snapshot.state.model_copy(update={"persistence_count": 0}),
            )
            or decision.niche != snapshot.niche
        ):
            raise PromotionStoreError("PROMOTION_UNAPPLIED_POLICY_CHANGED_STATE")
        if isinstance(request, ObserveStartInput):
            if isinstance(decision, PromotionBundleDecision):
                raise PromotionStoreError("PROMOTION_BOOTSTRAP_HAS_NO_PARTICIPANT_EFFECT")
            if record.requested_stage is not Stage.OBSERVE:
                raise PromotionStoreError("PROMOTION_BOOTSTRAP_TARGET_REFUSED")
            if record.verdict is DeskVerdict.PROMOTE and (
                canonical_stage(record.from_stage) is not Stage.LAB
                or state.stage is not Stage.OBSERVE
            ):
                raise PromotionStoreError("PROMOTION_BOOTSTRAP_ROUTE_REFUSED")
        elif canonical_stage(record.from_stage) is Stage.LAB and state.stage is Stage.PAPER:
            raise PromotionStoreError("PROMOTION_OBSERVE_STAGE_REQUIRED")
        if isinstance(decision, PromotionBundleDecision):
            PromotionRepository._participant_decisions(snapshot, decision)

    @staticmethod
    def _held_allocation_refusal(before: PromotionState, after: PromotionState) -> str | None:
        old_share, new_share = before.allocation_applied, after.allocation_applied
        if old_share is None or new_share is None:
            return (
                None if old_share == new_share else "PROMOTION_HELD_PARTICIPANT_ALLOCATION_UNKNOWN"
            )
        return "PROMOTION_HELD_PARTICIPANT_ALLOCATION_RAISED" if new_share > old_share else None

    @staticmethod
    def _participant_decisions(
        snapshot: PromotionSnapshot, decision: PromotionBundleDecision
    ) -> None:
        actual = {participant.version_id: participant for participant in snapshot.participants}
        for change in decision.participants:
            before = actual.get(change.state.version_id)
            if before is None or before.state is None:
                raise PromotionStoreError("PROMOTION_ORIGINAL_PARTICIPANT_REQUIRED")
            if (before.state.monitor_registration, before.state.pending_effects) != (
                change.state.monitor_registration,
                change.state.pending_effects,
            ):
                raise PromotionStoreError("PROMOTION_MONITOR_PENDING_MUST_BE_PRESERVED")
            if before.revision != change.expected_revision:
                raise PromotionConflictError("PROMOTION_PARTICIPANT_CHANGED")
            old_stage, new_stage = (
                canonical_stage(before.state.stage),
                canonical_stage(change.state.stage),
            )
            if old_stage is Stage.RETIRED:
                if new_stage is not Stage.RETIRED:
                    raise PromotionStoreError("PROMOTION_PARTICIPANT_RETIRED_TERMINAL")
            elif new_stage is not Stage.RETIRED and rung_index(new_stage) > rung_index(old_stage):
                raise PromotionStoreError("PROMOTION_PARTICIPANT_UPWARD_REQUIRES_OWN_GATE")
            if old_stage is not new_stage and change.verdict is not DeskVerdict.DEMOTE:
                raise PromotionStoreError("PROMOTION_PARTICIPANT_DEMOTION_VERDICT_REQUIRED")
            if change.verdict in (DeskVerdict.HOLD, DeskVerdict.REJECT):
                refusal = PromotionRepository._held_allocation_refusal(before.state, change.state)
                if refusal is not None:
                    raise PromotionStoreError(refusal)
            if decision.record.verdict in (
                DeskVerdict.HOLD,
                DeskVerdict.REJECT,
            ) and change.state not in (
                before.state,
                before.state.model_copy(update={"persistence_count": 0}),
            ):
                raise PromotionStoreError("PROMOTION_HELD_PARTICIPANT_CHANGED")

    async def evaluate(
        self,
        request: PromotionInput,
        *,
        operation_id: str,
        expected_revision: int,
        expected_niche_revision: int,
        evaluator: PromotionEvaluator,
        deadline_ns: int,
        interval_source: LearnScheduleRepository | None = None,
    ) -> StoredPromotionResult:
        if type(request) is not PromotionInput or not callable(evaluator):
            raise PromotionStoreError("PROMOTION_TYPED_LOCAL_EVALUATOR_REQUIRED")
        if inspect.iscoroutinefunction(evaluator):
            raise PromotionStoreError("PROMOTION_EVALUATOR_MUST_BE_SYNCHRONOUS")

        def dispatch(
            writer: WriterConnection,
            snapshot: PromotionSnapshot,
            command: StoredPromotionCommand,
            sources: tuple[SourceDocument, ...],
        ) -> PromotionDecision | PromotionBundleDecision | PromotionUnavailable:
            if type(command) is not PromotionInput:
                raise PromotionStoreError("PROMOTION_GATE_COMMAND_REQUIRED")
            return evaluator(writer, snapshot, command, sources)

        return await self._evaluate_command(
            request,
            operation_id=operation_id,
            expected_revision=expected_revision,
            expected_niche_revision=expected_niche_revision,
            evaluator=dispatch,
            deadline_ns=deadline_ns,
            interval_source=interval_source,
        )

    async def start_observe(
        self,
        request: ObserveStartInput,
        *,
        operation_id: str,
        expected_revision: int,
        expected_niche_revision: int,
        evaluator: ObserveStartEvaluator,
        deadline_ns: int,
    ) -> ObserveStartResult | UninitializedPromotionResult | CoreUninitializedPromotionResult:
        """Persist a real LAB-to-OBSERVE assignment or an honest unavailable result."""
        if type(request) is not ObserveStartInput or not callable(evaluator):
            raise PromotionStoreError("PROMOTION_TYPED_OBSERVE_EVALUATOR_REQUIRED")
        if inspect.iscoroutinefunction(evaluator):
            raise PromotionStoreError("PROMOTION_EVALUATOR_MUST_BE_SYNCHRONOUS")

        def dispatch(
            writer: WriterConnection,
            snapshot: PromotionSnapshot,
            command: StoredPromotionCommand,
            sources: tuple[SourceDocument, ...],
        ) -> PromotionDecision | PromotionUnavailable:
            if type(command) is not ObserveStartInput:
                raise PromotionStoreError("PROMOTION_OBSERVE_COMMAND_REQUIRED")
            return evaluator(writer, snapshot, command, sources)

        result = await self._evaluate_command(
            request,
            operation_id=operation_id,
            expected_revision=expected_revision,
            expected_niche_revision=expected_niche_revision,
            evaluator=dispatch,
            deadline_ns=deadline_ns,
        )
        if not isinstance(
            result,
            ObserveStartResult | UninitializedPromotionResult | CoreUninitializedPromotionResult,
        ):
            raise AuditIntegrityError("PROMOTION_OBSERVE_OPERATION_KIND_MISMATCH")
        return result

    async def monitor(
        self,
        request: PromotionMonitorInput,
        *,
        operation_id: str,
        expected_revision: int,
        expected_niche_revision: int,
        evaluator: MonitorEvaluator,
        deadline_ns: int,
    ) -> StoredPromotionResult:
        """Persist native monitor metadata; no caller packet or financial effect is accepted."""
        self._monitor_evaluator(request, evaluator)

        def dispatch(
            writer: WriterConnection,
            snapshot: PromotionSnapshot,
            command: StoredPromotionCommand,
            _sources: tuple[SourceDocument, ...],
        ) -> PromotionDecision | PromotionUnavailable:
            if not isinstance(command, PromotionMonitorInput):
                raise PromotionStoreError("PROMOTION_MONITOR_COMMAND_REQUIRED")
            return evaluator(writer, snapshot, command)

        return await self._evaluate_command(
            request,
            operation_id=operation_id,
            expected_revision=expected_revision,
            expected_niche_revision=expected_niche_revision,
            evaluator=dispatch,
            deadline_ns=deadline_ns,
        )

    @staticmethod
    def _monitor_evaluator(request: PromotionMonitorInput, evaluator: MonitorEvaluator) -> None:
        if type(request) is not PromotionMonitorInput or not callable(evaluator):
            raise PromotionStoreError("PROMOTION_TYPED_MONITOR_EVALUATOR_REQUIRED")
        if inspect.iscoroutinefunction(evaluator):
            raise PromotionStoreError("PROMOTION_EVALUATOR_MUST_BE_SYNCHRONOUS")

    def monitor_pending(
        self,
        writer: WriterConnection,
        request: PromotionMonitorInput,
        *,
        operation_id: str,
        expected_revision: int,
        expected_niche_revision: int,
        evaluator: MonitorEvaluator,
        deadline_ns: int,
    ) -> StoredPromotionResult:
        """Same native monitor command inside caller FULL; opens no job or transaction."""
        self._monitor_evaluator(request, evaluator)
        request.canonical_bytes()
        request_hash = canonical_sha256(
            {
                "input": request.model_dump(mode="python"),
                "expected_revision": expected_revision,
                "expected_niche_revision": expected_niche_revision,
            }
        )

        def dispatch(
            admitted: WriterConnection,
            snapshot: PromotionSnapshot,
            command: StoredPromotionCommand,
            _sources: tuple[SourceDocument, ...],
        ) -> PromotionDecision | PromotionUnavailable:
            if not isinstance(command, PromotionMonitorInput):
                raise PromotionStoreError("PROMOTION_MONITOR_COMMAND_REQUIRED")
            return evaluator(admitted, snapshot, command)

        return self._evaluate_pending(
            writer,
            request,
            operation_id=operation_id,
            expected_revision=expected_revision,
            expected_niche_revision=expected_niche_revision,
            evaluator=dispatch,
            request_hash=request_hash,
            deadline_ns=deadline_ns,
        )

    async def _evaluate_command(
        self,
        request: StoredPromotionCommand,
        *,
        operation_id: str,
        expected_revision: int,
        expected_niche_revision: int,
        evaluator: _CommandEvaluator,
        deadline_ns: int,
        interval_source: LearnScheduleRepository | None = None,
    ) -> StoredPromotionResult:
        request.canonical_bytes()
        request_hash = canonical_sha256(
            {
                "input": request.model_dump(mode="python"),
                "expected_revision": expected_revision,
                "expected_niche_revision": expected_niche_revision,
            }
        )

        def operation(writer: WriterConnection) -> StoredPromotionResult:
            self._deadline(deadline_ns)
            self._owned(writer)
            with writer.transaction():
                return self._evaluate_pending(
                    writer,
                    request,
                    operation_id=operation_id,
                    expected_revision=expected_revision,
                    expected_niche_revision=expected_niche_revision,
                    evaluator=evaluator,
                    request_hash=request_hash,
                    deadline_ns=deadline_ns,
                    interval_source=interval_source,
                )

        return await self._run(operation)

    def _replayed_result(
        self, writer: WriterConnection, operation_id: str, request_hash: str, deadline_ns: int
    ) -> StoredPromotionResult | None:
        rows = writer.query(
            "SELECT request_sha256 FROM promotion_record WHERE operation_id=? LIMIT 1",
            (operation_id,),
        )
        if not rows:
            return None
        # Recover saved FULL output before current availability or allocations.
        self._audit(writer, deadline_ns).verify_new()
        prior = self._result(writer, operation_id, deadline_ns)
        if prior is None:
            raise AuditIntegrityError("PROMOTION_OPERATION_RESULT_MISSING")
        if rows != [(request_hash,)]:
            raise PromotionConflictError("PROMOTION_OPERATION_INPUT_CHANGED")
        self._deadline(deadline_ns)
        return prior

    def _evaluate_pending(  # noqa: PLR0913 -- The original command/CAS/evaluator with its explicit caller FULL.
        self,
        writer: WriterConnection,
        request: StoredPromotionCommand,
        *,
        operation_id: str,
        expected_revision: int,
        expected_niche_revision: int,
        evaluator: _CommandEvaluator,
        request_hash: str,
        deadline_ns: int,
        interval_source: LearnScheduleRepository | None = None,
    ) -> StoredPromotionResult:
        self._deadline(deadline_ns)
        self._owned(writer)
        if not writer.transaction_active:
            raise PromotionStoreError("PROMOTION_CALLER_FULL_TRANSACTION_REQUIRED")
        audit = self._audit(writer, deadline_ns)
        prior = self._replayed_result(writer, operation_id, request_hash, deadline_ns)
        if prior is not None:
            return prior
        if interval_source is not None and (
            not isinstance(interval_source, LearnScheduleRepository)
            or interval_source.owner is not self.owner
            or interval_source.clock is not self.clock
            or request.trigger is not EvaluationTrigger.EVAL_INTERVAL
        ):
            raise PromotionStoreError("PROMOTION_ORIGINAL_INTERVAL_READER_REQUIRED")
        headers = self._source_headers(writer, request, deadline_ns, interval_source)
        audit.verify_new()
        native_interval = self._native_interval_pending(
            writer, request, interval_source, deadline_ns
        )
        # Native monitor requests retain their actual original UTC across wall-clock
        # backsteps; fresh policy/source joins still use the unchanged monotonic deadline.
        if (
            not isinstance(request, PromotionMonitorInput)
            and native_interval is None
            and request.recorded_ns > self.clock.now_utc_ns()
        ):
            raise PromotionStoreError("PROMOTION_INPUT_IN_FUTURE")
        snapshot = self._capture_context(
            writer,
            request.version_id,
            request.niche_id,
            deadline_ns,
            requested_participants=request.candidate_ids,
        ).snapshot
        self._same(snapshot, revision=expected_revision, niche_revision=expected_niche_revision)
        sources = self._sources(writer, request, deadline_ns, headers, interval_source)
        evaluated_utc_ns = self.clock.now_utc_ns()
        decision = evaluator(writer, snapshot, request, sources)
        if isinstance(decision, PromotionUnavailable):
            if isinstance(decision, CorePromotionUnavailable):
                self._current_context(writer, decision.context, deadline_ns)
            unavailable = self._uninitialized_result(
                request,
                snapshot,
                decision,
                operation_id,
                audit.head().sequence + 1,
                deadline_ns,
            )
            self._persist_unavailable(writer, request, request_hash, unavailable)
            self._deadline(deadline_ns)
            return unavailable
        if type(decision) not in (
            PromotionDecision,
            PromotionBundleDecision,
        ):
            raise PromotionStoreError("PROMOTION_TYPED_DECISION_REQUIRED")
        self._decision(request, snapshot, decision)
        if isinstance(decision.record, CorePromotionEvaluation):
            self._current_context(writer, decision.record.context, deadline_ns)
        if isinstance(request, PromotionMonitorInput):
            self._monitor_context(writer, decision.record, deadline_ns)
        observed = self.clock.now_utc_ns()
        if (
            isinstance(request, ObserveStartInput)
            and decision.record.verdict is DeskVerdict.PROMOTE
            and decision.state.stage_entered_ns < evaluated_utc_ns
        ):
            raise PromotionStoreError("PROMOTION_OBSERVE_ENTRY_CUT_MUST_BE_ACTUAL")
        affected_states = (decision.state,) + (
            tuple(change.state for change in decision.participants)
            if isinstance(decision, PromotionBundleDecision)
            else ()
        )
        # Monitor metadata carries the exact historical state unchanged; UTC
        # backsteps cannot turn its already-recorded stage cut into a new future write.
        if (
            not isinstance(request, PromotionMonitorInput)
            and native_interval is None
            and any(
                timestamp is not None and timestamp > observed
                for affected in affected_states
                for timestamp in (
                    affected.stage_entered_ns,
                    affected.previous_counted_ns,
                    affected.last_demotion_ns,
                )
            )
        ):
            raise PromotionStoreError("PROMOTION_STATE_IN_FUTURE")
        initialized_result_class: type[PromotionResult] = (
            PromotionBundleResult
            if isinstance(decision, PromotionBundleDecision)
            else (
                ObserveStartResult
                if isinstance(request, ObserveStartInput)
                else PromotionMonitorResult
                if isinstance(request, PromotionMonitorInput)
                else PromotionResult
            )
        )
        result = initialized_result_class(
            operation_id=operation_id,
            input_id=request.input_id,
            revision=snapshot.revision + 1,
            niche_revision=snapshot.niche_revision + 1,
            decision=decision,
            audit_sequence=audit.head().sequence + 1,
        )
        self._persist(writer, request, request_hash, result, snapshot)
        self._deadline(deadline_ns)
        return result

    def _uninitialized_result(
        self,
        request: StoredPromotionCommand,
        snapshot: PromotionSnapshot,
        decision: PromotionUnavailable,
        operation_id: str,
        audit_sequence: int,
        deadline_ns: int,
    ) -> (
        UninitializedPromotionResult
        | PromotionMonitorUninitializedResult
        | CoreUninitializedPromotionResult
    ):
        if snapshot.state is not None:
            raise PromotionStoreError("PROMOTION_EXISTING_STATE_REQUIRES_HELD_DECISION")
        if type(decision) not in (PromotionUnavailable, CorePromotionUnavailable):
            raise PromotionStoreError("PROMOTION_TYPED_UNAVAILABLE_REQUIRED")
        result_class = (
            PromotionMonitorUninitializedResult
            if isinstance(request, PromotionMonitorInput)
            else UninitializedPromotionResult
        )
        result = result_class(
            operation_id=operation_id,
            input_id=request.input_id,
            version_id=request.version_id,
            niche_id=request.niche_id,
            niche_revision=snapshot.niche_revision,
            reason=decision.reason,
            missing_owners=decision.missing_owners,
            observed_utc_ns=self.clock.now_utc_ns(),
            audit_sequence=audit_sequence,
        )
        if isinstance(decision, CorePromotionUnavailable):
            if decision.context.deadline_ns != deadline_ns:
                raise PromotionStoreError("PROMOTION_CONTEXT_DEADLINE_MISMATCH")
            return CoreUninitializedPromotionResult.model_validate(
                {
                    **result.model_dump(mode="python"),
                    "kind": "CORE_UNINITIALIZED_HOLD_V2",
                    "context": decision.context,
                }
            )
        return result

    def _persist_unavailable(
        self,
        writer: WriterConnection,
        request: StoredPromotionCommand,
        request_hash: str,
        result: PromotionUninitializedResult,
    ) -> None:
        audit = AuditLog(writer, self.clock).append_pending(
            "PROMOTION_EVALUATED",
            {
                "promotion_input": request.model_dump(mode="python"),
                "promotion_result": result.model_dump(mode="python"),
            },
            _AUDIT_CONTEXT,
            input_ref=request.input_id,
            decision=DeskVerdict.HOLD.value,
        )
        if audit.sequence != result.audit_sequence:
            raise AuditIntegrityError("PROMOTION_APPEND_SEQUENCE_CHANGED")
        writer.execute(
            "INSERT INTO promotion_record(operation_id,record_id,version_id,request_sha256,"
            "input_json,result_json,audit_seq) VALUES(?,?,?,?,?,?,?)",
            (
                result.operation_id,
                result.record_id,
                request.version_id,
                request_hash,
                request.canonical_bytes().decode("ascii"),
                result.canonical_bytes().decode("ascii"),
                audit.sequence,
            ),
        )

    @staticmethod
    def _persist_pins(
        writer: WriterConnection, state: PromotionState, verdict: DeskVerdict, audit_sequence: int
    ) -> None:
        for pin in state.pins:
            saved = writer.query(
                "SELECT pin_json FROM demotion_pin WHERE version_id=? AND pin_id=? LIMIT 1",
                (state.version_id, pin.pin_id),
            )
            if not saved:
                if verdict is not DeskVerdict.DEMOTE:
                    raise PromotionStoreError("PROMOTION_NEW_PIN_REQUIRES_DEMOTION")
                writer.execute(
                    "INSERT INTO demotion_pin(version_id,pin_id,pin_json,audit_seq) "
                    "VALUES(?,?,?,?)",
                    (
                        state.version_id,
                        pin.pin_id,
                        pin.canonical_bytes().decode("ascii"),
                        audit_sequence,
                    ),
                )
            elif saved != [(pin.canonical_bytes().decode("ascii"),)]:
                raise AuditIntegrityError("PROMOTION_PIN_ID_COLLISION")

    def _persist_participants(
        self,
        writer: WriterConnection,
        operation_id: str,
        decision: PromotionBundleDecision,
        snapshot: PromotionSnapshot,
        audit_sequence: int,
    ) -> None:
        previous = {participant.version_id: participant for participant in snapshot.participants}
        for change in decision.participants:
            writer.execute(
                "INSERT INTO promotion_state(version_id,revision,state_json,audit_seq) "
                "VALUES(?,?,?,?)",
                (
                    change.state.version_id,
                    change.revision,
                    change.state.canonical_bytes().decode("ascii"),
                    audit_sequence,
                ),
            )
            self._persist_pins(writer, change.state, change.verdict, audit_sequence)
            original = previous[change.state.version_id].state
            if original is None:
                raise PromotionStoreError("PROMOTION_ORIGINAL_PARTICIPANT_REQUIRED")
            writer.execute(
                "INSERT INTO stage_history(operation_id,version_id,from_stage,to_stage,audit_seq) "
                "VALUES(?,?,?,?,?)",
                (
                    operation_id,
                    change.state.version_id,
                    original.stage.value,
                    change.state.stage.value,
                    audit_sequence,
                ),
            )

    def _persist(
        self,
        writer: WriterConnection,
        request: StoredPromotionCommand,
        request_hash: str,
        result: PromotionResult,
        snapshot: PromotionSnapshot,
    ) -> None:
        audit = AuditLog(writer, self.clock).append_pending(
            "PROMOTION_EVALUATED",
            {
                "promotion_input": request.model_dump(mode="python"),
                "promotion_result": result.model_dump(mode="python"),
            },
            _AUDIT_CONTEXT,
            input_ref=request.input_id,
            decision=result.decision.record.verdict.value,
        )
        if audit.sequence != result.audit_sequence:
            raise AuditIntegrityError("PROMOTION_APPEND_SEQUENCE_CHANGED")
        decision = result.decision
        writer.execute(
            "INSERT INTO promotion_state(version_id,revision,state_json,audit_seq) VALUES(?,?,?,?)",
            (
                request.version_id,
                result.revision,
                decision.state.canonical_bytes().decode("ascii"),
                audit.sequence,
            ),
        )
        writer.execute(
            "INSERT INTO promotion_niche(niche_id,revision,niche_json,audit_seq) VALUES(?,?,?,?)",
            (
                request.niche_id,
                result.niche_revision,
                decision.niche.canonical_bytes().decode("ascii"),
                audit.sequence,
            ),
        )
        writer.execute(
            "INSERT INTO promotion_record(operation_id,record_id,version_id,request_sha256,"
            "input_json,result_json,audit_seq) VALUES(?,?,?,?,?,?,?)",
            (
                result.operation_id,
                decision.record.record_id,
                request.version_id,
                request_hash,
                request.canonical_bytes().decode("ascii"),
                result.canonical_bytes().decode("ascii"),
                audit.sequence,
            ),
        )
        existing = writer.query(
            "SELECT snapshot_json FROM evidence_snapshot WHERE snapshot_id=? LIMIT 1",
            (request.evidence_snapshot_id,),
        )
        if not existing:
            writer.execute(
                "INSERT INTO evidence_snapshot(snapshot_id,version_id,snapshot_json,audit_seq) "
                "VALUES(?,?,?,?)",
                (
                    request.evidence_snapshot_id,
                    request.version_id,
                    request.canonical_bytes().decode("ascii"),
                    audit.sequence,
                ),
            )
        elif existing != [(request.canonical_bytes().decode("ascii"),)]:
            raise AuditIntegrityError("PROMOTION_EVIDENCE_ID_COLLISION")
        self._persist_pins(writer, decision.state, decision.record.verdict, audit.sequence)
        if isinstance(decision, PromotionBundleDecision):
            self._persist_participants(
                writer, result.operation_id, decision, snapshot, audit.sequence
            )
        changed = (
            isinstance(decision, PromotionBundleDecision)
            or snapshot.state is None
            or canonical_stage(snapshot.state.stage) is not (canonical_stage(decision.state.stage))
        )
        if changed:
            writer.execute(
                "INSERT INTO stage_history(operation_id,version_id,from_stage,to_stage,audit_seq) "
                "VALUES(?,?,?,?,?)",
                (
                    result.operation_id,
                    request.version_id,
                    decision.record.from_stage.value,
                    decision.state.stage.value,
                    audit.sequence,
                ),
            )
        if decision.record.verdict in (DeskVerdict.PROMOTE, DeskVerdict.DEMOTE):
            event = EventKind.STRATEGY_PROMOTION
            fields = sanitize_fields(
                {
                    "event_id": decision.record.record_id,
                    "strategy_id": request.version_id.partition("@")[0],
                    "status": decision.state.stage.value,
                    "reason_code": decision.record.reason,
                },
                include_amounts=False,
            )
            payload = {
                "kind": event.value,
                "delivery_key": delivery_key(event, decision.record.record_id),
                "template_id": rule_for(event).template_id,
                "fields": fields,
            }
            notice = AuditLog(writer, self.clock).append_pending(
                "PROMOTION_NOTICE", payload, _AUDIT_CONTEXT, input_ref=result.operation_id
            )
            outbox_pending(
                writer,
                self.clock,
                _AUDIT_CONTEXT,
                event.value,
                payload,
                notice.sequence,
            )
