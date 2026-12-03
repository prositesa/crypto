"""Original LR11 plans and actual partial entry fills, without synthetic trade R."""

from dataclasses import replace
from decimal import Decimal
from fractions import Fraction

import pytest

from tests.unit.lab.test_reference_finance import finance_case, runner
from trader_domain import lab_risk_unit as risk_module
from trader_domain.initial_risk import linear_initial_risk
from trader_domain.lab_risk_unit import (
    FilledOriginalRiskUnitCandidate,
    OriginalRiskUnitCandidate,
    filled_original_risk_unit_candidate,
    original_risk_unit_candidate,
)
from trader_domain.latency_model import Profile
from trader_domain.replay_events import event_order_key
from trader_domain.risk_records import content_hash
from trader_domain.venue_content import core_content
from trader_lab.finance import ReferenceFinanceSnapshot
from trader_lab.runner import AddressedCase

D = Decimal


def original_candidate(
    *, partial: bool = False, profile: Profile = Profile.BASE
) -> tuple[OriginalRiskUnitCandidate, ReferenceFinanceSnapshot, str]:
    job, event, operands, finance = finance_case(stress_latency_ns=2_000_000_000)
    assert operands.limits is not None
    job = job.model_copy(
        update={
            "context": job.context.model_copy(
                update={"limit_set_hash": operands.limits.content_hash}
            )
        }
    )
    if partial:
        original = finance.books[0]
        level = original.frame.asks[0]
        level = replace(
            level,
            quantity=operands.inputs.instruments[0].step,
            price=level.price + operands.inputs.instruments[0].tick,
        )
        finance = replace(
            finance,
            books=(replace(original, frame=replace(original.frame, asks=(level,))),),
        )
    result = runner(job, operands, finance).replay(
        ((event,),), (AddressedCase(event_order_key(event), operands),)
    )
    snapshot = next(item for item in result.financial if item.profile is profile)
    actual = snapshot.accepted[0]
    candidate = original_risk_unit_candidate(
        job=job,
        batch_id=content_hash("synthetic independently registered batch"),
        profile=profile,
        decision_ns=actual.at_ns,
        intent=actual.intent,
        verdict=actual.verdict,
        approval=actual.approval,
        instrument=operands.inputs.instruments[0],
    )
    order = next(
        item
        for item in snapshot.engine.orders
        if item.request.dispatch_key.intent_id == actual.intent.intent_id
    )
    return candidate, snapshot, order.order_id


def test_original_prices_approval_refs_and_spec_stay_distinct_before_any_risk_denominator() -> None:
    candidate, snapshot, _ = original_candidate()
    actual = snapshot.accepted[0]
    assert actual.intent.entry_price is not None
    assert actual.intent.protection is not None
    assert actual.intent.protection.stop is not None
    assert candidate.planned_entry == D(actual.intent.entry_price)
    assert candidate.initial_stop == D(actual.intent.protection.stop.trigger_price)
    assert candidate.approved_entry == actual.approval.entry_price
    assert candidate.approved_stop == actual.approval.stop.trigger_price
    assert candidate.approval_hash == actual.approval.approval_hash
    assert candidate.verdict_hash == actual.verdict.verdict_hash
    assert candidate.intent_sha256 == content_hash(actual.intent)
    assert candidate.contract_multiplier == 1
    assert candidate.settlement_asset == "USDT"
    assert OriginalRiskUnitCandidate.from_bytes(candidate.canonical_bytes()) == candidate


def test_lr11_denominator_uses_actual_partial_fill_quantity_and_original_plan_prices() -> None:
    candidate, snapshot, order_id = original_candidate(partial=True)
    filled = filled_original_risk_unit_candidate(candidate, snapshot.engine, order_id=order_id)
    assert filled is not None
    order = next(item for item in snapshot.engine.orders if item.order_id == order_id)
    actual_quantity = sum((Fraction(item.quantity) for item in order.fills), Fraction(0))
    assert actual_quantity < candidate.approved_quantity
    assert filled.actual_entry_quantity.fraction() == actual_quantity
    expected = (
        abs(Fraction(candidate.planned_entry) - Fraction(candidate.initial_stop))
        * actual_quantity
        * Fraction(candidate.contract_multiplier)
    )
    assert filled.risk_unit.fraction() == expected
    assert order.fills[0].price != candidate.planned_entry
    assert filled.entry_fills[0].quantity == order.fills[0].quantity
    assert filled.entry_fills[0].fill_sha256 == content_hash(core_content(order.fills[0]))
    assert filled.snapshot_sha256 == content_hash(core_content(snapshot.engine))
    assert FilledOriginalRiskUnitCandidate.from_bytes(filled.canonical_bytes()) == filled


def test_actual_pending_request_keeps_risk_unit_unknown_and_counterfactuals_do_not_mix() -> None:
    candidate, snapshot, order_id = original_candidate(profile=Profile.STRESS)
    assert not snapshot.engine.fills
    assert (
        filled_original_risk_unit_candidate(candidate, snapshot.engine, order_id=order_id) is None
    )
    _, other, _ = original_candidate(profile=Profile.BASE)
    with pytest.raises(ValueError, match="BASE/STRESS counterfactual"):
        filled_original_risk_unit_candidate(candidate, other.engine, order_id=order_id)


def test_actual_partial_lr11_delegates_original_plan_and_filled_quantity(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    candidate, snapshot, order_id = original_candidate(partial=True)
    calls: list[tuple[Decimal, Decimal, Fraction, Decimal]] = []

    def capture(
        *,
        planned_entry: Decimal,
        initial_stop: Decimal,
        quantity: Fraction,
        contract_multiplier: Decimal,
    ) -> Fraction:
        calls.append((planned_entry, initial_stop, quantity, contract_multiplier))
        return linear_initial_risk(
            planned_entry=planned_entry,
            initial_stop=initial_stop,
            quantity=quantity,
            contract_multiplier=contract_multiplier,
        )

    monkeypatch.setattr(risk_module, "linear_initial_risk", capture)
    filled = filled_original_risk_unit_candidate(candidate, snapshot.engine, order_id=order_id)
    assert calls == [(D("82760.00"), D("81518.60"), Fraction(1, 1000), D(1))]
    assert filled is not None
    assert filled.actual_entry_quantity.fraction() == Fraction(1, 1000)
    assert filled.risk_unit.fraction() == Fraction(6207, 5000)
