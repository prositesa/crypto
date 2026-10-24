"""Historical ENTER minimum queries use actual math and never publish admission.

These are explicit financial/preview fixtures. They do not assert native source
custody, a complete RiskGate, an executable minimum-size order or current ENTRY.
"""

import asyncio
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from decimal import ROUND_UP, Decimal, Inexact, localcontext
from fractions import Fraction
from types import FrameType
from typing import Any, cast

import pytest

from tests.unit.risk import test_engine_app as previews
from tests.unit.risk.engine_support import entry_case, management_case
from tests.unit.risk.family_support import FamilyCase, family_case, family_spec
from tests.unit.risk.input_support import make_position
from tests.unit.risk.support import make_limits
from tests.unit.risk.test_engine_budget_controls import _loss
from tests.unit.risk.test_engine_rules import protective
from tests.unit.risk.test_mapped_economics import _wrapped_case
from tests.unit.risk.test_memory_store import _native_ledger
from tests.unit.risk.test_reservation_factory import _okx_case
from trader.risk import engine as app
from trader.risk.engine import PreviewPacket, RiskEngine
from trader_domain.contract_family import ContractFamily, QuantityUnit
from trader_domain.exchange_models import PositionDirection
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_evaluate import EvaluationPolicy, evaluate, evaluate_minimum
from trader_domain.risk_inputs import InstrumentRiskSpec
from trader_domain.risk_intent import TradeIntent
from trader_domain.risk_ports import GateAnswer
from trader_domain.risk_records import content_hash
from trader_domain.risk_reservations import reservation_views
from trader_domain.risk_state import StateStatus
from trader_domain.risk_verdict import FeasibilityAnswer, VerdictDecision
from trader_domain.risk_verify import verify_approval, verify_minimum_approval

D = Decimal
APPROVED = {VerdictDecision.APPROVED, VerdictDecision.APPROVED_CLIPPED}


@dataclass(frozen=True)
class InternalMinimum:
    """Observed real kernel candidate, never a substitute verifier result."""

    policy: EvaluationPolicy
    answer: GateAnswer


@contextmanager
def _verified_candidates() -> Iterator[list[InternalMinimum]]:
    observed: list[InternalMinimum] = []
    original = sys.getprofile()
    code = verify_minimum_approval.__code__

    def capture(frame: FrameType, event: str, result: object) -> None:
        if frame.f_code is code and event == "return" and result is True:
            observed.append(
                InternalMinimum(
                    cast("EvaluationPolicy", frame.f_locals["policy"]),
                    cast("GateAnswer", frame.f_locals["answer"]),
                )
            )

    sys.setprofile(capture)
    try:
        yield observed
    finally:
        sys.setprofile(original)


def _minimum(case: FamilyCase) -> tuple[GateAnswer, InternalMinimum | None]:
    with _verified_candidates() as observed:
        result = evaluate_minimum(*case)
    assert result.verdict.dry_run
    assert result.verdict.reservation_id is None
    assert result.approval is None
    assert result.protection_approval is None
    if result.verdict.decision in APPROVED:
        assert len(observed) == 1
        witness = observed[0]
        assert witness.answer.approval is not None
        assert verify_minimum_approval(*case[:5], witness.policy, witness.answer)
        return result, witness
    return result, None


def _base(spec: InstrumentRiskSpec | None = None) -> FamilyCase:
    return family_case(
        family_spec("BTC", ContractFamily.CRYPTO_PERPETUAL) if spec is None else spec,
        price=D(100),
    )


def _sizing(case: FamilyCase, basis: str, value: str) -> FamilyCase:
    intent = TradeIntent.model_validate(
        {**case[0].model_dump(mode="json"), "sizing": {"basis": basis, "value": value}}
    )
    return intent, *case[1:]


def _market(case: FamilyCase) -> FamilyCase:
    intent = TradeIntent.model_validate(
        {
            **case[0].model_dump(mode="json"),
            "order_kind": "MARKET",
            "entry_price": None,
            "time_in_force": None,
        }
    )
    return intent, *case[1:]


