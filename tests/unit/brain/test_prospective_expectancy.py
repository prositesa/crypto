"""Prospective DATA contracts on actual P12 constructors, never native custody.

These pure controls need the original P12 type closure; Root lacks that source
at the initial receiving cut. Declared synthetic inputs grant no registration,
seal custody, PAPER result or financial acceptance. Nothing is run on Windows.
"""

from __future__ import annotations

import hashlib
from decimal import Decimal
from fractions import Fraction

import pytest
from pydantic import BaseModel, ValidationError

from tests.unit.lab import make_job
from tests.unit.lab.test_lab_financial_document import episode
from trader.agent.brain.prospective_expectancy import (
    LabCaseResultData,
    outcome_from_case_closure,
    prospective_outcomes,
)
from trader_domain.brain_expectancy import (
    NetProfitTargetV1,
    OutcomeBasis,
    OutcomeStatus,
    VoidPolicy,
)
from trader_domain.brain_expectancy_declaration import (
    CaseClosureEvidenceV1,
    DeclaredRiskV1,
    OriginalCaseJob,
    ProspectiveCaseClosureV1,
    ProspectiveCaseSetV1,
    ProspectiveCaseV1,
    bind_case_registration_source,
    prepare_case_manifest,
    target_hypothesis_ref,
)
from trader_domain.canonical_json import canonical_bytes
from trader_domain.exchange_models import OrderStatus
from trader_domain.lab_financial_document import (
    FinancialEpisodeMissing,
    LabFinancialEpisodeDocument,
)
from trader_domain.lab_ledger import GridPoint, Registration, RunEntry
from trader_domain.lab_records import FinancialEpisodeRecord, RunSeal, TrialRecord
from trader_domain.lab_risk_unit import FilledOriginalRiskUnitCandidate, OriginalRiskUnitCandidate
from trader_domain.lab_spec import ExperimentSpec, JobSpec, RegistrationSource, RunManifest
from trader_domain.learn_records import ExactRatio

D = Decimal
CANCEL_CASH = D(-2)
ZERO = D(0)


def registered_cases(
    count: int = 2, *, horizon_ns: int = 1000
) -> tuple[ProspectiveCaseSetV1, tuple[OriginalCaseJob, ...]]:
    target = NetProfitTargetV1(
        protocol_ref="protocol:net-profit",
        entry_policy_ref="policy:entry",
        fill_policy_ref="policy:fill",
        exit_policy_ref="policy:exit",
        cost_policy_ref="policy:cost",
        conversion_policy_ref="policy:fx",
        horizon_ns=horizon_ns,
        currency="USDT",
        basis=OutcomeBasis.BACKTEST,
        not_filled_policy="NET_CASHFLOW_PER_DECLARED_RISK",
        void_policy=VoidPolicy.EXCLUDE,
    )
    points = tuple(
        GridPoint(trial_ref=f"trial-{index}", parameters_sha256=str(index + 1) * 64)
        for index in range(count)
    )
    grid_document = canonical_bytes([point.model_dump(mode="json") for point in points])
    grid_source = RegistrationSource(
        kind="GRID",
        ref="grid:original",
        document_json=grid_document.decode("utf-8"),
        sha256=hashlib.sha256(grid_document).hexdigest(),
    )
    original = make_job()
    experiment = ExperimentSpec.model_validate(
        {
            **original.experiment.model_dump(),
            "hypothesis": target_hypothesis_ref(target),
            "grid_sha256": grid_source.sha256,
        }
    )
    registration = Registration(experiment=experiment, grid=points)
    cases = []
    for index, point in enumerate(points):
        job = JobSpec(
            experiment=experiment,
            trial_ref=point.trial_ref,
            parameters_sha256=point.parameters_sha256,
            shard=0,
            context=original.context,
        )
        manifest = RunManifest.for_job(job)
        case = ProspectiveCaseV1(
            case_ref=f"case:{index}",
            job_sha256=job.digest(),
            run_manifest_sha256=manifest.digest(),
            source_pit_ref="pit:original-inputs",
            data_manifest_sha256=job.context.data_manifest_hash,
            book=job.context.book,
            hypothetical=job.context.hypothetical,
            execution_profile="BASE",
            target_start_ns=0,
            target_end_ns=target.horizon_ns,
            declared_risk=DeclaredRiskV1(
                amount=D(20), currency="USDT", source_ref="risk:declared", source_sha256="d" * 64
            ),
        )
        cases.append(OriginalCaseJob(job, manifest, case))
    declaration = prepare_case_manifest(
        target, registration, grid_source, tuple(cases), source_scope_ref="scope:original-grid"
    )
    source = RegistrationSource(
        kind="brain.expectancy_case_manifest.v1",
        ref="registration:case-manifest",
        document_json=declaration.canonical_bytes().decode("utf-8"),
        sha256=declaration.digest(),
    )
    return bind_case_registration_source(declaration, source), tuple(cases)


