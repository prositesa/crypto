"""Actual original initial guard source association; synthetic market math stays explicit."""

from decimal import Decimal

import pytest

from tests.unit.ctl import test_native_risk_config_source as native_risk
from tests.unit.ctl import test_paper_config_wiring as prior
from tests.unit.ctl.test_native_risk_policy_binding import _bound_case
from tests.unit.risk.test_memory_store import _unit
from trader.risk.memory_store import Committed
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_verify import verify_approval


@pytest.mark.parametrize("book", [RiskBook.PAPER, RiskBook.SIMULATION])
def test_real_finalized_original_guard_publishes_exact_financial_positive(book: RiskBook) -> None:
    runtime = native_risk._runtime(book=book)
    repository, owner = runtime.clock_bundle.repository, runtime.guard
    assert owner is not None
    binding = owner._binding
    assert binding is not None
    raw = binding.descriptor.__get__(binding.producer, binding.producer_type)
    assert raw["alive"] is False
    assert raw["stage"] == "ENDED"
    original = owner.capture().activation
    assert original is not None
    case = _bound_case(runtime)
    unit = _unit(repository, case)
    assert verify_approval(*case, unit.answer)
    assert unit.answer.approval is not None
    assert unit.answer.approval.quantity == Decimal(1)
    assert unit.answer.approval.entry_price == Decimal(100)
    assert case[5].guard == original.payload.facts
    assert case[5].ceiling == original.payload.profile.ceilings
    assert case[5].guard_origin == original.payload.origin
    working = case[3].working.model_dump_json()
    with prior._no_new_loader_or_clock_reads():
        result = repository.commit(unit)
    assert isinstance(result, Committed)
    assert not result.duplicate
    assert result.receipt.cash is not None
    assert result.receipt.cash.requirement.native_amount == Decimal("100.05")
    assert result.receipt.cash.held_native == 0
    assert case[3].working.model_dump_json() == working
    assert len(result.receipt.ledger_after.items) == 1
