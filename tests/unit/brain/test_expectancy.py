"""Net expectancy uses a complete frozen cohort and actual net cashflows."""

from decimal import Decimal
from fractions import Fraction

import pytest

from trader.agent.brain.expectancy import ExpectancyComparison, expectancy_of
from trader_domain.brain_expectancy import (
    ExpectancyCohortV1,
    NetProfitOutcomeV1,
    NetProfitTargetV1,
    OutcomeBasis,
    OutcomeStatus,
    VoidPolicy,
)


def target(
    *, horizon_ns: int = 100, void_policy: VoidPolicy = VoidPolicy.HOLD
) -> NetProfitTargetV1:
    return NetProfitTargetV1(
        protocol_ref="protocol/net-event/1",
        entry_policy_ref="entry/original",
        fill_policy_ref="fill/original",
        exit_policy_ref="exit/original",
        cost_policy_ref="cost/original",
        conversion_policy_ref="conversion/original",
        horizon_ns=horizon_ns,
        currency="USDT",
        basis=OutcomeBasis.BACKTEST,
        not_filled_policy="NET_CASHFLOW_PER_DECLARED_RISK",
        void_policy=void_policy,
    )


def outcome(
    given: NetProfitTargetV1,
    case: str,
    net: Decimal | None,
    *,
    status: OutcomeStatus = OutcomeStatus.FILLED,
) -> NetProfitOutcomeV1:
    return NetProfitOutcomeV1(
        case_ref=case,
        target_sha256=given.content_sha256(),
        source_scope_ref="original/finite-evaluation",
        source_ref="source/" + case,
        status=status,
        basis=given.basis,
        currency=given.currency,
        net_pnl=net,
        initial_risk=Decimal(100),
        component_refs=("fills/original", "fees/original", "funding/original"),
        missing_facts=(),
    )


def cohort(given: NetProfitTargetV1, *cases: str) -> ExpectancyCohortV1:
    return ExpectancyCohortV1(
        cohort_ref="cohort/original",
        target_sha256=given.content_sha256(),
        source_scope_ref="original/finite-evaluation",
        case_refs=cases,
    )


def test_complete_cohort_keeps_never_filled_cost_and_exact_fraction() -> None:
    given = target()
    rows = (
        outcome(given, "loss", Decimal(-100)),
        outcome(given, "win", Decimal(200)),
        outcome(given, "never-filled", Decimal(-1), status=OutcomeStatus.NOT_FILLED),
    )
    result = expectancy_of(given, cohort(given, "win", "loss", "never-filled"), rows)
    assert result.expected_r == Fraction(33, 100)
    assert result.included_count == 3
    assert result.not_filled_count == 1
    assert result.compare(Decimal("0.33")) is ExpectancyComparison.AT_OR_ABOVE
    assert result.compare(Decimal("0.33000000000000000000001")) is ExpectancyComparison.BELOW


@pytest.mark.parametrize("status", [OutcomeStatus.PENDING, OutcomeStatus.UNKNOWN])
def test_unresolved_case_cannot_be_dropped(status: OutcomeStatus) -> None:
    given = target()
    rows = (outcome(given, "win", Decimal(200)), outcome(given, "open", None, status=status))
    result = expectancy_of(given, cohort(given, "win", "open"), rows)
    assert result.expected_r is None
    assert result.compare(Decimal("0.1")) is ExpectancyComparison.UNKNOWN


def test_closed_winners_only_are_incomplete() -> None:
    given = target()
    result = expectancy_of(
        given, cohort(given, "win", "loss"), (outcome(given, "win", Decimal(200)),)
    )
    assert result.reason == "EXPECTANCY_COHORT_INCOMPLETE"


def test_never_filled_missing_costs_are_not_zero() -> None:
    given = target()
    row = outcome(given, "never-filled", None, status=OutcomeStatus.NOT_FILLED)
    result = expectancy_of(given, cohort(given, "never-filled"), (row,))
    assert result.reason == "EXPECTANCY_FINANCIAL_FACTS_UNAVAILABLE"


def test_repeated_outcome_does_not_multiply_expectancy() -> None:
    given = target()
    row = outcome(given, "win", Decimal(200))
    result = expectancy_of(given, cohort(given, "win"), (row, row))
    assert result.reason == "EXPECTANCY_OUTCOME_DUPLICATE"


def test_void_exclusion_must_be_in_the_original_target() -> None:
    given = target()
    rows = (
        outcome(given, "win", Decimal(100)),
        outcome(given, "void", None, status=OutcomeStatus.VOID),
    )
    assert expectancy_of(given, cohort(given, "win", "void"), rows).expected_r is None
    excluding = target(void_policy=VoidPolicy.EXCLUDE)
    new_rows = (
        outcome(excluding, "win", Decimal(100)),
        outcome(excluding, "void", None, status=OutcomeStatus.VOID),
    )
    result = expectancy_of(excluding, cohort(excluding, "win", "void"), new_rows)
    assert result.expected_r == 1
    assert result.void_count == 1


def test_cost_increase_cannot_raise_expected_r() -> None:
    given = target()
    declared = cohort(given, "one", "two")
    original = (outcome(given, "one", Decimal(120)), outcome(given, "two", Decimal(-80)))
    dearer = (outcome(given, "one", Decimal(110)), outcome(given, "two", Decimal(-90)))
    first, second = expectancy_of(given, declared, original), expectancy_of(given, declared, dearer)
    assert first.expected_r == Fraction(1, 5)
    assert second.expected_r == Fraction(1, 10)


def test_changed_target_needs_a_distinct_cohort() -> None:
    given = target()
    changed = target(horizon_ns=101)
    result = expectancy_of(changed, cohort(given, "one"), (outcome(given, "one", Decimal(100)),))
    assert result.reason == "EXPECTANCY_TARGET_MISMATCH"


def test_unknown_keeps_full_manifest_counts_and_references() -> None:
    given = target(void_policy=VoidPolicy.EXCLUDE)
    rows = (
        outcome(given, "open", None, status=OutcomeStatus.PENDING),
        outcome(given, "never-filled", Decimal(-1), status=OutcomeStatus.NOT_FILLED),
        outcome(given, "void", None, status=OutcomeStatus.VOID),
        outcome(given, "win", Decimal(100)),
    )
    result = expectancy_of(given, cohort(given, "open", "never-filled", "void", "win"), rows)
    assert result.expected_r is None
    assert result.reason == "EXPECTANCY_OUTCOME_UNRESOLVED"
    assert result.case_count == 4
    assert result.included_count == 2
    assert result.not_filled_count == 1
    assert result.void_count == 1
    assert result.source_refs == (
        "source/open", "source/never-filled", "source/void", "source/win"
    )
