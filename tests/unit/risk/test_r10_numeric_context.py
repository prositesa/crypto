"""D4 full typed reconstruction, evaluation and sealed audit under hostile Decimal.

Explicit valid economics are serialized once; every production input/policy/state/
statistics constructor runs again inside the hostile context. This avoids letting
the round-price fixture helper's ambient wallet division fabricate different inputs.
Accepted R9 kernel proofs remain separate and are reused rather than rerun here.
"""

from decimal import (
    ROUND_DOWN,
    ROUND_UP,
    Context,
    Decimal,
    Inexact,
    Rounded,
    getcontext,
    localcontext,
)
from fractions import Fraction

import pytest
from pydantic import ValidationError

from tests.unit.risk.family_support import FamilyCase, family_case, family_spec
from tests.unit.risk.gate_support import approved_case
from tests.unit.risk.input_support import make_pool
from tests.unit.risk.support import make_approval, make_intent
from trader_domain.contract_family import ContractFamily
from trader_domain.risk_intent import TradeIntent
from trader_domain.risk_records import GENESIS_HASH, canonical_json
from trader_domain.risk_replay import DecisionContext
from trader_domain.risk_verdict import TakeProfitPlan, check_record

D = Decimal
FRACTIONS = (
    "0.3333333333333333333333333333",
    "0.3333333333333333333333333333",
    "0.3333333333333333333333333334",
)


def _case(kind: str) -> FamilyCase:
    inverse = kind in {"inverse_perpetual", "inverse_delivery"}
    family = (
        ContractFamily.COIN_M_DELIVERY
        if kind == "inverse_delivery"
        else ContractFamily.COIN_M_PERPETUAL
        if inverse
        else ContractFamily.CRYPTO_PERPETUAL
    )
    price = D(1) if kind == "tiny_grid_multi_tp" else D(80_000)
    spec = family_spec("BTC", family)
    if inverse:
        # 9,000 USDT + .0125 BTC * 80,000 USD/BTC = exactly 10,000 USD.
        # Neither this balance nor the stored amount depends on recurring division.
        case = family_case(
            spec,
            price=price,
            pools=(
                make_pool(
                    wallet_balance=D(9000), margin_balance=D(9000), available_balance=D(9000)
                ),
                make_pool(
                    venue=spec.venue,
                    asset="BTC",
                    wallet_balance=D(".0125"),
                    margin_balance=D(".0125"),
                    available_balance=D(".0125"),
                ),
            ),
        )
    else:
        # These are explicit synthetic instrument filters, not risk-limit changes.
        grid = D(".000000001") if kind == "tiny_grid_multi_tp" else D(".000001")
        spec = type(spec).model_validate(
            {
                **spec.model_dump(),
                "step": grid,
                "min_qty": grid,
                "market_step": grid,
                "market_min_qty": grid,
                "tick": D(".000001") if price == 1 else D(".01"),
            }
        )
        case = family_case(spec, price=price)
        prices = ("1.01", "1.02", "1.03") if price == 1 else ("80800", "81600", "82400")
        document = case[0].model_dump(mode="json", exclude_computed_fields=True)
        document["protection"]["take_profits"] = [
            {"trigger_price": trigger, "fraction_of_position": fraction}
            for trigger, fraction in zip(prices, FRACTIONS, strict=True)
        ]
        case = (TradeIntent.model_validate(document), *case[1:])
    return case


@pytest.mark.parametrize(
    "kind",
    ["inverse_perpetual", "inverse_delivery", "high_price_multi_tp", "tiny_grid_multi_tp"],
)
def test_full_stored_construction_and_approval_ignore_hostile_decimal_context(kind: str) -> None:
    case = _case(kind)
    before = approved_case(case)
    assert before.approval is not None
    if "multi_tp" in kind:
        assert len(before.approval.take_profits) == 3
        assert sum((Fraction(value) for value in FRACTIONS), Fraction(0)) == 1
    else:
        assert case[1].instruments[0].is_inverse
        assert before.approval.quantity >= 1
    record = check_record(
        case[0], before.verdict, prev_hash=GENESIS_HASH, at_utc_ns=case[1].now_utc_ns
    )
    context = DecisionContext.capture(
        *case, record_prev_hash=GENESIS_HASH, record_at_utc_ns=case[1].now_utc_ns
    )
    stored_bytes = context.to_bytes()
    ambient = str(getcontext())
    with localcontext(Context(prec=6, rounding=ROUND_UP, Emin=-9, Emax=9)) as hostile:
        hostile.traps[Inexact] = True
        hostile.traps[Rounded] = True
        restored = DecisionContext.from_bytes(
            stored_bytes, expected_context_hash=context.context_hash
        )
        actual = restored.replay()
        assert actual.answer.approval is not None
        assert canonical_json(actual.answer) == canonical_json(before)
        assert actual.record.to_json() == record.to_json()
        assert restored.to_bytes() == stored_bytes
        assert restored.payload.inputs is not case[1]
        assert restored.payload.pre_state is not case[3]
        actual.answer.approval.verify()
        actual.record.verify()
    assert str(getcontext()) == ambient


def test_exact_tp_fraction_overclose_is_rejected_even_when_ambient_rounding_hides_it() -> None:
    fractions = (*FRACTIONS[:2], "0.3333333333333333333333333335")
    assert sum((Fraction(value) for value in fractions), Fraction(0)) == 1 + Fraction(1, 10**28)
    levels = [
        {"trigger_price": trigger, "fraction_of_position": fraction}
        for trigger, fraction in zip(("85000", "86000", "87000"), fractions, strict=True)
    ]
    with localcontext(Context(prec=6, rounding=ROUND_DOWN)):
        with pytest.raises(ValidationError, match="close more than the position"):
            make_intent(
                protection={
                    "stop": {"trigger_price": "81518.60", "working_type": "MARK_PRICE"},
                    "take_profits": levels,
                    "trailing": None,
                }
            )


def test_exact_approved_tp_quantities_cannot_overclose_by_one_tiny_grid_step() -> None:
    fractions = (*FRACTIONS[:2], "0.3333333333333333333333333335")
    assert sum((Fraction(value) for value in fractions), Fraction(0)) == 1 + Fraction(1, 10**28)
    levels = tuple(
        TakeProfitPlan(
            order_type="TAKE_PROFIT_MARKET", trigger_price=D(trigger), quantity=D(amount)
        )
        for trigger, amount in zip(("85000", "86000", "87000"), fractions, strict=True)
    )
    with localcontext(Context(prec=6, rounding=ROUND_DOWN)):
        with pytest.raises(ValidationError, match="close more than the entry"):
            make_approval(quantity=D(1), quantity_step=D("1e-28"), take_profits=levels)