@pytest.mark.parametrize("basis", ["RISK_FRACTION", "NOTIONAL_FRACTION"])
@pytest.mark.parametrize("direction", [PositionDirection.LONG, PositionDirection.SHORT])
def test_tiny_original_request_is_preserved_but_minimum_uses_configured_risk(
    basis: str, direction: PositionDirection
) -> None:
    case = family_case(
        family_spec("BTC", ContractFamily.CRYPTO_PERPETUAL), price=D(100), direction=direction
    )
    case = _sizing(case, basis, "0.000000000001")
    original = case[0].model_dump_json()
    assert evaluate(*case).verdict.decision is VerdictDecision.REJECTED
    answer, witness = _minimum(case)
    assert witness is not None
    assert answer.verdict.approved_quantity is not None
    assert answer.verdict.approved_notional_usd is not None
    assert answer.verdict.max_loss_fraction is not None
    # Native minimum notional is $50 at $100, stop distance $1; E = $10,000.
    assert Fraction(answer.verdict.approved_quantity) == Fraction(1, 2)
    assert Fraction(answer.verdict.approved_notional_usd) == 50
    assert Fraction(answer.verdict.max_loss_fraction) == Fraction(1, 20_000)
    assert answer.verdict.effective_leverage == 1
    assert not verify_approval(*case[:5], witness.policy, witness.answer)
    assert case[0].model_dump_json() == original


@pytest.mark.parametrize("constraint", ["selected-hard-risk", "working-risk", "brake", "kelly"])
def test_minimum_keeps_selected_working_kelly_and_downward_risk_caps(constraint: str) -> None:
    case = _sizing(_base(), "RISK_FRACTION", "0.000000000001")
    assert _minimum(case)[1] is not None
    if constraint == "selected-hard-risk":
        limits = make_limits(
            {
                "risk.limits.max_risk_per_trade_fraction": D(".00001"),
                "risk.limits.initial_risk_fraction": D(".00001"),
                "risk.limits.probe_risk_fraction": D(".00001"),
            }
        )
        case = case[0], case[1], limits, *case[3:]
    elif constraint == "working-risk":
        working = case[3].working.model_copy(update={"risk_per_trade": D(".00001")})
        case = (*case[:3], case[3].model_copy(update={"working": working}), *case[4:])
    elif constraint == "kelly":
        limits = make_limits(
            {
                "risk.limits.initial_risk_fraction": D(".00001"),
                "risk.limits.probe_risk_fraction": D(".00001"),
            }
        )
        case = case[0], case[1], limits, *case[3:]
    else:
        case = *case[:5], replace(case[5], downward_multipliers=(D(".01"),))
    answer, witness = _minimum(case)
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert witness is None


@pytest.mark.parametrize("cap", ["risk", "quantity"])
@pytest.mark.parametrize("edge", ["inside", "exact-window"])
def test_minimum_retains_independent_reentry_caps_and_original_window_end(
    cap: str, edge: str
) -> None:
    case = _base()
    window = case[5].method.martingale_window_s * 1_000_000_000
    loss = _loss(
        case,
        quantity=D(1) if cap == "risk" else D(".4"),
        risk=D(".00004") if cap == "risk" else D(".001"),
        age=window - 1 if edge == "inside" else window,
    )
    inputs = case[1].model_copy(update={"outcomes": (loss,)})
    state = case[3].model_copy(update={"consecutive_losses": 1})
    answer, witness = _minimum((case[0], inputs, case[2], state, *case[4:]))
    if edge == "inside":
        assert answer.verdict.decision is VerdictDecision.REJECTED
        assert RiskCode.INV_LOSS_CHASING in answer.verdict.reason_codes
        assert witness is None
    else:
        assert witness is not None, answer.verdict.reason_codes
        assert answer.verdict.approved_quantity == D(".5")


@pytest.mark.parametrize(
    ("kind", "step", "market_step", "minimum", "market_minimum", "min_notional", "quantity"),
    [
        ("LIMIT", ".2", ".3", ".35", ".4", "50", Fraction(3, 5)),
        ("MARKET", ".2", ".3", ".1", ".4", "50", Fraction(3, 5)),
        ("MARKET", ".001", ".001", ".001", ".001", "50", Fraction(1, 2)),
        ("LIMIT", ".2", ".3", "0", "0", "0", Fraction(1, 5)),
        ("LIMIT", ".001", ".001", ".001", ".001", "50", Fraction(1, 2)),
        ("LIMIT", ".001", ".001", ".001", ".001", "50.0001", Fraction(501, 1000)),
    ],
)
def test_exact_positive_grid_ceiling_uses_mark_for_market_not_slippage_price(
    kind: str,
    step: str,
    market_step: str,
    minimum: str,
    market_minimum: str,
    min_notional: str,
    quantity: Fraction,
) -> None:
    original = family_spec("BTC", ContractFamily.CRYPTO_PERPETUAL)
    spec = InstrumentRiskSpec.model_validate(
        {
            **original.model_dump(),
            "step": D(step),
            "market_step": D(market_step),
            "min_qty": D(minimum),
            "market_min_qty": D(market_minimum),
            "min_notional": D(min_notional),
        }
    )
    case = _base(spec)
    if kind == "MARKET":
        case = _market(case)
    answer, witness = _minimum(case)
    assert witness is not None, answer.verdict.reason_codes
    assert answer.verdict.approved_quantity is not None
    assert Fraction(answer.verdict.approved_quantity) == quantity
    assert witness.answer.approval is not None
    assert witness.answer.approval.entry_price is not None
    price = Fraction(501, 5) if kind == "MARKET" else Fraction(100)
    assert Fraction(witness.answer.approval.entry_price) == price
    assert answer.verdict.approved_notional_usd is not None
    assert Fraction(answer.verdict.approved_notional_usd) == quantity * price


