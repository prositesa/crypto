"""BT8 durable preregistration and one-transaction boundary ingestion on core's Store writer.

No database opener or second worker exists here. The existing WriterThread owns the handle,
FULL transaction and audit. All lab tables expose insert/read only. Spool I/O is performed by
the coordinator after these calls return, so no database transaction spans file/process I/O.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Annotated, Literal, Protocol, Self, cast

from pydantic import Field, model_validator

from trader.store.audit_db import AuditContext, AuditHead, AuditLog
from trader.store.migrate import require_full
from trader.store.repos.base import RepositoryConflictError, RepositoryError
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import NS_PER_MS, NS_PER_S, SECONDS_PER_DAY
from trader_domain.health_wire import MAX_FRAME_BYTES
from trader_domain.lab_ledger import (
    MAX_GRID_POINTS,
    CoreMetric,
    FailedTrial,
    IngestCode,
    Registration,
    ResearchImport,
    RunEntry,
    SharpeAccumulator,
    StatisticalPolicy,
    TrialDelivery,
    TrialKey,
    TrialOutcome,
    TrialPopulation,
    TrialStatistics,
    core_metrics_with_pbo,
    core_report,
    counted_trial,
    ingest_verdict,
    trial_id,
    trial_key,
    trial_statistics,
)
from trader_domain.lab_read import LabPublicationRead, LabPublicationRecord, LabPublicationV1
from trader_domain.lab_records import ReportRecord, RunSeal, parse_record
from trader_domain.lab_result_document import BatchResultDocument  # noqa: TC001 -- Pydantic field type at runtime.
from trader_domain.lab_spec import JobSpec, RegistrationSource, RunManifest
from trader_domain.lab_stats import raw_moments
from trader_domain.lab_vocab import INT64_MAX, LabModel, Nanoseconds, Origin
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_records import GENESIS_HASH, Sha256Hex, plain_object

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.store.connection import WriterConnection
    from trader.store.writer_thread import WriterThread
    from trader_domain.lab_records import LabRecord
    from trader_domain.lab_stats import PboEstimate


_CONTEXT = AuditContext("SYSTEM", "lab.ingest", RiskBook.BACKTEST)


class RegisteredBatch(LabModel):
    registration: Registration
    jobs: Annotated[tuple[JobSpec, ...], Field(min_length=1, max_length=MAX_GRID_POINTS)]
    policy: StatisticalPolicy
    deadline_utc_ns: Nanoseconds
    source: RegistrationSource | None = Field(default=None, exclude_if=lambda value: value is None)

    @model_validator(mode="after")
    def _registered_context(self) -> Self:
        self.registration.require_jobs(self.jobs)
        if tuple(sorted(self.jobs, key=lambda job: job.trial_ref)) != self.jobs:
            raise ValueError("batch jobs are ordered by registered trial reference")
        if any(job.context != self.jobs[0].context for job in self.jobs):
            raise ValueError("comparative trials share data/code/models/limit set/seed context")
        return self

    @property
    def batch_id(self) -> str:
        return self.digest()


class ResultCompletion(Protocol):
    """Pure in-process assembly after Core's one authoritative metric calculation.

    Heavy measurements and file reads precede the Store call. Completion uses
    the supplied original facts without I/O or another census/statistical pass.
    None retains terminal outcomes without claiming an available result document.
    """

    def __call__(
        self,
        *,
        batch: RegisteredBatch,
        outcomes: tuple[TrialOutcome, ...],
        metrics: tuple[CoreMetric, ...],
        reports: tuple[ReportRecord, ...],
        pbo: PboEstimate | None,
    ) -> BatchResultDocument | None: ...


class IngestResult(LabModel):
    batch_id: Sha256Hex
    metrics: tuple[CoreMetric, ...]
    reports: tuple[ReportRecord, ...]
    completed: Nanoseconds
    failed: Nanoseconds
    global_trial_count: Nanoseconds
    result_document: BatchResultDocument | None = Field(
        default=None, exclude_if=lambda value: value is None
    )


@dataclass(frozen=True, slots=True)
class LabIngestReceipt:
    """The original committed result and its own LAB_INGESTED audit coordinates."""

    result: IngestResult
    ingest_audit: AuditHead
    ingested_utc_ns: int
    outcomes_sha256: str


class BatchCursor(LabModel):
    """Stable registration order; stage/ingest events never change this position."""

    audit_sequence: Nanoseconds
    batch_id: Sha256Hex


class BatchProgress(LabModel):
    batch: RegisteredBatch
    cursor: BatchCursor
    stages: tuple[Literal["SPOOLED", "DONE", "RETIRED"], ...]
    result: IngestResult | None


@dataclass(frozen=True, slots=True)
class LabTrialOrigin:
    """Original committed lab evidence, not a SourceJournal/TRADE_COMPLETED event.

    ``event_id`` is the existing lab_trial_event primary key. The audit anchor and UTC
    timestamp belong to that batch's original LAB_INGESTED row, never today's audit head.
    """

    batch_id: str
    trial_ref: str
    event_id: str
    entry: RunEntry
    outcome: TrialOutcome
    ingest_audit: AuditHead
    ingested_utc_ns: int


@dataclass(frozen=True, slots=True)
class _OriginRow:
    event_id: str
    entry: RunEntry
    outcome_data: bytes | None
    audit: AuditHead
    timestamp: int
    remaining_bytes: int
    entry_data: bytes


@dataclass(slots=True)
class _PublicationCapture:
    batch: RegisteredBatch | None = None
    entry_data: bytes | None = None
    outcome_data: bytes | None = None
    records: list[tuple[int, str]] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class _PublicationIngest:
    audit: AuditHead
    timestamp: int
    outcomes_sha256: str
    result_data: bytes
    remaining_bytes: int


def _text(value: object) -> bytes:
    if type(value) is not str:
        raise RepositoryError("LAB_PERSISTED_TEXT_REQUIRED")
    return value.encode("utf-8")


def _origin_text(value: object, size: object, maximum: int) -> bytes:
    if type(size) is not int or size < 0:
        raise RepositoryError("LAB_ORIGIN_TEXT_SIZE_REQUIRED")
    if size > maximum:
        raise RepositoryError("LAB_ORIGIN_BYTE_LIMIT")
    data = _text(value)
    if len(data) != size:
        raise RepositoryError("LAB_ORIGIN_TEXT_SIZE_REQUIRED")
    return data


def _origin_row(writer: WriterConnection, batch_id: str, job: JobSpec, maximum: int) -> _OriginRow:
    rows = writer.query(
        "SELECT ev.event_id,length(CAST(ev.entry_json AS BLOB)),"
        "CASE WHEN length(CAST(ev.entry_json AS BLOB))<=? THEN ev.entry_json END,"
        "length(CAST(ev.outcome_json AS BLOB)),"
        "CASE WHEN length(CAST(ev.entry_json AS BLOB))+"
        "length(CAST(ev.outcome_json AS BLOB))<=? THEN ev.outcome_json END,"
        "ing.audit_seq,au.database_name,au.row_hash,au.ts_utc_ns "
        "FROM lab_ingest ing JOIN lab_trial_event ev ON ev.audit_seq=ing.audit_seq "
        "AND ev.trial_id=? JOIN audit_log au ON au.seq=ing.audit_seq "
        "WHERE ing.batch_id=? LIMIT 2",
        (maximum, maximum, trial_id(trial_key(job)), batch_id),
    )
    if not rows:
        raise RepositoryError("LAB_ORIGIN_NOT_COMMITTED")
    if len(rows) != 1:
        raise RepositoryError("LAB_ORIGIN_AMBIGUOUS")
    (
        identity,
        entry_size,
        entry_data,
        outcome_size,
        outcome_data,
        sequence,
        database,
        digest,
        stamp,
    ) = rows[0]
    if (
        type(identity) is not str
        or type(sequence) is not int
        or sequence <= 0
        or type(database) is not str
        or type(digest) is not str
        or type(stamp) is not int
        or stamp < 0
    ):
        raise RepositoryError("LAB_ORIGIN_AUDIT_ANCHOR_REQUIRED")
    raw_entry = _origin_text(entry_data, entry_size, maximum)
    remaining = maximum - len(raw_entry)
    raw_outcome = (
        None if outcome_size is None else _origin_text(outcome_data, outcome_size, remaining)
    )
    if raw_outcome is not None:
        remaining -= len(raw_outcome)
    entry = RunEntry.from_bytes(raw_entry)
    if entry.job != job:
        raise RepositoryError("LAB_ORIGIN_JOB_MISMATCH")
    return _OriginRow(
        identity,
        entry,
        raw_outcome,
        AuditHead(database, sequence, digest),
        stamp,
        remaining,
        raw_entry,
    )


def _origin_records(
    writer: WriterConnection,
    batch_id: str,
    job_sha256: str,
    *,
    max_records: int,
    max_bytes: int,
    check_budget: Callable[[], None],
    raw_records: list[tuple[int, str]] | None = None,
) -> tuple[LabRecord, ...]:
    records: list[LabRecord] = []
    cursor, remaining = -1, max_bytes
    while True:
        check_budget()
        limit = min(MAX_GRID_POINTS, max_records - len(records) + 1)
        sizes = writer.query(
            "SELECT sequence,length(CAST(record_json AS BLOB)) FROM lab_result_record "
            "WHERE batch_id=? AND job_sha256=? AND sequence>? ORDER BY sequence LIMIT ?",
            (batch_id, job_sha256, cursor, limit),
        )
        if not sizes:
            return tuple(records)
        page: list[tuple[int, int]] = []
        for sequence, size in sizes:
            if type(sequence) is not int or sequence <= cursor or type(size) is not int or size < 0:
                raise RepositoryError("LAB_ORIGIN_RECORD_RANGE_REQUIRED")
            page.append((sequence, size))
        if len(records) + len(page) > max_records:
            raise RepositoryError("LAB_ORIGIN_RECORD_LIMIT")
        if sum(size for _, size in page) > remaining:
            raise RepositoryError("LAB_ORIGIN_BYTE_LIMIT")
        check_budget()
        rows = writer.query(
            "SELECT sequence,CASE WHEN length(CAST(record_json AS BLOB))<=? "
            "THEN record_json END FROM lab_result_record WHERE batch_id=? "
            "AND job_sha256=? AND sequence>? AND sequence<=? ORDER BY sequence LIMIT ?",
            (remaining, batch_id, job_sha256, cursor, page[-1][0], len(page)),
        )
        if len(rows) != len(page):
            raise RepositoryError("LAB_ORIGIN_RECORDS_MISSING")
        for (sequence, size), row in zip(page, rows, strict=True):
            check_budget()
            if row[0] != sequence:
                raise RepositoryError("LAB_ORIGIN_RECORD_RANGE_REQUIRED")
            data = _origin_text(row[1], size, remaining)
            record = parse_record(data)
            if record.sequence != sequence:
                raise RepositoryError("LAB_ORIGIN_RECORD_RANGE_REQUIRED")
            records.append(record)
            if raw_records is not None:
                raw_records.append((sequence, _publication_text(data)))
            remaining -= len(data)
        cursor = page[-1][0]


def _publication_ingest(
    writer: WriterConnection,
    batch_id: str,
    cut: AuditHead,
    *,
    max_bytes: int,
    check_budget: Callable[[], None],
) -> _PublicationIngest | None:
    """Gate visibility on indexed ingest metadata before reading any lab body."""
    check_budget()
    rows = writer.query(
        "SELECT ing.audit_seq,au.database_name,au.row_hash,au.ts_utc_ns,au.action,"
        "au.input_ref,ing.outcomes_sha256,length(CAST(ing.result_json AS BLOB)),"
        "length(CAST(au.payload_json AS BLOB)) FROM lab_ingest ing "
        "JOIN audit_log au ON au.seq=ing.audit_seq "
        "WHERE ing.batch_id=? AND ing.audit_seq<=? LIMIT 1",
        (batch_id, cut.sequence),
    )
    check_budget()
    if not rows:
        return None
    sequence, database, row_hash, stamp, action, input_ref, digest, result_size, payload_size = (
        rows[0]
    )
    if (
        type(sequence) is not int
        or not 0 < sequence <= cut.sequence
        or database != "core.db"
        or type(row_hash) is not str
        or type(stamp) is not int
        or not 0 <= stamp <= INT64_MAX
        or action != "LAB_INGESTED"
        or input_ref != batch_id
        or type(digest) is not str
    ):
        raise RepositoryError("LAB_INGEST_RECEIPT_REQUIRED")
    if (
        type(result_size) is not int
        or result_size < 0
        or type(payload_size) is not int
        or payload_size < 0
    ):
        raise RepositoryError("LAB_ORIGIN_TEXT_SIZE_REQUIRED")
    if result_size + payload_size > max_bytes:
        raise RepositoryError("LAB_ORIGIN_BYTE_LIMIT")
    check_budget()
    bodies = writer.query(
        "SELECT CASE WHEN length(CAST(ing.result_json AS BLOB))+"
        "length(CAST(au.payload_json AS BLOB))<=? THEN ing.result_json END,"
        "CASE WHEN length(CAST(ing.result_json AS BLOB))+"
        "length(CAST(au.payload_json AS BLOB))<=? THEN au.payload_json END "
        "FROM lab_ingest ing JOIN audit_log au ON au.seq=ing.audit_seq "
        "WHERE ing.batch_id=? AND ing.audit_seq=? LIMIT 1",
        (max_bytes, max_bytes, batch_id, sequence),
    )
    if len(bodies) != 1:
        raise RepositoryError("LAB_INGEST_RECEIPT_REQUIRED")
    result_data = _origin_text(bodies[0][0], result_size, max_bytes)
    payload_data = _origin_text(bodies[0][1], payload_size, max_bytes - len(result_data))
    check_budget()
    result = IngestResult.from_bytes(result_data)
    payload = plain_object(loads_strict(payload_data))
    if (
        result.batch_id != batch_id
        or payload.get("batch_id") != batch_id
        or payload.get("outcomes_sha256") != digest
    ):
        raise RepositoryConflictError("LAB_INGEST_RECEIPT_CONFLICT")
    check_budget()
    return _PublicationIngest(
        AuditHead(database, sequence, row_hash),
        stamp,
        digest,
        result_data,
        max_bytes - result_size - payload_size,
    )


def _publication_text(data: bytes) -> str:
    """A raw field alone exceeding the original frame cannot be a complete reply."""
    if len(data) > MAX_FRAME_BYTES:
        raise RepositoryError("LAB_PUBLICATION_REPLY_FIELD_LIMIT")
    return data.decode("utf-8")


def _outcomes_digest(outcomes: tuple[TrialOutcome, ...]) -> str:
    # A completed outcome's original seal binds all its records. Failed outcomes bind the reason.
    identity = tuple(
        {"job": item.job.digest(), "seal": item.seal.sha256}
        if isinstance(item, TrialDelivery)
        else {"job": item.job.digest(), "outcome": item.outcome, "reason": item.reason}
        for item in outcomes
    )
    return hashlib.sha256(
        canonical_bytes(plain_object({"format": "lab-ingest-v1", "outcomes": identity}))
    ).hexdigest()


def _checked_outcomes(outcomes: tuple[TrialOutcome, ...]) -> tuple[TrialOutcome, ...]:
    if type(outcomes) is not tuple or not 0 < len(outcomes) <= MAX_GRID_POINTS:
        raise ValueError("a boundary delivery is a bounded immutable registered grid")
    checked: list[TrialOutcome] = []
    for item in outcomes:
        if isinstance(item, TrialDelivery):
            checked.append(TrialDelivery.model_validate(item))
        elif isinstance(item, FailedTrial):
            checked.append(FailedTrial.model_validate(item))
        else:
            raise TypeError("explicit sealed delivery or failed/aborted outcome required")
    return tuple(sorted(checked, key=lambda item: item.job.trial_ref))


def _count(writer: WriterConnection, family: str | None = None) -> int:
    rows = (
        writer.query("SELECT COUNT(*) FROM lab_trial")
        if family is None
        else writer.query("SELECT COUNT(*) FROM lab_trial WHERE family_sha256=?", (family,))
    )
    value = rows[0][0]
    if type(value) is not int:
        raise RepositoryError("LAB_TRIAL_COUNT_REQUIRED")
    return value


def _population(
    writer: WriterConnection,
    outcomes: tuple[TrialOutcome, ...],
    check_budget: Callable[[], None],
) -> TrialPopulation:
    """Full N and full historical variance with bounded pages, no bulk return-series census."""
    family = outcomes[0].job.experiment.rule_spec_sha256
    missing: set[str] = set()
    current = {
        trial_id(trial_key(item.job)): trial_statistics(item)
        for item in outcomes
        if isinstance(item, TrialDelivery)
    }
    for item in outcomes:
        identity = trial_id(trial_key(item.job))
        if not writer.query("SELECT trial_id FROM lab_trial WHERE trial_id=?", (identity,)):
            missing.add(identity)
    total, grouped = SharpeAccumulator(), SharpeAccumulator()

    def add(stats: TrialStatistics) -> None:
        moments = raw_moments(stats.returns)
        if moments is not None and moments.sharpe is not None:
            total.add(moments.sharpe)
            if stats.family_sha256 == family:
                grouped.add(moments.sharpe)

    cursor = ""
    while True:
        check_budget()
        page = writer.query(
            "SELECT ev.event_id,ev.statistics_json FROM lab_trial_event ev WHERE ev.event_id>? "
            "AND ev.statistics_json IS NOT NULL AND NOT EXISTS(SELECT 1 FROM lab_trial_event newer "
            "WHERE newer.trial_id=ev.trial_id AND newer.statistics_json IS NOT NULL AND "
            "(newer.audit_seq>ev.audit_seq OR (newer.audit_seq=ev.audit_seq AND "
            "newer.event_id>ev.event_id))) ORDER BY ev.event_id LIMIT ?",
            (cursor, MAX_GRID_POINTS),
        )
        if not page:
            break
        for row in page:
            stats = TrialStatistics.from_bytes(_text(row[1]))
            if stats.trial_id not in current:
                add(stats)
        cursor = _text(page[-1][0]).decode("utf-8")
    for stats in current.values():
        add(stats)
    return TrialPopulation(
        family_sha256=family,
        family_trials=_count(writer, family) + len(missing),
        global_trials=_count(writer) + len(missing),
        family_variance=grouped.variance(),
        global_variance=total.variance(),
    )


def _batch(writer: WriterConnection, batch_id: str) -> RegisteredBatch:
    rows = writer.query("SELECT batch_json FROM lab_batch WHERE batch_id=?", (batch_id,))
    if not rows:
        raise RepositoryError("LAB_UNREGISTERED_BATCH")
    return RegisteredBatch.from_bytes(_text(rows[0][0]))


def _result(writer: WriterConnection, batch_id: str) -> IngestResult | None:
    rows = writer.query("SELECT result_json FROM lab_ingest WHERE batch_id=?", (batch_id,))
    return None if not rows else IngestResult.from_bytes(_text(rows[0][0]))


def _validate_ingest_cut(through_audit: AuditHead) -> None:
    if (
        type(through_audit) is not AuditHead
        or through_audit.database_name != "core.db"
        or type(through_audit.sequence) is not int
        or not 0 <= through_audit.sequence <= INT64_MAX
        or type(through_audit.row_hash) is not str
    ):
        raise RepositoryError("LAB_INGEST_AUDIT_CUT_REFUSED")


def _require_ingest_cut(writer: WriterConnection, audit: AuditLog, cut: AuditHead) -> None:
    if audit.database_name != "core.db":
        raise RepositoryError("LAB_INGEST_CORE_AUDIT_REQUIRED")
    verified = audit.verify_new()
    anchor = (
        [(GENESIS_HASH,)]
        if cut.sequence == 0
        else writer.query("SELECT row_hash FROM audit_log WHERE seq=? LIMIT 1", (cut.sequence,))
    )
    if cut.sequence > verified.sequence or anchor != [(cut.row_hash,)]:
        raise RepositoryError("LAB_INGEST_AUDIT_CUT_REFUSED")


def _require_result_document(
    batch_id: str,
    source: RegistrationSource | None,
    outcomes: tuple[TrialOutcome, ...],
    document: BatchResultDocument | None,
) -> None:
    if document is not None:
        document.require_inputs(batch_id=batch_id, source=source, outcomes=outcomes)


def _replay_result(
    writer: WriterConnection,
    batch_id: str,
    outcomes_sha256: str,
    result_document: BatchResultDocument | None,
    *,
    result_completion: ResultCompletion | None = None,
) -> IngestResult | None:
    prior = writer.query("SELECT outcomes_sha256 FROM lab_ingest WHERE batch_id=?", (batch_id,))
    if not prior:
        return None
    if prior[0][0] != outcomes_sha256:
        raise RepositoryConflictError("LAB_COMMITTED_OUTCOME_CONFLICT")
    result = _result(writer, batch_id)
    if result is None:
        raise RepositoryError("LAB_COMMITTED_RESULT_MISSING")
    if result_completion is None and result.result_document != result_document:
        raise RepositoryConflictError("LAB_COMMITTED_DOCUMENT_CONFLICT")
    return result


def _progress(writer: WriterConnection, batch_id: str) -> BatchProgress:
    identity = writer.query("SELECT audit_seq FROM lab_batch WHERE batch_id=?", (batch_id,))
    if not identity or type(identity[0][0]) is not int:
        raise RepositoryError("LAB_UNREGISTERED_BATCH")
    stage_rows = writer.query(
        "SELECT stage FROM lab_batch_event WHERE batch_id=? ORDER BY audit_seq", (batch_id,)
    )
    if any(item[0] not in {"SPOOLED", "DONE", "RETIRED"} for item in stage_rows):
        raise RepositoryError("LAB_STAGE_REFUSED")
    stages = tuple(cast("Literal['SPOOLED', 'DONE', 'RETIRED']", item[0]) for item in stage_rows)
    return BatchProgress(
        batch=_batch(writer, batch_id),
        cursor=BatchCursor(audit_sequence=identity[0][0], batch_id=batch_id),
        stages=stages,
        result=_result(writer, batch_id),
    )


def _require_cursor(writer: WriterConnection, cursor: BatchCursor | None) -> None:
    if cursor is None:
        return
    rows = writer.query("SELECT audit_seq FROM lab_batch WHERE batch_id=?", (cursor.batch_id,))
    if not rows or rows[0][0] != cursor.audit_sequence:
        raise RepositoryError("LAB_BATCH_CURSOR_REFUSED")


def _insert_trial(
    writer: WriterConnection, entry: RunEntry | ResearchImport, audit_seq: int
) -> None:
    key = counted_trial(entry)
    writer.execute(
        "INSERT INTO lab_trial(trial_id,key_json,family_sha256,audit_seq) VALUES(?,?,?,?) "
        "ON CONFLICT(trial_id) DO NOTHING",
        (trial_id(key), key.canonical_bytes().decode("ascii"), key.rule_spec_sha256, audit_seq),
    )


def _run_entry(outcome: TrialOutcome) -> RunEntry:
    if isinstance(outcome, TrialDelivery):
        return RunEntry(kind="RUN_COMPLETED", job=outcome.job, seal_sha256=outcome.seal.sha256)
    kind: Literal["RUN_FAILED", "RUN_ABORTED"] = (
        "RUN_FAILED" if outcome.outcome == "FAILED" else "RUN_ABORTED"
    )
    return RunEntry(kind=kind, job=outcome.job, seal_sha256=None)


class LabRepository:
    """Core-owned append-only lab repository; no worker is handed this object."""

    def __init__(
        self, owner: WriterThread, *, check_budget: Callable[[], None] | None = None
    ) -> None:
        self.owner = owner
        self._check_budget: Callable[[], None] = (
            (lambda: None) if check_budget is None else check_budget
        )

    def register(self, batch: RegisteredBatch) -> RegisteredBatch:
        return self._register(batch, maximum_jobs_per_day=None, admission_check=None)

    def register_ai_proposal(
        self,
        batch: RegisteredBatch,
        *,
        maximum_jobs_per_day: int,
        check_budget: Callable[[], None] | None = None,
    ) -> RegisteredBatch:
        """Charge actual new jobs in the same FULL that admits the original batch.

        The configured BT15 key is lab.ai.max_jobs_per_day. Existing batch replay
        precedes the quota, so retries/recovery neither spend nor invent jobs.
        """
        if type(maximum_jobs_per_day) is not int or not 0 <= maximum_jobs_per_day <= INT64_MAX:
            raise ValueError("LAB_AI_CONFIGURED_DAILY_JOB_LIMIT_REQUIRED")
        if batch.registration.experiment.origin is not Origin.AI_PROPOSAL:
            raise RepositoryError("LAB_AI_PROPOSAL_ORIGIN_REQUIRED")
        return self._register(
            batch, maximum_jobs_per_day=maximum_jobs_per_day, admission_check=check_budget
        )

    def _ai_quota(
        self,
        writer: WriterConnection,
        batch: RegisteredBatch,
        maximum: int,
        audit_sequence: int,
        admission_check: Callable[[], None] | None,
    ) -> None:
        # Use the actual LAB_REGISTERED timestamp already authored in this FULL,
        # rather than a second wall-clock read that could cross midnight.
        def check() -> None:
            self._check_budget()
            if admission_check is not None:
                admission_check()

        with writer.read_budget(check):
            stamp = writer.query("SELECT ts_utc_ns FROM audit_log WHERE seq=?", (audit_sequence,))[
                0
            ][0]
            if type(stamp) is not int or stamp < 0:
                raise RepositoryError("LAB_AI_REGISTRATION_TIMESTAMP_REQUIRED")
            day_ns = SECONDS_PER_DAY * NS_PER_S
            start = stamp // day_ns * day_ns
            end = min(INT64_MAX, start + day_ns - 1)
            rows = writer.query(
                "SELECT COALESCE(SUM(json_array_length(b.batch_json,'$.jobs')),0) "
                "FROM lab_batch b JOIN lab_registration r "
                "ON r.experiment_ref=b.experiment_ref JOIN audit_log a ON a.seq=b.audit_seq "
                "WHERE a.ts_utc_ns>=? AND a.ts_utc_ns<=? "
                "AND json_extract(r.registration_json,'$.experiment.origin')=?",
                (start, end, Origin.AI_PROPOSAL.value),
            )
            used = rows[0][0]
            if type(used) is not int or used < 0:
                raise RepositoryError("LAB_AI_REGISTERED_JOB_COUNT_REQUIRED")
            if used + len(batch.jobs) > maximum:
                raise RepositoryError("LAB_AI_DAILY_JOB_QUOTA")

    def _register(
        self,
        batch: RegisteredBatch,
        *,
        maximum_jobs_per_day: int | None,
        admission_check: Callable[[], None] | None,
    ) -> RegisteredBatch:
        batch = RegisteredBatch.model_validate(batch)
        batch.registration.require_jobs(batch.jobs)
        if any(
            job.context.book not in {RiskBook.BACKTEST, RiskBook.SIMULATION} for job in batch.jobs
        ):
            raise RepositoryError("LAB_BACKTEST_SIMULATION_ONLY")

        def operation(writer: WriterConnection) -> RegisteredBatch:
            require_full(writer)
            with writer.transaction():
                existing = writer.query(
                    "SELECT registration_json FROM lab_registration WHERE experiment_ref=?",
                    (batch.registration.experiment.experiment_ref,),
                )
                registration_text = batch.registration.canonical_bytes().decode("ascii")
                if existing and existing[0][0] != registration_text:
                    raise RepositoryConflictError("LAB_REGISTRATION_ID_CONFLICT")
                prior = writer.query(
                    "SELECT batch_id FROM lab_batch WHERE batch_id=?", (batch.batch_id,)
                )
                if prior:
                    return batch
                audit = AuditLog(writer, self.owner.clock).append_pending(
                    "LAB_REGISTERED",
                    {"batch_id": batch.batch_id},
                    _CONTEXT,
                    input_ref=batch.registration.experiment.experiment_ref,
                )
                if maximum_jobs_per_day is not None:
                    self._ai_quota(
                        writer, batch, maximum_jobs_per_day, audit.sequence, admission_check
                    )
                if not existing:
                    writer.execute(
                        "INSERT INTO lab_registration(experiment_ref,registration_json,audit_seq) "
                        "VALUES(?,?,?)",
                        (
                            batch.registration.experiment.experiment_ref,
                            registration_text,
                            audit.sequence,
                        ),
                    )
                writer.execute(
                    "INSERT INTO lab_batch(batch_id,experiment_ref,batch_json,audit_seq) "
                    "VALUES(?,?,?,?)",
                    (
                        batch.batch_id,
                        batch.registration.experiment.experiment_ref,
                        batch.canonical_bytes().decode("ascii"),
                        audit.sequence,
                    ),
                )
            return batch

        return self.owner.call(operation)

    def ingest(
        self,
        batch_id: str,
        outcomes: tuple[TrialOutcome, ...],
        *,
        before_commit: Callable[[], None] | None = None,
        result_document: BatchResultDocument | None = None,
        result_completion: ResultCompletion | None = None,
    ) -> IngestResult:
        """One atomic result/audit/ledger transaction; replay returns the committed result."""
        if result_document is not None and result_completion is not None:
            raise ValueError("LAB_RESULT_DOCUMENT_COMPLETION_CONFLICT")
        ordered = _checked_outcomes(outcomes)
        digest = _outcomes_digest(ordered)

        def operation(writer: WriterConnection) -> IngestResult:
            require_full(writer)
            with writer.transaction():
                document = result_document
                batch = _batch(writer, batch_id)
                batch.registration.require_jobs(tuple(item.job for item in ordered))
                if tuple(sorted(item.job.digest() for item in ordered)) != tuple(
                    sorted(job.digest() for job in batch.jobs)
                ):
                    raise RepositoryConflictError("LAB_JOB_CONTEXT_MISMATCH")
                for outcome in ordered:
                    if isinstance(outcome, TrialDelivery):
                        verdict = ingest_verdict(batch.registration, outcome)
                        if verdict is not IngestCode.ACCEPT:
                            raise RepositoryError("LAB_" + verdict.value)
                _require_result_document(batch_id, batch.source, ordered, document)
                replayed = _replay_result(
                    writer, batch_id, digest, document, result_completion=result_completion
                )
                if replayed is not None:
                    return replayed
                entries = tuple(_run_entry(item) for item in ordered)
                population = _population(writer, ordered, self._check_budget)
                metrics, pbo = core_metrics_with_pbo(
                    ordered, entries, (), batch.policy, population=population
                )
                reports = tuple(
                    core_report(item, metric)
                    for item, metric in zip(ordered, metrics, strict=True)
                    if isinstance(item, TrialDelivery)
                )
                if result_completion is not None:
                    self._check_budget()
                    document = result_completion(
                        batch=batch, outcomes=ordered, metrics=metrics, reports=reports, pbo=pbo
                    )
                    self._check_budget()
                    _require_result_document(batch_id, batch.source, ordered, document)
                    self._check_budget()
                total = metrics[0].global_trials
                result = IngestResult(
                    batch_id=batch_id,
                    metrics=metrics,
                    reports=reports,
                    completed=sum(isinstance(x, TrialDelivery) for x in ordered),
                    failed=sum(not isinstance(x, TrialDelivery) for x in ordered),
                    global_trial_count=total,
                    result_document=document,
                )
                audit = AuditLog(writer, self.owner.clock).append_pending(
                    "LAB_INGESTED",
                    {
                        "batch_id": batch_id,
                        "outcomes_sha256": digest,
                        "trial_count": total,
                        **(
                            {}
                            if document is None
                            else {"result_document_sha256": document.digest()}
                        ),
                    },
                    _CONTEXT,
                    input_ref=batch_id,
                )
                writer.execute(
                    "INSERT INTO lab_ingest(batch_id,outcomes_sha256,result_json,audit_seq) "
                    "VALUES(?,?,?,?)",
                    (batch_id, digest, result.canonical_bytes().decode("ascii"), audit.sequence),
                )
                for outcome, entry in zip(ordered, entries, strict=True):
                    _insert_trial(writer, entry, audit.sequence)
                    stats = (
                        trial_statistics(outcome) if isinstance(outcome, TrialDelivery) else None
                    )
                    writer.execute(
                        "INSERT INTO lab_trial_event(event_id,trial_id,entry_json,outcome_json,"
                        "statistics_json,audit_seq) VALUES(?,?,?,?,?,?)",
                        (
                            batch_id + ":" + outcome.job.digest(),
                            trial_id(counted_trial(entry)),
                            entry.canonical_bytes().decode("ascii"),
                            None
                            if isinstance(outcome, TrialDelivery)
                            else outcome.canonical_bytes().decode("ascii"),
                            None if stats is None else stats.canonical_bytes().decode("ascii"),
                            audit.sequence,
                        ),
                    )
                    if isinstance(outcome, TrialDelivery):
                        writer.executemany(
                            "INSERT INTO lab_result_record(batch_id,job_sha256,sequence,"
                            "record_json) "
                            "VALUES(?,?,?,?)",
                            tuple(
                                (
                                    batch_id,
                                    outcome.job.digest(),
                                    row.sequence,
                                    row.canonical_bytes().decode("ascii"),
                                )
                                for row in outcome.records
                            ),
                        )
                if before_commit is not None:
                    before_commit()
            return result

        return self.owner.call(operation)

    def import_research(self, entry: ResearchImport) -> int:
        checked = ResearchImport.model_validate(entry)

        def operation(writer: WriterConnection) -> int:
            require_full(writer)
            with writer.transaction():
                event_id = "research:" + checked.digest()
                if not writer.query(
                    "SELECT event_id FROM lab_trial_event WHERE event_id=?", (event_id,)
                ):
                    audit = AuditLog(writer, self.owner.clock).append_pending(
                        "LAB_RESEARCH_IMPORTED",
                        {"research": checked.research_ref},
                        _CONTEXT,
                    )
                    _insert_trial(writer, checked, audit.sequence)
                    writer.execute(
                        "INSERT INTO lab_trial_event(event_id,trial_id,entry_json,outcome_json,"
                        "statistics_json,audit_seq) VALUES(?,?,?,NULL,NULL,?)",
                        (
                            event_id,
                            trial_id(checked.trial),
                            checked.canonical_bytes().decode("ascii"),
                            audit.sequence,
                        ),
                    )
                return _count(writer)

        return self.owner.call(operation)

    def stage(self, batch_id: str, stage: Literal["SPOOLED", "DONE", "RETIRED"]) -> None:
        if stage not in {"SPOOLED", "DONE", "RETIRED"}:
            raise RepositoryError("LAB_STAGE_REFUSED")

        def operation(writer: WriterConnection) -> None:
            require_full(writer)
            with writer.transaction():
                _batch(writer, batch_id)
                if stage in {"DONE", "RETIRED"} and _result(writer, batch_id) is None:
                    raise RepositoryError("LAB_RESULT_REQUIRED_BEFORE_DONE")
                if stage == "RETIRED" and not writer.query(
                    "SELECT stage FROM lab_batch_event WHERE batch_id=? AND stage='DONE'",
                    (batch_id,),
                ):
                    raise RepositoryError("LAB_DONE_REQUIRED_BEFORE_RETIRED")
                if not writer.query(
                    "SELECT stage FROM lab_batch_event WHERE batch_id=? AND stage=?",
                    (batch_id, stage),
                ):
                    audit = AuditLog(writer, self.owner.clock).append_pending(
                        "LAB_BATCH_STAGE",
                        {"batch_id": batch_id, "stage": stage},
                        _CONTEXT,
                    )
                    writer.execute(
                        "INSERT INTO lab_batch_event(batch_id,stage,audit_seq) VALUES(?,?,?)",
                        (batch_id, stage, audit.sequence),
                    )

        self.owner.call(operation)

    def progress(
        self,
        *,
        limit: int = MAX_GRID_POINTS,
        pending_only: bool = False,
        after: BatchCursor | None = None,
        through: BatchCursor | None = None,
    ) -> tuple[BatchProgress, ...]:
        if type(limit) is not int or not 0 < limit <= MAX_GRID_POINTS:
            raise ValueError("lab progress page lies within the grid allocation bound")
        lower = None if after is None else BatchCursor.model_validate(after)
        upper = None if through is None else BatchCursor.model_validate(through)

        def operation(writer: WriterConnection) -> tuple[BatchProgress, ...]:
            self.check_budget()
            _require_cursor(writer, lower)
            _require_cursor(writer, upper)
            if (
                lower is not None
                and upper is not None
                and (lower.audit_sequence, lower.batch_id) > (upper.audit_sequence, upper.batch_id)
            ):
                raise RepositoryError("LAB_BATCH_CURSOR_RANGE_REFUSED")
            result = []
            rows = writer.query(
                "SELECT batch_id FROM lab_batch WHERE (audit_seq,batch_id)>(?,?) "
                "AND (audit_seq,batch_id)<=(?,?) AND (?=0 OR NOT EXISTS(SELECT 1 FROM "
                "lab_batch_event ev WHERE ev.batch_id=lab_batch.batch_id AND ev.stage='RETIRED')) "
                "ORDER BY audit_seq,batch_id LIMIT ?",
                (
                    0 if lower is None else lower.audit_sequence,
                    "" if lower is None else lower.batch_id,
                    INT64_MAX if upper is None else upper.audit_sequence,
                    "f" * 64 if upper is None else upper.batch_id,
                    int(pending_only),
                    limit,
                ),
            )
            for row in rows:
                batch_id = str(row[0])
                result.append(_progress(writer, batch_id))
            return tuple(result)

        return self.owner.call(operation)

    def recovery_boundary(self) -> BatchCursor | None:
        """Fix the finite registration range before recovery does any spool I/O."""

        def operation(writer: WriterConnection) -> BatchCursor | None:
            self.check_budget()
            rows = writer.query(
                "SELECT audit_seq,batch_id FROM lab_batch "
                "ORDER BY audit_seq DESC,batch_id DESC LIMIT 1"
            )
            if not rows:
                return None
            sequence, identity = rows[0]
            if type(sequence) is not int or type(identity) is not str:
                raise RepositoryError("LAB_BATCH_CURSOR_REQUIRED")
            return BatchCursor(audit_sequence=sequence, batch_id=identity)

        return self.owner.call(operation)

    def recovery_boundary_at_cut(self, *, through_audit: AuditHead) -> BatchCursor | None:
        """Return the last original registration visible at a verified Core audit prefix.

        Later registrations and unrelated commits cannot grow this finite history range.
        The cursor is an existing registration identity, never a synthetic upper bound.
        """
        _validate_ingest_cut(through_audit)

        def operation(writer: WriterConnection) -> BatchCursor | None:
            self.check_budget()
            audit = AuditLog(writer, self.owner.clock, abort_check=self._check_budget)
            _require_ingest_cut(writer, audit, through_audit)
            rows = writer.query(
                "SELECT audit_seq,batch_id FROM lab_batch WHERE audit_seq<=? "
                "ORDER BY audit_seq DESC,batch_id DESC LIMIT 1",
                (through_audit.sequence,),
            )
            self.check_budget()
            if not rows:
                return None
            sequence, identity = rows[0]
            if type(sequence) is not int or type(identity) is not str:
                raise RepositoryError("LAB_BATCH_CURSOR_REQUIRED")
            return BatchCursor(audit_sequence=sequence, batch_id=identity)

        return self.owner.call(operation)

    def check_budget(self) -> None:
        self._check_budget()

    def get(self, batch_id: str) -> BatchProgress:
        return self.owner.call(lambda writer: _progress(writer, batch_id))

    def ingest_at_cut(self, batch_id: str, *, through_audit: AuditHead) -> LabIngestReceipt | None:
        """Read original ingest evidence visible at this verified Core audit prefix.

        Registration cursors only enumerate batches. Visibility is determined by the
        original LAB_INGESTED sequence, independent of later unrelated commits.
        No report, metrics, gate or current population is recalculated.
        """
        _validate_ingest_cut(through_audit)

        def operation(writer: WriterConnection) -> LabIngestReceipt | None:
            self.check_budget()
            audit = AuditLog(writer, self.owner.clock, abort_check=self._check_budget)
            _require_ingest_cut(writer, audit, through_audit)
            rows = writer.query(
                "SELECT ing.result_json,ing.outcomes_sha256,ing.audit_seq,au.database_name,"
                "au.row_hash,au.ts_utc_ns,au.action,au.input_ref FROM lab_ingest ing "
                "JOIN audit_log au ON au.seq=ing.audit_seq "
                "WHERE ing.batch_id=? AND ing.audit_seq<=? LIMIT 1",
                (batch_id, through_audit.sequence),
            )
            self.check_budget()
            if not rows:
                return None
            text, digest, sequence, database, row_hash, timestamp, action, input_ref = rows[0]
            if (
                type(digest) is not str
                or type(sequence) is not int
                or sequence <= 0
                or database != "core.db"
                or type(row_hash) is not str
                or type(timestamp) is not int
                or not 0 <= timestamp <= INT64_MAX
                or action != "LAB_INGESTED"
                or input_ref != batch_id
            ):
                raise RepositoryError("LAB_INGEST_RECEIPT_REQUIRED")
            result = IngestResult.from_bytes(_text(text))
            payload = audit.payload(sequence)
            if (
                result.batch_id != batch_id
                or payload.get("batch_id") != batch_id
                or payload.get("outcomes_sha256") != digest
            ):
                raise RepositoryConflictError("LAB_INGEST_RECEIPT_CONFLICT")
            self.check_budget()
            return LabIngestReceipt(
                result, AuditHead(database, sequence, row_hash), timestamp, digest
            )

        return self.owner.call(operation)

    def read_publication(
        self,
        batch_id: str,
        trial_ref: str,
        *,
        through_audit: AuditHead,
        max_source_bytes: int,
        max_records: int,
        deadline_ns: int,
    ) -> LabPublicationV1 | None:
        """Read original raw publication DATA in one bounded existing owner job.

        Source allocations are independent native caller inputs. Successful
        source reading does not admit the final Core encoded response size.
        """
        _validate_ingest_cut(through_audit)
        query = LabPublicationRead(
            batch_id=batch_id,
            trial_ref=trial_ref,
            cut_sequence=through_audit.sequence,
            cut_hash=through_audit.row_hash,
        )
        if (
            type(max_source_bytes) is not int
            or max_source_bytes <= 0
            or type(max_records) is not int
            or max_records < 0
        ):
            raise ValueError("LAB_PUBLICATION_ALLOCATIONS_REQUIRED")
        if type(deadline_ns) is not int or deadline_ns < 0:
            raise ValueError("LAB_PUBLICATION_ORIGINAL_DEADLINE_REQUIRED")

        checking_repository_budget = False

        def deadline_only() -> int:
            now = self.owner.clock.monotonic_ns()
            if type(now) is not int or now < 0 or now >= deadline_ns:
                raise TimeoutError("LAB_PUBLICATION_ORIGINAL_DEADLINE_ENDED")
            return now

        def deadline_check() -> int:
            nonlocal checking_repository_budget
            if checking_repository_budget:
                return deadline_only()
            checking_repository_budget = True
            try:
                self.check_budget()
                return deadline_only()
            finally:
                checking_repository_budget = False

        now = deadline_check()

        def operation(writer: WriterConnection) -> LabPublicationV1 | None:
            if not self.owner.audit_connection_is_owned(writer):
                raise RepositoryError("LAB_PUBLICATION_WRITER_NOT_OWNED")

            def check() -> None:
                writer.check_read_budget()
                deadline_check()

            def physical_check() -> None:
                deadline_check()

            check()
            budget = (
                writer.narrow_read_budget(physical_check)
                if writer._active_read_budget() is not None  # noqa: SLF001 -- Retain the actual physical caller lease.
                else writer.read_budget(physical_check)
            )
            with budget:
                result = self._read_publication(
                    writer,
                    query,
                    through_audit=through_audit,
                    max_source_bytes=max_source_bytes,
                    max_records=max_records,
                    check_budget=check,
                )
                check()
                return result

        remaining_ms = (deadline_ns - now + NS_PER_MS - 1) // NS_PER_MS
        result = self.owner.call(operation, wait_timeout_ms=remaining_ms)
        deadline_check()
        return result

    def _read_publication(
        self,
        writer: WriterConnection,
        query: LabPublicationRead,
        *,
        through_audit: AuditHead,
        max_source_bytes: int,
        max_records: int,
        check_budget: Callable[[], None],
    ) -> LabPublicationV1 | None:
        check_budget()
        audit = AuditLog(writer, self.owner.clock, abort_check=check_budget)
        _require_ingest_cut(writer, audit, through_audit)
        stored = _publication_ingest(
            writer,
            query.batch_id,
            through_audit,
            max_bytes=max_source_bytes,
            check_budget=check_budget,
        )
        if stored is None:
            return None
        capture = _PublicationCapture()
        origin = self._origin_read(
            writer,
            query.batch_id,
            query.trial_ref,
            max_records=max_records,
            max_bytes=stored.remaining_bytes,
            check_budget=check_budget,
            capture=capture,
        )
        if origin.ingest_audit != stored.audit or origin.ingested_utc_ns != stored.timestamp:
            raise RepositoryConflictError("LAB_PUBLICATION_ORIGIN_CONFLICT")
        if capture.batch is None or capture.entry_data is None:
            raise RepositoryError("LAB_PUBLICATION_SOURCE_REQUIRED")
        source = capture.batch.source
        records: list[LabPublicationRecord] = []
        for sequence, text in capture.records:
            check_budget()
            records.append(LabPublicationRecord(sequence=sequence, record_json=text))
        check_budget()
        publication = LabPublicationV1(
            batch_id=origin.batch_id,
            trial_ref=origin.trial_ref,
            trial_id=trial_id(trial_key(origin.entry.job)),
            event_id=origin.event_id,
            job_sha256=origin.entry.job.digest(),
            ingest_sequence=stored.audit.sequence,
            ingest_hash=stored.audit.row_hash,
            ingested_utc_ns=stored.timestamp,
            cut_sequence=through_audit.sequence,
            cut_hash=through_audit.row_hash,
            outcomes_sha256=stored.outcomes_sha256,
            entry_json=_publication_text(capture.entry_data),
            outcome_json=None
            if capture.outcome_data is None
            else _publication_text(capture.outcome_data),
            result_json=_publication_text(stored.result_data),
            seal_sha256=origin.entry.seal_sha256,
            book=origin.entry.job.context.book,
            source_kind=None if source is None else source.kind,
            source_ref=None if source is None else source.ref,
            source_document_json=None if source is None else source.document_json,
            source_sha256=None if source is None else source.sha256,
            records=tuple(records),
        )
        check_budget()
        return publication

    def _origin_read(
        self,
        writer: WriterConnection,
        batch_id: str,
        trial_ref: str,
        *,
        max_records: int,
        max_bytes: int,
        check_budget: Callable[[], None],
        capture: _PublicationCapture | None = None,
    ) -> LabTrialOrigin:
        """The original one decoder/body, shared by native and same-FULL reads."""
        check_budget()
        rows = writer.query(
            "SELECT length(CAST(batch_json AS BLOB)),"
            "CASE WHEN length(CAST(batch_json AS BLOB))<=? THEN batch_json END "
            "FROM lab_batch WHERE batch_id=? LIMIT 1",
            (max_bytes, batch_id),
        )
        if not rows:
            raise RepositoryError("LAB_UNREGISTERED_BATCH")
        raw_batch = _origin_text(rows[0][1], rows[0][0], max_bytes)
        batch = RegisteredBatch.from_bytes(raw_batch)
        if capture is not None:
            capture.batch = batch
        job = next((item for item in batch.jobs if item.trial_ref == trial_ref), None)
        if job is None:
            raise RepositoryError("LAB_ORIGIN_JOB_REQUIRED")
        check_budget()
        stored = _origin_row(writer, batch_id, job, max_bytes - len(raw_batch))
        if capture is not None:
            capture.entry_data = stored.entry_data
            capture.outcome_data = stored.outcome_data
        if stored.entry.kind == "RUN_COMPLETED":
            if stored.outcome_data is not None or stored.entry.seal_sha256 is None:
                raise RepositoryError("LAB_ORIGIN_COMPLETED_ENVELOPE_REQUIRED")
            if capture is None:
                records = _origin_records(
                    writer,
                    batch_id,
                    job.digest(),
                    max_records=max_records,
                    max_bytes=stored.remaining_bytes,
                    check_budget=check_budget,
                )
            else:
                records = _origin_records(
                    writer,
                    batch_id,
                    job.digest(),
                    max_records=max_records,
                    max_bytes=stored.remaining_bytes,
                    check_budget=check_budget,
                    raw_records=capture.records,
                )
            manifest = RunManifest.for_job(job)
            seal = RunSeal.build(job, manifest, records)
            if seal.sha256 != stored.entry.seal_sha256:
                raise RepositoryError("LAB_ORIGIN_SEAL_MISMATCH")
            outcome: TrialOutcome = TrialDelivery(
                job=job, manifest=manifest, records=records, seal=seal
            )
        else:
            if stored.outcome_data is None:
                raise RepositoryError("LAB_ORIGIN_OUTCOME_REQUIRED")
            outcome = FailedTrial.from_bytes(stored.outcome_data)
            if outcome.job != job or _run_entry(outcome) != stored.entry:
                raise RepositoryError("LAB_ORIGIN_JOB_MISMATCH")
        check_budget()
        return LabTrialOrigin(
            batch_id,
            trial_ref,
            stored.event_id,
            stored.entry,
            outcome,
            stored.audit,
            stored.timestamp,
        )

    def origin_for(
        self, batch_id: str, trial_ref: str, *, max_records: int, max_bytes: int
    ) -> LabTrialOrigin:
        """Read a bounded original outcome after spool retirement and Core restart.

        The byte allocation covers stored batch/entry/outcome/record payloads. Metadata and
        rows are read through this repository's existing Store writer; nothing is appended.
        A completed envelope is reconstructed only from its persisted facts and original
        seal hash. No current statistics, global trial count, clock or audit head is read.
        """
        if (
            type(max_records) is not int
            or max_records < 0
            or type(max_bytes) is not int
            or max_bytes <= 0
        ):
            raise ValueError("LAB_ORIGIN_ALLOCATIONS_REQUIRED")

        return self.owner.call(
            lambda writer: self._origin_read(
                writer,
                batch_id,
                trial_ref,
                max_records=max_records,
                max_bytes=max_bytes,
                check_budget=self.check_budget,
            )
        )

    def origin_for_pending(
        self,
        writer: WriterConnection,
        batch_id: str,
        trial_ref: str,
        *,
        max_records: int,
        max_bytes: int,
        deadline_ns: int,
    ) -> LabTrialOrigin:
        """Read the original outcome inside the caller's owned FULL and deadline.

        No job, transaction, source or timestamp is created. The existing read
        lease stays installed, and the original decoder/allocations are shared
        with origin_for rather than reconstructed from a gate artifact.
        """
        if type(deadline_ns) is not int or deadline_ns < 0:
            raise ValueError("LAB_ORIGIN_ORIGINAL_DEADLINE_REQUIRED")
        if (
            type(max_records) is not int
            or max_records < 0
            or type(max_bytes) is not int
            or max_bytes <= 0
        ):
            raise ValueError("LAB_ORIGIN_ALLOCATIONS_REQUIRED")

        checking_repository_budget = False

        def deadline_only() -> None:
            if self.owner.clock.monotonic_ns() >= deadline_ns:
                raise TimeoutError("LAB_ORIGIN_ORIGINAL_DEADLINE_ENDED")

        def deadline_check() -> None:
            nonlocal checking_repository_budget
            if checking_repository_budget:
                deadline_only()
                return
            checking_repository_budget = True
            try:
                self.check_budget()
                deadline_only()
            finally:
                checking_repository_budget = False

        def check() -> None:
            writer.check_read_budget()
            deadline_check()

        deadline_check()
        if not self.owner.audit_connection_is_owned(writer):
            raise RepositoryError("LAB_ORIGIN_WRITER_NOT_OWNED")
        require_full(writer)
        if not writer.transaction_active:
            raise RepositoryError("LAB_ORIGIN_CALLER_FULL_TRANSACTION_REQUIRED")
        budget = (
            writer.narrow_read_budget(deadline_check)
            if writer._active_read_budget() is not None  # noqa: SLF001 -- Retain the caller's actual physical read lease.
            else writer.read_budget(deadline_check)
        )
        with budget:
            result = self._origin_read(
                writer,
                batch_id,
                trial_ref,
                max_records=max_records,
                max_bytes=max_bytes,
                check_budget=check,
            )
            check()
            return result

    def trial_keys(self) -> tuple[TrialKey, ...]:
        return self.owner.call(
            lambda writer: tuple(
                TrialKey.from_bytes(_text(row[0]))
                for row in writer.query("SELECT key_json FROM lab_trial ORDER BY trial_id")
            )
        )
