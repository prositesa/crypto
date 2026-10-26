"""Independent full-quantity budget arithmetic; no venue cash/entry authority."""

from decimal import Context, Decimal, localcontext
from fractions import Fraction
from typing import Any

import pytest

from tests.unit.risk.family_support import family_case, family_spec
from tests.unit.risk.input_support import (
    make_bybit_spec,
    make_coin_m_spec,
    make_okx_spec,
    make_spec,
)
from trader_domain import risk_book, risk_verify
from trader_domain.contract_family import ContractFamily, ContractVenue, QuantityUnit
from trader_domain.exchange_models import PositionDirection
from trader_domain.risk_evaluate import evaluate
from trader_domain.risk_inputs import InstrumentRiskSpec
from trader_domain.risk_verify import approval_pool_requirement_usd, verify_approval
from trader_domain.venues import MarginModel

D = Decimal
LONG = PositionDirection.LONG
SHORT = PositionDirection.SHORT


def arguments(spec: InstrumentRiskSpec | None = None) -> dict[str, Any]:
    return {
        "spec": spec or family_spec("BTC", ContractFamily.CRYPTO_PERPETUAL),
        "quantity": D("3.005"),
        "entry_price": D("100.1"),
        "side": LONG,
        "mark_price": D(100),
        "last_price": D(100),
        "nonnegative_taker_fee_rate": D(".0005"),
        "collateral_usd_price": Fraction(1),
    }


@pytest.mark.parametrize(
    ("side", "price", "expected"),
    [
        (LONG, "100.1", "301.25140025"),
        (SHORT, "100.1", "301.101225375"),
        (SHORT, "99.9", "301.401725375"),
    ],
)
def test_binance_linear_full_quantity_open_loss_and_fee_literals(
    side: PositionDirection, price: str, expected: str
) -> None:
    raw = arguments()
    raw.update(side=side, entry_price=D(price))
    # q=601/200, last*2003/2000=100.15. Long P100.1 costs
    # q*(100.1+.1)+q*100.1/2000=301.25140025. The short
    # costs at100.15; P99.9 adds q*.1 opening loss, P100.1 adds0.
    assert approval_pool_requirement_usd(**raw) == Fraction(expected)


@pytest.mark.parametrize(
    ("side", "mark", "index", "expected"),
    [(LONG, "99", "100", "204.140405"), (SHORT, "101", "95", "190.1")],
)
def test_inverse_rounds_native_cost_before_original_index_and_face_fee(
    side: PositionDirection, mark: str, index: str, expected: str
) -> None:
    spec = make_coin_m_spec(contract_size=D(100))
    raw = arguments(spec)
    raw.update(
        quantity=D(2),
        entry_price=D(100),
        side=side,
        mark_price=D(mark),
        collateral_usd_price=Fraction(index),
    )
    # Long native cost=202/99, rounded UP to2.04040405 before I100;
    # short native cost=202/101=2 before I95. Face fee=200/2000=.1USD.
    assert approval_pool_requirement_usd(**raw) == Fraction(expected)


def test_contract_linear_uses_captured_cv_for_modeled_non_binance_row_only() -> None:
    spec = make_okx_spec()
    assert spec.status_raw == "live"  # Arithmetic does not approve this raw listing.
    assert spec.quantity_unit is QuantityUnit.CONTRACT_LINEAR
    assert spec.contract_value == D(".01")
    raw = arguments(spec)
    raw.update(quantity=D(17), entry_price=D(100), side=SHORT, last_price=None)
    # 17 contracts * .01 base/contract *100USD/base *1.0005.
    assert approval_pool_requirement_usd(**raw) == Fraction("17.0085")


def test_bybit_base_budget_has_no_binance_last_assumption() -> None:
    raw = arguments(make_bybit_spec())
    raw.update(side=SHORT, last_price=None)
    assert approval_pool_requirement_usd(**raw) == Fraction("300.95090025")


def test_whole_quantity_ceiling_precedes_fee_and_is_not_a_per_unit_ceiling() -> None:
    raw = arguments()
    raw.update(quantity=D(".000000003"), entry_price=D(".333333333"), mark_price=D(".333333333"))
    # An arithmetic quantum stress, not an executable lot: native q*P is
    # .000000000999999999, so whole-cost ceil8 is .00000001; exact
    # fee afterwards is .0000000000004999999995.
    assert approval_pool_requirement_usd(**raw) == Fraction(".0000000100004999999995")


