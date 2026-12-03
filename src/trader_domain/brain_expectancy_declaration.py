"""Prospective case DATA for the original lab registration and result owners.

One original registered case manifest declares the finite denominator before
outcomes. These codecs describe bindings; they do not attest registration,
execution, completeness or financial authority. The P12 owner must add its one
case-result variant to the existing LabRecord/RunSeal path.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt, StrictStr, model_validator

from trader_domain.brain_expectancy import (
    ExpectancyCohortV1,
    NetProfitTargetV1,
    OutcomeBasis,
    OutcomeStatus,
)
from trader_domain.brain_ids import EvidenceRef, Sha256Hex
from trader_domain.canonical_json import canonical_bytes, canonical_sha256, loads_strict
from trader_domain.exchange_models import OrderStatus
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_records import ExactDecimal

if TYPE_CHECKING:
    from trader_domain.lab_ledger import Registration
    from trader_domain.lab_spec import JobSpec, RegistrationSource, RunManifest


class _CaseData(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True, extra="forbid", allow_inf_nan=False)

    def canonical_bytes(self) -> bytes:
        return canonical_bytes(self.model_dump(mode="json", by_alias=True))

    def digest(self) -> str:
        return canonical_sha256(self.model_dump(mode="json", by_alias=True))

    @classmethod
    def from_bytes(cls, raw: bytes) -> Self:
        loads_strict(raw)
        result = cls.model_validate_json(raw, strict=True)
        if result.canonical_bytes() != raw:
            raise ValueError("case DATA retains its original canonical bytes")
        return result


class DeclaredRiskV1(_CaseData):
    """The prospectively frozen denominator, distinct from filled-trade risk."""

    amount: Annotated[ExactDecimal, Field(gt=0)]
    currency: Annotated[StrictStr, Field(min_length=1, max_length=32)]
    source_ref: EvidenceRef
    source_sha256: Sha256Hex


class ProspectiveCaseV1(_CaseData):
    case_ref: EvidenceRef
    job_sha256: Sha256Hex
    run_manifest_sha256: Sha256Hex
    source_pit_ref: EvidenceRef
    data_manifest_sha256: Sha256Hex
    book: RiskBook
    hypothetical: StrictBool
    execution_profile: EvidenceRef
    target_start_ns: Annotated[StrictInt, Field(ge=0)]
    target_end_ns: Annotated[StrictInt, Field(gt=0)]
    declared_risk: DeclaredRiskV1

    @model_validator(mode="after")
    def _interval(self) -> Self:
        if self.book is not RiskBook.BACKTEST or not self.hypothetical:
            raise ValueError("a lab case remains explicit hypothetical BACKTEST")
        if self.target_start_ns >= self.target_end_ns:
            raise ValueError("the original prospective target interval is nonempty")
        return self


class ProspectiveCaseManifestV1(_CaseData):
    schema_id: Literal["brain.expectancy_case_manifest.v1"] = Field(
        default="brain.expectancy_case_manifest.v1", alias="schema"
    )
    target: NetProfitTargetV1
    experiment_sha256: Sha256Hex
    original_registration_sha256: Sha256Hex
    original_grid_sha256: Sha256Hex
    original_grid_source_ref: EvidenceRef
    source_scope_ref: EvidenceRef
    cases: Annotated[tuple[ProspectiveCaseV1, ...], Field(min_length=1)]

    @model_validator(mode="after")
    def _finite_roster(self) -> Self:
        if self.target.basis is not OutcomeBasis.BACKTEST:
            raise ValueError("the lab adapter preserves BACKTEST_ESTIMATE")
        refs = tuple(case.case_ref for case in self.cases)
        if refs != tuple(sorted(set(refs))):
            raise ValueError("all declared cases occur once in stable reference order")
        if len({case.job_sha256 for case in self.cases}) != len(self.cases):
            raise ValueError("one original job is one declared case, not a selected episode")
        if len({case.run_manifest_sha256 for case in self.cases}) != len(self.cases):
            raise ValueError("each case names its own original RunManifest")
        for case in self.cases:
            if (
                case.target_end_ns - case.target_start_ns != self.target.horizon_ns
                or case.declared_risk.currency != self.target.currency
            ):
                raise ValueError("each case retains its exact target horizon and risk currency")
        return self


class ProspectiveCaseSetV1(_CaseData):
    """Reference to supplied original registration DATA, never a native receipt."""

    manifest: ProspectiveCaseManifestV1
    registration_source_ref: EvidenceRef
    registration_source_sha256: Sha256Hex

    @model_validator(mode="after")
    def _document_binding(self) -> Self:
        if self.registration_source_sha256 != self.manifest.digest():
            raise ValueError("registration refers to the complete declared case document")
        return self

    def cohort(self) -> ExpectancyCohortV1:
        return ExpectancyCohortV1(
            cohort_ref=self.registration_source_ref,
            target_sha256=self.manifest.target.content_sha256(),
            source_scope_ref=self.manifest.source_scope_ref,
            case_refs=tuple(case.case_ref for case in self.manifest.cases),
        )


@dataclass(frozen=True, slots=True)
class OriginalCaseJob:
    """Borrow the original types; no job/manifest grammar or copy is defined here."""

    job: JobSpec
    manifest: RunManifest
    case: ProspectiveCaseV1


def target_hypothesis_ref(target: NetProfitTargetV1) -> str:
    return "brain.net_profit_target.v1:" + target.content_sha256()


def prepare_case_manifest(
    target: NetProfitTargetV1,
    registration: Registration,
    grid_source: RegistrationSource,
    cases: tuple[OriginalCaseJob, ...],
    *,
    source_scope_ref: str,
) -> ProspectiveCaseManifestV1:
    """Match supplied originals without replacing the existing grid/rule hashes.

    Native registration custody and membership in the registered grid remain
    the existing P12 source owner's responsibility. The full separate case
    document must be committed through that original owner before its jobs.
    """
    registration.require_jobs(tuple(original.job for original in cases))
    experiment = registration.experiment
    if experiment.hypothesis != target_hypothesis_ref(target):
        raise ValueError("the actual ExperimentSpec hypothesis names this original target")
    if grid_source.sha256 != experiment.grid_sha256:
        raise ValueError("the existing grid source keeps its original ExperimentSpec hash")
    for original in cases:
        original.manifest.require_job(original.job)
        if (
            original.job.experiment != experiment
            or original.case.job_sha256 != original.job.digest()
            or original.case.run_manifest_sha256 != original.manifest.digest()
            or original.case.data_manifest_sha256 != original.job.context.data_manifest_hash
            or original.case.book is not original.job.context.book
            or original.case.hypothetical is not original.job.context.hypothetical
            or not experiment.window.start_ns
            <= original.case.target_start_ns
            < experiment.window.end_ns
        ):
            raise ValueError("case identities and original PIT starts match their actual jobs")
    return ProspectiveCaseManifestV1(
        target=target,
        experiment_sha256=experiment.digest(),
        original_registration_sha256=registration.digest(),
        original_grid_sha256=experiment.grid_sha256,
        original_grid_source_ref=grid_source.ref,
        source_scope_ref=source_scope_ref,
        cases=tuple(original.case for original in cases),
    )


def bind_case_registration_source(
    manifest: ProspectiveCaseManifestV1, source: RegistrationSource
) -> ProspectiveCaseSetV1:
    if (
        source.kind != "brain.expectancy_case_manifest.v1"
        or source.document_json.encode("utf-8") != manifest.canonical_bytes()
        or source.sha256 != manifest.digest()
    ):
        raise ValueError("the original registration source retains the entire case manifest")
    return ProspectiveCaseSetV1(
        manifest=manifest,
        registration_source_ref=source.ref,
        registration_source_sha256=source.sha256,
    )


class CaseClosureEvidenceV1(_CaseData):
    """Original terminal-order, audit and horizon references, including partials."""

    order_ref: EvidenceRef
    order_sha256: Sha256Hex
    order_status: OrderStatus
    filled_quantity: Annotated[ExactDecimal, Field(ge=0)]
    audit_ref: EvidenceRef
    audit_sha256: Sha256Hex
    horizon_source_ref: EvidenceRef
    horizon_source_sha256: Sha256Hex
    covered_from_ns: Annotated[StrictInt, Field(ge=0)]
    covered_through_ns: Annotated[StrictInt, Field(ge=0)]
    unreplayed_gap_refs: tuple[EvidenceRef, ...]

    @model_validator(mode="after")
    def _ordered(self) -> Self:
        if self.covered_from_ns > self.covered_through_ns:
            raise ValueError("original horizon coverage has ordered observations")
        return self


class ProspectiveCaseClosureV1(_CaseData):
    """Proposed document for ONE new original P12 RunSeal record variant.

    P12 owns that record/union/decoder and its producer. This document by itself
    does not establish that it was in a seal or that the declared roster was
    prospectively registered. Rejection, absence or aborted jobs are UNKNOWN.
    """

    schema_id: Literal["brain.expectancy_case_closure.v1"] = Field(
        default="brain.expectancy_case_closure.v1", alias="schema"
    )
    case_manifest_sha256: Sha256Hex
    case_registration_source_ref: EvidenceRef
    case_ref: EvidenceRef
    experiment_sha256: Sha256Hex
    job_sha256: Sha256Hex
    run_manifest_sha256: Sha256Hex
    target_sha256: Sha256Hex
    source_scope_ref: EvidenceRef
    data_manifest_sha256: Sha256Hex
    book: RiskBook
    hypothetical: StrictBool
    execution_profile: EvidenceRef
    declared_risk: DeclaredRiskV1
    status: OutcomeStatus
    coverage: CaseClosureEvidenceV1 | None
    cash_currency: Annotated[StrictStr, Field(min_length=1, max_length=32)]
    native_net_cashflow: ExactDecimal | None
    financial_episode_record_sha256: Sha256Hex | None
    source_ref: EvidenceRef
    component_refs: tuple[EvidenceRef, ...]
    void_reason_ref: EvidenceRef | None
    missing_facts: tuple[EvidenceRef, ...]

    @model_validator(mode="after")
    def _resolved_facts(self) -> Self:
        if self.book is not RiskBook.BACKTEST or not self.hypothetical:
            raise ValueError("the lab closure remains explicit hypothetical BACKTEST")
        if self.status in (OutcomeStatus.FILLED, OutcomeStatus.NOT_FILLED):
            coverage = self.coverage
            if (
                coverage is None
                or coverage.order_status
                in (OrderStatus.NEW, OrderStatus.PARTIALLY_FILLED, OrderStatus.UNKNOWN)
                or coverage.unreplayed_gap_refs
                or self.native_net_cashflow is None
                or self.cash_currency != self.declared_risk.currency
                or not self.component_refs
                or self.void_reason_ref is not None
                or self.missing_facts
            ):
                raise ValueError(
                    "a resolved case retains actual terminal/audit/cash/coverage facts"
                )
            if self.status is OutcomeStatus.FILLED:
                if (
                    coverage.filled_quantity <= 0
                    or coverage.order_status is OrderStatus.REJECTED
                    or self.financial_episode_record_sha256 is None
                ):
                    raise ValueError("FILLED includes actual positive partial/full fill closure")
            elif (
                coverage.filled_quantity != 0
                or coverage.order_status is OrderStatus.FILLED
                or self.financial_episode_record_sha256 is not None
            ):
                raise ValueError("NOT_FILLED is actual zero fills, never a selected closed episode")
        elif self.status is OutcomeStatus.VOID:
            if self.void_reason_ref is None:
                raise ValueError("VOID requires its explicit original protocol reason")
        elif not self.missing_facts:
            raise ValueError("unresolved/pending cases retain their actual missing-fact reasons")
        return self
