"""Original calibration steps and sources on the existing Core FULL writer.

The neutral owner codec defines every byte of calibration DATA. This repository
retains those bytes and their source joins; it computes no bound, haircut,
confidence interval, model version, gate verdict or activation.
"""

from __future__ import annotations

import asyncio
from contextlib import nullcontext
from dataclasses import dataclass
from hashlib import sha256
from typing import TYPE_CHECKING, Final, Literal

from pydantic import TypeAdapter

from trader.store.audit_db import AuditContext, AuditIntegrityError, AuditLog
from trader.store.migrate import require_full
from trader.store.repos.base import RepositoryConflictError, RepositoryError, outbox_pending
from trader.store.repos.events import MAX_EVENT_BATCH
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.lab_vocab import INT64_MAX
from trader_domain.learn_realism import (
    CalibrationObservation,
    calibration_exclusion,
    decode_calibration_batch,
    encode_calibration_batch,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.store.connection import Row, WriterConnection
    from trader.store.writer_thread import WriterThread
    from trader_domain.learn_realism import CalibrationBatch
    from trader_domain.risk_records import JsonObject

_ACTION: Final = "LEARN_REALISM_STEP"
_CONTEXT: Final = AuditContext("SYSTEM", "learn.realism")
_OBSERVATION = TypeAdapter(CalibrationObservation)


@dataclass(frozen=True, slots=True)
class StoredRealismStep:
    batch_ref: str
    sequence: int
    batch_sha256: str
    batch_json: bytes
    audit_sequence: int
    audit_record_hash: str
    recorded_ns: int


@dataclass(frozen=True, slots=True)
class StoredRealismObservation:
    observation: CalibrationObservation
    observation_json: bytes
    step_sequence: int
    ordinal: int
    audit_sequence: int
    audit_record_hash: str
    recorded_ns: int


@dataclass(frozen=True, slots=True)
class RealismObservationPage:
    """Only the captured physical Store prefix, not upstream source completeness."""

    cut_sequence: int
    rows: tuple[StoredRealismObservation, ...]
    next_sequence: int
    next_ordinal: int
    has_more: bool
    byte_count: int
    limitation: Literal["MAX_TOTAL_BYTES"] | None


@dataclass(frozen=True, slots=True)
class _Prepared:
    batch: CalibrationBatch
    raw: bytes
    digest: str
    document: JsonObject
    observations: tuple[tuple[str, int, bytes], ...]
    updates: tuple[bytes, ...]


def _object(value: object) -> JsonObject:
    if type(value) is not dict:
        raise RepositoryError("REALISM_ORIGINAL_OBJECT_REQUIRED")
    return value


def _objects(value: object) -> tuple[JsonObject, ...]:
    if type(value) is not list:
        raise RepositoryError("REALISM_ORIGINAL_ROWS_REQUIRED")
    return tuple(_object(item) for item in value)


def _deadline_value(deadline_ns: int) -> None:
    if type(deadline_ns) is not int or not 0 <= deadline_ns <= INT64_MAX:
        raise RepositoryError("REALISM_ORIGINAL_DEADLINE_REQUIRED")


class LearnRealismRepository:
    def __init__(self, owner: WriterThread, *, max_step_bytes: int) -> None:
        if owner.schema.database_name != "core.db":
            raise RepositoryError("REALISM_ORIGINAL_CORE_WRITER_REQUIRED")
        if type(max_step_bytes) is not int or not 1 <= max_step_bytes <= INT64_MAX:
            raise RepositoryError("REALISM_STEP_BYTE_BOUND_REQUIRED")
        self.owner, self.clock, self.max_step_bytes = owner, owner.clock, max_step_bytes

    def _owned(self, writer: WriterConnection) -> None:
        if not self.owner.audit_connection_is_owned(writer):
            raise RepositoryError("REALISM_ORIGINAL_WRITER_REQUIRED")
        require_full(writer)

    def _deadline(self, deadline_ns: int) -> None:
        _deadline_value(deadline_ns)
        current = self.clock.monotonic_ns()
        if type(current) is not int or current < 0 or current >= deadline_ns:
            raise TimeoutError("REALISM_ORIGINAL_DEADLINE_EXPIRED")

    def _reference(self, value: str) -> None:
        if type(value) is not str or not value or len(value.encode("utf-8")) > self.max_step_bytes:
            raise RepositoryError("REALISM_ORIGINAL_REFERENCE_REQUIRED")

    def _prepare(self, batch: CalibrationBatch) -> _Prepared:
        self._reference(batch.batch_ref)
        raw = encode_calibration_batch(batch, max_bytes=self.max_step_bytes)
        document = _object(loads_strict(raw))
        observation_rows = _objects(document.get("observations"))
        update_rows = _objects(document.get("updates"))
        observations = tuple(
            (observation.source_ref, ordinal, canonical_bytes(row))
            for ordinal, (observation, row) in enumerate(
                zip(batch.observations, observation_rows, strict=True)
            )
        )
        return _Prepared(
            batch,
            raw,
            sha256(raw).hexdigest(),
            document,
            observations,
            tuple(canonical_bytes(row) for row in update_rows),
        )

    def _step_row(self, writer: WriterConnection, batch_ref: str) -> Row | None:
        size = writer.query(
            "SELECT length(CAST(batch_json AS BLOB)) FROM exec_step WHERE batch_ref=?",
            (batch_ref,),
        )
        if not size:
            return None
        if type(size[0][0]) is not int or not 0 <= size[0][0] <= self.max_step_bytes:
            raise RepositoryError("REALISM_STORED_STEP_EXCEEDS_BYTE_BOUND")
        rows = writer.query(
            "SELECT sequence,request_sha256,batch_json,audit_seq FROM exec_step WHERE batch_ref=?",
            (batch_ref,),
        )
        return None if not rows else rows[0]

    def _stored_step(
        self,
        writer: WriterConnection,
        batch_ref: str,
        row: Row,
        *,
        check: Callable[[], None] | None = None,
    ) -> StoredRealismStep:
        sequence, digest, text, audit_sequence = row
        if (
            type(sequence) is not int
            or type(digest) is not str
            or type(text) is not str
            or type(audit_sequence) is not int
        ):
            raise AuditIntegrityError("REALISM_STEP_ROW_INVALID")
        if check is not None:
            check()
        raw = text.encode("ascii")
        decoded = decode_calibration_batch(raw, max_bytes=self.max_step_bytes)
        document = _object(loads_strict(raw))
        payload = AuditLog(writer, self.clock, abort_check=check).payload(audit_sequence)
        metadata = writer.query(
            "SELECT action,row_hash,ts_utc_ns FROM audit_log WHERE seq=?", (audit_sequence,)
        )
        if (
            decoded.batch_ref != batch_ref
            or digest != sha256(raw).hexdigest()
            or payload.get("batch_ref") != batch_ref
            or payload.get("sequence") != sequence
            or payload.get("batch_sha256") != digest
            or canonical_bytes(payload.get("batch")) != raw
            or len(metadata) != 1
            or metadata[0][0] != _ACTION
            or type(metadata[0][1]) is not str
            or type(metadata[0][2]) is not int
        ):
            raise AuditIntegrityError("REALISM_ORIGINAL_STEP_AUDIT_MISMATCH")
        self._check_projections(writer, sequence, audit_sequence, document, payload, check=check)
        if check is not None:
            check()
        return StoredRealismStep(
            batch_ref, sequence, digest, raw, audit_sequence, metadata[0][1], metadata[0][2]
        )

    def _check_projections(
        self,
        writer: WriterConnection,
        sequence: int,
        audit_sequence: int,
        document: JsonObject,
        payload: JsonObject,
        *,
        check: Callable[[], None] | None,
    ) -> None:
        observations = _objects(document.get("observations"))
        actual = writer.query(
            "SELECT ordinal,source_ref,observation_json,audit_seq FROM learn_obs "
            "WHERE step_sequence=? ORDER BY ordinal",
            (sequence,),
        )
        retained = payload.get("retained_observation_ordinals")
        if type(retained) is not list or retained != [row[0] for row in actual]:
            raise AuditIntegrityError("REALISM_ORIGINAL_OBSERVATION_ROWS_MISMATCH")
        for ordinal, source_ref, text, observed_audit in actual:
            if check is not None:
                check()
            if (
                type(ordinal) is not int
                or not 0 <= ordinal < len(observations)
                or type(text) is not str
                or observed_audit != audit_sequence
                or source_ref != observations[ordinal].get("source_ref")
                or text.encode("ascii") != canonical_bytes(observations[ordinal])
            ):
                raise AuditIntegrityError("REALISM_ORIGINAL_OBSERVATION_ROWS_MISMATCH")
        expected = _objects(document.get("updates"))
        updates = writer.query(
            "SELECT ordinal,update_json,audit_seq FROM learn_realism "
            "WHERE step_sequence=? ORDER BY ordinal",
            (sequence,),
        )
        if len(updates) != len(expected):
            raise AuditIntegrityError("REALISM_ORIGINAL_UPDATE_ROWS_MISMATCH")
        for index, (ordinal, text, update_audit) in enumerate(updates):
            if check is not None:
                check()
            if (
                ordinal != index
                or type(text) is not str
                or update_audit != audit_sequence
                or text.encode("ascii") != canonical_bytes(expected[index])
            ):
                raise AuditIntegrityError("REALISM_ORIGINAL_UPDATE_ROWS_MISMATCH")

    def _receipt(self, writer: WriterConnection, prepared: _Prepared) -> StoredRealismStep | None:
        row = self._step_row(writer, prepared.batch.batch_ref)
        if row is None:
            return None
        AuditLog(writer, self.clock).verify_new()
        stored = self._stored_step(writer, prepared.batch.batch_ref, row)
        if stored.batch_sha256 != prepared.digest or stored.batch_json != prepared.raw:
            raise RepositoryConflictError("REALISM_BATCH_CONTENT_CONFLICT")
        return stored

    def _observation(
        self,
        writer: WriterConnection,
        source_ref: str,
        *,
        check: Callable[[], None],
    ) -> StoredRealismObservation | None:
        check()
        metadata = writer.query(
            "SELECT step_sequence,ordinal,length(CAST(observation_json AS BLOB)),audit_seq "
            "FROM learn_obs WHERE source_ref=?",
            (source_ref,),
        )
        if not metadata:
            return None
        sequence, ordinal, size, audit_sequence = metadata[0]
        if (
            type(sequence) is not int
            or type(ordinal) is not int
            or type(size) is not int
            or not 0 <= size <= self.max_step_bytes
            or type(audit_sequence) is not int
        ):
            raise AuditIntegrityError("REALISM_OBSERVATION_ROW_INVALID")
        text_rows = writer.query(
            "SELECT observation_json FROM learn_obs WHERE source_ref=?", (source_ref,)
        )
        if not text_rows or type(text_rows[0][0]) is not str:
            raise AuditIntegrityError("REALISM_OBSERVATION_ROW_INVALID")
        raw = text_rows[0][0].encode("ascii")
        observation = _OBSERVATION.validate_json(raw, strict=True)
        step_rows = writer.query("SELECT batch_ref FROM exec_step WHERE sequence=?", (sequence,))
        if not step_rows or type(step_rows[0][0]) is not str:
            raise AuditIntegrityError("REALISM_OBSERVATION_ORIGINAL_STEP_MISSING")
        batch_ref = step_rows[0][0]
        step_row = self._step_row(writer, batch_ref)
        if step_row is None:
            raise AuditIntegrityError("REALISM_OBSERVATION_ORIGINAL_STEP_MISSING")
        step = self._stored_step(writer, batch_ref, step_row, check=check)
        if observation.source_ref != source_ref or step.audit_sequence != audit_sequence:
            raise AuditIntegrityError("REALISM_OBSERVATION_ORIGINAL_AUDIT_MISMATCH")
        check()
        return StoredRealismObservation(
            observation,
            raw,
            sequence,
            ordinal,
            audit_sequence,
            step.audit_record_hash,
            step.recorded_ns,
        )

    def _known_observation(
        self,
        writer: WriterConnection,
        source_ref: str,
        known: dict[str, bytes],
        *,
        check: Callable[[], None],
    ) -> bytes | None:
        original = known.get(source_ref)
        if original is None:
            stored = self._observation(writer, source_ref, check=check)
            if stored is not None:
                original = known[source_ref] = stored.observation_json
        return original

    def _source_joins(
        self, writer: WriterConnection, prepared: _Prepared, *, check: Callable[[], None]
    ) -> tuple[tuple[str, int, bytes], ...]:
        known: dict[str, bytes] = {}
        retained: list[tuple[str, int, bytes]] = []
        for source_ref, ordinal, raw in prepared.observations:
            check()
            previous = self._known_observation(writer, source_ref, known, check=check)
            if previous is not None and previous != raw:
                raise RepositoryConflictError("REALISM_ORIGINAL_SOURCE_CHANGED")
            if previous is None:
                retained.append((source_ref, ordinal, raw))
            known[source_ref] = raw
        self._series_source_joins(writer, prepared, known, check=check)
        for exclusion in prepared.batch.exclusions:
            check()
            if exclusion.source_ref in known:
                continue
            # Exclusions contain only references. Do not accumulate whole prior
            # artifacts outside the explicit byte bound of this input batch.
            if self._observation(writer, exclusion.source_ref, check=check) is None:
                raise RepositoryError("REALISM_EXCLUSION_ORIGINAL_SOURCE_MISSING")
        return tuple(retained)

    def _series_source_joins(
        self,
        writer: WriterConnection,
        prepared: _Prepared,
        known: dict[str, bytes],
        *,
        check: Callable[[], None],
    ) -> None:
        for update, raw in zip(prepared.batch.updates, prepared.updates, strict=True):
            check()
            document = _object(loads_strict(raw))
            series_rows = _objects(_object(document.get("series")).get("observations"))
            seen: set[str] = set()
            for observation, row in zip(update.series.observations, series_rows, strict=True):
                check()
                if observation.source_ref in seen:
                    raise RepositoryError("REALISM_SERIES_ORIGINAL_SOURCE_REPEATED")
                seen.add(observation.source_ref)
                original = self._known_observation(
                    writer, observation.source_ref, known, check=check
                )
                if original is None:
                    raise RepositoryError("REALISM_SERIES_ORIGINAL_SOURCE_MISSING")
                if original != canonical_bytes(row):
                    raise RepositoryConflictError("REALISM_SERIES_ORIGINAL_SOURCE_CHANGED")
                if (
                    observation.reference_kind is not update.series.reference_kind
                    or observation.bucket != update.series.bucket
                    or observation.cost_model_version != update.series.cost_model_version
                ):
                    raise RepositoryError("REALISM_SERIES_ORIGINAL_KEY_CHANGED")
                if calibration_exclusion(observation) is not None:
                    raise RepositoryError("REALISM_SERIES_INELIGIBLE_SOURCE")
                known[observation.source_ref] = original

    async def _run[T](self, operation: Callable[[WriterConnection], T]) -> T:
        task = asyncio.create_task(self.owner.run(operation), name="learn-realism-store")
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
            except BaseException as error:  # noqa: BLE001 -- Preserve native read/commit failure beside cancellation.
                raise BaseExceptionGroup(
                    "realism cancellation and original Store failure", [cancelled, error]
                ) from None
            raise

    async def exec_step(self, batch: CalibrationBatch, *, deadline_ns: int) -> StoredRealismStep:
        _deadline_value(deadline_ns)
        prepared = self._prepare(batch)

        def write(writer: WriterConnection) -> StoredRealismStep:
            self._owned(writer)
            completed = self._receipt(writer, prepared)
            if completed is not None:
                return completed
            self._deadline(deadline_ns)

            def check() -> None:
                self._deadline(deadline_ns)

            with writer.transaction():
                with writer.read_budget(check):
                    AuditLog(writer, self.clock, abort_check=check).verify_new()
                    retained = self._source_joins(writer, prepared, check=check)
                    value = writer.query("SELECT COALESCE(MAX(sequence),0) FROM exec_step")[0][0]
                    if type(value) is not int or not 0 <= value < INT64_MAX:
                        raise RepositoryError("REALISM_ORIGINAL_SEQUENCE_EXHAUSTED")
                    sequence = value + 1
                    check()
                payload = {
                    "batch_ref": batch.batch_ref,
                    "sequence": sequence,
                    "batch_sha256": prepared.digest,
                    "batch": prepared.document,
                    "retained_observation_ordinals": tuple(row[1] for row in retained),
                }
                audit = AuditLog(writer, self.clock, abort_check=check).append_pending(
                    _ACTION, payload, _CONTEXT, input_ref=batch.batch_ref
                )
                check()
                writer.execute(
                    "INSERT INTO exec_step(sequence,batch_ref,request_sha256,batch_json,audit_seq) "
                    "VALUES(?,?,?,?,?)",
                    (
                        sequence,
                        batch.batch_ref,
                        prepared.digest,
                        prepared.raw.decode("ascii"),
                        audit.sequence,
                    ),
                )
                for source_ref, ordinal, raw in retained:
                    check()
                    writer.execute(
                        "INSERT INTO learn_obs(source_ref,step_sequence,ordinal,observation_json,"
                        "audit_seq) "
                        "VALUES(?,?,?,?,?)",
                        (source_ref, sequence, ordinal, raw.decode("ascii"), audit.sequence),
                    )
                for ordinal, raw in enumerate(prepared.updates):
                    check()
                    writer.execute(
                        "INSERT INTO learn_realism(step_sequence,ordinal,update_json,audit_seq) "
                        "VALUES(?,?,?,?)",
                        (sequence, ordinal, raw.decode("ascii"), audit.sequence),
                    )
                check()
                outbox_pending(writer, self.clock, _CONTEXT, _ACTION, payload, audit.sequence)
                # Re-read the actual pending rows under that same immutable
                # read deadline, then restore the lease before original COMMIT.
                with writer.read_budget(check):
                    row = self._step_row(writer, batch.batch_ref)
                    if row is None:
                        raise AuditIntegrityError("REALISM_ORIGINAL_STEP_MISSING")
                    result = self._stored_step(writer, batch.batch_ref, row, check=check)
                    check()
                # The final admission check is outside the restored read lease
                # and immediately before this original transaction's COMMIT.
                check()
            return result

        return await self._run(write)

    async def step(self, batch_ref: str, *, deadline_ns: int) -> StoredRealismStep | None:
        self._reference(batch_ref)
        _deadline_value(deadline_ns)

        def read(writer: WriterConnection) -> StoredRealismStep | None:
            self._owned(writer)
            active = writer._active_read_budget() is not None  # noqa: SLF001 -- Preserve the same original Writer's caller lease.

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
                row = self._step_row(writer, batch_ref)
                return (
                    None if row is None else self._stored_step(writer, batch_ref, row, check=check)
                )

        return await self._run(read)

    async def observations_page(
        self,
        *,
        through_sequence: int | None = None,
        after_sequence: int = 0,
        after_ordinal: int = -1,
        limit: int,
        max_total_bytes: int,
        deadline_ns: int,
    ) -> RealismObservationPage:
        _deadline_value(deadline_ns)
        if (
            type(after_sequence) is not int
            or not 0 <= after_sequence <= INT64_MAX
            or type(after_ordinal) is not int
            or not -1 <= after_ordinal <= INT64_MAX
            or (
                through_sequence is not None
                and (type(through_sequence) is not int or not 0 <= through_sequence <= INT64_MAX)
            )
            or type(limit) is not int
            or not 1 <= limit <= MAX_EVENT_BATCH
            or type(max_total_bytes) is not int
            or not 1 <= max_total_bytes <= INT64_MAX
        ):
            raise RepositoryError("REALISM_ORIGINAL_PAGE_BOUNDS_REQUIRED")

        def read(writer: WriterConnection) -> RealismObservationPage:
            self._owned(writer)
            active = writer._active_read_budget() is not None  # noqa: SLF001 -- Preserve the same original Writer's caller lease.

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
                last = writer.query("SELECT COALESCE(MAX(sequence),0) FROM exec_step")[0][0]
                if type(last) is not int:
                    raise AuditIntegrityError("REALISM_ORIGINAL_CUT_INVALID")
                cut = last if through_sequence is None else through_sequence
                if cut > last or after_sequence > cut:
                    raise RepositoryError("REALISM_UNOBSERVED_PHYSICAL_CUT")
                metadata = writer.query(
                    "SELECT source_ref,step_sequence,ordinal,"
                    "length(CAST(observation_json AS BLOB)) "
                    "FROM learn_obs WHERE step_sequence<=? AND (step_sequence>? OR "
                    "(step_sequence=? AND ordinal>?)) ORDER BY step_sequence,ordinal LIMIT ?",
                    (cut, after_sequence, after_sequence, after_ordinal, limit + 1),
                )
                rows: list[StoredRealismObservation] = []
                used, next_sequence, next_ordinal, limited = 0, after_sequence, after_ordinal, False
                for source_ref, sequence, ordinal, size in metadata[:limit]:
                    check()
                    if (
                        type(source_ref) is not str
                        or type(sequence) is not int
                        or type(ordinal) is not int
                        or type(size) is not int
                        or size < 0
                    ):
                        raise AuditIntegrityError("REALISM_OBSERVATION_ROW_INVALID")
                    if size > max_total_bytes - used:
                        limited = True
                        break
                    row = self._observation(writer, source_ref, check=check)
                    if row is None or row.step_sequence != sequence or row.ordinal != ordinal:
                        raise AuditIntegrityError("REALISM_ORIGINAL_OBSERVATION_MISSING")
                    rows.append(row)
                    used += size
                    next_sequence, next_ordinal = sequence, ordinal
                check()
                return RealismObservationPage(
                    cut,
                    tuple(rows),
                    next_sequence,
                    next_ordinal,
                    len(metadata) > len(rows),
                    used,
                    "MAX_TOTAL_BYTES" if limited else None,
                )

        return await self._run(read)

    async def steps_page(
        self,
        *,
        through_sequence: int | None = None,
        after_sequence: int = 0,
        limit: int,
        max_total_bytes: int,
        deadline_ns: int,
    ) -> RealismStepPage:
        """Read original batches within a physical exec_step prefix and byte budget.

        byte_count counts returned raw batch JSON bytes, not SQLite or audit peak
        allocation. An existing Writer read lease keeps its original progress
        callback; callers borrowing that lease retain its original deadline.
        """
        _deadline_value(deadline_ns)
        _step_page_bounds(through_sequence, after_sequence, limit, max_total_bytes)

        def read(writer: WriterConnection) -> RealismStepPage:
            self._owned(writer)
            active = writer._active_read_budget() is not None  # noqa: SLF001 -- Preserve the same original Writer's caller lease.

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
                last = writer.query("SELECT COALESCE(MAX(sequence),0) FROM exec_step")[0][0]
                if type(last) is not int or not 0 <= last <= INT64_MAX:
                    raise AuditIntegrityError("REALISM_ORIGINAL_CUT_INVALID")
                cut = last if through_sequence is None else through_sequence
                if cut > last or after_sequence > cut:
                    raise RepositoryError("REALISM_UNOBSERVED_PHYSICAL_CUT")
                metadata = writer.query(
                    "SELECT sequence,length(CAST(batch_json AS BLOB)) FROM exec_step "
                    "WHERE sequence>? AND sequence<=? ORDER BY sequence LIMIT ?",
                    (after_sequence, cut, limit + 1),
                )
                rows: list[StoredRealismStep] = []
                used, next_sequence, limited = 0, after_sequence, False
                for sequence, size in metadata[:limit]:
                    check()
                    if (
                        type(sequence) is not int
                        or not next_sequence < sequence <= cut
                        or type(size) is not int
                        or size < 0
                    ):
                        raise AuditIntegrityError("REALISM_STEP_ROW_INVALID")
                    if size > max_total_bytes - used:
                        limited = True
                        break
                    references = writer.query(
                        "SELECT batch_ref FROM exec_step WHERE sequence=?", (sequence,)
                    )
                    if len(references) != 1 or type(references[0][0]) is not str:
                        raise AuditIntegrityError("REALISM_ORIGINAL_STEP_MISSING")
                    batch_ref = references[0][0]
                    original = self._step_row(writer, batch_ref)
                    if original is None:
                        raise AuditIntegrityError("REALISM_ORIGINAL_STEP_MISSING")
                    stored = self._stored_step(writer, batch_ref, original, check=check)
                    if stored.sequence != sequence or len(stored.batch_json) != size:
                        raise AuditIntegrityError("REALISM_ORIGINAL_STEP_MISMATCH")
                    rows.append(stored)
                    used += size
                    next_sequence = sequence
                check()
                return RealismStepPage(
                    cut,
                    tuple(rows),
                    next_sequence,
                    len(metadata) > len(rows),
                    used,
                    "MAX_TOTAL_BYTES" if limited else None,
                )

        return await self._run(read)


@dataclass(frozen=True, slots=True)
class RealismStepPage:
    """Original physical Store prefix, without upstream completeness or peak-byte claims."""

    cut_sequence: int
    rows: tuple[StoredRealismStep, ...]
    next_sequence: int
    has_more: bool
    byte_count: int
    limitation: Literal["MAX_TOTAL_BYTES"] | None


def _step_page_bounds(
    through_sequence: int | None, after_sequence: int, limit: int, max_total_bytes: int
) -> None:
    if (
        type(after_sequence) is not int
        or not 0 <= after_sequence <= INT64_MAX
        or (
            through_sequence is not None
            and (type(through_sequence) is not int or not 0 <= through_sequence <= INT64_MAX)
        )
        or type(limit) is not int
        or not 1 <= limit <= MAX_EVENT_BATCH
        or type(max_total_bytes) is not int
        or not 1 <= max_total_bytes <= INT64_MAX
    ):
        raise RepositoryError("REALISM_ORIGINAL_PAGE_BOUNDS_REQUIRED")