def test_full_quantity_budget_is_independent_of_ambient_decimal_traps() -> None:
    raw = arguments(make_coin_m_spec(contract_size=D(100)))
    raw.update(
        quantity=D(2), entry_price=D(100), mark_price=D(99), collateral_usd_price=Fraction(100)
    )
    expected = Fraction("204.140405")
    hostile = Context(prec=2, Emin=-1, Emax=1)
    for signal in hostile.traps:
        hostile.traps[signal] = True
    with localcontext(hostile):
        assert approval_pool_requirement_usd(**raw) == expected


def test_independent_budget_never_calls_the_evaluator_cost_accessor(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def unavailable(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("independent V must not call E")

    monkeypatch.setattr(risk_book, "pool_cost_per_unit_usd", unavailable)
    assert approval_pool_requirement_usd(**arguments()) == Fraction("301.25140025")


def test_actual_independent_verifier_delegates_with_its_original_facts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    case = family_case(family_spec("BTC", ContractFamily.CRYPTO_PERPETUAL), price=D(100))
    answer = evaluate(*case)
    assert answer.approval is not None
    seen: list[dict[str, Any]] = []
    original = risk_verify.approval_pool_requirement_usd

    def observed(**kwargs: Any) -> Fraction:
        seen.append(kwargs)
        return original(**kwargs)

    monkeypatch.setattr(risk_verify, "approval_pool_requirement_usd", observed)
    assert verify_approval(*case, answer)
    assert len(seen) == 1
    assert seen[0]["quantity"] == answer.approval.quantity
    assert seen[0]["entry_price"] == answer.approval.entry_price
    assert seen[0]["spec"] == case[1].instrument(answer.approval.key)
    market = case[1].market(answer.approval.key)
    assert market is not None
    assert market.mark is not None
    assert seen[0]["mark_price"] == market.mark.mark_price
    assert seen[0]["last_price"] == market.last_price
    assert seen[0]["collateral_usd_price"] == Fraction(1)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("quantity", 1),
        ("entry_price", 100.0),
        ("mark_price", D(0)),
        ("side", "LONG"),
        ("last_price", None),
        ("last_price", D(0)),
        ("nonnegative_taker_fee_rate", D("-.0005")),
        ("collateral_usd_price", D(1)),
        ("collateral_usd_price", Fraction(0)),
    ],
)
def test_primitive_refuses_unknown_or_invalid_actual_arguments(field: str, value: object) -> None:
    raw = arguments()
    raw[field] = value
    with pytest.raises((TypeError, ValueError), match=r"exact|required|constraint"):
        approval_pool_requirement_usd(**raw)


@pytest.mark.parametrize("forgery", ["unreduced", "bool", "zero_denominator"])
def test_original_collateral_fraction_is_validated_before_copy(forgery: str) -> None:
    raw = arguments()
    index = Fraction(1)
    if forgery == "unreduced":
        object.__setattr__(index, "_numerator", 2)
        object.__setattr__(index, "_denominator", 2)
    elif forgery == "bool":
        object.__setattr__(index, "_numerator", True)
    else:
        object.__setattr__(index, "_denominator", 0)
    raw["collateral_usd_price"] = index
    with pytest.raises((TypeError, ValueError), match=r"exact|constraint"):
        approval_pool_requirement_usd(**raw)


def test_kraken_has_no_documented_independent_pool_budget_even_with_complete_arguments() -> None:
    spec = make_spec(
        venue=ContractVenue.KRAKEN_PF,
        symbol="PF_XBTUSD",
        base_asset="XBT",
        quote_asset="USD",
        margin_asset="USD",
        min_notional=None,
        step=D(".0001"),
        min_qty=D(".0001"),
        market_step=D(".0001"),
        market_min_qty=D(".0001"),
    )
    assert spec.margin_model is MarginModel.KRAKEN_PF
    raw = arguments(spec)
    refusal = None
    try:
        approval_pool_requirement_usd(**raw)
    except ValueError as error:
        refusal = error
    assert refusal is not None, "KRAKEN_PF was given an undocumented independent opening budget"
    assert type(refusal) is ValueError
    assert "KRAKEN_PF" in str(refusal)
    assert "pool cost" in str(refusal)
