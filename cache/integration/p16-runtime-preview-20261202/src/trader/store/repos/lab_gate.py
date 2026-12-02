"""Original per-trial LAB gate publication on Core's existing FULL audit transaction.

This producer reads the committed Core report, never recomputes its metrics, and never
replays a study's gate. Callers route an already-gated P15 study through its original
document instead. There is no new table, Store handle, worker or filesystem output here.

Audit lookups scan an explicit primary-key interval, since audit_log has no input_ref
index. An exhausted interval is a visible search refusal, never proof of absence. A saved
sequence provides a direct bounded read after restart even when later history has grown.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import TYPE_CHECKING

from trader.store.audit_db import AuditContext, AuditHead, AuditLog
from trader.store.migrate import require_full
from trader.store.repos.base import RepositoryConflictError, RepositoryError
from trader.store.repos.lab import IngestResult, LabRepository, RegisteredBatch
from trader_domain import lab_gate
from trader_domain.canonical_json import loads_strict
from trader_domain.lab_gate_report import (
    LAB_GATE_EVALUATED_V1,
    LabGateBindings,
    LabGateInputV1,
    LabGateOrigin,
    LabGatePolicySnapshot,
    LabGateReportV1,
    artifact_ref,
    build_report,
    decode_report,
    evaluation_id,
)
from trader_domain.lab_ledger import TrialDelivery
from trader_domain.lab_vocab import INT64_MAX

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.store.connection import Row, WriterConnection
    from trader.store.writer_thread import WriterThread


@dataclass(frozen=True, slots=True)
class StoredLabGateReport:
    """Immutable document and the actual audit receipt returned after its FULL commit."""

    document: LabGateReportV1
    audit: AuditHead
    payload_sha256: str
    published_utc_ns: int


def _bounded_text(value: object, size: object, maximum: int) -> bytes:
    if type(size) is not int or size < 0:
        raise RepositoryError("LAB_GATE_PERSISTED_SIZE_REQUIRED")
    if size > maximum:
        raise RepositoryError("LAB_GATE_PAYLOAD_LIMIT")
    if type(value) is not str:
        raise RepositoryError("LAB_GATE_PERSISTED_TEXT_REQUIRED")
    data = value.encode("utf-8")
    if len(data) != size:
        raise RepositoryError("LAB_GATE_PERSISTED_SIZE_REQUIRED")
    return data


def _sequence(value: object) -> int:
    if type(value) is not int or not 1 <= value <= INT64_MAX:
        raise RepositoryError("LAB_GATE_AUDIT_SEQUENCE_REQUIRED")
    return value


class LabGateRepository:
    """Append/read original per-trial gate evidence using the one Core writer owner."""

    def __init__(
        self,
        owner: WriterThread,
        *,
        max_origin_records: int,
        max_origin_bytes: int,
        max_payload_bytes: int,
        max_audit_rows: int,
        check_budget: Callable[[], None] | None = None,
    ) -> None:
        if (
            type(max_origin_records) is not int
            or max_origin_records < 0
            or any(
                type(value) is not int or not 1 <= value <= INT64_MAX
                for value in (max_origin_bytes, max_payload_bytes, max_audit_rows)
            )
        ):
            raise ValueError("LAB_GATE_ALLOCATIONS_REQUIRED")
        self.owner = owner
        self.max_origin_records = max_origin_records
        self.max_origin_bytes = max_origin_bytes
        self.max_payload_bytes = max_payload_bytes
        self.max_audit_rows = max_audit_rows
        self._check_budget: Callable[[], None] = (
            (lambda: None) if check_budget is None else check_budget
        )
        self._lab = LabRepository(owner, check_budget=self._check_budget)

    def _snapshot(
        self,
        batch_id: str,
        trial_ref: str,
        policy: LabGatePolicySnapshot,
        bindings: LabGateBindings,
    ) -> LabGateInputV1:
        origin = self._lab.origin_for(
            batch_id,
            trial_ref,
            max_records=self.max_origin_records,
            max_bytes=self.max_origin_bytes,
        )

        def read(writer: WriterConnection) -> tuple[RegisteredBatch, IngestResult]:
            self._check_budget()
            rows = writer.query(
                "SELECT length(CAST(b.batch_json AS BLOB)),"
                "CASE WHEN length(CAST(b.batch_json AS BLOB))<=? THEN b.batch_json END,"
                "length(CAST(i.result_json AS BLOB)),"
                "CASE WHEN length(CAST(b.batch_json AS BLOB))+"
                "length(CAST(i.result_json AS BLOB))<=? THEN i.result_json END "
                "FROM lab_batch b JOIN lab_ingest i ON i.batch_id=b.batch_id "
                "WHERE b.batch_id=? LIMIT 1",
                (self.max_origin_bytes, self.max_origin_bytes, batch_id),
            )
            if not rows:
                raise RepositoryError("LAB_GATE_ORIGIN_NOT_COMMITTED")
            batch_size, batch_text, result_size, result_text = rows[0]
            batch_data = _bounded_text(batch_text, batch_size, self.max_origin_bytes)
            result_data = _bounded_text(
                result_text, result_size, self.max_origin_bytes - len(batch_data)
            )
            return RegisteredBatch.from_bytes(batch_data), IngestResult.from_bytes(result_data)

        # These source rows are append-only. No transaction or lock spans external I/O.
        batch, result = self.owner.call(read)
        job = origin.outcome.job
        if batch.batch_id != batch_id or result.batch_id != batch_id or job not in batch.jobs:
            raise RepositoryConflictError("LAB_GATE_ORIGIN_CONFLICT")
        reports = tuple(item for item in result.reports if item.trial_ref == trial_ref)
        completed = isinstance(origin.outcome, TrialDelivery)
        if len(reports) != int(completed):
            raise RepositoryError("LAB_GATE_ORIGINAL_REPORT_REQUIRED")
        return LabGateInputV1(
            origin=LabGateOrigin(
                batch_id=batch_id,
                trial_ref=trial_ref,
                event_id=origin.event_id,
                ingest_audit_sequence=origin.ingest_audit.sequence,
                ingest_audit_hash=origin.ingest_audit.row_hash,
                ingested_utc_ns=origin.ingested_utc_ns,
                job=job,
                seal=origin.outcome.seal if isinstance(origin.outcome, TrialDelivery) else None,
            ),
            registered_batch_json=batch.canonical_bytes().decode("ascii"),
            core_report=reports[0] if reports else None,
            policy=policy,
            bindings=bindings,
        )

    def _read_at(self, writer: WriterConnection, sequence: int) -> StoredLabGateReport:
        self._check_budget()
        rows = writer.query(
            "SELECT seq,database_name,row_hash,ts_utc_ns,action,input_ref,payload_hash,"
            "length(CAST(payload_json AS BLOB)),"
            "CASE WHEN length(CAST(payload_json AS BLOB))<=? THEN payload_json END "
            "FROM audit_log WHERE seq=? LIMIT 1",
            (self.max_payload_bytes, sequence),
        )
        if not rows:
            raise RepositoryError("LAB_GATE_ARTIFACT_NOT_FOUND")
        return self._receipt(rows[0])

    def _receipt(self, row: Row) -> StoredLabGateReport:
        sequence, database, digest, timestamp, action, input_ref, payload_sha, size, text = row
        if (
            type(sequence) is not int
            or sequence < 1
            or database != "core.db"
            or type(digest) is not str
            or type(timestamp) is not int
            or not 0 <= timestamp <= INT64_MAX
            or action != LAB_GATE_EVALUATED_V1
            or type(payload_sha) is not str
        ):
            raise RepositoryError("LAB_GATE_AUDIT_RECEIPT_REQUIRED")
        data = _bounded_text(text, size, self.max_payload_bytes)
        if hashlib.sha256(data).hexdigest() != payload_sha:
            raise RepositoryConflictError("LAB_GATE_PAYLOAD_HASH_CONFLICT")
        document = decode_report(data, max_bytes=self.max_payload_bytes)
        if document.input_ref != input_ref:
            raise RepositoryConflictError("LAB_GATE_ARTIFACT_ID_CONFLICT")
        return StoredLabGateReport(
            document, AuditHead(database, sequence, digest), payload_sha, timestamp
        )

    def _find(
        self, writer: WriterConnection, snapshot: LabGateInputV1
    ) -> tuple[StoredLabGateReport | None, StoredLabGateReport | None]:
        self._check_budget()
        lower = snapshot.origin.ingest_audit_sequence
        upper = min(INT64_MAX, lower + self.max_audit_rows - 1)
        exact = writer.query(
            "SELECT seq FROM audit_log WHERE seq>=? AND seq<=? "
            "AND action=? AND input_ref=? ORDER BY seq LIMIT 2",
            (lower, upper, LAB_GATE_EVALUATED_V1, artifact_ref(snapshot)),
        )
        if len(exact) > 1:
            raise RepositoryConflictError("LAB_GATE_DUPLICATE_ARTIFACT")
        if exact:
            saved = self._read_at(writer, _sequence(exact[0][0]))
            if saved.document.snapshot != snapshot:
                raise RepositoryConflictError("LAB_GATE_ARTIFACT_ID_CONFLICT")
            return saved, None
        # Reserve the new artifact's sequence inside this same admitted interval. An
        # exhausted range cannot establish absence or publish an immediately unreadable retry.
        self._check_budget()
        if writer.query("SELECT seq FROM audit_log WHERE seq>=? ORDER BY seq LIMIT 1", (upper,)):
            raise RepositoryError("LAB_GATE_SEARCH_LIMIT")
        prefix = f"lab-gate-v1:{evaluation_id(snapshot)}:"
        prior = writer.query(
            "SELECT seq FROM audit_log WHERE seq>=? AND seq<=? AND action=? "
            "AND substr(input_ref,1,?)=? ORDER BY seq LIMIT 1",
            (lower, upper, LAB_GATE_EVALUATED_V1, len(prefix), prefix),
        )
        previous = None if not prior else self._read_at(writer, _sequence(prior[0][0]))
        if previous is not None and previous.document.snapshot.model_dump(
            exclude={"bindings"}
        ) != snapshot.model_dump(exclude={"bindings"}):
            raise RepositoryConflictError("LAB_GATE_EVALUATION_ID_CONFLICT")
        return None, previous

    def publish_trial(
        self,
        batch_id: str,
        trial_ref: str,
        policy: LabGatePolicySnapshot,
        bindings: LabGateBindings,
        *,
        before_commit: Callable[[], None] | None = None,
    ) -> StoredLabGateReport:
        """Publish once per full snapshot, reusing a saved numerical result on binding refresh.

        Changed policy/evaluator snapshots obtain their own evaluation identity. Exact
        retries return the saved artifact before any evaluator call. Neither path replays
        original LAB output or recomputes Core metrics, and no original artifact is updated.
        """
        snapshot = self._snapshot(batch_id, trial_ref, policy, bindings)

        def operation(writer: WriterConnection) -> StoredLabGateReport:
            require_full(writer)
            with writer.transaction():
                existing, prior = self._find(writer, snapshot)
                if existing is not None:
                    return existing
                if prior is not None:
                    result = prior.document.gate_result
                else:
                    result = (
                        None
                        if snapshot.core_report is None
                        else lab_gate.evaluate(snapshot.core_report, policy.promo, policy.limits)
                    )
                self._check_budget()
                document = build_report(snapshot, result)
                data = document.canonical_bytes()
                if len(data) > self.max_payload_bytes:
                    raise RepositoryError("LAB_GATE_PAYLOAD_LIMIT")
                audit = AuditLog(writer, self.owner.clock).append_pending(
                    LAB_GATE_EVALUATED_V1,
                    loads_strict(data),
                    AuditContext("SYSTEM", "lab.gate", snapshot.origin.job.context.book),
                    input_ref=document.input_ref,
                )
                receipt = self._read_at(writer, audit.sequence)
                if before_commit is not None:
                    before_commit()
            return receipt

        return self.owner.call(operation)

    def read_at(
        self, sequence: int, *, expected_artifact_id: str | None = None
    ) -> StoredLabGateReport:
        """Read one original persisted artifact by its actual audit sequence, without replay."""
        if type(sequence) is not int or not 1 <= sequence <= INT64_MAX:
            raise ValueError("LAB_GATE_AUDIT_SEQUENCE_REQUIRED")

        def operation(writer: WriterConnection) -> StoredLabGateReport:
            saved = self._read_at(writer, sequence)
            if (
                expected_artifact_id is not None
                and saved.document.artifact_id != expected_artifact_id
            ):
                raise RepositoryConflictError("LAB_GATE_ARTIFACT_ID_CONFLICT")
            return saved

        return self.owner.call(operation)
