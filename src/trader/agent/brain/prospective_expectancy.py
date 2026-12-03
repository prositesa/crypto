"""All declared prospective cases over the original lab DATA/seal contracts.

The original Core source must separately verify RegisteredBatch/registration
Audit and each sealed trial origin before entry admission. A valid RunSeal or
copied valid DATA is not that custody. Existing closed-episode-only results do
not supply the missing prospective case-result record.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from typing import TYPE_CHECKING, Protocol

from trader.agent.brain.expectancy import ExpectancyEstimate, expectancy_of
from trader_domain.brain_expectancy import NetProfitOutcomeV1, OutcomeBasis, OutcomeStatus
from trader_domain.risk_intent import RiskBook

if TYPE_CHECKING:
    from trader_domain.brain_expectancy_declaration import (
        ProspectiveCaseClosureV1,
        ProspectiveCaseSetV1,
        ProspectiveCaseV1,
    )
    from trader_domain.lab_ledger import RunEntry
    from trader_domain.lab_records import FinancialEpisodeRecord, LabRecord, RunSeal
    from trader_domain.lab_spec import JobSpec, RunManifest
    from trader_domain.learn_records import ExactRatio


LAB_CASE_RECORD_KIND = "PROSPECTIVE_CASE_OUTCOME"
"""Proposed original P12 record discriminator; P12 alone owns its admitted union."""


class OriginalCaseClosureReader(Protocol):
    """Pure projection supplied by the owner of that original admitted record.

    No reader is implemented by guessing a completed trial or first episode.
    The old 3357 LabRecord union has no such kind and therefore stays UNKNOWN.
    """

    def __call__(self, record: LabRecord) -> ProspectiveCaseClosureV1 | None: ...


@dataclass(frozen=True, slots=True)
class LabCaseResultData:
    job: JobSpec
    manifest: RunManifest
    seal: RunSeal | None
    records: tuple[LabRecord, ...]
    source_ref: str
    run_entry: RunEntry | None = None


@dataclass(frozen=True, slots=True)
class ProspectiveOutcomes:
    declaration: ProspectiveCaseSetV1
    outcomes: tuple[NetProfitOutcomeV1, ...]
    unmatched_result_refs: tuple[str, ...]

    def estimate(self) -> ExpectancyEstimate:
        return expectancy_of(
            self.declaration.manifest.target, self.declaration.cohort(), self.outcomes
        )


def _refs(*groups: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(ref for group in groups for ref in group))


def _unknown(
    declaration: ProspectiveCaseSetV1,
    case: ProspectiveCaseV1,
    reason: str,
    *,
    source_ref: str | None = None,
    components: tuple[str, ...] = (),
    missing_facts: tuple[str, ...] = (),
    status: OutcomeStatus = OutcomeStatus.UNKNOWN,
) -> NetProfitOutcomeV1:
    return NetProfitOutcomeV1(
        case_ref=case.case_ref,
        target_sha256=declaration.manifest.target.content_sha256(),
        source_scope_ref=declaration.manifest.source_scope_ref,
        source_ref=case.case_ref if source_ref is None else source_ref,
        status=status,
        basis=OutcomeBasis.BACKTEST,
        currency=declaration.manifest.target.currency,
        net_pnl=None,
        initial_risk=case.declared_risk.amount,
        component_refs=_refs(
            (
                declaration.registration_source_ref,
                case.source_pit_ref,
                case.declared_risk.source_ref,
            ),
            components,
        ),
        missing_facts=_refs((reason,), missing_facts),
    )


def _decimal_cash(value: ExactRatio) -> Decimal | None:
    """Preserve an exact finite native amount; never use display()/rounding."""
    original = value.fraction()
    denominator = original.denominator
    twos = fives = 0
    while denominator % 2 == 0:
        denominator //= 2
        twos += 1
    while denominator % 5 == 0:
        denominator //= 5
        fives += 1
    if denominator != 1:
        return None
    scale = max(twos, fives)
    integer = original.numerator * 2 ** (scale - twos) * 5 ** (scale - fives)
    digits = tuple(int(char) for char in str(abs(integer)))
    return Decimal((int(integer < 0), digits, -scale))


def _closure_matches(
    declaration: ProspectiveCaseSetV1, case: ProspectiveCaseV1, closure: ProspectiveCaseClosureV1
) -> bool:
    manifest = declaration.manifest
    return (
        case in manifest.cases
        and closure.case_manifest_sha256 == manifest.digest()
        and closure.case_registration_source_ref == declaration.registration_source_ref
        and closure.case_ref == case.case_ref
        and closure.experiment_sha256 == manifest.experiment_sha256
        and closure.job_sha256 == case.job_sha256
        and closure.run_manifest_sha256 == case.run_manifest_sha256
        and closure.target_sha256 == manifest.target.content_sha256()
        and closure.source_scope_ref == manifest.source_scope_ref
        and closure.data_manifest_sha256 == case.data_manifest_sha256
        and closure.book is case.book is RiskBook.BACKTEST
        and closure.hypothetical is case.hypothetical is True
        and closure.execution_profile == case.execution_profile
        and closure.declared_risk == case.declared_risk
    )


def _episode_within_target(case: ProspectiveCaseV1, episode: FinancialEpisodeRecord) -> bool:
    """Bind original decision and every posted cash event to the declared cut.

    The native lifecycle freezes ending cash at the final closing exit fill.
    Its fill/funding rows carry event times; boundary ordinals are not times.
    """
    document = episode.document
    event_times = (
        document.original_risk.original.decision_ns,
        *(fill.exchange_ns for fill in document.fills),
        *(income.exchange_ns for income in document.funding),
    )
    return all(case.target_start_ns <= at <= case.target_end_ns for at in event_times)


def _filled_components(
    case: ProspectiveCaseV1,
    closure: ProspectiveCaseClosureV1,
    episode: FinancialEpisodeRecord | None,
    currency: str,
    cost_policy_ref: str,
) -> tuple[str, ...] | None:
    coverage = closure.coverage
    if episode is None or coverage is None:
        return None
    document = episode.document
    cash = _decimal_cash(document.native_cash_change)
    if (
        hashlib.sha256(episode.canonical_bytes()).hexdigest()
        != closure.financial_episode_record_sha256
        or document.job.digest() != case.job_sha256
        or not _episode_within_target(case, episode)
        or document.job.context.book is not RiskBook.BACKTEST
        or not document.job.context.hypothetical
        or document.profile.value != case.execution_profile
        or document.cash_settlement_currency != currency
        or cash is None
        or cash != closure.native_net_cashflow
        or document.entry_quantity.fraction() != Fraction(coverage.filled_quantity)
        or document.cost_policy_ref != cost_policy_ref
        or document.fee_source_ref is None
        or document.funding_source_ref is None
        or document.source_ref is None
        or document.source_sha256 is None
    ):
        return None
    return (document.fee_source_ref, document.funding_source_ref, document.source_ref)


def outcome_from_case_closure(
    declaration: ProspectiveCaseSetV1,
    case: ProspectiveCaseV1,
    closure: ProspectiveCaseClosureV1,
    *,
    episode: FinancialEpisodeRecord | None,
) -> NetProfitOutcomeV1:
    """Normalize matched case DATA only; this public function grants no custody.

    FILLED uses the original native cash after posted costs. The denominator is
    the case's prospectively frozen DECLARED risk, never the post-fill LR11
    risk_unit/net_r. Missing FX/cost/horizon/partial-fill facts remain UNKNOWN.
    """
    components = closure.component_refs
    if episode is not None:
        components = _refs(
            components,
            (episode.digest(),),
            () if episode.document.source_ref is None else (episode.document.source_ref,),
        )

    def unknown(
        reason: str, *, status: OutcomeStatus = OutcomeStatus.UNKNOWN
    ) -> NetProfitOutcomeV1:
        return _unknown(
            declaration,
            case,
            reason,
            source_ref=closure.source_ref,
            components=components,
            missing_facts=closure.missing_facts,
            status=status,
        )

    if not _closure_matches(declaration, case, closure):
        return unknown("CASE_DECLARATION_BINDING_UNAVAILABLE")
    target = declaration.manifest.target
    if closure.status in (OutcomeStatus.UNKNOWN, OutcomeStatus.PENDING):
        return unknown("CASE_OUTCOME_UNRESOLVED", status=closure.status)
    if closure.status is not OutcomeStatus.VOID:
        coverage = closure.coverage
        if (
            coverage is None
            or coverage.covered_from_ns > case.target_start_ns
            or coverage.covered_through_ns < case.target_end_ns
            or closure.cash_currency != target.currency
            or target.cost_policy_ref not in components
            or target.conversion_policy_ref not in components
        ):
            return unknown("CASE_COST_FX_OR_HORIZON_UNAVAILABLE")
        components = _refs(
            components,
            (coverage.order_ref, coverage.audit_ref, coverage.horizon_source_ref),
        )
        if closure.status is OutcomeStatus.FILLED:
            native_refs = _filled_components(
                case, closure, episode, target.currency, target.cost_policy_ref
            )
            if native_refs is None:
                return unknown("CASE_NATIVE_CASH_COST_OR_FILL_BINDING_UNAVAILABLE")
            components = _refs(components, native_refs)
        elif episode is not None:
            return unknown("CASE_NOT_FILLED_HAS_EPISODE")
    return NetProfitOutcomeV1(
        case_ref=case.case_ref,
        target_sha256=target.content_sha256(),
        source_scope_ref=declaration.manifest.source_scope_ref,
        source_ref=closure.source_ref,
        status=closure.status,
        basis=OutcomeBasis.BACKTEST,
        currency=target.currency,
        net_pnl=closure.native_net_cashflow,
        initial_risk=case.declared_risk.amount,
        component_refs=components,
        missing_facts=closure.missing_facts,
    )


def _original_run_problem(case: ProspectiveCaseV1, result: LabCaseResultData) -> str | None:
    result.manifest.require_job(result.job)
    run = result.run_entry
    if run is not None and run.job != result.job:
        return "CASE_ORIGINAL_RUN_BINDING_MISMATCH"
    if run is not None and run.kind != "RUN_COMPLETED":
        return "CASE_RUN_FAILED" if run.kind == "RUN_FAILED" else "CASE_RUN_ABORTED"
    seal = result.seal
    if seal is None:
        return "CASE_ORIGINAL_SEAL_UNAVAILABLE"
    if (
        result.job.digest() != case.job_sha256
        or result.manifest.digest() != case.run_manifest_sha256
        or (run is not None and run.seal_sha256 != seal.sha256)
        or not seal.verify(result.job, result.manifest, result.records)
    ):
        return "CASE_ORIGINAL_SEAL_MISMATCH"
    return None


def _one_case(
    declaration: ProspectiveCaseSetV1,
    case: ProspectiveCaseV1,
    result: LabCaseResultData,
    reader: OriginalCaseClosureReader | None,
) -> NetProfitOutcomeV1:
    try:
        problem = _original_run_problem(case, result)
        if problem is not None:
            return _unknown(declaration, case, problem, source_ref=result.source_ref)
        records = [row for row in result.records if str(row.kind) == LAB_CASE_RECORD_KIND]
        if reader is None or len(records) != 1:
            return _unknown(
                declaration,
                case,
                "PROSPECTIVE_CASE_RECORD_UNAVAILABLE",
                source_ref=result.source_ref,
            )
        closure = reader(records[0])
        if closure is None:
            return _unknown(
                declaration, case, "CASE_CLOSURE_UNAVAILABLE", source_ref=result.source_ref
            )
        episodes = [row for row in result.records if row.kind == "FINANCIAL_EPISODE"]
        if len(episodes) > 1 or (
            episodes and result.records.index(episodes[0]) >= result.records.index(records[0])
        ):
            return _unknown(
                declaration,
                case,
                "CASE_EPISODE_CARDINALITY_OR_ORDER_UNAVAILABLE",
                source_ref=result.source_ref,
            )
        return outcome_from_case_closure(
            declaration, case, closure, episode=episodes[0] if episodes else None
        )
    except (ValueError, TypeError, ArithmeticError):
        return _unknown(
            declaration, case, "CASE_ORIGINAL_DATA_UNAVAILABLE", source_ref=result.source_ref
        )


def prospective_outcomes(
    declaration: ProspectiveCaseSetV1,
    results: tuple[LabCaseResultData, ...],
    *,
    read_case_closure: OriginalCaseClosureReader | None = None,
) -> ProspectiveOutcomes:
    """Produce exactly one outcome for EVERY declared case, including absent jobs.

    Existing 3357 COMPLETED trials/closed financial episodes stay UNKNOWN: they
    lack the original finite prospective case-result variant. P12 supplies its
    real admitted projection after implementing that variant and publisher.
    """
    declared_jobs = {case.job_sha256 for case in declaration.manifest.cases}
    extras = tuple(
        result.source_ref for result in results if result.job.digest() not in declared_jobs
    )
    outcomes = []
    for case in declaration.manifest.cases:
        matches = tuple(result for result in results if result.job.digest() == case.job_sha256)
        if extras:
            outcome = _unknown(declaration, case, "UNDECLARED_CASE_RESULT", components=extras)
        elif len(matches) != 1:
            outcome = _unknown(
                declaration,
                case,
                "CASE_RESULT_UNAVAILABLE" if not matches else "DUPLICATE_CASE_RESULT",
                components=tuple(result.source_ref for result in matches),
            )
        else:
            outcome = _one_case(declaration, case, matches[0], read_case_closure)
        outcomes.append(outcome)
    return ProspectiveOutcomes(declaration, tuple(outcomes), extras)
