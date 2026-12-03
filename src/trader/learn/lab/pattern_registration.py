"""Project original registration DATA without inventing a pattern matching producer.

The body names existing job, pair, role, stratum and source references. It defines
no detector, predicates, bins, entry sampler or role interpretation. In particular
BASE/STRESS and a historical RETUNE_STUDY source do not supply pattern roles.

This pure adapter performs no Store read. Its caller obtains the original batch
and any ingest receipt through the existing public LabRepository owner. A supplied
ingest cut is retained as DATA; it is not a specific registration receipt, an
exchange-time boundary or proof that a matching definition executed. Those missing
facts remain HOLD even when every reference in this body is present.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING, Annotated, Literal, Self

from pydantic import Field, model_validator

from trader_domain.lab_ledger import MAX_GRID_POINTS
from trader_domain.lab_spec import RegistrationSource
from trader_domain.lab_vocab import INT64_MAX, LabModel, Ref
from trader_domain.risk_records import Sha256Hex  # noqa: TC001 -- Runtime Pydantic field type.

if TYPE_CHECKING:
    from trader.store.audit_db import AuditHead
    from trader.store.repos.lab import LabIngestReceipt, RegisteredBatch
    from trader_domain.clock import Clock
    from trader_domain.lab_spec import JobSpec


class PatternJobBinding(LabModel):
    """Explicit opaque registration refs for one exact original JobSpec SHA."""

    job_sha256: Sha256Hex
    registered_pair_ref: Ref
    registered_pair_role_ref: Ref
    matched_stratum_ref: Ref
    source_ref: Ref
    source_sha256: Sha256Hex


class PatternRegistrationDocument(LabModel):
    """Typed source DATA, not an executable matching definition or native grant."""

    schema_version: Literal[1]
    kind: Literal["LEARN_PATTERN_SOURCE_V1"]
    pattern_ref: Ref
    matching_definition_ref: Ref
    matching_definition_sha256: Sha256Hex
    jobs: Annotated[tuple[PatternJobBinding, ...], Field(min_length=1, max_length=MAX_GRID_POINTS)]

    @model_validator(mode="after")
    def _ordered_jobs(self) -> Self:
        identities = tuple(item.job_sha256 for item in self.jobs)
        if identities != tuple(sorted(set(identities))):
            raise ValueError("pattern job bindings occur once in original JobSpec SHA order")
        return self


class PatternRegistrationHold(StrEnum):
    JOB_NOT_IN_ORIGINAL_BATCH = (  # fence-guard: REAL source-join reason.
        "JOB_NOT_IN_ORIGINAL_BATCH"
    )
    REGISTRATION_SOURCE_UNAVAILABLE = "REGISTRATION_SOURCE_UNAVAILABLE"
    REGISTRATION_SOURCE_KIND_UNSUPPORTED = "REGISTRATION_SOURCE_KIND_UNSUPPORTED"
    SOURCE_ALLOCATION_LIMIT = "SOURCE_ALLOCATION_LIMIT"
    JOB_BINDING_UNAVAILABLE = "JOB_BINDING_UNAVAILABLE"
    CORE_INGEST_CUT_UNAVAILABLE = "CORE_INGEST_CUT_UNAVAILABLE"
    CORE_REGISTRATION_RECEIPT_UNAVAILABLE = "CORE_REGISTRATION_RECEIPT_UNAVAILABLE"
    EXECUTABLE_MATCHING_DEFINITION_UNAVAILABLE = "EXECUTABLE_MATCHING_DEFINITION_UNAVAILABLE"
    ORIGINAL_MATCHABLE_FACTS_UNAVAILABLE = (  # fence-guard: REAL missing source facts.
        "ORIGINAL_MATCHABLE_FACTS_UNAVAILABLE"
    )
    DISCOVERY_CONFIRMATION_TIME_SOURCE_UNAVAILABLE = (
        "DISCOVERY_CONFIRMATION_TIME_SOURCE_UNAVAILABLE"
    )
    LE1_NUMERIC_BOUNDARY_UNAVAILABLE = "LE1_NUMERIC_BOUNDARY_UNAVAILABLE"


class PatternRegistrationError(ValueError):
    """Original supplied inputs contradict their exact registration join."""


class PatternRegistrationDeadlineError(TimeoutError):
    """The immutable caller horizon ended; no replacement deadline is created."""


@dataclass(frozen=True, slots=True)
class PatternRegistrationRead:
    """Original inputs and a small projection; no verified-cut or readiness claim."""

    registered: RegisteredBatch
    job: JobSpec
    source: RegistrationSource | None
    document: PatternRegistrationDocument | None
    binding: PatternJobBinding | None
    supplied_ingest_receipt: LabIngestReceipt | None
    supplied_cut: AuditHead | None
    holds: tuple[PatternRegistrationHold, ...]


_MISSING_PRODUCERS = (  # fence-guard: REAL retained missing-source reasons.
    PatternRegistrationHold.CORE_REGISTRATION_RECEIPT_UNAVAILABLE,
    PatternRegistrationHold.EXECUTABLE_MATCHING_DEFINITION_UNAVAILABLE,
    PatternRegistrationHold.ORIGINAL_MATCHABLE_FACTS_UNAVAILABLE,
    PatternRegistrationHold.DISCOVERY_CONFIRMATION_TIME_SOURCE_UNAVAILABLE,
    PatternRegistrationHold.LE1_NUMERIC_BOUNDARY_UNAVAILABLE,
)


def _allocation(max_source_bytes: int) -> None:
    if type(max_source_bytes) is not int or not 0 < max_source_bytes <= INT64_MAX:
        raise ValueError("PATTERN_REGISTRATION_SOURCE_ALLOCATION_REQUIRED")


def _ingest_gaps(
    registered: RegisteredBatch,
    receipt: LabIngestReceipt | None,
    cut: AuditHead | None,
) -> tuple[PatternRegistrationHold, ...]:
    if receipt is not None:
        if receipt.result.batch_id != registered.batch_id:
            raise PatternRegistrationError("PATTERN_REGISTRATION_INGEST_BATCH_DISAGREES")
        if receipt.ingest_audit.database_name != "core.db":
            raise PatternRegistrationError("PATTERN_REGISTRATION_CORE_INGEST_REQUIRED")
    if cut is not None:
        if cut.database_name != "core.db":
            raise PatternRegistrationError("PATTERN_REGISTRATION_CORE_CUT_REQUIRED")
        if receipt is not None:
            original = receipt.ingest_audit
            if original.sequence > cut.sequence or (
                original.sequence == cut.sequence and original.row_hash != cut.row_hash
            ):
                raise PatternRegistrationError("PATTERN_REGISTRATION_INGEST_CUT_DISAGREES")
    return (
        (PatternRegistrationHold.CORE_INGEST_CUT_UNAVAILABLE,)
        if receipt is None or cut is None
        else ()
    )


def pattern_registration_source(
    document: PatternRegistrationDocument, *, ref: str, max_source_bytes: int
) -> RegistrationSource:
    """Encode owned typed DATA in the one original registration envelope."""
    _allocation(max_source_bytes)
    raw = document.canonical_bytes()
    if len(raw) > max_source_bytes:
        raise ValueError("PATTERN_REGISTRATION_SOURCE_ALLOCATION_LIMIT")
    return RegistrationSource(
        kind=document.kind,
        ref=ref,
        document_json=raw.decode("ascii"),
        sha256=document.digest(),
    )


class PatternRegistrationAdapter:
    """Pure bounded DATA projection; the public Store owner retains read custody."""

    def __init__(self, clock: Clock, *, max_source_bytes: int) -> None:
        _allocation(max_source_bytes)
        self.clock, self.max_source_bytes = clock, max_source_bytes

    def _check(self, deadline_ns: int) -> None:
        if type(deadline_ns) is not int or not 0 <= deadline_ns <= INT64_MAX:
            raise ValueError("PATTERN_REGISTRATION_ORIGINAL_DEADLINE_REQUIRED")
        moment = self.clock.monotonic_ns()
        if type(moment) is not int or moment < 0 or moment >= deadline_ns:
            raise PatternRegistrationDeadlineError("PATTERN_REGISTRATION_DEADLINE_ENDED")

    def resolve(
        self,
        registered: RegisteredBatch,
        job: JobSpec,
        *,
        ingest_receipt: LabIngestReceipt | None,
        through_audit: AuditHead | None,
        deadline_ns: int,
    ) -> PatternRegistrationRead:
        """Retain public-owner inputs without promoting DATA into native custody.

        Only their explicit joins are compared here. No audit chain is read or
        verified, and Core UTC is never converted into PatternEvent.at_ns or a
        PatternCandidate registration boundary. No PatternCandidate is produced.
        """
        self._check(deadline_ns)
        missing = list(_ingest_gaps(registered, ingest_receipt, through_audit))
        source = registered.source
        document: PatternRegistrationDocument | None = None
        binding: PatternJobBinding | None = None
        target_index = next(
            (index for index, original in enumerate(registered.jobs) if original == job), None
        )
        if target_index is None:
            missing.append(  # fence-guard: REAL missing registered job.
                PatternRegistrationHold.JOB_NOT_IN_ORIGINAL_BATCH
            )
        if source is None:
            missing.append(PatternRegistrationHold.REGISTRATION_SOURCE_UNAVAILABLE)
        elif source.kind != "LEARN_PATTERN_SOURCE_V1":
            missing.append(PatternRegistrationHold.REGISTRATION_SOURCE_KIND_UNSUPPORTED)
        elif len(source.document_json) > self.max_source_bytes:
            # RegistrationSource already retains canonical ASCII JSON, so this
            # preflight needs no body allocation or second generic JSON parser.
            missing.append(PatternRegistrationHold.SOURCE_ALLOCATION_LIMIT)
        else:
            self._check(deadline_ns)
            document = PatternRegistrationDocument.from_bytes(source.document_json.encode("ascii"))
            self._check(deadline_ns)
            actual_jobs: set[str] = set()
            target_digest: str | None = None
            for index, original in enumerate(registered.jobs):
                self._check(deadline_ns)
                original_digest = original.digest()
                self._check(deadline_ns)
                actual_jobs.add(original_digest)
                if index == target_index:
                    target_digest = original_digest
            for item in document.jobs:
                self._check(deadline_ns)
                if item.job_sha256 not in actual_jobs:
                    raise PatternRegistrationError("PATTERN_REGISTRATION_JOB_SHA_DISAGREES")
                if item.job_sha256 == target_digest:
                    binding = item
            if binding is None:
                missing.append(PatternRegistrationHold.JOB_BINDING_UNAVAILABLE)

        missing.extend(_MISSING_PRODUCERS)
        self._check(deadline_ns)
        return PatternRegistrationRead(
            registered,
            job,
            source,
            document,
            binding,
            ingest_receipt,
            through_audit,
            tuple(missing),
        )
