"""R9 cap-binding counterexamples with raw dollar bounds and no cap-helper oracles.

The candidate costs one USD per unit at its declared stop: price 100, stop 99,
zero fees/funding/slippage, and a .001 quantity step. Every book has exactly one
USD of cap room before an optional .5-unit own reservation, or 100 USD for a
notional cap. Other caps and guard headroom have explicit slack.
"""

from dataclasses import replace
from decimal import Decimal
from fractions import Fraction

import pytest

from tests.unit.risk.family_support import FamilyCase, family_case, family_spec
from tests.unit.risk.input_support import make_position, make_reservation
from tests.unit.risk.support import make_limits
from trader_domain.contract_family import ContractFamily
from trader_domain.exchange_models import PositionDirection
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_evaluate import evaluate
from trader_domain.risk_stats import CorrelationMatrix
from trader_domain.risk_verdict import VerdictDecision

D = Decimal
LONG = PositionDirection.LONG
SHORT = PositionDirection.SHORT
CAPS = (
    ("underlying", RiskCode.LIMIT_UNDERLYING),
    ("gross", RiskCode.LIMIT_ACCOUNT_EXPOSURE),
    ("open", RiskCode.LIMIT_OPEN_RISK),
    ("cluster", RiskCode.LIMIT_CORRELATION),
    ("sector", RiskCode.LIMIT_SECTOR),
    ("family", RiskCode.LIMIT_FAMILY),
)


def _case(cap: str, *, reserved: bool, request: Decimal) -> FamilyCase:
    candidate = family_spec("BTC", ContractFamily.CRYPTO_PERPETUAL)
    other = family_spec(
        "BTC" if cap == "underlying" else "ETH",
        ContractFamily.QUARTERLY_DELIVERY
        if cap == "underlying"
        else ContractFamily.CRYPTO_PERPETUAL,
    )
    values: dict[str, object] = {}
    quantity, stop, direction = D(2), D(99), LONG
    if cap == "underlying":
        # 2,500 USD underlying cap minus another listing's 2,400 USD leaves 100 USD.
        quantity = D(24)
    elif cap == "gross":
        # A 2,900 USD SHORT uses gross but does not compete with this LONG for net room.
        quantity, stop, direction = D(29), D(101), SHORT
        values.update(
            {
                "risk.limits.max_gross_exposure_fraction": D(".3"),
                "risk.limits.max_net_exposure_fraction": D(".3"),
            }
        )
    else:
        # Open/family caps are 150 USD, cluster 100, sector 75. Held loss leaves 1 USD.
        cap_usd = {"open": D(150), "cluster": D(100), "sector": D(75), "family": D(150)}[cap]
        stop = D(100) - (cap_usd - 1) / quantity
        values["risk.limits.family.crypto_perpetual.max_risk_fraction"] = D(".5")
        if cap != "open":
            values["risk.limits.max_open_risk_fraction"] = D(".5")
        if cap not in {"open", "cluster"}:
            values["risk.limits.max_cluster_risk_fraction"] = D(".5")
        if cap == "family":
            values["risk.limits.family.crypto_perpetual.max_risk_fraction"] = D(".015")
        if cap == "sector":
            candidate = candidate.model_copy(update={"underlying_sub_types": ("cap-sector",)})
            other = other.model_copy(update={"underlying_sub_types": ("cap-sector",)})
    held = make_position(
        symbol=other.symbol,
        venue=other.venue,
        direction=direction,
        quantity=quantity,
        entry_price=D(100),
        stop_price=stop,
        leverage=1,
        isolated_wallet=quantity * 100,
        margin_asset=other.margin_asset,
        liquidation_price=None,
        trade_ref=None,
    )
    case = family_case(
        candidate,
        price=D(100),
        notional=request,
        extra_specs=(other,),
        prices={other.base_asset: D(100)},
        positions=(held,),
        limits=make_limits(values),
    )
    intent, inputs, limits, state, derived, policy = case
    if cap == "cluster":
        # Supply a real connected two-coin correlation graph, not a cap-helper override.
        matrix = CorrelationMatrix(
            coins=("BTC", "ETH"),
            groups={"BTC": "CRYPTO", "ETH": "CRYPTO"},
            values={("BTC", "ETH"): D(".9")},
        )
        derived = replace(derived, cvar_model=replace(derived.cvar_model, matrix=matrix))
        policy = replace(policy, book_terms=replace(policy.book_terms, clusters=(("BTC", "ETH"),)))
    if reserved:
        pending = make_reservation(
            symbol=other.symbol,
            venue=other.venue,
            direction=direction,
            quantity=D(".5"),
            entry_price=D(100),
            stop_price=D(99) if direction is LONG else D(101),
            margin_asset=other.margin_asset,
            margin=D(50),
            trade_ref=None,
        )
        inputs = inputs.model_copy(update={"reservations": (pending,)})
    return intent, inputs, limits, state, derived, policy


@pytest.mark.parametrize(("cap", "binding"), CAPS)
@pytest.mark.parametrize("reserved", [False, True])
@pytest.mark.parametrize("request_kind", ["at", "one-step-above", "larger"])
def test_book_cap_binds_at_its_raw_boundary_and_nets_own_reservation(
    cap: str,
    binding: RiskCode,
    *,
    reserved: bool,
    request_kind: str,
) -> None:
    expected = D(".5") if reserved else D(1)
    boundary_notional = expected * 100
    request = {
        "at": boundary_notional,
        "one-step-above": boundary_notional + D(".1"),
        "larger": D(200),
    }[request_kind]
    case = _case(cap, reserved=reserved, request=request)
    answer = evaluate(*case)
    assert answer.approval is not None, answer.verdict.reason_codes
    assert answer.approval.quantity == expected
    assert answer.verdict.approved_notional_usd == expected * 100
    assert answer.verdict.decision is (
        VerdictDecision.APPROVED if request_kind == "at" else VerdictDecision.APPROVED_CLIPPED
    )
    if request_kind != "at":
        assert answer.verdict.binding_constraint is binding
    # Independently recompute only from raw held/reserved quantities and prices.
    # This deliberately never calls book_metrics/cap_headroom/candidate_unit.
    inputs = case[1]
    held = inputs.accounts[0].positions[0]
    assert held.stop_price is not None
    if cap in {"underlying", "gross"}:
        limit, unit = Fraction(2500 if cap == "underlying" else 3000), Fraction(100)
        used = Fraction(held.quantity) * 100
        used += sum((Fraction(row.quantity) * 100 for row in inputs.reservations), Fraction(0))
    else:
        limit = Fraction({"open": 150, "cluster": 100, "sector": 75, "family": 150}[cap])
        unit = Fraction(1)
        used = Fraction(held.quantity) * abs(Fraction(100) - Fraction(held.stop_price))
        used += sum(
            (
                Fraction(row.quantity) * abs(Fraction(row.entry_price) - Fraction(row.stop_price))
                for row in inputs.reservations
            ),
            Fraction(0),
        )
    assert used + Fraction(answer.approval.quantity) * unit == limit
    assert used + (Fraction(answer.approval.quantity) + Fraction(".001")) * unit > limit
