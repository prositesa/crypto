"""R9 survivors: independent management verification and no-martingale ADD controls."""

from dataclasses import replace
from decimal import Decimal
from fractions import Fraction

import pytest

from tests.unit.risk.family_support import FamilyCase, family_case, family_spec
from tests.unit.risk.input_support import make_position
from tests.unit.risk.support import TRADE_ID
from trader_domain.contract_family import ContractFamily
from trader_domain.exchange_models import PositionDirection
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_evaluate import _EntryCase, evaluate
from trader_domain.risk_inputs import AccountState
from trader_domain.risk_intent import TradeIntent
from trader_domain.risk_verdict import VerdictDecision

D = Decimal
LONG = PositionDirection.LONG
SHORT = PositionDirection.SHORT


def _management_case() -> FamilyCase:
    held = make_position(
        quantity=D(1),
        entry_price=D(100),
        stop_price=D(99),
        leverage=1,
        isolated_wallet=D(100),
        liquidation_price=D(".5"),
    )
    intent, inputs, limits, state, derived, policy = family_case(
        family_spec("BTC", ContractFamily.CRYPTO_PERPETUAL),
        price=D(100),
        positions=(held,),
    )
    intent = TradeIntent.model_validate(
        {
            **intent.model_dump(mode="json"),
            "action": "MOVE_PROTECTION",
            "trade_ref": TRADE_ID,
            "entry_price": None,
            "sizing": None,
            "order_kind": None,
            "time_in_force": None,
            "leverage_request": None,
            "margin_type_pref": None,
            "protection": {
                "stop": {"trigger_price": "98", "working_type": "MARK_PRICE"},
                "take_profits": [],
                "trailing": None,
            },
        }
    )
    return intent, inputs, limits, state, derived, policy


