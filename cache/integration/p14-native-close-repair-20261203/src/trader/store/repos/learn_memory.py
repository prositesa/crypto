"""Immutable memory DATA on the existing Core FULL writer, audit and outbox.

The repository accepts canonical bytes and original source joins. Stored schemas do not
grant promotion, native code, configuration or trading authority.
"""

from __future__ import annotations

from contextlib import nullcontext
from dataclasses import dataclass
from hashlib import sha256
from typing import TYPE_CHECKING, Final

from pydantic import TypeAdapter

from trader.store.audit_db import AuditContext, AuditIntegrityError, AuditLog
from trader.store.migrate import require_full
from trader.store.repos.base import RepositoryConflictError, RepositoryError, outbox_pending
from trader.store.repos.learn_training import LearnTrainingRepository
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.lab_vocab import INT64_MAX
from trader_domain.learn_hypothesis import Hypothesis
from trader_domain.learn_memory import Lesson, LessonState, MemoryRecord, PatternResult

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.store.connection import Row, WriterConnection
    from trader.store.writer_thread import WriterThread
    from trader_domain.risk_records import JsonObject

_CONTEXT: Final = AuditContext("SYSTEM", "learn.memory.store")
_ACTION: Final = "LEARN_MEMORY_COMMITTED"
_MAX_ID_LENGTH: Final = 256
_LESSONS = TypeAdapter(tuple[Lesson, ...])
_HYPOTHESES = TypeAdapter(tuple[Hypothesis, ...])
_PATTERNS = TypeAdapter(tuple[PatternResult, ...])


@dataclass(frozen=True, slots=True)
class StoredMemoryBytes:
    snapshot_json: bytes
    revision: int
    audit_sequence: int
    audit_record_hash: str
    recorded_ns: int


@dataclass(frozen=True, slots=True)
class StoredLessonBytes:
    lesson_json: bytes
    snapshot_id: str
    snapshot_revision: int
    audit_sequence: int
    audit_record_hash: str
    recorded_ns: int


@dataclass(frozen=True, slots=True)
class _Projections:
    memory: str | None
    lessons: tuple[tuple[str, str], ...]
    hypotheses: tuple[tuple[str, str], ...]


def _json(raw: bytes) -> JsonObject:
    if type(raw) is not bytes:
        raise RepositoryError("MEMORY_CANONICAL_BYTES_REQUIRED")
    value = loads_strict(raw)
    if type(value) is not dict or canonical_bytes(value) != raw:
        raise RepositoryError("MEMORY_CANONICAL_OBJECT_REQUIRED")
    return value


def _identity(snapshot_id: str) -> None:
    if type(snapshot_id) is not str or not 0 < len(snapshot_id) <= _MAX_ID_LENGTH:
        raise RepositoryError("MEMORY_SNAPSHOT_ID_REQUIRED")


def _deadline_value(deadline_ns: int) -> None:
    if type(deadline_ns) is not int or not 0 <= deadline_ns <= INT64_MAX:
        raise RepositoryError("MEMORY_ORIGINAL_DEADLINE_REQUIRED")


def _projections(document: JsonObject) -> _Projections:
    for field in ("lessons", "hypotheses", "patterns"):
        if type(document.get(field)) is not list:
            raise RepositoryError("MEMORY_TYPED_PROJECTIONS_REQUIRED")
    lessons = _LESSONS.validate_json(canonical_bytes(document["lessons"]), strict=True)
    hypotheses = _HYPOTHESES.validate_json(canonical_bytes(document["hypotheses"]), strict=True)
    _PATTERNS.validate_json(canonical_bytes(document["patterns"]), strict=True)
    if len({item.lesson_ref for item in lessons}) != len(lessons) or len(
        {item.hypothesis_ref for item in hypotheses}
    ) != len(hypotheses):
        raise RepositoryError("MEMORY_PROJECTION_IDENTITIES_REPEAT")
    memory = document.get("memory")
    record = None if memory is None else MemoryRecord.from_bytes(canonical_bytes(memory))
    return _Projections(
        None if record is None else record.canonical_bytes().decode("ascii"),
        tuple(
            sorted((item.lesson_ref, item.canonical_bytes().decode("ascii")) for item in lessons)
        ),
        tuple(
            sorted(
                (item.hypothesis_ref, item.canonical_bytes().decode("ascii")) for item in hypotheses
            )
        ),
    )