def closure(
    declaration: ProspectiveCaseSetV1,
    case: ProspectiveCaseV1,
    status: OutcomeStatus,
    *,
    cash: Decimal | None = CANCEL_CASH,
    quantity: Decimal = ZERO,
    episode_sha256: str | None = None,
    component_refs: tuple[str, ...] = ("policy:cost", "policy:fx", "cash:posted-original"),
) -> ProspectiveCaseClosureV1:
    return ProspectiveCaseClosureV1(
        case_manifest_sha256=declaration.manifest.digest(),
        case_registration_source_ref=declaration.registration_source_ref,
        case_ref=case.case_ref,
        experiment_sha256=declaration.manifest.experiment_sha256,
        job_sha256=case.job_sha256,
        run_manifest_sha256=case.run_manifest_sha256,
        target_sha256=declaration.manifest.target.content_sha256(),
        source_scope_ref=declaration.manifest.source_scope_ref,
        data_manifest_sha256=case.data_manifest_sha256,
        book=case.book,
        hypothetical=case.hypothetical,
        execution_profile=case.execution_profile,
        declared_risk=case.declared_risk,
        status=status,
        coverage=CaseClosureEvidenceV1(
            order_ref="order:original",
            order_sha256="a" * 64,
            order_status=OrderStatus.CANCELED,
            filled_quantity=quantity,
            audit_ref="audit:original-terminal",
            audit_sha256="b" * 64,
            horizon_source_ref="source:horizon",
            horizon_source_sha256="c" * 64,
            covered_from_ns=case.target_start_ns,
            covered_through_ns=case.target_end_ns,
            unreplayed_gap_refs=(),
        ),
        cash_currency="USDT",
        native_net_cashflow=cash,
        financial_episode_record_sha256=episode_sha256,
        source_ref="closure:original",
        component_refs=component_refs,
        void_reason_ref="protocol:void-window" if status is OutcomeStatus.VOID else None,
        missing_facts=("CASE_ABORTED",)
        if status is OutcomeStatus.UNKNOWN
        else ("CASE_PENDING",)
        if status is OutcomeStatus.PENDING
        else (),
    )


def _native_fields(value: BaseModel) -> dict[str, object]:
    """Preserve original strict dataclass values during validated fixture construction."""
    return {
        field.alias or name: getattr(value, name)
        for name, field in type(value).model_fields.items()
    }


def filled_record(original: OriginalCaseJob) -> FinancialEpisodeRecord:
    base = episode()
    risk = OriginalRiskUnitCandidate.model_validate(
        {
            **_native_fields(base.original_risk.original),
            "job_sha256": original.job.digest(),
            "approved_quantity": D(2),
        }
    )
    filled = FilledOriginalRiskUnitCandidate.model_validate(
        {**_native_fields(base.original_risk), "original": risk}
    )
    newly_known = {
        FinancialEpisodeMissing.FEE_SOURCE_REFERENCE,
        FinancialEpisodeMissing.FUNDING_SOURCE_REFERENCE,
        FinancialEpisodeMissing.COST_POLICY_REFERENCE,
        FinancialEpisodeMissing.SOURCE_REFERENCE,
        FinancialEpisodeMissing.SOURCE_SHA256,
    }
    document = LabFinancialEpisodeDocument.model_validate(
        {
            **_native_fields(base),
            "job": original.job,
            "original_risk": filled,
            "fee_source_ref": "fee:posted-original",
            "funding_source_ref": "funding:posted-original",
            "cost_policy_ref": "policy:cost",
            "source_ref": "source:native-cash",
            "source_sha256": "e" * 64,
            "missing_facts": tuple(
                reason for reason in base.missing_facts if reason not in newly_known
            ),
        }
    )
    return FinancialEpisodeRecord(
        experiment_ref=original.job.experiment.experiment_ref,
        trial_ref=original.job.trial_ref,
        sequence=1,
        context=original.job.context,
        document=document,
    )