def test_management_verifier_catches_an_injected_producer_that_forgets_a_brake(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    case = _management_case()
    control = evaluate(*case)
    assert control.verdict.decision is VerdictDecision.APPROVED, control.verdict.reason_codes
    assert control.protection_approval is not None
    assert control.protection_approval.held_quantity == D(1)
    intent, inputs, limits, state, derived, policy = case
    policy = replace(policy, downward_multipliers=(D(".01"),))
    case = intent, inputs, limits, state, derived, policy
    braked = evaluate(*case)
    assert braked.verdict.decision is VerdictDecision.REJECTED
    assert braked.verdict.reason_codes == (RiskCode.LIMIT_RISK_PER_TRADE,)
    # Raw stop risk is $2. Cold-start Kelly permits $25; the .01 brake
    # permits only $.25. A producer that omits that brake must be caught
    # by a second implementation, rather than by malformed hashes or quantity.
    held = inputs.accounts[0].positions[0]
    assert intent.protection is not None
    assert intent.protection.stop is not None
    mark = inputs.markets[0].mark
    assert mark is not None
    raw_loss = Fraction(held.quantity) * abs(
        Fraction(mark.mark_price) - Fraction(intent.protection.stop.trigger_price)
    )
    assert type(inputs.accounts[0]) is AccountState
    budget = Fraction(
        min(
            limits.initial_risk_fraction,
            limits.max_risk_per_trade_fraction,
            state.working.risk_per_trade,
        )
    ) * Fraction(inputs.accounts[0].pools[0].wallet_balance)
    assert raw_loss == 2
    assert budget == 25
    assert budget * Fraction(".01") < raw_loss < budget
    original = _EntryCase._risk_fraction

    def lost_brake(self: _EntryCase) -> tuple[Decimal, RiskCode | None]:
        fraction, binding = original(self)
        return fraction * 100, binding

    monkeypatch.setattr(_EntryCase, "_risk_fraction", lost_brake)
    answer = evaluate(*case)
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert answer.verdict.reason_codes == (RiskCode.CALC_FAILURE,)
    assert answer.protection_approval is None
    assert answer.approval is None


def _add_case(direction: PositionDirection, failure: str) -> FamilyCase:
    sign = 1 if direction is LONG else -1
    held_entry, mark, entry = D(100), D(100), D(100)
    stop = D(99) if direction is LONG else D(101)
    spec = family_spec("BTC", ContractFamily.CRYPTO_PERPETUAL)
    if failure == "held-loss":
        held_entry = D(101) if direction is LONG else D(99)
    elif failure == "adverse-add-price":
        mark = D(101) if direction is LONG else D(99)
        entry = D(99) if direction is LONG else D(101)
        stop = D(98) if direction is LONG else D(102)
    elif failure == "combined-loss":
        mark = D("100.5") if direction is LONG else D("99.5")
        entry = D(103) if direction is LONG else D(97)
        # At least one new unit is the minimum valid order. That combined
        # entry already lies on the loss side of the mark.
        spec = spec.model_copy(
            update={
                "step": D(1),
                "min_qty": D(1),
                "market_step": D(1),
                "market_min_qty": D(1),
            }
        )
    held = make_position(
        direction=direction,
        quantity=D(1),
        entry_price=held_entry,
        stop_price=D(99) if direction is LONG else D(101),
        leverage=1,
        isolated_wallet=held_entry,
        liquidation_price=D(".5"),
    )
    intent, inputs, limits, state, derived, policy = family_case(
        spec,
        price=mark,
        direction=direction,
        notional=D(200) if failure == "equal" else D(500),
        positions=(held,),
    )
    intent = TradeIntent.model_validate(
        {
            **intent.model_dump(mode="json"),
            "action": "ADD",
            "trade_ref": TRADE_ID,
            "leg": 1,
            "entry_price": format(entry, "f"),
            "protection": {
                "stop": {"trigger_price": format(stop, "f"), "working_type": "MARK_PRICE"},
                "take_profits": [],
                "trailing": None,
            },
        }
    )
    # Raw counterexamples are independent of add_on_loss_side.
    if failure == "held-loss":
        assert sign * (Fraction(mark) - Fraction(held_entry)) < 0
    elif failure == "adverse-add-price":
        assert sign * (Fraction(mark) - Fraction(held_entry)) > 0
        assert sign * (Fraction(entry) - Fraction(held_entry)) < 0
    elif failure == "combined-loss":
        combined = (Fraction(held_entry) + Fraction(entry)) / 2
        assert sign * (Fraction(mark) - Fraction(held_entry)) > 0
        assert sign * (Fraction(entry) - Fraction(held_entry)) > 0
        assert sign * (Fraction(mark) - combined) < 0
    return intent, inputs, limits, state, derived, policy


@pytest.mark.parametrize("direction", [LONG, SHORT])
def test_add_exactly_at_the_mark_and_held_entry_is_a_positive_control(
    direction: PositionDirection,
) -> None:
    answer = evaluate(*_add_case(direction, "equal"))
    assert answer.verdict.decision is VerdictDecision.APPROVED_CLIPPED, answer.verdict.reason_codes
    assert answer.verdict.binding_constraint is RiskCode.LIMIT_RISK_PER_TRADE
    assert answer.approval is not None
    assert answer.approval.quantity == D(1)
    assert answer.approval.target_leverage == 1


@pytest.mark.parametrize("direction", [LONG, SHORT])
@pytest.mark.parametrize("failure", ["held-loss", "adverse-add-price", "combined-loss"])
def test_losing_add_reports_the_actual_no_martingale_reason(
    direction: PositionDirection,
    failure: str,
) -> None:
    answer = evaluate(*_add_case(direction, failure))
    assert answer.verdict.decision is VerdictDecision.REJECTED
    # A later independent-verifier CALC_FAILURE is not a substitute for the
    # required early no-martingale refusal.
    assert answer.verdict.reason_codes == (RiskCode.INV_NO_MARTINGALE,)
    assert answer.approval is None