def test_limit_minimum_notional_uses_own_limit_instead_of_the_mark() -> None:
    case = _base()
    intent = TradeIntent.model_validate({**case[0].model_dump(mode="json"), "entry_price": "101"})
    answer, witness = _minimum((intent, *case[1:]))
    assert witness is not None, answer.verdict.reason_codes
    assert answer.verdict.approved_quantity == D(".496")
    assert answer.verdict.approved_notional_usd is not None
    assert Fraction(answer.verdict.approved_notional_usd) == Fraction(496, 1000) * 101


@pytest.mark.parametrize("bound", ["limit-max", "market-max", "market-joint-grid"])
def test_no_quantity_on_the_legal_joint_grid_means_infeasible(bound: str) -> None:
    original = family_spec("BTC", ContractFamily.CRYPTO_PERPETUAL)
    fields = original.model_dump()
    if bound == "limit-max":
        fields["max_qty"] = D(".4")
    elif bound == "market-max":
        fields["market_max_qty"] = D(".4")
    else:
        fields.update(step=D(".2"), market_step=D(".3"), max_qty=D(".5"))
    case = _base(InstrumentRiskSpec.model_validate(fields))
    if bound != "limit-max":
        case = _market(case)
    answer, witness = _minimum(case)
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert RiskCode.SIZE_BELOW_MINIMUM in answer.verdict.reason_codes
    assert witness is None


@pytest.mark.parametrize(
    "family", [ContractFamily.COIN_M_PERPETUAL, ContractFamily.COIN_M_DELIVERY]
)
@pytest.mark.parametrize(("coin", "price", "face"), [("BTC", "100000", 100), ("ETH", "2500", 10)])
def test_inverse_minimum_is_one_native_contract_at_its_usd_face(
    family: ContractFamily, coin: str, price: str, face: int
) -> None:
    case = family_case(family_spec(coin, family), price=D(price))
    case = _sizing(case, "NOTIONAL_FRACTION", "0.000000000001")
    assert case[1].instruments[0].min_notional is None
    answer, witness = _minimum(case)
    assert witness is not None, answer.verdict.reason_codes
    assert answer.verdict.approved_quantity == D(1)
    assert answer.verdict.approved_notional_usd is not None
    assert Fraction(answer.verdict.approved_notional_usd) == face
    assert answer.verdict.max_loss_fraction is not None
    assert Fraction(answer.verdict.max_loss_fraction) == Fraction(face, 1_000_000)


def test_okx_minimum_keeps_contract_value_and_original_lot_size() -> None:
    case = _sizing(_okx_case(), "NOTIONAL_FRACTION", "0.000000000001")
    spec = case[1].instruments[0]
    assert spec.quantity_unit is QuantityUnit.CONTRACT_LINEAR
    assert spec.contract_value == D(".01")
    assert spec.min_qty == spec.step == D(".01")
    assert spec.min_notional is None
    answer, witness = _minimum(case)
    assert witness is not None, answer.verdict.reason_codes
    assert answer.verdict.approved_quantity == D(".01")
    assert answer.verdict.approved_notional_usd is not None
    assert Fraction(answer.verdict.approved_notional_usd) == Fraction(1, 100)


def test_wrapped_minimum_uses_native_quantity_times_own_price_once() -> None:
    case = _sizing(_wrapped_case(), "RISK_FRACTION", "0.000000000001")
    mapping = case[1].coin_mappings[0]
    assert mapping.coin == "SHIB"
    assert mapping.multiplier == D(1000)
    answer, witness = _minimum(case)
    assert witness is not None, answer.verdict.reason_codes
    assert answer.verdict.approved_quantity == D(".5")
    assert answer.verdict.approved_notional_usd is not None
    assert Fraction(answer.verdict.approved_notional_usd) == Fraction(1, 2) * 100


