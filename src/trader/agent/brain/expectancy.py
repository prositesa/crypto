"""Evaluate a complete original opportunity cohort in exact net R.

This is an estimate over separately labelled financial outcomes, not a
direction-probability formula. It does not submit orders or grant authority.
An original-source adapter still has to prove prospective policy publication,
complete outcome coverage and native financial provenance before admission.
"""

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from fractions import Fraction

from trader_domain.brain_expectancy import (
    ExpectancyCohortV1,
    NetProfitOutcomeV1,
    NetProfitTargetV1,
    OutcomeStatus,
    VoidPolicy,
)


class ExpectancyComparison(StrEnum):
    UNKNOWN = "UNKNOWN"
    BELOW = "BELOW_THRESHOLD"
    AT_OR_ABOVE = "AT_OR_ABOVE_THRESHOLD"


@dataclass(frozen=True, slots=True)
class ExpectancyEstimate:
    """An exact point estimate with coverage; no calibration/admission claim."""

    target_sha256: str
    cohort_ref: str
    case_count: int
    included_count: int
    not_filled_count: int
    void_count: int
    expected_r: Fraction | None
    source_refs: tuple[str, ...]
    reason: str | None

    def compare(self, minimum_r: Decimal) -> ExpectancyComparison:
        """Compare exactly; the caller supplies its actual HUMAN threshold."""
        if not minimum_r.is_finite():
            raise ValueError("minimum expected R must be finite")
        if self.expected_r is None:
            return ExpectancyComparison.UNKNOWN
        return (
            ExpectancyComparison.AT_OR_ABOVE
            if self.expected_r >= Fraction(minimum_r)
            else ExpectancyComparison.BELOW
        )


def expectancy_of(
    target: NetProfitTargetV1,
    cohort: ExpectancyCohortV1,
    outcomes: tuple[NetProfitOutcomeV1, ...],
) -> ExpectancyEstimate:
    """Include every declared opportunity once, including never-filled costs.

    Outcomes may arrive in any order. Duplicate/cross-target cases, absent
    cases, unresolved financial facts or pending results yield UNKNOWN rather
    than silently selecting a profitable/closed subset. VOID exclusion is
    allowed only by the target's explicit predeclared rule.
    """
    target_sha = target.content_sha256()
    values: list[Fraction] = []
    refs: list[str] = []
    not_filled = voids = 0

    def result(reason: str | None) -> ExpectancyEstimate:
        return ExpectancyEstimate(
            target_sha,
            cohort.cohort_ref,
            len(cohort.case_refs),
            len(values),
            not_filled,
            voids,
            None if reason is not None else sum(values, Fraction()) / len(values),
            tuple(refs),
            reason,
        )

    ordered = _cohort_outcomes(target_sha, cohort, outcomes)
    if isinstance(ordered, str):
        return result(ordered)
    for outcome in ordered:
        value = _outcome_value(target, cohort, outcome)
        refs.append(outcome.source_ref)
        if isinstance(value, str):
            return result(value)
        if outcome.status is OutcomeStatus.VOID:
            voids += 1
        if value is not None:
            values.append(value)
        if outcome.status is OutcomeStatus.NOT_FILLED:
            not_filled += 1
    return result(None if values else "EXPECTANCY_NO_ELIGIBLE_OUTCOMES")


def _cohort_outcomes(
    target_sha: str,
    cohort: ExpectancyCohortV1,
    outcomes: tuple[NetProfitOutcomeV1, ...],
) -> tuple[NetProfitOutcomeV1, ...] | str:
    if cohort.target_sha256 != target_sha:
        return "EXPECTANCY_TARGET_MISMATCH"
    if not cohort.case_refs:
        return "EXPECTANCY_COHORT_EMPTY"
    if len(set(cohort.case_refs)) != len(cohort.case_refs):
        return "EXPECTANCY_COHORT_DUPLICATE"
    by_case = {outcome.case_ref: outcome for outcome in outcomes}
    if len(by_case) != len(outcomes):
        return "EXPECTANCY_OUTCOME_DUPLICATE"
    if set(by_case) != set(cohort.case_refs):
        return "EXPECTANCY_COHORT_INCOMPLETE"
    return tuple(by_case[case_ref] for case_ref in cohort.case_refs)


def _outcome_value(
    target: NetProfitTargetV1,
    cohort: ExpectancyCohortV1,
    outcome: NetProfitOutcomeV1,
) -> Fraction | str | None:
    if (
        outcome.target_sha256 != cohort.target_sha256
        or outcome.source_scope_ref != cohort.source_scope_ref
        or outcome.basis is not target.basis
        or outcome.currency != target.currency
    ):
        return "EXPECTANCY_OUTCOME_SCOPE_MISMATCH"
    if outcome.status is OutcomeStatus.VOID:
        return "EXPECTANCY_VOID_UNRESOLVED" if target.void_policy is VoidPolicy.HOLD else None
    if outcome.status in (OutcomeStatus.PENDING, OutcomeStatus.UNKNOWN):
        return "EXPECTANCY_OUTCOME_UNRESOLVED"
    if (
        outcome.missing_facts
        or not outcome.component_refs
        or outcome.net_pnl is None
        or outcome.initial_risk is None
    ):
        return "EXPECTANCY_FINANCIAL_FACTS_UNAVAILABLE"
    return Fraction(outcome.net_pnl) / Fraction(outcome.initial_risk)
