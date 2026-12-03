"""Declared mark operands on real native financial closures, without report claims.

Marks in these fixtures are explicitly synthetic observations. They are not a
capture supplier, LP5.2 evidence, a successful strategy or physical isolation.
The real original finance/shortfall paths produce every financial result.
"""

from decimal import Decimal
from fractions import Fraction

import pytest

from tests.unit.lab.test_financial_document import closure, references
from tests.unit.lab.test_reference_lifecycle import closed_source
from tests.unit.learn.test_adapt import changed
from trader_domain.exchange_models import PositionDirection, Side
from trader_domain.lab_financial_document import LabFinancialEpisodeDocument
from trader_domain.latency_model import Profile
from trader_domain.learn_records import (
    CashEvent,
    EntryLeg,
    ExitLeg,
    Shortfall,
    ShortfallInput,
    shortfall,
)
from trader_domain.venues import margin_model_of
from trader_lab import report_source as source_module
from trader_lab.financial_document import financial_episode_document
from trader_lab.report_source import ReportShortfallSource, report_shortfall_source

_SOURCE_BYTES = 1_048_576
D = Decimal


def source_case(profile: Profile) -> tuple[LabFinancialEpisodeDocument, ShortfallInput]:
    job, instrument, snapshots = closed_source()
    snapshot = next(row for row in snapshots if row.profile is profile)
    document = financial_episode_document(
        job, closure(job, instrument, snapshot), snapshot, references()
    )
    original = document.original_risk.original
    fills = {row.source_fill_index: row for row in document.fills}
    return document, ShortfallInput(
        margin_model=margin_model_of(original.key.segment),
        side=PositionDirection.LONG if original.side is Side.BUY else PositionDirection.SHORT,
        settlement_asset=original.settlement_asset,
        contract_multiplier=original.contract_multiplier,
        planned_entry=original.planned_entry,
        planned_stop=original.initial_stop,
        decision_mark=D("101"),
        entries=tuple(
            EntryLeg(
                quantity=fills[index].quantity,
                fill_price=fills[index].price,
                arrival_mark=D("102"),
                exchange_ns=fills[index].exchange_ns,
            )
            for index in document.entry_fill_indices
        ),
        exits=tuple(
            ExitLeg(
                quantity=fills[index].quantity,
                fill_price=fills[index].price,
                decision_mark=D("103"),
                exchange_ns=fills[index].exchange_ns,
            )
            for index in document.exit_fill_indices
        ),
        fees=tuple(
            CashEvent(
                event_ref=row.fill_sha256,
                asset=document.commission_asset,
                amount=row.commission,
                at_ns=row.exchange_ns,
                liquidity="MAKER" if row.maker else "TAKER",
            )
            for row in document.fills
        ),
        funding=tuple(
            CashEvent(
                event_ref=row.transaction_id,
                asset=document.cash_settlement_currency,
                amount=row.amount,
                at_ns=row.exchange_ns,
                liquidity="FUNDING",
            )
            for row in document.funding
        ),
        observed_net_pnl=document.native_cash_change.display(),
        observed_ledger_ref=document.original_risk.snapshot_sha256,
    )


@pytest.mark.parametrize("profile", [Profile.BASE, Profile.STRESS])
def test_original_shortfall_is_computed_once_and_preserves_native_cash_exactly(
    profile: Profile, monkeypatch: pytest.MonkeyPatch
) -> None:
    document, execution = source_case(profile)
    calls = 0
    original = shortfall

    def measured_shortfall(value: ShortfallInput) -> Shortfall:
        nonlocal calls
        calls += 1
        return original(value)

    monkeypatch.setattr(source_module, "shortfall", measured_shortfall)
    result = report_shortfall_source(
        document,
        execution,
        decision=None,
        max_source_bytes=_SOURCE_BYTES,
        checkpoint=lambda: None,
    )

    # Independent weighted-fill/cash oracle, not the shortfall component formula.
    sign = 1 if execution.side is PositionDirection.LONG else -1
    entries = sum(
        (Fraction(row.quantity) * Fraction(row.fill_price) for row in execution.entries),
        Fraction(),
    )
    exits = sum(
        (Fraction(row.quantity) * Fraction(row.fill_price) for row in execution.exits), Fraction()
    )
    gross = sign * Fraction(execution.contract_multiplier) * (exits - entries)
    risk = document.original_risk.risk_unit.fraction()
    assert result.gross_r.fraction() == gross / risk
    assert result.observed_cost_r is not None
    assert result.observed_cost_r.fraction() == gross / risk - document.net_r.fraction()
    assert result.decomposition.observed_net_r == document.net_r
    assert result.financial is document
    assert result.execution is execution
    assert result.decision is None
    assert ReportShortfallSource.from_bytes(result.canonical_bytes()) == result
    assert calls == 1