def test_original_registration_covers_all_jobs_without_replacing_the_grid_hash() -> None:
    declaration, cases = registered_cases()
    assert declaration.manifest.original_grid_sha256 == cases[0].job.experiment.grid_sha256
    assert declaration.manifest.target.content_sha256() in cases[0].job.experiment.hypothesis
    assert tuple(case.case_ref for case in declaration.manifest.cases) == ("case:0", "case:1")
    assert declaration.cohort().case_refs == ("case:0", "case:1")
    points = tuple(
        GridPoint(trial_ref=item.job.trial_ref, parameters_sha256=item.job.parameters_sha256)
        for item in cases
    )
    document = canonical_bytes([point.model_dump(mode="json") for point in points])
    source = RegistrationSource(
        kind="GRID",
        ref=declaration.manifest.original_grid_source_ref,
        document_json=document.decode("utf-8"),
        sha256=hashlib.sha256(document).hexdigest(),
    )
    registration = Registration(experiment=cases[0].job.experiment, grid=points)
    with pytest.raises(ValueError, match="exact registered grid"):
        prepare_case_manifest(
            declaration.manifest.target,
            registration,
            source,
            cases[:1],
            source_scope_ref=declaration.manifest.source_scope_ref,
        )
    raw = declaration.canonical_bytes()
    assert ProspectiveCaseSetV1.from_bytes(raw) == declaration
    changed = {**_native_fields(declaration.manifest), "cases": (cases[0].case, cases[0].case)}
    with pytest.raises(ValidationError, match="once"):
        type(declaration.manifest).model_validate(changed)


def test_closed_case_codec_keeps_actual_cancelled_partial_and_rejects_missing_cash() -> None:
    declaration, (original,) = registered_cases(1)
    record = filled_record(original)
    native = closure(
        declaration,
        original.case,
        OutcomeStatus.FILLED,
        cash=D(1),
        quantity=D(1),
        episode_sha256=record.digest(),
    )
    assert ProspectiveCaseClosureV1.from_bytes(native.canonical_bytes()) == native
    assert native.coverage is not None
    assert native.coverage.order_status is OrderStatus.CANCELED
    with pytest.raises(ValidationError, match="cash"):
        ProspectiveCaseClosureV1.model_validate(
            {**_native_fields(native), "native_net_cashflow": None}
        )
    with pytest.raises(ValidationError):
        ProspectiveCaseClosureV1.model_validate({**_native_fields(native), "accepted": True})


def test_filled_case_uses_frozen_declared_risk_and_never_the_postfill_trade_r() -> None:
    declaration, (original,) = registered_cases(1)
    record = filled_record(original)
    native = closure(
        declaration,
        original.case,
        OutcomeStatus.FILLED,
        cash=D(1),
        quantity=D(1),
        episode_sha256=record.digest(),
    )
    outcome = outcome_from_case_closure(declaration, original.case, native, episode=record)
    assert outcome.status is OutcomeStatus.FILLED
    assert outcome.basis is OutcomeBasis.BACKTEST
    assert outcome.net_pnl == D(1)
    assert outcome.initial_risk == D(20)
    assert record.document.original_risk.risk_unit == ExactRatio(numerator=3, denominator=1)
    assert Fraction(outcome.net_pnl) / Fraction(outcome.initial_risk) == Fraction(1, 20)
    assert (
        Fraction(outcome.net_pnl) / Fraction(outcome.initial_risk)
        != record.document.net_r.fraction()
    )


