"""BEFORE: an unchanged closed episode cannot supply a cash cut after target H.

Original P12 registration/job and financial document constructors are reused.
This is declared DATA on the real interfaces, not native registration/custody.
Venue REJECTED plus known zero fills/owned terminal/audit/horizon/cash may be
NOT_FILLED under its declared policy; failed jobs are not that classification.
"""

from decimal import Decimal

from tests.unit.brain.test_prospective_expectancy import closure, filled_record, registered_cases
from trader.agent.brain.expectancy import expectancy_of
from trader.agent.brain.prospective_expectancy import outcome_from_case_closure
from trader_domain.brain_expectancy import OutcomeStatus


def test_same_original_episode_after_declared_horizon_stays_unresolved() -> None:
    # Freeze H and original experiment/job/manifest before observing its episode.
    declaration, (original,) = registered_cases(1, horizon_ns=25)
    case = original.case
    assert (case.target_start_ns, case.target_end_ns) == (0, 25)
    record = filled_record(original)
    document = record.document
    assert document.job == original.job
    assert document.original_risk.original.job_sha256 == case.job_sha256
    assert document.original_risk.original.decision_ns == 10
    assert tuple(fill.exchange_ns for fill in document.fills) == (20, 30)
    assert tuple(income.exchange_ns for income in document.funding) == (25,)
    assert document.fills[-1].exchange_ns > case.target_end_ns
    assert document.native_cash_change.fraction() == 1
    artifact_refs = (record.digest(), document.source_ref)
    assert artifact_refs[1] is not None
    native = closure(
        declaration,
        case,
        OutcomeStatus.FILLED,
        cash=Decimal(1),
        quantity=Decimal(1),
        episode_sha256=record.digest(),
        component_refs=(
            "policy:cost",
            "policy:fx",
            "cash:posted-original",
            record.digest(),
            artifact_refs[1],
        ),
    )
    outcome = outcome_from_case_closure(declaration, case, native, episode=record)
    assert all(ref in outcome.component_refs for ref in artifact_refs)
    assert outcome.status is OutcomeStatus.UNKNOWN
    estimate = expectancy_of(declaration.manifest.target, declaration.cohort(), (outcome,))
    assert estimate.expected_r is None