@pytest.mark.parametrize("missing", ["fees", "funding", "observation"])
def test_missing_cash_facts_remain_unknown_without_a_report_or_zero_cost(missing: str) -> None:
    document, execution = source_case(Profile.BASE)
    if missing == "observation":
        execution = changed(execution, observed_net_pnl=None, observed_ledger_ref=None)
    else:
        execution = changed(execution, **{missing: None})

    result = report_shortfall_source(
        document,
        execution,
        decision=None,
        max_source_bytes=_SOURCE_BYTES,
        checkpoint=lambda: None,
    )

    assert result.observed_cost_r is None
    assert result.financial.net_r == document.net_r
    assert result.execution == execution
    assert result.financial.missing_bindings == document.missing_bindings
    assert result.financial.missing_facts == document.missing_facts


def test_changed_native_fee_is_refused_before_the_economic_kernel(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    document, execution = source_case(Profile.BASE)
    assert execution.fees
    fees = (changed(execution.fees[0], amount=execution.fees[0].amount + D("0.01")),)
    execution = changed(execution, fees=(*fees, *execution.fees[1:]))

    def unexpected_kernel(_value: ShortfallInput) -> Shortfall:
        raise AssertionError("unrelated native amounts must not reach economic computation")

    monkeypatch.setattr(source_module, "shortfall", unexpected_kernel)
    with pytest.raises(ValueError, match="ORIGINAL_NATIVE_FEES"):
        report_shortfall_source(
            document,
            execution,
            decision=None,
            max_source_bytes=_SOURCE_BYTES,
            checkpoint=lambda: None,
        )


def test_actual_cash_reference_is_retained_without_inventing_a_snapshot_only_grammar() -> None:
    document, execution = source_case(Profile.BASE)
    execution = changed(execution, observed_ledger_ref="synthetic-original-LAB-cash-capture")

    result = report_shortfall_source(
        document,
        execution,
        decision=None,
        max_source_bytes=_SOURCE_BYTES,
        checkpoint=lambda: None,
    )

    assert result.execution.observed_ledger_ref == execution.observed_ledger_ref
    assert result.financial.original_risk.snapshot_sha256 == document.original_risk.snapshot_sha256
    assert result.decomposition.observed_net_r == document.net_r


def test_changed_native_cash_is_not_used_for_an_observed_return() -> None:
    document, execution = source_case(Profile.BASE)
    assert execution.observed_net_pnl is not None
    execution = changed(execution, observed_net_pnl=execution.observed_net_pnl + D("0.01"))

    with pytest.raises(ValueError, match="ORIGINAL_NATIVE_CASH_REQUIRED"):
        report_shortfall_source(
            document,
            execution,
            decision=None,
            max_source_bytes=_SOURCE_BYTES,
            checkpoint=lambda: None,
        )


def test_original_source_allocation_and_cancellation_are_not_renewed() -> None:
    document, execution = source_case(Profile.BASE)

    with pytest.raises(ValueError, match="BYTE_ALLOCATION_EXHAUSTED"):
        report_shortfall_source(
            document,
            execution,
            decision=None,
            max_source_bytes=1,
            checkpoint=lambda: None,
        )

    def cancelled() -> None:
        raise TimeoutError("original processing budget ended")

    with pytest.raises(TimeoutError, match="original processing budget ended"):
        report_shortfall_source(
            document,
            execution,
            decision=None,
            max_source_bytes=_SOURCE_BYTES,
            checkpoint=cancelled,
        )