def _hedge_case(*, cvar: bool) -> FamilyCase:
    held_spec = family_spec("BTC", ContractFamily.CRYPTO_PERPETUAL)
    candidate = family_spec("BTC", ContractFamily.QUARTERLY_DELIVERY)
    held = make_position(
        symbol=held_spec.symbol,
        venue=held_spec.venue,
        quantity=D(2),
        entry_price=D(100),
        stop_price=D(99),
        isolated_wallet=D(200),
        leverage=1,
        liquidation_price=D(".5"),
    )
    key = (
        "risk.limits.max_portfolio_cvar_fraction"
        if cvar
        else "risk.limits.max_net_exposure_fraction"
    )
    overrides = {key: D(".00025") if cvar else D(".01")}
    if cvar:
        # Keep probe <= initial <= per-trade <= the unchanged CVaR fraction.
        overrides.update(
            {
                "risk.limits.max_risk_per_trade_fraction": D(".00025"),
                "risk.limits.initial_risk_fraction": D(".00025"),
                "risk.limits.probe_risk_fraction": D(".00025"),
            }
        )
    limits = make_limits(overrides)
    return family_case(
        candidate,
        price=D(100),
        direction=PositionDirection.SHORT,
        extra_specs=(held_spec,),
        positions=(held,),
        limits=limits,
    )


def test_minimum_checks_both_sides_of_net_even_when_a_larger_hedge_is_feasible() -> None:
    case = _hedge_case(cvar=False)
    ordinary = evaluate(*case)
    assert ordinary.approval is not None, ordinary.verdict.reason_codes
    assert ordinary.approval.quantity == D(1)
    assert verify_approval(*case, ordinary)
    # Held +$200, exact minimum SHORT $50 leaves +$150, above the $100 cap.
    # The ordinary $100 SHORT really passes at +$100; it is not the minimum query.
    assert Fraction(200) - Fraction(1, 2) * 100 > Fraction(10_000) / 100
    answer, witness = _minimum(case)
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert RiskCode.LIMIT_ACCOUNT_EXPOSURE in answer.verdict.reason_codes
    assert witness is None