def test_not_filled_retains_nonzero_native_cost_and_void_is_explicit() -> None:
    declaration, (original,) = registered_cases(1)
    native = closure(declaration, original.case, OutcomeStatus.NOT_FILLED, cash=D(-2))
    outcome = outcome_from_case_closure(declaration, original.case, native, episode=None)
    assert (outcome.status, outcome.net_pnl, outcome.initial_risk) == (
        OutcomeStatus.NOT_FILLED,
        D(-2),
        D(20),
    )
    assert native.native_net_cashflow != 0
    unknown = closure(declaration, original.case, OutcomeStatus.UNKNOWN, cash=None)
    assert (
        outcome_from_case_closure(declaration, original.case, unknown, episode=None).status
        is OutcomeStatus.UNKNOWN
    )
    pending = closure(declaration, original.case, OutcomeStatus.PENDING, cash=None)
    retained = outcome_from_case_closure(declaration, original.case, pending, episode=None)
    assert retained.status is OutcomeStatus.PENDING
    assert "CASE_PENDING" in retained.missing_facts
    void = closure(declaration, original.case, OutcomeStatus.VOID, cash=None)
    assert void.void_reason_ref == "protocol:void-window"


def test_all_missing_failed_and_aborted_cases_remain_in_the_denominator() -> None:
    declaration, cases = registered_cases()
    aborted = RunEntry(kind="RUN_ABORTED", job=cases[0].job, seal_sha256=None)
    failed = RunEntry(kind="RUN_FAILED", job=cases[1].job, seal_sha256=None)
    results = tuple(
        LabCaseResultData(original.job, original.manifest, None, (), f"run:{index}", run)
        for index, (original, run) in enumerate(zip(cases, (aborted, failed), strict=True))
    )
    batch = prospective_outcomes(declaration, results)
    assert tuple(outcome.case_ref for outcome in batch.outcomes) == declaration.cohort().case_refs
    assert all(outcome.status is OutcomeStatus.UNKNOWN for outcome in batch.outcomes)
    assert batch.outcomes[0].missing_facts == ("CASE_RUN_ABORTED",)
    assert batch.outcomes[1].missing_facts == ("CASE_RUN_FAILED",)
    assert batch.estimate().expected_r is None
    missing = prospective_outcomes(declaration, ())
    assert len(missing.outcomes) == len(cases)
    assert all(outcome.status is OutcomeStatus.UNKNOWN for outcome in missing.outcomes)


def test_a_valid_completed_old_runseal_with_one_episode_does_not_invent_case_closure() -> None:
    declaration, (original,) = registered_cases(1)
    record = filled_record(original)
    trial = TrialRecord(
        experiment_ref=original.job.experiment.experiment_ref,
        trial_ref=original.job.trial_ref,
        sequence=0,
        context=original.job.context,
        job_sha256=original.job.digest(),
        outcome="COMPLETED",
    )
    records = (trial, record)
    seal = RunSeal.build(original.job, original.manifest, records)
    assert seal.verify(original.job, original.manifest, records)
    run = RunEntry(kind="RUN_COMPLETED", job=original.job, seal_sha256=seal.sha256)
    result = LabCaseResultData(original.job, original.manifest, seal, records, "run:original", run)
    batch = prospective_outcomes(declaration, (result,))
    assert len(batch.outcomes) == 1
    assert batch.outcomes[0].status is OutcomeStatus.UNKNOWN
    assert batch.outcomes[0].missing_facts == ("PROSPECTIVE_CASE_RECORD_UNAVAILABLE",)
    assert batch.estimate().expected_r is None
    duplicates = prospective_outcomes(declaration, (result, result))
    assert duplicates.outcomes[0].missing_facts == ("DUPLICATE_CASE_RESULT",)


def test_short_horizon_and_cross_case_binding_stay_unknown_without_renewal() -> None:
    declaration, (original,) = registered_cases(1)
    native = closure(declaration, original.case, OutcomeStatus.NOT_FILLED)
    assert native.coverage is not None
    short = CaseClosureEvidenceV1.model_validate(
        {**_native_fields(native.coverage), "covered_through_ns": original.case.target_end_ns - 1}
    )
    incomplete = ProspectiveCaseClosureV1.model_validate(
        {**_native_fields(native), "coverage": short}
    )
    outcome = outcome_from_case_closure(declaration, original.case, incomplete, episode=None)
    assert outcome.status is OutcomeStatus.UNKNOWN
    assert outcome.net_pnl is None
    crossed = ProspectiveCaseClosureV1.model_validate(
        {**_native_fields(native), "case_manifest_sha256": "f" * 64}
    )
    assert (
        outcome_from_case_closure(declaration, original.case, crossed, episode=None).status
        is OutcomeStatus.UNKNOWN
    )
