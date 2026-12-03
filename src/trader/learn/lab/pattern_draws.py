"""Read original P12 financial evidence without inventing a matched-pattern source.

The committed trial's scalar return series and baseline p-value do not retain its
episode identities, matched strata or original risk denominator. They cannot be
upgraded into PatternCandidate draws. Typed FinancialEpisodeRecords retain their
exact R/risk/currency provenance, but their nullable refs are no registered role,
stratum or discovery/confirmation definition. BASE/STRESS is an execution profile,
never a matched role or a genuine 2x-cost result. Missing sources remain HOLD.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from hashlib import sha256
from typing import TYPE_CHECKING

from trader.store.audit_db import AuditHead, AuditLog
from trader.store.repos.base import RepositoryConflictError, RepositoryError
from trader.store.repos.lab import LabRepository, _require_ingest_cut
from trader_domain.lab_ledger import (
    BLOCK_SCORE_PREFIX,
    RAW_RETURN_PREFIX,
    TrialDelivery,
    sealed_series,
)
from trader_domain.lab_records import FinancialEpisodeRecord, TrialRecord
from trader_domain.lab_vocab import INT64_MAX
from trader_domain.risk_intent import RiskBook

if TYPE_CHECKING:
    from collections.abc import Callable
    from decimal import Decimal

    from trader.store.connection import WriterConnection
    from trader.store.repos.lab import LabIngestReceipt, LabTrialOrigin, RegisteredBatch
    from trader_domain.lab_financial_document import FinancialEpisodeMissing
    from trader_domain.latency_model import Profile
    from trader_domain.learn_memory import PatternCandidate


class PatternDrawHold(StrEnum):
    INGEST_NOT_VISIBLE_AT_CUT = "INGEST_NOT_VISIBLE_AT_CUT"
    TRIAL_NOT_REGISTERED = "TRIAL_NOT_REGISTERED"
    TRIAL_NOT_COMPLETED = "TRIAL_NOT_COMPLETED"
    REGISTRATION_DOCUMENT_UNAVAILABLE = "REGISTRATION_DOCUMENT_UNAVAILABLE"
    RESULT_DOCUMENT_UNAVAILABLE = "RESULT_DOCUMENT_UNAVAILABLE"
    SEALED_SERIES_UNAVAILABLE = "SEALED_SERIES_UNAVAILABLE"
    PATTERN_PREREGISTRATION_SOURCE_UNAVAILABLE = "PATTERN_PREREGISTRATION_SOURCE_UNAVAILABLE"
    PAIRED_R_SOURCE_UNAVAILABLE = "PAIRED_R_SOURCE_UNAVAILABLE"
    MATCHED_STRATUM_SOURCE_UNAVAILABLE = "MATCHED_STRATUM_SOURCE_UNAVAILABLE"
    RISK_UNIT_PROVENANCE_UNAVAILABLE = "RISK_UNIT_PROVENANCE_UNAVAILABLE"
    CLUSTER_DEPENDENCE_SOURCE_UNAVAILABLE = "CLUSTER_DEPENDENCE_SOURCE_UNAVAILABLE"
    BASELINE_DRAW_SOURCE_UNAVAILABLE = "BASELINE_DRAW_SOURCE_UNAVAILABLE"
    FINANCIAL_BINDINGS_INCOMPLETE = "FINANCIAL_BINDINGS_INCOMPLETE"
    FINANCIAL_FACTS_INCOMPLETE = "FINANCIAL_FACTS_INCOMPLETE"
    SOURCE_ALLOCATION_LIMIT = "SOURCE_ALLOCATION_LIMIT"


class PatternDrawDeadlineError(TimeoutError):
    """The original caller horizon ended; no replacement deadline is created."""


@dataclass(frozen=True, slots=True)
class FinancialEpisodeFacts:
    """One specific original sealed LAB document, not a native PAPER/trade receipt.

    The complete original window, seed, models, risk unit, exact R, currencies and
    nullable cost/pair/stratum references remain in record.document and its job.
    Neither an exact ratio nor a reference is upgraded into a statistical input.
    """

    record: FinancialEpisodeRecord
    record_sha256: str
    job_sha256: str
    run_seal_sha256: str
    book: RiskBook
    hypothetical: bool
    profile: Profile
    missing_bindings: tuple[str, ...]
    missing_facts: tuple[FinancialEpisodeMissing, ...]


@dataclass(frozen=True, slots=True)
class PartialPatternSourceFacts:
    """Partial original facts, never a positive or complete matched-pattern source."""

    registered: RegisteredBatch
    receipt: LabIngestReceipt
    origin: LabTrialOrigin
    sealed_return_series: tuple[Decimal, ...] | None
    sealed_block_series: tuple[Decimal, ...] | None
    financial_episodes: tuple[FinancialEpisodeFacts, ...] = ()


@dataclass(frozen=True, slots=True)
class PatternDrawRead:
    partial_source: PartialPatternSourceFacts | None
    candidate: PatternCandidate | None
    holds: tuple[PatternDrawHold, ...]


_MISSING_PATTERN_SOURCE = (
    PatternDrawHold.PATTERN_PREREGISTRATION_SOURCE_UNAVAILABLE,
    PatternDrawHold.PAIRED_R_SOURCE_UNAVAILABLE,
    PatternDrawHold.MATCHED_STRATUM_SOURCE_UNAVAILABLE,
    PatternDrawHold.RISK_UNIT_PROVENANCE_UNAVAILABLE,
    PatternDrawHold.CLUSTER_DEPENDENCE_SOURCE_UNAVAILABLE,
    PatternDrawHold.BASELINE_DRAW_SOURCE_UNAVAILABLE,
)


def _series(
    origin: LabTrialOrigin,
) -> tuple[tuple[Decimal, ...] | None, tuple[Decimal, ...] | None, tuple[PatternDrawHold, ...]]:
    delivery = origin.outcome
    if not isinstance(delivery, TrialDelivery):
        return None, None, (PatternDrawHold.TRIAL_NOT_COMPLETED,)
    trials = tuple(row for row in delivery.records if isinstance(row, TrialRecord))
    holds = (
        ()
        if len(trials) == 1 and trials[0].outcome == "COMPLETED"
        else (PatternDrawHold.TRIAL_NOT_COMPLETED,)
    )
    try:
        returns = sealed_series(delivery, RAW_RETURN_PREFIX)
        blocks = sealed_series(delivery, BLOCK_SCORE_PREFIX)
    except ValueError:
        return None, None, (*holds, PatternDrawHold.SEALED_SERIES_UNAVAILABLE)
    return returns, blocks, holds


def _financial_episodes(
    registered: RegisteredBatch,
    receipt: LabIngestReceipt,
    origin: LabTrialOrigin,
    check: Callable[[], None],
) -> tuple[FinancialEpisodeFacts, ...]:
    delivery = origin.outcome
    if not isinstance(delivery, TrialDelivery):
        return ()
    job = origin.entry.job
    if (
        job not in registered.jobs
        or delivery.job != job
        or origin.entry.seal_sha256 != delivery.seal.sha256
        or delivery.seal.job_sha256 != job.digest()
    ):
        raise RepositoryConflictError("PATTERN_ORIGINAL_FINANCIAL_JOB_DISAGREES")
    result = []
    for record in delivery.records:
        check()
        if not isinstance(record, FinancialEpisodeRecord):
            continue
        # origin_for already decoded the original rows and verified their RunSeal.
        # Reuse the owner's exact cross-job contract; never reparse owned records.
        record.require_job(job)
        document = record.document
        if (
            document.batch_id != registered.batch_id
            or document.batch_id != origin.batch_id
            or document.batch_id != receipt.result.batch_id
        ):
            raise RepositoryConflictError("PATTERN_ORIGINAL_FINANCIAL_BATCH_DISAGREES")
        if (
            document.registration_source is not None
            and document.registration_source != registered.source
        ):
            raise RepositoryConflictError("PATTERN_ORIGINAL_FINANCIAL_REGISTRATION_DISAGREES")
        if job.context.book is not RiskBook.BACKTEST or not job.context.hypothetical:
            raise RepositoryConflictError("PATTERN_ORIGINAL_FINANCIAL_CONTEXT_DISAGREES")
        result.append(
            FinancialEpisodeFacts(
                record=record,
                record_sha256=sha256(record.canonical_bytes()).hexdigest(),
                job_sha256=job.digest(),
                run_seal_sha256=delivery.seal.sha256,
                book=record.context.book,
                hypothetical=record.context.hypothetical,
                profile=document.profile,
                missing_bindings=document.missing_bindings,
                missing_facts=document.missing_facts,
            )
        )
        check()
    return tuple(result)


def _source_holds(
    registered: RegisteredBatch,
    receipt: LabIngestReceipt,
    financial: tuple[FinancialEpisodeFacts, ...],
    series_holds: tuple[PatternDrawHold, ...],
) -> tuple[PatternDrawHold, ...]:
    # Exact sealed risk DATA now exists. Its unrelated missing native bindings
    # and matched-role sources stay explicit, without a pass.
    missing = [
        *series_holds,
        *(
            reason
            for reason in _MISSING_PATTERN_SOURCE
            if not financial or reason is not PatternDrawHold.RISK_UNIT_PROVENANCE_UNAVAILABLE
        ),
    ]
    if any(row.missing_bindings for row in financial):
        missing.append(PatternDrawHold.FINANCIAL_BINDINGS_INCOMPLETE)
    if any(row.missing_facts for row in financial):
        missing.append(PatternDrawHold.FINANCIAL_FACTS_INCOMPLETE)
    if registered.source is None:
        missing.append(PatternDrawHold.REGISTRATION_DOCUMENT_UNAVAILABLE)
    if receipt.result.result_document is None:
        missing.append(PatternDrawHold.RESULT_DOCUMENT_UNAVAILABLE)
    return tuple(missing)


def _result_size(
    writer: WriterConnection, batch_id: str, cut: AuditHead, maximum: int
) -> int | PatternDrawHold:
    sizes = writer.query(
        "SELECT length(CAST(b.batch_json AS BLOB)),"
        "length(CAST(i.result_json AS BLOB)) FROM lab_batch AS b "
        "JOIN lab_ingest AS i ON i.batch_id=b.batch_id "
        "WHERE b.batch_id=? AND b.audit_seq<=? AND i.audit_seq<=?",
        (batch_id, cut.sequence, cut.sequence),
    )
    if not sizes:
        return PatternDrawHold.INGEST_NOT_VISIBLE_AT_CUT
    batch_bytes, result_bytes = sizes[0]
    if type(batch_bytes) is not int or type(result_bytes) is not int:
        raise RepositoryError("LAB_ORIGIN_TEXT_SIZE_REQUIRED")
    if batch_bytes + result_bytes >= maximum:
        return PatternDrawHold.SOURCE_ALLOCATION_LIMIT
    return result_bytes


class PatternDrawReader:
    """Use the existing Core Writer and P12 receipt/origin readers, without writes.

    Missing matched-source facts remain HOLD even beside original financial records.
    A future original source must bind roles, strata, split/time domains and the
    LE1 numeric boundary before this reader can invoke the existing P12 sampler.
    """

    def __init__(self, repository: LabRepository, *, max_records: int, max_bytes: int) -> None:
        if (
            type(max_records) is not int
            or not 0 <= max_records <= INT64_MAX
            or type(max_bytes) is not int
            or not 0 < max_bytes <= INT64_MAX
        ):
            raise ValueError("PATTERN_ORIGINAL_ALLOCATIONS_REQUIRED")
        self.repository = repository
        self.max_records, self.max_bytes = max_records, max_bytes

    def _deadline(self, deadline_ns: int) -> None:
        self.repository.check_budget()
        self._check_deadline(deadline_ns)

    def _check_deadline(self, deadline_ns: int) -> None:
        if type(deadline_ns) is not int or not 0 <= deadline_ns <= INT64_MAX:
            raise ValueError("PATTERN_ORIGINAL_DEADLINE_REQUIRED")
        moment = self.repository.owner.clock.monotonic_ns()
        if type(moment) is not int or moment < 0 or moment >= deadline_ns:
            raise PatternDrawDeadlineError("PATTERN_ORIGINAL_DEADLINE_ENDED")

    def read(
        self,
        batch_id: str,
        trial_ref: str,
        *,
        through_audit: AuditHead,
        deadline_ns: int,
    ) -> PatternDrawRead:
        self._deadline(deadline_ns)
        if (
            type(through_audit) is not AuditHead
            or through_audit.database_name != "core.db"
            or type(through_audit.sequence) is not int
            or not 0 <= through_audit.sequence <= INT64_MAX
            or type(through_audit.row_hash) is not str
        ):
            raise RepositoryError("LAB_INGEST_AUDIT_CUT_REFUSED")

        def operation(writer: WriterConnection) -> PatternDrawRead:
            if writer.transaction_active:
                raise RepositoryError("PATTERN_COMMITTED_SOURCE_REQUIRED")

            def check() -> None:
                writer.check_read_budget()
                self._deadline(deadline_ns)

            checking = False

            def independent_check() -> None:
                nonlocal checking
                if checking:
                    self._check_deadline(deadline_ns)
                    return
                checking = True
                try:
                    self._deadline(deadline_ns)
                finally:
                    checking = False

            # Narrow the same physical parent lease to this original horizon;
            # retain its token, permissions and parent deadline unchanged.
            lease = (
                writer.narrow_read_budget(lambda: self._check_deadline(deadline_ns))
                if writer._active_read_budget() is not None  # noqa: SLF001 -- Same original Writer's physical lease.
                else writer.read_budget(independent_check)
            )
            with lease:
                check()
                # Reuse the original cut validator before inspecting allocation
                # metadata. Read no unbounded result JSON merely to discover size.
                _require_ingest_cut(
                    writer,
                    AuditLog(writer, self.repository.owner.clock, abort_check=check),
                    through_audit,
                )
                result_bytes = _result_size(writer, batch_id, through_audit, self.max_bytes)
                if isinstance(result_bytes, PatternDrawHold):
                    return PatternDrawRead(None, None, (result_bytes,))
                scoped = LabRepository(self.repository.owner, check_budget=check)
                receipt = scoped.ingest_at_cut(batch_id, through_audit=through_audit)
                if receipt is None:
                    return PatternDrawRead(None, None, (PatternDrawHold.INGEST_NOT_VISIBLE_AT_CUT,))
                try:
                    origin = scoped.origin_for(
                        batch_id,
                        trial_ref,
                        max_records=self.max_records,
                        max_bytes=self.max_bytes - result_bytes,
                    )
                except RepositoryError as error:
                    if error.args != ("LAB_ORIGIN_JOB_REQUIRED",):
                        raise
                    return PatternDrawRead(None, None, (PatternDrawHold.TRIAL_NOT_REGISTERED,))
                # origin_for bounded the original batch before this existing
                # reader decodes its complete registered context and source.
                registered = scoped.get(batch_id).batch
                if origin.ingest_audit != receipt.ingest_audit:
                    raise RepositoryConflictError("PATTERN_ORIGINAL_INGEST_DISAGREES")
                returns, blocks, holds = _series(origin)
                financial = _financial_episodes(registered, receipt, origin, check)
                missing = _source_holds(registered, receipt, financial, holds)
                check()
                return PatternDrawRead(
                    PartialPatternSourceFacts(
                        registered, receipt, origin, returns, blocks, financial
                    ),
                    None,
                    missing,
                )

        result = self.repository.owner.call(operation)
        self._deadline(deadline_ns)
        return result