class LearnMemoryRepository:
    def __init__(self, owner: WriterThread) -> None:
        if owner.schema.database_name != "core.db":
            raise RepositoryError("MEMORY_CORE_WRITER_REQUIRED")
        self.owner, self.clock = owner, owner.clock
        self.sources = LearnTrainingRepository(owner)

    def _owned(self, writer: WriterConnection) -> None:
        if not self.owner.audit_connection_is_owned(writer):
            raise RepositoryError("MEMORY_ORIGINAL_WRITER_REQUIRED")
        require_full(writer)

    def _deadline(self, deadline_ns: int) -> None:
        _deadline_value(deadline_ns)
        current = self.clock.monotonic_ns()
        if type(current) is not int or current < 0 or current >= deadline_ns:
            raise TimeoutError("MEMORY_ORIGINAL_DEADLINE_EXPIRED")

    def _stored(
        self,
        writer: WriterConnection,
        snapshot_id: str,
        row: Row,
        *,
        check: Callable[[], None] | None = None,
    ) -> StoredMemoryBytes:
        if check is not None:
            check()
        revision, text, before_hash, request_hash, sequence = row
        if (
            type(revision) is not int
            or type(text) is not str
            or (before_hash is not None and type(before_hash) is not str)
            or type(request_hash) is not str
            or type(sequence) is not int
        ):
            raise AuditIntegrityError("MEMORY_SNAPSHOT_ROW_INVALID")
        raw = text.encode("ascii")
        document = _json(raw)
        payload = AuditLog(writer, self.clock, abort_check=check).payload(sequence)
        audit = writer.query(
            "SELECT action,row_hash,ts_utc_ns FROM audit_log WHERE seq=?", (sequence,)
        )
        if (
            document.get("snapshot_id") != snapshot_id
            or payload.get("snapshot_id") != snapshot_id
            or payload.get("revision") != revision
            or payload.get("before_sha256") != before_hash
            or payload.get("request_sha256") != request_hash
            or payload.get("snapshot_sha256") != sha256(raw).hexdigest()
            or canonical_bytes(payload.get("snapshot")) != raw
            or len(audit) != 1
            or audit[0][0] != _ACTION
            or type(audit[0][1]) is not str
            or type(audit[0][2]) is not int
        ):
            raise AuditIntegrityError("MEMORY_SNAPSHOT_AUDIT_MISMATCH")
        if check is not None:
            check()
        return StoredMemoryBytes(raw, revision, sequence, audit[0][1], audit[0][2])

    def _latest(self, writer: WriterConnection, snapshot_id: str) -> Row | None:
        rows = writer.query(
            "SELECT revision,snapshot_json,before_sha256,request_sha256,audit_seq "
            "FROM learn_memory_snapshot WHERE snapshot_id=? ORDER BY revision DESC LIMIT 1",
            (snapshot_id,),
        )
        return None if not rows else rows[0]

    def capture(self, snapshot_id: str, *, deadline_ns: int) -> StoredMemoryBytes | None:
        _identity(snapshot_id)
        _deadline_value(deadline_ns)

        def read(writer: WriterConnection) -> StoredMemoryBytes | None:
            self._owned(writer)
            active = writer._active_read_budget() is not None  # noqa: SLF001 -- Store reuses this connection's original budget.

            def check() -> None:
                if active:
                    writer.check_read_budget()
                self._deadline(deadline_ns)

            transaction = (
                nullcontext() if active or writer.transaction_active else writer.transaction()
            )
            with (
                transaction,
                writer.narrow_read_budget(lambda: self._deadline(deadline_ns))
                if active
                else writer.read_budget(check),
            ):
                check()
                AuditLog(writer, self.clock, abort_check=check).verify_new()
                row = self._latest(writer, snapshot_id)
                return None if row is None else self._stored(writer, snapshot_id, row, check=check)

        return self.owner.call(read)

    def _receipt(
        self, writer: WriterConnection, snapshot_id: str, request_hash: str
    ) -> StoredMemoryBytes | None:
        rows = writer.query(
            "SELECT revision,snapshot_json,before_sha256,request_sha256,audit_seq "
            "FROM learn_memory_snapshot WHERE snapshot_id=? AND request_sha256=?",
            (snapshot_id, request_hash),
        )
        if not rows:
            return None
        # A completed original result is returned even when its caller's horizon ended.
        AuditLog(writer, self.clock).verify_new()
        return self._stored(writer, snapshot_id, rows[0])

    def _lesson_pending(
        self,
        writer: WriterConnection,
        lesson_ref: str,
        *,
        check: Callable[[], None],
    ) -> tuple[StoredLessonBytes, JsonObject] | None:
        check()
        rows = writer.query(
            "SELECT l.snapshot_id,l.snapshot_revision,l.lesson_json,l.audit_seq,"
            "s.snapshot_json,s.before_sha256,s.request_sha256,s.audit_seq "
            "FROM lesson l JOIN learn_memory_snapshot s ON "
            "s.snapshot_id=l.snapshot_id AND s.revision=l.snapshot_revision "
            "WHERE l.lesson_ref=? ORDER BY l.audit_seq,l.snapshot_id,l.snapshot_revision LIMIT 1",
            (lesson_ref,),
        )
        if not rows:
            return None
        (
            snapshot_id,
            revision,
            lesson_text,
            sequence,
            snapshot_text,
            before_hash,
            request_hash,
            snapshot_sequence,
        ) = rows[0]
        if (
            type(snapshot_id) is not str
            or type(revision) is not int
            or type(lesson_text) is not str
            or sequence != snapshot_sequence
        ):
            raise AuditIntegrityError("MEMORY_ORIGINAL_LESSON_ROW_INVALID")
        stored = self._stored(
            writer,
            snapshot_id,
            (revision, snapshot_text, before_hash, request_hash, snapshot_sequence),
            check=check,
        )
        document = _json(stored.snapshot_json)
        lessons = document.get("lessons")
        original = (
            None
            if not isinstance(lessons, list)
            else next(
                (
                    item
                    for item in lessons
                    if isinstance(item, dict) and item.get("lesson_ref") == lesson_ref
                ),
                None,
            )
        )
        raw = lesson_text.encode("ascii")
        if original is None or canonical_bytes(original) != raw:
            raise AuditIntegrityError("MEMORY_ORIGINAL_LESSON_AUDIT_MISMATCH")
        check()
        return StoredLessonBytes(
            raw,
            snapshot_id,
            revision,
            stored.audit_sequence,
            stored.audit_record_hash,
            stored.recorded_ns,
        ), document

    def get_lesson(self, lesson_ref: str, *, deadline_ns: int) -> StoredLessonBytes | None:
        _identity(lesson_ref)
        _deadline_value(deadline_ns)

        def read(writer: WriterConnection) -> StoredLessonBytes | None:
            self._owned(writer)
            active = writer._active_read_budget() is not None  # noqa: SLF001 -- Preserve the parent's original physical lease.

            def check() -> None:
                if active:
                    writer.check_read_budget()
                self._deadline(deadline_ns)

            transaction = (
                nullcontext() if active or writer.transaction_active else writer.transaction()
            )
            with (
                transaction,
                writer.narrow_read_budget(lambda: self._deadline(deadline_ns))
                if active
                else writer.read_budget(check),
            ):
                AuditLog(writer, self.clock, abort_check=check).verify_new()
                original = self._lesson_pending(writer, lesson_ref, check=check)
                return None if original is None else original[0]

        return self.owner.call(read)

    @staticmethod
    def _review_source(document: JsonObject, lesson_ref: str) -> bytes | None:
        sources = document.get("sources")
        if not isinstance(sources, list):
            return None
        for source in sources:
            if isinstance(source, dict):
                review_hash = source.get("review_sha256")
                if type(review_hash) is str and lesson_ref == "lesson_" + review_hash:
                    return canonical_bytes(source)
        return None

    def _candidate_origins(
        self,
        writer: WriterConnection,
        document: JsonObject,
        projections: _Projections,
        *,
        check: Callable[[], None],
    ) -> None:
        # The source seam already joined these exact review/P1/example bytes to Core.
        # This rule covers a recut of that same immutable review, not future genuine
        # reobservations or transitions supplied by their own producer.
        for lesson_ref, text in projections.lessons:
            check()
            candidate = Lesson.from_bytes(text.encode("ascii"))
            if candidate.state is not LessonState.CANDIDATE:
                continue
            source = self._review_source(document, lesson_ref)
            if source is None:
                continue
            original = self._lesson_pending(writer, lesson_ref, check=check)
            if original is None or self._review_source(original[1], lesson_ref) != source:
                continue
            first = Lesson.from_bytes(original[0].lesson_json)
            if first.state is LessonState.CANDIDATE and (
                candidate.created_ns != first.created_ns
                or candidate.last_observed_ns != first.last_observed_ns
            ):
                raise RepositoryConflictError("MEMORY_CANDIDATE_ORIGINAL_OBSERVATION_CHANGED")

    def compare_exchange(
        self,
        snapshot_id: str,
        expected_revision: int,
        before_json: bytes | None,
        after_json: bytes,
        *,
        deadline_ns: int,
    ) -> StoredMemoryBytes:
        _identity(snapshot_id)
        _deadline_value(deadline_ns)
        if type(expected_revision) is not int or not 0 <= expected_revision < INT64_MAX:
            raise RepositoryError("MEMORY_ORIGINAL_REVISION_REQUIRED")
        if (before_json is None) != (expected_revision == 0):
            raise RepositoryError("MEMORY_ORIGINAL_BEFORE_REQUIRED")
        after = _json(after_json)
        before = None if before_json is None else _json(before_json)
        if after.get("snapshot_id") != snapshot_id or (
            before is not None and before.get("snapshot_id") != snapshot_id
        ):
            raise RepositoryError("MEMORY_SNAPSHOT_ID_MISMATCH")
        projections = _projections(after)
        before_hash = None if before_json is None else sha256(before_json).hexdigest()
        after_hash = sha256(after_json).hexdigest()
        request_hash = sha256(
            canonical_bytes(
                {
                    "snapshot_id": snapshot_id,
                    "expected_revision": expected_revision,
                    "before_sha256": before_hash,
                    "after_sha256": after_hash,
                }
            )
        ).hexdigest()

        def write(writer: WriterConnection) -> StoredMemoryBytes:
            self._owned(writer)
            completed = self._receipt(writer, snapshot_id, request_hash)
            if completed is not None:
                if (
                    completed.revision != expected_revision + 1
                    or completed.snapshot_json != after_json
                ):
                    raise RepositoryConflictError("MEMORY_COMPLETED_REQUEST_CONFLICT")
                return completed
            self._deadline(deadline_ns)

            def check() -> None:
                self._deadline(deadline_ns)

            with writer.transaction():
                with writer.read_budget(check):
                    AuditLog(writer, self.clock, abort_check=check).verify_new()
                    row = self._latest(writer, snapshot_id)
                    current = (
                        None if row is None else self._stored(writer, snapshot_id, row, check=check)
                    )
                    if (0 if current is None else current.revision) != expected_revision or (
                        None if current is None else current.snapshot_json
                    ) != before_json:
                        raise RepositoryConflictError("MEMORY_SNAPSHOT_CAS_LOST")
                    self.sources.memory_sources_pending(writer, after_json, deadline_ns=deadline_ns)
                    self._candidate_origins(writer, after, projections, check=check)
                    check()
                revision = expected_revision + 1
                payload = {
                    "snapshot_id": snapshot_id,
                    "revision": revision,
                    "before_sha256": before_hash,
                    "request_sha256": request_hash,
                    "snapshot_sha256": after_hash,
                    "snapshot": after,
                }
                audit = AuditLog(writer, self.clock, abort_check=check).append_pending(
                    _ACTION, payload, _CONTEXT
                )
                check()
                writer.execute(
                    "INSERT INTO learn_memory_snapshot(snapshot_id,revision,snapshot_json,"
                    "before_sha256,request_sha256,audit_seq) VALUES(?,?,?,?,?,?)",
                    (
                        snapshot_id,
                        revision,
                        after_json.decode("ascii"),
                        before_hash,
                        request_hash,
                        audit.sequence,
                    ),
                )
                if projections.memory is not None:
                    check()
                    writer.execute(
                        "INSERT INTO memory_record(snapshot_id,snapshot_revision,record_json,"
                        "audit_seq) VALUES(?,?,?,?)",
                        (snapshot_id, revision, projections.memory, audit.sequence),
                    )
                for lesson_ref, text in projections.lessons:
                    check()
                    writer.execute(
                        "INSERT INTO lesson(snapshot_id,snapshot_revision,lesson_ref,lesson_json,"
                        "audit_seq) VALUES(?,?,?,?,?)",
                        (snapshot_id, revision, lesson_ref, text, audit.sequence),
                    )
                for hypothesis_ref, text in projections.hypotheses:
                    check()
                    writer.execute(
                        "INSERT INTO hypothesis(snapshot_id,snapshot_revision,hypothesis_ref,"
                        "hypothesis_json,audit_seq) VALUES(?,?,?,?,?)",
                        (snapshot_id, revision, hypothesis_ref, text, audit.sequence),
                    )
                check()
                outbox_pending(writer, self.clock, _CONTEXT, _ACTION, payload, audit.sequence)
                result = self._stored(
                    writer,
                    snapshot_id,
                    (
                        revision,
                        after_json.decode("ascii"),
                        before_hash,
                        request_hash,
                        audit.sequence,
                    ),
                    check=check,
                )
                check()
            # Return only after this existing Writer's actual FULL COMMIT completed.
            return result

        return self.owner.call(write)
