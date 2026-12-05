"""Durable learning observations and gate custody on the existing Core writer.

Stored JSON is DATA. Gate state has no configuration, trading or actor authority.
All effects use the existing FULL writer and its append-only audit/outbox.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import TYPE_CHECKING

from trader.store.audit_db import AuditContext, AuditIntegrityError, AuditLog, now
from trader.store.migrate import require_full
from trader.store.repos.base import RepositoryConflictError, RepositoryError, outbox_pending
from trader_domain.brain_autopsy import AutopsyExampleRef, AutopsyStorePass1Ref
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.lab_vocab import INT64_MAX
from trader_domain.learn_autopsy import AutopsyJob, AutopsyReview, AutopsyStage, Pass1Input
from trader_domain.learn_observations import (
    PaperObservation,
    PaperObservationPage,
    project_paper_observation,
)
from trader_domain.learn_records import TrainingExample
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_records import GENESIS_HASH

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.store.audit_db import AuditHead
    from trader.store.connection import Row, WriterConnection
    from trader.store.writer_thread import WriterThread

_CONTEXT = AuditContext("SYSTEM", "learn.store")
_MAX_BATCH = 1000
_MAX_REF_LENGTH = 256
_HASH_LENGTH = 64
type GateCapture = tuple[tuple[int, bytes] | None, tuple[int, bytes] | None]


def _text(value: str) -> str:
    if type(value) is not str or not 1 <= len(value) <= _MAX_REF_LENGTH:
        raise RepositoryError("LEARN_ID_REFUSED")
    return value


def _digest(value: str) -> str:
    if (
        type(value) is not str
        or len(value) != _HASH_LENGTH
        or any(c not in "0123456789abcdef" for c in value)
    ):
        raise RepositoryError("LEARN_HASH_REFUSED")
    return value


def _json(raw: bytes) -> str:
    if type(raw) is not bytes:
        raise RepositoryError("LEARN_BYTES_REQUIRED")
    value = loads_strict(raw)
    if canonical_bytes(value) != raw:
        raise RepositoryError("LEARN_CANONICAL_JSON_REQUIRED")
    return raw.decode("ascii")


def _revision(value: int) -> int:
    if type(value) is not int or value < 0:
        raise RepositoryError("LEARN_REVISION_REFUSED")
    return value


def _page_cut(
    book: RiskBook, as_of_ns: int, limit: int, after_id: str, highwater: int | None
) -> None:
    if book is not RiskBook.PAPER or type(as_of_ns) is not int or as_of_ns < 0:
        raise RepositoryError("TRAINING_BOOK_OR_CUT_REFUSED")
    if type(limit) is not int or not 1 <= limit <= _MAX_BATCH or type(after_id) is not str:
        raise RepositoryError("TRAINING_BATCH_REFUSED")
    if highwater is not None and (type(highwater) is not int or highwater < 0):
        raise RepositoryError("TRAINING_AUDIT_HIGHWATER_REFUSED")


@dataclass(frozen=True, slots=True)
class StoredTraining:
    example: TrainingExample
    source_event_id: str
    source_sha256: str
    recorded_ns: int
    closed_utc_ns: int
    exclusions: tuple[str, ...]
    source_json: bytes
    quality_json: bytes
    audit_sequence: int | None = None


@dataclass(frozen=True, slots=True)
class StoredTrainingPage:
    """One raw training-table page; its cursor survives downstream exclusions."""

    rows: tuple[StoredTraining, ...]
    next_cursor: str
    has_more: bool
    scanned_count: int
    as_of_ns: int
    training_audit_highwater: int


@dataclass(frozen=True, slots=True)
class StoredTrainingAuditPage:
    """Raw training membership at one verified Core audit row, not a LAB cohort."""

    rows: tuple[StoredTraining, ...]
    cut: AuditHead
    next_cursor: str
    has_more: bool
    scanned_count: int
    training_audit_highwater: int


class LearnTrainingRepository:
    def __init__(self, owner: WriterThread) -> None:
        if owner.schema.database_name != "core.db":
            raise RepositoryError("LEARN_CORE_WRITER_REQUIRED")
        self.owner, self.clock = owner, owner.clock

    def _deadline(self, deadline_ns: int) -> None:
        if type(deadline_ns) is not int or deadline_ns < 0:
            raise RepositoryError("LEARN_ORIGINAL_DEADLINE_REQUIRED")
        if self.clock.monotonic_ns() >= deadline_ns:
            raise TimeoutError("LEARN_ORIGINAL_DEADLINE_EXPIRED")

    def record_training(
        self,
        example: TrainingExample,
        *,
        source_event_id: str,
        source_json: bytes,
        quality_json: bytes,
        exclusions: tuple[str, ...],
        deadline_ns: int,
    ) -> StoredTraining:
        self._deadline(deadline_ns)
        source_event_id = _text(source_event_id)
        source_body, quality_body = _json(source_json), _json(quality_json)
        if tuple(sorted(set(exclusions))) != exclusions:
            raise RepositoryError("LEARN_EXCLUSIONS_MUST_BE_DISTINCT_SORTED")
        for reason in exclusions:
            _text(reason)
        body = example.canonical_bytes().decode("ascii")
        original = loads_strict(source_json)
        if not isinstance(original, dict) or canonical_bytes(
            original.get("training_example")
        ) != body.encode("ascii"):
            raise RepositoryError("TRAINING_ORIGINAL_CONTEXT_MISMATCH")
        proof = loads_strict(quality_json)
        closed = proof.get("closed_utc_ns") if isinstance(proof, dict) else None
        if type(closed) is not int or closed < 0:
            raise RepositoryError("TRAINING_ORIGINAL_UTC_CLOSE_REQUIRED")
        digest = hashlib.sha256(source_json).hexdigest()
        reasons = canonical_bytes(exclusions).decode("ascii")
        identity = example.identity
        if identity.book is not RiskBook.PAPER:
            raise RepositoryError("LEARN_PAPER_ORIGINAL_REQUIRED")

        def write(writer: WriterConnection) -> StoredTraining:
            self._deadline(deadline_ns)
            require_full(writer)
            with writer.transaction():
                AuditLog(writer, self.clock).verify_new()
                prior = writer.query(
                    "SELECT example_id FROM training_example WHERE book=? AND trade_id=?",
                    (identity.book.value, identity.trade_id),
                )
                if prior:
                    saved = self._training(writer, str(prior[0][0]))
                    if (
                        saved is None
                        or saved.example.canonical_bytes().decode("ascii") != body
                        or saved.source_event_id != source_event_id
                        or saved.source_sha256 != digest
                        or saved.exclusions != exclusions
                    ):
                        raise RepositoryConflictError("TRAINING_TRADE_CONTENT_CONFLICT")
                    return saved
                self._deadline(deadline_ns)
                recorded = now(self.clock)
                # PAPER close and Core recording retain their own clock histories.
                # The original saved PAPER cut and Core audit establish causality;
                # numeric UTC ordering between these observations does not.
                payload = {
                    "example": loads_strict(body.encode("ascii")),
                    "source_event_id": source_event_id,
                    "source_sha256": digest,
                    "source": loads_strict(source_json),
                    "paper_quality": loads_strict(quality_json),
                    "recorded_ns": recorded,
                    "closed_utc_ns": closed,
                    "exclusions": exclusions,
                }
                audit = AuditLog(writer, self.clock).append_pending(
                    "TRAINING_RECORDED",
                    payload,
                    AuditContext("SYSTEM", "learn.record", identity.book),
                )
                writer.execute(
                    "INSERT INTO training_example(example_id,book,trade_id,example_json,"
                    "source_event_id,source_sha256,source_json,quality_json,exclusions_json,"
                    "recorded_ns,closed_utc_ns,audit_seq) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        example.example_id,
                        identity.book.value,
                        identity.trade_id,
                        body,
                        source_event_id,
                        digest,
                        source_body,
                        quality_body,
                        reasons,
                        recorded,
                        closed,
                        audit.sequence,
                    ),
                )
                outbox_pending(
                    writer,
                    self.clock,
                    AuditContext("SYSTEM", "learn.record", identity.book),
                    "TRAINING_RECORDED",
                    payload,
                    audit.sequence,
                )
                return StoredTraining(
                    example,
                    source_event_id,
                    digest,
                    recorded,
                    closed,
                    exclusions,
                    source_json,
                    quality_json,
                    audit.sequence,
                )

        return self.owner.call(write)

    def _training(
        self,
        writer: WriterConnection,
        example_id: str,
        *,
        abort_check: Callable[[], None] | None = None,
    ) -> StoredTraining | None:
        check = writer.check_read_budget if abort_check is None else abort_check
        check()
        rows = writer.query(
            "SELECT example_json,source_event_id,source_sha256,source_json,quality_json,"
            "exclusions_json,recorded_ns,closed_utc_ns,audit_seq FROM training_example "
            "WHERE example_id=?",
            (example_id,),
        )
        if not rows:
            return None
        body, event_id, digest, source, quality, reasons, recorded, closed, sequence = rows[0]
        if not (
            type(body) is str
            and type(event_id) is str
            and type(digest) is str
            and type(source) is str
            and type(quality) is str
            and type(reasons) is str
        ):
            raise AuditIntegrityError("TRAINING_ROW_INVALID")
        if type(recorded) is not int or type(closed) is not int or type(sequence) is not int:
            raise AuditIntegrityError("TRAINING_ROW_INVALID")
        example = TrainingExample.from_bytes(body.encode("ascii"))
        check()
        exclusions = loads_strict(reasons.encode("ascii"))
        if not isinstance(exclusions, list) or any(type(v) is not str for v in exclusions):
            raise AuditIntegrityError("TRAINING_EXCLUSIONS_INVALID")
        audit = AuditLog(writer, self.clock, abort_check=check).payload(sequence)
        expected = {
            "example": loads_strict(body.encode("ascii")),
            "source_event_id": event_id,
            "source_sha256": digest,
            "source": loads_strict(source.encode("ascii")),
            "paper_quality": loads_strict(quality.encode("ascii")),
            "recorded_ns": recorded,
            "closed_utc_ns": closed,
            "exclusions": exclusions,
        }
        if (
            canonical_bytes(audit) != canonical_bytes(expected)
            or hashlib.sha256(source.encode("ascii")).hexdigest() != digest
        ):
            raise AuditIntegrityError("TRAINING_ORIGINAL_AUDIT_MISMATCH")
        check()
        return StoredTraining(
            example,
            event_id,
            digest,
            recorded,
            closed,
            tuple(exclusions),
            source.encode("ascii"),
            quality.encode("ascii"),
            sequence,
        )

    def get_training(self, example_id: str) -> StoredTraining | None:
        _text(example_id)

        def read(writer: WriterConnection) -> StoredTraining | None:
            AuditLog(writer, self.clock).verify_new()
            return self._training(writer, example_id)

        return self.owner.call(read)

    def training_as_of(
        self,
        *,
        book: RiskBook,
        as_of_ns: int,
        after_id: str = "",
        limit: int = 100,
    ) -> tuple[StoredTraining, ...]:
        if book is not RiskBook.PAPER or type(as_of_ns) is not int or as_of_ns < 0:
            raise RepositoryError("TRAINING_BOOK_OR_CUT_REFUSED")
        if type(limit) is not int or not 1 <= limit <= _MAX_BATCH or type(after_id) is not str:
            raise RepositoryError("TRAINING_BATCH_REFUSED")

        def read(writer: WriterConnection) -> tuple[StoredTraining, ...]:
            AuditLog(writer, self.clock).verify_new()
            rows = writer.query(
                "SELECT example_id FROM training_example WHERE book=? AND recorded_ns<=?"
                " AND example_id>? AND exclusions_json='[]' ORDER BY example_id LIMIT ?",
                (book.value, as_of_ns, after_id, limit),
            )
            result = []
            for row in rows:
                value = self._training(writer, str(row[0]))
                if (
                    value is None
                    or value.exclusions
                    or value.example.outcome.excluded_from_learning
                ):
                    raise AuditIntegrityError("TRAINING_ELIGIBILITY_MISMATCH")
                if value.closed_utc_ns <= as_of_ns:
                    result.append(value)
            return tuple(result)

        return self.owner.call(read)

    def training_page_as_of(
        self,
        *,
        book: RiskBook,
        as_of_ns: int,
        deadline_ns: int,
        after_id: str = "",
        limit: int = 100,
        training_audit_highwater: int | None = None,
    ) -> StoredTrainingPage:
        """Read original rows before filtering, at one training-table audit highwater.

        ``has_more`` describes this bounded raw query, never full market history or
        current PAPER quality. Reuse the original deadline, as-of and highwater on resume.
        """
        _page_cut(book, as_of_ns, limit, after_id, training_audit_highwater)
        self._deadline(deadline_ns)

        def bounded(writer: WriterConnection) -> StoredTrainingPage:
            if writer.transaction_active:
                raise RepositoryError("TRAINING_COMMITTED_PAGE_REQUIRED")

            def check() -> None:
                self._deadline(deadline_ns)

            with writer.read_budget(check):
                return read(writer, check)

        def read(writer: WriterConnection, check: Callable[[], None]) -> StoredTrainingPage:
            AuditLog(writer, self.clock, abort_check=check).verify_new()
            highwater = training_audit_highwater
            if highwater is None:
                observed = writer.query(
                    "SELECT COALESCE(MAX(audit_seq),0) FROM training_example "
                    "WHERE book=? AND recorded_ns<=?",
                    (book.value, as_of_ns),
                )[0][0]
                if type(observed) is not int:
                    raise AuditIntegrityError("TRAINING_AUDIT_HIGHWATER_INVALID")
                highwater = observed
            rows = writer.query(
                "SELECT example_id FROM training_example WHERE book=? AND recorded_ns<=? "
                "AND audit_seq<=? AND example_id>? ORDER BY example_id LIMIT ?",
                (book.value, as_of_ns, highwater, after_id, limit + 1),
            )
            selected = rows[:limit]
            result: list[StoredTraining] = []
            for (example_id,) in selected:
                check()
                if type(example_id) is not str:
                    raise AuditIntegrityError("TRAINING_ROW_INVALID")
                value = self._training(writer, example_id, abort_check=check)
                if value is None:
                    raise AuditIntegrityError("TRAINING_ORIGINAL_ROW_MISSING")
                result.append(value)
            return StoredTrainingPage(
                rows=tuple(result),
                next_cursor=after_id if not selected else str(selected[-1][0]),
                has_more=len(rows) > limit,
                scanned_count=len(selected),
                as_of_ns=as_of_ns,
                training_audit_highwater=highwater,
            )

        return self.owner.call(bounded)

    def paper_observations_page_as_of(
        self,
        *,
        book: RiskBook,
        as_of_ns: int,
        deadline_ns: int,
        after_id: str = "",
        limit: int = 100,
        training_audit_highwater: int | None = None,
    ) -> PaperObservationPage:
        """Stored snapshot projection only; current PAPER quality needs its original reader."""
        page = self.training_page_as_of(
            book=book,
            as_of_ns=as_of_ns,
            deadline_ns=deadline_ns,
            after_id=after_id,
            limit=limit,
            training_audit_highwater=training_audit_highwater,
        )
        observations = []
        for row in page.rows:
            self._deadline(deadline_ns)
            value = project_paper_observation(
                row.example,
                source_event_id=row.source_event_id,
                source_sha256=row.source_sha256,
                recorded_ns=row.recorded_ns,
                closed_utc_ns=row.closed_utc_ns,
                quality_json=row.quality_json,
                exclusions=row.exclusions,
                as_of_ns=as_of_ns,
            )
            if value is not None:
                observations.append(value)
        self._deadline(deadline_ns)
        return PaperObservationPage(
            observations=tuple(observations),
            next_cursor=page.next_cursor,
            has_more=page.has_more,
            scanned_count=page.scanned_count,
            as_of_ns=page.as_of_ns,
            training_audit_highwater=page.training_audit_highwater,
        )

    def memory_sources_pending(
        self, writer: WriterConnection, snapshot_json: bytes, *, deadline_ns: int
    ) -> None:
        """Bind memory sources in the caller's original Core FULL and read lease.

        This checks immutable Core originals. Current PAPER quality remains an
        independent physical read by the producer and again before prompt use.
        No transaction, job, clock horizon or source publication is created here.
        """
        self._deadline(deadline_ns)
        if not self.owner.audit_connection_is_owned(writer) or not writer.transaction_active:
            raise RepositoryError("MEMORY_ORIGINAL_CORE_TRANSACTION_REQUIRED")
        if writer._active_read_budget() is None:  # noqa: SLF001 -- Store-owned pending read preserves its caller's physical lease.
            raise RepositoryError("MEMORY_ORIGINAL_READ_BUDGET_REQUIRED")
        with writer.narrow_read_budget(lambda: self._deadline(deadline_ns)):
            writer.check_read_budget()
            document = loads_strict(snapshot_json)
            if not isinstance(document, dict):
                raise RepositoryError("MEMORY_SNAPSHOT_DOCUMENT_REQUIRED")
            sources, cut = document.get("sources"), document.get("cut")
            if not isinstance(sources, list) or not isinstance(cut, dict):
                raise RepositoryError("MEMORY_SOURCE_CUT_REQUIRED")
            as_of, highwater = cut.get("as_of_ns"), cut.get("training_audit_highwater")
            if type(as_of) is not int or type(highwater) is not int or min(as_of, highwater) < 0:
                raise RepositoryError("MEMORY_SOURCE_CUT_REFUSED")
            seen: set[str] = set()
            for item in sources:
                self._deadline(deadline_ns)
                writer.check_read_budget()
                if not isinstance(item, dict):
                    raise RepositoryError("MEMORY_ORIGINAL_SOURCE_REQUIRED")
                reference = AutopsyExampleRef.from_bytes(canonical_bytes(item.get("example_ref")))
                if reference.example_id in seen:
                    raise RepositoryError("MEMORY_SOURCE_DUPLICATE")
                seen.add(reference.example_id)
                original = self._training(writer, reference.example_id)
                if original is None or reference != AutopsyExampleRef.of(original.example):
                    raise RepositoryError("MEMORY_ORIGINAL_EXAMPLE_CHANGED")
                projected = project_paper_observation(
                    original.example,
                    source_event_id=original.source_event_id,
                    source_sha256=original.source_sha256,
                    recorded_ns=original.recorded_ns,
                    closed_utc_ns=original.closed_utc_ns,
                    quality_json=original.quality_json,
                    exclusions=original.exclusions,
                    as_of_ns=as_of,
                )
                observation = PaperObservation.from_bytes(canonical_bytes(item.get("observation")))
                if projected is None or observation != projected:
                    raise RepositoryError("MEMORY_ORIGINAL_OBSERVATION_CHANGED")
                sequence = writer.query(
                    "SELECT audit_seq FROM training_example WHERE example_id=?",
                    (reference.example_id,),
                )[0][0]
                if type(sequence) is not int or sequence > highwater:
                    raise RepositoryError("MEMORY_SOURCE_AFTER_TRAINING_CUT")
                self._memory_autopsy_pending(writer, original, item)
                self._deadline(deadline_ns)
                writer.check_read_budget()

    def _memory_autopsy_pending(
        self, writer: WriterConnection, original: StoredTraining, item: dict[str, object]
    ) -> None:
        example_id = original.example.example_id
        checkpoint = self._autopsy_capture(writer, example_id)
        raw = None if checkpoint is None else checkpoint[1]
        digest = None if raw is None else hashlib.sha256(raw).hexdigest()
        if item.get("checkpoint_sha256") != digest:
            raise RepositoryConflictError("MEMORY_AUTOPSY_CHECKPOINT_CHANGED")
        review_hash = item.get("review_sha256")
        if review_hash is not None:
            progress = None if raw is None else loads_strict(raw)
            if not isinstance(progress, dict):
                raise RepositoryError("MEMORY_ORIGINAL_REVIEW_REQUIRED")
            review = AutopsyReview.from_bytes(canonical_bytes(progress.get("record")))
            if review.digest() != review_hash:
                raise RepositoryError("MEMORY_ORIGINAL_REVIEW_CHANGED")
        pass1 = item.get("pass1_ref")
        if pass1 is not None:
            reference = AutopsyStorePass1Ref.from_bytes(canonical_bytes(pass1))
            rows = writer.query(
                "SELECT revision,progress_json,audit_seq FROM learn_autopsy_checkpoint "
                "WHERE example_id=? AND revision=?",
                (example_id, reference.checkpoint_revision),
            )
            actual = (
                None
                if not rows
                else self._autopsy_pass1_reference(
                    writer, original, rows[0], reference.pass1_record_sha256
                )
            )
            if actual != reference:
                raise RepositoryError("MEMORY_ORIGINAL_PASS1_CHANGED")

    def _gate_state(
        self,
        writer: WriterConnection,
        key: str,
        *,
        epoch: bool,
    ) -> tuple[int, bytes] | None:
        column, field = ("epoch_key", "epoch") if epoch else ("run_id", "run")
        sql = (
            "SELECT revision,state_json,audit_seq FROM learn_gate_epoch WHERE epoch_key=?"
            " ORDER BY revision DESC LIMIT 1"
            if epoch
            else "SELECT revision,state_json,audit_seq FROM learn_gate_state WHERE run_id=?"
            " ORDER BY revision DESC LIMIT 1"
        )
        rows = writer.query(sql, (key,))
        if not rows:
            return None
        revision, body, sequence = rows[0]
        if type(revision) is not int or type(body) is not str or type(sequence) is not int:
            raise AuditIntegrityError("LEARN_GATE_STATE_INVALID")
        payload = AuditLog(writer, self.clock).payload(sequence)
        if (
            payload.get(column) != key
            or payload.get(field + "_revision") != revision
            or canonical_bytes(payload.get(field)) != body.encode("ascii")
        ):
            raise AuditIntegrityError("LEARN_GATE_STATE_AUDIT_MISMATCH")
        return revision, body.encode("ascii")

    def gate_capture(
        self,
        run_id: str,
        epoch_key: str,
    ) -> tuple[tuple[int, bytes] | None, tuple[int, bytes] | None]:
        _text(run_id)
        _text(epoch_key)

        def read(writer: WriterConnection) -> GateCapture:
            with writer.transaction():
                AuditLog(writer, self.clock).verify_new()
                return (
                    self._gate_state(writer, run_id, epoch=False),
                    self._gate_state(writer, epoch_key, epoch=True),
                )

        return self.owner.call(read)

    def _gate_operation(
        self,
        writer: WriterConnection,
        operation_id: str,
    ) -> tuple[str, bytes] | None:
        rows = writer.query(
            "SELECT request_sha256,result_json,audit_seq FROM learn_gate_operation"
            " WHERE operation_id=?",
            (operation_id,),
        )
        if not rows:
            return None
        digest, body, sequence = rows[0]
        if type(digest) is not str or type(body) is not str or type(sequence) is not int:
            raise AuditIntegrityError("LEARN_GATE_OPERATION_INVALID")
        payload = AuditLog(writer, self.clock).payload(sequence)
        if (
            payload.get("operation_id") != operation_id
            or payload.get("request_sha256") != digest
            or canonical_bytes(payload.get("result")) != body.encode("ascii")
        ):
            raise AuditIntegrityError("LEARN_GATE_OPERATION_AUDIT_MISMATCH")
        return digest, body.encode("ascii")

    def gate_operation(self, operation_id: str) -> tuple[str, bytes] | None:
        _text(operation_id)

        def read(writer: WriterConnection) -> tuple[str, bytes] | None:
            AuditLog(writer, self.clock).verify_new()
            return self._gate_operation(writer, operation_id)

        return self.owner.call(read)

    def gate_commit(  # noqa: PLR0913 -- The single atomic CAS binds both revisions and result.
        self,
        *,
        operation_id: str,
        request_sha256: str,
        run_id: str,
        expected_run_revision: int,
        run_json: bytes,
        epoch_key: str,
        expected_epoch_revision: int,
        epoch_json: bytes,
        result_json: bytes,
    ) -> bytes:
        def write(writer: WriterConnection) -> bytes:
            require_full(writer)
            with writer.transaction():
                return self.gate_commit_pending(
                    writer,
                    operation_id=operation_id,
                    request_sha256=request_sha256,
                    run_id=run_id,
                    expected_run_revision=expected_run_revision,
                    run_json=run_json,
                    epoch_key=epoch_key,
                    expected_epoch_revision=expected_epoch_revision,
                    epoch_json=epoch_json,
                    result_json=result_json,
                )

        return self.owner.call(write)

    def gate_commit_pending(  # noqa: PLR0913 -- Same CAS implementation inside the caller's original FULL.
        self,
        writer: WriterConnection,
        *,
        operation_id: str,
        request_sha256: str,
        run_id: str,
        expected_run_revision: int,
        run_json: bytes,
        epoch_key: str,
        expected_epoch_revision: int,
        epoch_json: bytes,
        result_json: bytes,
    ) -> bytes:
        require_full(writer)
        if not self.owner.audit_connection_is_owned(writer) or not writer.transaction_active:
            raise RepositoryError("LEARN_GATE_OWNED_TRANSACTION_REQUIRED")
        for value in (operation_id, run_id, epoch_key):
            _text(value)
        _digest(request_sha256)
        _revision(expected_run_revision)
        _revision(expected_epoch_revision)
        run_body, epoch_body, result_body = _json(run_json), _json(epoch_json), _json(result_json)

        AuditLog(writer, self.clock).verify_new()
        prior = self._gate_operation(writer, operation_id)
        if prior is not None:
            if prior[0] != request_sha256:
                raise RepositoryConflictError("LEARN_GATE_OPERATION_CONFLICT")
            return prior[1]
        run = self._gate_state(writer, run_id, epoch=False)
        epoch = self._gate_state(writer, epoch_key, epoch=True)
        if (0 if run is None else run[0]) != expected_run_revision or (
            0 if epoch is None else epoch[0]
        ) != expected_epoch_revision:
            raise RepositoryConflictError("LEARN_GATE_CAS_LOST")
        rr, er = expected_run_revision + 1, expected_epoch_revision + 1
        payload = {
            "operation_id": operation_id,
            "request_sha256": request_sha256,
            "run_id": run_id,
            "run_revision": rr,
            "run": loads_strict(run_json),
            "epoch_key": epoch_key,
            "epoch_revision": er,
            "epoch": loads_strict(epoch_json),
            "result": loads_strict(result_json),
        }
        audit = AuditLog(writer, self.clock).append_pending(
            "LEARN_GATE_COMMITTED", payload, _CONTEXT
        )
        writer.execute(
            "INSERT INTO learn_gate_state(run_id,revision,state_json,audit_seq) VALUES(?,?,?,?)",
            (run_id, rr, run_body, audit.sequence),
        )
        writer.execute(
            "INSERT INTO learn_gate_epoch(epoch_key,revision,state_json,audit_seq) VALUES(?,?,?,?)",
            (epoch_key, er, epoch_body, audit.sequence),
        )
        writer.execute(
            "INSERT INTO learn_gate_operation(operation_id,request_sha256,result_json,audit_seq)"
            " VALUES(?,?,?,?)",
            (operation_id, request_sha256, result_body, audit.sequence),
        )
        outbox_pending(
            writer, self.clock, _CONTEXT, "LEARN_GATE_COMMITTED", payload, audit.sequence
        )
        return result_json

    def gate_input_pending(self, writer: WriterConnection, input_id: str) -> bytes:
        """Decode the same original input on an already owned FULL writer job."""
        _text(input_id)
        AuditLog(writer, self.clock).verify_new()
        rows = writer.query(
            "SELECT input_json,audit_seq FROM learn_gate_input WHERE input_id=?",
            (input_id,),
        )
        if not rows:
            raise RepositoryError("LEARN_ORIGINAL_GATE_INPUT_UNAVAILABLE")
        body, sequence = rows[0]
        if type(body) is not str or type(sequence) is not int:
            raise AuditIntegrityError("LEARN_GATE_INPUT_INVALID")
        payload = AuditLog(writer, self.clock).payload(sequence)
        if payload.get("input_id") != input_id or canonical_bytes(
            payload.get("input")
        ) != body.encode("ascii"):
            raise AuditIntegrityError("LEARN_GATE_INPUT_AUDIT_MISMATCH")
        return body.encode("ascii")

    def gate_input(self, input_id: str) -> bytes:
        return self.owner.call(lambda writer: self.gate_input_pending(writer, input_id))

    def _autopsy_capture(
        self,
        writer: WriterConnection,
        example_id: str,
    ) -> tuple[int, bytes] | None:
        source = self._training(writer, example_id)
        if source is None or source.exclusions or source.example.outcome.excluded_from_learning:
            raise RepositoryError("AUTOPSY_ORIGINAL_ELIGIBLE_TRAINING_REQUIRED")
        rows = writer.query(
            "SELECT revision,progress_json,audit_seq FROM learn_autopsy_checkpoint"
            " WHERE example_id=? ORDER BY revision DESC LIMIT 1",
            (example_id,),
        )
        if not rows:
            return None
        revision, body, sequence = rows[0]
        if type(revision) is not int or type(body) is not str or type(sequence) is not int:
            raise AuditIntegrityError("AUTOPSY_CHECKPOINT_INVALID")
        payload = AuditLog(writer, self.clock).payload(sequence)
        if (
            payload.get("example_id") != example_id
            or payload.get("revision") != revision
            or payload.get("source_sha256") != source.source_sha256
            or payload.get("example_sha256") != source.example.digest()
            or canonical_bytes(payload.get("progress")) != body.encode("ascii")
        ):
            raise AuditIntegrityError("AUTOPSY_ORIGINAL_CHECKPOINT_MISMATCH")
        return revision, body.encode("ascii")

    def autopsy_capture(self, example_id: str) -> tuple[int, bytes] | None:
        _text(example_id)

        def read(writer: WriterConnection) -> tuple[int, bytes] | None:
            AuditLog(writer, self.clock).verify_new()
            return self._autopsy_capture(writer, example_id)

        return self.owner.call(read)

    def autopsy_example_ref(self, example_id: str) -> AutopsyExampleRef | None:
        """Name one original eligible example, after its native transaction ended."""
        _text(example_id)

        def read(writer: WriterConnection) -> AutopsyExampleRef | None:
            if writer.transaction_active:
                raise RepositoryError("AUTOPSY_COMMITTED_STATE_REQUIRED")
            AuditLog(writer, self.clock).verify_new()
            stored = self._training(writer, example_id)
            if stored is None or stored.exclusions or stored.example.outcome.excluded_from_learning:
                return None
            return AutopsyExampleRef.of(stored.example)

        return self.owner.call(read)

    def _autopsy_pass1_reference(
        self,
        writer: WriterConnection,
        source: StoredTraining,
        row: Row,
        pass1_record_sha256: str,
    ) -> AutopsyStorePass1Ref | None:
        example = AutopsyExampleRef.of(source.example)
        revision, text, sequence = row
        if type(revision) is not int or type(text) is not str or type(sequence) is not int:
            raise AuditIntegrityError("AUTOPSY_CHECKPOINT_INVALID")
        raw = text.encode("ascii")
        progress = loads_strict(raw)
        if not isinstance(progress, dict):
            raise AuditIntegrityError("AUTOPSY_CHECKPOINT_INVALID")
        record = progress.get("record")
        if not isinstance(record, dict) or record.get("stage") != "PASS1_STORED":
            return None
        job = AutopsyJob.from_bytes(canonical_bytes(record))
        if job.stage is not AutopsyStage.PASS1_STORED or job.pass1 is None:
            return None
        if job.pass1.digest() != pass1_record_sha256:
            return None
        subject = progress.get("subject")
        if not isinstance(subject, dict) or not isinstance(subject.get("blind"), dict):
            raise AuditIntegrityError("AUTOPSY_CHECKPOINT_SUBJECT_INVALID")
        blind = Pass1Input.from_bytes(canonical_bytes(subject["blind"]))
        if (
            subject.get("example_id") != example.example_id
            or job.selection.identity != source.example.identity
            or canonical_bytes(subject.get("selection")) != job.selection.canonical_bytes()
            or blind.digest() != example.blind_input_sha256
            or job.pass1.input_digest != example.blind_input_sha256
        ):
            raise AuditIntegrityError("AUTOPSY_ORIGINAL_PASS1_BINDING_MISMATCH")
        payload = AuditLog(writer, self.clock).payload(sequence)
        if (
            payload.get("example_id") != example.example_id
            or payload.get("revision") != revision
            or payload.get("source_sha256") != source.source_sha256
            or payload.get("example_sha256") != example.example_sha256
            or canonical_bytes(payload.get("progress")) != raw
        ):
            raise AuditIntegrityError("AUTOPSY_ORIGINAL_CHECKPOINT_MISMATCH")
        audit = writer.query("SELECT action,row_hash FROM audit_log WHERE seq=?", (sequence,))
        if not audit or audit[0][0] != "AUTOPSY_CHECKPOINT" or type(audit[0][1]) is not str:
            raise AuditIntegrityError("AUTOPSY_CHECKPOINT_AUDIT_ROW_INVALID")
        return AutopsyStorePass1Ref(
            database_name="core.db",
            example_id=example.example_id,
            example_sha256=example.example_sha256,
            checkpoint_revision=revision,
            checkpoint_sha256=hashlib.sha256(raw).hexdigest(),
            audit_sequence=sequence,
            audit_record_hash=audit[0][1],
            pass1_record_sha256=job.pass1.digest(),
            blind_input_sha256=blind.digest(),
        )

    def autopsy_pass1_ref(
        self, example_id: str, pass1_record_sha256: str
    ) -> AutopsyStorePass1Ref | None:
        """Locate the exact committed PASS1_STORED row, including its specific audit hash.

        Later P2/review checkpoints do not replace the original P1 acknowledgment.
        A read inside a pending transaction cannot supply a durable Store reference.
        """
        _text(example_id)
        _digest(pass1_record_sha256)

        def read(writer: WriterConnection) -> AutopsyStorePass1Ref | None:
            if writer.transaction_active:
                raise RepositoryError("AUTOPSY_COMMITTED_STATE_REQUIRED")
            AuditLog(writer, self.clock).verify_new()
            source = self._training(writer, example_id)
            if source is None or source.exclusions or source.example.outcome.excluded_from_learning:
                return None
            rows = writer.query(
                "SELECT revision,progress_json,audit_seq FROM learn_autopsy_checkpoint "
                "WHERE example_id=? ORDER BY revision",
                (example_id,),
            )
            for row in rows:
                result = self._autopsy_pass1_reference(writer, source, row, pass1_record_sha256)
                if result is not None:
                    return result
            return None

        return self.owner.call(read)

    def autopsy_compare_exchange(
        self,
        example_id: str,
        expected_revision: int,
        before_json: bytes | None,
        after_json: bytes,
    ) -> bytes:
        _text(example_id)
        _revision(expected_revision)
        after_body = _json(after_json)
        if before_json is not None:
            _json(before_json)
        if (before_json is None) != (expected_revision == 0):
            raise RepositoryError("AUTOPSY_BEFORE_REVISION_REQUIRED")
        progress = loads_strict(after_json)
        subject = progress.get("subject") if isinstance(progress, dict) else None
        if not isinstance(subject, dict) or subject.get("example_id") != example_id:
            raise RepositoryError("AUTOPSY_PROGRESS_EXAMPLE_MISMATCH")
        before_hash = None if before_json is None else hashlib.sha256(before_json).hexdigest()

        def write(writer: WriterConnection) -> bytes:
            require_full(writer)
            with writer.transaction():
                AuditLog(writer, self.clock).verify_new()
                source = self._training(writer, example_id)
                if (
                    source is None
                    or source.exclusions
                    or source.example.outcome.excluded_from_learning
                ):
                    raise RepositoryError("AUTOPSY_ORIGINAL_ELIGIBLE_TRAINING_REQUIRED")
                current = self._autopsy_capture(writer, example_id)
                if (
                    current is not None
                    and current[0] == expected_revision + 1
                    and current[1] == after_json
                ):
                    rows = writer.query(
                        "SELECT audit_seq FROM learn_autopsy_checkpoint"
                        " WHERE example_id=? AND revision=?",
                        (example_id, current[0]),
                    )
                    previous_sequence = rows[0][0]
                    if type(previous_sequence) is not int:
                        raise AuditIntegrityError("AUTOPSY_CHECKPOINT_AUDIT_SEQUENCE_INVALID")
                    previous_payload = AuditLog(writer, self.clock).payload(previous_sequence)
                    if previous_payload.get("before_sha256") == before_hash:
                        return after_json
                if (0 if current is None else current[0]) != expected_revision or (
                    None if current is None else current[1]
                ) != before_json:
                    raise RepositoryConflictError("AUTOPSY_CHECKPOINT_CAS_LOST")
                revision = expected_revision + 1
                payload = {
                    "example_id": example_id,
                    "revision": revision,
                    "source_sha256": source.source_sha256,
                    "example_sha256": source.example.digest(),
                    "before_sha256": before_hash,
                    "progress": progress,
                }
                audit = AuditLog(writer, self.clock).append_pending(
                    "AUTOPSY_CHECKPOINT",
                    payload,
                    _CONTEXT,
                )
                writer.execute(
                    "INSERT INTO learn_autopsy_checkpoint(example_id,revision,progress_json,"
                    "audit_seq) VALUES(?,?,?,?)",
                    (example_id, revision, after_body, audit.sequence),
                )
                outbox_pending(
                    writer,
                    self.clock,
                    _CONTEXT,
                    "AUTOPSY_CHECKPOINT",
                    payload,
                    audit.sequence,
                )
                return after_json

        return self.owner.call(write)

    def _retained_gate_input(
        self,
        writer: WriterConnection,
        input_id: str,
        source_event_id: str,
        source_digest: str,
        request_digest: str,
    ) -> bytes | None:
        rows = writer.query(
            "SELECT audit_seq FROM learn_gate_input WHERE input_id=?",
            (input_id,),
        )
        if not rows:
            return None
        sequence = rows[0][0]
        if type(sequence) is not int:
            raise AuditIntegrityError("LEARN_GATE_INPUT_INVALID")
        prior = AuditLog(writer, self.clock).payload(sequence)
        if (
            prior.get("source_event_id") != source_event_id
            or prior.get("source_sha256") != source_digest
            or prior.get("request_sha256") != request_digest
        ):
            raise RepositoryConflictError("LEARN_GATE_INPUT_CONTENT_CONFLICT")
        return self.gate_input_pending(writer, input_id)

    def retain_gate_input(
        self,
        input_id: str,
        source_event_id: str,
        source_json: bytes,
        input_json: bytes,
        *,
        deadline_ns: int,
        factory: Callable[[int], bytes] | None = None,
    ) -> bytes:
        """Retain original DATA; only new work spends the original monotonic horizon.

        The pure internal factory stamps registration with the same captured Core UTC.
        Existing committed results return unchanged, including after that horizon.
        """
        if type(deadline_ns) is not int or deadline_ns < 0:
            raise RepositoryError("LEARN_ORIGINAL_DEADLINE_REQUIRED")
        _text(input_id)
        _text(source_event_id)
        _json(source_json)
        _json(input_json)
        original = loads_strict(source_json)
        request = loads_strict(input_json)
        if not isinstance(original, dict) or not isinstance(request, dict):
            raise RepositoryError("LEARN_ORIGINAL_INPUT_DOCUMENT_REQUIRED")
        source_digest = hashlib.sha256(source_json).hexdigest()
        request_digest = hashlib.sha256(input_json).hexdigest()

        def write(writer: WriterConnection) -> bytes:
            require_full(writer)
            AuditLog(writer, self.clock).verify_new()
            completed = self._retained_gate_input(
                writer,
                input_id,
                source_event_id,
                source_digest,
                request_digest,
            )
            if completed is not None:
                return completed
            self._deadline(deadline_ns)
            with writer.transaction():
                self._deadline(deadline_ns)
                # Recheck inside the existing writer's one original FULL.
                completed = self._retained_gate_input(
                    writer,
                    input_id,
                    source_event_id,
                    source_digest,
                    request_digest,
                )
                if completed is not None:
                    return completed
                captured = now(self.clock)
                supplied_raw = input_json if factory is None else factory(captured)
                _json(supplied_raw)
                supplied = loads_strict(supplied_raw)
                if not isinstance(supplied, dict):
                    raise RepositoryError("LEARN_GATE_INPUT_DOCUMENT_REQUIRED")
                fields = dict(supplied)
                for key in ("input_id", "source_event_id", "source_sha256", "recorded_ns"):
                    fields.pop(key, None)
                gate_payload = fields.get("payload")
                if isinstance(gate_payload, dict) and gate_payload.get("kind") == "REGISTER":
                    prereg = gate_payload.get("prereg")
                    if (
                        factory is None
                        or not isinstance(prereg, dict)
                        or prereg.get("registered_ns") != captured
                    ):
                        raise RepositoryError("LEARN_ATOMIC_PREREGISTRATION_REQUIRED")
                self._deadline(deadline_ns)
                document = {
                    **fields,
                    "input_id": input_id,
                    "source_event_id": source_event_id,
                    "source_sha256": source_digest,
                    "recorded_ns": captured,
                }
                body = canonical_bytes(document)
                payload = {
                    "input_id": input_id,
                    "source_event_id": source_event_id,
                    "source_sha256": source_digest,
                    "request_sha256": request_digest,
                    "original_source": original,
                    "request": request,
                    "input": document,
                }
                audit = AuditLog(writer, self.clock).append_pending(
                    "LEARN_GATE_INPUT_RETAINED",
                    payload,
                    _CONTEXT,
                )
                writer.execute(
                    "INSERT INTO learn_gate_input(input_id,input_json,audit_seq) VALUES(?,?,?)",
                    (input_id, body.decode("ascii"), audit.sequence),
                )
                outbox_pending(
                    writer,
                    self.clock,
                    _CONTEXT,
                    "LEARN_GATE_INPUT_RETAINED",
                    payload,
                    audit.sequence,
                )
                return body

        return self.owner.call(write)

    def training_page_at_audit_cut(
        self,
        *,
        book: RiskBook,
        through_audit: AuditHead,
        deadline_ns: int,
        after_id: str = "",
        limit: int = 100,
    ) -> StoredTrainingAuditPage:
        """Read committed membership at the caller's specific original Core audit row.

        The verified seq/hash/database identify a causal Core prefix only. The
        caller's original LAB receipt, not this page, supplies a LAB association.
        Raw PAPER-close and Core-recording clocks never decide this membership.
        """
        _training_audit_page_bounds(book, through_audit, after_id, limit)
        self._deadline(deadline_ns)

        def read(writer: WriterConnection) -> StoredTrainingAuditPage:
            self._deadline(deadline_ns)
            if not self.owner.audit_connection_is_owned(writer):
                raise RepositoryError("TRAINING_ORIGINAL_CORE_WRITER_REQUIRED")
            if writer.transaction_active:
                raise RepositoryError("TRAINING_COMMITTED_PAGE_REQUIRED")
            active = writer._active_read_budget() is not None  # noqa: SLF001 -- Preserve the caller's physical lease and original deadline.

            def child_check() -> None:
                self._deadline(deadline_ns)

            budget = (
                writer.narrow_read_budget(child_check)
                if active
                else writer.read_budget(child_check)
            )
            with budget:
                check = writer.check_read_budget
                check()
                require_full(writer)
                verified = AuditLog(writer, self.clock, abort_check=check).verify_new()
                anchor = (
                    [("core.db", GENESIS_HASH)]
                    if through_audit.sequence == 0
                    else writer.query(
                        "SELECT database_name,row_hash FROM audit_log WHERE seq=? LIMIT 1",
                        (through_audit.sequence,),
                    )
                )
                if through_audit.sequence > verified.sequence or anchor != [
                    (through_audit.database_name, through_audit.row_hash)
                ]:
                    raise RepositoryError("TRAINING_CORE_AUDIT_CUT_REFUSED")
                observed = writer.query(
                    "SELECT COALESCE(MAX(audit_seq),0) FROM training_example "
                    "WHERE book=? AND audit_seq<=?",
                    (book.value, through_audit.sequence),
                )[0][0]
                if type(observed) is not int or not 0 <= observed <= through_audit.sequence:
                    raise AuditIntegrityError("TRAINING_AUDIT_HIGHWATER_INVALID")
                identifiers = writer.query(
                    "SELECT example_id FROM training_example WHERE book=? AND audit_seq<=? "
                    "AND example_id>? ORDER BY example_id LIMIT ?",
                    (book.value, through_audit.sequence, after_id, limit + 1),
                )
                selected = identifiers[:limit]
                rows: list[StoredTraining] = []
                for (example_id,) in selected:
                    check()
                    if type(example_id) is not str:
                        raise AuditIntegrityError("TRAINING_ROW_INVALID")
                    row = self._training(writer, example_id, abort_check=check)
                    if (
                        row is None
                        or row.audit_sequence is None
                        or not 1 <= row.audit_sequence <= through_audit.sequence
                    ):
                        raise AuditIntegrityError("TRAINING_ORIGINAL_AUDIT_ROW_REQUIRED")
                    rows.append(row)
                check()
                return StoredTrainingAuditPage(
                    rows=tuple(rows),
                    cut=through_audit,
                    next_cursor=after_id if not selected else str(selected[-1][0]),
                    has_more=len(identifiers) > limit,
                    scanned_count=len(selected),
                    training_audit_highwater=observed,
                )

        return self.owner.call(read)


def _training_audit_page_bounds(
    book: RiskBook, through_audit: AuditHead, after_id: str, limit: int
) -> None:
    if book is not RiskBook.PAPER:
        raise RepositoryError("TRAINING_BOOK_OR_CUT_REFUSED")
    if type(limit) is not int or not 1 <= limit <= _MAX_BATCH or type(after_id) is not str:
        raise RepositoryError("TRAINING_BATCH_REFUSED")
    if (
        through_audit.database_name != "core.db"
        or type(through_audit.sequence) is not int
        or not 0 <= through_audit.sequence <= INT64_MAX
    ):
        raise RepositoryError("TRAINING_CORE_AUDIT_CUT_REFUSED")
    _digest(through_audit.row_hash)