def test_direct_cvar_at_minimum_can_repair_a_book_above_budget_without_max_search(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    case = _hedge_case(cvar=True)
    # One coin: normal floor = |N| * .005 * 1.4 * 2.3378, above FHS=.01|N|.
    coefficient = Fraction(5, 1000) * Fraction(14, 10) * Fraction(23378, 10_000)
    assert coefficient * 200 == Fraction(81823, 25000)
    assert coefficient * 150 == Fraction(245469, 100000)
    budget = Fraction(5, 2)
    assert coefficient * 150 < budget < coefficient * 200
    assert evaluate(*case).verdict.decision is VerdictDecision.REJECTED
    searches: list[object] = []

    def forbidden(*args: object, **_kwargs: object) -> Any:
        searches.append(args)
        raise AssertionError("a minimum query must evaluate its point, not a maximum search")

    monkeypatch.setattr("trader_domain.risk_evaluate.max_add_under_cvar", forbidden)
    answer, witness = _minimum(case)
    assert witness is not None, answer.verdict.reason_codes
    assert answer.verdict.approved_quantity == D(".5")
    assert searches == []


def test_independent_minimum_verifier_rejects_a_fully_consistent_larger_approval() -> None:
    case = _base()
    actual = evaluate(*case)
    assert actual.approval is not None
    assert actual.approval.quantity == D(1)
    assert verify_approval(*case, actual)
    assert not verify_minimum_approval(*case, actual)
    answer, witness = _minimum(case)
    assert witness is not None
    assert answer.verdict.approved_quantity == D(".5")


def test_minimum_arithmetic_is_independent_of_hostile_decimal_context() -> None:
    case = _base()
    before = _minimum(case)[0]
    with localcontext() as context:
        context.prec = 3
        context.rounding = ROUND_UP
        context.traps[Inexact] = True
        after = _minimum(case)[0]
    assert after.model_dump_json() == before.model_dump_json()


@pytest.mark.parametrize("action", ["CLOSE", "REDUCE", "CANCEL_ENTRY", "MOVE_PROTECTION"])
def test_only_enter_actions_are_minimum_queries_and_ordinary_safety_paths_stay(action: str) -> None:
    case = management_case() if action == "MOVE_PROTECTION" else _base()
    intent = case[0] if action == "MOVE_PROTECTION" else protective(action)
    unsupported: FamilyCase = intent, *case[1:]
    answer, witness = _minimum(unsupported)
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert answer.verdict.reason_codes == (RiskCode.CALC_FAILURE,)
    assert witness is None
    if action == "MOVE_PROTECTION":
        ordinary = evaluate(*case)
        assert ordinary.protection_approval is not None
        assert verify_approval(*case, ordinary)


@pytest.mark.parametrize("expired", [False, True])
def test_app_minimum_preserves_original_h1_even_if_expired_and_has_no_write_path(
    *, expired: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    case, ledger = previews._hold_case(expired=expired)
    case = _sizing(case, "RISK_FRACTION", "0.000000000001")
    repository, clock, time_source = previews._world(case, ledger=ledger)
    before = previews._witness(repository, clock, time_source)
    calls: list[str] = []

    def forbidden(*_args: object, **_kwargs: object) -> Any:
        calls.append("write/allocation/entry lease/clock")
        raise AssertionError("minimum feasibility has no admission side effect")

    monkeypatch.setattr(repository, "commit", forbidden)
    monkeypatch.setattr(repository, "admission", forbidden)
    monkeypatch.setattr(repository.clock_source(), "probe_once", forbidden)
    source = previews.Source(case)
    original = content_hash(case[0])
    answer = asyncio.run(RiskEngine(repository, source).feasibility(case[0]))
    assert type(answer) is FeasibilityAnswer
    assert answer.feasible, answer.reason_codes
    assert calls == []
    assert source.calls == 1
    assert source.seen_intent is not case[0]
    assert content_hash(case[0]) == original
    assert before.snapshot.ledger.items[0].expired_at_ns is None
    previews._unchanged(before, repository, clock, time_source)


def test_app_minimum_and_original_dry_run_answer_different_size_questions() -> None:
    case = _sizing(_base(), "NOTIONAL_FRACTION", "0.000000000001")
    repository, clock, time_source = previews._world(case)
    before = previews._witness(repository, clock, time_source)
    engine = RiskEngine(repository, previews.Source(case))
    assert asyncio.run(engine.dry_run(case[0])).verdict.decision is VerdictDecision.REJECTED
    assert asyncio.run(engine.feasibility(case[0])).feasible
    previews._unchanged(before, repository, clock, time_source)


def test_app_minimum_uses_actual_repository_state_and_rejects_unrestored() -> None:
    case = _base()
    assert _minimum(case)[1] is not None
    state = case[3].model_copy(update={"status": StateStatus.UNRESTORED})
    repository, clock, time_source = previews._world(case, states=(state,))
    before = previews._witness(repository, clock, time_source)
    answer = asyncio.run(RiskEngine(repository, previews.Source(case)).feasibility(case[0]))
    assert not answer.feasible
    assert RiskCode.STATE_NOT_RESTORED in answer.reason_codes
    previews._unchanged(before, repository, clock, time_source)


@pytest.mark.parametrize("conflict", [False, True])
def test_app_minimum_refuses_dispatched_or_conflicted_h1_before_kernel(
    *, conflict: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    case = _base()
    ledger = _native_ledger(conflict=conflict, units=Fraction(1, 4) if conflict else Fraction(1, 2))
    projection = reservation_views(ledger)
    assert projection.blocks_new_increases
    case = case[0], case[1].model_copy(update={"reservations": projection.views}), *case[2:]
    repository, clock, time_source = previews._world(case, ledger=ledger)
    before = previews._witness(repository, clock, time_source)
    calls: list[object] = []
    original = evaluate_minimum

    def delegated(*args: Any, **kwargs: Any) -> GateAnswer:
        calls.append(args)
        return original(*args, **kwargs)

    monkeypatch.setattr(app, "evaluate_minimum", delegated)
    answer = asyncio.run(RiskEngine(repository, previews.Source(case)).feasibility(case[0]))
    assert not answer.feasible
    assert answer.reason_codes == (RiskCode.CALC_FAILURE,)
    assert calls == []
    previews._unchanged(before, repository, clock, time_source)


@pytest.mark.parametrize("phase", ["collection", "after-kernel"])
def test_app_minimum_retains_real_root_winner_and_refuses_stale_answer(
    phase: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    case = _base()
    repository, clock, time_source = previews._world(case)
    before = previews._witness(repository, clock, time_source)
    calls: list[GateAnswer] = []
    original = evaluate_minimum

    def invalidate() -> None:
        repository.clock_source().invalidate()

    def delegated(*args: Any, **kwargs: Any) -> GateAnswer:
        result = original(*args, **kwargs)
        assert result.verdict.decision in APPROVED
        calls.append(result)
        invalidate()
        return result

    if phase == "after-kernel":
        monkeypatch.setattr(app, "evaluate_minimum", delegated)
    source = previews.Source(case, before=invalidate if phase == "collection" else None)
    answer = asyncio.run(RiskEngine(repository, source).feasibility(case[0]))
    assert not answer.feasible
    assert answer.reason_codes == (RiskCode.CALC_FAILURE,)
    assert len(calls) == (1 if phase == "after-kernel" else 0)
    assert repository._capture_root() is not before.root
    assert repository.read(case[0].book) == before.snapshot
    assert repository.clock_source().capture().snapshot.invalidated
    assert clock.trace == []
    assert time_source.calls == 0


def test_app_minimum_cancellation_propagates_without_consuming_or_publishing() -> None:
    case = _base()
    repository, clock, time_source = previews._world(case)
    before = previews._witness(repository, clock, time_source)

    async def run() -> None:
        entered, release = asyncio.Event(), asyncio.Event()
        source = previews.Source(case, entered=entered, release=release)
        task = asyncio.create_task(RiskEngine(repository, source).feasibility(case[0]))
        await asyncio.wait_for(entered.wait(), timeout=10)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert source.calls == 1
        assert not release.is_set()

    asyncio.run(run())
    previews._unchanged(before, repository, clock, time_source)


@pytest.mark.parametrize("fault", ["collection", "hold-omitted", "request-copy"])
def test_app_minimum_refuses_unavailable_or_unassociated_packet(fault: str) -> None:
    case, ledger = previews._hold_case()
    repository, clock, time_source = previews._world(case, ledger=ledger)
    before = previews._witness(repository, clock, time_source)

    def changed(packet: PreviewPacket) -> PreviewPacket:
        if fault == "hold-omitted":
            return replace(packet, inputs=packet.inputs.model_copy(update={"reservations": ()}))
        packet.intent.__dict__["entry_price"] = D(101)
        return packet

    source = previews.Source(
        case,
        change=None if fault == "collection" else changed,
        error=ValueError("private diagnostic") if fault == "collection" else None,
    )
    answer = asyncio.run(RiskEngine(repository, source).feasibility(case[0]))
    assert not answer.feasible
    assert answer.reason_codes == (RiskCode.CALC_FAILURE,)
    assert "private diagnostic" not in answer.model_dump_json()
    previews._unchanged(before, repository, clock, time_source)


@pytest.mark.parametrize("action", ["CLOSE", "REDUCE", "CANCEL_ENTRY", "MOVE_PROTECTION"])
def test_app_minimum_refuses_unsupported_actions_before_collecting(action: str) -> None:
    case = entry_case()
    repository, clock, time_source = previews._world(case)
    before = previews._witness(repository, clock, time_source)
    source = previews.Source(case)
    answer = asyncio.run(RiskEngine(repository, source).feasibility(protective(action)))
    assert not answer.feasible
    assert answer.reason_codes == (RiskCode.CALC_FAILURE,)
    assert source.calls == 0
    previews._unchanged(before, repository, clock, time_source)


@pytest.mark.parametrize("dry_run", [False, True])
@pytest.mark.parametrize("blocked", [False, True])
def test_minimum_strips_caller_reservation_even_with_executable_policy_flags(
    *, dry_run: bool, blocked: bool
) -> None:
    case = _base()
    policy = replace(case[5], dry_run=dry_run, reservation_id="rsv-query-must-strip")
    state = case[3]
    if blocked:
        state = state.model_copy(update={"status": StateStatus.UNRESTORED})
    answer, witness = _minimum((*case[:3], state, case[4], policy))
    assert answer.verdict.dry_run
    assert answer.verdict.reservation_id is None
    if blocked:
        assert answer.verdict.decision is VerdictDecision.REJECTED
        assert RiskCode.STATE_NOT_RESTORED in answer.verdict.reason_codes
        assert witness is None
    else:
        assert witness is not None, answer.verdict.reason_codes
        assert witness.policy.reservation_id is None
        assert witness.answer.verdict.reservation_id is None
        assert witness.answer.approval is not None
        assert witness.answer.approval.reservation_id is None
    assert policy.reservation_id == "rsv-query-must-strip"
    assert policy.dry_run is dry_run
